"""Base entity class."""

from typing import TYPE_CHECKING, override

from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.restore_state import RestoredExtraData, RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME
from .coordinator import TesmartDataUpdateCoordinator

if TYPE_CHECKING:
    from .api import TesmartApiClient

LAST_VALUE_SENT = "last_value_sent"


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
        )

    @property
    def _client(self) -> TesmartApiClient:
        return self.coordinator.client


class TesmartSettingEntity(TesmartEntity, RestoreEntity):
    """
    Base class for a setting that the device can't report.

    The entity shows the last value sent instead, which is saved separately from
    its state, because the state is saved as unavailable while the device is
    offline.
    """

    _attr_assumed_state = True
    _attr_entity_category = EntityCategory.CONFIG

    @property
    @override
    def extra_restore_state_data(self) -> RestoredExtraData | None:
        """Save the last value sent, even while the entity is unavailable."""
        if self.state is None:
            return None
        return RestoredExtraData({LAST_VALUE_SENT: self.state})

    async def _async_get_last_value_sent(self) -> str | None:
        """Return the saved value, which the caller must validate."""
        if (extra_data := await self.async_get_last_extra_data()) is not None:
            return extra_data.as_dict().get(LAST_VALUE_SENT)
        # Saved by a version that did not store the value separately
        last_state = await self.async_get_last_state()
        return last_state.state if last_state is not None else None
