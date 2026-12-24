"""Manage HA's shared Bluetooth connection and the device's control lease."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from typing import Any

from bleak import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import BUZZER_SETTINGS, DOMAIN, EFFECTS
from .protocol import AgentCoreError, AgentCoreProtocol, parse_fields
from .ringtone import RINGTONE_STEPS

_LOGGER = logging.getLogger(__name__)
_ERRORS = (AgentCoreError, BleakError, TimeoutError, OSError)


class AgentCoreCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """One connection, command queue, and effect shared by all three lamps."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN,
                         update_interval=timedelta(seconds=10))
        self.address = entry.data[CONF_ADDRESS]
        self._entry = entry
        self.levels = {"R": 0, "Y": 0, "G": 0}
        self.effect = "Solid"
        self.firmware: str | None = None
        self._client: Any = None
        self._protocol: AgentCoreProtocol | None = None
        self._io_lock = asyncio.Lock()
        self._closing = False
        self._power: dict[str, Any] = {}
        self.buzzer_enabled = True
        self.buzzer_volume = 10
        self.beep_frequency = entry.options.get("beep_frequency", 2700)
        self.beep_duration = entry.options.get("beep_duration", 200)
        self._buzzer_control_lock = asyncio.Lock()
        self._ringtone_stop = asyncio.Event()
        self._ringtone_task: asyncio.Task | None = None

    def _device(self):
        return bluetooth.async_ble_device_from_address(self.hass, self.address, connectable=True)

    def _disconnected(self, client) -> None:
        if client is not self._client:
            return
        if self._protocol is not None:
            self._protocol.connection_lost()
        if not self._closing:
            self.async_set_update_error(UpdateFailed("Bluetooth connection lost"))

    async def _connect(self) -> None:
        if self._closing:
            raise AgentCoreError("Integration is shutting down")
        if self._client is not None and self._client.is_connected and self._protocol is not None:
            return
        await self._drop_connection()
        device = self._device()
        if device is None:
            raise AgentCoreError("Light is not visible to a connectable Bluetooth adapter or proxy")
        self._client = await establish_connection(
            BleakClientWithServiceCache, device, "AgentCore Light",
            disconnected_callback=self._disconnected,
            ble_device_callback=self._device, max_attempts=2,
        )
        self._protocol = AgentCoreProtocol(self._client)
        await self._protocol.start()
        await self._protocol.request("INFO")
        settings = parse_fields(await self._protocol.request("SETTINGS.GET"))
        self.firmware = settings.get("FW")
        self.buzzer_enabled = settings.get("BUZZER", "1") == "1"
        self.buzzer_volume = int(settings.get("VOLUME", "10"))
        await self._protocol.acquire()
        saved_settings = {}
        if "buzzer_enabled" in self._entry.options:
            saved_settings["BUZZER"] = int(self._entry.options["buzzer_enabled"])
        if "buzzer_volume" in self._entry.options:
            saved_settings["VOLUME"] = self._entry.options["buzzer_volume"]
        if saved_settings:
            await self._protocol.request("SETTINGS.SET", write=True, SAVE=0, **saved_settings)
            self.buzzer_enabled = bool(saved_settings.get("BUZZER", self.buzzer_enabled))
            self.buzzer_volume = saved_settings.get("VOLUME", self.buzzer_volume)
        # On first setup start with every light off. On a reconnect restore the
        # last acknowledged HA output; failed commands never become desired state.
        await self._protocol.set_output(self.levels, self.effect)

    async def _drop_connection(self) -> None:
        protocol, client = self._protocol, self._client
        self._protocol = self._client = None
        try:
            if protocol is not None:
                try:
                    await protocol.release()
                except _ERRORS:
                    _LOGGER.debug("Could not release the AgentCore session", exc_info=True)
        finally:
            if client is not None:
                try:
                    async with asyncio.timeout(10):
                        await client.disconnect()
                except _ERRORS:
                    _LOGGER.debug("Could not cleanly disconnect AgentCore", exc_info=True)

    def _snapshot(self) -> dict[str, Any]:
        return {**self._power, "levels": dict(self.levels), "effect": self.effect,
                "buzzer_enabled": self.buzzer_enabled, "buzzer_volume": self.buzzer_volume,
                "beep_frequency": self.beep_frequency, "beep_duration": self.beep_duration,
                "ringtone_playing": self._ringtone_task is not None}

    async def _async_update_data(self) -> dict[str, Any]:
        async with self._io_lock:
            try:
                await self._connect()
                assert self._protocol is not None
                await self._protocol.request("SESSION.KEEPALIVE", write=True)
                status = parse_fields(await self._protocol.request("STATUS"))
                if status.get("OWNER") != str(self._protocol.token):
                    raise AgentCoreError("Device control session was released")
                power = parse_fields(await self._protocol.request("POWER.GET"))
                self._power = {
                    "battery": int(power["PER"]) if "PER" in power else None,
                    "voltage": int(power["VBAT"]) / 100 if "VBAT" in power else None,
                    "charging": power["CHG"] == "1" if "CHG" in power else None,
                }
                return self._snapshot()
            except _ERRORS as error:
                await self._drop_connection()
                raise UpdateFailed(str(error)) from error

    async def async_set_channel(self, channel: str, level: int, effect: str | None = None) -> None:
        if channel not in self.levels or not isinstance(level, int) or not 0 <= level <= 300:
            raise HomeAssistantError("Invalid AgentCore channel or brightness")
        if effect is not None and effect not in EFFECTS:
            raise HomeAssistantError("Choose Solid, Blink or Breathe")
        async with self._io_lock:
            try:
                await self._connect()
                assert self._protocol is not None
                levels = {**self.levels, channel: level}
                selected_effect = self.effect if effect is None else effect
                await self._protocol.set_output(levels, selected_effect)
                self.levels, self.effect = levels, selected_effect
                self.async_set_updated_data(self._snapshot())
            except _ERRORS as error:
                await self._drop_connection()
                self.async_set_update_error(UpdateFailed(str(error)))
                raise HomeAssistantError(f"AgentCore Light: {error}") from error

    async def async_close(self, event=None) -> None:
        async with self._buzzer_control_lock:
            self._closing = True
            await self._stop_ringtone()
            async with self._io_lock:
                await self._drop_connection()

    async def _stop_ringtone(self) -> None:
        self._ringtone_stop.set()
        task = self._ringtone_task
        if task is not None and task is not asyncio.current_task():
            # Let an in-flight API write finish; cancelling in the middle of a
            # fragmented command could corrupt the next command's framing.
            await task

    async def async_play_ringtone(self) -> None:
        """Start the existing Sound-generated ringtone as standalone tones."""
        async with self._buzzer_control_lock:
            await self._stop_ringtone()
            async with self._io_lock:
                try:
                    await self._connect()
                    if not self.buzzer_enabled:
                        raise HomeAssistantError("Enable the AgentCore buzzer switch first")
                    self._ringtone_stop = asyncio.Event()
                    self._ringtone_task = self.hass.async_create_task(
                        self._run_ringtone(), name="AgentCore ringtone",
                    )
                    self.async_set_updated_data(self._snapshot())
                except _ERRORS as error:
                    await self._drop_connection()
                    self.async_set_update_error(UpdateFailed(str(error)))
                    raise HomeAssistantError(f"AgentCore ringtone: {error}") from error

    async def _run_ringtone(self) -> None:
        deadline = asyncio.get_running_loop().time()
        try:
            for frequency, duration in RINGTONE_STEPS:
                async with self._io_lock:
                    if self._ringtone_stop.is_set() or self._closing or not self.buzzer_enabled:
                        break
                    # Do not reconnect and resume a partial song after a lost
                    # connection. A fresh Play request starts at the beginning.
                    if self._protocol is None or self._client is None or not self._client.is_connected:
                        raise AgentCoreError("Bluetooth connection lost during ringtone")
                    if frequency:
                        await self._protocol.request(
                            "BUZZER.TONE", write=True, FREQ=frequency,
                            VOLUME=100, DURATION_MS=duration,
                        )
                    else:
                        await self._protocol.request("BUZZER.STOP", write=True)
                deadline += duration / 1000
                delay = max(0, deadline - asyncio.get_running_loop().time())
                try:
                    await asyncio.wait_for(self._ringtone_stop.wait(), timeout=delay)
                    break
                except TimeoutError:
                    pass
        except _ERRORS as error:
            async with self._io_lock:
                await self._drop_connection()
                self.async_set_update_error(UpdateFailed(str(error)))
            _LOGGER.warning("AgentCore ringtone stopped: %s", error)
        finally:
            async with self._io_lock:
                try:
                    if not self._closing and self._protocol is not None and self._client.is_connected:
                        await self._protocol.request("BUZZER.STOP", write=True)
                except _ERRORS as error:
                    await self._drop_connection()
                    self.async_set_update_error(UpdateFailed(str(error)))
                finally:
                    self._ringtone_task = None
                    if not self._closing and self.last_update_success:
                        self.async_set_updated_data(self._snapshot())

    async def async_buzzer(self, *, stop: bool = False) -> None:
        """Play one finite hardware beep, or stop a standalone buzzer."""
        async with self._buzzer_control_lock:
            await self._stop_ringtone()
            await self._async_buzzer_command(stop=stop)

    async def _async_buzzer_command(self, *, stop: bool) -> None:
        async with self._io_lock:
            try:
                await self._connect()
                assert self._protocol is not None
                if stop:
                    await self._protocol.request("BUZZER.STOP", write=True)
                else:
                    if not self.buzzer_enabled:
                        raise HomeAssistantError("Enable the AgentCore buzzer switch first")
                    await self._protocol.request(
                        "BUZZER.TONE", write=True, FREQ=self.beep_frequency,
                        VOLUME=100, DURATION_MS=self.beep_duration,
                    )
                self.async_set_updated_data(self._snapshot())
            except _ERRORS as error:
                await self._drop_connection()
                self.async_set_update_error(UpdateFailed(str(error)))
                raise HomeAssistantError(f"AgentCore buzzer: {error}") from error

    async def async_set_buzzer_option(self, key: str, value: int | bool) -> None:
        if key == "buzzer_enabled":
            if not isinstance(value, bool):
                raise HomeAssistantError("Buzzer enabled must be true or false")
        elif key not in BUZZER_SETTINGS or not isinstance(value, int) or not (
            BUZZER_SETTINGS[key][0] <= value <= BUZZER_SETTINGS[key][1]
        ):
            raise HomeAssistantError("Invalid buzzer setting")
        async with self._io_lock:
            try:
                await self._connect()
                assert self._protocol is not None
                if key in ("buzzer_enabled", "buzzer_volume"):
                    field = "BUZZER" if key == "buzzer_enabled" else "VOLUME"
                    await self._protocol.request("SETTINGS.SET", write=True, SAVE=0, **{field: int(value)})
                else:
                    # Local parameter edits reset the coordinator timer too;
                    # renew the lease so frequent edits cannot let it expire.
                    await self._protocol.request("SESSION.KEEPALIVE", write=True)
                setattr(self, key, value)
                # Persist in HA, avoiding a flash write on every slider change.
                self.hass.config_entries.async_update_entry(
                    self._entry, options={**self._entry.options, key: value},
                )
                self.async_set_updated_data(self._snapshot())
            except _ERRORS as error:
                await self._drop_connection()
                self.async_set_update_error(UpdateFailed(str(error)))
                raise HomeAssistantError(f"AgentCore buzzer: {error}") from error
