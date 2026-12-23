# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""CSP nonce in a real browser (Chromium and WebKit): what Cloudflare Bot Fight Mode does is
reproduced by rewriting the page on its way to the browser. An inline script carrying the
nonce of the response's CSP header runs; one without it is still blocked.

Not run in CI (needs Playwright browsers and a running app). No account needed:

    E2E_BASE_URL=http://localhost:8000 \\
        pytest tests/e2e/test_csp_nonce.py -p no:cacheprovider --no-cov
"""

import os
import re

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

from tests.e2e.browser import ENGINES, launch  # noqa: E402

BASE_URL = os.environ.get("E2E_BASE_URL")
pytestmark = pytest.mark.skipif(not BASE_URL, reason="E2E_BASE_URL unset")


@pytest.mark.parametrize("engine", ENGINES)
def test_inline_script_with_the_header_nonce_runs(engine):
    with sync_api.sync_playwright() as p:
        browser = launch(p, engine)
        page = browser.new_page()
        seen: dict[str, str] = {}

        def inject(route):  # type: ignore[no-untyped-def]
            response = route.fetch()
            policy = response.headers["content-security-policy"]
            match = re.search(r"'nonce-([A-Za-z0-9_-]+)'", policy)
            assert match and "unsafe-inline" not in policy, policy
            seen["nonce"] = match.group(1)
            body = response.text().replace(
                "</body>",
                f'<script nonce="{match.group(1)}">window.__withNonce = true;</script>'
                "<script>window.__withoutNonce = true;</script></body>",
            )
            route.fulfill(response=response, body=body)

        page.route(f"{BASE_URL}/login", inject)
        errors: list[str] = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(f"{BASE_URL}/login")
        page.wait_for_load_state("load")
        assert page.evaluate("window.__withNonce") is True
        assert page.evaluate("window.__withoutNonce") is None  # blocked by the CSP
        assert any("Content Security Policy" in e or "script" in e for e in errors), errors

        # A new response, a new nonce.
        first = seen["nonce"]
        page.reload()
        assert seen["nonce"] != first
        browser.close()
