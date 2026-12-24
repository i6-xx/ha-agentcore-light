"""Exercise receipt ordering, partial frames, conflicts, and disconnects."""

import asyncio
import importlib.util
from pathlib import Path
import sys
import types
import unittest

from tests.fake_ble import FakeBleakClient

# Import the standalone protocol without importing HA's integration entrypoint.
package = "_agentcore_protocol_tests"
root = Path(__file__).resolve().parents[1] / "custom_components/agentcore_light"
module = types.ModuleType(package)
module.__path__ = [str(root)]
sys.modules.setdefault(package, module)
spec = importlib.util.spec_from_file_location(f"{package}.protocol", root / "protocol.py")
protocol = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = protocol
spec.loader.exec_module(protocol)
AgentCoreProtocol = protocol.AgentCoreProtocol


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = FakeBleakClient()
        self.protocol = AgentCoreProtocol(self.client, timeout=0.05)
        await self.protocol.start()

    async def test_fragmented_multiline_receipts_ignore_telemetry(self):
        lines = await self.protocol.request("STATUS")
        self.assertEqual(len(lines), 2)
        self.assertEqual(protocol.parse_fields(lines)["OWNER"], "0")

    async def test_concurrent_requests_are_serialized(self):
        replies = await asyncio.gather(*(self.protocol.request("PING") for _ in range(12)))
        self.assertEqual(len(replies), 12)
        self.assertEqual(len(self.client.commands), 13)
        self.assertTrue(all(f"ID={i} OK" in result[0] for i, result in enumerate(replies, 1)))

    async def test_device_refusal_is_not_success(self):
        self.client.reject = "SESSION.OPEN"
        with self.assertRaisesRegex(protocol.DeviceError, "BUSY"):
            await self.protocol.acquire()
        self.assertFalse(self.protocol.owned)

    async def test_lost_open_receipt_still_releases_session(self):
        self.client.silent = True
        with self.assertRaises(TimeoutError):
            await self.protocol.acquire()
        self.client.silent = False
        await self.protocol.release()
        self.assertIn("SESSION.CLOSE", self.client.commands[-1])

    async def test_disconnect_fails_pending_request_immediately(self):
        self.client.silent = True
        task = asyncio.create_task(self.protocol.request("PING"))
        await asyncio.sleep(0)
        self.protocol.connection_lost()
        with self.assertRaisesRegex(protocol.AgentCoreError, "connection lost"):
            await task

    async def test_global_error_and_unrelated_id(self):
        self.client.silent = True
        task = asyncio.create_task(self.protocol.request("PING"))
        await asyncio.sleep(0)
        self.client.notify(b"API1 ID=42 OK\r\nAPI1 ID=0 ERR CODE=QUEUE_FULL\r\n")
        with self.assertRaisesRegex(protocol.DeviceError, "QUEUE_FULL"):
            await task

    async def test_output_replaces_all_channels_and_uses_owner_token(self):
        await self.protocol.acquire()
        await self.protocol.set_output({"R": 150, "Y": 0, "G": 300}, "Blink")
        self.assertEqual(self.client.levels, {"R": 150, "Y": 0, "G": 300})
        self.assertIn(f"TOKEN={self.protocol.token}", self.client.commands[-1])
        self.assertIn("EFFECT=BLINK", self.client.commands[-1])
