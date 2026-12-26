from typing import Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class JobInput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    ticket_id: int = Field(gt=0)
    print_mode: Literal["mono", "colour"]
    source_page_count: int = Field(ge=1, le=20)
    selected_page_count: int = Field(ge=1, le=20)
    copies: int = Field(ge=1, le=5)
    expires_at: AwareDatetime
    unit_price_paise: int = Field(ge=0, le=(2**63 - 1) // 100)

    @model_validator(mode="after")
    def valid_pages(self) -> Self:
        if self.selected_page_count > self.source_page_count:
            raise ValueError("Selection exceeds the source")
        return self
