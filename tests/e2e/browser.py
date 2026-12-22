# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Shared Playwright helpers of the e2e tests (browser launch, login through Turnstile)."""

import os

import pytest

ENGINES = ["chromium", "webkit"]


def launch(playwright, engine: str):  # type: ignore[no-untyped-def]
    """Chromium (E2E_BROWSER_CHANNEL picks e.g. "chrome") or WebKit; skip if not installed."""
    try:
        if engine == "chromium":
            return playwright.chromium.launch(channel=os.environ.get("E2E_BROWSER_CHANNEL"))
        return playwright.webkit.launch()
    except Exception as exc:  # browser not installed
        pytest.skip(f"{engine} unavailable: {exc}")


def login(page, base_url: str, email: str, password: str) -> None:  # type: ignore[no-untyped-def]
    """Log in; with Turnstile on (Cloudflare test keys), wait for the widget's token."""
    page.goto(f"{base_url}/login")
    page.fill("#email", email)
    page.fill("#password", password)
    if page.locator(".cf-turnstile").count():
        page.wait_for_function(
            "() => (document.querySelector('[name=\"cf-turnstile-response\"]') || {}).value",
            timeout=20000,
        )
    with page.expect_navigation():
        page.click("button[type=submit]")
    assert "/login" not in page.url, "login failed (rate limited? wait a minute)"
