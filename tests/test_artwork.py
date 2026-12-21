"""Tests for the generated input artwork."""

import re
from xml.etree import ElementTree as ET

import pytest

from custom_components.tesmart.artwork import render_tile
from custom_components.tesmart.const import CONF_SOURCE_COUNT_MAX

SVG = "{http://www.w3.org/2000/svg}"
MIN_TEXT_CONTRAST = 4.5  # WCAG AA


def _parse(tile: bytes) -> ET.Element:
    return ET.fromstring(tile)  # noqa: S314 - our own output


def _lines(tile: bytes) -> list[str]:
    return [text.text or "" for text in _parse(tile).iter(f"{SVG}text")]


def _font_sizes(tile: bytes) -> list[int]:
    return [int(text.attrib["font-size"]) for text in _parse(tile).iter(f"{SVG}text")]


def _colors(tile: bytes) -> tuple[str, ...]:
    return tuple(stop.attrib["stop-color"] for stop in _parse(tile).iter(f"{SVG}stop"))


def _contrast_with_white(color: str) -> float:
    channels = [int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
    red, green, blue = (
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4  # noqa: PLR2004
        for value in channels
    )
    return 1.05 / (0.2126 * red + 0.7152 * green + 0.0722 * blue + 0.05)


def test_alias_is_the_main_text_with_the_number_below() -> None:
    """The alias is larger than, and above, the input number."""
    tile = render_tile(2, "Mac")

    assert _lines(tile) == ["Mac", "2"]
    alias, number = _parse(tile).iter(f"{SVG}text")
    assert int(alias.attrib["y"]) < int(number.attrib["y"])


@pytest.mark.parametrize("alias", [None, "", "   "])
def test_without_an_alias_shows_a_large_number(alias: str | None) -> None:
    """Only the input number shows, larger than an alias would be."""
    tile = render_tile(12, alias)

    assert _lines(tile) == ["12"]
    assert _font_sizes(tile)[0] > _font_sizes(render_tile(12, "Mac"))[0]


@pytest.mark.parametrize("alias", ["Apple TV 4K", "PlayStation 5"])
def test_medium_alias_shrinks_on_one_line(alias: str) -> None:
    """An alias that almost fits gets a smaller font."""
    tile = render_tile(1, alias)

    assert _lines(tile) == [alias, "1"]
    assert _font_sizes(tile)[0] < _font_sizes(render_tile(1, "Mac"))[0]


def test_long_alias_splits_over_two_lines() -> None:
    """A longer alias splits at the space that balances the lines."""
    assert _lines(render_tile(3, "Living Room Gaming PC")) == [
        "Living Room",
        "Gaming PC",
        "3",
    ]


@pytest.mark.parametrize(
    "alias",
    [
        "The Extremely Long Name Of An Old Retro Console In The Basement",
        "Supercalifragilisticexpialidocious",
        "客厅里的非常非常非常长的游戏机名称",
    ],
)
def test_alias_that_cannot_fit_is_cut(alias: str) -> None:
    """An alias that doesn't fit at the smallest size ends in an ellipsis."""
    *alias_lines, number = _lines(render_tile(4, alias))

    assert number == "4"
    assert len(alias_lines) <= 2  # noqa: PLR2004
    assert alias_lines[-1].endswith("…")
    assert alias.startswith(" ".join(alias_lines).removesuffix("…"))


@pytest.mark.parametrize("alias", ["R&D <Lab>", "\"A\" & 'B'", "</text><script>"])
def test_special_characters_are_escaped(alias: str) -> None:
    """Markup in an alias shows as text and adds no elements."""
    tile = render_tile(1, alias)

    assert " ".join(_lines(tile)[:-1]) == alias
    assert [element.tag for element in _parse(tile).iter()] == [
        element.tag for element in _parse(render_tile(1, "Mac")).iter()
    ]


def test_characters_not_allowed_in_xml_are_dropped() -> None:
    """Control characters, lone surrogates and noncharacters are left out."""
    assert _lines(render_tile(1, "M\x00a\x1b\ud800c\uffff")) == ["Mac", "1"]


def test_whitespace_is_collapsed() -> None:
    """Line breaks and repeated spaces become single spaces."""
    assert _lines(render_tile(1, "  My \n\t Mac ")) == ["My Mac", "1"]


def test_each_input_has_its_own_color() -> None:
    """No two inputs share a color, and the alias doesn't change it."""
    inputs = range(1, CONF_SOURCE_COUNT_MAX + 1)

    assert len({_colors(render_tile(number)) for number in inputs}) == len(inputs)
    assert _colors(render_tile(5)) == _colors(render_tile(5, "Mac"))


@pytest.mark.parametrize("number", range(1, CONF_SOURCE_COUNT_MAX + 1))
def test_white_text_is_readable_on_every_color(number: int) -> None:
    """Both ends of the gradient contrast enough with white text."""
    for color in _colors(render_tile(number)):
        assert re.fullmatch(r"#[0-9a-f]{6}", color)
        assert _contrast_with_white(color) >= MIN_TEXT_CONTRAST
