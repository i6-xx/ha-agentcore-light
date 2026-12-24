"""Finite beep and stop-buzzer controls."""

from homeassistant.components.button import ButtonEntity

from .entity import AgentCoreEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        AgentCoreBuzzerButton(entry.runtime_data, False),
        AgentCoreBuzzerButton(entry.runtime_data, True),
        AgentCoreRingtoneButton(entry.runtime_data),
    ])


class AgentCoreBuzzerButton(AgentCoreEntity, ButtonEntity):
    def __init__(self, coordinator, stop):
        super().__init__(coordinator, "stop_buzzer" if stop else "beep")
        self._stop = stop
        self._attr_name = "Stop buzzer" if stop else "Beep"
        self._attr_icon = "mdi:volume-off" if stop else "mdi:bullhorn"

    async def async_press(self):
        await self.coordinator.async_buzzer(stop=self._stop)


class AgentCoreRingtoneButton(AgentCoreEntity, ButtonEntity):
    _attr_name = "Play ringtone"
    _attr_icon = "mdi:music-note"

    def __init__(self, coordinator):
        super().__init__(coordinator, "play_ringtone")

    async def async_press(self):
        await self.coordinator.async_play_ringtone()
