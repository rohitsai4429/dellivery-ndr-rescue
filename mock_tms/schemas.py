from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ReattemptRequest(BaseModel):
    date: date
    slot: Literal["morning", "afternoon", "evening"]
    note: str = ""


class AddressUpdateRequest(BaseModel):
    line1: str = Field(min_length=3)
    landmark: str = Field(min_length=2)
    city: str = Field(min_length=2)
    pincode: str = Field(pattern=r"^[1-9][0-9]{5}$")


class RTORequest(BaseModel):
    reason: str = Field(min_length=3)


class PrepaidRequest(BaseModel):
    mode: Literal["prepaid"]


class OptOutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SandboxTenantRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class SandboxNDRRequest(BaseModel):
    reason_code: str = Field(min_length=1, max_length=100)
    language: str = Field(min_length=1, max_length=20)
    customer_name: str = Field(min_length=1, max_length=150)


class WebhookRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
