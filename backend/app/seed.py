"""Install the three China Mobile demonstration scenarios on startup."""
from .db import SessionLocal
from .scene_seed import seed_scenes


def seed():
    with SessionLocal() as db:
        seed_scenes(db)
