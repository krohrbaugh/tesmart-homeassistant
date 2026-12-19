"""Base entity class."""

from typing import TYPE_CHECKING

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME
from .coordinator import TesmartDataUpdateCoordinator

if TYPE_CHECKING:
    from .api import TesmartApiClient


class TesmartEntity(CoordinatorEntity[TesmartDataUpdateCoordinator]):
    """Entity class."""

    def __init__(self, coordinator: TesmartDataUpdateCoordinator) -> None:
        """Initialize."""
        super().__init__(coordinator)
        uid = coordinator.config_entry.entry_id
        self._attr_unique_id = uid
        input_count = coordinator.client.input_count
        output_count = coordinator.client.output_count
        model = f"{input_count}x{output_count} Media Switch"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, uid)},
            manufacturer=NAME,
            model=model,
            name=coordinator.config_entry.title,
        )

    @property
    def _client(self) -> TesmartApiClient:
        return self.coordinator.client
