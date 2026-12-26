from pathlib import Path
from typing import Literal

from pydantic import Field, PositiveInt, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PRINTFLOW_", env_file=ROOT / ".env", extra="ignore"
    )
    environment: Literal["development", "test", "production"] = "development"
    database_path: Path = Path("runtime/data/printflow.db")

    operator_seconds: PositiveInt = 28800
    idle_seconds: PositiveInt = 1800
    customer_seconds: PositiveInt = 1800
    qr_seconds: PositiveInt = 86400
    customer_origin: str = "http://127.0.0.1:5173"

    upload_bytes: PositiveInt = Field(default=5 * 1024 * 1024, le=32 * 1024 * 1024)
    storage_bytes: PositiveInt = 256 * 1024 * 1024
    active_uploads: PositiveInt = Field(default=2, le=8)
    max_drafts: PositiveInt = 3
    max_pages: PositiveInt = Field(default=20, le=20)
    max_copies: PositiveInt = Field(default=5, le=5)
    mono_paise: int = Field(default=200, ge=0, le=10000000)
    colour_paise: int = Field(default=1000, ge=0, le=10000000)
    draft_seconds: PositiveInt = 900
    quote_seconds: PositiveInt = 300
    pending_seconds: PositiveInt = 1800
    queue_seconds: PositiveInt = 86400
    cleanup_seconds: PositiveInt = 60
    render_seconds: PositiveInt = Field(default=60, le=300)
    render_memory_mb: PositiveInt = Field(default=512, le=1024)
    render_dpi: PositiveInt = Field(default=150, ge=72, le=300)
    output_seconds: PositiveInt = 1800
    output_pages: PositiveInt = Field(default=100, le=100)
    output_bytes: PositiveInt = Field(default=104857600, le=104857600)
    setup_ms: int = Field(default=0, ge=0, le=86400000)
    mono_ms: PositiveInt = Field(default=3000, le=86400000)
    colour_ms: PositiveInt = Field(default=6000, le=86400000)
    aging_ms: PositiveInt = Field(default=60000, le=86400000)
    parse_seconds: PositiveInt = 10

    @field_validator("database_path")
    @classmethod
    def resolve_database(cls, path: Path) -> Path:
        resolved = (ROOT / path).resolve()
        if any(resolved.is_relative_to(ROOT / name) for name in ("frontend", "reference")):
            raise ValueError("Use a private database location")
        return resolved
