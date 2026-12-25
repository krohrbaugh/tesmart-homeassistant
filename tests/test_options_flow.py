"""Tests for the options flow: polling interval and source names."""

from datetime import timedelta
from typing import TYPE_CHECKING, Any

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.data_entry_flow import FlowResultType
from teeheesmart import MAX_INPUT_COUNT

from custom_components.tesmart.const import (
    CONF_INPUT_COUNT,
    CONF_SCAN_INTERVAL_DEFAULT_SEC,
    CONF_SOURCE_ALIAS,
)

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.common import MockConfigEntry


pytestmark = pytest.mark.usefixtures("mock_get_media_switch")


async def _setup(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def test_default_scan_interval(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """Without options the coordinator polls at the default interval."""
    await _setup(hass, config_entry)

    assert config_entry.runtime_data.update_interval == timedelta(
        seconds=CONF_SCAN_INTERVAL_DEFAULT_SEC
    )


async def test_options_flow_saves_names_and_interval(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """Options store named inputs only, and reload with the new interval."""
    expected_scan_interval: int = 10
    expected_source_alias_map = {
        "1": "Desktop",
        "3": "Laptop",
    }

    await _setup(hass, config_entry)
    coordinator = config_entry.runtime_data

    result = await hass.config_entries.options.async_init(config_entry.entry_id)

    assert result.get("type") == FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SCAN_INTERVAL: 10.0,
            CONF_SOURCE_ALIAS: {
                "1": " Desktop ",
                "3": "Laptop",
            },
        },
    )
    await hass.async_block_till_done()

    assert result.get("type") == FlowResultType.CREATE_ENTRY
    assert config_entry.options[CONF_SCAN_INTERVAL] == expected_scan_interval
    assert config_entry.options[CONF_SOURCE_ALIAS] == expected_source_alias_map
    # Saving reloads the entry, which sets up a new coordinator
    assert config_entry.state is ConfigEntryState.LOADED
    assert config_entry.runtime_data is not coordinator
    assert config_entry.runtime_data.update_interval == timedelta(seconds=10)


@pytest.mark.parametrize(
    "names",
    [
        {"1": "PC", "2": "PC"},
        {"1": "2"},
        {"1": " 3 "},
        # The switch has 4 inputs, but could be replaced by one with more
        {"1": "5"},
        {"1": "16"},
    ],
)
async def test_options_flow_rejects_ambiguous_names(
    hass: HomeAssistant, config_entry: MockConfigEntry, names: dict[str, str]
) -> None:
    """A name may not repeat another name or another input's number."""
    await _setup(hass, config_entry)

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 30, CONF_SOURCE_ALIAS: names}
    )

    assert result.get("type") == FlowResultType.FORM
    result_errors = result.get("errors")
    assert result_errors == {CONF_SOURCE_ALIAS: CONF_SOURCE_ALIAS}


@pytest.mark.parametrize(
    ("saved", "expected"),
    [
        ({CONF_INPUT_COUNT: 8}, 8),
        ({}, MAX_INPUT_COUNT),
        ({CONF_INPUT_COUNT: 99}, MAX_INPUT_COUNT),
    ],
    ids=["saved_count", "no_saved_count", "invalid_saved_count"],
)
async def test_options_flow_opens_while_offline(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_get_media_switch: MagicMock,
    saved: dict[str, Any],
    expected: int,
) -> None:
    """The form has a name for each saved input, or for as many as there can be."""
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, **saved}
    )
    mock_get_media_switch.side_effect = ConnectionRefusedError("refused")
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_RETRY

    result = await hass.config_entries.options.async_init(config_entry.entry_id)

    assert result.get("type") == FlowResultType.FORM
    data_schema = result.get("data_schema")
    assert data_schema is not None
    names = data_schema.schema[CONF_SOURCE_ALIAS].schema.schema
    assert list(names) == [str(number) for number in range(1, expected + 1)]
