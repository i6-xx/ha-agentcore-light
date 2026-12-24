"""Charging status."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.helpers.entity import EntityCategory

from .entity import AgentCoreEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([AgentCoreCharging(entry.runtime_data), AgentCoreRingtonePlaying(entry.runtime_data)])


class AgentCoreCharging(AgentCoreEntity, BinarySensorEntity):
    _attr_name = "Charging"
    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "charging")

    @property
    def is_on(self):
        return (self.coordinator.data or {}).get("charging")


class AgentCoreRingtonePlaying(AgentCoreEntity, BinarySensorEntity):
    _attr_name = "Ringtone playing"
    _attr_icon = "mdi:music-note"

    def __init__(self, coordinator):
        super().__init__(coordinator, "ringtone_playing")

    @property
    def is_on(self):
        return (self.coordinator.data or {}).get("ringtone_playing", False)
