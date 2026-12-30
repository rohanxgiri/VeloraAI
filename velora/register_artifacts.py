"""Local authority files that version a tax calculation and return draft."""

from hashlib import sha256
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
TAX_REGISTER = "tax-sources-ay2026-27.json"
RETURN_REGISTER = "return-sources-ay2026-27.json"


def register_bytes(name: str) -> bytes:
    return (DOCS / name).read_bytes()


def register_digest(name: str) -> str:
    return sha256(register_bytes(name)).hexdigest()
