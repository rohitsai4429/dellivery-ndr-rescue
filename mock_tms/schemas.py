from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class RescheduleRequest(BaseModel):
    delivery_date: date
    slot: Literal["morning", "afternoon", "evening"]


class AddressUpdateRequest(BaseModel):
    line1: str = Field(min_length=3)
    landmark: str = Field(min_length=2)
    city: str = Field(min_length=2)
    pincode: str = Field(pattern=r"^[1-9][0-9]{5}$")


class RTORequest(BaseModel):
    reason: str = Field(min_length=3)


class PrepaidRequest(BaseModel):
    confirmed: Literal[True]


class OptOutRequest(BaseModel):
    reason: str = "Customer requested STOP"