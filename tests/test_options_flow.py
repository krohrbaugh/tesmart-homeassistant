"""Tests for the options flow: polling interval and source names."""
from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.components.media_player.const import (
    ATTR_INPUT_SOURCE,
    DOMAIN as MEDIA_PLAYER_DOMAIN,
    SERVICE_SELECT_SOURCE,
)
from homeassistant.const import ATTR_ENTITY_ID, CONF_SCAN_INTERVAL
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError

from custom_components.tesmart.const import (
    CONF_FORM_ERRORS,
    CONF_SOURCE_ALIAS,
    CONF_SCAN_INTERVAL_DEFAULT_SEC
)

ENTITY_ID = "media_player.desk_kvm"


async def _setup(hass, config_entry):
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def test_default_scan_interval(hass, config_entry, mock_get_media_switch):
    """Without options the coordinator polls at the default interval."""
    await _setup(hass, config_entry)

    assert config_entry.runtime_data.update_interval == timedelta(
        seconds=CONF_SCAN_INTERVAL_DEFAULT_SEC
    )


async def test_options_flow_saves_names_and_interval(
    hass, config_entry, mock_get_media_switch
):
    """Options store named inputs only, and reload with the new interval."""
    await _setup(hass, config_entry)

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    # One field per input reported by the four-input fake, plus the interval
    # assert len(result["data_schema"].schema) == 2

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SCAN_INTERVAL: 10.0,
            CONF_SOURCE_ALIAS: {
                "1": " Desktop ",
                "3": "Laptop",
            }
        },
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options[CONF_SCAN_INTERVAL] == 10
    assert config_entry.options[CONF_SOURCE_ALIAS] == {
        "1": "Desktop",
        "3": "Laptop"
    }
    assert config_entry.runtime_data.update_interval == timedelta(seconds=10)


@pytest.mark.parametrize(
    "names",
    [
        {"1": "PC", "2": "PC"},
        {"1": "2"},
        {"1": " 3 "},
    ],
)
async def test_options_flow_rejects_ambiguous_names(
    hass, config_entry, mock_get_media_switch, names
):
    """A name may not repeat another name or another input's number."""
    await _setup(hass, config_entry)

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 30, CONF_SOURCE_ALIAS: names}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_FORM_ERRORS: CONF_SOURCE_ALIAS}


async def test_named_sources(hass, config_entry, fake_switch, mock_get_media_switch):
    """Named inputs show their names; selecting by name or number both work."""
    hass.config_entries.async_update_entry(
        config_entry, options={CONF_SOURCE_ALIAS: {
            "1": "Desktop", "3": "Laptop"}}
    )
    await _setup(hass, config_entry)

    state = hass.states.get(ENTITY_ID)
    assert state.attributes["source"] == "Desktop"
    assert state.attributes["source_list"] == ["Desktop", "2", "Laptop", "4"]

    for source, expected in (("Laptop", 3), ("2", 2)):
        await hass.services.async_call(
            MEDIA_PLAYER_DOMAIN,
            SERVICE_SELECT_SOURCE,
            {ATTR_ENTITY_ID: ENTITY_ID, ATTR_INPUT_SOURCE: source},
            blocking=True,
        )
        assert fake_switch.calls[-1] == ("select_source", expected)


async def test_unknown_source_raises(hass, config_entry, mock_get_media_switch):
    """An unknown source name raises instead of failing silently."""
    await _setup(hass, config_entry)

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            MEDIA_PLAYER_DOMAIN,
            SERVICE_SELECT_SOURCE,
            {ATTR_ENTITY_ID: ENTITY_ID, ATTR_INPUT_SOURCE: "Nope"},
            blocking=True,
        )
