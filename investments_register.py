import calendar
import csv
import io
import json
import os
import re
import tempfile
from contextlib import suppress
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path


INSTRUMENT_FIELDS = (
    "investment_id", "type", "provider", "plan_or_series", "account_ref", "tally_company", "tally_ledger",
    "start_date", "term_type", "maturity_date", "principal", "units", "approx_interest", "payout_frequency",
    "rate_percent", "rate_type", "rate_as_of", "holder_name", "nominee", "status", "narration",
)
PAYOUT_FREQUENCIES = (
    "", "MONTHLY", "QUARTERLY", "HALF_YEARLY", "YEARLY",
    "AT_MATURITY", "AFTER_MATURITY_LIFETIME", "NONE",
)
EVENT_FIELDS = (
    "event_id", "investment_id", "event_type", "trigger", "due_date", "frequency", "end_date", "stop_condition",
    "amount", "remind_days_before", "beneficiary_ref", "status",
)
FREQUENCY_MONTHS = {"MONTHLY": 1, "QUARTERLY": 3, "HALF_YEARLY": 6, "YEARLY": 12}


def investment_date(value, column):
    if not value:
        return None
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    except ValueError:
        pass
    raise ValueError(f"{column} must use YYYY-MM-DD.")


def csv_table(text, columns, required, name):
    if not isinstance(text, str):
        raise ValueError(f"Choose the {name} CSV file.")
    reader = csv.reader(io.StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
    try:
        headers = [value.strip().casefold() for value in next(reader, [])]
        if len(set(headers)) != len(headers) or not set(required).issubset(headers):
            raise ValueError(f"{name} CSV must have unique header columns and include {', '.join(required)}.")
        for number, values in enumerate(reader, start=2):
            if not any(value.strip() for value in values):
                continue
            if len(values) > len(headers):
                raise ValueError(f"{name} row {number} has more cells than the header.")
            fields = dict(zip(headers, values))
            yield number, {column: fields.get(column, "").strip() for column in columns}
    except csv.Error as error:
        raise ValueError(f"Invalid {name} CSV near line {reader.line_num}: {error}") from error


def positive_number(value, column):
    if value and not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        raise ValueError(f"{column} must be a nonnegative number without separators.")


def validate_instrument(row):
    if not row["investment_id"] or not row["type"]:
        raise ValueError("Set an investment ID and type.")
    start = investment_date(row["start_date"], "start_date")
    maturity = investment_date(row["maturity_date"], "maturity_date")
    investment_date(row["rate_as_of"], "rate_as_of")
    if start and maturity and maturity < start:
        raise ValueError("Maturity date is before the start date.")
    for field in ("principal", "units", "approx_interest", "rate_percent"):
        positive_number(row[field], field)
    for field in ("type", "term_type", "rate_type", "status", "payout_frequency"):
        row[field] = row[field].upper()
    if row["payout_frequency"] not in PAYOUT_FREQUENCIES:
        raise ValueError("Invalid payout_frequency. Use MONTHLY, QUARTERLY, HALF_YEARLY, YEARLY, AT_MATURITY, AFTER_MATURITY_LIFETIME, or NONE.")
    row["status"] = row["status"] or "ACTIVE"


def validate_event(row):
    if not all(row[key] for key in ("event_id", "investment_id", "event_type", "trigger")):
        raise ValueError("Set event ID, investment ID, event type and trigger.")
    for field in ("event_type", "trigger", "frequency", "stop_condition", "status"):
        row[field] = row[field].upper()
    row["status"] = row["status"] or "ACTIVE"
    row["frequency"] = row["frequency"] or "ONCE"
    due = investment_date(row["due_date"], "due_date")
    end = investment_date(row["end_date"], "end_date")
    if row["trigger"] == "DATE" and not due:
        raise ValueError("A DATE trigger needs a due date.")
    if end and due and end < due:
        raise ValueError("End date is before the due date.")
    if row["frequency"] not in ("ONCE", "WEEKLY", *FREQUENCY_MONTHS):
        raise ValueError("Use ONCE, WEEKLY, MONTHLY, QUARTERLY, HALF_YEARLY or YEARLY for frequency.")
    positive_number(row["amount"], "amount")
    if row["remind_days_before"]:
        offsets = row["remind_days_before"].split("|")
        if any(not re.fullmatch(r"[0-9]{1,3}", item.strip()) for item in offsets):
            raise ValueError("Use reminder offsets from 0 to 999, separated by |.")
        row["remind_days_before"] = "|".join(str(value) for value in sorted({int(item) for item in offsets}, reverse=True))


def validated_rows(text, columns, required, name, key, validate):
    rows = {}
    for line, row in csv_table(text, columns, required, name):
        try:
            validate(row)
            if row[key] in rows:
                raise ValueError(f"Duplicate {key}.")
        except ValueError as error:
            raise ValueError(f"{name} row {line}: {error}") from error
        rows[row[key]] = row
    return rows


def read_register(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"investments": {}, "events": {}}


def write_register(path, register):
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
            temp_path = Path(file.name)
            json.dump(register, file, ensure_ascii=False, indent=2)
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            with suppress(OSError):
                temp_path.unlink(missing_ok=True)


def normalize_row(payload, columns):
    if not isinstance(payload, dict):
        raise ValueError("Invalid row details.")
    return {col: str(payload.get(col) if payload.get(col) is not None else "").strip() for col in columns}


def upsert_investment(path, payload):
    register = read_register(path)
    row = normalize_row(payload, INSTRUMENT_FIELDS)
    validate_instrument(row)
    register["investments"][row["investment_id"]] = row
    write_register(path, register)
    return register


def upsert_event(path, payload):
    register = read_register(path)
    row = normalize_row(payload, EVENT_FIELDS)
    validate_event(row)
    if row["investment_id"] not in register["investments"]:
        raise ValueError(f"Unknown investment ID: {row['investment_id']}.")
    register["events"][row["event_id"]] = row
    write_register(path, register)
    return register


def delete_event(path, event_id):
    if not isinstance(event_id, str) or not event_id.strip():
        raise ValueError("Choose an event to delete.")
    register = read_register(path)
    key = event_id.strip()
    if key not in register["events"]:
        raise ValueError(f"Event {key} was not found.")
    del register["events"][key]
    write_register(path, register)
    return register


def import_register(path, investments_text, events_text):
    register = read_register(path)
    added_investments = validated_rows(investments_text, INSTRUMENT_FIELDS, ("investment_id", "type"),
                                      "Investments", "investment_id", validate_instrument)
    added_events = validated_rows(events_text, EVENT_FIELDS, ("event_id", "investment_id", "event_type", "trigger"),
                                 "Events", "event_id", validate_event)
    if not added_investments and not added_events:
        raise ValueError("Add at least one investment or event row before importing.")
    register["investments"].update(added_investments)
    missing = {row["investment_id"] for row in added_events.values()} - register["investments"].keys()
    if missing:
        raise ValueError("Events refer to missing investment IDs: " + ", ".join(sorted(missing)))
    register["events"].update(added_events)
    write_register(path, register)
    return register


def occurrence(first, frequency, today):
    if first >= today or frequency == "ONCE":
        return first
    if frequency == "WEEKLY":
        return first + timedelta(days=((today - first).days + 6) // 7 * 7)
    interval = FREQUENCY_MONTHS[frequency]
    period = ((today.year - first.year) * 12 + today.month - first.month) // interval
    for step in (period, period + 1):
        year, month = divmod(first.year * 12 + first.month - 1 + step * interval, 12)
        if year > 9999:
            return None
        month += 1
        anchor = calendar.monthrange(year, month)[1]
        planned = date(year, month, min(first.day, anchor))
        if planned >= today:
            return planned
    return None


def register_view(register, today=None):
    today = today or date.today()
    reminders = []
    investments = register["investments"]
    for event in register["events"].values():
        investment = investments[event["investment_id"]]
        if event["trigger"] != "DATE" or event["status"] != "ACTIVE" or investment["status"] != "ACTIVE":
            continue
        offsets = event["remind_days_before"]
        if not offsets:
            continue
        next_due = occurrence(date.fromisoformat(event["due_date"]), event["frequency"], today)
        if next_due is None or (event["end_date"] and next_due > date.fromisoformat(event["end_date"])):
            continue
        days_until = (next_due - today).days
        alerts = [int(value) for value in offsets.split("|")]
        reminders.append({"eventId": event["event_id"], "investmentId": event["investment_id"], "eventType": event["event_type"],
                          "dueDate": next_due.isoformat(), "daysUntil": days_until, "reminderDue": days_until <= max(alerts),
                          "offsets": alerts})
    grand_total = Decimal(0)
    annual_interest = Decimal(0)
    rated_count = 0
    active_count = 0
    by_provider = {}
    for item in investments.values():
        if item["status"] != "ACTIVE":
            continue
        active_count += 1
        principal = Decimal(item["principal"]) if item["principal"] else Decimal(0)
        grand_total += principal
        if item["principal"] and item["rate_percent"]:
            annual_interest += principal * Decimal(item["rate_percent"]) / Decimal(100)
            rated_count += 1
        provider = item["provider"] or item["type"] or "Other"
        bucket = by_provider.setdefault(provider, {"provider": provider, "count": 0, "principal": Decimal(0)})
        bucket["count"] += 1
        bucket["principal"] += principal

    sorted_reminders = sorted(reminders, key=lambda reminder: reminder["dueDate"])
    providers = sorted(
        [{"provider": b["provider"], "count": b["count"], "principal": format(b["principal"], "f")} for b in by_provider.values()],
        key=lambda b: Decimal(b["principal"]),
        reverse=True,
    )
    summary = {
        "grandTotal": format(grand_total, "f"),
        "activeCount": active_count,
        "totalCount": len(investments),
        "annualInterestEstimate": format(annual_interest.quantize(Decimal("0.01")), "f"),
        "ratedCount": rated_count,
        "upcoming30Count": sum(1 for r in sorted_reminders if 0 <= r["daysUntil"] <= 30),
        "dueNowCount": sum(1 for r in sorted_reminders if r["reminderDue"]),
        "byProvider": providers,
    }
    return {
        "investments": list(investments.values()),
        "events": list(register["events"].values()),
        "reminders": sorted_reminders,
        "summary": summary,
    }


def reconcile_balances(register, tally_balances):
    lookup = {name.strip().casefold(): (name, amount) for name, amount in tally_balances.items() if name.strip()}
    rows = []
    matched = 0
    mismatched = 0
    missing = 0
    for item in register["investments"].values():
        if item["status"] != "ACTIVE" or not item["tally_ledger"]:
            continue
        ledger = item["tally_ledger"].strip()
        reg_amount = Decimal(item["principal"]) if item["principal"] else Decimal(0)
        entry = lookup.get(ledger.casefold())
        if entry is None:
            missing += 1
            rows.append({
                "investmentId": item["investment_id"],
                "ledger": ledger,
                "register": format(reg_amount, "f"),
                "tally": None,
                "difference": None,
                "status": "missing",
            })
            continue
        _, tally_amount = entry
        diff = reg_amount - tally_amount
        if diff == 0:
            matched += 1
            status = "matched"
        else:
            mismatched += 1
            status = "mismatch"
        rows.append({
            "investmentId": item["investment_id"],
            "ledger": ledger,
            "register": format(reg_amount, "f"),
            "tally": format(tally_amount, "f"),
            "difference": format(diff, "f"),
            "status": status,
        })
    order = {"mismatch": 0, "missing": 1, "matched": 2}
    rows.sort(key=lambda r: (order.get(r["status"], 9), r["investmentId"]))
    return {"rows": rows, "matched": matched, "mismatched": mismatched, "missing": missing}
