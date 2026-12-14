"""Media Player platform entity implementation."""

from typing import override

from homeassistant.components.media_player.const import (
    MediaPlayerDeviceClass,
    MediaPlayerEntityFeature,
    MediaPlayerState
)
from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerEntityDescription
)
from homeassistant.exceptions import HomeAssistantError

from .const import (
    CONF_SOURCE_ALIAS,
    DOMAIN,
)
from .api import TesmartApiClient, TesmartApiClientError, TesmartApiStateKeys
from .coordinator import TesmartDataUpdateCoordinator
from .entity import TesmartEntity

ENTITY_DESCRIPTIONS = (
    MediaPlayerEntityDescription(
        key=DOMAIN,
        device_class=MediaPlayerDeviceClass.RECEIVER,
        has_entity_name=True,
    ),
)


async def async_setup_entry(hass, entry, async_add_devices):
    """Set up devices based on config entry."""
    coordinator = entry.runtime_data
    async_add_devices(
        TesmartMediaPlayer(
            coordinator=coordinator,
            entity_description=entity_description
        )
        for entity_description in ENTITY_DESCRIPTIONS
    )


class TesmartMediaPlayer(TesmartEntity, MediaPlayerEntity):
    """Representation of a TESmart media switch."""

    _attr_supported_features = (
        MediaPlayerEntityFeature.SELECT_SOURCE
    )
    _attr_name = None

    def __init__(
        self,
        coordinator: TesmartDataUpdateCoordinator,
        entity_description: MediaPlayerEntityDescription,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = entity_description

    def input_count(self) -> int:
        """Return number of inputs supported by the media player."""
        input_count: int | None = self._prop(TesmartApiStateKeys.INPUT_COUNT)
        return input_count if input_count is not None else 0

    def output_count(self) -> int:
        """Return number of outputs supported by the media player."""
        output_count: int | None = self._prop(TesmartApiStateKeys.OUTPUT_COUNT)
        return output_count if output_count is not None else 0

    @property
    @override
    def source(self) -> str | None:  # type: ignore reportIncompatibleVariableOverride
        """Name of the current input source."""
        selected: str | None = self._prop(TesmartApiStateKeys.SOURCE_SELECTED)
        if selected is None:
            return None
        return self._source_alias_map.get(selected, selected)

    @property
    @override
    def source_list(self) -> list[str] | None:
        """List of available input sources."""
        sources: list[str] | None = self._prop(TesmartApiStateKeys.SOURCE_LIST)
        if sources is None:
            return None
        return [self._source_alias_map.get(source, source) for source in sources]

    @property
    @override
    def state(self) -> MediaPlayerState | None:
        """State of the player."""
        return self._prop(TesmartApiStateKeys.STATE)

    def select_source(self, source: str) -> None:
        """Select source by its alias or input number."""
        selected_source_id = next(
            (source_id for source_id,
             alias in self._source_alias_map.items() if alias == source),
            source
        )

        try:
            self._client.select_source(selected_source_id)
        except TesmartApiClientError as exception:
            raise HomeAssistantError(str(exception)) from exception

    async def async_select_source(self, source: str) -> None:
        """Select input source."""
        await self.hass.async_add_executor_job(self.select_source, source)
        # Publish the input the device reported right away instead of waiting
        # for the debounced refresh.
        self.coordinator.async_set_updated_data(self._client.state)

    @property
    def _client(self) -> TesmartApiClient:
        return self.coordinator.client

    @property
    def _source_alias_map(self) -> dict[str, str]:
        """User-defined names keyed by input number as a string."""
        config_entry = self.coordinator.config_entry
        options = config_entry.options if config_entry is not None else {}
        return options.get(CONF_SOURCE_ALIAS, {})

    def _prop(self, key: str):
        return self.coordinator.data.get(key)
