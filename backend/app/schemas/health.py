from typing import Literal

from pydantic import BaseModel


class Health(BaseModel):
    status: Literal["healthy"] = "healthy"
    application: Literal["PrintFlow"] = "PrintFlow"
    version: str
    environment: Literal["development", "test", "production"]
