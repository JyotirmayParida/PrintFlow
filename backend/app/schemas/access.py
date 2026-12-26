from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    username: str = Field(min_length=1, max_length=64)
    password: SecretStr = Field(min_length=1, max_length=256)


class Setup(Credentials):
    username: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{2,31}$")
    shop_name: str = Field(max_length=80)

    @field_validator("shop_name")
    @classmethod
    def valid_shop(cls, value):
        if not value.strip() or not value.isprintable():
            raise ValueError("Invalid shop name")
        return value.strip()

    @field_validator("password")
    @classmethod
    def valid_password(cls, value):
        password = value.get_secret_value()
        if len(password) < 15 or not password.strip():
            raise ValueError("Use a passphrase of at least 15 characters")
        return value


class Join(BaseModel):
    model_config = ConfigDict(extra="forbid")
    credential: SecretStr = Field(min_length=43, max_length=43)


class OperatorInfo(BaseModel):
    shop_name: str
    username: str
    expires_at: datetime


class CustomerInfo(BaseModel):
    shop_name: str
    ticket_number: str
    expires_at: datetime


class QRInfo(BaseModel):
    state: Literal["active", "inactive", "rotate"]
    expires_at: datetime | None = None
    url: str | None = None
