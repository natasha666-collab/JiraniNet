"""
backend/main.py
────────────────
JiraniNet FastAPI application entry point.

Responsibilities
────────────────
- Load environment variables from .env (via python-dotenv).
- Create the FastAPI application with lifespan context manager.
- Register all API routers.
- Run database initialisation and idempotent seeding on startup.
- (Milestone 2+) Start the simulation background thread on startup and
  stop it cleanly on shutdown.

Running the application
────────────────────────
  uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000

The --reload flag is for development only.  The simulation thread
lifecycle management (FR-SIM-004, FR-SIM-005) prevents duplicate threads
during Uvicorn's development-mode reload.
"""

import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from pathlib import Path

from dotenv import load_dotenv

# Load .env before importing config so environment variables are available.
load_dotenv()

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.database import init_db, SessionLocal
from backend.seed.seeder import run as seed_run
from backend.seed.resident_seeder import seed_residents
from backend.seed.report_seeder import seed_demo_reports
from backend.routers import health, alerts, dashboard
from backend.routers import reports
from backend.services.simulation import NetworkSimulation
from backend.routers import ai
from backend.routers import insights
from backend.routers import simulation as simulation_router
from backend.routers import auth as auth_router
from backend.auth.session_tokens import key_status as session_key_status


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger(__name__)
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
simulation_service = NetworkSimulation()

# Development only: set JIRANINET_DEV_NO_CACHE=1 in .env so the browser
# revalidates HTML, CSS and JavaScript on every load (ETag gives a cheap 304
# when nothing changed). Off by default, so production caching is unchanged.
DEV_NO_CACHE = os.getenv("JIRANINET_DEV_NO_CACHE", "").strip().lower() in {
    "1", "true", "yes",
}


# ── Lifespan ──────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application startup and shutdown lifecycle.

    Startup:
      1. Initialise database tables (idempotent).
      2. Run idempotent seeder (skips if seed_meta is current).
      3. (Milestone 2) Start simulation background thread.

    Shutdown:
      1. (Milestone 2) Stop simulation background thread cleanly.
    """
    # ── Startup ───────────────────────────────────────────────────────────────
    logger.info("JiraniNet starting up …")
    logger.info("Browser sessions: %s", session_key_status())

    logger.info("Initialising database …")
    init_db()

    logger.info("Running seed check …")
    with SessionLocal() as db:
        seed_run(db)
        seed_residents(db)
        seed_demo_reports(db)
        db.commit()

    simulation_service.start()
    logger.info("JiraniNet startup complete.")
    yield

    # ── Shutdown ──────────────────────────────────────────────────────────────
    logger.info("JiraniNet shutting down …")
    simulation_service.stop()
    logger.info("JiraniNet shutdown complete.")


# ── Application factory ───────────────────────────────────────────────────────
def create_app() -> FastAPI:
    app = FastAPI(
        title="JiraniNet API",
        description=(
            "AI-assisted, offline-first community network intelligence platform.  "
            "Kiroween 2026 Hackathon."
        ),
        version="1.0.0",
        lifespan=lifespan,
        # Disable default /docs and /redoc in production; they are fine for demo.
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )

    # Single shared simulation instance used by the admin control API.
    app.state.simulation = simulation_service

    # ── Development: no stale frontend files ──────────────────────────────────
    if DEV_NO_CACHE:
        logger.info("JIRANINET_DEV_NO_CACHE is on: frontend files sent with Cache-Control: no-cache")

        @app.middleware("http")
        async def dev_no_cache_frontend(request: Request, call_next):
            response = await call_next(request)
            path = request.url.path
            if not path.startswith("/api/") and (
                path == "/" or path.endswith((".html", ".css", ".js"))
            ):
                response.headers["Cache-Control"] = "no-cache"
            return response

        # ── Frontend static files ──────────────────────────────────────────────
    app.mount(
        "/css",
        StaticFiles(directory=str(FRONTEND_DIR / "css")),
        name="frontend-css",
    )
    app.mount(
        "/js",
        StaticFiles(directory=str(FRONTEND_DIR / "js")),
        name="frontend-js",
    )
    # frontend/assets is optional. Git does not track empty directories, so a
    # fresh clone (e.g. on Render) may not have it; StaticFiles would raise at
    # startup. Mount it only when it exists.
    assets_dir = FRONTEND_DIR / "assets"
    if assets_dir.is_dir():
        app.mount(
            "/assets",
            StaticFiles(directory=str(assets_dir)),
            name="frontend-assets",
        )

    @app.get("/", include_in_schema=False)
    async def home_page():
        return FileResponse(FRONTEND_DIR / "index.html") 
    @app.get("/index.html", include_in_schema=False)
    async def index_page():
        # Sidebar "Home" links point here.
        return FileResponse(FRONTEND_DIR / "index.html")
    @app.get("/login.html", include_in_schema=False)
    async def login_page():
        return FileResponse(FRONTEND_DIR / "login.html") 
    @app.get("/resident-login.html", include_in_schema=False)
    async def resident_login_page():
        return FileResponse(FRONTEND_DIR / "resident-login.html")
    @app.get("/resident-dashboard.html", include_in_schema=False)
    async def resident_dashboard_page():
        return FileResponse(FRONTEND_DIR / "resident-dashboard.html") 
    @app.get("/connectivity.html", include_in_schema=False)
    async def connectivity_page():
        return FileResponse(FRONTEND_DIR / "connectivity.html")
    @app.get("/reports.html", include_in_schema=False)
    async def reports_page():
        return FileResponse(FRONTEND_DIR / "reports.html")    
    @app.get("/my-reports.html", include_in_schema=False)
    async def my_reports_page():
        return FileResponse(FRONTEND_DIR / "my-reports.html")
    @app.get("/offline-reports.html", include_in_schema=False)
    async def offline_reports_page():
        return FileResponse(FRONTEND_DIR / "offline-reports.html")
    @app.get("/sw.js", include_in_schema=False)
    async def service_worker_file():
        return FileResponse(FRONTEND_DIR / "sw.js")
    @app.get("/resident-profile.html", include_in_schema=False)
    async def resident_profile_page():
        return FileResponse(FRONTEND_DIR / "resident-profile.html")
    @app.get("/resident-settings.html", include_in_schema=False)
    async def resident_settings_page():
        return FileResponse(FRONTEND_DIR / "resident-settings.html")                   
    @app.get("/dashboard.html", include_in_schema=False)
    async def dashboard_page():
        return FileResponse(FRONTEND_DIR / "dashboard.html")   
    @app.get("/performance.html", include_in_schema=False)
    async def performance_page():
        return FileResponse(FRONTEND_DIR / "performance.html")    
    @app.get("/nodes.html", include_in_schema=False)
    async def nodes_page():
        return FileResponse(FRONTEND_DIR / "nodes.html")
    @app.get("/alerts.html", include_in_schema=False)
    async def alerts_page():
        return FileResponse(FRONTEND_DIR / "alerts.html")   
    @app.get("/admin-reports.html", include_in_schema=False)
    async def admin_reports_page():
        return FileResponse(FRONTEND_DIR / "admin-reports.html")       
    @app.get("/ai-insights.html", include_in_schema=False)
    async def ai_insights_page():
        return FileResponse(FRONTEND_DIR / "ai-insights.html")
    @app.get("/report-detail.html", include_in_schema=False)
    async def report_detail_page():
        return FileResponse(FRONTEND_DIR / "report-detail.html")
    @app.get("/simulation.html", include_in_schema=False)
    async def simulation_page():
        return FileResponse(FRONTEND_DIR / "simulation.html")
    @app.get("/settings.html", include_in_schema=False)
    async def settings_page():
        return FileResponse(FRONTEND_DIR / "settings.html")      
          
    # ── Global exception handler ──────────────────────────────────────────────
    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        """
        Catch-all handler: log the error but never expose a stack trace to the client.
        Returns a structured error response (NFR-021, SR-004).
        """
        logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "An unexpected error occurred.  Please try again.",
                }
            },
        )

    # ── Routers ───────────────────────────────────────────────────────────────
    app.include_router(health.router, prefix="/api")
    app.include_router(auth_router.router, prefix="/api")
    # Milestone 2+: nodes, alerts, simulation routers
    app.include_router(alerts.router, prefix="/api")
    app.include_router(dashboard.router, prefix="/api")
    # Milestone 3+: reports, correlation routers
    app.include_router(reports.router, prefix="/api")
    # Milestone 4+: ai router
    app.include_router(ai.router, prefix="/api")
    app.include_router(insights.router, prefix="/api")
    app.include_router(simulation_router.router, prefix="/api")

    return app


app = create_app()
