"""Battery and battery-voltage sensors."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfElectricPotential
from homeassistant.helpers.entity import EntityCategory

from .entity import AgentCoreEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        AgentCoreSensor(entry.runtime_data, "battery", "Battery", SensorDeviceClass.BATTERY, PERCENTAGE),
        AgentCoreSensor(entry.runtime_data, "voltage", "Battery voltage", SensorDeviceClass.VOLTAGE, UnitOfElectricPotential.VOLT),
    ])


class AgentCoreSensor(AgentCoreEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, key, name, device_class, unit):
        super().__init__(coordinator, key)
        self._key = key
        self._attr_name = name
        self._attr_device_class = device_class
        self._attr_native_unit_of_measurement = unit

    @property
    def native_value(self):
        return (self.coordinator.data or {}).get(self._key)
