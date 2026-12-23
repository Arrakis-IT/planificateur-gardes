# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Security headers on every response (brief §8).

Content-Security-Policy notes
-----------------------------
* No inline scripts of ours: HTMX and app.js are self-hosted files, HTMX indicator styles
  are disabled and there are no `on*=` handlers. `script-src 'self'` is enough for them.
* A random nonce per response is added to `script-src` (`'nonce-…'`), never
  `'unsafe-inline'`: Cloudflare (Bot Fight Mode, Free plan, cannot be turned off) injects
  an inline script before </body> and gives it the nonce it finds in this header (not in a
  <meta>). Our own <script> tags need no nonce (all have a `src`). The nonce is new for
  every response and HTML responses are `Cache-Control: no-store`, so a page and its nonce
  are never reused. It is also in `request.state.csp_nonce` for the templates.
* `style-src 'self'` forbids <style> blocks (the PDF template has one, but it is rendered by
  WeasyPrint server-side and never served to browsers).
* No `style="…"` attributes either (no `style-src-attr` relaxation, so `style-src 'self'`
  also blocks them): doctor colors are classes `dc-<key>` defined in the static
  /static/css/doctor-colors.css (generated from app/services/doctor_colors.py). A test
  checks that the web templates contain no style attribute.
* Cloudflare Turnstile (when enabled) needs its script and iframe origin.
* `upgrade-insecure-requests` and HSTS are production only (local dev runs over HTTP).
"""

import secrets

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import Settings, get_settings

SELF_SOURCE = "'self'"
TURNSTILE_ORIGIN = "https://challenges.cloudflare.com"
HSTS = "max-age=63072000; includeSubDomains; preload"
PERMISSIONS_POLICY = "geolocation=(), microphone=(), camera=(), payment=()"
CSP_HEADER = "Content-Security-Policy"
NONCE_BYTES = 16  # 128 bits, base64url (allowed in a CSP nonce-source)
_NONCE_SLOT = "__csp_nonce__"


def new_nonce() -> str:
    """A fresh, unpredictable CSP nonce."""
    return secrets.token_urlsafe(NONCE_BYTES)


def content_security_policy(settings: Settings, nonce: str | None = None) -> str:
    """The CSP header value for the current configuration (with `nonce` in script-src)."""
    script_src = [SELF_SOURCE]
    if nonce:
        script_src.append(f"'nonce-{nonce}'")
    directives: dict[str, list[str]] = {
        "default-src": [SELF_SOURCE],
        "script-src": script_src,
        "style-src": [SELF_SOURCE],
        "img-src": [SELF_SOURCE, "data:"],
        "font-src": [SELF_SOURCE],
        "connect-src": [SELF_SOURCE],  # HTMX requests and the SSE stream
        "form-action": [SELF_SOURCE],
        "frame-ancestors": ["'none'"],
        "base-uri": [SELF_SOURCE],
        "object-src": ["'none'"],
        "manifest-src": [SELF_SOURCE],
        "worker-src": [SELF_SOURCE],
    }
    if settings.turnstile_enabled:
        script_src.append(TURNSTILE_ORIGIN)
        directives["frame-src"] = [TURNSTILE_ORIGIN]
    policy = "; ".join(f"{name} {' '.join(values)}" for name, values in directives.items())
    if settings.is_production:
        policy += "; upgrade-insecure-requests"
    return policy


def security_headers(settings: Settings) -> dict[str, str]:
    """Headers added to every response (the CSP without its per-response nonce)."""
    headers = {
        CSP_HEADER: content_security_policy(settings),
        "X-Frame-Options": "DENY",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": PERMISSIONS_POLICY,
        "Cross-Origin-Opener-Policy": "same-origin",
        "Cross-Origin-Resource-Policy": "same-origin",
    }
    if settings.is_production:
        headers["Strict-Transport-Security"] = HSTS
    return headers


class SecurityHeadersMiddleware:
    """Pure ASGI middleware (does not buffer streaming responses such as SSE)."""

    def __init__(self, app: ASGIApp, settings: Settings | None = None) -> None:
        self.app = app
        settings = settings or get_settings()
        headers = security_headers(settings)
        del headers[CSP_HEADER]  # built per response, with its own nonce
        self._headers = list(headers.items())
        self._csp = content_security_policy(settings, nonce=_NONCE_SLOT)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        nonce = new_nonce()
        scope.setdefault("state", {})["csp_nonce"] = nonce
        extra = [*self._headers, (CSP_HEADER, self._csp.replace(_NONCE_SLOT, nonce))]

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in extra:
                    if name not in headers:
                        headers[name] = value
                # Authenticated pages must not be stored by browsers or shared caches, and a
                # page must never be served again with the nonce of another response.
                is_html = headers.get("content-type", "").startswith("text/html")
                if is_html and "no-store" not in headers.get("cache-control", ""):
                    headers["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, send_with_headers)
