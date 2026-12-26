from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ...db.session import get_session, schema_ready
from ...schemas.health import Health

router = APIRouter()


@router.get("/health", tags=["Service"])
async def health(request: Request) -> Health:
    return Health(
        version=request.app.version, environment=request.app.state.settings.environment
    )


@router.get(
    "/ready", tags=["Service"], responses={503: {"description": "Database unavailable"}}
)
def ready(request: Request, session: Annotated[Session, Depends(get_session)]):
    try:
        if request.app.state.settings.database_path.is_file() and schema_ready(session):
            return {"status": "ready", "database": "connected"}
    except (SQLAlchemyError, OSError):
        pass
    return JSONResponse({"status": "unavailable", "database": "unavailable"}, status_code=503)
