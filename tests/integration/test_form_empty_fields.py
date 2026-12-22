# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Empty form fields get the form's own message, not the generic 400 page.

FastAPI >= 0.149 treats an empty form value as missing: a required field then fails
validation and the generic "Données envoyées invalides." page is shown instead of the
route's message. The fields below default to "" so the route still decides.
"""

import pytest
from sqlalchemy import select

from app.models import AuditLog
from app.services import auth as auth_service
from tests.conftest import DEFAULT_PASSWORD, login, post_form

pytestmark = pytest.mark.db

GENERIC_ERROR = "Données envoyées invalides."
PASSWORD_TOO_SHORT = "au moins 12 caractères"


@pytest.fixture
def calls(monkeypatch):
    """Record user lookups and password comparisons made by the auth service."""
    seen: list[str] = []

    def spy(name, real):
        def wrapper(*args, **kwargs):
            seen.append(name)
            return real(*args, **kwargs)

        monkeypatch.setattr(auth_service, name, wrapper)

    lookup = auth_service.users_repo.get_user_by_email

    async def lookup_spy(*args, **kwargs):
        seen.append("get_user_by_email")
        return await lookup(*args, **kwargs)

    monkeypatch.setattr(auth_service.users_repo, "get_user_by_email", lookup_spy)
    spy("verify_password", auth_service.verify_password)
    spy("dummy_verify", auth_service.dummy_verify)
    return seen


@pytest.mark.parametrize(
    "data",
    [
        {"email": "", "password": ""},
        {"email": "doc@example.lu", "password": ""},
        {"email": "", "password": DEFAULT_PASSWORD},
        {"email": "   ", "password": DEFAULT_PASSWORD},
    ],
)
async def test_login_with_empty_fields_shows_login_error(
    client, db, make_clinic, make_user, calls, data
):
    await make_user("doc@example.lu", clinic=await make_clinic())
    response = await post_form(client, "/login", data)
    assert response.status_code == 401
    assert "Identifiants invalides" in response.text
    assert GENERIC_ERROR not in response.text
    # No user lookup and no password comparison (real or dummy) for an empty field.
    assert calls == []
    # Audited, but never counted as a failure on an account (no lock progress).
    entries = (await db.scalars(select(AuditLog).where(AuditLog.action == "login_failed"))).all()
    assert [(e.user_id, e.meta) for e in entries] == [(None, {"reason": "empty_fields"})]


async def test_login_with_both_fields_still_checks_the_password(
    client, db, make_clinic, make_user, calls
):
    await make_user("doc@example.lu", clinic=await make_clinic())
    response = await post_form(client, "/login", {"email": "doc@example.lu", "password": "nope"})
    assert response.status_code == 401
    assert calls == ["get_user_by_email", "verify_password"]


@pytest.mark.parametrize("email", ["", "   "])
async def test_reset_request_with_empty_email_looks_like_any_request(
    client, db, mailer, calls, email
):
    response = await post_form(client, "/reset", {"email": email})
    assert response.status_code == 200 and "Vérifiez votre messagerie" in response.text
    # No user lookup with an empty email, and no email sent (or attempted).
    assert calls == []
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


async def test_doctor_color_with_empty_color_shows_color_error(client, db, make_clinic, make_user):
    clinic = await make_clinic()
    admin = await make_user("admin@example.lu", clinic=clinic)
    admin.is_group_admin = True
    await db.commit()
    await login(client, "admin@example.lu")
    response = await post_form(
        client, "/parametres/apparence/couleur", {"user_id": str(admin.id), "color": ""}
    )
    assert response.status_code == 400
    assert "Couleur inconnue." in response.text and GENERIC_ERROR not in response.text
