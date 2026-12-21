"""Tests for the media player's artwork."""

from datetime import timedelta
from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from homeassistant.const import ATTR_ENTITY_PICTURE
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.tesmart.artwork import render_tile
from custom_components.tesmart.const import (
    CONF_SCAN_INTERVAL_DEFAULT_SEC,
    CONF_SOURCE_ALIAS,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.common import MockConfigEntry
    from pytest_homeassistant.typing import ClientSessionGenerator

    from .conftest import FakeMediaSwitch

MEDIA_PLAYER = "media_player.tesmart"

pytestmark = pytest.mark.usefixtures("mock_get_media_switch")


async def _setup(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def _change_input(
    hass: HomeAssistant, fake_switch: FakeMediaSwitch, source: int
) -> None:
    fake_switch.change_source_at_device(source)
    async_fire_time_changed(
        hass, dt_util.utcnow() + timedelta(seconds=CONF_SCAN_INTERVAL_DEFAULT_SEC + 1)
    )
    await hass.async_block_till_done(wait_background_tasks=True)


def _picture(hass: HomeAssistant) -> str | None:
    state = hass.states.get(MEDIA_PLAYER)
    assert state is not None
    return state.attributes.get(ATTR_ENTITY_PICTURE)


async def test_picture_is_the_tile_for_the_active_input(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Home Assistant serves the tile, with the alias, as an SVG."""
    hass.config_entries.async_update_entry(
        config_entry, options={CONF_SOURCE_ALIAS: {"1": "R&D <Lab>"}}
    )
    await _setup(hass, config_entry)

    picture = _picture(hass)
    assert picture is not None
    client = await hass_client_no_auth()
    response = await client.get(picture)

    assert response.status == HTTPStatus.OK
    assert response.content_type == "image/svg+xml"
    assert await response.read() == render_tile(1, "R&D <Lab>")


async def test_picture_changes_with_the_input(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """Each input has its own picture URL, so clients don't show a cached one."""
    await _setup(hass, config_entry)
    first = _picture(hass)

    await _change_input(hass, fake_switch, 2)
    second = _picture(hass)
    await _change_input(hass, fake_switch, 1)

    assert first is not None
    assert second is not None
    assert first != second
    assert _picture(hass) == first


async def test_picture_changes_with_the_alias(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Naming the active input updates the picture."""
    await _setup(hass, config_entry)
    before = _picture(hass)

    hass.config_entries.async_update_entry(
        config_entry, options={CONF_SOURCE_ALIAS: {"1": "Mac"}}
    )
    # Saving the options flow reloads the entry
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    after = _picture(hass)

    assert before is not None
    assert after is not None
    assert before.partition("cache=")[2] != after.partition("cache=")[2]
    client = await hass_client()
    assert await (await client.get(after)).read() == render_tile(1, "Mac")


async def test_no_picture_when_the_input_is_unknown(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    fake_switch: FakeMediaSwitch,
) -> None:
    """Home Assistant shows its own placeholder until the input is known."""
    fake_switch.change_source_at_device(0)
    await _setup(hass, config_entry)

    assert _picture(hass) is None
    client = await hass_client()
    response = await client.get(f"/api/media_player_proxy/{MEDIA_PLAYER}")
    assert response.status == HTTPStatus.NOT_FOUND
