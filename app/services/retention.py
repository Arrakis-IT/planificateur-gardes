# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Data retention: delete what the privacy policy and the CGU (article 7.6) say is kept for
12 months, plus expired sessions and password / invitation links.

Run every night by the daily task (app/main.py), after the archiving of expired
generations. All clinics at once, in one transaction, with plain SQL deletes: running it
again the same day deletes nothing more. Users, clinics, custom holidays and the terms
acceptance are never touched. It logs row counts only (no personal data) and writes no
audit entry.
"""

import calendar
from datetime import UTC, date, datetime, time

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AuditLog,
    DesiderataDay,
    Generation,
    Holiday,
    MonthLock,
    OnsiteDay,
    PasswordResetToken,
    UserSession,
)
from app.services import calendar as cal

# Must match the privacy policy (section 6) and the CGU (article 7.6): not configurable.
RETENTION_MONTHS = 12


def retention_limit(today: date) -> date:
    """The same day RETENTION_MONTHS calendar months before `today` (29 February → 28
    February). Data dated on the limit itself is kept; only what is older is deleted."""
    months = today.year * 12 + today.month - 1 - RETENTION_MONTHS
    year, month = divmod(months, 12)
    month += 1
    return date(year, month, min(today.day, calendar.monthrange(year, month)[1]))


async def purge_expired_data(
    db: AsyncSession, today: date, now: datetime | None = None
) -> dict[str, int]:
    """Delete, in every clinic, the rows older than the retention limit and the expired
    sessions and links. Returns the number of deleted rows per table (zeros included). The
    caller commits.

    - audit_log: created before the limit day (Luxembourg time);
    - generation (active or archived): last day before the limit; its assignments and draft
      cells go with it (ON DELETE CASCADE);
    - holiday, desiderata_day, onsite_day: day before the limit;
    - month_lock: the whole month is before the limit;
    - session, password_reset_token (invitations included): already expired.
    """
    now = now or datetime.now(UTC)
    limit = retention_limit(today)
    limit_start = datetime.combine(limit, time.min, tzinfo=cal.CLINIC_TZ)
    # A month is entirely before the limit when it starts before the limit's month.
    first_kept_month = limit.replace(day=1)
    statements = {
        "audit_log": delete(AuditLog).where(AuditLog.created_at < limit_start),
        "generation": delete(Generation).where(Generation.period_to < limit),
        "holiday": delete(Holiday).where(Holiday.date < limit),
        "desiderata_day": delete(DesiderataDay).where(DesiderataDay.date < limit),
        "onsite_day": delete(OnsiteDay).where(OnsiteDay.date < limit),
        "month_lock": delete(MonthLock).where(MonthLock.month < first_kept_month),
        "session": delete(UserSession).where(UserSession.expires_at < now),
        "password_reset_token": delete(PasswordResetToken).where(
            PasswordResetToken.expires_at < now
        ),
    }
    counts: dict[str, int] = {}
    for table, statement in statements.items():
        result = await db.execute(statement.execution_options(synchronize_session=False))
        counts[table] = result.rowcount or 0  # type: ignore[attr-defined]
    return counts
