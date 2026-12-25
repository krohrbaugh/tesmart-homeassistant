"""Tests for the media player."""

import asyncio
import logging
import threading
from contextlib import contextmanager
from datetime import timedelta
from http import HTTPStatus
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from homeassistant.components.media_player.const import (
    ATTR_INPUT_SOURCE,
    ATTR_INPUT_SOURCE_LIST,
    SERVICE_SELECT_SOURCE,
    MediaPlayerDeviceClass,
    MediaPlayerEntityFeature,
)
from homeassistant.components.media_player.const import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_ENTITY_ID,
    ATTR_ENTITY_PICTURE,
    ATTR_SUPPORTED_FEATURES,
    EVENT_LOGBOOK_ENTRY,
)
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import translation
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_capture_events, async_fire_time_changed

from custom_components.tesmart.artwork import render_tile
from custom_components.tesmart.const import (
    CONF_SCAN_INTERVAL_DEFAULT_SEC,
    CONF_SOURCE_ALIAS,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.common import MockConfigEntry, MockUser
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


async def _select_source(
    hass: HomeAssistant, source: str, context: Context | None = None
) -> None:
    await hass.services.async_call(
        MEDIA_PLAYER_DOMAIN,
        SERVICE_SELECT_SOURCE,
        {ATTR_ENTITY_ID: MEDIA_PLAYER, ATTR_INPUT_SOURCE: source},
        blocking=True,
        context=context,
    )
    await hass.async_block_till_done()


@contextmanager
def _slow_selection(
    fake_switch: FakeMediaSwitch,
) -> Generator[tuple[threading.Event, threading.Event]]:
    """
    Make the switch wait before changing input.

    Yields an event that is set once a change has started, and one to set to let
    it finish.
    """
    selecting, reply = threading.Event(), threading.Event()
    select_source = fake_switch.select_source

    def slow_select(source: int) -> None:
        selecting.set()
        reply.wait(timeout=5)
        select_source(source)

    with patch.object(fake_switch, "select_source", slow_select):
        yield selecting, reply


async def _cancel(task: asyncio.Task[None]) -> None:
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


def _attribute(hass: HomeAssistant, name: str) -> Any:
    state = hass.states.get(MEDIA_PLAYER)
    assert state is not None
    return state.attributes.get(name)


def _picture(hass: HomeAssistant) -> str | None:
    return _attribute(hass, ATTR_ENTITY_PICTURE)


async def test_is_a_receiver_that_only_selects_sources(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """Home Assistant shows source selection, and no playback or volume controls."""
    await _setup(hass, config_entry)

    assert _attribute(hass, ATTR_DEVICE_CLASS) == MediaPlayerDeviceClass.RECEIVER
    assert (
        _attribute(hass, ATTR_SUPPORTED_FEATURES)
        == MediaPlayerEntityFeature.SELECT_SOURCE
    )


async def test_select_source(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """Selecting a source sends it to the device and updates the state."""
    await _setup(hass, config_entry)

    await _select_source(hass, "3")

    assert ("select_source", 3) in fake_switch.calls
    assert _attribute(hass, ATTR_INPUT_SOURCE) == "3"


async def test_back_to_back_source_changes(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """Each change shows right away, even inside the refresh debounce window."""
    await _setup(hass, config_entry)

    for source in ("3", "2"):
        await _select_source(hass, source)

        assert _attribute(hass, ATTR_INPUT_SOURCE) == source


async def test_named_sources(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """Named inputs show their names; selecting by name or number both work."""
    hass.config_entries.async_update_entry(
        config_entry, options={CONF_SOURCE_ALIAS: {"1": "Desktop", "3": "Laptop"}}
    )
    await _setup(hass, config_entry)

    assert _attribute(hass, ATTR_INPUT_SOURCE) == "Desktop"
    assert _attribute(hass, ATTR_INPUT_SOURCE_LIST) == ["Desktop", "2", "Laptop", "4"]

    for source, expected in (("Laptop", 3), ("2", 2), ("3", 3)):
        await _select_source(hass, source)

        assert fake_switch.calls[-1] == ("select_source", expected)


async def test_unknown_source_raises(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """An unknown source name raises instead of failing silently."""
    await _setup(hass, config_entry)

    with pytest.raises(HomeAssistantError):
        await _select_source(hass, "Nope")


async def test_select_source_while_offline_raises_and_keeps_source(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """A failed selection raises HomeAssistantError and keeps the source shown."""
    await _setup(hass, config_entry)
    # No poll in between: Home Assistant skips commands to unavailable entities
    fake_switch.offline = True

    with pytest.raises(HomeAssistantError):
        await _select_source(hass, "3")

    assert _attribute(hass, ATTR_INPUT_SOURCE) == "1"


async def test_source_follows_input_changed_at_device(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """The next poll shows an input changed at the device, by name if it has one."""
    hass.config_entries.async_update_entry(
        config_entry, options={CONF_SOURCE_ALIAS: {"3": "Laptop"}}
    )
    await _setup(hass, config_entry)

    for source, expected in ((2, "2"), (3, "Laptop")):
        await _change_input(hass, fake_switch, source)

        assert _attribute(hass, ATTR_INPUT_SOURCE) == expected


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


async def test_logs_a_change_from_home_assistant_once(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """The entry has the alias and the action's context; a poll adds no other."""
    hass.config_entries.async_update_entry(
        config_entry, options={CONF_SOURCE_ALIAS: {"3": "Laptop"}}
    )
    await _setup(hass, config_entry)
    entries = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)
    context = Context()

    await _select_source(hass, "Laptop", context)
    await _change_input(hass, fake_switch, 3)

    assert len(entries) == 1
    assert entries[0].data == {
        "name": "TESmart",
        "message": "Source → Laptop",
        "entity_id": MEDIA_PLAYER,
    }
    assert entries[0].context is context


async def test_logs_overlapping_changes_with_their_own_causes(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """Two changes at the same time aren't blamed on the same action."""
    await _setup(hass, config_entry)
    entries = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)
    first, second = Context(), Context()

    with _slow_selection(fake_switch) as (selecting, reply):
        # Not tasks of `hass`, which `_select_source` waits for
        selection = asyncio.create_task(_select_source(hass, "2", first))
        await asyncio.to_thread(selecting.wait, 5)
        other_selection = asyncio.create_task(_select_source(hass, "3", second))
        # Time for the other action to reach the entity
        await asyncio.sleep(0.1)
        reply.set()
        await asyncio.gather(selection, other_selection)

    assert {entry.data["message"]: entry.context for entry in entries} == {
        "Source → 2": first,
        "Source → 3": second,
    }


async def test_logs_a_change_at_the_device_without_a_cause(
    hass: HomeAssistant,
    hass_admin_user: MockUser,
    config_entry: MockConfigEntry,
    fake_switch: FakeMediaSwitch,
) -> None:
    """A recent action isn't blamed for a change made outside Home Assistant."""
    await _setup(hass, config_entry)
    context = Context(user_id=hass_admin_user.id)
    await _select_source(hass, "3", context)
    entries = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)

    await _change_input(hass, fake_switch, 2)

    assert [entry.data["message"] for entry in entries] == ["Source → 2"]
    assert entries[0].context.id != context.id
    assert entries[0].context.user_id is None
    assert entries[0].context.parent_id is None


async def test_logs_nothing_when_the_input_has_not_changed(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """Setup, a reload, reconnecting and selecting the same input log nothing."""
    entries = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)
    await _setup(hass, config_entry)
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()

    await _select_source(hass, "1")
    for offline in (True, False):
        fake_switch.offline = offline
        await config_entry.runtime_data.async_refresh()

    assert entries == []


async def test_logs_nothing_when_the_input_becomes_known(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """Learning which input is selected isn't a change of input."""
    fake_switch.change_source_at_device(0)
    await _setup(hass, config_entry)
    entries = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)

    await _change_input(hass, fake_switch, 2)

    assert entries == []


async def test_logs_nothing_when_selecting_fails(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """A failed selection isn't logged as a change."""
    await _setup(hass, config_entry)
    entries = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)
    fake_switch.offline = True

    with pytest.raises(HomeAssistantError):
        await _select_source(hass, "3")

    assert entries == []


@pytest.mark.parametrize(
    ("language", "expected"), [("de", "Quelle → 3"), ("not-a-language", "Source → 3")]
)
async def test_log_entry_uses_the_translated_word_for_source(
    hass: HomeAssistant, config_entry: MockConfigEntry, language: str, expected: str
) -> None:
    """The word comes from Home Assistant, in its system language."""
    await _setup(hass, config_entry)
    hass.config.language = language
    if language == "de":
        await translation.async_load_integrations(hass, {MEDIA_PLAYER_DOMAIN})
    entries = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)

    await _select_source(hass, "3")

    assert [entry.data["message"] for entry in entries] == [expected]


async def test_overlapping_poll_does_not_bring_back_the_old_input(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """A poll that began before a selection can't undo it or log a change."""
    await _setup(hass, config_entry)
    entries = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)
    polling, reply = threading.Event(), threading.Event()

    def slow_update() -> None:
        source = fake_switch.selected_source
        polling.set()
        reply.wait(timeout=5)
        fake_switch.change_source_at_device(source)

    with patch.object(fake_switch, "update", slow_update):
        poll = hass.async_create_task(config_entry.runtime_data.async_refresh())
        await asyncio.to_thread(polling.wait, 5)
        selection = asyncio.create_task(_select_source(hass, "3"))
        # Time for the selection to reach the switch, if nothing holds it back
        await asyncio.sleep(0.1)
        reply.set()
        await asyncio.gather(poll, selection)

    assert _attribute(hass, ATTR_INPUT_SOURCE) == "3"
    assert [entry.data["message"] for entry in entries] == ["Source → 3"]


async def test_change_after_a_cancelled_one_waits_for_it(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """Restarting a script during a change doesn't run two changes at once."""
    await _setup(hass, config_entry)

    with _slow_selection(fake_switch) as (selecting, reply):
        cancelled = asyncio.create_task(_select_source(hass, "2"))
        await asyncio.to_thread(selecting.wait, 5)
        await _cancel(cancelled)
        selecting.clear()
        selection = asyncio.create_task(_select_source(hass, "3"))
        # Time for the selection to reach the switch, if nothing holds it back
        await asyncio.sleep(0.1)
        overlapped = selecting.is_set()
        reply.set()
        await selection

    assert not overlapped
    assert fake_switch.calls == [("select_source", 2), ("select_source", 3)]
    assert _attribute(hass, ATTR_INPUT_SOURCE) == "3"


async def test_change_cancelled_after_it_started_is_shown(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """Stopping a script during a change shows the new input without a poll."""
    await _setup(hass, config_entry)

    with _slow_selection(fake_switch) as (selecting, reply):
        selection = asyncio.create_task(_select_source(hass, "3"))
        await asyncio.to_thread(selecting.wait, 5)
        await _cancel(selection)
        reply.set()
        await hass.async_block_till_done()

    assert _attribute(hass, ATTR_INPUT_SOURCE) == "3"


async def test_change_cancelled_before_it_started_is_dropped(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """Stopping a script that is waiting for another change sends nothing."""
    await _setup(hass, config_entry)

    with _slow_selection(fake_switch) as (selecting, reply):
        selection = asyncio.create_task(_select_source(hass, "2"))
        await asyncio.to_thread(selecting.wait, 5)
        waiting = asyncio.create_task(_select_source(hass, "3"))
        # Time for the other action to start waiting
        await asyncio.sleep(0.1)
        await _cancel(waiting)
        reply.set()
        await selection
        await hass.async_block_till_done()

    assert fake_switch.calls == [("select_source", 2)]


async def test_change_that_fails_after_it_was_cancelled_is_logged(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_switch: FakeMediaSwitch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The failure is one warning, not an unhandled exception."""
    await _setup(hass, config_entry)
    caplog.clear()

    with _slow_selection(fake_switch) as (selecting, reply):
        selection = asyncio.create_task(_select_source(hass, "3"))
        await asyncio.to_thread(selecting.wait, 5)
        await _cancel(selection)
        fake_switch.offline = True
        reply.set()
        await hass.async_block_till_done()

    problems = [
        record for record in caplog.records if record.levelno >= logging.WARNING
    ]
    assert len(problems) == 1
    assert problems[0].levelno == logging.WARNING
    assert "failed after the action was cancelled" in problems[0].getMessage()
