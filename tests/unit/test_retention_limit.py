# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Retention limit: 12 calendar months before today, the same day (or the month's last)."""

from datetime import date

import pytest

from app.services.retention import RETENTION_MONTHS, retention_limit


def test_twelve_months_like_the_privacy_policy_and_the_terms():
    assert RETENTION_MONTHS == 12


@pytest.mark.parametrize(
    ("today", "limit"),
    [
        (date(2026, 12, 30), date(2025, 12, 30)),
        (date(2027, 1, 1), date(2026, 1, 1)),
        (date(2027, 3, 31), date(2026, 3, 31)),
        (date(2028, 2, 29), date(2027, 2, 28)),  # leap day: no 29 February a year before
        (date(2029, 2, 28), date(2028, 2, 28)),
    ],
)
def test_retention_limit(today, limit):
    assert retention_limit(today) == limit
