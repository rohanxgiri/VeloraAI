"""Official ITR JSON creation metadata from genuine, operator-held registration details.

`CreationInfo` identifies the software that created the return file. The AY 2026-27 schemas
require `SWCreatedBy` and `JSONCreatedBy` as `SW` followed by eight digits. The Income Tax
Department links that identifier to a registered e-Return Intermediary (ERI API error
EF500059, "The software Id is not linked with the ERI"). Velora therefore never generates,
guesses or borrows the identifier. It reads it from an operator-attested registration record.

The official v1.2 utilities write their own ITD identifier and compute `Digest` as a keyed
HMAC-SHA256 with a utility secret. Velora must not reuse that identifier or imitate that
digest. The schema also permits the literal `-`, which Velora uses. Whether the portal accepts
`-` from third-party software is not established, so it is part of the utility verification gate.
"""

import json
import os
import re
from datetime import date
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

REGISTRATION_ENV = "VELORA_ITD_SOFTWARE_REGISTRATION"
DIGEST_PLACEHOLDER = "-"
# Identifiers in the official ITD v1.2 Excel utilities (EfilingCommon and GenerateJSON modules,
# read statically on 31 December 2026). SW90002627 is the active AY 2026-27 value. The others
# appear as earlier values in comments. All identify ITD's own software.
OFFICIAL_UTILITY_IDS = frozenset({"SW90002627", "SW90002526", "SW90002425", "SW90002324"})
FORM_DESCRIPTIONS = {
    # Text used by the official ITD ERI API specification sample (v1.1, 2021) for ITR-1.
    "ITR-1": "For Indls having Income from Salary, Pension, family pension and Interest",
    # Velora's description of the notified ITR-4 scope. The schema checks only its length.
    "ITR-4": "For Individuals, HUFs and Firms having presumptive business income",
}
SoftwareId = Annotated[str, Field(pattern=r"^SW[0-9]{8}$")]
CITY = re.compile(r"^[A-Za-z][A-Za-z .'-]{0,24}$")


class SoftwareRegistration(BaseModel):
    """A registration record maintained by the deploying organization, never by Velora."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    software_id: SoftwareId
    json_created_by: SoftwareId
    software_version: Annotated[str, Field(min_length=1, max_length=10, pattern=r"^[A-Za-z0-9._-]+$")]
    eri_registration_reference: Annotated[str, Field(min_length=3, max_length=64)]
    registered_entity: Annotated[str, Field(min_length=3, max_length=125)]
    attested_by: Annotated[str, Field(min_length=3, max_length=125)]
    attested_on: date
    environment: Literal["PRODUCTION", "SYNTHETIC_TEST"]
    digest_policy: Literal["SCHEMA_PLACEHOLDER"] = "SCHEMA_PLACEHOLDER"

    @field_validator("software_id", "json_created_by")
    @classmethod
    def not_official_utility(cls, value: str) -> str:
        if value in OFFICIAL_UTILITY_IDS:
            raise ValueError("The official utility's software identifier cannot identify Velora.")
        return value


def registration_status() -> dict:
    """Load and validate the configured registration. Never raises for a missing file."""
    location = os.environ.get(REGISTRATION_ENV, "")
    base = {"configured": bool(location), "valid": False, "environment": None, "sha256": None,
            "digest_policy": None, "problem": None}
    if not location:
        return base | {"problem": "NOT_CONFIGURED"}
    try:
        raw = Path(location).read_bytes()
    except OSError:
        return base | {"problem": "FILE_UNAVAILABLE"}
    try:
        registration = SoftwareRegistration.model_validate(json.loads(raw))
    except (ValueError, ValidationError):
        return base | {"problem": "INVALID_REGISTRATION", "sha256": sha256(raw).hexdigest()}
    return base | {"valid": True, "environment": registration.environment, "sha256": sha256(raw).hexdigest(),
                   "digest_policy": registration.digest_policy, "registration": registration}


def public_status(status: dict) -> dict:
    """The registration view safe for CA screens: no registration reference or attestor."""
    registration = status.get("registration")
    return {key: status[key] for key in ("configured", "valid", "environment", "sha256", "digest_policy", "problem")} | {
        "software_id": registration.software_id if registration else None,
        "software_version": registration.software_version if registration else None,
    }


def valid_city(value: str) -> bool:
    return bool(CITY.fullmatch(value or ""))


def form_block(form: str) -> dict:
    key = "Form_" + form.replace("-", "")
    return {key: {"FormName": form, "Description": FORM_DESCRIPTIONS[form], "AssessmentYear": "2026",
                  "SchemaVer": "Ver1.0", "FormVer": "Ver1.0"}}


def creation_info(registration: SoftwareRegistration, created_on: date, intermediary_city: str) -> dict:
    if not valid_city(intermediary_city):
        raise ValueError("Provide the intermediary city in letters, up to 25 characters.")
    return {"SWVersionNo": registration.software_version, "SWCreatedBy": registration.software_id,
            "JSONCreatedBy": registration.json_created_by, "JSONCreationDate": created_on.isoformat(),
            "IntermediaryCity": intermediary_city, "Digest": DIGEST_PLACEHOLDER}
