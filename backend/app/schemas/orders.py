from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    draft_id: str = Field(pattern="^[0-9a-f]{32}$")


class Preferences(Input):
    print_mode: Literal["mono", "colour"]
    copies: int = Field(ge=1, le=5)
    pages: str = Field(default="all", min_length=1, max_length=160)


class Confirmation(Input):
    quote_id: str = Field(pattern="^[0-9a-f]{32}$")


class DraftInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    draft_id: str
    display_name: str
    source_page_count: int
    file_size_bytes: int
    expires_at: datetime


class Price(BaseModel):
    source_page_count: int
    selected_pages: list[int]
    selected_page_count: int
    copies: int
    print_mode: Literal["mono", "colour"]
    unit_price_paise: int
    impressions: int
    total_amount_paise: int
    currency: Literal["INR"] = "INR"


class Quote(Price):
    draft_id: str
    quote_id: str
    expires_at: datetime


class PrintInfo(BaseModel):
    retries_left: int = 0
    retry: bool = False
    failure: str | None = None
    pages: int | None = None
    size: int | None = None
    expires_at: datetime | None = None
    available: bool = False


class PrinterStatus(BaseModel):
    name: str = "Virtual PDF Printer"
    busy: bool
    order_id: int | None
    modes: tuple[str, str] = ("mono", "colour")


class Accepted(BaseModel):
    order_id: int
    status: Literal["PROCESSING"]


class QueueInfo(BaseModel):
    position: int
    ahead: int
    projected_wait_ms: int
    active: bool


class Order(Price):
    expires_at: datetime | None = None
    priority: str | None = None
    history: list[dict] = []
    queue: QueueInfo | None = None
    printer: PrintInfo | None = None
    order_id: int
    ticket_number: str
    display_name: str
    created_at: datetime
    status: str


class OrderList(BaseModel):
    items: list[Order]
    total: int
    pending: int
    queued: int
