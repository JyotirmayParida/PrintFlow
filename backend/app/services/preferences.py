"""Installation import and transactional business settings."""

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select

from ..models import BusinessPreferences, PrintJob
from ..models.access import Operator
from ..scheduling.policy import Model
from .job_service import write


class Rates(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    mono_paise: int = Field(ge=0, le=10000000)
    colour_paise: int = Field(ge=0, le=10000000)
    mono_ms: int = Field(gt=0, le=86400000)
    colour_ms: int = Field(gt=0, le=86400000)
    setup_ms: int = Field(ge=0, le=86400000)
    aging_ms: int = Field(gt=0, le=86400000)

    def timing(self):
        return Model(self.setup_ms, self.mono_ms, self.colour_ms, self.aging_ms)


def initialize(sessions, settings):
    with write(sessions) as db:
        if db.get(BusinessPreferences, 1) is not None:
            return
        path = settings.database_path.with_suffix(".preferences.json")
        try:
            try:
                path.lstat()
            except FileNotFoundError:
                if db.scalar(select(Operator.id).limit(1)) or db.scalar(
                    select(PrintJob.id).limit(1)
                ):
                    raise ValueError("Existing installation without verified rates") from None
                rates = Rates.model_validate(settings, from_attributes=True)
            else:
                rates = Rates.model_validate_json(path.read_bytes())
        except (OSError, ValueError):
            db.add(BusinessPreferences(id=1, revision=0))
        else:
            db.add(BusinessPreferences(id=1, revision=1, **rates.model_dump()))


def current(db):
    row = db.get(BusinessPreferences, 1)
    if row and row.revision:
        try:
            return Rates.model_validate(row, from_attributes=True)
        except ValidationError:
            pass
    raise HTTPException(
        503, "Pricing unavailable. Ask the operator to verify desk preferences."
    )
