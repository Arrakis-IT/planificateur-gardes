# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""The exported PDF uses the design system fonts only (Lexend for titles and the wordmark,
Inter for the rest, embedded from the local woff2 files), has the Arrakis logo in its header
and no page footer."""

import re
from pathlib import Path

ROOT = Path(__file__).parents[2]
TEMPLATE = (ROOT / "app/templates/pdf/schedule.html").read_text("utf-8")


def test_pdf_font_families_are_inter_and_lexend():
    families = {
        f.split(",")[0].strip(" '\"") for f in re.findall(r"font-family:\s*([^;]+);", TEMPLATE)
    }
    assert families == {"Inter", "Lexend"}


def test_pdf_fonts_are_local_files():
    sources = re.findall(r"src: url\('([^']+)'\)", TEMPLATE)
    assert sources and all(s.startswith("fonts/") for s in sources)
    for family, weights in (("inter", (400, 500, 600, 700)), ("lexend", (500, 600, 700))):
        for weight in weights:
            assert (ROOT / f"app/static/fonts/{family}-latin-{weight}-normal.woff2").is_file()


def test_pdf_titles_in_lexend():
    for selector in (".doc-header .clinic {", "h2 {", ".wordmark {"):
        block = TEMPLATE[TEMPLATE.index(selector) :]
        assert "font-family: 'Lexend'" in block[: block.index("}")], selector


def test_pdf_wordmark_without_letter_spacing():
    block = TEMPLATE[TEMPLATE.index(".wordmark {") :]
    assert "letter-spacing" not in block[: block.index("}")]


def test_pdf_has_no_page_footer():
    assert "@bottom-" not in TEMPLATE and "Made with love" not in TEMPLATE


def test_pdf_header_has_the_light_logo():
    assert '<img class="logo" src="img/arrakis-logo.png"' in TEMPLATE
    assert (ROOT / "app/static/img/arrakis-logo.png").is_file()
    block = TEMPLATE[TEMPLATE.index(".doc-header .logo {") :]
    assert "height: 11mm" in block[: block.index("}")]
