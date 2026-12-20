"""Switch platform entity implementation."""

from typing import TYPE_CHECKING, Any, override

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import STATE_OFF, STATE_ON, EntityCategory
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.restore_state import RestoreEntity

from .api import TesmartApiClientError
from .entity import TesmartEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import (
        AddConfigEntryEntitiesCallback,
    )

    from .config_entry import TesmartConfigEntry
    from .coordinator import TesmartDataUpdateCoordinator

SWITCHES = (
    SwitchEntityDescription(
        has_entity_name=True,
        key="buzzer_enabled",
        name="Buzzer Enabled",
        icon="mdi:volume-high",
    ),
    SwitchEntityDescription(
        has_entity_name=True,
        key="auto_input_detection",
        name="Auto Input Detection",
        icon="mdi:refresh-auto",
    ),
)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: TesmartConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up devices based on config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        TesmartSwitchEntity(
            coordinator=coordinator, entity_description=entity_description
        )
        for entity_description in SWITCHES
    )


class TesmartSwitchEntity(TesmartEntity, SwitchEntity, RestoreEntity):
    """
    Representation of a TESmart media switch configuration switch.

    The Hex protocol has no command to read these settings back, so the entity
    reports the last value it sent (restored across restarts) and marks its
    state as assumed, which gives separate on and off controls in the UI.
    """

    _attr_assumed_state = True
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: TesmartDataUpdateCoordinator,
        entity_description: SwitchEntityDescription,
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
        self._attr_is_on = None

    @override
    async def async_added_to_hass(self) -> None:
        """Restore the last value sent to the device."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state in (STATE_ON, STATE_OFF):
            self._attr_is_on = last_state.state == STATE_ON

    @override
    def turn_on(self, **kwargs: Any) -> None:
        """Turn the switch on."""
        self._set(is_on=True)

    @override
    def turn_off(self, **kwargs: Any) -> None:
        """Turn the switch off."""
        self._set(is_on=False)

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Asynchronously turn the switch on."""
        await self.hass.async_add_executor_job(self.turn_on)
        self.async_write_ha_state()

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Asynchronously turn the switch off."""
        await self.hass.async_add_executor_job(self.turn_off)
        self.async_write_ha_state()

    def _set(self, *, is_on: bool) -> None:
        try:
            match self.entity_description.key:
                # Switch defined as `Buzzer Enabled`, so turning it on UNmutes buzzer
                case "buzzer_enabled":
                    self._client.set_buzzer_muting(is_muted=(not is_on))
                case "auto_input_detection":
                    self._client.set_auto_input_detection(enable_detection=is_on)
        except TesmartApiClientError as exception:
            error_message = str(exception)
            raise HomeAssistantError(error_message) from exception
        self._attr_is_on = is_on
