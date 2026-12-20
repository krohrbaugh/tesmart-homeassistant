"""Media Player platform entity implementation."""

from typing import TYPE_CHECKING, Any, override

from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerEntityDescription,
)
from homeassistant.components.media_player.const import (
    MediaPlayerDeviceClass,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.exceptions import HomeAssistantError

from .api import TesmartApiClientError, TesmartApiStateKeys
from .const import (
    CONF_SOURCE_ALIAS,
    DOMAIN,
)
from .entity import TesmartEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import (
        AddConfigEntryEntitiesCallback,
    )

    from .config_entry import TesmartConfigEntry
    from .coordinator import TesmartDataUpdateCoordinator


ENTITY_DESCRIPTIONS = (
    MediaPlayerEntityDescription(
        key=DOMAIN,
        device_class=MediaPlayerDeviceClass.RECEIVER,
        has_entity_name=True,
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
        TesmartMediaPlayer(
            coordinator=coordinator, entity_description=entity_description
        )
        for entity_description in ENTITY_DESCRIPTIONS
    )


class TesmartMediaPlayer(TesmartEntity, MediaPlayerEntity):
    """Representation of a TESmart media switch."""

    # Home Assistant pattern: narrows the attribute declared on the base classes
    _attr_supported_features = MediaPlayerEntityFeature.SELECT_SOURCE  # pyrefly: ignore[bad-override-mutable-attribute]
    _attr_name = None

    def __init__(
        self,
        coordinator: TesmartDataUpdateCoordinator,
        entity_description: MediaPlayerEntityDescription,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        # Home Assistant pattern: narrows the entity description type
        self.entity_description = entity_description  # pyrefly: ignore[bad-override-mutable-attribute]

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
    def source(self) -> str | None:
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

    @override
    def select_source(self, source: str) -> None:
        """Select source by its alias or input number."""
        selected_source_id = next(
            (
                source_id
                for source_id, alias in self._source_alias_map.items()
                if alias == source
            ),
            source,
        )

        try:
            self._client.select_source(selected_source_id)
        except TesmartApiClientError as exception:
            error_message = str(exception)
            raise HomeAssistantError(error_message) from exception

    @override
    async def async_select_source(self, source: str) -> None:
        """Select input source."""
        await self.hass.async_add_executor_job(self.select_source, source)
        self.coordinator.async_set_updated_data(self._client.state)

    @property
    def _source_alias_map(self) -> dict[str, str]:
        """User-defined names keyed by input number as a string."""
        config_entry = self.coordinator.config_entry
        options = config_entry.options if config_entry is not None else {}
        return options.get(CONF_SOURCE_ALIAS, {})

    def _prop(self, key: str) -> Any | None:
        return self.coordinator.data.get(key)
