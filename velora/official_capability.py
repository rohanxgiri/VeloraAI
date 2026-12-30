"""Release capability registry for official ITR JSON export, by form and scenario.

A schema pass on some fixtures never opens export. A scenario opens only when the registry
records an official offline utility round trip with its evidence, enables the scenario, and
belongs to the same environment as the configured software registration.
"""

import json
import os
from hashlib import sha256
from pathlib import Path

from .official_metadata import registration_status
from .register_artifacts import DOCS

REGISTRY_ENV = "VELORA_OFFICIAL_CAPABILITY_REGISTRY"
REGISTRY_FILE = "official-export-capabilities-ay2026-27.json"


def scenario_of(record: dict) -> str | None:
    if record["form"] == "ITR-1":
        return "ITR1_SALARY_INTEREST"
    scheme = (record["computation"].get("presumptive") or {}).get("scheme")
    return {"44AD": "ITR4_44AD", "44ADA": "ITR4_44ADA"}.get(scheme)


def registry_status() -> dict:
    location = os.environ.get(REGISTRY_ENV) or str(DOCS / REGISTRY_FILE)
    try:
        raw = Path(location).read_bytes()
        registry = json.loads(raw)
        if registry.get("assessment_year") != "2026-27" or not isinstance(registry.get("scenarios"), dict):
            raise ValueError
    except (OSError, ValueError):
        return {"valid": False, "sha256": None, "version": None, "environment": None, "scenarios": {}}
    return {"valid": True, "sha256": sha256(raw).hexdigest(), "version": registry.get("registry_version"),
            "environment": registry.get("environment"), "scenarios": registry["scenarios"]}


def utility_verified(entry: dict | None) -> bool:
    trip = (entry or {}).get("utility_round_trip") or {}
    return (trip.get("status") == "VERIFIED" and trip.get("assessment_year") == "2026-27"
            and bool(trip.get("utility")) and bool(trip.get("performed_on")) and bool(trip.get("evidence_sha256")))


def static_blockers(record: dict) -> list[str]:
    """Global release gates that do not depend on the case database."""
    registry, registration = registry_status(), registration_status()
    entry = registry["scenarios"].get(scenario_of(record) or "")
    blockers = []
    if entry is None:
        blockers.append("SUPPORTED_SCENARIO")
    if not registration["valid"]:
        blockers.append("SOFTWARE_REGISTRATION")
    if not (registration["valid"] and registry["valid"] and registration["environment"] == registry["environment"]):
        blockers.append("REGISTRY_ENVIRONMENT")
    if not utility_verified(entry):
        blockers.append("UTILITY_COMPATIBILITY_VERIFIED")
    if not (entry and entry.get("export") == "ENABLED"):
        blockers.append("SCENARIO_EXPORT_ENABLED")
    return blockers


def capability(record: dict, projection_status: dict | None, evaluation: dict | None = None) -> dict:
    """Backward-compatible capability summary. Pass a full evaluation for the definitive answer."""
    base = {"internal_json": True, "human_summary": True, "pdf_report": True, "official_schema": projection_status,
            "government_filing": "UNSUPPORTED", "scenario": scenario_of(record)}
    if evaluation is not None:
        available = evaluation["levels"]["export_available"]
        return base | {"official_itr_json": available,
                       "official_export_status": "AVAILABLE" if available else "BLOCKED_UNVERIFIED",
                       "official_blockers": evaluation["blockers"], "levels": evaluation["levels"],
                       "gates": evaluation["gates"]}
    blockers = static_blockers(record)
    return base | {"official_itr_json": False,
                   "official_export_status": "BLOCKED_UNVERIFIED" if blockers else "NOT_EVALUATED",
                   "official_blockers": blockers or ["CASE_GATES_NOT_EVALUATED"], "levels": None, "gates": None}
