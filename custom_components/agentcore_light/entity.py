"""Common device information for all AgentCore entities."""

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AgentCoreCoordinator


class AgentCoreEntity(CoordinatorEntity[AgentCoreCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: AgentCoreCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_{key}"

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.address)},
            connections={(CONNECTION_BLUETOOTH, self.coordinator.address)},
            name="AgentCore Light", manufacturer="AgentCore", model="AgentCore-Light",
            sw_version=self.coordinator.firmware,
        )
