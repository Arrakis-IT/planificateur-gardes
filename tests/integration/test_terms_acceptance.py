# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Users must accept the current version of the terms first: users created before 0.6.0
(nothing accepted) and users who accepted an earlier version."""

import asyncio
from datetime import UTC, datetime

import pytest
from alembic.config import Config
from sqlalchemy import func, select, text

from alembic import command
from app.db import dispose_engine
from app.models import AuditLog
from app.models.user import CURRENT_TERMS_VERSION
from tests.conftest import login, post_form

pytestmark = pytest.mark.db

PAGE = "/acceptation-cgu"


@pytest.fixture
async def legacy_user(db, make_clinic, make_user):
    return await make_user("old@ex.lu", clinic=await make_clinic(), accepted_terms=False)


async def test_login_leads_to_the_blocking_acceptance_page(client, db, legacy_user):
    response = await login(client, "old@ex.lu")
    assert response.status_code == 303
    for url in ("/", "/conges", "/parametres", "/resultats"):
        blocked = await client.get(url)
        assert blocked.status_code == 303 and blocked.headers["location"] == PAGE, url
    page = await client.get(PAGE)
    assert page.status_code == 200
    assert 'name="accept_terms"' in page.text and "required" in page.text
    assert 'href="/cgu"' in page.text and 'href="/politique-confidentialite"' in page.text
    # No live features (SSE / heartbeat would only bounce back here) and no clinic navigation.
    assert "data-live" not in page.text and 'href="/conges"' not in page.text
    assert 'href="/parametres"' not in page.text and 'action="/logout"' in page.text
    assert 'href="/aide"' not in page.text
    assert (await client.get("/cgu")).status_code == 200  # the terms stay readable


async def test_refused_without_the_checkbox(client, db, legacy_user):
    await login(client, "old@ex.lu")
    response = await post_form(client, PAGE, {})
    assert response.status_code == 400 and "Vous devez accepter" in response.text
    await db.refresh(legacy_user)
    assert legacy_user.accepted_terms_at is None
    assert (await client.get("/")).headers["location"] == PAGE


async def test_accepting_lets_the_user_in_and_is_audited(client, db, legacy_user):
    await login(client, "old@ex.lu")
    response = await post_form(client, PAGE, {"accept_terms": "true"})
    assert response.status_code == 303 and response.headers["location"] == "/"
    assert (await client.get("/")).status_code == 200
    await db.refresh(legacy_user)
    assert legacy_user.accepted_terms_at is not None
    assert legacy_user.accepted_terms_version == CURRENT_TERMS_VERSION
    entry = await db.scalar(select(AuditLog).where(AuditLog.action == "terms_accepted_retroactive"))
    assert entry.user_id == legacy_user.id and entry.target_id == str(legacy_user.id)
    assert entry.meta == {"version": CURRENT_TERMS_VERSION}
    # Once accepted: the page sends home, next logins go straight in.
    assert (await client.get(PAGE)).headers["location"] == "/"
    await post_form(client, "/logout")
    assert (await login(client, "old@ex.lu")).headers["location"] == "/"
    assert (await client.get("/")).status_code == 200


async def test_logout_without_accepting_asks_again_next_time(client, db, legacy_user):
    await login(client, "old@ex.lu")
    assert (await post_form(client, "/logout")).headers["location"] == "/login"
    await login(client, "old@ex.lu")
    assert (await client.get("/")).headers["location"] == PAGE
    count = await db.scalar(
        select(func.count()).where(AuditLog.action == "terms_accepted_retroactive")
    )
    assert count == 0


async def test_users_who_accepted_are_not_bothered(client, db, make_clinic, make_user):
    await make_user("new@ex.lu", clinic=await make_clinic())
    await login(client, "new@ex.lu")
    assert (await client.get("/")).status_code == 200


# --- No redirect loop when both gates are pending (terms + forced password change) ----------


async def _follow(client, url: str, max_hops: int = 5):
    """GET with redirects followed by hand; fails on a loop instead of hanging."""
    hops = [url]
    for _ in range(max_hops):
        response = await client.get(url)
        if response.status_code != 303:
            return response, hops
        url = response.headers["location"]
        hops.append(url)
    raise AssertionError(f"redirect loop: {hops}")


@pytest.fixture
async def reset_legacy_user(db, make_clinic, make_user):
    """Old account (terms never accepted) whose password an admin just reset."""
    return await make_user(
        "old@ex.lu", clinic=await make_clinic(), accepted_terms=False, must_change_password=True
    )


async def test_login_after_admin_reset_reaches_the_acceptance_page(client, db, reset_legacy_user):
    login_response = await login(client, "old@ex.lu")
    page, hops = await _follow(client, login_response.headers["location"])
    assert page.status_code == 200 and hops[-1] == PAGE
    assert 'name="accept_terms"' in page.text


async def test_accepting_then_leads_to_the_forced_password_change(client, db, reset_legacy_user):
    await login(client, "old@ex.lu")
    response = await post_form(client, PAGE, {"accept_terms": "true"})
    assert response.status_code == 303 and response.headers["location"] == "/"
    page, hops = await _follow(client, "/")
    assert page.status_code == 200 and hops[-1] == "/parametres"
    assert "Vous devez choisir un nouveau mot de passe" in page.text
    await db.refresh(reset_legacy_user)
    assert reset_legacy_user.accepted_terms_at is not None


async def test_refusal_stays_on_the_acceptance_page(client, db, reset_legacy_user):
    await login(client, "old@ex.lu")
    response = await post_form(client, PAGE, {})
    assert response.status_code == 400 and "Vous devez accepter" in response.text
    page, hops = await _follow(client, "/")
    assert page.status_code == 200 and hops[-1] == PAGE


async def test_legal_pages_static_and_health_stay_reachable(client, db, reset_legacy_user):
    from app.static_assets import static_url

    await login(client, "old@ex.lu")
    for url in (
        "/mentions-legales",
        "/politique-confidentialite",
        "/cgu",
        "/health",
        static_url("css/app.css"),
    ):
        response = await client.get(url)
        assert response.status_code == 200, url
    logout = await post_form(client, "/logout")
    assert logout.status_code == 303 and logout.headers["location"] == "/login"


async def test_other_authenticated_pages_redirect_to_the_acceptance_page(
    client, db, reset_legacy_user
):
    await login(client, "old@ex.lu")
    for url in ("/", "/conges", "/sur-place", "/resultats", "/parametres", "/mois"):
        response = await client.get(url)
        assert response.status_code == 303 and response.headers["location"] == PAGE, url


# --- A new version of the terms ------------------------------------------------------------

UPDATED = "ont été mises à jour"
ADMIN_TEXT = (
    "En tant qu'administrateur du groupe, vous acceptez également l'article 7 des CGU "
    "(données personnelles) au nom de votre groupe."
)


async def _accepted_earlier(db, user, version: str | None = None):
    """Acceptance recorded for an earlier version (None: before migration 0016)."""
    user.accepted_terms_at = datetime(2026, 10, 20, tzinfo=UTC)
    user.accepted_terms_version = version
    await db.commit()
    return user


@pytest.mark.parametrize("version", [None, "2026-10-14"])
async def test_who_accepted_an_earlier_version_accepts_again(
    client, db, make_clinic, make_user, version
):
    user = await _accepted_earlier(
        db, await make_user("doc@ex.lu", clinic=await make_clinic()), version
    )
    await login(client, "doc@ex.lu")
    assert (await client.get("/")).headers["location"] == PAGE
    page = await client.get(PAGE)
    assert UPDATED in page.text and "Avant de continuer, merci de prendre" not in page.text
    assert 'href="/cgu"' in page.text and 'href="/politique-confidentialite"' in page.text
    assert ADMIN_TEXT not in page.text

    response = await post_form(client, PAGE, {"accept_terms": "true"})
    assert response.headers["location"] == "/"
    assert (await client.get("/")).status_code == 200
    await db.refresh(user)
    assert user.accepted_terms_version == CURRENT_TERMS_VERSION
    assert user.accepted_terms_at > datetime(2026, 10, 20, tzinfo=UTC)
    entry = await db.scalar(select(AuditLog).where(AuditLog.action == "terms_accepted"))
    assert entry.user_id == user.id and entry.meta == {"version": CURRENT_TERMS_VERSION}
    await post_form(client, "/logout")
    assert (await login(client, "doc@ex.lu")).headers["location"] == "/"
    assert (await client.get("/")).status_code == 200


async def test_never_accepted_keeps_the_first_text(client, db, legacy_user):
    await login(client, "old@ex.lu")
    page = await client.get(PAGE)
    assert "Avant de continuer, merci de prendre connaissance des" in page.text
    assert UPDATED not in page.text


async def test_group_admin_also_accepts_article_7_for_the_group(client, db, make_clinic, make_user):
    admin = await make_user("admin@ex.lu", clinic=await make_clinic())
    admin.is_group_admin = True
    await _accepted_earlier(db, admin)
    await login(client, "admin@ex.lu")
    page = await client.get(PAGE)
    assert UPDATED in page.text and ADMIN_TEXT in page.text


async def test_superadmin_accepts_too(client, db, make_user):
    superadmin = await _accepted_earlier(
        db, await make_user("root@ex.lu", is_superadmin=True), "2026-10-14"
    )
    await login(client, "root@ex.lu")
    for url in ("/admin", "/admin/users", "/admin/clinics"):
        assert (await client.get(url)).headers["location"] == PAGE, url
    page = await client.get(PAGE)
    assert UPDATED in page.text and ADMIN_TEXT not in page.text
    await post_form(client, PAGE, {"accept_terms": "true"})
    assert (await client.get("/admin/users")).status_code == 200
    await db.refresh(superadmin)
    assert superadmin.accepted_terms_version == CURRENT_TERMS_VERSION


async def test_impersonation_goes_by_the_superadmin_acceptance(client, db, make_clinic, make_user):
    await make_user("root@ex.lu", is_superadmin=True)
    doctor = await _accepted_earlier(db, await make_user("doc@ex.lu", clinic=await make_clinic()))
    await login(client, "root@ex.lu")
    await post_form(client, f"/admin/users/{doctor.id}/impersonate")
    # The doctor's own pending acceptance is not asked of the superadmin.
    assert (await client.get("/")).status_code == 200
    await db.refresh(doctor)
    assert doctor.accepted_terms_version is None


async def test_migration_0016_adds_and_drops_the_version(db):
    async def migrate(revision: str, *, down: bool = False) -> None:
        await dispose_engine()
        upgrade_or_downgrade = command.downgrade if down else command.upgrade
        await asyncio.to_thread(upgrade_or_downgrade, Config("alembic.ini"), revision)
        await dispose_engine()

    query = text(
        "SELECT data_type, is_nullable FROM information_schema.columns "
        "WHERE table_name = 'user' AND column_name = 'accepted_terms_version'"
    )
    await db.close()
    try:
        await migrate("0015", down=True)
        assert (await db.execute(query)).all() == []
        await db.execute(
            text(
                'INSERT INTO "user" (id, email, password_hash, full_name, doctor_code, color, '
                "is_superadmin, accepted_terms_at) VALUES "
                "(gen_random_uuid(), 'root@ex.lu', 'x', 'Root', 'RT', 'vif-025', true, now())"
            )
        )
        await db.commit()
        await db.close()

        await migrate("0016")
        assert (await db.execute(query)).all() == [("text", "YES")]
        # Not backfilled: the existing user accepts the current version at the next visit.
        version = await db.scalar(text('SELECT accepted_terms_version FROM "user"'))
        assert version is None
        await db.close()

        await migrate("0015", down=True)
        assert (await db.execute(query)).all() == []
        await db.close()
    finally:
        await db.close()
        await migrate("head")
