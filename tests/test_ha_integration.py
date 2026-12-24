"""Run against the installed HA libraries, with a simulated BLE device."""

import asyncio
import importlib.util
from types import MappingProxyType
import unittest
from unittest.mock import AsyncMock, patch

from tests.fake_ble import FakeBleakClient

HAS_HA = importlib.util.find_spec("homeassistant") is not None
if HAS_HA:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.exceptions import HomeAssistantError
    from custom_components.agentcore_light.coordinator import AgentCoreCoordinator
    from custom_components.agentcore_light.light import AgentCoreLight
    from custom_components.agentcore_light.sensor import AgentCoreSensor
    from custom_components.agentcore_light.binary_sensor import AgentCoreCharging
    from custom_components.agentcore_light.config_flow import AgentCoreConfigFlow
    from custom_components.agentcore_light.button import AgentCoreBuzzerButton
    from custom_components.agentcore_light.number import AgentCoreBuzzerNumber
    from custom_components.agentcore_light.switch import AgentCoreBuzzerSwitch
    from custom_components.agentcore_light.ringtone import RINGTONE_STEPS


@unittest.skipUnless(HAS_HA, "Run with the Home Assistant Docker image described in CONTRIBUTING.md")
class HAIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hass = HomeAssistant("/tmp/agentcore-test-config")
        self.entry = ConfigEntry(
            version=1, minor_version=1, domain="agentcore_light", title="AgentCore Light",
            data={"address": "AA:BB:CC:DD:EE:FF"}, source="user", unique_id="AA:BB:CC:DD:EE:FF",
            options={}, discovery_keys=MappingProxyType({}), subentries_data=[],
        )
        self.client = FakeBleakClient()
        self.coordinator = AgentCoreCoordinator(self.hass, self.entry)
        self.connect = patch("custom_components.agentcore_light.coordinator.establish_connection",
                             new=AsyncMock(return_value=self.client))
        self.lookup = patch("custom_components.agentcore_light.coordinator.bluetooth.async_ble_device_from_address",
                            return_value=object())
        self.connect.start()
        self.lookup.start()
        self.coordinator.async_set_updated_data(await self.coordinator._async_update_data())

    async def asyncTearDown(self):
        await self.coordinator.async_close()
        await self.coordinator.async_shutdown()
        self.connect.stop()
        self.lookup.stop()

    async def test_setup_claims_session_and_reads_power(self):
        self.assertEqual(self.coordinator.data["battery"], 85)
        self.assertEqual(self.coordinator.data["voltage"], 4.1)
        self.assertTrue(self.coordinator.data["charging"])
        self.assertEqual(self.coordinator.firmware, "v0.5.20-test")
        self.assertNotEqual(self.client.owner, 0)
        self.assertEqual(self.client.levels, {"R": 0, "Y": 0, "G": 0})
        self.assertTrue(AgentCoreCharging(self.coordinator).is_on)

    async def test_simultaneous_entity_changes_preserve_both_channels(self):
        red = AgentCoreLight(self.coordinator, "red", "R")
        green = AgentCoreLight(self.coordinator, "green", "G")
        await asyncio.gather(red.async_turn_on(brightness=128), green.async_turn_on(brightness=255))
        self.assertEqual(self.client.levels, {"R": 151, "Y": 0, "G": 300})
        self.assertTrue(red.is_on)
        self.assertEqual(red.brightness, 128)
        await red.async_turn_off()
        self.assertEqual(self.client.levels, {"R": 0, "Y": 0, "G": 300})
        await red.async_turn_on()
        self.assertEqual(red.brightness, 128)

    async def test_effect_is_shared_without_changing_other_channel_levels(self):
        await self.coordinator.async_set_channel("R", 100)
        await self.coordinator.async_set_channel("G", 300, "Breathe")
        self.assertEqual(self.client.levels, {"R": 100, "Y": 0, "G": 300})
        self.assertEqual(AgentCoreLight(self.coordinator, "red", "R").effect, "Breathe")

    async def test_failed_write_does_not_commit_requested_output(self):
        await self.coordinator.async_set_channel("R", 100)
        self.client.reject = "LED.SET"
        with self.assertRaises(HomeAssistantError):
            await self.coordinator.async_set_channel("G", 300)
        self.assertEqual(self.coordinator.levels, {"R": 100, "Y": 0, "G": 0})
        self.assertFalse(self.coordinator.last_update_success)
        self.assertFalse(self.client.is_connected)

    async def test_reconnect_restores_acknowledged_output_and_renews_lease(self):
        await self.coordinator.async_set_channel("G", 250)
        old_client = self.client
        old_client.is_connected = False
        self.coordinator._disconnected(old_client)
        self.client = FakeBleakClient()
        with patch("custom_components.agentcore_light.coordinator.establish_connection",
                   new=AsyncMock(return_value=self.client)):
            await self.coordinator._async_update_data()
        self.assertEqual(self.client.levels["G"], 250)
        self.assertTrue(any("SESSION.KEEPALIVE" in c for c in self.client.commands))

    async def test_unload_releases_session_and_connection(self):
        await self.coordinator.async_close()
        self.assertEqual(self.client.owner, 0)
        self.assertFalse(self.client.is_connected)
        self.assertIn("SESSION.CLOSE", self.client.commands[-1])

    async def test_config_flow_rejects_bad_address(self):
        flow = AgentCoreConfigFlow()
        flow.hass = self.hass
        with patch("custom_components.agentcore_light.config_flow.bluetooth.async_discovered_service_info", return_value=[]):
            result = await flow.async_step_user({"address": "not-a-mac"})
        self.assertEqual(result["errors"], {"address": "invalid_address"})

    async def test_beep_and_stop_do_not_change_light_output(self):
        await self.coordinator.async_set_channel("G", 150, "Breathe")
        start = len(self.client.commands)
        await AgentCoreBuzzerButton(self.coordinator, False).async_press()
        self.assertIn("BUZZER.TONE FREQ=2700 VOLUME=100 DURATION_MS=200", self.client.commands[-1])
        await AgentCoreBuzzerButton(self.coordinator, True).async_press()
        self.assertIn("BUZZER.STOP", self.client.commands[-1])
        self.assertFalse(any("LED." in c for c in self.client.commands[start:]))
        self.assertEqual(self.client.levels, {"R": 0, "Y": 0, "G": 150})
        self.assertEqual(self.coordinator.effect, "Breathe")

    async def test_beep_parameters_saved_in_ha_not_device_flash(self):
        with patch.object(self.hass, "config_entries", create=True) as entries:
            await AgentCoreBuzzerNumber(self.coordinator, "beep_duration").async_set_native_value(450)
            entries.async_update_entry.assert_called_once_with(self.entry, options={"beep_duration": 450})
        self.assertEqual(self.coordinator.beep_duration, 450)
        await self.coordinator.async_buzzer()
        self.assertIn("DURATION_MS=450", self.client.commands[-1])

    async def test_volume_changes_master_setting_without_playing(self):
        with patch.object(self.hass, "config_entries", create=True):
            await AgentCoreBuzzerNumber(self.coordinator, "buzzer_volume").async_set_native_value(25)
        self.assertIn("SETTINGS.SET SAVE=0 VOLUME=25", self.client.commands[-1])
        self.assertEqual(self.coordinator.buzzer_volume, 25)
        self.assertFalse(any("BUZZER.TONE" in c for c in self.client.commands))

    async def test_disabled_buzzer_refuses_beep_but_allows_stop(self):
        with patch.object(self.hass, "config_entries", create=True):
            await AgentCoreBuzzerSwitch(self.coordinator).async_turn_off()
        with self.assertRaisesRegex(HomeAssistantError, "Enable"):
            await self.coordinator.async_buzzer()
        self.assertTrue(self.client.is_connected)
        await self.coordinator.async_buzzer(stop=True)
        self.assertIn("BUZZER.STOP", self.client.commands[-1])

    async def test_refused_setting_does_not_save_or_change_value(self):
        self.client.reject = "SETTINGS.SET"
        with patch.object(self.hass, "config_entries", create=True) as entries:
            with self.assertRaises(HomeAssistantError):
                await self.coordinator.async_set_buzzer_option("buzzer_volume", 75)
            entries.async_update_entry.assert_not_called()
        self.assertEqual(self.coordinator.buzzer_volume, 10)

    async def test_saved_buzzer_choices_reapplied_after_reconnect(self):
        await self.coordinator.async_close()
        await self.coordinator.async_shutdown()
        entry = ConfigEntry(
            version=1, minor_version=1, domain="agentcore_light", title="AgentCore Light",
            data={"address": "AA:BB:CC:DD:EE:FF"}, source="user", unique_id="AA:BB:CC:DD:EE:FF",
            options={"buzzer_enabled": False, "buzzer_volume": 25, "beep_frequency": 3000, "beep_duration": 500},
            discovery_keys=MappingProxyType({}), subentries_data=[],
        )
        self.coordinator = AgentCoreCoordinator(self.hass, entry)
        self.client = FakeBleakClient()
        with patch("custom_components.agentcore_light.coordinator.establish_connection",
                   new=AsyncMock(return_value=self.client)):
            await self.coordinator._async_update_data()
        self.assertFalse(self.coordinator.buzzer_enabled)
        self.assertEqual(self.coordinator.buzzer_volume, 25)
        self.assertEqual(self.coordinator.beep_frequency, 3000)
        self.assertEqual(self.coordinator.beep_duration, 500)
        self.assertTrue(any("SETTINGS.SET SAVE=0 BUZZER=0 VOLUME=25" in c for c in self.client.commands))
        self.assertFalse(any("BUZZER.TONE" in c for c in self.client.commands))

    async def test_ringtone_can_stop_without_changing_lights(self):
        await self.coordinator.async_set_channel("G", 150, "Breathe")
        start = len(self.client.commands)
        await self.coordinator.async_play_ringtone()
        await asyncio.sleep(0.01)
        self.assertTrue(self.coordinator.data["ringtone_playing"])
        self.assertTrue(any("BUZZER.TONE" in c for c in self.client.commands[start:]))
        await self.coordinator.async_set_channel("R", 200)
        await self.coordinator.async_buzzer(stop=True)
        self.assertIsNone(self.coordinator._ringtone_task)
        self.assertFalse(self.coordinator.data["ringtone_playing"])
        self.assertEqual(self.client.levels, {"R": 200, "Y": 0, "G": 150})
        self.assertIn("BUZZER.STOP", self.client.commands[-1])
        end = len(self.client.commands)
        await asyncio.sleep(0.02)
        self.assertEqual(len(self.client.commands), end)

    async def test_ringtone_completes_and_clears_playing_state(self):
        # Retimed excerpt of the generated source keeps this a short lifecycle test.
        excerpt = tuple((f, 20) for f, _ in RINGTONE_STEPS[:3])
        with patch("custom_components.agentcore_light.coordinator.RINGTONE_STEPS", excerpt):
            await self.coordinator.async_play_ringtone()
            task = self.coordinator._ringtone_task
            await asyncio.wait_for(task, timeout=1)
        tones = [c for c in self.client.commands if "BUZZER.TONE" in c]
        self.assertEqual(len(tones), len(excerpt))
        self.assertFalse(self.coordinator.data["ringtone_playing"])
        self.assertIn("BUZZER.STOP", self.client.commands[-1])

    async def test_muted_ringtone_does_not_start(self):
        self.coordinator.buzzer_enabled = False
        with self.assertRaisesRegex(HomeAssistantError, "Enable"):
            await self.coordinator.async_play_ringtone()
        self.assertIsNone(self.coordinator._ringtone_task)
        self.assertFalse(any("BUZZER.TONE" in c for c in self.client.commands))

    async def test_shutdown_during_ringtone_releases_session(self):
        await self.coordinator.async_play_ringtone()
        await asyncio.sleep(0.01)
        await asyncio.wait_for(self.coordinator.async_close(), timeout=1)
        self.assertIsNone(self.coordinator._ringtone_task)
        self.assertFalse(self.client.is_connected)
        self.assertIn("SESSION.CLOSE", self.client.commands[-1])

    async def test_ringtone_error_stops_instead_of_replaying(self):
        self.client.reject = "BUZZER.TONE"
        await self.coordinator.async_play_ringtone()
        task = self.coordinator._ringtone_task
        await asyncio.wait_for(task, timeout=1)
        self.assertIsNone(self.coordinator._ringtone_task)
        self.assertFalse(self.coordinator.last_update_success)
        self.assertFalse(self.client.is_connected)
