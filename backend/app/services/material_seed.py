from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import Database
from app.models.material import Material, MaterialCategory, MaterialUnit


DEMO_MATERIALS = (
    ("Exterior Paint", MaterialCategory.EXTERIOR_PAINT, MaterialUnit.LITRE, Decimal("100"), Decimal("350")),
    ("Stone Cladding", MaterialCategory.STONE_CLADDING, MaterialUnit.SQUARE_FOOT, Decimal("1"), Decimal("180")),
    ("Wall Tiles", MaterialCategory.WALL_TILES, MaterialUnit.SQUARE_FOOT, Decimal("1"), Decimal("120")),
    ("Texture Finish", MaterialCategory.TEXTURE_FINISH, MaterialUnit.SQUARE_FOOT, Decimal("1"), Decimal("90")),
    ("Glass Railing", MaterialCategory.RAILING, MaterialUnit.RUNNING_FOOT, Decimal("1"), Decimal("1200")),
    ("Metal Railing", MaterialCategory.RAILING, MaterialUnit.RUNNING_FOOT, Decimal("1"), Decimal("700")),
)


def seed_demo_materials(database: Database) -> None:
    with database.session_factory() as session:
        if session.scalar(select(Material.id).limit(1)) is not None:
            return
        now = datetime.now(timezone.utc)
        render_types = {"Exterior Paint": "paint", "Stone Cladding": "stone", "Wall Tiles": "tiles", "Texture Finish": "texture", "Glass Railing": "glass", "Metal Railing": "metal"}
        colors = {"Exterior Paint": "#D96C4B", "Stone Cladding": "#9A8B7A", "Wall Tiles": "#6B8FA3", "Texture Finish": "#B47A5A", "Glass Railing": "#75B9D5", "Metal Railing": "#555B63"}
        for name, category, unit, coverage, rate in DEMO_MATERIALS:
            session.add(Material(name=name, category=category.value, unit=unit.value, coverage_per_unit=coverage, unit_rate=rate, color=colors[name], render_type=render_types[name], wastage_percentage=Decimal("5.00"), active=True, is_demo=True, description="Illustrative demo value; not a supplier quotation.", created_at=now, updated_at=now))
        session.commit()

