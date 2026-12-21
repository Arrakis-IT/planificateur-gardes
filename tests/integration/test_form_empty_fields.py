# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Empty form fields get the form's own message, not the generic 400 page.

FastAPI >= 0.149 treats an empty form value as missing: a required field then fails
validation and the generic "Données envoyées invalides." page is shown instead of the
route's message. The fields below default to "" so the route still decides.
"""

import pytest

from tests.conftest import DEFAULT_PASSWORD, login, post_form

pytestmark = pytest.mark.db

GENERIC_ERROR = "Données envoyées invalides."
PASSWORD_TOO_SHORT = "au moins 12 caractères"


@pytest.mark.parametrize(
    "data",
    [
        {"email": "", "password": ""},
        {"email": "doc@example.lu", "password": ""},
        {"email": "", "password": DEFAULT_PASSWORD},
    ],
)
async def test_login_with_empty_fields_shows_login_error(client, db, make_clinic, make_user, data):
    await make_user("doc@example.lu", clinic=await make_clinic())
    response = await post_form(client, "/login", data)
    assert response.status_code == 401
    assert "Identifiants invalides" in response.text
    assert GENERIC_ERROR not in response.text


async def test_reset_request_with_empty_email_looks_like_any_request(client, db, mailer):
    response = await post_form(client, "/reset", {"email": ""})
    assert response.status_code == 200 and "Vérifiez votre messagerie" in response.text
    assert mailer.sent == []


async def test_reset_link_with_empty_password_shows_password_rule(
    client, db, mailer, make_clinic, make_user
):
    await make_user("doc@example.lu", clinic=await make_clinic())
    await post_form(client, "/reset", {"email": "doc@example.lu"})
    response = await post_form(client, mailer.last_link(), {"password": "", "password_confirm": ""})
    assert response.status_code == 400
    assert PASSWORD_TOO_SHORT in response.text and GENERIC_ERROR not in response.text


async def test_change_password_with_empty_fields_shows_form_errors(
    client, db, make_clinic, make_user
):
    await make_user("doc@example.lu", clinic=await make_clinic())
    await login(client, "doc@example.lu")
    url = "/parametres/mot-de-passe"

    wrong_current = await post_form(
        client, url, {"current_password": "", "password": "x" * 12, "password_confirm": "x" * 12}
    )
    assert wrong_current.status_code == 400 and "actuel est incorrect" in wrong_current.text

    empty_new = await post_form(
        client, url, {"current_password": DEFAULT_PASSWORD, "password": "", "password_confirm": ""}
    )
    assert empty_new.status_code == 400 and PASSWORD_TOO_SHORT in empty_new.text
    assert GENERIC_ERROR not in wrong_current.text + empty_new.text


async def test_palette_change_with_empty_palette_shows_palette_error(
    client, db, make_clinic, make_user
):
    clinic = await make_clinic()
    admin = await make_user("admin@example.lu", clinic=clinic)
    admin.is_group_admin = True
    await db.commit()
    await login(client, "admin@example.lu")
    response = await post_form(client, "/parametres/apparence", {"palette": "", "confirm": "true"})
    assert response.status_code == 400
    assert "Palette inconnue." in response.text and GENERIC_ERROR not in response.text
