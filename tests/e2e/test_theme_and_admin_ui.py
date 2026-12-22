# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Light / dark theme, "Actions ▾" menu of the users table and table widths, in Chromium
and WebKit.

Not run in CI (needs Playwright browsers and a running app). Run it locally against the dev
stack; the theme tests need no account, the admin ones a superadmin:

    E2E_BASE_URL=http://localhost:8000 \\
    E2E_SUPERADMIN_EMAIL=... E2E_SUPERADMIN_PASSWORD=... \\
        pytest tests/e2e/test_theme_and_admin_ui.py -p no:cacheprovider --no-cov

Nothing is changed in the app: the menu is opened and closed, no action is submitted.
"""

import os

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

from tests.e2e.browser import ENGINES, launch, login  # noqa: E402

BASE_URL = os.environ.get("E2E_BASE_URL")
SUPER_EMAIL = os.environ.get("E2E_SUPERADMIN_EMAIL")
SUPER_PASSWORD = os.environ.get("E2E_SUPERADMIN_PASSWORD")

pytestmark = pytest.mark.skipif(not BASE_URL, reason="E2E_BASE_URL unset")
needs_admin = pytest.mark.skipif(
    not (SUPER_EMAIL and SUPER_PASSWORD),
    reason="E2E_SUPERADMIN_EMAIL / E2E_SUPERADMIN_PASSWORD unset",
)

# Records data-theme when <body> is inserted, i.e. before anything of the page is painted:
# the theme must already be the final one (no flash of the other theme).
THEME_AT_BODY = """
new MutationObserver((records, observer) => {
  if (document.body) {
    window.__themeAtBody = document.documentElement.getAttribute('data-theme');
    observer.disconnect();
  }
}).observe(document, {childList: true, subtree: true});
"""

STATE_JS = """() => ({
  theme: document.documentElement.getAttribute('data-theme'),
  atBody: window.__themeAtBody,
  stored: (() => { try { return localStorage.getItem('theme'); } catch (e) { return 'error'; } })(),
  pressed: document.querySelector('[data-theme-toggle]').getAttribute('aria-pressed'),
  bars: [...document.querySelectorAll('meta[name="theme-color"]')].map(m => m.content),
  background: getComputedStyle(document.body).backgroundColor,
  scheme: getComputedStyle(document.documentElement).colorScheme,
})"""

LIGHT_BG = "rgb(249, 250, 251)"
DARK_BG = "rgb(11, 11, 12)"


@pytest.mark.parametrize("engine", ENGINES)
def test_theme_switch_is_remembered_without_flash(engine):
    with sync_api.sync_playwright() as p:
        browser = launch(p, engine)
        # System preference first: dark system, no choice saved.
        context = browser.new_context(color_scheme="dark")
        context.add_init_script(THEME_AT_BODY)
        page = context.new_page()
        page.goto(f"{BASE_URL}/login")
        state = page.evaluate(STATE_JS)
        assert state["theme"] == state["atBody"] == "dark"
        assert state["stored"] is None and state["pressed"] == "true"
        assert state["background"] == DARK_BG and "dark" in state["scheme"]
        assert state["bars"] == ["#f9fafb", "#0b0b0c"]  # follow the system

        # Choose light with the header button (keyboard), then reload: remembered, no flash.
        page.focus("[data-theme-toggle]")
        page.keyboard.press("Enter")
        state = page.evaluate(STATE_JS)
        assert state["theme"] == "light" and state["stored"] == "light"
        assert state["pressed"] == "false" and state["background"] == LIGHT_BG
        assert state["bars"] == ["#f9fafb", "#f9fafb"]  # browser bar of the chosen theme
        page.reload()
        state = page.evaluate(STATE_JS)
        assert state["theme"] == state["atBody"] == "light"
        assert state["background"] == LIGHT_BG and "light" in state["scheme"]

        # And back to dark: also remembered across pages.
        page.click("[data-theme-toggle]")
        page.goto(f"{BASE_URL}/mentions-legales")
        state = page.evaluate(STATE_JS)
        assert state["theme"] == state["atBody"] == "dark" and state["stored"] == "dark"
        assert state["bars"] == ["#0b0b0c", "#0b0b0c"]
        context.close()

        # Light system, no choice: light.
        context = browser.new_context(color_scheme="light")
        context.add_init_script(THEME_AT_BODY)
        page = context.new_page()
        page.goto(f"{BASE_URL}/login")
        state = page.evaluate(STATE_JS)
        assert state["theme"] == state["atBody"] == "light" and state["pressed"] == "false"
        context.close()
        browser.close()


def _focused(page) -> dict:  # type: ignore[no-untyped-def]
    return page.evaluate(
        """() => {
          const a = document.activeElement;
          const menu = a && a.closest('[data-menu]');
          const button = menu ? menu.querySelector('.menu-button') : null;
          return {
            id: a ? a.id : null,
            text: a ? a.textContent.trim().replace(/\\s+/g, ' ') : null,
            role: a ? a.getAttribute('role') : null,
            isButton: a ? a.classList.contains('menu-button') : false,
            menu: button ? button.id : null,
            open: menu ? menu.querySelector('.menu-list').classList.contains('open') : false,
            expanded: button ? button.getAttribute('aria-expanded') : null,
            hasDelete: menu ? Boolean(menu.querySelector('[data-menu-confirm]')) : false,
          };
        }"""
    )


@needs_admin
@pytest.mark.parametrize("engine", ENGINES)
def test_actions_menu_with_the_keyboard(engine):
    with sync_api.sync_playwright() as p:
        browser = launch(p, engine)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        login(page, BASE_URL, SUPER_EMAIL, SUPER_PASSWORD)
        page.goto(f"{BASE_URL}/admin/users")

        # Tab reaches the menu buttons (also in Safari / WebKit, which skips plain buttons):
        # from the status filter to the first row whose menu has every action.
        page.focus("#filter-status")
        for _ in range(60):
            page.keyboard.press("Tab")
            state = _focused(page)
            if state["isButton"] and state["hasDelete"]:
                break
        else:
            pytest.fail("Tab never reached a full 'Actions' menu button")
        button = state["id"]
        assert state["expanded"] == "false" and not state["open"]

        # Enter opens it on the first action; arrows, Home and End move.
        page.keyboard.press("Enter")
        state = _focused(page)
        assert state["open"] and state["expanded"] == "true" and state["role"] == "menuitem"
        first = state["text"]
        page.keyboard.press("ArrowDown")
        assert _focused(page)["text"] not in (first, None)
        page.keyboard.press("End")
        assert _focused(page)["text"] == "Supprimer…"
        page.keyboard.press("ArrowDown")  # wraps around
        assert _focused(page)["text"] == first
        page.keyboard.press("ArrowUp")
        assert _focused(page)["text"] == "Supprimer…"
        page.keyboard.press("Home")
        assert _focused(page)["text"] == first

        # Escape closes it and gives the focus back to the button.
        page.keyboard.press("Escape")
        state = _focused(page)
        assert state["id"] == button and not state["open"] and state["expanded"] == "false"

        # Space opens it too; ArrowUp on the button opens it on the last action.
        page.keyboard.press(" ")
        assert _focused(page)["open"] and _focused(page)["text"] == first
        page.keyboard.press("Escape")
        page.keyboard.press("ArrowUp")
        assert _focused(page)["text"] == "Supprimer…"

        # "Supprimer…" reveals the confirmation (focused); Escape closes and hides it again.
        page.keyboard.press("Enter")
        assert _focused(page)["text"] == "Confirmer la suppression"
        page.keyboard.press("Escape")
        assert _focused(page)["id"] == button
        page.keyboard.press("Enter")
        page.keyboard.press("End")
        assert _focused(page)["text"] == "Supprimer…"  # the confirmation is hidden again

        # Tab closes the menu and moves on.
        page.keyboard.press("Tab")
        state = _focused(page)
        assert state["id"] != button and state["role"] != "menuitem"
        assert page.locator(".menu-list.open").count() == 0

        # A click outside closes an open menu.
        page.click(f"#{button}")
        assert page.locator(".menu-list.open").count() == 1
        page.click("h1")
        assert page.locator(".menu-list.open").count() == 0
        browser.close()


OVERFLOW_JS = """sel => {
  const table = document.querySelector(sel);
  const panel = table.closest('.panel');
  const t = table.getBoundingClientRect(), p = panel.getBoundingClientRect();
  return {
    page: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    tableRight: Math.round(t.right), panelRight: Math.round(p.right),
    cells: [...table.querySelectorAll('td, th')].filter(c => c.scrollWidth > c.clientWidth + 1
           && !c.querySelector('.clip, details')).length,
  };
}"""


@needs_admin
@pytest.mark.parametrize("engine", ENGINES)
def test_admin_tables_fit_at_1280(engine):
    """Users table and audit log: no horizontal scroll at 1280 px (one login per browser:
    the login rate limit)."""
    with sync_api.sync_playwright() as p:
        browser = launch(p, engine)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        login(page, BASE_URL, SUPER_EMAIL, SUPER_PASSWORD)
        for path, table in (("/admin/users", ".users-table"), ("/admin/audit", ".audit-table")):
            page.goto(f"{BASE_URL}{path}")
            state = page.evaluate(OVERFLOW_JS, table)
            assert state["page"] <= 0, (path, state)  # no horizontal scroll of the page
            assert state["tableRight"] <= state["panelRight"], (path, state)  # inside its panel
            assert state["cells"] == 0, (path, state)  # nothing spills out of its cell
        clips = page.locator(".audit-table td .clip")
        for i in range(min(clips.count(), 5)):  # IP / browser: full value in the title
            assert clips.nth(i).get_attribute("title") is not None
        browser.close()
