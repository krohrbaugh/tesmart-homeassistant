"""
Generated artwork for the active input.

The tile is an SVG, so it needs no image files or imaging library. It sticks to
basic shapes and text, because the native SVG decoders in phone apps support
less than browsers do. The text's drop shadow is the one exception.
"""

import unicodedata
from html import escape
from typing import Final

ARTWORK_CONTENT_TYPE: Final = "image/svg+xml"

# One gradient per input: the color at the top left and at the bottom right.
# Every color is dark enough for white text.
_GRADIENTS: Final = (
    ("#1565c0", "#0d3c7a"),  # blue
    ("#6a1b9a", "#3c0f59"),  # purple
    ("#00796b", "#00443c"),  # teal
    ("#c62828", "#7a1717"),  # red
    ("#ad5a00", "#683600"),  # orange
    ("#303f9f", "#1a2360"),  # indigo
    ("#2e7d32", "#19471c"),  # green
    ("#ad1457", "#660b33"),  # pink
    ("#00727d", "#00424a"),  # cyan
    ("#6d4c41", "#3e2b25"),  # brown
    ("#4a5fc1", "#2a3877"),  # periwinkle
    ("#666e00", "#3b4000"),  # olive
    ("#546e7a", "#2f3e45"),  # blue gray
    ("#8e24aa", "#521462"),  # violet
    ("#a1452a", "#5e2716"),  # rust
    ("#424242", "#212121"),  # gray
)

# The "input" icon from Google's Material Symbols, on a 24 x 24 grid
# https://github.com/google/material-design-icons (Apache License 2.0)
_ICON_PATH: Final = (
    "M4 20q-.825 0-1.413-.588T2 18v-3h2v3h16V6H4v3H2V6q0-.825.588-1.413T4 4h16"
    "q.825 0 1.413.588T22 6v12q0 .825-.588 1.413T20 20H4Z"
    "m7.5-3.5l-1.4-1.45L12.175 13H2v-2h10.175L10.1 8.95l1.4-1.45L16 12l-4.5 4.5Z"
)

_FONT_FAMILY: Final = "Roboto, Helvetica, Arial, sans-serif"

# Sizes are in the tile's own units; the tile is 240 x 240
_TEXT_WIDTH: Final = 164  # inside the icon's outline
_ONE_LINE_MAX_SIZE: Final = 36
_ONE_LINE_MIN_SIZE: Final = 24  # below this, two lines are easier to read
_TWO_LINE_MAX_SIZE: Final = 28
_MIN_SIZE: Final = 18

_ELLIPSIS: Final = "…"

# Estimated character widths, as a fraction of the font size. The viewer's font
# is unknown, so these are on the wide side for the fonts in `_FONT_FAMILY`.
_NARROW_CHARS: Final = frozenset(" !'(),-./:;I[]`fijlrt|")
_WIDE_CHARS: Final = frozenset("%&@MWmw")
_NARROW: Final = 0.36
_REGULAR: Final = 0.6
_UPPERCASE: Final = 0.7
_WIDE: Final = 0.94
_FULL_WIDTH: Final = 1.1  # such as Chinese characters and most emoji


def render_tile(source: int, alias: str | None = None) -> bytes:
    """
    Return the SVG tile for an input.

    Shows the alias with the input number below it, or just a large input
    number without an alias.
    """
    start, end = _GRADIENTS[(source - 1) % len(_GRADIENTS)]
    lines, size = _fit(_clean(alias or ""))

    match lines:
        case []:
            text = _text(str(source), y=162, size=130, weight=700)
        case [line]:
            text = _text(line, y=125, size=size) + _number(source, y=182, size=42)
        case _:
            text = (
                _text(lines[0], y=97, size=size)
                + _text(lines[1], y=130, size=size)
                + _number(source, y=180, size=38)
            )

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="480"'
        ' viewBox="0 0 240 240">'
        "<defs>"
        '<linearGradient id="background" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{start}"/>'
        f'<stop offset="1" stop-color="{end}"/>'
        "</linearGradient>"
        '<filter id="shadow" filterUnits="userSpaceOnUse"'
        ' x="0" y="0" width="240" height="240">'
        '<feDropShadow dx="0" dy="2" stdDeviation="3"'
        ' flood-color="#000" flood-opacity="0.6"/>'
        "</filter>"
        "</defs>"
        '<rect width="240" height="240" fill="url(#background)"/>'
        '<path transform="translate(-5 -5) scale(10.4167)"'
        f' fill="#fff" fill-opacity="0.1" d="{_ICON_PATH}"/>'
        f'<g filter="url(#shadow)" fill="#fff" text-anchor="middle"'
        f' font-family="{_FONT_FAMILY}">{text}</g>'
        "</svg>"
    ).encode()


def _text(text: str, *, y: int, size: int, weight: int = 600) -> str:
    return (
        f'<text x="120" y="{y}" font-size="{size}" font-weight="{weight}">'
        f"{escape(text)}</text>"
    )


def _number(source: int, *, y: int, size: int) -> str:
    return (
        f'<text x="120" y="{y}" font-size="{size}" font-weight="500"'
        f' fill-opacity="0.8">{source}</text>'
    )


def _clean(alias: str) -> str:
    """Collapse whitespace and drop characters that XML does not allow."""
    return "".join(
        char
        for char in " ".join(alias.split())
        if unicodedata.category(char) not in {"Cc", "Cs"} and char not in "\ufffe\uffff"
    )


def _fit(alias: str) -> tuple[list[str], int]:
    """Split the alias into at most two lines and return them with a font size."""
    if not alias:
        return [], 0

    one_line_size = _size_for([alias], _ONE_LINE_MAX_SIZE)
    if one_line_size >= _ONE_LINE_MIN_SIZE:
        return [alias], one_line_size

    words = alias.split(" ")
    splits = [
        [" ".join(words[:index]), " ".join(words[index:])]
        for index in range(1, len(words))
    ]
    if splits:
        lines = min(splits, key=lambda split: max(map(_width, split)))
        two_line_size = _size_for(lines, _TWO_LINE_MAX_SIZE)
        if two_line_size >= max(one_line_size, _MIN_SIZE):
            return lines, two_line_size

    if one_line_size >= _MIN_SIZE:
        return [alias], one_line_size

    # Too long even at the smallest size: fill the first line, cut the second
    max_width = _TEXT_WIDTH / _MIN_SIZE
    fitting = [split for split in splits if _width(split[0]) <= max_width]
    if fitting:
        first, rest = fitting[-1]
        return [first, _truncate(rest, max_width)], _MIN_SIZE
    return [_truncate(alias, max_width)], _MIN_SIZE


def _size_for(lines: list[str], max_size: int) -> int:
    """Return the largest font size, up to `max_size`, at which the lines fit."""
    return min(max_size, int(_TEXT_WIDTH / max(map(_width, lines))))


def _truncate(text: str, max_width: float) -> str:
    if _width(text) <= max_width:
        return text
    while text and _width(text + _ELLIPSIS) > max_width:
        text = text[:-1]
    return text.rstrip() + _ELLIPSIS


def _width(text: str) -> float:
    """Estimate the width of the text, as a multiple of the font size."""
    return sum(map(_char_width, text))


def _char_width(char: str) -> float:
    if unicodedata.east_asian_width(char) in {"F", "W"}:
        return _FULL_WIDTH
    if char in _NARROW_CHARS:
        return _NARROW
    if char in _WIDE_CHARS or char == _ELLIPSIS:
        return _WIDE
    return _UPPERCASE if char.isupper() else _REGULAR
