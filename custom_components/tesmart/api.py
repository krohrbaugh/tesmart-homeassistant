"""Synchronous TESmart API client."""

from typing import (
    TYPE_CHECKING,
    Any,
    ClassVar,
    Final,
    TypedDict,
    TypeVar,
    final,
)

from homeassistant.components.media_player.const import MediaPlayerState
from teeheesmart import MediaSwitch, get_media_switch

from .const import CONF_SOURCE_COUNT_MAX, LOGGER

if TYPE_CHECKING:
    from collections.abc import Callable


_T = TypeVar("_T")


class TesmartApiClientError(Exception):
    """Exception to indicate a general API error."""


class TesmartApiClientCommunicationError(TesmartApiClientError):
    """Exception to indicate a communication error."""


@final
class TesmartApiStateKeys:
    """Enumerates the API state keys."""

    INPUT_COUNT: Final = "input_count"
    OUTPUT_COUNT: Final = "output_count"
    SOURCE_LIST: Final = "source_list"
    SOURCE_SELECTED: Final = "source_selected"
    STATE: Final = "state"


class TesmartApiState(TypedDict):
    """Serialized state of a media switch device."""

    input_count: int
    output_count: int
    source_list: list[str]
    source_selected: str
    state: MediaPlayerState


class TesmartApiClient:
    """Wraps synchronous teeheesmart client."""

    _DEFAULT_STATE: ClassVar[TesmartApiState] = {
        TesmartApiStateKeys.INPUT_COUNT: 0,
        TesmartApiStateKeys.OUTPUT_COUNT: 0,
        TesmartApiStateKeys.SOURCE_LIST: [],
        TesmartApiStateKeys.SOURCE_SELECTED: "0",
        TesmartApiStateKeys.STATE: MediaPlayerState.OFF,
    }

    def __init__(
        self,
        ip_address: str,
        port: int | None = None,
        input_count: int | None = None,
    ) -> None:
        """
        Initialize client.

        `input_count` is the number of inputs, if already known. Passing it
        skips detection, which visibly switches the connected displays. A
        value outside the supported range is ignored, and detection runs.
        """
        self._ip_address = ip_address
        self._port = port
        self._known_input_count = self._valid_input_count(input_count)

        self.__device: MediaSwitch | None = None
        self._attr_device_url: str | None = None

        self._attr_input_count: int = 0
        self._attr_output_count: int = 0
        self._attr_selected_source: str = "0"
        # Needs to be list[str] to avoid issues with HA frontend
        self._attr_source_list: list[str] = []

    def refresh_state(self) -> None:
        """Fetch and update device state."""
        device = self._device
        self._device_io(device.update)

        if self._attr_input_count != device.input_count:
            # Only recalculate source list when input count changes
            self._attr_input_count = device.input_count
            self._attr_source_list = list(map(str, range(1, device.input_count + 1)))
        self._attr_output_count = device.output_count
        self._attr_selected_source = str(device.selected_source)

    def select_source(self, source: str) -> None:
        """Select the specified input source."""
        try:
            source_number = int(source)
        except ValueError as exception:
            msg = f"Invalid source identifier '{source}'."
            LOGGER.warning(msg)
            raise TesmartApiClientError(msg) from exception

        # `teeheesmart` would switch to the nearest valid input instead
        if not 1 <= source_number <= self.input_count:
            msg = f"Invalid source '{source}'."
            LOGGER.warning(msg)
            raise TesmartApiClientError(msg)

        self._device_io(self._device.select_source, source_number)
        self._attr_selected_source = str(self._device.selected_source)

    def set_buzzer_muting(self, *, is_muted: bool) -> None:
        """Configure button muting."""
        self._device_io(self._device.set_buzzer_muting, is_muted)

    def set_led_timeout_seconds(self, led_timeout_seconds: int) -> None:
        """Configure LED timeout."""
        try:
            self._device_io(self._device.set_led_timeout_seconds, led_timeout_seconds)
        except ValueError as exception:
            msg = f"Invalid timeout setting '{led_timeout_seconds}'."
            LOGGER.warning(msg)
            raise TesmartApiClientError(msg) from exception

    def set_auto_input_detection(self, *, enable_detection: bool) -> None:
        """Configure auto input detection."""
        self._device_io(self._device.set_auto_input_detection, enable_detection)

    @property
    def state(self) -> TesmartApiState:
        """Current device state serialized to a dictionary."""
        if not self.is_connected:
            return self._DEFAULT_STATE

        return {
            TesmartApiStateKeys.INPUT_COUNT: self.input_count,
            TesmartApiStateKeys.OUTPUT_COUNT: self.output_count,
            TesmartApiStateKeys.SOURCE_LIST: self.source_list,
            TesmartApiStateKeys.SOURCE_SELECTED: self.selected_source,
            TesmartApiStateKeys.STATE: MediaPlayerState.ON,
        }

    @property
    def is_connected(self) -> bool:
        """Returns `true` if connection to device was successful; `false` otherwise."""
        return self._device is not None

    @property
    def input_count(self) -> int:
        """Returns the number of inputs the device supports."""
        return self._attr_input_count

    @property
    def output_count(self) -> int:
        """Returns the number of outputs the device supports."""
        return self._attr_output_count

    @property
    def selected_source(self) -> str:
        """Returns the currently selected source."""
        return self._attr_selected_source

    @property
    def source_list(self) -> list[str]:
        """Returns the list of selectable sources."""
        return self._attr_source_list

    @property
    def _device_url(self) -> str:
        # Builds device connection URL as required by `teeheesmart`
        if self._attr_device_url is None:
            self._attr_device_url = f"tcp://{self._ip_address}"
            if self._port is not None:
                self._attr_device_url = f"{self._attr_device_url}:{self._port}"

        return self._attr_device_url

    @property
    def _device(self) -> MediaSwitch:
        if self.__device is None:
            self.__device = self._device_io(
                get_media_switch,
                self._device_url,
                input_count=self._known_input_count,
            )

        return self.__device

    @staticmethod
    def _valid_input_count(input_count: int | None) -> int | None:
        if input_count is None:
            return None
        if (
            isinstance(input_count, int)
            and not isinstance(input_count, bool)
            and 1 <= input_count <= CONF_SOURCE_COUNT_MAX
        ):
            return input_count
        LOGGER.warning(
            "Ignoring saved input count %r; detecting it from the device instead",
            input_count,
        )
        return None

    def _device_io(self, target: Callable[..., _T], *args: Any, **kwargs: Any) -> _T:
        """Wrap all I/O operations so that errors are translated correctly."""
        try:
            result = target(*args, **kwargs)
        except OSError as exception:
            # Timeouts, refused connections, unreachable hosts, and DNS failures
            error_message = (
                f"Failed connecting to device at {self._device_url}: {exception}"
            )
            raise TesmartApiClientCommunicationError(error_message) from exception
        except Exception as exception:
            error_message = (
                f"Unknown error connecting to device at {self._device_url}: {exception}"
            )
            raise TesmartApiClientError(error_message) from exception

        return result
