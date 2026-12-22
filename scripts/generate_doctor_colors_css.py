#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Write app/static/css/doctor-colors.css from app/services/doctor_colors.py.

Run after changing the palette:  poetry run python scripts/generate_doctor_colors_css.py
With --check, only report (exit 1) if the stylesheet is out of date.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.doctor_colors import CSS_PATH, render_css  # noqa: E402


def main() -> int:
    path = ROOT / CSS_PATH
    expected = render_css()
    current = path.read_text(encoding="utf-8") if path.exists() else None
    if "--check" in sys.argv[1:]:
        if current != expected:
            print(f"{CSS_PATH} is out of date: run scripts/generate_doctor_colors_css.py")
            return 1
        return 0
    if current != expected:
        path.write_text(expected, encoding="utf-8")
        print(f"Wrote {CSS_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
