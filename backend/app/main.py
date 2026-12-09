from contextlib import asynccontextmanager
import math
from decimal import Decimal
from typing import Any

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes.health import router as health_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.projects import router as projects_router
from app.api.routes.images import router as images_router
from app.api.routes.regions import router as regions_router
from app.api.routes.materials import router as materials_router
from app.api.routes.material_assignments import router as assignments_router
from app.api.routes.renders import router as renders_router
from app.api.routes.sam import router as sam_router
from app.api.routes.measurements import router as measurements_router
from app.api.routes.quantities import router as quantities_router
from app.api.routes.cost_estimates import router as cost_estimates_router
from app.api.routes.reports import router as reports_router
from app.api.routes.ai_refinements import router as ai_refinements_router
from app.core.config import settings
from app.db.session import Database, default_database, get_db
from app.services.material_seed import seed_demo_materials


def create_app(database: Database = default_database) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        database.initialize()
        seed_demo_materials(database)
        yield

    application = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

    def sanitize_validation_value(value: Any) -> Any:
        if isinstance(value, BaseException):
            return str(value)
        if isinstance(value, Decimal):
            return str(value)
        if isinstance(value, float) and not math.isfinite(value):
            return str(value)
        if isinstance(value, dict):
            return {key: sanitize_validation_value(item) for key, item in value.items()}
        if isinstance(value, list):
            return [sanitize_validation_value(item) for item in value]
        return value

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(_request: Any, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": sanitize_validation_value(exc.errors())},
        )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(health_router, prefix="/api")
    application.include_router(projects_router, prefix="/api")
    application.include_router(images_router, prefix="/api")
    application.include_router(regions_router, prefix="/api")
    application.include_router(materials_router, prefix="/api")
    application.include_router(assignments_router, prefix="/api")
    application.include_router(renders_router, prefix="/api")
    application.include_router(sam_router, prefix="/api")
    application.include_router(measurements_router, prefix="/api")
    application.include_router(quantities_router, prefix="/api")
    application.include_router(cost_estimates_router, prefix="/api")
    application.include_router(reports_router, prefix="/api")
    application.include_router(ai_refinements_router, prefix="/api")
    application.include_router(dashboard_router, prefix="/api")
    if database is not default_database:
        application.dependency_overrides[get_db] = database.get_session

    @application.get("/")
    def read_root() -> dict[str, str]:
        return {"name": settings.app_name, "status": "ready"}

    return application


app = create_app()

