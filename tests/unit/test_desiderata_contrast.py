# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""WCAG AA of the desiderata patterns, read from the stylesheet variables, in both themes.

The stripes and dots are translucent amber over the cell background; text drawn on them
(day number, text color) must keep 4.5:1 at the most opaque point, and the amber marks
(border, asterisk) 3:1 against their background (non-text contrast, WCAG 1.4.11). Doctor
chips are opaque, so the palette's own text ratios (tests/unit/test_doctor_colors.py) still
hold on striped cells.
"""

import pytest

from tests.unit.theme_css import THEMES, color, ratio, raw

BACKGROUNDS = ["surface", "weekend", "onsite-soft", "desiderata-soft"]


def _striped(theme: str, background: str):  # type: ignore[no-untyped-def]
    return color(theme, raw(theme, "desiderata-stripe"), base=background)


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("background", BACKGROUNDS)
def test_text_readable_on_amber_marks(theme, background):
    assert ratio(color(theme, "text"), _striped(theme, background)) >= 4.5


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("background", BACKGROUNDS)
def test_amber_marks_visible(theme, background):
    """Border / asterisk of the desiderata against the (striped) background."""
    amber = color(theme, "desiderata")
    assert ratio(amber, _striped(theme, background)) >= 3
    assert ratio(amber, color(theme, background)) >= 3


@pytest.mark.parametrize("theme", THEMES)
def test_desiderata_text_on_its_background(theme):
    assert ratio(color(theme, "desiderata"), color(theme, "desiderata-soft")) >= 4.5
