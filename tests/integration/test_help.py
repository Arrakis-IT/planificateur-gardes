# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Guide d'utilisation (/aide): logged-in users only, the same text for everyone."""

import re

import pytest

from tests.conftest import login

pytestmark = pytest.mark.db

GROUP_SCREENS = ("/conges", "/desiderata", "/sur-place", "/generer", "/resultats", "/mois")


def _guide(page: str) -> str:
    return page[page.index('<article class="panel legal help">') : page.index("</article>")]


async def test_anonymous_is_sent_to_login_and_back(client, db):
    response = await client.get("/aide")
    assert response.status_code == 303
    assert response.headers["location"] == "/login?next=/aide"


@pytest.mark.parametrize("role", ["doctor", "group_admin", "superadmin"])
async def test_every_logged_in_user_reads_the_guide(client, db, make_clinic, make_user, role):
    clinic = await make_clinic()
    user = await make_user(
        "u@ex.lu",
        clinic=None if role == "superadmin" else clinic,
        is_superadmin=role == "superadmin",
    )
    if role == "group_admin":
        user.is_group_admin = True
        await db.commit()
    await login(client, "u@ex.lu")
    response = await client.get("/aide")
    assert response.status_code == 200
    page = response.text
    assert "<title>Guide d'utilisation — Arrakis IT</title>" in page
    assert "<h1>Guide d'utilisation</h1>" in page
    # Same text for everyone, the group admin section included.
    assert 'id="administrateur-du-groupe"' in page and "Verrouillage des mois" in page
    assert 'href="mailto:info@arrakis.lu"' in page


async def test_table_of_contents_points_to_unique_section_ids(client, db, make_clinic, make_user):
    await make_user("nr@ex.lu", clinic=await make_clinic())
    await login(client, "nr@ex.lu")
    guide = _guide((await client.get("/aide")).text)
    toc = re.search(r'<nav class="help-toc" aria-label="Sommaire">(.*?)</nav>', guide, re.S)
    assert toc and "<h2>Sommaire</h2>" in toc.group(1)
    targets = re.findall(r'href="#([^"]+)"', toc.group(1))
    sections = re.findall(r'<section id="([^"]+)">', guide)
    ids = re.findall(r'\bid="([^"]+)"', guide)
    assert len(targets) == 11 and targets == sections
    assert len(ids) == len(set(ids))  # no id twice
    assert all(re.fullmatch(r"[a-z]+(-[a-z]+)*", i) for i in sections)  # stable, no accents
    for number, target in enumerate(targets, start=1):
        title = re.search(rf'<section id="{target}">\s*<h2>([^<]+)</h2>', guide)
        assert title and title.group(1).startswith(f"{number}. ")
        assert f'<a href="#{target}">{title.group(1)}</a>' in toc.group(1)  # exact titles
    # FAQ: questions are headings, answers always visible (no disclosure widget).
    faq = guide[guide.index('<section id="questions-frequentes">') :]
    assert faq.count("<h3>") == 7 and "<details" not in faq
    # Tables: header row with column scopes.
    assert guide.count("<thead>") == 2 and guide.count('<th scope="col">') == 4


async def test_rubriques_link_to_their_screens_for_group_members(
    client, db, make_clinic, make_user
):
    await make_user("nr@ex.lu", clinic=await make_clinic())
    await login(client, "nr@ex.lu")
    guide = _guide((await client.get("/aide")).text)
    for href in (*GROUP_SCREENS, "/parametres"):
        assert f'<a href="{href}">' in guide, href
    assert '« <a href="/conges">Congés</a> »' in guide


async def test_superadmin_without_a_group_gets_no_group_links(client, db, make_user):
    await make_user("admin@ex.lu", "Juan Admin", is_superadmin=True)
    await login(client, "admin@ex.lu")
    guide = _guide((await client.get("/aide")).text)
    for href in (*GROUP_SCREENS, "/parametres"):
        assert f'href="{href}"' not in guide, href
    assert "ouvrez « Congés » ou « Desiderata »" in guide  # plain text instead
    assert 'href="mailto:info@arrakis.lu"' in guide


async def test_aide_in_the_menus_when_logged_in_only(client, db, make_clinic, make_user):
    assert 'href="/aide"' not in (await client.get("/login")).text
    await make_user("nr@ex.lu", clinic=await make_clinic())
    await login(client, "nr@ex.lu")
    page = (await client.get("/aide")).text
    nav = page[
        page.index('<nav class="nav"') : page.index("</nav>", page.index('<nav class="nav"'))
    ]
    assert re.search(
        r'href="/parametres"[^>]*>Paramètres</a>\s*<a href="/aide" class="active">Aide</a>', nav
    )
    sheet = page[page.index('class="sheet"') :]
    assert re.search(r'>Paramètres</a>\s*<a href="/aide" class="sheet-item active">Aide</a>', sheet)
    assert 'class="tab active">' in page[page.index('<details class="more">') :]  # "Plus" active
    # Another page: the links are there, not active.
    other = (await client.get("/semaine")).text
    assert '<a href="/aide" class="">Aide</a>' in other
    assert '<a href="/aide" class="sheet-item">Aide</a>' in other


@pytest.mark.parametrize(
    ("pending", "location"),
    [("terms", "/acceptation-cgu"), ("password", "/parametres")],
)
async def test_pending_terms_and_forced_password_change_keep_their_redirects(
    client, db, make_clinic, make_user, pending, location
):
    await make_user(
        "nr@ex.lu",
        clinic=await make_clinic(),
        accepted_terms=pending != "terms",
        must_change_password=pending == "password",
    )
    await login(client, "nr@ex.lu")
    response = await client.get("/aide")
    assert response.status_code == 303 and response.headers["location"] == location


async def test_no_aide_in_the_menu_for_a_superadmin_without_a_group(client, db, make_user):
    await make_user("admin@ex.lu", "Juan Admin", is_superadmin=True)
    await login(client, "admin@ex.lu")
    for url in ("/aide", "/admin/clinics", "/parametres"):
        page = (await client.get(url)).text
        nav = page[
            page.index('<nav class="nav"') : page.index("</nav>", page.index('<nav class="nav"'))
        ]
        assert 'href="/parametres"' in nav and 'href="/aide"' not in nav, url
        assert 'class="tabbar"' not in page, url


async def test_no_aide_in_the_menu_during_a_forced_password_change(
    client, db, make_clinic, make_user
):
    await make_user("nr@ex.lu", clinic=await make_clinic(), must_change_password=True)
    await login(client, "nr@ex.lu")
    page = (await client.get("/parametres")).text
    assert 'href="/parametres"' in page and 'href="/aide"' not in page


async def test_reading_section_says_old_schedules_are_deleted(client, db, make_clinic, make_user):
    await make_user("doc@ex.lu", clinic=await make_clinic())
    await login(client, "doc@ex.lu")
    page = (await client.get("/aide")).text
    section = page[page.index('id="lire-le-planning"') : page.index('id="modifier-une-garde"')]
    assert (
        "Les plannings terminés depuis plus de 12 mois sont supprimés automatiquement. "
        "Si vous voulez les garder, conservez le PDF."
    ) in section
