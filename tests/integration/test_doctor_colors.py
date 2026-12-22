# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Doctor colors: one 48-color palette for every clinic (pickers, endpoints, automatic
assignment, PDF, migration 0015)."""

import asyncio
import json
import re
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from alembic import command
from app.db import dispose_engine
from app.models import AuditLog, User
from app.repositories import scheduling as scheduling_repo
from app.services.doctor_colors import AUTO_ASSIGN_ORDER, COLOR_KEYS, COLORS_BY_KEY
from tests.conftest import login, post_form, with_csrf

pytestmark = pytest.mark.db

URL = "/parametres/apparence/couleur"
HTMX = {"HX-Request": "true"}


@pytest.fixture
async def group(client, db, make_clinic, make_user):
    """Clinic with 3 doctors AA, BW, CT (colors: the first three of the order); the group
    admin AA is logged in."""
    clinic = await make_clinic("Groupe CRT")
    admin = await make_user("a@ex.lu", "Anne Admin", clinic=clinic)
    admin.is_group_admin = True
    b = await make_user("b@ex.lu", "Bruno Weber", clinic=clinic)
    c = await make_user("c@ex.lu", "Claire Thill", clinic=clinic)
    await db.commit()
    await login(client, "a@ex.lu")
    return clinic, [admin, b, c]


async def _colors(db, users) -> list[str]:
    for user in users:
        await db.refresh(user)
    return [u.color for u in users]


def _toast(response) -> dict:
    return json.loads(response.headers["HX-Trigger"])["toast"]


async def _audit_count(db) -> int:
    return await db.scalar(select(func.count()).where(AuditLog.action == "doctor_color_changed"))


# --- Automatic assignment ---------------------------------------------------------------


async def test_new_doctors_get_the_first_free_colors_of_the_order(db, group, make_user):
    clinic, doctors = group
    assert await _colors(db, doctors) == list(AUTO_ASSIGN_ORDER[:3])
    doctors[1].active = False  # an inactive doctor frees their color
    await db.commit()
    d = await make_user("d@ex.lu", "Denis Muller", clinic=clinic)
    assert d.color == AUTO_ASSIGN_ORDER[1]
    e = await make_user("e@ex.lu", "Emma Schmit", clinic=clinic)
    assert e.color == AUTO_ASSIGN_ORDER[3]


async def test_all_colors_taken_gives_the_least_used(db, make_clinic, make_user):
    clinic = await make_clinic("Grand groupe")
    # 48 active doctors, one per color, and a 49th sharing the first color of the order.
    for i, key in enumerate([*COLOR_KEYS, AUTO_ASSIGN_ORDER[0]]):
        db.add(
            User(
                email=f"d{i}@ex.lu",
                password_hash="x",
                full_name=f"Docteur {i}",
                doctor_code=f"Z{chr(65 + i // 26)}{chr(65 + i % 26)}",
                color=key,
                clinic_id=clinic.id,
            )
        )
    await db.commit()
    new = await make_user("new@ex.lu", "Nouveau Médecin", clinic=clinic)
    assert new.color == AUTO_ASSIGN_ORDER[1]  # used once, first of the order after vif-025


async def test_superadmin_gets_the_first_color_of_the_order(db, make_user):
    root = await make_user("root@ex.lu", "Super Admin", is_superadmin=True)
    assert root.color == AUTO_ASSIGN_ORDER[0]


async def test_database_only_accepts_palette_keys(db, make_clinic):
    clinic = await make_clinic()
    db.add(
        User(
            email="hex@ex.lu",
            password_hash="x",
            full_name="Hex Color",
            doctor_code="HC",
            color="#c34f4b",
            clinic_id=clinic.id,
        )
    )
    with pytest.raises(IntegrityError, match="ck_user_color_known"):
        await db.commit()
    await db.rollback()


# --- Picker -------------------------------------------------------------------------------


async def test_settings_picker_for_group_admin_only(client, db, group, make_user):
    _, doctors = group
    page = (await client.get("/parametres")).text
    assert "Apparence du groupe" in page
    assert page.count('type="radio" name="color"') == 48 * 3
    assert "data-palette" not in page and "Appliquer la palette" not in page
    assert 'aria-label="Couleur 1"' in page and 'aria-label="Couleur 48"' in page
    # vif-205 (grid number 13) is BW's color: shown with their code in the other pickers.
    assert page.count('aria-label="Couleur 13, utilisée par BW"') == 2
    assert page.count('<span class="color-swatch-code" aria-hidden="true">BW</span>') == 2
    # In BW's own picker it is just checked.
    assert f'id="c-{doctors[1].id}-vif-205" aria-label="Couleur 13" tabindex="0" checked' in page
    assert 'class="code dc-vif-205"' in page and "style=" not in page

    await login(client, "b@ex.lu")
    assert "Apparence du groupe" not in (await client.get("/parametres")).text
    refused = await post_form(client, URL, {"user_id": str(doctors[1].id), "color": "doux-160"})
    assert refused.status_code == 403


async def test_palette_endpoints_are_gone(client, db, group, make_user):
    clinic, _ = group
    assert (await post_form(client, "/parametres/apparence", {"palette": "blue"})).status_code in (
        404,
        405,
    )
    await make_user("root@ex.lu", "Super Admin", is_superadmin=True)
    await login(client, "root@ex.lu")
    gone = await post_form(client, f"/admin/clinic/{clinic.id}/palette", {"palette": "blue"})
    assert gone.status_code in (404, 405)


# --- Color change endpoint ----------------------------------------------------------------


async def test_valid_key_htmx_refreshes_the_table(client, db, group):
    clinic, doctors = group
    response = await client.post(
        URL, data=with_csrf({"user_id": str(doctors[1].id), "color": "doux-160"}), headers=HTMX
    )
    assert response.status_code == 200
    assert _toast(response) == {
        "message": "Couleur de Bruno Weber enregistrée.",
        "level": "success",
    }
    assert response.text.lstrip().startswith('<div id="doctor-colors">')
    assert response.text.count('<details class="color-details" open>') == 1  # BW's picker
    selected = f'id="c-{doctors[1].id}-doux-160" aria-label="Couleur 34" tabindex="0" checked'
    assert selected in response.text
    assert await _colors(db, doctors) == ["vif-025", "doux-160", "vif-115"]
    entry = await db.scalar(select(AuditLog).where(AuditLog.action == "doctor_color_changed"))
    assert entry.meta == {"old": "vif-205", "new": "doux-160"}
    assert entry.user_id == doctors[0].id and entry.clinic_id == clinic.id
    assert entry.target_id == str(doctors[1].id)
    assert (
        await db.scalar(select(func.count()).where(AuditLog.action == "clinic_palette_changed"))
        == 0
    )

    # Same color again: nothing to record.
    await client.post(
        URL, data=with_csrf({"user_id": str(doctors[1].id), "color": "doux-160"}), headers=HTMX
    )
    assert await _audit_count(db) == 1


async def test_valid_key_without_js_redirects(client, db, group):
    _, doctors = group
    response = await post_form(client, URL, {"user_id": str(doctors[2].id), "color": "vif-340"})
    assert response.status_code == 303 and response.headers["location"] == "/parametres#apparence"
    assert "Couleur de Claire Thill enregistrée." in (await client.get("/parametres")).text
    assert (await _colors(db, doctors))[2] == "vif-340"


@pytest.mark.parametrize(
    "color", ["vif-999", "doux-16", "#c34f4b", "c34f4b", "#2d4a3e", "blue", "", " "]
)
async def test_unknown_color_is_rejected(client, db, group, color):
    _, doctors = group
    page = await post_form(client, URL, {"user_id": str(doctors[1].id), "color": color})
    assert page.status_code == 400 and "Couleur inconnue." in page.text
    toast = await client.post(
        URL, data=with_csrf({"user_id": str(doctors[1].id), "color": color}), headers=HTMX
    )
    assert toast.status_code == 400
    assert _toast(toast) == {"message": "Couleur inconnue.", "level": "error"}
    assert (await _colors(db, doctors))[1] == "vif-205"
    assert await _audit_count(db) == 0


async def test_doctor_of_another_clinic_is_rejected(client, db, group, make_clinic, make_user):
    clinic, _ = group
    other = await make_clinic("Autre groupe")
    stranger = await make_user("x@ex.lu", "Xavier Other", clinic=other)
    response = await post_form(client, URL, {"user_id": str(stranger.id), "color": "doux-160"})
    assert response.status_code == 400 and "appartient pas à ce groupe" in response.text
    unknown = await post_form(client, URL, {"user_id": str(uuid.uuid4()), "color": "doux-160"})
    assert unknown.status_code == 400 and "Médecin introuvable." in unknown.text

    await make_user("root@ex.lu", "Super Admin", is_superadmin=True)
    await login(client, "root@ex.lu")
    via_clinic = await post_form(
        client,
        f"/admin/clinic/{clinic.id}/couleur",
        {"user_id": str(stranger.id), "color": "doux-160"},
    )
    assert via_clinic.status_code == 400 and "Médecin introuvable." in via_clinic.text
    assert (await _colors(db, [stranger]))[0] == AUTO_ASSIGN_ORDER[0]


async def test_color_used_by_another_doctor_is_saved_with_a_warning(client, db, group):
    _, doctors = group
    response = await client.post(
        URL, data=with_csrf({"user_id": str(doctors[1].id), "color": "vif-025"}), headers=HTMX
    )
    assert response.status_code == 200
    assert _toast(response) == {
        "message": "Couleur de Bruno Weber enregistrée. Couleur déjà utilisée par AA.",
        "level": "warn",
    }
    assert (await _colors(db, doctors))[1] == "vif-025"
    # In CT's picker, vif-025 now lists both doctors.
    assert 'aria-label="Couleur 1, utilisée par AA, BW"' in response.text

    redirect = await post_form(client, URL, {"user_id": str(doctors[2].id), "color": "vif-025"})
    assert redirect.status_code == 303
    page = (await client.get("/parametres")).text
    assert "Couleur déjà utilisée par AA, BW." in page and "toast-warn" in page
    assert await _colors(db, doctors) == ["vif-025"] * 3


async def test_inactive_doctors_do_not_trigger_the_warning(client, db, group):
    _, doctors = group
    doctors[2].active = False
    await db.commit()
    response = await client.post(
        URL, data=with_csrf({"user_id": str(doctors[1].id), "color": "vif-115"}), headers=HTMX
    )
    assert _toast(response)["level"] == "success"


async def test_superadmin_user_sheet_and_clinic_sheet(client, db, group, make_user):
    clinic, doctors = group
    root = await make_user("root@ex.lu", "Super Admin", is_superadmin=True)
    await login(client, "root@ex.lu")

    sheet = (await client.get(f"/admin/users/{doctors[2].id}")).text
    assert sheet.count('type="radio" name="color"') == 48
    assert f'id="c-{doctors[2].id}-vif-115" aria-label="Couleur 7" tabindex="0" checked' in sheet
    assert 'aria-label="Couleur 1, utilisée par AA"' in sheet
    assert 'type="radio" name="color"' not in (await client.get(f"/admin/users/{root.id}")).text

    ok = await post_form(client, f"/admin/users/{doctors[2].id}/color", {"color": "doux-010"})
    assert ok.status_code == 303 and ok.headers["location"] == f"/admin/users/{doctors[2].id}"
    hexa = await post_form(client, f"/admin/users/{doctors[2].id}/color", {"color": "#9c666e"})
    assert hexa.status_code == 400
    shared = await client.post(
        f"/admin/users/{doctors[2].id}/color", data=with_csrf({"color": "vif-025"}), headers=HTMX
    )
    assert shared.status_code == 204 and _toast(shared)["level"] == "warn"

    assert "Apparence du groupe" in (await client.get(f"/admin/clinic/{clinic.id}")).text
    via_clinic = await client.post(
        f"/admin/clinic/{clinic.id}/couleur",
        data=with_csrf({"user_id": str(doctors[0].id), "color": "vif-280"}),
        headers=HTMX,
    )
    assert via_clinic.status_code == 200 and 'id="doctor-colors"' in via_clinic.text
    assert f'action="/admin/clinic/{clinic.id}/couleur"' in via_clinic.text
    assert await _colors(db, doctors) == ["vif-280", "vif-205", "vif-025"]


# --- Rendering ------------------------------------------------------------------------------


async def test_pages_use_color_classes(client, db, group):
    clinic, doctors = group
    start = date(2027, 4, 1)
    days = {start + timedelta(days=i): doctors[i % 3].id for i in range(9)}
    await scheduling_repo.create_generation(
        db, clinic.id, start, start + timedelta(days=8), doctors[0].id, days
    )
    await db.commit()
    page = (await client.get("/mois?mois=2027-04")).text
    assert 'class="cell-doctor dc-vif-025"' in page and "--doctor-color" not in page
    assert "/static/css/doctor-colors.css?v=" in page


async def test_pdf_uses_the_light_variant(client, db, group, monkeypatch):
    from app.services import pdf as pdf_service

    clinic, doctors = group
    start = date(2027, 4, 1)
    days = {start + timedelta(days=i): doctors[i % 3].id for i in range(9)}
    generation = await scheduling_repo.create_generation(
        db, clinic.id, start, start + timedelta(days=8), doctors[0].id, days
    )
    await db.commit()
    captured: list[str] = []
    monkeypatch.setattr(pdf_service, "html_to_pdf", lambda html: captured.append(html) or b"%PDF")
    await pdf_service.build_schedule_pdf(db, clinic, generation, "Anne Admin")
    html = captured[0]
    for key in AUTO_ASSIGN_ORDER[:3]:
        color = COLORS_BY_KEY[key]
        assert f'<span class="swatch dc-{key}"></span>' in html
        assert f".swatch.dc-{key} {{ background: {color.light}; }}" in html
        assert color.dark not in html


# --- Migration 0015 -----------------------------------------------------------------------


async def _migrate(revision: str, *, down: bool = False) -> None:
    """Run Alembic (in a thread: env.py has its own event loop) with no pooled connection
    left that could keep statements prepared against the old schema."""
    await dispose_engine()
    config = Config("alembic.ini")
    await asyncio.to_thread(command.downgrade if down else command.upgrade, config, revision)
    await dispose_engine()


async def test_migration_0015_converts_colors_both_ways(db):
    await db.close()
    try:
        await _migrate("0014", down=True)
        clinic_id = uuid.uuid4()
        await db.execute(
            text(
                "INSERT INTO clinic (id, name, slug, color_palette) "
                "VALUES (:id, 'Migration', 'migration', 'blue')"
            ),
            {"id": clinic_id},
        )
        stored = {
            "#1976d2": "vif-250",  # migration_map (blue palette)
            "#2D4A3E": "doux-160",  # migration_map, upper case
            "#4d8c6b": "doux-145",  # before 0005: nearest in OKLab
            "#c34f4b": "vif-025",  # exactly a light variant
            "pas une couleur": "vif-025",  # invalid: first of the order
            "": "vif-025",
        }
        ids = {}
        for i, color in enumerate(stored):
            ids[color] = uuid.uuid4()
            await db.execute(
                text(
                    'INSERT INTO "user" (id, email, password_hash, full_name, doctor_code, '
                    "color, clinic_id) VALUES (:id, :email, 'x', 'Docteur', :code, :color, :clinic)"
                ),
                {
                    "id": ids[color],
                    "email": f"m{i}@ex.lu",
                    "code": f"M{chr(65 + i)}",
                    "color": color,
                    "clinic": clinic_id,
                },
            )
        await db.commit()
        await db.close()

        await _migrate("0015")
        rows = dict((await db.execute(text('SELECT id, color FROM "user"'))).all())
        assert {color: rows[ids[color]] for color in stored} == stored
        columns = (
            await db.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'clinic' AND column_name = 'color_palette'"
                )
            )
        ).all()
        assert columns == []
        with pytest.raises(IntegrityError, match="ck_user_color_known"):
            await db.execute(text("UPDATE \"user\" SET color = '#1976d2'"))
        await db.rollback()
        await db.close()

        await _migrate("0014", down=True)
        rows = dict((await db.execute(text('SELECT id, color FROM "user"'))).all())
        assert rows[ids["#1976d2"]] == COLORS_BY_KEY["vif-250"].light
        assert rows[ids["#4d8c6b"]] == COLORS_BY_KEY["doux-145"].light
        palette = await db.scalar(text("SELECT color_palette FROM clinic"))
        assert palette == "default"
        await db.commit()
        await db.close()
    finally:
        await db.close()
        await _migrate("head")


# --- Keyboard access (template side; tests/e2e/test_color_picker_keyboard.py drives a browser)


def _pickers(page: str) -> list[list[dict[str, str]]]:
    """Radios of each color picker (fieldset) of a page, as attribute dicts."""
    pickers = re.findall(r'<fieldset class="color-picker">(.*?)</fieldset>', page, re.S)
    return [
        [
            dict(re.findall(r'([\w-]+)(?:="([^"]*)")?', tag))
            for tag in re.findall(r"<input([^>]*)>", p)
        ]
        for p in pickers
    ]


def _assert_one_radio_group(radios: list[dict[str, str]], selected: str) -> None:
    assert len(radios) == 48
    assert {r["type"] for r in radios} == {"radio"}
    assert {r["name"] for r in radios} == {"color"}  # one group: arrows move inside it
    assert not any("hidden" in r or "style" in r or "disabled" in r for r in radios)
    # Roving tabindex: the selected color is the only Tab stop, the others stay focusable.
    assert [r["value"] for r in radios if "checked" in r] == [selected]
    assert [r["value"] for r in radios if r["tabindex"] == "0"] == [selected]
    assert sorted(r["tabindex"] for r in radios) == ["-1"] * 47 + ["0"]


async def test_pickers_are_single_keyboard_radio_groups(client, db, group, make_user):
    _, doctors = group
    pickers = _pickers((await client.get("/parametres")).text)
    assert len(pickers) == 3
    for radios, doctor in zip(pickers, doctors, strict=True):
        _assert_one_radio_group(radios, doctor.color)

    await make_user("root@ex.lu", "Super Admin", is_superadmin=True)
    await login(client, "root@ex.lu")
    (sheet,) = _pickers((await client.get(f"/admin/users/{doctors[1].id}")).text)
    _assert_one_radio_group(sheet, doctors[1].color)


def test_color_radios_are_hidden_visually_only():
    """display:none / visibility:hidden would take the radios out of the keyboard order."""
    css = (Path(__file__).resolve().parents[2] / "app/static/css/app.css").read_text("utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)  # comments
    rules = re.findall(r"([^{}]*color-(?:swatch|picker|row)[^{}]*)\{([^}]*)\}", css)
    assert rules
    for selector, body in rules:
        declarations = re.sub(r"\s+", "", body)
        assert "display:none" not in declarations, selector
        assert "visibility:hidden" not in declarations, selector
    radio_rule = dict((s.strip(), b) for s, b in rules)[".color-swatch input"]
    assert "clip" in radio_rule and "position: absolute" in radio_rule  # sr-only technique
