# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Doctor colors: one palette of 48 colors shared by every clinic.

`user.color` stores a color key (e.g. "vif-025"), never a hex value. Each color has two
variants, both at least 4.5:1 (WCAG AA) against their text color:

- light mode: dark background, text TEXT_ON_LIGHT (#ffffff);
- dark mode: light background, text TEXT_ON_DARK (#0b0b0c).

Pages apply a color with the class `dc-<key>` (see `css_class`): the static stylesheet
app/static/css/doctor-colors.css, generated from this module by
scripts/generate_doctor_colors_css.py, gives each class the variables `--doctor-bg` and
`--doctor-fg` (light variant by default, dark variant under `[data-theme="dark"]`). The PDF
always uses the light variant.

This module has no app imports: the User model builds its CHECK constraint from COLOR_KEYS.
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

TEXT_ON_LIGHT = "#ffffff"
TEXT_ON_DARK = "#0b0b0c"
CSS_PATH = "app/static/css/doctor-colors.css"  # relative to the repository root


@dataclass(frozen=True)
class DoctorColor:
    """One palette color. `number` is its 1-based position in the picker grid."""

    key: str
    light: str
    dark: str
    number: int

    @property
    def css_class(self) -> str:
        """Class that applies the color (defined in doctor-colors.css)."""
        return f"dc-{self.key}"


# Grid order: 24 vivid colors, then 24 soft ones, by hue. (key, light, dark)
_DEFINITION: tuple[tuple[str, str, str], ...] = (
    ("vif-025", "#c34f4b", "#ff968e"),
    ("vif-040", "#c0532a", "#fc9a78"),
    ("vif-055", "#b45c00", "#f6a064"),
    ("vif-070", "#a36700", "#eba854"),
    ("vif-085", "#956f00", "#ddb04c"),
    ("vif-100", "#857500", "#cab94f"),
    ("vif-115", "#717b00", "#b5c15b"),
    ("vif-130", "#548100", "#9cc86e"),
    ("vif-145", "#268631", "#81cd84"),
    ("vif-160", "#008556", "#64d09b"),
    ("vif-175", "#00836d", "#45d2b3"),
    ("vif-190", "#00837e", "#2bd1c9"),
    ("vif-205", "#00818c", "#25cede"),
    ("vif-220", "#007e9a", "#3ccaef"),
    ("vif-235", "#007cae", "#58c4fd"),
    ("vif-250", "#1577c8", "#7cbdff"),
    ("vif-265", "#4a70cd", "#95b6ff"),
    ("vif-280", "#6869cd", "#a9afff"),
    ("vif-295", "#8163c7", "#bda7ff"),
    ("vif-310", "#945bba", "#d0a0f4"),
    ("vif-325", "#a557aa", "#e19ae4"),
    ("vif-340", "#b25196", "#ee96d1"),
    ("vif-355", "#bb4e7f", "#f794bb"),
    ("vif-010", "#c14d66", "#fd94a5"),
    ("doux-025", "#9d6762", "#dba9a4"),
    ("doux-040", "#9a6856", "#daab9b"),
    ("doux-055", "#966b4d", "#d6ae94"),
    ("doux-070", "#916f47", "#d1b18e"),
    ("doux-085", "#877143", "#c9b58c"),
    ("doux-100", "#7e7644", "#c0b98d"),
    ("doux-115", "#717847", "#b6bc91"),
    ("doux-130", "#657b4f", "#abc098"),
    ("doux-145", "#597e59", "#a0c2a0"),
    ("doux-160", "#4b7e63", "#97c4aa"),
    ("doux-175", "#407f6f", "#8fc4b5"),
    ("doux-190", "#3a7f7b", "#8bc4c0"),
    ("doux-205", "#3a7f86", "#8ac3c9"),
    ("doux-220", "#3f7d8f", "#8dc1d2"),
    ("doux-235", "#487a96", "#93bed8"),
    ("doux-250", "#54789c", "#9bbbdd"),
    ("doux-265", "#60749e", "#a5b7de"),
    ("doux-280", "#6e729f", "#afb4de"),
    ("doux-295", "#796e9b", "#bab0da"),
    ("doux-310", "#836a95", "#c3add4"),
    ("doux-325", "#8d698e", "#cbabcd"),
    ("doux-340", "#946784", "#d2a9c3"),
    ("doux-355", "#996679", "#d7a8b9"),
    ("doux-010", "#9c666e", "#daa8af"),
)

COLORS: tuple[DoctorColor, ...] = tuple(
    DoctorColor(key, light, dark, number)
    for number, (key, light, dark) in enumerate(_DEFINITION, start=1)
)
COLOR_KEYS: tuple[str, ...] = tuple(color.key for color in COLORS)
COLORS_BY_KEY: dict[str, DoctorColor] = {color.key: color for color in COLORS}

# Picker rows: (label, colors).
COLOR_GROUPS: tuple[tuple[str, tuple[DoctorColor, ...]], ...] = (
    ("Couleurs vives", COLORS[:24]),
    ("Couleurs douces", COLORS[24:]),
)

# New doctors get the first color of this order that no active doctor of the clinic uses
# (hues spread out so that consecutive doctors are easy to tell apart).
AUTO_ASSIGN_ORDER: tuple[str, ...] = (
    "vif-025", "vif-205", "vif-115", "vif-295", "vif-070", "vif-250", "vif-160", "vif-340",
    "vif-040", "vif-220", "vif-130", "vif-310", "vif-085", "vif-265", "vif-175", "vif-355",
    "vif-055", "vif-235", "vif-145", "vif-325", "vif-100", "vif-280", "vif-190", "vif-010",
    "doux-025", "doux-205", "doux-115", "doux-295", "doux-070", "doux-250", "doux-160",
    "doux-340", "doux-040", "doux-220", "doux-130", "doux-310", "doux-085", "doux-265",
    "doux-175", "doux-355", "doux-055", "doux-235", "doux-145", "doux-325", "doux-100",
    "doux-280", "doux-190", "doux-010",
)  # fmt: skip


def is_color_key(value: str) -> bool:
    """True if `value` is a key of the palette."""
    return value in COLORS_BY_KEY


def pick_color(used_by_active: Iterable[str]) -> str:
    """Color for a new doctor, given the colors of the clinic's active doctors.

    The first color of AUTO_ASSIGN_ORDER nobody uses; if all are taken, the least used one
    (ties broken by the same order). Without any used color (e.g. a superadmin, who has no
    clinic) this is the first color of the order.
    """
    counts = Counter(used_by_active)
    return min(AUTO_ASSIGN_ORDER, key=lambda key: counts[key])  # min keeps the first of ties


def render_css() -> str:
    """Content of app/static/css/doctor-colors.css (kept in sync by a test)."""
    lines = [
        "/* Doctor colors. GENERATED from app/services/doctor_colors.py by",
        "   scripts/generate_doctor_colors_css.py: do not edit by hand.",
        "   --doctor-bg / --doctor-fg: light variant by default, dark variant under",
        '   [data-theme="dark"]. */',
        "",
    ]
    lines += [
        f".{c.css_class} {{ --doctor-bg: {c.light}; --doctor-fg: {TEXT_ON_LIGHT}; }}"
        for c in COLORS
    ]
    lines.append("")
    dark = '[data-theme="dark"]'
    lines += [
        f"{dark} .{c.css_class} {{ --doctor-bg: {c.dark}; --doctor-fg: {TEXT_ON_DARK}; }}"
        for c in COLORS
    ]
    return "\n".join(lines) + "\n"
