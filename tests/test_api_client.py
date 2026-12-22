"""Tests for the API client."""

from typing import TYPE_CHECKING

import pytest

from custom_components.tesmart.api import TesmartApiClient, TesmartApiClientError

if TYPE_CHECKING:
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

    with pytest.raises(TesmartApiClientError, match=f"Invalid source '{source}'"):
        client.select_source(source)

    assert fake_switch.calls == []
    assert client.selected_source == "2"
