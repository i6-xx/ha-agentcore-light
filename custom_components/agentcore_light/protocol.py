"""Asynchronous API1 framing, receipts, and session management.

Transport-independent so protocol behavior can be tested without HA or BLE.
The supplied client implements BleakClient's write_gatt_char/start_notify API.
"""

from __future__ import annotations

import asyncio
import re
import secrets
from typing import Any

from .const import NOTIFY_UUID, WRITE_UUID


class AgentCoreError(Exception):
    """An invalid response, disconnected transport, or device error."""


class DeviceError(AgentCoreError):
    """The device refused a command."""

    def __init__(self, line: str) -> None:
        super().__init__(line)
        self.code = parse_fields([line]).get("CODE", "UNKNOWN")


def parse_fields(lines: list[str]) -> dict[str, str]:
    """Combine key/value fields from one or more receipt lines."""
    return {key: value for line in lines for key, value in
            re.findall(r"\b([A-Z][A-Z0-9_]*)=([^\s]+)", line)}


class AgentCoreProtocol:
    """Single-in-flight API1 client; notifications may arrive during writes."""

    def __init__(self, client: Any, timeout: float = 8) -> None:
        self.client = client
        self.timeout = timeout
        self.token = secrets.randbelow(65535) + 1
        self.session_attempted = False
        self.owned = False
        self._lock = asyncio.Lock()
        self._buffer = bytearray()
        self._counter = 0
        self._pending: tuple[int, asyncio.Future, list[str]] | None = None
        self._hello: asyncio.Future | None = None
        self._lost = False

    def connection_lost(self) -> None:
        """Fail waiting operations immediately rather than waiting for timeout."""
        self._lost = True
        self.owned = False
        for future in (self._hello, self._pending[1] if self._pending else None):
            if future is not None and not future.done():
                future.set_exception(AgentCoreError("Bluetooth connection lost"))

    def _notification(self, sender: Any, data: bytearray) -> None:
        self._buffer.extend(data)
        while match := re.search(b"[\r\n;]", self._buffer):
            line = self._buffer[:match.start()].decode("ascii", errors="replace").strip()
            del self._buffer[:match.end()]
            if not line:
                continue
            if line == "HELLO:OK" and self._hello is not None and not self._hello.done():
                self._hello.set_result(None)
            receipt = re.fullmatch(r"API1 ID=(\d+) (.+)", line)
            if receipt is None or self._pending is None:
                continue  # Battery telemetry and events are not command receipts.
            number, body = int(receipt[1]), receipt[2]
            expected, future, lines = self._pending
            if future.done() or number not in (0, expected):
                continue
            if body.split()[0] == "ERR":
                future.set_exception(DeviceError(line))
            elif number == expected:
                lines.append(line)
                if body.split()[0] == "OK":
                    future.set_result(lines)
        if len(self._buffer) > 4096:
            self._buffer.clear()
            if self._pending and not self._pending[1].done():
                self._pending[1].set_exception(AgentCoreError("Oversized device response"))

    async def _send(self, line: str) -> None:
        if self._lost or not self.client.is_connected:
            raise AgentCoreError("Bluetooth connection lost")
        data = line.encode("ascii")
        if len(data) > 255:
            raise ValueError("API1 command exceeds 255 bytes")
        payload = data + b"\n"
        # Fits default ATT MTU; firmware supports fragmented command lines.
        for offset in range(0, len(payload), 20):
            await self.client.write_gatt_char(WRITE_UUID, payload[offset:offset + 20], response=False)

    async def start(self) -> None:
        # Bleak's ESPHome backend also writes the peripheral CCCD for V3.
        await self.client.start_notify(NOTIFY_UUID, self._notification)
        async with self._lock:
            self._hello = asyncio.get_running_loop().create_future()
            try:
                async with asyncio.timeout(self.timeout):
                    await self._send("HELLO")
                    await self._hello
            finally:
                self._hello.cancel()
                self._hello = None

    async def request(self, command: str, *, write: bool = False, **params: Any) -> list[str]:
        async with self._lock:
            self._counter = self._counter % 65535 + 1
            parts = ["API1", f"ID={self._counter}"]
            if write:
                parts.append(f"TOKEN={self.token}")
            parts.append(command)
            parts.extend(f"{key}={value}" for key, value in params.items())
            future = asyncio.get_running_loop().create_future()
            self._pending = (self._counter, future, [])
            try:
                async with asyncio.timeout(self.timeout):
                    await self._send(" ".join(parts))
                    return await future
            finally:
                future.cancel()
                self._pending = None

    async def acquire(self) -> None:
        self.session_attempted = True
        await self.request("SESSION.OPEN", write=True, LEASE_MS=30000)
        self.owned = True

    async def release(self) -> None:
        if self.session_attempted and not self._lost and self.client.is_connected:
            try:
                await self.request("SESSION.CLOSE", write=True)
            finally:
                self.session_attempted = self.owned = False

    async def set_output(self, levels: dict[str, int], effect: str) -> None:
        if not self.owned:
            raise AgentCoreError("No active control session")
        if set(levels) != {"R", "Y", "G"} or any(
            not isinstance(value, int) or not 0 <= value <= 300 for value in levels.values()
        ):
            raise ValueError("All three channel levels must be integers from 0 to 300")
        if effect == "Solid":
            await self.request("LED.SET", write=True, **levels)
        elif effect in ("Blink", "Breathe"):
            await self.request("LED.EFFECT", write=True, EFFECT=effect.upper(), **levels)
        else:
            raise ValueError("Unknown light effect")
