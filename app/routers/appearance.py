# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""Helpers shared by the settings and admin routes that change a doctor's color."""

import uuid
from typing import Any

from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request
from starlette.responses import Response

from app.models import Clinic, User
from app.services.appearance import ColorChange, clinic_doctors_by_creation, color_usage
from app.templating import is_htmx, render, set_flash, trigger_toast

# "Couleur des médecins" table, swapped in place after an HTMX color change.
DOCTOR_COLORS_FRAGMENT = "partials/_doctor_colors.html"


async def appearance_context(
    db: AsyncSession,
    clinic: Clinic | None,
    color_action: str,
    open_doctor_id: uuid.UUID | None = None,
) -> dict[str, Any] | None:
    """Data of the "Apparence du groupe" section (settings page and admin clinic sheet).

    `usage` maps a color key to the codes of the active doctors using it; the picker of
    `open_doctor_id` is rendered unfolded (the doctor whose color was just changed).
    """
    if clinic is None:
        return None
    return {
        "doctors": await clinic_doctors_by_creation(db, clinic.id),
        "usage": await color_usage(db, clinic.id),
        "color_action": color_action,
        "open_doctor_id": open_doctor_id,
    }


def color_saved_message(doctor: User, change: ColorChange) -> tuple[str, str]:
    """(message, level) after a color change: a warning if another doctor has the color."""
    message = f"Couleur de {doctor.full_name} enregistrée."
    if change.shared_with:
        return f"{message} Couleur déjà utilisée par {', '.join(change.shared_with)}.", "warn"
    return message, "success"


def color_saved_response(
    request: Request,
    doctor: User,
    change: ColorChange,
    redirect_to: str,
    appearance: dict[str, Any] | None = None,
) -> Response:
    """HTMX: the refreshed doctor table if `appearance` is given (204 otherwise) + toast.
    Without JS: redirect + flash."""
    message, level = color_saved_message(doctor, change)
    if is_htmx(request):
        response = (
            render(request, DOCTOR_COLORS_FRAGMENT, {"appearance": appearance})
            if appearance is not None
            else Response(status_code=204)
        )
        trigger_toast(response, message, level)
        return response
    redirect = RedirectResponse(redirect_to, status_code=303)
    set_flash(redirect, message, level)
    return redirect


def color_error_response(request: Request, message: str) -> Response:
    """400 with an error toast (HTMX) or an error page."""
    if is_htmx(request):
        response = Response(status_code=400)
        trigger_toast(response, message, "error")
        return response
    return render(request, "errors/error.html", {"status_code": 400, "message": message}, 400)
