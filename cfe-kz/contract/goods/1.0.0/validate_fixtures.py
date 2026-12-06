# -*- coding: utf-8 -*-
"""Проверяет fixtures контракта товарных документов 1.0.0: схемы, правило отправителя, склады перемещения и согласованность сумм."""

import json
import re
import sys
from decimal import Decimal
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

ROOT = Path(__file__).resolve().parent
ALLOWED_CODES = (
    "REQUIRED_FIELD_MISSING",
    "REQUIRED_HEADER_MISSING",
    "INVALID_FORMAT",
    "UNSUPPORTED_VERSION",
    "REFERENCE_NOT_FOUND",
    "DUPLICATE_CONFLICT",
    "PERIOD_CLOSED",
    "DEPENDENCY_FAILED",
    "INTERNAL_ERROR",
)
KINDS = ("receipt", "shipment", "transfer")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def pointer(parts):
    out = ""
    for part in parts:
        out += f"[{part}]" if isinstance(part, int) else (("." if out else "") + str(part))
    return out


def errors(validator, instance, headers=False):
    found = set()
    for error in validator.iter_errors(instance):
        path = pointer(error.absolute_path)
        if error.validator == "required":
            field = re.search(r"'([^']+)' is a required property", error.message).group(1)
            full = f"{path}.{field}" if path else field
            code = "REQUIRED_HEADER_MISSING" if headers and field == "organization-id" else "REQUIRED_FIELD_MISSING"
            found.add((code, full))
        else:
            found.add(("INVALID_FORMAT", path))
    return found


def kind_of(type_):
    for kind in KINDS:
        if type_.startswith(kind):
            return kind
    return None


def business(headers, value, kind):
    found = set()
    if headers.get("sender") == "corp" and not isinstance(value.get("id"), int):
        found.add(("REQUIRED_FIELD_MISSING", "id"))
    if kind == "transfer":
        for field in ("provider", "receiver"):
            obj = value.get(field)
            if not isinstance(obj, dict) or not obj.get("uid"):
                found.add(("REQUIRED_FIELD_MISSING", f"{field}.uid"))
    if kind in ("receipt", "shipment"):
        rows = value.get("products")
        if isinstance(rows, list) and "sum" in value:
            try:
                total = sum(Decimal(str(r.get("sum"))) for r in rows)
                vat = sum(Decimal(str(r.get("sum_vat"))) for r in rows)
                doc = Decimal(str(value["sum"]))
                if abs(doc - total) > Decimal("0.01") and abs(doc - total - vat) > Decimal("0.01"):
                    found.add(("INVALID_FORMAT", "sum"))
            except Exception:
                pass
    return found


def main():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    missing = [code for code in ALLOWED_CODES if f"`{code}`" not in readme]
    if missing:
        raise SystemExit("В README нет кодов: " + ", ".join(missing))

    schemas = {
        "headers": load(ROOT / "headers.schema.json"),
        "status-headers": load(ROOT / "status-headers.schema.json"),
        "status-body": load(ROOT / "status-body.schema.json"),
    }
    for kind in KINDS:
        schemas[f"body.{kind}"] = load(ROOT / f"body.{kind}.schema.json")
        schemas[f"body.{kind}.portal"] = load(ROOT / f"body.{kind}.portal.schema.json")

    for name, schema in schemas.items():
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as error:
            raise SystemExit(f"Схема {name} некорректна: {error.message}") from error

    hv = Draft202012Validator(schemas["headers"])
    bodies = {}
    for kind in KINDS:
        bodies[kind] = (
            Draft202012Validator(schemas[f"body.{kind}.portal"]),
            Draft202012Validator(schemas[f"body.{kind}"]),
        )

    failures = []
    files = sorted((ROOT / "fixtures").rglob("*.json"))
    for path in files:
        doc = load(path)
        h, v = doc["headers"], doc["value"]
        kind = kind_of(h.get("type", ""))
        actual = errors(hv, h, headers=True)
        if kind is None:
            actual.add(("INVALID_FORMAT", "type"))
        else:
            bv = bodies[kind][0 if h.get("sender") == "corp" else 1]
            actual |= errors(bv, v)
            actual |= business(h, v, kind)
        expected = {(e["code"], e["path"]) for e in doc.get("expectedErrors", [])}
        if actual != expected:
            failures.append((path.name, sorted(expected), sorted(actual)))

    for name, exp, act in failures:
        print(name, "\n  expected:", exp, "\n  actual:  ", act)
    if failures:
        raise SystemExit(f"Не прошли fixtures: {len(failures)} из {len(files)}")
    print(f"OK: {len(files)} fixtures")


if __name__ == "__main__":
    sys.exit(main())
