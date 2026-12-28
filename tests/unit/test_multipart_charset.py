# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""The charset a client puts in a multipart Content-Type must be ignored (CVE-2026-155725).

Starlette < 1.11.0 decoded field names and values with that charset: a client could pick a
costly codec such as "punycode" (an unauthenticated DoS, since verify_csrf parses the form
before checking the token), and the fields were read wrongly ("email" itself is valid
punycode). From 1.11.0 multipart fields are always read as UTF-8.
"""

from starlette.requests import Request
from starlette.types import Message


async def test_multipart_charset_chosen_by_the_client_is_ignored():
    body = b'--b\r\nContent-Disposition: form-data; name="email"\r\n\r\nabc\r\n--b--\r\n'
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/login",
        "headers": [
            (b"content-type", b"multipart/form-data; boundary=b; charset=punycode"),
            (b"content-length", str(len(body)).encode()),
        ],
    }

    async def receive() -> Message:
        return {"type": "http.request", "body": body, "more_body": False}

    request = Request(scope, receive)
    assert list((await request.form()).multi_items()) == [("email", "abc")]
