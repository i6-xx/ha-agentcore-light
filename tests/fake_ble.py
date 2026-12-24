"""A text-protocol BLE device with asynchronous notification framing."""

import asyncio
import re


class FakeBleakClient:
    def __init__(self):
        self.is_connected = True
        self.callback = None
        self.buffer = bytearray()
        self.commands = []
        self.owner = 0
        self.levels = {"R": 0, "Y": 0, "G": 0}
        self.reject = None
        self.silent = False

    async def start_notify(self, uuid, callback):
        self.callback = callback

    def notify(self, data):
        # Fragment and combine frames, including CR/LF split boundaries.
        for offset in range(0, len(data), 7):
            self.callback(None, bytearray(data[offset:offset + 7]))

    async def write_gatt_char(self, uuid, data, response=False):
        self.buffer.extend(data)
        if b"\n" not in self.buffer:
            return
        raw, _, rest = self.buffer.partition(b"\n")
        self.buffer = bytearray(rest)
        line = raw.decode()
        self.commands.append(line)
        await asyncio.sleep(0)  # Let concurrent operations contend for the lock.
        if self.silent:
            return
        if line == "HELLO":
            self.notify(b"CHG:1,PER:85\r\nHELLO:OK\r\n")
            return
        number = re.search(r"ID=(\d+)", line)[1]
        params = dict(re.findall(r"([A-Z_]+)=([^ ]+)", line))
        if self.reject and self.reject in line:
            self.notify(f"API1 ID={number} ERR CODE=BUSY\r\n".encode())
            return
        reply = ""
        fields = ""
        if "SESSION.OPEN" in line:
            self.owner = int(params["TOKEN"])
        elif "SESSION.CLOSE" in line:
            self.owner = 0
        elif "SETTINGS.GET" in line:
            fields = " FW=v0.5.20-test BRIGHTNESS=30"
        elif "POWER.GET" in line:
            fields = " PER=85 VBAT=410 CHG=1"
        elif " STATUS" in line:
            reply = f"API1 ID={number} OUTPUT R=0 Y=0 G=0\r\n"
            fields = f" OWNER={self.owner} ON=1"
        elif "LED.SET" in line or "LED.EFFECT" in line:
            self.levels = {c: int(params.get(c, 0)) for c in "RYG"}
        reply += f"API1 EVENT=IGNORED TOKEN=0\r\nAPI1 ID={number} OK{fields}\r\n"
        self.notify(reply.encode())

    async def disconnect(self):
        self.is_connected = False
