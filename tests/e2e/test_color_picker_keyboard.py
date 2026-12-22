# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Keyboard use of the doctor color picker (48 radios per doctor) in a real browser.

Not run in CI (needs Playwright browsers and a running app). Run it locally against the dev
stack with a group admin (settings page) and, optionally, a superadmin (user sheet):

    E2E_BASE_URL=http://localhost:8000 E2E_EMAIL=... E2E_PASSWORD=... \\
    E2E_SUPERADMIN_EMAIL=... E2E_SUPERADMIN_PASSWORD=... \\
        pytest tests/e2e/test_color_picker_keyboard.py -p no:cacheprovider --no-cov

The test changes the color of the second doctor of the settings table (and of the first
doctor's user sheet), then puts the original colors back. Works with Turnstile enabled
using Cloudflare's test keys (the widget passes on its own).
"""

import os

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

BASE_URL = os.environ.get("E2E_BASE_URL")
EMAIL = os.environ.get("E2E_EMAIL")
PASSWORD = os.environ.get("E2E_PASSWORD")
SUPER_EMAIL = os.environ.get("E2E_SUPERADMIN_EMAIL")
SUPER_PASSWORD = os.environ.get("E2E_SUPERADMIN_PASSWORD")

pytestmark = pytest.mark.skipif(
    not (BASE_URL and EMAIL and PASSWORD), reason="E2E_BASE_URL / E2E_EMAIL / E2E_PASSWORD unset"
)

STATE_JS = """() => {
  const a = document.activeElement;
  const swatch = a && a.closest ? a.closest('.color-swatch') : null;
  const box = swatch ? swatch.getBoundingClientRect() : null;
  return {
    tag: a ? a.tagName : null,
    name: a ? a.getAttribute('name') : null,
    value: a ? a.value : null,
    checked: a ? a.checked === true : false,
    row: a && a.closest('.color-row') ? a.closest('.color-row').getAttribute('aria-label') : null,
    x: box ? box.left + box.width / 2 + scrollX : null,  // page coordinates (focus scrolls)
    y: box ? box.top + box.height / 2 + scrollY : null,
    outline: swatch ? getComputedStyle(swatch).outlineStyle : null,
  };
}"""


def _launch(playwright, engine: str):
    try:
        if engine == "chromium":
            return playwright.chromium.launch(channel=os.environ.get("E2E_BROWSER_CHANNEL"))
        return playwright.webkit.launch()
    except Exception as exc:  # browser not installed
        pytest.skip(f"{engine} unavailable: {exc}")


def _login(page, email: str, password: str) -> None:
    page.goto(f"{BASE_URL}/login")
    page.fill("#email", email)
    page.fill("#password", password)
    if page.locator(".cf-turnstile").count():  # Turnstile on: wait for the (test) token
        page.wait_for_function(
            "() => (document.querySelector('[name=\"cf-turnstile-response\"]') || {}).value",
            timeout=20000,
        )
    with page.expect_navigation():
        page.click("button[type=submit]")
    assert "/login" not in page.url, "login failed (rate limited? wait a minute)"


def _state(page) -> dict:
    return page.evaluate(STATE_JS)


def _assert_group(page, picker) -> None:
    """48 radios sharing one name, hidden visually only (focusable), with a roving tabindex:
    the selected one is the only Tab stop (Safari skips radios without tabindex)."""
    info = picker.evaluate(
        """el => [...el.querySelectorAll('input[type=radio]')].map(i => {
             const s = getComputedStyle(i);
             return {name: i.name, display: s.display, visibility: s.visibility,
                     hidden: i.hidden, tab: i.tabIndex, checked: i.checked};
           })"""
    )
    assert len(info) == 48
    assert {r["name"] for r in info} == {"color"}
    assert all(r["display"] != "none" and r["visibility"] != "hidden" for r in info)
    assert not any(r["hidden"] for r in info)
    assert [r["tab"] for r in info if r["checked"]] == [0]
    assert sorted(r["tab"] for r in info) == [-1] * 47 + [0]


def _open_picker(page, index: int):
    summary = page.locator("details.color-details summary").nth(index)
    summary.click()
    return summary


@pytest.mark.parametrize("engine", ["chromium", "webkit"])
def test_settings_picker_keyboard(engine):
    with sync_api.sync_playwright() as p:
        browser = _launch(p, engine)
        page = browser.new_page()
        violations: list[str] = []
        page.on(
            "console",
            lambda m: violations.append(m.text) if "Content Security Policy" in m.text else None,
        )
        _login(page, EMAIL, PASSWORD)
        page.goto(f"{BASE_URL}/parametres#apparence")
        _open_picker(page, 1)
        picker = page.locator("details.color-details[open] .color-picker")
        _assert_group(page, picker)
        original = picker.locator("input:checked").get_attribute("value")

        # The grid is a single Tab stop on the selected color, the next Tab leaves the grid.
        if engine == "chromium":
            page.keyboard.press("Tab")  # from the summary that opened the picker
        else:  # WebKit does not Tab out of a <summary>: come back from the next doctor's
            page.locator("details.color-details summary").nth(2).focus()
            page.keyboard.press("Shift+Tab")
        start = _state(page)
        assert start["name"] == "color" and start["value"] == original and start["checked"]
        assert start["outline"] not in (None, "none")  # visible focus ring
        page.keyboard.press("Tab")
        assert _state(page)["name"] != "color"
        page.keyboard.press("Shift+Tab")
        assert _state(page)["value"] == original

        # Left / Right: neighbours within the row, selected as they get the focus.
        page.keyboard.press("ArrowRight")
        right = _state(page)
        assert right["checked"] and right["value"] != original and right["row"] == start["row"]
        page.keyboard.press("ArrowLeft")
        assert _state(page)["value"] == original

        # Down / Up: the adjacent line, same column.
        page.keyboard.press("ArrowDown")
        down = _state(page)
        assert down["checked"] and down["y"] > start["y"] and abs(down["x"] - start["x"]) < 4
        page.keyboard.press("ArrowUp")
        back = _state(page)
        assert back["value"] == original and abs(back["y"] - start["y"]) < 1

        # Delayed save (400 ms after the last move), then the table is swapped and the focus
        # comes back to the selected color.
        with page.expect_response(lambda r: r.url.endswith("/apparence/couleur")) as saved:
            page.keyboard.press("ArrowRight")
            page.keyboard.press("ArrowRight")
        assert saved.value.status == 200
        page.wait_for_timeout(300)  # settle
        after = _state(page)
        assert after["name"] == "color" and after["checked"] and after["outline"] != "none"
        assert after["value"] not in (original, right["value"])  # two steps right
        page.reload()
        _open_picker(page, 1)
        checked = page.locator("details.color-details[open] input:checked")
        assert checked.get_attribute("value") == after["value"]

        # Put the original color back.
        restore = page.locator(f'details.color-details[open] input[value="{original}"]')
        with page.expect_response(lambda r: r.url.endswith("/apparence/couleur")):
            restore.evaluate(
                "el => { el.checked = true;"
                " el.dispatchEvent(new Event('change', {bubbles: true})); }"
            )
        assert violations == []
        browser.close()


@pytest.mark.skipif(
    not (SUPER_EMAIL and SUPER_PASSWORD),
    reason="E2E_SUPERADMIN_EMAIL / E2E_SUPERADMIN_PASSWORD unset",
)
@pytest.mark.parametrize("engine", ["chromium", "webkit"])
def test_user_sheet_picker_keyboard(engine):
    with sync_api.sync_playwright() as p:
        browser = _launch(p, engine)
        page = browser.new_page()
        _login(page, SUPER_EMAIL, SUPER_PASSWORD)
        page.goto(f"{BASE_URL}/admin/users")
        links = page.locator("a[href^='/admin/users/']")
        sheets = [links.nth(i).get_attribute("href") for i in range(min(links.count(), 10))]
        picker = page.locator("form[data-color-picker] .color-picker")
        for sheet in sheets:  # the first user with a clinic (superadmins have none)
            page.goto(f"{BASE_URL}{sheet}")
            if picker.count():
                break
        else:
            pytest.skip("no user with a clinic among the first ones")
        _assert_group(page, picker)
        original = picker.locator("input:checked").get_attribute("value")

        picker.locator("input:checked").focus()
        page.keyboard.press("ArrowDown")
        moved = _state(page)
        assert moved["checked"] and moved["value"] != original
        page.keyboard.press("Tab")
        left = _state(page)
        # The next Tab leaves the grid (the save button; WebKit, like Safari by default, skips
        # buttons and goes to the next text field).
        assert left["name"] != "color", left
        with page.expect_navigation():
            page.click("form[data-color-picker] button[type=submit]")
        assert (
            page.locator("form[data-color-picker] input:checked").get_attribute("value")
            == moved["value"]
        )

        page.locator(f'form[data-color-picker] label:has(input[value="{original}"])').click()
        with page.expect_navigation():
            page.click("form[data-color-picker] button[type=submit]")
        browser.close()
