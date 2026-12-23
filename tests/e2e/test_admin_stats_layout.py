# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Admin > Statistiques at 1280 px: the "10 dernières connexions échouées" card stays inside
its column of the two-column grid with long IPv6 addresses and a long unknown e-mail in the
data, in Chromium and WebKit.

Not run in CI (needs Playwright browsers, a running app and its database). Run it locally
against the dev stack; the test adds three failed-login audit entries (marked
reason "e2e_layout") and deletes them afterwards:

    E2E_BASE_URL=http://localhost:8000 \\
    E2E_SUPERADMIN_EMAIL=... E2E_SUPERADMIN_PASSWORD=... \\
    E2E_DATABASE_URL=postgresql://planificateur_gardes:...@127.0.0.1:5432/planificateur_gardes \\
        pytest tests/e2e/test_admin_stats_layout.py -p no:cacheprovider --no-cov
"""

import asyncio
import json
import os

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
asyncpg = pytest.importorskip("asyncpg")

from tests.e2e.browser import ENGINES, launch, login  # noqa: E402

BASE_URL = os.environ.get("E2E_BASE_URL")
SUPER_EMAIL = os.environ.get("E2E_SUPERADMIN_EMAIL")
SUPER_PASSWORD = os.environ.get("E2E_SUPERADMIN_PASSWORD")
DATABASE_URL = os.environ.get("E2E_DATABASE_URL", "").replace(
    "postgresql+asyncpg://", "postgresql://"
)

pytestmark = pytest.mark.skipif(
    not (BASE_URL and SUPER_EMAIL and SUPER_PASSWORD and DATABASE_URL),
    reason="E2E_BASE_URL / E2E_SUPERADMIN_EMAIL / E2E_SUPERADMIN_PASSWORD / E2E_DATABASE_URL unset",
)

MARK = "e2e_layout"
LONG_IPV6 = "fd12:3456:789a:bcde:f012:3456:789a:bcde"  # 39 characters, the longest form
LONG_EMAIL = "quelqu.un.avec.une.adresse.vraiment.tres.longue@cabinet-medical-exemple.lu"


async def _execute(sql: str, *args: object) -> None:
    connection = await asyncpg.connect(DATABASE_URL)
    try:
        await connection.execute(sql, *args)
    finally:
        await connection.close()


@pytest.fixture
def long_failed_logins():
    """Three recent failed logins from a long IPv6 address, one with a long unknown e-mail."""
    rows = [
        {"reason": MARK, "email": LONG_EMAIL},
        {"reason": MARK, "email": "a@b.lu"},
        {"reason": MARK, "email": "x@y.lu"},
    ]
    for meta in rows:
        asyncio.run(
            _execute(
                "INSERT INTO audit_log (created_at, action, metadata, ip_address) "
                "VALUES (now(), 'login_failed', $1::jsonb, $2::inet)",
                json.dumps(meta),
                LONG_IPV6,
            )
        )
    yield
    asyncio.run(_execute("DELETE FROM audit_log WHERE metadata->>'reason' = $1", MARK))


LAYOUT_JS = """() => {
  const table = document.querySelector('.failed-logins-table');
  const panel = table.closest('.panel');
  const grid = panel.closest('.admin-grid');
  const wrap = table.closest('.table-wrap');
  const p = panel.getBoundingClientRect(), g = grid.getBoundingClientRect();
  const ips = [...table.querySelectorAll('.ip-clip')];
  return {
    page: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    twoColumns: getComputedStyle(grid).gridTemplateColumns.split(' ').length,
    panelInGrid: p.right <= g.right + 0.5,
    tableInPanel: table.getBoundingClientRect().right <= p.right + 0.5,
    wrapScroll: wrap ? wrap.scrollWidth - wrap.clientWidth : 0,
    ipTitles: ips.map(s => s.getAttribute('title')),
    dateLines: [...table.querySelectorAll('tbody td:first-child')].map(td => {
      const range = document.createRange();
      range.selectNodeContents(td);
      return new Set([...range.getClientRects()].map(r => Math.round(r.top))).size;
    }),
  };
}"""


@pytest.mark.parametrize("engine", ENGINES)
def test_failed_logins_card_fits_its_column_at_1280(engine, long_failed_logins):
    with sync_api.sync_playwright() as p:
        browser = launch(p, engine)
        page = browser.new_page(viewport={"width": 1280, "height": 900}, locale="fr-FR")
        login(page, BASE_URL, SUPER_EMAIL, SUPER_PASSWORD)
        page.goto(f"{BASE_URL}/admin/stats")
        state = page.evaluate(LAYOUT_JS)
        assert state["twoColumns"] == 2, state  # the case of the bug: two columns
        assert state["page"] <= 0, state  # no horizontal scroll of the page
        assert state["panelInGrid"] and state["tableInPanel"], state
        assert state["wrapScroll"] <= 0, state  # fits without scrolling at 1280 px
        assert state["ipTitles"].count(LONG_IPV6) >= 3, state  # full address in the title
        assert all(lines == 1 for lines in state["dateLines"][:3]), state  # date on one line
        browser.close()
