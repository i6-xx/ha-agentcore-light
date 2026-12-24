"""Device master buzzer enable switch."""

from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers.entity import EntityCategory

from .entity import AgentCoreEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([AgentCoreBuzzerSwitch(entry.runtime_data)])


class AgentCoreBuzzerSwitch(AgentCoreEntity, SwitchEntity):
    _attr_name = "Buzzer enabled"
    _attr_icon = "mdi:volume-high"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator):
        super().__init__(coordinator, "buzzer_enabled")

    @property
    def is_on(self):
        return self.coordinator.buzzer_enabled

    async def async_turn_on(self, **kwargs):
        await self.coordinator.async_set_buzzer_option("buzzer_enabled", True)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.async_set_buzzer_option("buzzer_enabled", False)
