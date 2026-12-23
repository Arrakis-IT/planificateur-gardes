# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Legal pages and calendar navigation on a 375 px phone, and the "Actions ▾" menu of the
generations table with the keyboard, in Chromium and WebKit.

Not run in CI (needs Playwright browsers and a running app). Run it locally against the dev
stack; the legal pages need no account, the month navigation a clinic user and the
generations menu a superadmin and a group with at least one generation:

    E2E_BASE_URL=http://localhost:8000 E2E_EMAIL=... E2E_PASSWORD=... \\
    E2E_SUPERADMIN_EMAIL=... E2E_SUPERADMIN_PASSWORD=... \\
        pytest tests/e2e/test_mobile_layout_and_menus.py -p no:cacheprovider --no-cov

Nothing is changed in the app: the menu is opened and closed, no form is submitted.
"""

import os

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

from tests.e2e.browser import ENGINES, launch, login  # noqa: E402

BASE_URL = os.environ.get("E2E_BASE_URL")
EMAIL = os.environ.get("E2E_EMAIL")
PASSWORD = os.environ.get("E2E_PASSWORD")
SUPER_EMAIL = os.environ.get("E2E_SUPERADMIN_EMAIL")
SUPER_PASSWORD = os.environ.get("E2E_SUPERADMIN_PASSWORD")

pytestmark = pytest.mark.skipif(not BASE_URL, reason="E2E_BASE_URL unset")
# Short texts of the calendar navigation on phones (angle quotation marks).
PREV, NEXT = "\u2039 Préc.", "Suiv. \u203a"
PHONE = {"viewport": {"width": 375, "height": 812}, "has_touch": True, "locale": "fr-FR"}
LEGAL_PAGES = ("/mentions-legales", "/politique-confidentialite", "/cgu")

# Horizontal scroll of the page, and the elements that stick out on the right.
OVERFLOW_JS = """() => ({
  scroll: document.documentElement.scrollWidth - document.documentElement.clientWidth,
  wide: [...document.querySelectorAll('body *')]
    .filter(e => { const r = e.getBoundingClientRect();
                   return r.width > 0 && r.right > innerWidth + 0.5; })
    .slice(0, 5).map(e => e.tagName + '.' + e.className),
})"""


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_legal_pages_have_no_horizontal_scroll_at_375(engine, theme):
    with sync_api.sync_playwright() as p:
        browser = launch(p, engine)
        page = browser.new_page(color_scheme=theme, **PHONE)
        for path in LEGAL_PAGES:
            page.goto(f"{BASE_URL}{path}")
            state = page.evaluate(OVERFLOW_JS)
            assert state == {"scroll": 0, "wide": []}, (path, state)
            # Label / value pairs one below the other.
            facts = page.locator(".facts")
            if facts.count():
                dt = facts.first.locator("dt").first.bounding_box()
                dd = facts.first.locator("dd").first.bounding_box()
                assert dd["y"] >= dt["y"] + dt["height"] - 1, path
        browser.close()


PAGER_JS = """() => [...document.querySelectorAll('.pager-buttons a')].map(a => {
  const r = a.getBoundingClientRect();
  return {label: a.getAttribute('aria-label'), text: a.innerText.trim(),
          top: Math.round(r.top), height: Math.round(r.height),
          fits: a.scrollWidth <= a.clientWidth + 1};
})"""


@pytest.mark.skipif(not (EMAIL and PASSWORD), reason="E2E_EMAIL / E2E_PASSWORD unset")
@pytest.mark.parametrize("engine", ENGINES)
def test_month_navigation_buttons_on_a_phone(engine):
    with sync_api.sync_playwright() as p:
        browser = launch(p, engine)
        page = browser.new_page(**PHONE)
        login(page, BASE_URL, EMAIL, PASSWORD)
        for path, short in (
            ("/mois", [PREV, "Ce mois", NEXT]),
            ("/conges", [PREV, NEXT]),
        ):
            page.goto(f"{BASE_URL}{path}")
            buttons = page.evaluate(PAGER_JS)
            assert [b["text"] for b in buttons] == short, path
            assert all(b["label"] for b in buttons)  # full text for screen readers
            assert len({b["height"] for b in buttons}) == 1, (path, buttons)  # same height
            assert len({b["top"] for b in buttons}) == 1, (path, buttons)  # aligned
            assert buttons[0]["height"] >= 44 and all(b["fits"] for b in buttons)
            assert page.evaluate(OVERFLOW_JS)["scroll"] == 0, path
        browser.close()


FOCUS_JS = """() => {
  const a = document.activeElement;
  const menu = a && a.closest('[data-menu]');
  return {
    id: a ? a.id : null,
    tag: a ? a.tagName : null,
    type: a ? a.getAttribute('type') : null,
    text: a ? a.textContent.trim().replace(/\\s+/g, ' ') : null,
    role: a ? a.getAttribute('role') : null,
    isButton: a ? a.classList.contains('menu-button') : false,
    open: menu ? menu.querySelector('.menu-list').classList.contains('open') : false,
  };
}"""


@pytest.mark.skipif(
    not (SUPER_EMAIL and SUPER_PASSWORD),
    reason="E2E_SUPERADMIN_EMAIL / E2E_SUPERADMIN_PASSWORD unset",
)
@pytest.mark.parametrize("engine", ENGINES)
def test_generations_actions_menu_with_the_keyboard(engine):
    with sync_api.sync_playwright() as p:
        browser = launch(p, engine)
        page = browser.new_page(viewport={"width": 1280, "height": 900}, locale="fr-FR")
        login(page, BASE_URL, SUPER_EMAIL, SUPER_PASSWORD)
        page.goto(f"{BASE_URL}/admin/generations")
        links = page.locator(".generations-table tbody td:first-child a")
        if not links.count():
            pytest.skip("no generation to show")
        links.first.click()
        page.wait_for_load_state("load")
        assert page.locator(".generations-table [data-menu]").count() > 0

        # Tab reaches the first "Actions" button (also in WebKit).
        page.focus("h1 a")
        for _ in range(60):
            page.keyboard.press("Tab")
            state = page.evaluate(FOCUS_JS)
            if state["isButton"]:
                break
        else:
            pytest.fail("Tab never reached an 'Actions' menu button")
        button = state["id"]

        # Enter opens it; End is "Supprimer…" (last, in red).
        page.keyboard.press("Enter")
        state = page.evaluate(FOCUS_JS)
        assert state["open"] and state["role"] == "menuitem"
        page.keyboard.press("End")
        state = page.evaluate(FOCUS_JS)
        assert state["text"] == "Supprimer…"
        assert page.locator(f"#{button} ~ .menu-list .menu-item.danger").last.evaluate(
            "e => e === document.activeElement"
        )

        # "Supprimer…" reveals the password field (focused); the box is pre-checked by JS.
        page.keyboard.press("Enter")
        state = page.evaluate(FOCUS_JS)
        assert state["tag"] == "INPUT" and state["type"] == "password" and state["open"]
        confirm = page.locator(".menu-list.open .menu-confirm.open [data-confirm-check] input")
        assert confirm.is_checked() and not confirm.is_visible()
        # Tab moves inside the form to its delete button, the menu stays open.
        page.keyboard.press("Tab")
        state = page.evaluate(FOCUS_JS)
        assert state["text"] == "Supprimer définitivement" and state["open"]
        # Escape closes it and gives the focus back to the button; nothing was submitted.
        page.keyboard.press("Escape")
        state = page.evaluate(FOCUS_JS)
        assert state["id"] == button and not state["open"]
        assert page.locator(".menu-list.open").count() == 0
        assert "/generations" in page.url
        browser.close()
