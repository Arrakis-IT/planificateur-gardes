# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Group appearance: which doctor uses which color, and manual color changes.

The palette itself (48 colors shared by every clinic) is in app/services/doctor_colors.py.
A group admin or a superadmin can give a doctor any color of the palette, even one another
active doctor of the clinic already uses (they are then warned, see `ColorChange`).
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Clinic, User
from app.services import audit
from app.services.doctor_colors import is_color_key


class ColorError(ValueError):
    """Invalid color or doctor (French message, answered with 400)."""


@dataclass(frozen=True)
class ColorChange:
    """Outcome of a manual color change."""

    changed: bool
    # Codes of the other active doctors of the clinic with the same color.
    shared_with: tuple[str, ...]


async def clinic_doctors_by_creation(db: AsyncSession, clinic_id: uuid.UUID) -> list[User]:
    """Every user of the clinic (active or not), oldest first."""
    stmt = select(User).where(User.clinic_id == clinic_id).order_by(User.created_at, User.id)
    return list((await db.scalars(stmt)).all())


async def color_usage(db: AsyncSession, clinic_id: uuid.UUID) -> dict[str, list[str]]:
    """Color key -> codes of the clinic's active doctors using it (sorted)."""
    stmt = select(User.color, User.doctor_code).where(
        User.clinic_id == clinic_id, User.active.is_(True)
    )
    usage: dict[str, list[str]] = defaultdict(list)
    for color, code in (await db.execute(stmt)).all():
        usage[color].append(code)
    return {color: sorted(codes) for color, codes in usage.items()}


async def set_doctor_color(
    db: AsyncSession,
    clinic: Clinic,
    doctor: User,
    color: str,
    *,
    actor_id: uuid.UUID,
    request: Request | None = None,
) -> ColorChange:
    """Give one doctor a color of the palette (a key such as "vif-025"). Caller commits."""
    color = color.strip()
    if doctor.clinic_id != clinic.id:
        raise ColorError("Ce médecin n'appartient pas à ce groupe.")
    if not is_color_key(color):
        raise ColorError("Couleur inconnue.")
    usage = await color_usage(db, clinic.id)
    shared_with = tuple(code for code in usage.get(color, []) if code != doctor.doctor_code)
    if doctor.color == color:
        return ColorChange(changed=False, shared_with=shared_with)
    old = doctor.color
    doctor.color = color
    audit.record(
        db,
        "doctor_color_changed",
        request=request,
        user_id=actor_id,
        clinic_id=clinic.id,
        target_type="user",
        target_id=doctor.id,
        meta={"old": old, "new": color},
    )
    return ColorChange(changed=True, shared_with=shared_with)
