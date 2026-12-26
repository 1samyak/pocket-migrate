"""Bounded CSV import and lossless portable export, without external services."""
import csv
import io
import json
import re
from datetime import datetime

MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 50_000
MAX_MINOR = 10**15
NAME = re.compile(r"[A-Za-z0-9_.:-]{1,80}\Z")
DECIMAL = re.compile(r"([+-]?)([0-9]{1,16})(?:\.([0-9]{1,12}))?\Z")
MAP_KEYS = {"version", "namespace", "account", "currency", "scale",
            "date_format", "columns", "opening", "expected_closing"}


class InputError(ValueError):
    """Invalid input contract, no portable export may be produced."""


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError("duplicate mapping key")
        result[key] = value
    return result


def _name(value):
    return isinstance(value, str) and NAME.fullmatch(value) is not None


def _minor(value, scale):
    if not isinstance(value, str) or not (m := DECIMAL.fullmatch(value)):
        raise InputError("amount must be plain ASCII decimal")
    sign, whole, fraction = m.groups()
    fraction = fraction or ""
    if any(c != "0" for c in fraction[scale:]):
        raise InputError("amount is not exactly representable at configured scale")
    amount = int(whole) * 10**scale + int(fraction[:scale].ljust(scale, "0") or "0")
    if amount > MAX_MINOR:
        raise InputError("amount exceeds minor-unit limit")
    return -amount if sign == "-" else amount


def _validate_mapping(mapping):
    if not isinstance(mapping, dict) or set(mapping) != MAP_KEYS:
        raise InputError("mapping fields must match v1 schema")
    if type(mapping["version"]) is not int or mapping["version"] != 1:
        raise InputError("unsupported mapping version")
    if not _name(mapping["namespace"]) or not _name(mapping["account"]):
        raise InputError("invalid source namespace or account identifier")
    if not isinstance(mapping["currency"], str) or not re.fullmatch(r"[A-Z]{3}", mapping["currency"]):
        raise InputError("currency must be three uppercase ASCII letters")
    scale = mapping["scale"]
    if type(scale) is not int or not 0 <= scale <= 6:
        raise InputError("scale must be integer 0 through 6")
    if mapping["date_format"] not in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
        raise InputError("unsupported date format")
    columns = mapping["columns"]
    if not isinstance(columns, dict) or set(columns) != {"id", "date", "description", "amount"}:
        raise InputError("columns must contain id, date, description, amount")
    names = []
    for key, value in columns.items():
        if key == "id" and value is None:
            continue
        if not isinstance(value, str) or not value or len(value) > 100:
            raise InputError("invalid column name")
        names.append(value)
    if len(set(names)) != len(names):
        raise InputError("ambiguous column mapping")
    _minor(mapping["opening"], scale)
    if mapping["expected_closing"] is not None:
        _minor(mapping["expected_closing"], scale)
    return mapping


def load_mapping(source):
    """Parse a JSON mapping, rejecting duplicate keys."""
    try:
        if len(source) > MAX_BYTES:
            raise InputError("mapping exceeds size limit")
        return _validate_mapping(json.loads(source, object_pairs_hook=_pairs,
                                            parse_constant=lambda _: (_ for _ in ()).throw(InputError("non-finite JSON"))))
    except (ValueError, TypeError, RecursionError, UnicodeError) as exc:
        raise InputError(str(exc)) from exc


def _date(value, fmt):
    if not isinstance(value, str) or len(value) != 10:
        raise InputError("date does not match configured format")
    try:
        parsed = datetime.strptime(value, fmt)
        if parsed.strftime(fmt) != value:
            raise ValueError
        return parsed.date().isoformat()
    except ValueError:
        raise InputError("date does not match configured format") from None


def _description(value):
    if not isinstance(value, str) or len(value) > 500 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise InputError("description must be at most 500 characters without control characters")
    return value


def preview(source, mapping):
    """Return an import report; invalid rows never silently alter the balance."""
    _validate_mapping(mapping)
    if not isinstance(source, str) or len(source.encode("utf-8")) > MAX_BYTES:
        raise InputError("CSV must be UTF-8 text within input size limit")
    reader = csv.reader(io.StringIO(source, newline=""), strict=True)
    mapping_cols = mapping["columns"]
    opening = _minor(mapping["opening"], mapping["scale"])
    expected = None if mapping["expected_closing"] is None else _minor(mapping["expected_closing"], mapping["scale"])
    accepted, issues, seen, missing = [], [], {}, {}
    replays = 0
    balance = opening
    count = 0
    try:
        header = next(reader, None)
        if not header or len(header) != len(set(header)) or not all(header):
            raise InputError("missing, blank or duplicate CSV header")
        if any(v not in header for v in mapping_cols.values() if v is not None):
            raise InputError("mapped columns missing")
        indexes = {k: None if v is None else header.index(v) for k, v in mapping_cols.items()}
        unmapped = [c for c in header if c not in mapping_cols.values()]
        for count, raw in enumerate(reader, 1):
            if count > MAX_ROWS:
                raise InputError("CSV row limit exceeded")
            def issue(code, message, severity="error"):
                issues.append({"row": count, "code": code, "severity": severity, "message": message})
            if len(raw) != len(header):
                issue("row_width", "row width differs from header")
                continue
            try:
                ident = None if indexes["id"] is None else raw[indexes["id"]] or None
                if ident is not None and not _name(ident):
                    raise InputError("invalid transaction identifier")
                date = _date(raw[indexes["date"]], mapping["date_format"])
                description = _description(raw[indexes["description"]])
                amount = _minor(raw[indexes["amount"]], mapping["scale"])
                if amount == 0:
                    raise InputError("zero-amount transaction unsupported")
            except InputError as exc:
                issue("invalid_row", str(exc))
                continue
            payload = (date, description, amount)
            if ident is not None:
                if ident in seen:
                    if seen[ident] == payload:
                        replays += 1
                    else:
                        issue("identity_conflict", "same source ID has conflicting normalized fields")
                    continue
                seen[ident] = payload
            else:
                issue("missing_identity", "unidentified transaction retained", "review")
                if payload in missing:
                    issue("possible_duplicate", "similar unidentified transaction retained; review source", "review")
                missing[payload] = count
            if abs(balance + amount) > MAX_MINOR:
                issue("balance_limit", "resulting balance exceeds configured implementation limit")
                continue
            balance += amount
            accepted.append({"id": ident, "date": date, "description": description,
                             "amount_minor": amount, "source_row": count})
    except csv.Error as exc:
        raise InputError(f"malformed CSV: {exc}") from exc
    if expected is not None and balance != expected:
        issues.append({"row": None, "code": "closing_mismatch", "severity": "error",
                       "message": "calculated closing differs from expected"})
    status = "error" if any(x["severity"] == "error" for x in issues) else ("review" if issues else "ok")
    return {"version": 1, "namespace": mapping["namespace"], "account": mapping["account"],
            "currency": mapping["currency"], "scale": mapping["scale"],
            "opening_minor": opening, "expected_closing_minor": expected, "closing_minor": balance,
            "net_minor": balance - opening, "status": status, "provisional": status != "ok",
            "row_count": count, "accepted_count": len(accepted), "replay_count": replays,
            "unmapped_columns": unmapped, "issues": issues, "transactions": accepted}


def format_minor(value, scale):
    sign = "-" if value < 0 else ""
    digits = str(abs(value)).zfill(scale + 1)
    return sign + (digits[:-scale] + "." + digits[-scale:] if scale else digits)


def canonical_csv(report, *, allow_review=False):
    """Export mapped fields only; review requires explicit opt-in, errors never export.

    Formula-looking text is refused instead of changing the original value.
    """
    if report["status"] != "ok" and not (allow_review and report["status"] == "review"):
        raise InputError("report must be clean or explicitly authorized for review export")
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["id", "date", "description", "amount"])
    for row in report["transactions"]:
        for value in (row["id"] or "", row["description"]):
            if value.lstrip().startswith(("=", "+", "-", "@")):
                raise InputError("formula-like text blocks CSV export; use reviewed JSON instead")
        writer.writerow([row["id"] or "", row["date"], row["description"],
                         format_minor(row["amount_minor"], report["scale"])])
    return stream.getvalue()
