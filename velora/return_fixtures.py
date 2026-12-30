"""Synthetic, deterministic draft inputs used for M4 verification."""

from .synthetic import make_pdf

PAN = "ZZZPZ1234Z"
TAN = "PNEZ99999Z"


def salary_pdf(gross="1275000", tds=None) -> bytes:
    lines = ["Form 16", "Assessment Year: 2026-27", f"PAN: {PAN}", f"TAN: {TAN}", f"Gross Salary: {gross}"]
    if tds is not None:
        lines.append(f"TDS: {tds}")
    return make_pdf(lines)


def business_pdf(professional=False) -> bytes:
    category, label, amount = ("Professional", "Gross Professional Receipts", "7500000") if professional else (
        "Business", "Gross Turnover", "20000000")
    return make_pdf([f"{category} Turnover Summary", "Assessment Year: 2026-27", f"PAN: {PAN}",
                     f"Business Reference: SYN-M4-{category.upper()}", f"{label}: {amount}"])


def return_details(scheme: str | None = None, *, salary: str = "1275000") -> dict:
    details = {
        "first_name": "Mira", "last_name": "Zadek", "father_name": "Noel Zadek",
        "pan": PAN, "date_of_birth": "1988-05-12",
        "address": {"residence_number": "7 Demonstration House", "locality": "Synthetic Ward", "city": "Pune",
                    "state_code": "19", "pin_code": "411001", "mobile": "9999900000", "email": "mira@example.invalid"},
        "aadhaar_applicable": True, "alternate_contact_applies": False, "representative_filing": False,
        "seventh_proviso_139": False, "section_89_relief": False, "verification_place": "Pune", "bank_accounts": [{
            "ifsc": "ZZZZ0DEMO01", "bank_name": "Synthetic Test Bank", "account_number": "SIM-001234567",
            "account_type": "SB", "use_for_refund": True,
        }],
        "employer_category": "NA" if scheme else "OTH",
    }
    if not scheme:
        details["salary_parts"] = {"salary": salary, "perquisites": "0", "profit_in_lieu": "0"}
    else:
        details["business"] = {
            "activity_code": "09021" if scheme == "44AD" else "16002",
            "activity_name": "Synthetic retail supplies" if scheme == "44AD" else "Synthetic accounting services",
            "trade_name": "Zadek Demo Practice", "creditors": "0", "inventory": "0", "debtors": "0",
            "cash_in_hand": "0",
        }
        if scheme == "44AD":
            details["business"].update(profit_at_6_percent="1186000", profit_at_8_percent="64000")
    return details
