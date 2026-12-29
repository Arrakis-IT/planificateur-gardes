# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Visual check (real browser): locking a month shows a toast without moving the page.

Not run in CI: needs Playwright with a Chromium-based browser and a running app with a group
admin whose active generation covers the current month. Run it locally against the dev stack:

    E2E_BASE_URL=http://localhost:8000 E2E_EMAIL=... E2E_PASSWORD=... \\
        pytest tests/e2e -p no:cacheprovider --no-cov

The scroll position cannot be observed from the in-process HTTP tests; those check the
HTMX contract instead (fragment + HX-Trigger toast, see tests/integration/test_toasts.py).
"""

import os

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

from tests.e2e.browser import login  # noqa: E402

BASE_URL = os.environ.get("E2E_BASE_URL")
EMAIL = os.environ.get("E2E_EMAIL")
PASSWORD = os.environ.get("E2E_PASSWORD")

pytestmark = pytest.mark.skipif(
    not (BASE_URL and EMAIL and PASSWORD), reason="E2E_BASE_URL / E2E_EMAIL / E2E_PASSWORD unset"
)


def _lock_form(page, month: str):  # type: ignore[no-untyped-def]
    return page.locator(f'#month-locks form:has(input[name=month][value="{month}"])')


def test_lock_toast_keeps_scroll_position():
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch(channel=os.environ.get("E2E_BROWSER_CHANNEL", "chrome"))
        page = browser.new_page(viewport={"width": 1280, "height": 600})
        login(page, BASE_URL, EMAIL, PASSWORD)
        locked_here: list[str] = []  # months this test locked, unlocked again in finally
        try:
            page.goto(f"{BASE_URL}/parametres")
            page.wait_for_load_state("load")
            # Centre the first "Verrouiller" button: a button outside the window would be
            # scrolled into view by Playwright's click() itself, which is not the app moving
            # the page (the settings page can be taller than the month locks, e.g. with the
            # whole "Mon calendrier" block).
            page.locator("#month-locks button[value=lock]").first.evaluate(
                # instant: the page scrolls smoothly, "before" must be the final position
                "e => e.scrollIntoView({block: 'center', behavior: 'instant'})"
            )
            for _ in range(20):  # wait_for_function(str) is eval: blocked by the app's CSP
                if page.evaluate("window.scrollY") > 0:
                    break
                page.wait_for_timeout(100)
            before = page.evaluate("window.scrollY")
            assert before > 0, "the settings page must be scrollable for this check"

            # Two quick clicks: two stacked toasts, no reload, no scroll jump.
            for _ in range(2):
                button = page.locator("#month-locks button[value=lock]").first
                month = button.evaluate("e => e.form.elements.month.value")
                button.click()
                locked_here.append(month)
                page.wait_for_timeout(400)
            toasts = page.locator("#toasts .toast")
            assert toasts.count() == 2
            assert "verrouillé" in toasts.first.inner_text()
            assert page.evaluate("window.scrollY") == before

            # Auto-dismiss (3.5 s + fade-out), still without moving the page.
            page.wait_for_timeout(4500)
            assert toasts.count() == 0
            assert page.evaluate("window.scrollY") == before
        finally:
            # Unlock only what this test locked, also after a failed check.
            if locked_here:
                page.goto(f"{BASE_URL}/parametres")
                for month in locked_here:
                    unlock = _lock_form(page, month).locator("button[value=unlock]")
                    if unlock.count():
                        with page.expect_response(lambda r: "/parametres/verrous" in r.url):
                            unlock.click()
            browser.close()
