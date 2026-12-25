"""Synchronous TESmart API client."""

from typing import (
    TYPE_CHECKING,
    Any,
    Final,
    TypedDict,
    TypeVar,
    final,
)

from homeassistant.components.media_player.const import MediaPlayerState
from teeheesmart import MAX_INPUT_COUNT, MediaSwitch, get_media_switch

from .const import LOGGER

if TYPE_CHECKING:
    from collections.abc import Callable

    from teeheesmart import Buzzer, LedTimeout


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

    def __init__(
        self,
        ip_address: str,
        port: int | None = None,
        input_count: int | None = None,
        timeout_sec: float | None = None,
    ) -> None:
        """
        Initialize client.

        `input_count` is the number of inputs, if already known. Passing it
        skips detection, which visibly switches the connected displays. A
        value outside the supported range is ignored, and detection runs.

        `timeout_sec` limits each attempt to connect, and each reply. Without it,
        `teeheesmart` uses its default.
        """
        self._ip_address = ip_address
        self._port = port
        self._known_input_count = self._valid_input_count(input_count)
        self._timeout_sec = timeout_sec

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

        self._device_io(self._device.select_source, source_number)
        self._attr_selected_source = str(self._device.selected_source)

    def set_buzzer(self, buzzer: Buzzer) -> None:
        """Mute or unmute the buzzer."""
        self._device_io(self._device.set_buzzer, buzzer)

    def set_led_timeout(self, led_timeout: LedTimeout) -> None:
        """Set how long the LEDs stay on."""
        self._device_io(self._device.set_led_timeout, led_timeout)

    @property
    def state(self) -> TesmartApiState:
        """Current device state serialized to a dictionary."""
        return {
            TesmartApiStateKeys.INPUT_COUNT: self.input_count,
            TesmartApiStateKeys.OUTPUT_COUNT: self.output_count,
            TesmartApiStateKeys.SOURCE_LIST: self.source_list,
            TesmartApiStateKeys.SOURCE_SELECTED: self.selected_source,
            TesmartApiStateKeys.STATE: MediaPlayerState.ON,
        }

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
                timeout_sec=self._timeout_sec,
            )

        return self.__device

    @staticmethod
    def _valid_input_count(input_count: int | None) -> int | None:
        if input_count is None:
            return None
        if (
            isinstance(input_count, int)
            and not isinstance(input_count, bool)
            and 1 <= input_count <= MAX_INPUT_COUNT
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
            # Timeouts, refused connections, unreachable hosts, DNS failures, and
            # a device that didn't change to the requested input
            error_message = (
                f"Failed communicating with device at {self._device_url}: {exception}"
            )
            raise TesmartApiClientCommunicationError(error_message) from exception
        except ValueError as exception:
            # `teeheesmart` rejected a value, such as an input the device lacks
            error_message = (
                f"Invalid value for device at {self._device_url}: {exception}"
            )
            raise TesmartApiClientError(error_message) from exception
        except Exception as exception:
            error_message = (
                f"Unknown error connecting to device at {self._device_url}: {exception}"
            )
            raise TesmartApiClientError(error_message) from exception

        return result
