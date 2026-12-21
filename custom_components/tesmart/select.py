"""Select platform entity implementation."""

from typing import TYPE_CHECKING, override

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.exceptions import HomeAssistantError

from .api import TesmartApiClientError
from .entity import TesmartSettingEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import (
        AddConfigEntryEntitiesCallback,
    )

    from .config_entry import TesmartConfigEntry
    from .coordinator import TesmartDataUpdateCoordinator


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


async def async_setup_entry(
    _hass: HomeAssistant,
    config_entry: TesmartConfigEntry,
    async_add_entity: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up devices based on config entry."""
    coordinator = config_entry.runtime_data
    async_add_entity(
        TesmartSelectEntity(
            coordinator=coordinator, entity_description=entity_description
        )
        for entity_description in SELECTORS
    )


class TesmartSelectEntity(TesmartSettingEntity, SelectEntity):
    """
    Representation of a TESmart media switch configuration select.

    The Hex protocol has no command to read this setting back, so the entity
    reports the last value it sent (restored across restarts) and marks its
    state as assumed.
    """

    def __init__(
        self,
        coordinator: TesmartDataUpdateCoordinator,
        entity_description: SelectEntityDescription,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        # Home Assistant pattern: narrows the entity description type
        self.entity_description = entity_description  # pyrefly: ignore[bad-override-mutable-attribute]
        self._attr_name = (
            entity_description.name
            if isinstance(entity_description.name, str)
            else None
        )
        self._attr_unique_id = (
            f"{coordinator.config_entry.entry_id}_{entity_description.key}"
        )
        self._attr_current_option = None

    @override
    async def async_added_to_hass(self) -> None:
        """Restore the last value sent to the device."""
        await super().async_added_to_hass()
        last_value = await self._async_get_last_value_sent()
        if last_value in LED_TIMEOUT_OPTIONS:
            self._attr_current_option = last_value

    @override
    def select_option(self, option: str) -> None:
        """Select an option."""
        if option not in LED_TIMEOUT_OPTIONS:
            error_message = f"Unsupported LED timeout option '{option}'."
            raise HomeAssistantError(error_message)
        try:
            self._client.set_led_timeout_seconds(LED_TIMEOUT_OPTIONS[option])
        except TesmartApiClientError as exception:
            error_message = str(exception)
            raise HomeAssistantError(error_message) from exception
        self._attr_current_option = option

    @override
    async def async_select_option(self, option: str) -> None:
        """Asynchronously select an option."""
        await self.hass.async_add_executor_job(self.select_option, option)
        self.async_write_ha_state()
