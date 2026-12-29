# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services

"""User guide (French), for every logged-in user."""

from fastapi import APIRouter, Request
from starlette.responses import Response

from app.dependencies import CurrentAuth
from app.templating import render

router = APIRouter(tags=["help"])


@router.get("/aide")
async def user_guide(request: Request, auth: CurrentAuth) -> Response:
    """Guide d'utilisation: same text for everyone, also a superadmin without a group."""
    return render(request, "app/help.html")
