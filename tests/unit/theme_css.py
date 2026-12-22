# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Read the CSS variables of both themes and compute WCAG contrast ratios.

The variables come from app/static/css/tokens.css (design system) and app.css (the app's
own ones). Light: the `:root, [data-theme="light"]` blocks; dark: the light ones overridden
by the `[data-theme="dark"]` blocks. `var(--x)` references are resolved; translucent colors
(rgba) are composited over the theme's surface unless an explicit base is given.
"""

import re
from functools import cache
from pathlib import Path

CSS_DIR = Path(__file__).parents[2] / "app/static/css"
THEMES = ("light", "dark")

RGB = tuple[float, float, float]

_BLOCK = re.compile(r"([^{}]+)\{([^{}]*)\}")
_DECLARATION = re.compile(r"--([\w-]+)\s*:\s*([^;]+);")


def _blocks(selector_test) -> dict[str, str]:  # type: ignore[no-untyped-def]
    found: dict[str, str] = {}
    for name in ("tokens.css", "app.css"):
        css = re.sub(r"/\*.*?\*/", "", (CSS_DIR / name).read_text("utf-8"), flags=re.S)
        for selector, body in _BLOCK.findall(css):
            if selector_test(" ".join(selector.split())):
                found.update(_DECLARATION.findall(body))
    return found


@cache
def variables(theme: str) -> dict[str, str]:
    """Raw values of the custom properties of `theme`."""
    light = _blocks(lambda s: s in (':root, [data-theme="light"]', ":root"))
    if theme == "light":
        return light
    return {**light, **_blocks(lambda s: s == '[data-theme="dark"]')}


def raw(theme: str, name: str) -> str:
    """Value of --name in `theme`, var() references resolved."""
    value = variables(theme)[name].strip()
    match = re.fullmatch(r"var\(--([\w-]+)\)", value)
    return raw(theme, match.group(1)) if match else value


def _parse(value: str) -> tuple[RGB, float]:
    value = value.strip()
    if value.startswith("#"):
        hexa = value[1:]
        if len(hexa) == 3:
            hexa = "".join(c * 2 for c in hexa)
        return (int(hexa[0:2], 16), int(hexa[2:4], 16), int(hexa[4:6], 16)), 1.0
    numbers = [float(x) for x in re.findall(r"[\d.]+", value)]
    assert value.startswith("rgb") and len(numbers) in (3, 4), value
    return (numbers[0], numbers[1], numbers[2]), numbers[3] if len(numbers) == 4 else 1.0


def color(theme: str, value: str, base: str | None = None) -> RGB:
    """An opaque color: a variable name (without --) or a literal, translucent colors
    composited over `base` (default: the theme's surface)."""
    literal = value if value.startswith(("#", "rgb")) else raw(theme, value)
    rgb, alpha = _parse(literal)
    if alpha >= 1:
        return rgb
    under = color(theme, base or "surface")
    return (
        alpha * rgb[0] + (1 - alpha) * under[0],
        alpha * rgb[1] + (1 - alpha) * under[1],
        alpha * rgb[2] + (1 - alpha) * under[2],
    )


def _luminance(rgb: RGB) -> float:
    def channel(c: float) -> float:
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a: RGB, b: RGB) -> float:
    """WCAG contrast ratio of two opaque colors."""
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)
