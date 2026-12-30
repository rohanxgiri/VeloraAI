"""Keep sensitive details in their scoped declaration record."""

PRIVATE_FIELDS = {
    "date_of_birth", "father_name", "residence_number", "locality", "city", "state_code",
    "pin_code", "mobile", "email", "verification_place", "section_80c_schedule",
    "form_10iea_current_ack", "form_10iea_old_ack", "form_10iea_withdrawal_ack",
}


def masked_tail(value: str) -> str:
    return "****" + value[-4:]


def private_field_view(field: dict) -> dict:
    value = field["value"]
    key = field["key"]
    if value is None:
        return field
    if key in PRIVATE_FIELDS:
        return field | {"value": None, "redacted": True}
    if key in {"pan", "self_verification_pan"} and not field.get("redacted"):
        return field | {"value": masked_tail(value), "redacted": True}
    if key == "bank_accounts" and not field.get("redacted"):
        return field | {"redacted": True, "value": [
            {**account, "account_number": masked_tail(account["account_number"])} for account in value
        ]}
    return field


def minimise_draft(record: dict) -> dict:
    declaration = record.get("declaration")
    reference = ({key: declaration[key] for key in ("id", "version", "actor_id", "created_at") if key in declaration}
                 if declaration else None)
    return record | {"declaration": reference,
                     "fields": {key: private_field_view(field) for key, field in record["fields"].items()}}
