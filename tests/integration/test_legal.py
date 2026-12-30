# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Public legal pages and footer links."""

import re
from datetime import date

import pytest

from app.models.user import CURRENT_TERMS_VERSION
from tests.conftest import login

pytestmark = pytest.mark.db

PAGES = {
    "/mentions-legales": "Mentions légales",
    "/politique-confidentialite": "Politique de confidentialité",
    "/cgu": "Conditions générales d'utilisation",
}
FOOTER_LINKS = [f'href="{url}"' for url in PAGES]


@pytest.mark.parametrize(("url", "title"), PAGES.items())
async def test_legal_pages_are_public(client, db, url, title):
    response = await client.get(url)
    assert response.status_code == 200  # no redirect to /login
    assert f"<h1>{title}</h1>" in response.text
    assert all(link in response.text for link in FOOTER_LINKS)


async def test_legal_notice_publisher_and_host(client, db):
    text = (await client.get("/mentions-legales")).text
    for expected in (
        "Arrakis IT Services",
        "Juan Manuel Suárez",
        "16, rue du X Septembre, L-8048 Strassen, Luxembourg",
        "info@arrakis.lu",
        "https://www.arrakis.lu",
        "Hetzner Online GmbH",
        "Industriestr. 25, 91710 Gunzenhausen, Allemagne",
        "https://www.hetzner.com",
        "RCS Luxembourg</dt><dd>A45540",
        "TVA intracommunautaire</dt><dd>LU36093439",
        "RCS Luxembourg A45540 — TVA LU36093439",
    ):
        assert expected in text, expected


async def test_privacy_and_terms_key_clauses(client, db):
    privacy = (await client.get("/politique-confidentialite")).text
    for expected in (
        "MailerSend",
        "Sentry",
        "Hetzner",
        "Cloudflare",
        "CNPD",
        "pg_session",
        "portabilité",
    ):
        assert expected in privacy, expected
    assert "Brevo" not in privacy
    terms = (await client.get("/cgu")).text
    assert "droit luxembourgeois" in terms and "tribunaux de\n    Luxembourg" in terms


def _flat(html: str) -> str:
    """Page text with the template's line breaks folded, to match sentences."""
    return re.sub(r"\s+", " ", html)


async def test_roles_retention_and_providers_in_terms_and_privacy(client, db):
    privacy = _flat((await client.get("/politique-confidentialite")).text)
    terms = _flat((await client.get("/cgu")).text)
    for page in (privacy, terms):
        assert "12 mois" in page and "sous-traitant" in page
    assert "en tant que sous-traitant" in privacy
    assert "contrat de sous-traitance au sens de l'article 28 du RGPD" in terms
    assert "<h3>7.6 Durée et fin</h3>" in terms
    assert "Cloudflare, Inc. (États-Unis) : acheminement et protection" in privacy
    assert "Les données expirées sont effacées automatiquement chaque nuit." in privacy
    assert "la poursuite de l'utilisation du Service vaut acceptation" not in terms
    assert "doivent accepter la nouvelle version avant de continuer" in terms


FRENCH_MONTHS = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]


async def test_terms_date_is_the_current_terms_version(client, db):
    """Changing the CGU date without CURRENT_TERMS_VERSION (or the reverse) fails here."""
    version = date.fromisoformat(CURRENT_TERMS_VERSION)
    shown = f"{version.day} {FRENCH_MONTHS[version.month - 1]} {version.year}"
    terms = (await client.get("/cgu")).text
    assert re.findall(r"Dernière mise à jour : ([^<]+)<", terms) == [shown]


async def test_footer_on_authenticated_pages(client, db, make_clinic, make_user):
    await make_user("doc@ex.lu", clinic=await make_clinic())
    await login(client, "doc@ex.lu")
    page = await client.get("/")
    assert page.status_code == 200
    assert all(link in page.text for link in FOOTER_LINKS)


async def test_reset_form_has_no_terms_checkbox(client, db, mailer, make_clinic, make_user):
    """Only the first password (invitation) asks for the terms; a reset does not."""
    from tests.conftest import post_form

    user = await make_user("doc@ex.lu", clinic=await make_clinic(), accepted_terms=False)
    await post_form(client, "/reset", {"email": "doc@ex.lu"})
    link = mailer.last_link()
    assert 'name="accept_terms"' not in (await client.get(link)).text
    done = await post_form(
        client, link, {"password": "a-new-password-42", "password_confirm": "a-new-password-42"}
    )
    assert done.status_code == 303
    await db.refresh(user)
    assert user.accepted_terms_at is None and user.terms_pending
