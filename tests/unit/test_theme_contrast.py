# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""WCAG AA of the color variables of app.css and tokens.css, in the light and dark themes.

Text on its background: 4.5:1. Control borders and non-text signals (focus ring, on-site
and error markers, holiday border): 3:1 (WCAG 1.4.11). Each pair is one that the stylesheet
actually draws; translucent backgrounds are composited over the surface.
"""

import pytest

from tests.unit.theme_css import THEMES, color, ratio, variables

WHITE = "#ffffff"

# (foreground, background) drawn as text, in both themes.
TEXT_PAIRS = [
    ("text", "bg"),
    ("text", "surface"),
    ("text", "surface-muted"),
    ("text", "weekend"),
    ("text", "accent-soft"),
    ("text", "holiday"),
    ("text", "onsite-fill"),
    ("text", "onsite-soft"),
    ("text", "warn-soft"),  # draft banner
    ("text-label", "surface"),
    ("text-label", "surface-muted"),
    ("text-label", "weekend"),  # muted text on weekend rows (.weekend overrides it)
    ("text-muted", "surface"),
    ("text-muted", "bg"),
    ("link", "surface"),
    ("link", "bg"),
    ("link", "accent-soft"),
    ("on-primary", "primary"),
    ("on-primary", "primary-end"),
    ("danger", "surface"),
    ("danger", "accent-soft"),  # "Supprimer" in the action menu, hovered
    ("err", "err-soft"),
    ("err", "surface"),
    ("warn", "warn-soft"),
    ("warn", "surface"),
    ("ok", "ok-soft"),
    ("onsite-text", "onsite-soft"),
    ("desiderata", "desiderata-soft"),
    ("impersonate", "surface"),
    (WHITE, "impersonate-bg"),
    (WHITE, "read-only-bg"),
    ("surface", "err"),  # "XX" chip
]

# (signal, background) for borders and markers.
NON_TEXT_PAIRS = [
    ("border-strong", "surface"),
    ("border-strong", "bg"),
    ("accent", "surface"),
    ("accent", "bg"),
    ("accent", "weekend"),
    ("onsite", "surface"),
    ("onsite", "onsite-soft"),
    ("err", "surface"),
    ("warn", "surface"),
    ("desiderata", "surface"),
    ("holiday-border", "holiday"),
    ("holiday-border", "surface"),
]


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize(("foreground", "background"), TEXT_PAIRS)
def test_text_contrast(theme, foreground, background):
    value = ratio(color(theme, foreground), color(theme, background))
    assert value >= 4.5, f"{theme}: {foreground} on {background} = {value:.2f}"


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize(("signal", "background"), NON_TEXT_PAIRS)
def test_non_text_contrast(theme, signal, background):
    value = ratio(color(theme, signal), color(theme, background))
    assert value >= 3, f"{theme}: {signal} on {background} = {value:.2f}"


@pytest.mark.parametrize("background", ["header-start", "primary", "primary-end"])
def test_light_header_text(background):
    """White header text on every stop of the light header gradient."""
    assert ratio(color("light", WHITE), color("light", background)) >= 4.5


def test_dark_header_text():
    """Dark theme header: text and muted text on the surface (light: white, above)."""
    assert ratio(color("dark", "text"), color("dark", "surface")) >= 4.5
    assert ratio(color("dark", "text-muted"), color("dark", "surface")) >= 4.5


def test_both_themes_define_the_app_variables():
    """Every app variable of the light theme has its own dark value (no light value left
    over in the dark theme by mistake)."""
    app_vars = [
        "warn",
        "warn-soft",
        "err",
        "err-soft",
        "ok",
        "ok-soft",
        "onsite",
        "onsite-fill",
        "onsite-soft",
        "onsite-text",
        "holiday",
        "holiday-border",
        "weekend",
        "desiderata",
        "desiderata-soft",
        "desiderata-stripe",
        "impersonate",
        "hatch",
        "backdrop",
    ]
    light, dark = variables("light"), variables("dark")
    for name in app_vars:
        assert name in light and name in dark, name
        assert light[name] != dark[name], name


def test_design_system_backgrounds():
    """The prompt's reference values: light bg #f9fafb on white surfaces, dark #0b0b0c /
    #141416 with the #56a8d4 accent."""
    light, dark = variables("light"), variables("dark")
    assert (light["bg"], light["surface"]) == ("#f9fafb", "#ffffff")
    assert (dark["bg"], dark["surface"], dark["accent"]) == ("#0b0b0c", "#141416", "#56a8d4")
