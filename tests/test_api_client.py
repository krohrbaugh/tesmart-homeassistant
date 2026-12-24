"""Tests for the API client."""

from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest

from custom_components.tesmart.api import (
    TesmartApiClient,
    TesmartApiClientCommunicationError,
    TesmartApiClientError,
)

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from .conftest import FakeMediaSwitch

pytestmark = pytest.mark.usefixtures("mock_get_media_switch")


@pytest.fixture
def client() -> TesmartApiClient:
    """Return a client that has read the state of the fake four-input switch."""
    client = TesmartApiClient("10.0.0.5")
    client.refresh_state()
    return client


@pytest.mark.parametrize("source", ["1", "4"])
def test_select_source_sends_first_and_last_input(
    client: TesmartApiClient, fake_switch: FakeMediaSwitch, source: str
) -> None:
    """Both ends of the device's input range are valid."""
    client.select_source(source)

    assert fake_switch.calls == [("select_source", int(source))]
    assert client.selected_source == source


@pytest.mark.parametrize("source", ["5", "9", "0", "-1"])
def test_select_source_out_of_range_raises(
    client: TesmartApiClient, fake_switch: FakeMediaSwitch, source: str
) -> None:
    """An input the device doesn't have raises, and nothing is sent."""
    fake_switch.change_source_at_device(2)
    client.refresh_state()

    with pytest.raises(TesmartApiClientError) as exc_info:
        client.select_source(source)

    assert str(exc_info.value) == (
        "Invalid value for device at tcp://10.0.0.5: source must be between 1 and "
        f"4, inclusive. Received: {source}"
    )

    assert fake_switch.calls == []
    assert client.selected_source == "2"


def test_select_source_that_is_not_a_number_raises(
    client: TesmartApiClient, fake_switch: FakeMediaSwitch
) -> None:
    """A name raises, and nothing is sent; the client doesn't know aliases."""
    with pytest.raises(TesmartApiClientError, match="'Nope'"):
        client.select_source("Nope")

    assert fake_switch.calls == []


@pytest.mark.parametrize(
    ("port", "url"),
    [(None, "tcp://10.0.0.5"), (5000, "tcp://10.0.0.5:5000")],
)
def test_connects_with_and_without_port(
    mock_get_media_switch: MagicMock, port: int | None, url: str
) -> None:
    """The port is only part of the device URL when it is set."""
    TesmartApiClient("10.0.0.5", port).refresh_state()

    mock_get_media_switch.assert_called_once_with(url, input_count=None)


@pytest.mark.parametrize("input_count", [1, 16])
def test_known_input_count_skips_detection(
    mock_get_media_switch: MagicMock, input_count: int
) -> None:
    """A count in the supported range is passed on, so detection is skipped."""
    TesmartApiClient("10.0.0.5", input_count=input_count).refresh_state()

    mock_get_media_switch.assert_called_once_with(
        "tcp://10.0.0.5", input_count=input_count
    )


@pytest.mark.parametrize("input_count", [0, 17, -1, "4", True])
def test_invalid_input_count_is_ignored(
    mock_get_media_switch: MagicMock, input_count: Any
) -> None:
    """A count that isn't a whole number from 1 to 16 is detected instead."""
    TesmartApiClient("10.0.0.5", input_count=input_count).refresh_state()

    mock_get_media_switch.assert_called_once_with("tcp://10.0.0.5", input_count=None)


@pytest.mark.parametrize(
    ("side_effect", "error"),
    [
        (ConnectionRefusedError("refused"), TesmartApiClientCommunicationError),
        (TimeoutError("timed out"), TesmartApiClientCommunicationError),
        (ValueError("bad url"), TesmartApiClientError),
        (RuntimeError("unexpected"), TesmartApiClientError),
    ],
)
def test_connection_errors_are_translated(
    mock_get_media_switch: MagicMock,
    side_effect: Exception,
    error: type[TesmartApiClientError],
) -> None:
    """Only network failures are communication errors; the config flow relies on it."""
    mock_get_media_switch.side_effect = side_effect

    with pytest.raises(TesmartApiClientError) as exc_info:
        TesmartApiClient("10.0.0.5").refresh_state()

    # `raises` accepts subclasses, so check the exact type
    assert exc_info.type is error


def test_connection_lost_after_connecting_raises(
    client: TesmartApiClient, fake_switch: FakeMediaSwitch
) -> None:
    """A command that can't reach the device raises and keeps the source."""
    fake_switch.offline = True

    with pytest.raises(TesmartApiClientCommunicationError):
        client.select_source("3")

    assert client.selected_source == "1"


def test_input_change_that_the_device_ignores_raises(
    client: TesmartApiClient, fake_switch: FakeMediaSwitch
) -> None:
    """The error gives teeheesmart's reason, and doesn't blame the connection."""
    reason = "Switch didn't change to input 3. Input 1 is selected"

    with (
        patch.object(fake_switch, "select_source", side_effect=OSError(reason)),
        pytest.raises(TesmartApiClientCommunicationError) as exc_info,
    ):
        client.select_source("3")

    assert str(exc_info.value) == (
        f"Failed communicating with device at tcp://10.0.0.5: {reason}"
    )
    assert client.selected_source == "1"
