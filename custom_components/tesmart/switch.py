"""Switch platform entity implementation."""

from typing import cast

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import STATE_OFF, STATE_ON, EntityCategory
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.restore_state import RestoreEntity

from .api import TesmartApiClient, TesmartApiClientError
from .const import (
    DOMAIN,
)
from .coordinator import TesmartDataUpdateCoordinator
from .entity import TesmartEntity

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


async def async_setup_entry(hass, entry, async_add_devices):
    """Set up devices based on config entry."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_devices(
        TesmartSwitchEntity(
            coordinator=coordinator, entity_description=entity_description
        )
        for entity_description in SWITCHES
    )


class TesmartSwitchEntity(TesmartEntity, SwitchEntity, RestoreEntity):
    """Representation of a TESmart media switch configuration switch.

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
        self.entity_description = entity_description
        self._attr_name = entity_description.name if isinstance(
            entity_description.name, str) else None
        self._attr_unique_id = (
            f"{coordinator.config_entry.entry_id}_{entity_description.key}"
        )
        self._attr_is_on = None

    async def async_added_to_hass(self) -> None:
        """Restore the last value sent to the device."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state in (STATE_ON, STATE_OFF):
            self._attr_is_on = last_state.state == STATE_ON

    def turn_on(self, **kwargs) -> None:
        """Turn the switch on."""
        self._set(True)

    def turn_off(self, **kwargs) -> None:
        """Turn the switch off."""
        self._set(False)

    async def async_turn_on(self, **kwargs) -> None:
        """Asynchronously turn the switch on."""
        await self.hass.async_add_executor_job(self.turn_on)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        """Asynchronously turn the switch off."""
        await self.hass.async_add_executor_job(self.turn_off)
        self.async_write_ha_state()

    def _set(self, enabled: bool) -> None:
        try:
            match self.entity_description.key:
                case "buzzer_enabled":
                    self._client.set_buzzer_muting(not enabled)
                case "auto_input_detection":
                    self._client.set_auto_input_detection(enabled)
        except TesmartApiClientError as exception:
            raise HomeAssistantError(str(exception)) from exception
        self._attr_is_on = enabled

    @property
    def _client(self) -> TesmartApiClient:
        return cast(TesmartDataUpdateCoordinator, self.coordinator).client
