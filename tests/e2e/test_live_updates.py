# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Live updates between two doctors (real browsers, Server-Sent Events): each one sees the
other in "Aussi en ligne", a draft change made by the first one shows up on the second one's
/resultats without a reload, and so does its cancellation ("Annuler").

Not run in CI (needs Playwright browsers and a running app). Run it locally against the dev
stack with two doctors of the same group, whose active generation is visible in /resultats
and has no pending draft:

    E2E_BASE_URL=http://localhost:8000 E2E_EMAIL=... E2E_PASSWORD=... \\
        E2E_SECOND_EMAIL=... E2E_SECOND_PASSWORD=... \\
        pytest tests/e2e/test_live_updates.py -p no:cacheprovider --no-cov

E2E_SECOND_PASSWORD defaults to E2E_PASSWORD. The draft is cancelled at the end (also if a
check fails): "Enregistrer" is never pressed, so no planning changes and no e-mail is sent.
"""

import os
import re

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

from tests.e2e.browser import ENGINES, launch, login  # noqa: E402

BASE_URL = os.environ.get("E2E_BASE_URL")
EMAIL = os.environ.get("E2E_EMAIL")
PASSWORD = os.environ.get("E2E_PASSWORD")
SECOND_EMAIL = os.environ.get("E2E_SECOND_EMAIL")
SECOND_PASSWORD = os.environ.get("E2E_SECOND_PASSWORD") or PASSWORD
LIVE_TIMEOUT = 15000  # ms: SSE connection, heartbeat and the planning refresh
DRAFTED = re.compile(r"\bdrafted\b")

pytestmark = pytest.mark.skipif(
    not (BASE_URL and EMAIL and PASSWORD and SECOND_EMAIL),
    reason="E2E_BASE_URL / E2E_EMAIL / E2E_PASSWORD / E2E_SECOND_EMAIL unset",
)


@pytest.fixture(scope="module")
def sessions(tmp_path_factory):
    """Log both doctors in once for the module (the login is rate limited per IP)."""
    folder = tmp_path_factory.mktemp("e2e-live")
    paths = []
    with sync_api.sync_playwright() as p:
        browser = launch(p, "chromium")
        for index, (email, password) in enumerate(
            ((EMAIL, PASSWORD), (SECOND_EMAIL, SECOND_PASSWORD))
        ):
            context = browser.new_context()
            login(context.new_page(), BASE_URL, email, password)
            path = folder / f"doctor{index}.json"
            context.storage_state(path=str(path))
            context.close()
            paths.append(str(path))
        browser.close()
    return paths


def _open(browser, state: str):  # type: ignore[no-untyped-def]
    # Separate contexts: two independent sessions, cookies and SSE connections.
    context = browser.new_context(
        storage_state=state, viewport={"width": 1280, "height": 900}, service_workers="block"
    )
    page = context.new_page()
    violations: list[str] = []
    page.on(
        "console",
        lambda m: violations.append(m.text) if "Content Security Policy" in m.text else None,
    )
    return page, violations


@pytest.mark.parametrize("engine", ENGINES)
def test_draft_changes_reach_the_other_doctor_live(engine, sessions):
    expect = sync_api.expect
    with sync_api.sync_playwright() as p:
        browser = launch(p, engine)
        first, first_violations = _open(browser, sessions[0])
        second, second_violations = _open(browser, sessions[1])
        try:
            # The same planning on both pages.
            first.goto(f"{BASE_URL}/resultats")
            link = first.locator("a[href*='generation=']").first.get_attribute("href")
            generation = re.search(r"generation=([0-9a-f-]+)", link or "")
            assert generation, "no active generation in /resultats"
            url = f"{BASE_URL}/resultats?generation={generation.group(1)}"
            first.goto(url)
            second.goto(url)
            for page in (first, second):
                assert page.locator(".draft-banner").count() == 0, "a draft is already pending"
            first_code = first.locator("body").get_attribute("data-self")
            second_code = second.locator("body").get_attribute("data-self")
            assert first_code and second_code and first_code != second_code

            # Each one sees the other in "Aussi en ligne".
            expect(first.locator("#presence")).to_contain_text(
                f"Aussi en ligne : {second_code}", timeout=LIVE_TIMEOUT
            )
            expect(second.locator("#presence")).to_contain_text(
                f"Aussi en ligne : {first_code}", timeout=LIVE_TIMEOUT
            )

            # From here on the second page must not reload: a reload would drop this marker
            # and fire a main-frame navigation.
            second.evaluate("() => { window.liveUpdatesMarker = 'kept'; }")
            navigations: list[str] = []
            second.on(
                "framenavigated",
                lambda frame: navigations.append(frame.url) if frame == second.main_frame else None,
            )

            # The first doctor changes a day (draft only).
            cell = first.locator("a.month-cell.clickable").first
            day = cell.get_attribute("id")
            assert day
            cell.click()
            option = first.locator("#modal button.modal-option:not(.selected):not(.none)").first
            expect(option).to_be_visible(timeout=LIVE_TIMEOUT)
            with first.expect_response(
                lambda r: r.request.method == "POST" and "/resultats/jour/" in r.url
            ) as changed:
                option.click()
            assert changed.value.status == 204

            # The second doctor sees it without reloading.
            expect(second.locator(".draft-banner")).to_be_visible(timeout=LIVE_TIMEOUT)
            expect(second.locator(".draft-banner")).to_contain_text(
                "1 modification non enregistrée"
            )
            expect(second.locator(f"#{day}")).to_have_class(DRAFTED, timeout=LIVE_TIMEOUT)

            # "Annuler" on the first page: the draft disappears on the second one.
            with first.expect_navigation():
                first.locator(".draft-banner button", has_text="Annuler").click()
            expect(first.locator(".draft-banner")).to_have_count(0)
            expect(second.locator(".draft-banner")).to_have_count(0, timeout=LIVE_TIMEOUT)
            expect(second.locator(f"#{day}")).not_to_have_class(DRAFTED, timeout=LIVE_TIMEOUT)

            assert second.evaluate("() => window.liveUpdatesMarker") == "kept"
            assert navigations == []
            assert first_violations == [] and second_violations == []
        finally:
            # Leave the local database as it was: never save, cancel a leftover draft.
            if first.locator(".draft-banner").count():
                first.locator(".draft-banner button", has_text="Annuler").click()
                first.wait_for_load_state("load")
            browser.close()
