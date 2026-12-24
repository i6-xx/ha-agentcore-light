"""UI setup and discovery of AgentCore Light devices."""

from __future__ import annotations

import re

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.components import bluetooth
from homeassistant.const import CONF_ADDRESS

from .const import DOMAIN


class AgentCoreConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self):
        self._address: str | None = None

    async def async_step_bluetooth(self, discovery_info: bluetooth.BluetoothServiceInfoBleak):
        self._address = discovery_info.address.upper()
        await self.async_set_unique_id(self._address)
        self._abort_if_unique_id_configured()
        self.context["title_placeholders"] = {"name": "AgentCore Light", "address": self._address}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="AgentCore Light", data={CONF_ADDRESS: self._address})
        self._set_confirm_only()
        return self.async_show_form(step_id="bluetooth_confirm",
                                    description_placeholders={"address": self._address})

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            address = user_input[CONF_ADDRESS].strip().upper()
            if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", address):
                errors[CONF_ADDRESS] = "invalid_address"
            else:
                await self.async_set_unique_id(address)
                self._abort_if_unique_id_configured()
                if bluetooth.async_ble_device_from_address(self.hass, address, connectable=True) is None:
                    errors["base"] = "cannot_connect"
                else:
                    return self.async_create_entry(title="AgentCore Light", data={CONF_ADDRESS: address})
        addresses = [info.address for info in bluetooth.async_discovered_service_info(self.hass, connectable=True)
                     if info.name == "AgentCore-Light-BLE"]
        default = user_input[CONF_ADDRESS] if user_input else (addresses[0] if addresses else "")
        return self.async_show_form(
            step_id="user", data_schema=vol.Schema({vol.Required(CONF_ADDRESS, default=default): str}),
            errors=errors,
        )
