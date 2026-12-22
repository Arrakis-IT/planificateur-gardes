# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""The exported PDF uses the design system fonts only: Lexend for titles, Inter for the rest
(page footer included), embedded from the local woff2 files."""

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
    for selector in (".doc-header .clinic {", "h2 {"):
        block = TEMPLATE[TEMPLATE.index(selector) :]
        assert "font-family: 'Lexend'" in block[: block.index("}")], selector
