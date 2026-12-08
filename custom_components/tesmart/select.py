"""Select platform entity implementation."""

from typing import cast

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.restore_state import RestoreEntity

from .api import TesmartApiClient, TesmartApiClientError
from .const import (
    DOMAIN,
)
from .coordinator import TesmartDataUpdateCoordinator
from .entity import TesmartEntity

LED_TIMEOUT_OPTIONS = {
    "Off": 0,
    "10s": 10,
    "30s": 30,
}

SELECTORS = (
    SelectEntityDescription(
        has_entity_name=True,
        key="led_timeout",
        name="LED Timeout",
        icon="mdi:led-on",
        options=list(LED_TIMEOUT_OPTIONS),
    ),
)


async def async_setup_entry(hass, entry, async_add_devices):
    """Set up devices based on config entry."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_devices(
        TesmartSelectEntity(
            coordinator=coordinator, entity_description=entity_description
        )
        for entity_description in SELECTORS
    )


class TesmartSelectEntity(TesmartEntity, SelectEntity, RestoreEntity):
    """Representation of a TESmart media switch configuration select.

    The Hex protocol has no command to read this setting back, so the entity
    reports the last value it sent (restored across restarts) and marks its
    state as assumed.
    """

    _attr_assumed_state = True
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: TesmartDataUpdateCoordinator,
        entity_description: SelectEntityDescription,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = entity_description
        self._attr_name = entity_description.name if isinstance(
            entity_description.name, str) else None
        self._attr_unique_id = (
            f"{coordinator.config_entry.entry_id}_{entity_description.key}"
        )
        self._attr_current_option = None

    async def async_added_to_hass(self) -> None:
        """Restore the last value sent to the device."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state in LED_TIMEOUT_OPTIONS:
            self._attr_current_option = last_state.state

    def select_option(self, option: str) -> None:
        """Select an option."""
        if option not in LED_TIMEOUT_OPTIONS:
            raise HomeAssistantError(
                f"Unsupported LED timeout option '{option}'.")
        try:
            self._client.set_led_timeout_seconds(LED_TIMEOUT_OPTIONS[option])
        except TesmartApiClientError as exception:
            raise HomeAssistantError(str(exception)) from exception
        self._attr_current_option = option

    async def async_select_option(self, option: str) -> None:
        """Asynchronously select an option."""
        await self.hass.async_add_executor_job(self.select_option, option)
        self.async_write_ha_state()

    @property
    def _client(self) -> TesmartApiClient:
        return cast(TesmartDataUpdateCoordinator, self.coordinator).client
