# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Retention purge (app/services/retention.py): rows older than 12 months and expired
sessions / links are deleted in every clinic; what falls on the limit is kept."""

import logging
from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlalchemy import func, select

from app import main as app_main
from app.models import (
    Assignment,
    AssignmentDraft,
    AuditLog,
    Clinic,
    CustomHoliday,
    DesiderataDay,
    Generation,
    Holiday,
    MonthLock,
    OnsiteDay,
    PasswordResetToken,
    User,
    UserSession,
)
from app.repositories import scheduling as repo
from app.services import calendar as cal
from app.services.auth import _issue_password_token
from app.services.retention import purge_expired_data, retention_limit
from app.services.security import generate_token, hash_token
from tests.conftest import login

pytestmark = pytest.mark.db

TODAY = date(2027, 3, 15)
LIMIT = date(2026, 3, 15)  # retention_limit(TODAY)
NOW = datetime(2027, 3, 15, 12, 0, tzinfo=UTC)


async def _count(db, model) -> int:
    return await db.scalar(select(func.count()).select_from(model))


async def _dates(db, model) -> list[date]:
    return sorted((await db.scalars(select(model.date))).all())


async def _generation(db, user, start: date, end: date) -> Generation:
    """A generation of the user's clinic with the user on duty every day."""
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    return await repo.create_generation(
        db, user.clinic_id, start, end, user.id, dict.fromkeys(days, user.id)
    )


@pytest.fixture
async def doctor(db, make_clinic, make_user):
    return await make_user("nr@ex.lu", clinic=await make_clinic())


def test_limit_of_the_test_day():
    assert retention_limit(TODAY) == LIMIT


async def test_each_table_keeps_the_limit_and_after(db, doctor):
    clinic_id = doctor.clinic_id
    days = (LIMIT - timedelta(days=1), LIMIT, LIMIT + timedelta(days=1))
    for day in days:
        db.add(Holiday(user_id=doctor.id, clinic_id=clinic_id, date=day))
        db.add(DesiderataDay(user_id=doctor.id, clinic_id=clinic_id, date=day))
        db.add(OnsiteDay(clinic_id=clinic_id, date=day))
    # February 2026 ends before the limit; March 2026 contains it.
    for month in (date(2026, 2, 1), date(2026, 3, 1), date(2026, 4, 1)):
        db.add(MonthLock(clinic_id=clinic_id, month=month))
    limit_start = datetime.combine(LIMIT, time.min, tzinfo=cal.CLINIC_TZ)
    for moment in (
        limit_start - timedelta(seconds=1),
        limit_start,
        limit_start + timedelta(days=1),
    ):
        db.add(AuditLog(action="test_entry", created_at=moment))
    for expires in (NOW - timedelta(minutes=1), NOW + timedelta(days=1)):
        db.add(
            UserSession(
                token_hash=hash_token(generate_token()), user_id=doctor.id, expires_at=expires
            )
        )
        db.add(
            PasswordResetToken(
                user_id=doctor.id, token_hash=hash_token(generate_token()), expires_at=expires
            )
        )
    await db.commit()
    old = await _generation(db, doctor, LIMIT - timedelta(days=10), LIMIT - timedelta(days=1))
    kept = await _generation(db, doctor, LIMIT - timedelta(days=5), LIMIT)
    await db.commit()

    counts = await purge_expired_data(db, TODAY, NOW)
    await db.commit()

    assert counts == {
        "audit_log": 1,
        "generation": 1,
        "holiday": 1,
        "desiderata_day": 1,
        "onsite_day": 1,
        "month_lock": 1,
        "session": 1,
        "password_reset_token": 1,
    }
    for model in (Holiday, DesiderataDay, OnsiteDay):
        assert await _dates(db, model) == list(days[1:]), model.__name__
    assert sorted((await db.scalars(select(MonthLock.month))).all()) == [
        date(2026, 3, 1),
        date(2026, 4, 1),
    ]
    created = sorted((await db.scalars(select(AuditLog.created_at))).all())
    assert created == [limit_start, limit_start + timedelta(days=1)]
    assert [s.expires_at for s in (await db.scalars(select(UserSession))).all()] == [
        NOW + timedelta(days=1)
    ]
    assert await _count(db, PasswordResetToken) == 1
    assert (await db.scalars(select(Generation.id))).all() == [kept.id]
    assert old.id not in (await db.scalars(select(Assignment.generation_id))).all()


async def test_leap_day_limit_is_28_february(db, doctor):
    for day in (date(2027, 2, 27), date(2027, 2, 28), date(2027, 3, 1)):
        db.add(Holiday(user_id=doctor.id, clinic_id=doctor.clinic_id, date=day))
    await db.commit()
    counts = await purge_expired_data(db, date(2028, 2, 29), NOW)
    await db.commit()
    assert counts["holiday"] == 1
    assert await _dates(db, Holiday) == [date(2027, 2, 28), date(2027, 3, 1)]


async def test_a_january_to_june_generation_goes_as_a_whole(db, doctor):
    generation = await _generation(db, doctor, date(2026, 1, 1), date(2026, 6, 30))
    db.add(
        AssignmentDraft(
            clinic_id=doctor.clinic_id, generation_id=generation.id, date=date(2026, 3, 3)
        )
    )
    await db.commit()
    assert await _count(db, Assignment) == 181

    # Its last day is the limit: everything is kept, January included.
    await purge_expired_data(db, date(2027, 6, 30), NOW)
    await db.commit()
    assert await _count(db, Generation) == 1
    assert await _count(db, Assignment) == 181 and await _count(db, AssignmentDraft) == 1

    # One day later its last day is older than the limit: gone, with its cells and draft.
    counts = await purge_expired_data(db, date(2027, 7, 1), NOW)
    await db.commit()
    assert counts["generation"] == 1
    assert await _count(db, Generation) == 0
    assert await _count(db, Assignment) == 0 and await _count(db, AssignmentDraft) == 0


async def test_views_load_on_a_purged_month(client, db, doctor, monkeypatch):
    monkeypatch.setattr(cal, "today_local", lambda now=None: TODAY)
    await _generation(db, doctor, date(2025, 11, 1), date(2025, 12, 31))
    await db.commit()
    await purge_expired_data(db, TODAY, NOW)
    await db.commit()
    assert await _count(db, Generation) == 0
    await login(client, "nr@ex.lu")
    for url in ("/mois?mois=2025-12", "/semaine?date=2025-12-08", "/resultats"):
        assert (await client.get(url)).status_code == 200, url


async def test_views_load_on_a_kept_generation_without_its_old_vacations(
    client, db, doctor, monkeypatch
):
    monkeypatch.setattr(cal, "today_local", lambda now=None: TODAY)
    generation = await _generation(db, doctor, date(2026, 1, 1), date(2026, 6, 30))
    for day in (date(2026, 1, 12), date(2026, 4, 20)):
        db.add(Holiday(user_id=doctor.id, clinic_id=doctor.clinic_id, date=day))
        db.add(DesiderataDay(user_id=doctor.id, clinic_id=doctor.clinic_id, date=day))
    await db.commit()
    counts = await purge_expired_data(db, TODAY, NOW)
    await db.commit()
    assert counts["generation"] == 0 and counts["holiday"] == 1 and counts["desiderata_day"] == 1
    await login(client, "nr@ex.lu")
    for url in (
        "/mois?mois=2026-01",
        "/semaine?date=2026-01-12",
        f"/resultats?generation={generation.id}",
    ):
        assert (await client.get(url)).status_code == 200, url


async def test_a_live_session_and_a_valid_invitation_survive(client, db, doctor, make_user):
    await login(client, "nr@ex.lu")
    clinic = await db.get(Clinic, doctor.clinic_id)
    invited = await make_user("new@ex.lu", clinic=clinic, accepted_terms=False)
    token = await _issue_password_token(db, invited, timedelta(hours=72))
    await db.commit()
    counts = await purge_expired_data(db, cal.today_local())
    await db.commit()
    assert counts["session"] == 0 and counts["password_reset_token"] == 0
    assert (await client.get("/")).status_code == 200
    assert (await client.get(f"/invitation/{token}")).status_code == 200


async def test_users_clinics_custom_holidays_and_terms_are_never_deleted(db, doctor):
    accepted = (doctor.accepted_terms_at, doctor.accepted_terms_version)
    db.add(CustomHoliday(clinic_id=doctor.clinic_id, date=date(2020, 1, 2), label="Ancien"))
    await db.commit()
    await purge_expired_data(db, date(2035, 1, 1), NOW)  # everything dated is old by then
    await db.commit()
    assert await _count(db, User) == 1 and await _count(db, Clinic) == 1
    assert await _count(db, CustomHoliday) == 1
    await db.refresh(doctor)
    assert (doctor.accepted_terms_at, doctor.accepted_terms_version) == accepted


async def test_second_run_does_nothing_and_writes_no_audit_entry(db, doctor):
    db.add(Holiday(user_id=doctor.id, clinic_id=doctor.clinic_id, date=LIMIT - timedelta(days=3)))
    await db.commit()
    audit_before = await _count(db, AuditLog)
    first = await purge_expired_data(db, TODAY, NOW)
    await db.commit()
    second = await purge_expired_data(db, TODAY, NOW)
    await db.commit()
    assert first["holiday"] == 1
    assert set(second.values()) == {0}
    assert await _count(db, AuditLog) == audit_before


@pytest.fixture
def main_log(caplog):
    """The migrations' logging.config.fileConfig() disables the loggers that existed before."""
    logger = logging.getLogger("app.main")
    previous = (logger.level, logger.disabled)
    logger.setLevel(logging.INFO)
    logger.disabled = False
    caplog.set_level(logging.INFO)
    yield caplog
    logger.setLevel(previous[0])
    logger.disabled = previous[1]


async def test_purge_logs_counts_only(db, doctor, main_log, monkeypatch):
    caplog = main_log
    monkeypatch.setattr(cal, "today_local", lambda now=None: TODAY)
    db.add(Holiday(user_id=doctor.id, clinic_id=doctor.clinic_id, date=LIMIT - timedelta(days=3)))
    await db.commit()
    await app_main.purge_old_data()
    await app_main.purge_old_data()  # nothing left: no log line
    lines = [r.getMessage() for r in caplog.records if "Retention purge" in r.getMessage()]
    assert lines == ["Retention purge: holiday=1"]
    assert "nr@ex.lu" not in caplog.text and str(doctor.id) not in caplog.text


async def test_daily_jobs_run_even_if_the_other_one_fails(monkeypatch, main_log):
    caplog = main_log
    calls: list[str] = []

    async def failing(name: str):
        calls.append(name)
        raise RuntimeError(name)

    async def working(name: str):
        calls.append(name)

    monkeypatch.setattr(app_main, "archive_expired_generations", lambda: failing("archive"))
    monkeypatch.setattr(app_main, "purge_old_data", lambda: working("purge"))
    await app_main.run_daily_jobs()
    assert calls == ["archive", "purge"] and "Archiving expired generations failed" in caplog.text

    calls.clear()
    caplog.clear()
    monkeypatch.setattr(app_main, "archive_expired_generations", lambda: working("archive"))
    monkeypatch.setattr(app_main, "purge_old_data", lambda: failing("purge"))
    await app_main.run_daily_jobs()
    assert calls == ["archive", "purge"] and "Retention purge failed" in caplog.text
