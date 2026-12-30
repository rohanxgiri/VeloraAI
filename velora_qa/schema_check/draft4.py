"""A deliberately small, strict JSON Schema draft-04 validator for the official ITR schemas.

Only the keywords that the AY 2026-27 ITR-1 and ITR-4 schemas use are implemented. Any other
validation keyword makes construction fail, so a future schema revision that introduces new
semantics cannot be silently half-validated. Tests cross-check results against the
``jsonschema`` package when it is installed.

Draft-04 semantics kept here: ``pattern`` is an unanchored ECMA-262 search that applies to
strings only; ``exclusiveMinimum``/``exclusiveMaximum`` are booleans; booleans are not
integers. The official schemas also put ``pattern`` on integer fields (for example PinCode);
draft-04 ignores that, so this module reports it only as an ADVISORY issue.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

VALIDATION = {"type", "enum", "multipleOf", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "minLength",
              "maxLength", "pattern", "properties", "required", "additionalProperties", "items", "minItems",
              "maxItems", "allOf", "$ref"}
ANNOTATION = {"description", "default", "$schema", "id", "title", "definitions"}


class UnsupportedSchema(ValueError):
    """The schema uses a keyword this validator does not implement."""


@dataclass(frozen=True)
class Issue:
    path: str
    keyword: str
    message: str
    severity: str = "ERROR"  # ERROR (draft-04 violation) or ADVISORY

    def as_dict(self) -> dict:
        return {"path": self.path, "keyword": self.keyword, "message": self.message, "severity": self.severity}


def _types(value) -> set[str]:
    if value is None:
        return {"null"}
    if isinstance(value, bool):
        return {"boolean"}
    if isinstance(value, int):
        return {"integer", "number"}
    if isinstance(value, float):
        return {"number", "integer"} if value.is_integer() else {"number"}
    if isinstance(value, str):
        return {"string"}
    if isinstance(value, list):
        return {"array"}
    if isinstance(value, dict):
        return {"object"}
    return {"unknown"}


def _json_equal(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    return type(a) is type(b) and a == b


class Validator:
    def __init__(self, schema: dict):
        self.schema = schema
        self.definitions = schema.get("definitions", {})
        self._patterns: dict[str, re.Pattern] = {}
        self._audit(schema, "#")

    # -- schema audit -------------------------------------------------------------------------
    def _audit(self, node, where: str):
        if not isinstance(node, dict):
            raise UnsupportedSchema(f"{where}: schema node is not an object")
        unknown = set(node) - VALIDATION - ANNOTATION
        if unknown:
            raise UnsupportedSchema(f"{where}: unsupported keyword(s) {sorted(unknown)}")
        if "$ref" in node and not node["$ref"].startswith("#/definitions/"):
            raise UnsupportedSchema(f"{where}: only local #/definitions references are supported")
        for key in ("exclusiveMinimum", "exclusiveMaximum"):
            if key in node and not isinstance(node[key], bool):
                raise UnsupportedSchema(f"{where}: draft-04 {key} must be boolean")
        for name, child in node.get("definitions", {}).items():
            self._audit(child, f"{where}/definitions/{name}")
        for name, child in node.get("properties", {}).items():
            self._audit(child, f"{where}/properties/{name}")
        if isinstance(node.get("additionalProperties"), dict):
            self._audit(node["additionalProperties"], f"{where}/additionalProperties")
        items = node.get("items")
        if isinstance(items, dict):
            self._audit(items, f"{where}/items")
        elif isinstance(items, list):
            for index, child in enumerate(items):
                self._audit(child, f"{where}/items/{index}")
        for index, child in enumerate(node.get("allOf", [])):
            self._audit(child, f"{where}/allOf/{index}")

    def resolve(self, node: dict) -> dict:
        seen = set()
        while "$ref" in node:
            name = node["$ref"].rsplit("/", 1)[1]
            if name in seen:
                raise UnsupportedSchema(f"reference cycle at {name}")
            seen.add(name)
            node = self.definitions[name]  # draft-04 ignores keywords beside $ref
        return node

    def node_at(self, path: str) -> dict | None:
        """Schema node for an instance path such as /ITR/ITR1/PersonalInfo/PAN (indices allowed)."""
        node = self.schema
        for key in [part for part in path.strip("/").split("/") if part]:
            node = self._merged(node)
            if key.isdecimal():
                items = node.get("items")
                if not isinstance(items, dict):
                    return None
                node = items
            else:
                props = node.get("properties", {})
                if key not in props:
                    return None
                node = props[key]
        return self._merged(node)

    def _merged(self, node: dict) -> dict:
        node = self.resolve(node)
        if "allOf" not in node:
            return node
        merged: dict = {}
        for part in node["allOf"]:
            part = self._merged(part)
            for key, value in part.items():
                if key == "properties":
                    merged.setdefault("properties", {}).update(value)
                elif key == "required":
                    merged.setdefault("required", []).extend(value)
                else:
                    merged[key] = value
        for key, value in node.items():
            if key == "allOf":
                continue
            if key == "properties":
                merged.setdefault("properties", {}).update(value)
            elif key == "required":
                merged.setdefault("required", []).extend(value)
            else:
                merged[key] = value
        return merged

    # -- validation ----------------------------------------------------------------------------
    def validate(self, instance, *, advisories: bool = True) -> list[Issue]:
        issues: list[Issue] = []
        self._check(instance, self.schema, "", issues, advisories)
        return issues

    def errors(self, instance) -> list[Issue]:
        return [item for item in self.validate(instance) if item.severity == "ERROR"]

    def _pattern(self, text: str) -> re.Pattern:
        if text not in self._patterns:
            self._patterns[text] = re.compile(text)
        return self._patterns[text]

    def _check(self, value, node: dict, path: str, issues: list[Issue], advisories: bool):
        node = self.resolve(node)
        where = path or "/"
        for part in node.get("allOf", []):
            self._check(value, part, path, issues, advisories)
        kinds = _types(value)
        if "type" in node:
            wanted = node["type"] if isinstance(node["type"], list) else [node["type"]]
            if not kinds & set(wanted):
                issues.append(Issue(where, "type", f"expected {'/'.join(wanted)}"))
                return
        if "enum" in node and not any(_json_equal(value, option) for option in node["enum"]):
            issues.append(Issue(where, "enum", "value is not one of the permitted codes"))
        if "number" in kinds:
            if "minimum" in node:
                low = node["minimum"]
                if value < low or (node.get("exclusiveMinimum") and value == low):
                    issues.append(Issue(where, "minimum", f"below minimum {low}"))
            if "maximum" in node:
                high = node["maximum"]
                if value > high or (node.get("exclusiveMaximum") and value == high):
                    issues.append(Issue(where, "maximum", f"above maximum {high}"))
            if "multipleOf" in node and Decimal(str(value)) % Decimal(str(node["multipleOf"])) != 0:
                issues.append(Issue(where, "multipleOf", f"not a multiple of {node['multipleOf']}"))
            if advisories and "pattern" in node and not self._pattern(node["pattern"]).search(str(value)):
                issues.append(Issue(where, "pattern", "integer does not match the pattern the schema documents "
                                    "(ignored by draft-04)", "ADVISORY"))
        if "string" in kinds:
            if "minLength" in node and len(value) < node["minLength"]:
                issues.append(Issue(where, "minLength", f"shorter than {node['minLength']}"))
            if "maxLength" in node and len(value) > node["maxLength"]:
                issues.append(Issue(where, "maxLength", f"longer than {node['maxLength']}"))
            if "pattern" in node and not self._pattern(node["pattern"]).search(value):
                issues.append(Issue(where, "pattern", "does not match the required pattern"))
        if "object" in kinds:
            props = node.get("properties", {})
            for name in node.get("required", []):
                if name not in value:
                    issues.append(Issue(f"{path}/{name}", "required", "required property is missing"))
            extra = node.get("additionalProperties", True)
            for name, child in value.items():
                if name in props:
                    self._check(child, props[name], f"{path}/{name}", issues, advisories)
                elif extra is False:
                    issues.append(Issue(f"{path}/{name}", "additionalProperties", "property is not allowed"))
                elif isinstance(extra, dict):
                    self._check(child, extra, f"{path}/{name}", issues, advisories)
        if "array" in kinds:
            if "minItems" in node and len(value) < node["minItems"]:
                issues.append(Issue(where, "minItems", f"fewer than {node['minItems']} items"))
            if "maxItems" in node and len(value) > node["maxItems"]:
                issues.append(Issue(where, "maxItems", f"more than {node['maxItems']} items"))
            items = node.get("items")
            if isinstance(items, dict):
                for index, child in enumerate(value):
                    self._check(child, items, f"{path}/{index}", issues, advisories)
            elif isinstance(items, list):
                for index, (child, sub) in enumerate(zip(value, items)):
                    self._check(child, sub, f"{path}/{index}", issues, advisories)


def assemble(projection: dict[str, object]) -> dict:
    """Turn flat instance paths (``/ITR/ITR1/.../0/Amt`` -> value) into a nested document.
    ``None`` values are skipped: an unknown value is absent, never zero."""
    root: dict = {}
    def order(path: str):
        return [(0, int(part), "") if part.isdecimal() else (1, 0, part) for part in path.strip("/").split("/")]

    for path in sorted(projection, key=order):
        value = projection[path]
        if value is None:
            continue
        parts = [part for part in path.strip("/").split("/") if part]
        node = root
        for key, nxt in zip(parts, parts[1:] + [None]):
            container = [] if nxt is not None and nxt.isdecimal() else {}
            if isinstance(node, list):
                index = int(key)
                while len(node) <= index:
                    node.append(None)
                if nxt is None:
                    node[index] = value
                else:
                    if node[index] is None:
                        node[index] = container
                    node = node[index]
            else:
                if nxt is None:
                    node[key] = value
                else:
                    node = node.setdefault(key, container)
    return root
