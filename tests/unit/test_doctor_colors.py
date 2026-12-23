# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""The 48-color doctor palette, its generated stylesheet, automatic assignment and the
conversion done by migration 0015."""

import importlib.util
import re
from pathlib import Path
from types import ModuleType

import pytest

from app.services.doctor_colors import (
    AUTO_ASSIGN_ORDER,
    COLOR_GROUPS,
    COLOR_KEYS,
    COLORS,
    COLORS_BY_KEY,
    CSS_PATH,
    TEXT_ON_DARK,
    TEXT_ON_LIGHT,
    pick_color,
    render_css,
)

ROOT = Path(__file__).resolve().parents[2]
HEX = re.compile(r"^#[0-9a-f]{6}$")


def _luminance(hex_color: str) -> float:
    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(int(hex_color[i : i + 2], 16)) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    """WCAG 2.x contrast ratio."""
    high, low = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


# --- Definition -------------------------------------------------------------------------


def test_48_unique_keys_in_grid_order():
    assert len(COLORS) == 48
    assert len(set(COLOR_KEYS)) == 48
    assert [c.number for c in COLORS] == list(range(1, 49))
    assert all(re.fullmatch(r"(vif|doux)-\d{3}", key) for key in COLOR_KEYS)
    vivid, soft = COLOR_GROUPS
    assert [c.key[:3] for c in vivid[1]] == ["vif"] * 24
    assert [c.key[:4] for c in soft[1]] == ["doux"] * 24
    assert COLORS_BY_KEY["doux-160"].css_class == "dc-doux-160"


def test_hex_values_are_lowercase():
    for color in COLORS:
        assert HEX.match(color.light) and HEX.match(color.dark), color
    assert HEX.match(TEXT_ON_LIGHT) and HEX.match(TEXT_ON_DARK)


@pytest.mark.parametrize("color", COLORS, ids=lambda c: c.key)
def test_both_variants_reach_wcag_aa(color):
    assert TEXT_ON_LIGHT == "#ffffff" and TEXT_ON_DARK == "#0b0b0c"
    assert contrast(color.light, TEXT_ON_LIGHT) >= 4.5
    assert contrast(color.dark, TEXT_ON_DARK) >= 4.5


def test_auto_assign_order_has_every_color_once():
    assert len(AUTO_ASSIGN_ORDER) == 48
    assert sorted(AUTO_ASSIGN_ORDER) == sorted(COLOR_KEYS)


def test_generated_stylesheet_matches_the_palette():
    """Run scripts/generate_doctor_colors_css.py after changing the palette."""
    css = (ROOT / CSS_PATH).read_text(encoding="utf-8")
    assert css == render_css()
    for color in COLORS:
        assert f".{color.css_class} {{ --doctor-bg: {color.light}; --doctor-fg: #ffffff; }}" in css
        assert (
            f'[data-theme="dark"] .{color.css_class} '
            f"{{ --doctor-bg: {color.dark}; --doctor-fg: #0b0b0c; }}"
        ) in css


def test_app_css_reads_the_doctor_variables():
    css = (ROOT / "app/static/css/app.css").read_text(encoding="utf-8")
    assert "--doctor-color" not in css
    rule = (
        "background: var(--doctor-bg, var(--accent)); color: var(--doctor-fg, var(--on-primary));"
    )
    for selector in ("\n.code {", "\n.duty-code {", "\n.cell-doctor {"):
        block = css[css.index(selector) :]
        assert rule in block[: block.index("}")], selector


# --- Automatic assignment ---------------------------------------------------------------


def test_pick_color_first_free_in_order():
    assert pick_color([]) == AUTO_ASSIGN_ORDER[0]  # also the superadmin (no clinic)
    assert pick_color([AUTO_ASSIGN_ORDER[0]]) == AUTO_ASSIGN_ORDER[1]
    # A color freed (doctor deactivated / recolored) is reused first.
    assert pick_color([AUTO_ASSIGN_ORDER[1], AUTO_ASSIGN_ORDER[2]]) == AUTO_ASSIGN_ORDER[0]
    # Grid order does not matter, only AUTO_ASSIGN_ORDER.
    assert pick_color([AUTO_ASSIGN_ORDER[0], "vif-040"]) == AUTO_ASSIGN_ORDER[1]


def test_pick_color_least_used_when_all_taken():
    every = list(AUTO_ASSIGN_ORDER)
    assert pick_color(every) == AUTO_ASSIGN_ORDER[0]  # all once: first of the order
    assert pick_color([*every, AUTO_ASSIGN_ORDER[0]]) == AUTO_ASSIGN_ORDER[1]
    twice = [*every, *every, AUTO_ASSIGN_ORDER[5]]
    assert pick_color(twice) == AUTO_ASSIGN_ORDER[0]
    # Only the last color of the order is used once: it wins over the earlier ones.
    assert pick_color([*every, *every[:-1]]) == AUTO_ASSIGN_ORDER[-1]


# --- Migration 0015 (hex -> key) ----------------------------------------------------------


@pytest.fixture(scope="module")
def migration() -> ModuleType:
    path = ROOT / "alembic/versions/20261222_0015_doctor_colors_48.py"
    spec = importlib.util.spec_from_file_location("migration_0015", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_migration_copy_of_the_palette_matches(migration):
    """The migration keeps its own copy: it must match the palette it was written for."""
    assert {c.key: c.light for c in COLORS} == migration.LIGHT
    assert AUTO_ASSIGN_ORDER[0] == migration.FIRST_AUTO_ASSIGNED
    assert set(migration.MIGRATION_MAP.values()) <= set(COLOR_KEYS)
    assert len(migration.MIGRATION_MAP) == 12 + 10 + 10 + 10  # the four former palettes


def test_migration_table(migration):
    for hex_color, key in migration.MIGRATION_MAP.items():
        assert migration.to_key(hex_color) == key
        assert migration.to_key(hex_color.upper()) == key
    assert migration.to_key("#2d4a3e") == "doux-160"
    assert migration.to_key("#c2185b") == "vif-010"
    assert migration.to_key(" #757575 ") == "doux-250"


def test_migration_unknown_hex_gets_the_nearest_color_in_oklab(migration):
    # Colors from before migration 0005.
    assert migration.to_key("#4d8c6b") == "doux-145"
    assert migration.to_key("#8c7a2e") == "vif-100"
    assert migration.to_key("#4d8c8c") == "doux-205"
    assert migration.to_key("#7a8c4d") == "doux-115"
    # A light variant maps to itself; short hex is understood.
    for color in COLORS:
        assert migration.to_key(color.light) == color.key
    assert migration.to_key("#f00") == migration.to_key("#ff0000") == "vif-025"


@pytest.mark.parametrize("value", ["", "   ", None, "red", "#12345", "#gggggg", "rgb(0,0,0)"])
def test_migration_invalid_value_gets_the_first_color_of_the_order(migration, value):
    assert migration.to_key(value) == "vif-025"


def test_migration_keeps_keys(migration):
    for key in COLOR_KEYS:
        assert migration.to_key(key) == key
