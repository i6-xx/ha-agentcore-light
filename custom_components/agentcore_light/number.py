"""Buzzer volume and parameters for the next beep."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, UnitOfFrequency, UnitOfTime
from homeassistant.helpers.entity import EntityCategory

from .const import BUZZER_SETTINGS
from .entity import AgentCoreEntity

DESCRIPTIONS = {
    "buzzer_volume": ("Buzzer volume", PERCENTAGE, "mdi:volume-high"),
    "beep_frequency": ("Beep pitch", UnitOfFrequency.HERTZ, "mdi:sine-wave"),
    "beep_duration": ("Beep duration", UnitOfTime.MILLISECONDS, "mdi:timer-outline"),
}


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(AgentCoreBuzzerNumber(entry.runtime_data, key) for key in DESCRIPTIONS)


class AgentCoreBuzzerNumber(AgentCoreEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, key):
        super().__init__(coordinator, key)
        self._key = key
        self._attr_name, self._attr_native_unit_of_measurement, self._attr_icon = DESCRIPTIONS[key]
        self._attr_native_min_value, self._attr_native_max_value, _ = BUZZER_SETTINGS[key]

    @property
    def native_value(self):
        return getattr(self.coordinator, self._key)

    async def async_set_native_value(self, value):
        await self.coordinator.async_set_buzzer_option(self._key, round(value))
