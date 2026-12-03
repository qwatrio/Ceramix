"""ASGI entry point that adds the ERD-based catalog routes to the main API."""

# Import models before lifespan creates tables so SQLAlchemy knows every table.
from app import catalog_models as _catalog_models  # noqa: F401
from app.main import app
from app.catalog_api import router

app.include_router(router)
