# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Design system UI: theme switch in the base template, "Actions ▾" menu of the users
table, default period of the "Générer" page."""

import posixpath
import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from app.models import Holiday
from app.models.scheduling import Generation
from app.static_assets import static_url
from tests.conftest import login

pytestmark = pytest.mark.db


# --- Theme --------------------------------------------------------------------------------


async def test_base_template_sets_the_theme_before_painting(client):
    page = (await client.get("/login")).text
    assert '<html lang="fr" data-theme="light">' in page
    head = page[: page.index("</head>")]
    # Blocking static script (no defer, no inline code: CSP), before the stylesheets.
    script = f'<script src="{static_url("js/theme.js")}"></script>'
    assert script in head
    assert head.index(script) < head.index('rel="stylesheet"')
    assert "<script>" not in head
    # Two browser-bar colors, one per system theme.
    assert (
        '<meta name="theme-color" content="#f9fafb" media="(prefers-color-scheme: light)">' in head
    )
    assert (
        '<meta name="theme-color" content="#0b0b0c" media="(prefers-color-scheme: dark)">' in head
    )
    assert head.index(script) > head.rindex('name="theme-color"')  # the script finds both


async def test_theme_toggle_in_the_header(client, make_user):
    for logged_in in (False, True):
        if logged_in:
            await make_user("admin@ex.lu", "Juan Admin", is_superadmin=True)
            await login(client, "admin@ex.lu")
        page = (await client.get("/admin/users" if logged_in else "/login")).text
        header = page[page.index('<header class="topbar">') : page.index("</header>")]
        button = re.search(r"<button[^>]*data-theme-toggle[^>]*>", header, re.S)
        assert button, "theme toggle missing"
        tag = button.group(0)
        assert 'type="button"' in tag and 'aria-label="Mode sombre"' in tag
        assert 'aria-pressed="false"' in tag and 'tabindex="0"' in tag
        if logged_in:  # next to the user's logout
            assert header.index("Déconnexion") < header.index("data-theme-toggle")


async def test_theme_script_and_logos_are_served(client):
    script = (await client.get(static_url("js/theme.js"))).text
    assert "localStorage.getItem(KEY)" in script and "prefers-color-scheme: dark" in script
    assert script.count("try {") >= 2  # storage reads and writes never throw
    assert 'setAttribute("aria-pressed"' in script
    for name in ("img/arrakis-logo.png", "img/arrakis-logo-on-dark.png", "css/tokens.css"):
        assert (await client.get(static_url(name))).status_code == 200, name
    login_page = (await client.get("/login")).text
    assert static_url("img/arrakis-logo.png") in login_page  # black letters, light theme
    assert login_page.count(static_url("img/arrakis-logo-on-dark.png")) == 2  # header + dark


# --- Users table: "Actions ▾" -----------------------------------------------------------


def _menu(page: str, user_id) -> str:  # type: ignore[no-untyped-def]
    start = page.index(f'id="actions-{user_id}"')
    return page[start : page.index("</td>", start)]


def _labels(menu: str) -> list[str]:
    return [
        " ".join(label.split())
        for label in re.findall(r'role="menuitem"[^>]*>([^<]+)</button>', menu)
    ]


async def test_users_table_action_menus(client, make_clinic, make_user):
    clinic = await make_clinic()
    admin = await make_user("admin@ex.lu", "Juan Admin", is_superadmin=True)
    doctor = await make_user("nr@ex.lu", "Nicolas Rousseau", clinic=clinic)
    inactive = await make_user("old@ex.lu", "Odile Lang", clinic=clinic, active=False)
    await login(client, "admin@ex.lu")
    page = (await client.get("/admin/users")).text

    doctor_menu = _menu(page, doctor.id)
    assert _labels(doctor_menu) == [
        "Se connecter en tant que",
        "Réinitialiser le MDP",
        "Désactiver",
        "Supprimer…",
    ]
    # Without JS the delete needs the required "Je confirme la suppression" box.
    assert re.search(
        r'<input type="checkbox" id="confirm-delete-[^"]+" name="confirm" '
        r'value="yes" required',
        doctor_menu,
    )
    assert "Je confirme la suppression" in doctor_menu
    assert "Confirmer la suppression</button>" in doctor_menu
    # Same POST forms (with CSRF) as before, delete last, red, after a separator.
    for action in ("impersonate", "reset-password", "toggle-active", "delete"):
        assert f'action="/admin/users/{doctor.id}/{action}"' in doctor_menu
    assert doctor_menu.count('name="csrf_token"') == 4
    assert doctor_menu.index('class="menu-separator"') < doctor_menu.index("Supprimer…")
    assert 'class="menu-item danger"' in doctor_menu
    button = re.search(
        r'<button[^>]*class="menu-button"[^>]*>',
        page[page.index(f'id="actions-{doctor.id}"') - 200 :],
    )
    assert button and 'aria-haspopup="menu"' in button.group(0)
    assert 'aria-expanded="false"' in button.group(0) and 'tabindex="0"' in button.group(0)

    # Inactive user: "Activer", no impersonation.
    assert _labels(_menu(page, inactive.id)) == [
        "Réinitialiser le MDP",
        "Activer",
        "Supprimer…",
    ]
    # Oneself (superadmin): no impersonation, no deactivation, no deletion.
    assert _labels(_menu(page, admin.id)) == ["Réinitialiser le MDP"]


async def test_generations_table_action_menu(client, db, make_clinic, make_user):
    clinic = await make_clinic()
    await make_user("admin@ex.lu", "Juan Admin", is_superadmin=True)
    active = Generation(
        clinic_id=clinic.id, period_from=date(2027, 1, 1), period_to=date(2027, 1, 31)
    )
    archived = Generation(
        clinic_id=clinic.id,
        period_from=date(2026, 11, 1),
        period_to=date(2026, 11, 30),
        archived_at=datetime(2026, 12, 20, tzinfo=UTC),
    )
    db.add_all([active, archived])
    await db.commit()
    await login(client, "admin@ex.lu")
    page = (await client.get(f"/admin/clinic/{clinic.id}/generations")).text

    def menu(generation_id) -> str:  # type: ignore[no-untyped-def]
        start = page.index(f'id="gen-actions-{generation_id}"')
        return page[page.rindex("<button", 0, start) : page.index("</td>", start)]

    active_menu = menu(active.id)
    assert 'aria-haspopup="menu"' in active_menu and 'tabindex="0"' in active_menu
    assert _labels(active_menu) == ["Archiver…", "Supprimer…"]
    assert active_menu.index('class="menu-separator"') < active_menu.index("Supprimer…")
    assert 'class="menu-item danger"' in active_menu
    assert f'action="/admin/generations/{active.id}/archive"' in active_menu
    assert f'action="/admin/generations/{active.id}/delete"' in active_menu
    assert f'id="confirm-delete-gen-{active.id}" name="confirm" value="yes" required' in (
        active_menu
    )
    assert 'type="password"' in active_menu
    # An archived generation can only be deleted.
    assert _labels(menu(archived.id)) == ["Supprimer…"]


async def test_users_table_status_on_one_line(client, db, make_clinic, make_user):
    clinic = await make_clinic()
    await make_user("admin@ex.lu", "Juan Admin", is_superadmin=True)
    doctor = await make_user(
        "nr@ex.lu", "Nicolas Rousseau", clinic=clinic, must_change_password=True
    )
    doctor.is_group_admin = True
    await db.commit()
    await login(client, "admin@ex.lu")
    page = (await client.get("/admin/users")).text
    assert ">Actif · MDP à changer · Admin</span>" in page
    assert ">Actif</span>" in page  # the superadmin


# --- "Générer": default period --------------------------------------------------------------


def _period(page: str) -> tuple[str, str]:
    start = re.search(r'id="period_from" name="period_from" value="([\d-]+)"', page)
    end = re.search(r'id="period_to" name="period_to" value="([\d-]+)"', page)
    assert start and end
    return start.group(1), end.group(1)


async def test_generate_defaults_without_active_generation(
    client, make_clinic, make_user, monkeypatch
):
    """No active generation: as before, today → end of the month six months ahead."""
    monkeypatch.setattr("app.services.calendar.today_local", lambda now=None: date(2026, 10, 14))
    clinic = await make_clinic()
    await make_user("nr@ex.lu", clinic=clinic)
    await login(client, "nr@ex.lu")
    assert _period((await client.get("/generer")).text) == ("2026-10-14", "2027-04-30")


async def test_generate_defaults_after_the_last_active_generation(
    client, db, make_clinic, make_user, monkeypatch
):
    """Day after the last day covered by an active generation → end of that month; archived
    generations and other clinics do not count."""
    monkeypatch.setattr("app.services.calendar.today_local", lambda now=None: date(2026, 12, 22))
    clinic, other = await make_clinic(), await make_clinic("Autre groupe")
    await make_user("nr@ex.lu", clinic=clinic)
    db.add_all(
        [
            Generation(
                clinic_id=clinic.id, period_from=date(2026, 12, 1), period_to=date(2027, 1, 31)
            ),
            Generation(
                clinic_id=clinic.id, period_from=date(2026, 11, 1), period_to=date(2026, 11, 30)
            ),
            Generation(
                clinic_id=clinic.id,
                period_from=date(2027, 2, 1),
                period_to=date(2027, 6, 30),
                archived_at=datetime(2026, 12, 20, tzinfo=UTC),
            ),
            Generation(
                clinic_id=other.id, period_from=date(2027, 2, 1), period_to=date(2027, 9, 30)
            ),
        ]
    )
    await db.commit()
    await login(client, "nr@ex.lu")
    assert _period((await client.get("/generer")).text) == ("2027-02-01", "2027-02-28")


# Short texts of the calendar navigation on phones (angle quotation marks).
PREV, NEXT = "\u2039 Préc.", "Suiv. \u203a"


# --- Calendar navigation and day buttons ----------------------------------------------------


@pytest.mark.parametrize(
    ("path", "nav_label", "links"),
    [
        (
            "/mois",
            "Navigation entre les mois",
            [("Mois précédent", PREV), ("Ce mois-ci", "Ce mois"), ("Mois suivant", NEXT)],
        ),
        (
            "/semaine?date=2027-03-10",
            "Navigation entre les semaines",
            [
                ("Semaine précédente", PREV),
                ("Aujourd'hui", "Aujourd'hui"),
                ("Semaine suivante", NEXT),
            ],
        ),
        (
            "/conges",
            "Navigation entre les périodes",
            [("Période précédente", PREV), ("Période suivante", NEXT)],
        ),
        (
            "/desiderata",
            "Navigation entre les périodes",
            [("Période précédente", PREV), ("Période suivante", NEXT)],
        ),
        (
            "/sur-place",
            "Navigation entre les périodes",
            [("Période précédente", PREV), ("Période suivante", NEXT)],
        ),
    ],
)
async def test_calendar_pager_full_and_short_labels(
    client, make_clinic, make_user, path, nav_label, links
):
    await make_user("nr@ex.lu", "Nicolas Rousseau", clinic=await make_clinic())
    await login(client, "nr@ex.lu")
    page = (await client.get(path)).text
    start = page.index(f'<nav class="pager pager-buttons" aria-label="{nav_label}">')
    nav = page[start : page.index("</nav>", start)]
    found = re.findall(
        r'<a href="[^"]+" aria-label="([^"]+)"><span class="pager-long" aria-hidden="true">'
        r'[^<]+</span><span class="pager-short" aria-hidden="true">([^<]+)</span></a>',
        nav.replace("&#39;", "'"),
    )
    assert found == links


async def test_vacation_days_are_toggle_buttons(client, db, make_clinic, make_user):
    clinic = await make_clinic()
    doctor = await make_user("nr@ex.lu", "Nicolas Rousseau", clinic=clinic)
    day = date.today().replace(day=1) + timedelta(days=40)
    db.add(Holiday(user_id=doctor.id, clinic_id=clinic.id, date=day))
    await db.commit()
    await login(client, "nr@ex.lu")
    page = (await client.get("/conges")).text
    buttons = re.findall(r'<button[^>]*class="cal-day in-range[^"]*"[^>]*>', page)
    assert buttons and all("aria-pressed=" in b for b in buttons)
    selected = [b for b in buttons if 'aria-pressed="true"' in b]
    assert len(selected) == 1 and " selected" in selected[0]
    assert all(" selected" not in b for b in buttons if 'aria-pressed="false"' in b)


# --- Font preloads ------------------------------------------------------------------------

TOKENS_CSS = Path(__file__).parents[2] / "app/static/css/tokens.css"


def _font_faces() -> dict[str, tuple[str, str]]:
    """URL (resolved from /static/css/tokens.css) -> (family, weight) of each @font-face."""
    faces = {}
    for block in re.findall(r"@font-face\s*{([^}]*)}", TOKENS_CSS.read_text("utf-8")):
        family = re.search(r'font-family:\s*"?([^";]+)"?;', block).group(1)
        weight = re.search(r"font-weight:\s*(\d+);", block).group(1)
        src = re.search(r'url\("?([^")]+)"?\)', block).group(1)
        faces[posixpath.normpath(posixpath.join("/static/css", src))] = (family, weight)
    return faces


async def test_font_preloads_use_the_font_face_urls(client):
    page = (await client.get("/login")).text
    preloads = re.findall(r'<link rel="preload"[^>]*>', page)
    fonts = [tag for tag in preloads if 'as="font"' in tag]
    faces = _font_faces()
    assert len(faces) == 7
    preloaded = set()
    for tag in fonts:
        href = re.search(r'href="([^"]+)"', tag).group(1)
        assert href in faces, href  # same URL as @font-face: the preload is used
        assert 'type="font/woff2"' in tag and " crossorigin" in tag, tag
        preloaded.add(faces[href])
    # First screen only: body text and the title / h1.
    assert preloaded == {("Inter", "400"), ("Lexend", "700")}


# --- Statistiques: failed logins ----------------------------------------------------------


async def test_failed_logins_table_contains_long_values(client, db, make_user):
    from app.models import AuditLog

    await make_user("admin@ex.lu", "Juan Admin", is_superadmin=True)
    ipv6 = "fd12:3456:789a:bcde:f012:3456:789a:bcde"
    db.add(
        AuditLog(
            action="login_failed",
            meta={"reason": "unknown_email", "email": "tres.longue.adresse@example.lu"},
            ip_address=ipv6,
        )
    )
    await db.commit()
    await login(client, "admin@ex.lu")
    page = (await client.get("/admin/stats")).text
    start = page.index('class="table failed-logins-table"')
    table = page[page.rindex("<div", 0, start) : page.index("</table>", start)]
    assert table.startswith('<div class="table-wrap">')  # scrolls in its own box if needed
    assert f'<span class="ip-clip" title="{ipv6}">{ipv6}</span>' in table
    assert '<span class="break-anywhere">tres.longue.adresse@example.lu</span>' in table
    assert '<td class="mono nowrap">' in table  # the date on one line
