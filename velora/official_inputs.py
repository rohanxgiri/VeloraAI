"""Requests for taxpayer confirmation and official ITR JSON export."""

from typing import Annotated, Literal

from pydantic import Field, StrictBool, StringConstraints

from .api_models import Input
from .return_inputs import ReviewReason

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
City = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=25,
                                        pattern=r"^[A-Za-z][A-Za-z .'-]{0,24}$")]


class TaxpayerConfirmation(Input):
    draft_version: int = Field(ge=1)
    body_sha256: Digest
    statement_version: Literal["M6A-TAXPAYER-1"]
    accepted: StrictBool


class OfficialExportRequest(Input):
    intermediary_city: City
    reason: ReviewReason
    acknowledged_warnings: list[Literal["BALANCE_PAYABLE_SECTION_140A"]] = Field(default_factory=list, max_length=4)
