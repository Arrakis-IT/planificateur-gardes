# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Every page is in French: each full document declares <html lang="fr">, and every other
page extends one that does (partials and includes have no <html> element)."""

import re
from pathlib import Path

TEMPLATES = Path(__file__).parents[2] / "app/templates"


def _html_tag(path: Path) -> str | None:
    match = re.search(r"<html\b[^>]*>", path.read_text("utf-8"))
    return match.group(0) if match else None


def test_every_document_declares_french():
    documents = [p for p in TEMPLATES.rglob("*.html") if _html_tag(p)]
    assert len(documents) >= 5  # base, PDF and e-mails
    for path in documents:
        assert re.search(r'\blang="fr"', _html_tag(path) or ""), path


def test_every_page_extends_a_french_document():
    for path in TEMPLATES.rglob("*.html"):
        text = path.read_text("utf-8")
        extends = re.search(r'{%\s*extends\s+"([^"]+)"', text)
        if extends:
            parent = TEMPLATES / extends.group(1)
            assert _html_tag(parent) or "{% extends" in parent.read_text("utf-8"), path
            continue
        is_partial = path.name.startswith("_") or "partials" in path.parts
        assert is_partial or _html_tag(path), f"{path}: neither a document nor extends one"
