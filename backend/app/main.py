import asyncio
import json
import logging
import secrets
from contextlib import asynccontextmanager, suppress
from threading import BoundedSemaphore

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from .api.v1 import dashboard, orders, scheduler
from .api.v1.access import customer, operator
from .api.v1.health import router
from .core.access import Attempts
from .core.config import Settings
from .db.session import database_engine, schema_ready
from .live import Hub, stream
from .scheduling.dispatcher import Dispatcher
from .services.cleanup import cleanup, periodic
from .services.job_service import JobError, recover
from .services.preferences import initialize
from .services.storage import Storage
from .services.virtual_printer import Printer

logger = logging.getLogger("printflow")
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.setLevel(logging.INFO)
logger.propagate = False


def create_app(settings: Settings) -> FastAPI:
    development = settings.environment == "development"
    engine = database_engine(settings.database_path)
    sessions = sessionmaker(engine)

    @asynccontextmanager
    async def lifespan(app):
        app.state.hub.loop = asyncio.get_running_loop()
        task = None
        try:
            if settings.database_path.is_file():
                try:
                    with sessions() as session:
                        migrated = schema_ready(session)
                    if migrated:
                        initialize(sessions, settings)
                        recover(sessions)
                        task = asyncio.create_task(periodic(app.state))
                        await asyncio.to_thread(cleanup, app.state)
                        app.state.dispatcher.start()
                except (SQLAlchemyError, OSError):
                    logger.error('{"event":"startup_storage_unavailable"}')
            yield
        finally:
            await asyncio.to_thread(app.state.dispatcher.close)
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            await asyncio.to_thread(app.state.printer.close)
            app.state.hub.cancel_timer()
            app.state.hub.loop = None
            engine.dispose()

    app = FastAPI(
        lifespan=lifespan,
        title="PrintFlow",
        version="0.1.0",
        docs_url="/docs" if development else None,
        redoc_url=None,
        openapi_url="/openapi.json" if development else None,
    )
    app.state.csrf_key = secrets.token_bytes(32)
    app.state.qr_token = None
    app.state.attempts = Attempts()
    app.state.settings = settings
    app.include_router(dashboard.router, prefix="/api/v1")
    app.include_router(operator, prefix="/api/v1")
    app.include_router(customer, prefix="/api/v1")

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        # Default validation errors can contain the submitted password or QR.
        return JSONResponse({"detail": "Check the supplied fields"}, status_code=422)

    app.state.slots = BoundedSemaphore(settings.active_uploads)
    app.state.storage = Storage(settings)
    app.state.printer = Printer()
    app.include_router(orders.customer, prefix="/api/v1")
    app.include_router(orders.operator, prefix="/api/v1")
    app.state.sessions = sessions
    app.state.hub = Hub(sessions)
    app.add_api_websocket_route("/api/v1/{role}/ws", stream)
    app.state.dispatcher = Dispatcher(app.state)
    app.include_router(scheduler.router, prefix="/api/v1")

    @app.exception_handler(JobError)
    async def conflict(request, exc):
        return JSONResponse(
            {"detail": "Order state changed. Refresh your orders."}, status_code=409
        )

    @app.exception_handler(SQLAlchemyError)
    @app.exception_handler(OSError)
    async def unavailable(request, exc):
        return JSONResponse({"detail": "Storage unavailable. Try again."}, status_code=503)

    app.include_router(router, prefix="/api/v1")

    @app.middleware("http")
    async def record_request(request: Request, call_next):
        try:
            response = await call_next(request)
        except Exception:
            response = JSONResponse({"detail": "Internal server error"}, status_code=500)
        # Only log registered route templates, never user-supplied URLs or bodies.
        route = getattr(request.scope.get("route"), "path", "unmatched")
        status = response.status_code
        logger.log(
            logging.ERROR if status >= 500 else logging.INFO,
            json.dumps({"event": "request", "route": route, "status": status}),
        )
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        return response

    return app


app = create_app(Settings())
