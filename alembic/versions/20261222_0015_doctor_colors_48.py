"""one palette of 48 doctor colors: user.color holds a color key, clinic.color_palette dropped

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-22 10:00:00.000000

Upgrade: every user.color (a hex value) becomes a key of the new palette: MIGRATION_MAP for
the colors of the four former palettes; any other hex value (e.g. colors from before 0005)
gets the palette color whose light variant is the closest in OKLab; anything else gets the
first color of the auto-assignment order. A CHECK then only accepts the 48 keys.

Downgrade: clinic.color_palette comes back as "default" and every key becomes the hex of
its light variant (not the original color: the conversion is not reversible).

The palette is copied here on purpose: a migration must not change when the application's
palette (app/services/doctor_colors.py) evolves.
"""

import math
import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0015'
down_revision: str | None = '0014'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# key -> light variant (hex), as of this migration.
LIGHT: dict[str, str] = {
    "vif-025": "#c34f4b", "vif-040": "#c0532a", "vif-055": "#b45c00", "vif-070": "#a36700",
    "vif-085": "#956f00", "vif-100": "#857500", "vif-115": "#717b00", "vif-130": "#548100",
    "vif-145": "#268631", "vif-160": "#008556", "vif-175": "#00836d", "vif-190": "#00837e",
    "vif-205": "#00818c", "vif-220": "#007e9a", "vif-235": "#007cae", "vif-250": "#1577c8",
    "vif-265": "#4a70cd", "vif-280": "#6869cd", "vif-295": "#8163c7", "vif-310": "#945bba",
    "vif-325": "#a557aa", "vif-340": "#b25196", "vif-355": "#bb4e7f", "vif-010": "#c14d66",
    "doux-025": "#9d6762", "doux-040": "#9a6856", "doux-055": "#966b4d", "doux-070": "#916f47",
    "doux-085": "#877143", "doux-100": "#7e7644", "doux-115": "#717847", "doux-130": "#657b4f",
    "doux-145": "#597e59", "doux-160": "#4b7e63", "doux-175": "#407f6f", "doux-190": "#3a7f7b",
    "doux-205": "#3a7f86", "doux-220": "#3f7d8f", "doux-235": "#487a96", "doux-250": "#54789c",
    "doux-265": "#60749e", "doux-280": "#6e729f", "doux-295": "#796e9b", "doux-310": "#836a95",
    "doux-325": "#8d698e", "doux-340": "#946784", "doux-355": "#996679", "doux-010": "#9c666e",
}
FIRST_AUTO_ASSIGNED = "vif-025"  # first key of the auto-assignment order

# Colors of the four former palettes (default, grayscale, blue, pink_purple) -> key.
MIGRATION_MAP: dict[str, str] = {
    "#2d4a3e": "doux-160", "#8c5e3a": "doux-055", "#5c6ba8": "doux-265", "#a84d4d": "vif-025",
    "#478062": "doux-160", "#84732b": "vif-100", "#6b4d8c": "doux-310", "#457d7d": "doux-190",
    "#8c4d7a": "doux-340", "#6a7a43": "doux-115", "#8c6b4d": "doux-070", "#4d6b8c": "doux-250",
    "#121212": "doux-235", "#1d1d1d": "doux-235", "#282828": "doux-235", "#333333": "doux-235",
    "#3e3e3e": "doux-235", "#494949": "doux-235", "#545454": "doux-235", "#5f5f5f": "doux-235",
    "#6a6a6a": "doux-250", "#757575": "doux-250",
    "#1976d2": "vif-250", "#1565c0": "vif-265", "#0d47a1": "vif-265", "#01579b": "vif-250",
    "#303f9f": "vif-280", "#283593": "vif-280", "#1a237e": "vif-280", "#455a64": "doux-235",
    "#37474f": "doux-235", "#263238": "doux-235",
    "#c2185b": "vif-010", "#ad1457": "vif-355", "#880e4f": "vif-355", "#8e24aa": "vif-310",
    "#7b1fa2": "vif-310", "#6a1b9a": "vif-310", "#4a148c": "vif-310", "#512da8": "vif-295",
    "#4527a0": "vif-295", "#311b92": "vif-295",
}

HEX = re.compile(r"^#(?:[0-9a-f]{6}|[0-9a-f]{3})$")
CHECK_NAME = "ck_user_color_known"


def _oklab(hex_color: str) -> tuple[float, float, float]:
    """OKLab coordinates of an sRGB hex color (#rgb or #rrggbb)."""
    digits = hex_color[1:]
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)

    def linear(channel: int) -> float:
        c = channel / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(int(digits[i : i + 2], 16)) for i in (0, 2, 4))
    l = math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)  # noqa: E741
    m = math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s = math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    return (
        0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
    )


def nearest_key(hex_color: str) -> str:
    """Key whose light variant is the closest to `hex_color` in OKLab (first one on ties)."""
    target = _oklab(hex_color)
    return min(LIGHT, key=lambda key: math.dist(target, _oklab(LIGHT[key])))


def to_key(value: str | None) -> str:
    """New user.color for a stored value (idempotent on keys)."""
    color = (value or "").strip().lower()
    if color in LIGHT:
        return color
    if color in MIGRATION_MAP:
        return MIGRATION_MAP[color]
    if HEX.match(color):
        return nearest_key(color)
    return FIRST_AUTO_ASSIGNED


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text('SELECT id, color FROM "user"')).all()
    for user_id, color in rows:
        new = to_key(color)
        if new != color:
            bind.execute(
                sa.text('UPDATE "user" SET color = :color WHERE id = :id'),
                {"color": new, "id": user_id},
            )
    op.drop_column('clinic', 'color_palette')
    keys = ", ".join(f"'{key}'" for key in LIGHT)
    op.create_check_constraint(op.f(CHECK_NAME), 'user', f"color IN ({keys})")


def downgrade() -> None:
    op.drop_constraint(op.f(CHECK_NAME), 'user', type_='check')
    op.add_column(
        'clinic',
        sa.Column(
            'color_palette',
            sa.Enum('default', 'grayscale', 'blue', 'pink_purple', name='color_palette', native_enum=False, length=20),
            server_default='default',
            nullable=False,
        ),
    )
    bind = op.get_bind()
    for key, light in LIGHT.items():
        bind.execute(
            sa.text('UPDATE "user" SET color = :light WHERE color = :key'),
            {"light": light, "key": key},
        )
