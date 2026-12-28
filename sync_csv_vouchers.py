"""Import e-Samsara daybook CSVs and mobile entry CSVs."""

import csv
import hashlib
import io
import json
import re
from contextlib import closing
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from db_manager import connect_database, same_voucher_content, take_safety_snapshot
from voucher_data import next_voucher_number


DAYBOOK_FIELDS = {
    "number": ("voucherno", "vouchernumber"),
    "type": ("vouchertype", "type"),
    "date": ("date",),
    "party": ("partyaccount", "party", "account"),
    "narration": ("narration", "remarks", "remark"),
    "total": ("totalvoucheramount", "totalamount", "total"),
    "ledger": ("lineledger", "particulars", "ledger"),
    "amount": ("lineamount", "amount"),
    "side": ("debitcredit", "drcr", "entrytype"),
}
ENTRY_FIELDS = {
    "date": ("date", "txndate", "transactiondate", "valuedate"),
    "type": ("type", "vouchertype"),
    "ledger": ("ledger", "particulars"),
    "debit": ("debit", "dr", "withdrawal"),
    "credit": ("credit", "cr", "deposit"),
    "party": ("account", "mode", "paymentmode", "bankcash"),
    "narration": ("narration", "remarks", "remark", "description"),
    "mobile_entry_id": ("entryid",),
    "mobile_revision": ("revision",),
    "previous_entry": ("previousentry",),
}
VOUCHER_TYPES = {name.lower(): name for name in ("Payment", "Receipt", "Contra", "Journal")}
SIDES = {"dr": "Dr", "debit": "Dr", "cr": "Cr", "credit": "Cr"}


def read_text(content):
    if isinstance(content, str):
        return content.lstrip("\ufeff")
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        return content.decode("utf-16")
    return content.decode("utf-8-sig")


def parse_date(value):
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y",
                "%d-%b-%Y", "%d-%B-%Y", "%d/%b/%Y", "%d %b %Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"Invalid date '{value}'. Use YYYY-MM-DD or DD/MM/YYYY.")


def parse_amount(value, desktop_export=False):
    try:
        amount = Decimal(value.replace(",", "").replace("₹", "").strip())
        if amount.is_finite() and amount >= 0:
            rounded = amount.quantize(Decimal("0.01"))
            tolerance = Decimal("0.00000001") if desktop_export else 0
            if abs(amount - rounded) <= tolerance:
                return rounded
    except InvalidOperation:
        pass
    raise ValueError(f"Invalid amount '{value}'. Use a non-negative amount with up to two decimal places.")


def parse_rows(text):
    reader = csv.reader(io.StringIO(text), strict=True)
    rows = [(reader.line_num, row) for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        raise ValueError("The CSV is empty.")

    headers = [re.sub(r"[^a-z0-9]", "", cell.lower()) for cell in rows[0][1]]
    daybook = "lineledger" in headers or (
        any(name in headers for name in DAYBOOK_FIELDS["number"])
        and any(name in headers for name in DAYBOOK_FIELDS["side"])
    )
    fields = DAYBOOK_FIELDS if daybook else ENTRY_FIELDS
    indexes = {field: headers.index(name) for field, names in fields.items()
               for name in reversed(names) if name in headers}
    required = {"date", "ledger", "type", "amount", "side"} if daybook else {"date", "ledger", "party"}
    if not required <= indexes.keys() or (not daybook and not {"debit", "credit"} & indexes.keys()):
        raise ValueError("Use an e-Samsara voucher export or a CSV with Date, Ledger, Account, and Debit or Credit.")
    return daybook, indexes, rows[1:]


def mobile_entry(values):
    date = parse_date(values["date"])
    party, ledger = values.get("party", ""), values["ledger"]
    debit = parse_amount(values.get("debit") or "0")
    credit = parse_amount(values.get("credit") or "0")
    if bool(debit) == bool(credit):
        raise ValueError("Enter one positive amount in either Debit or Credit.")
    raw_type = values.get("type", "").lower()
    kind = VOUCHER_TYPES.get(raw_type) if raw_type else ("Payment" if debit else "Receipt")
    if (kind not in ("Payment", "Receipt", "Contra")
            or (kind == "Payment" and not debit) or (kind == "Receipt" and not credit)):
        raise ValueError("The voucher type and Debit/Credit columns do not agree.")
    if not party or not ledger or ledger.casefold() == party.casefold():
        raise ValueError("Enter different ledger and account names.")
    amount = debit or credit
    ledger_side, account_side = ("Cr", "Dr") if kind == "Receipt" else ("Dr", "Cr")
    return {"date": date, "type": kind, "number": "", "party": party, "narration": values.get("narration", ""),
            "entries": [(ledger, amount, ledger_side), (party, amount, account_side)], "total": amount}


def mobile_metadata(entry_id, revision, previous):
    if not isinstance(entry_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", entry_id):
        raise ValueError("Invalid mobile entry ID.")
    if entry_id.startswith("legacy-file-") or not re.fullmatch(r"[1-9]\d{0,14}", str(revision)):
        raise ValueError("Invalid mobile entry revision.")
    previous_entry = None
    if previous:
        fields = ("date", "type", "ledger", "debit", "credit", "party", "narration")
        try:
            values = json.loads(previous)
            if not isinstance(values, list) or len(values) != len(fields) or not all(isinstance(v, str) for v in values):
                raise ValueError
            previous_entry = mobile_entry(dict(zip(fields, values)))
        except (TypeError, ValueError) as exc:
            raise ValueError("Invalid previous mobile entry details.") from exc
    return {"mobile_entry_id": entry_id, "mobile_revision": int(revision), "previous_entry": previous_entry}


def parse_vouchers(text):
    daybook, indexes, rows = parse_rows(text)
    vouchers = []
    grouped = {}
    previous_unnumbered = None
    for line, row in rows:
        values = {field: row[index].strip() for field, index in indexes.items() if index < len(row)}
        try:
            if len(values) != len(indexes):
                raise ValueError("The row has missing columns.")
            date = parse_date(values["date"])
            ledger = values["ledger"]
            party = values.get("party", "")
            narration = values.get("narration", "")
            if not ledger or (not daybook and not party):
                raise ValueError("Enter the ledger and account names.")

            if daybook:
                kind = VOUCHER_TYPES.get(values["type"].lower())
                side = SIDES.get(values["side"].lower())
                if not kind or not side:
                    raise ValueError("Enter a valid voucher type and debit or credit side.")
                number = values.get("number", "")
                stated_total = parse_amount(values["total"], desktop_export=True) if values.get("total") else None
                key = (date, kind, number, party, narration, stated_total)
                voucher = grouped.get(key) if number else previous_unnumbered
                if voucher is None or voucher["key"] != key or (
                    voucher["debit"] > 0 and voucher["debit"] == voucher["credit"]
                    and voucher["stated_total"] in (None, voucher["debit"])
                    and (not number or voucher["stated_total"] is not None)
                ):
                    voucher = {"date": date, "type": kind, "number": number, "party": party,
                               "narration": narration, "entries": [], "line": line, "stated_total": stated_total,
                               "key": key, "debit": 0, "credit": 0}
                    vouchers.append(voucher)
                    if number:
                        grouped[key] = voucher
                previous_unnumbered = voucher if not number else None
                amount = parse_amount(values["amount"], desktop_export=True)
                voucher["entries"].append((ledger, amount, side))
                voucher["debit" if side == "Dr" else "credit"] += amount
            else:
                voucher = mobile_entry(values)
                voucher.update(line=line, stated_total=None, mobile_row=True)
                if {"mobile_entry_id", "mobile_revision"} & indexes.keys():
                    voucher.update(mobile_metadata(values.get("mobile_entry_id"), values.get("mobile_revision"),
                                                   values.get("previous_entry")))
                vouchers.append(voucher)
        except ValueError as exc:
            raise ValueError(f"CSV line {line}: {exc}") from exc

    if not vouchers:
        raise ValueError("The CSV has no voucher rows.")
    for voucher in vouchers:
        debit = sum(amount for _, amount, side in voucher["entries"] if side == "Dr")
        credit = sum(amount for _, amount, side in voucher["entries"] if side == "Cr")
        if debit <= 0 or debit != credit or voucher["stated_total"] not in (None, debit):
            raise ValueError(f"CSV line {voucher['line']}: voucher debits, credits and total must balance.")
        voucher["total"] = debit
    return vouchers


def default_group(kind, side, ledger):
    if ledger.casefold() == "cash":
        return "Cash-in-hand", "Assets"
    if kind == "Contra" or kind == "Payment" and side == "Cr" or kind == "Receipt" and side == "Dr":
        return "Bank Accounts", "Assets"
    if kind == "Receipt":
        return "Indirect Incomes", "Income"
    if kind == "Payment":
        return "Indirect Expenses", "Expenses"
    return "Suspense A/c", "Liabilities"


def resolve_ledger(conn, name, kind, side):
    existing = conn.execute("SELECT id FROM ledgers WHERE name = ? COLLATE NOCASE", (name,)).fetchone()
    if existing:
        return existing[0]
    group, nature = default_group(kind, side, name)
    conn.execute("INSERT OR IGNORE INTO groups (name, nature) VALUES (?, ?)", (group, nature))
    group_id = conn.execute("SELECT id FROM groups WHERE name = ?", (group,)).fetchone()[0]
    return conn.execute("INSERT INTO ledgers (name, group_id) VALUES (?, ?)", (name, group_id)).lastrowid


def find_legacy_mobile_voucher(conn, entry, include_file_ids):
    names = {name for name, _, _ in entry["entries"]} | {entry["party"]}
    ledgers = {}
    for name in names:
        ledger = conn.execute("SELECT id FROM ledgers WHERE name = ? COLLATE NOCASE", (name,)).fetchone()
        if ledger is None:
            return None
        ledgers[name] = ledger[0]
    kind, date, party = entry["type"], entry["date"], ledgers[entry["party"]]
    total, narration = float(entry["total"]), entry["narration"]
    candidates = conn.execute("""
        SELECT * FROM vouchers WHERE date = ? AND voucher_type = ? AND party_ledger_id = ?
            AND ROUND(total_amount, 2) = ? AND COALESCE(narration, '') = ?
            AND (mobile_entry_id IS NULL OR (? AND mobile_entry_id LIKE 'legacy-file-%'))
            AND NULLIF(remote_id, '') IS NULL
    """, (date, kind, party, total, narration, include_file_ids))
    entries = [(ledgers[name], float(amount), side) for name, amount, side in entry["entries"]]
    matches = [row for row in candidates if same_voucher_content(
        conn, row, (row["voucher_number"], kind, date, party, narration, total), entries
    )]
    if len(matches) > 1:
        raise ValueError("More than one desktop voucher matches an older mobile entry. Review those vouchers first.")
    return matches[0] if matches else None


def find_mobile_voucher(conn, entry_id):
    return conn.execute("""
        SELECT * FROM vouchers WHERE mobile_entry_id = ? OR mobile_legacy_id = ?
    """, (entry_id, entry_id)).fetchone()


def mobile_revision_is_recorded(voucher, existing):
    return existing and (voucher["mobile_entry_id"] == existing["mobile_legacy_id"]
                         or voucher["mobile_revision"] <= existing["mobile_revision"])


def write_mobile_voucher(conn, voucher, party_id, entries):
    kind, date, total, narration = voucher["type"], voucher["date"], float(voucher["total"]), voucher["narration"]
    entry_id, revision = voucher["mobile_entry_id"], voucher["mobile_revision"]
    existing = find_mobile_voucher(conn, entry_id)
    if mobile_revision_is_recorded(voucher, existing):
        voucher["number"] = existing["voucher_number"]
        return "Skipped"
    if existing is None:
        previous = voucher.get("previous_entry")
        if previous or voucher.get("legacy_file"):
            existing = find_legacy_mobile_voucher(conn, previous or voucher, include_file_ids=bool(previous))

    number = next_voucher_number(conn, kind, date)
    if existing and existing["voucher_type"] == kind and existing["date"][:4] == date[:4]:
        number = existing["voucher_number"]
    voucher["number"] = number
    values = (number, kind, date, party_id, narration, total)
    if existing:
        voucher_id = existing["id"]
        alias = existing["mobile_legacy_id"]
        old_id = existing["mobile_entry_id"] or ""
        if old_id != entry_id and old_id.startswith("legacy-file-"):
            alias = old_id
        if same_voucher_content(conn, existing, values, entries):
            conn.execute("""
                UPDATE vouchers SET mobile_entry_id = ?, mobile_revision = ?, mobile_legacy_id = ?,
                    local_revision = local_revision + 1 WHERE id = ?
            """, (entry_id, revision, alias, voucher_id))
            return "Skipped"
        conn.execute("""
            UPDATE vouchers SET voucher_number = ?, voucher_type = ?, date = ?, party_ledger_id = ?,
                narration = ?, total_amount = ?, mobile_entry_id = ?, mobile_revision = ?, mobile_legacy_id = ?,
                local_revision = local_revision + 1 WHERE id = ?
        """, (*values, entry_id, revision, alias, voucher_id))
        conn.execute("DELETE FROM voucher_entries WHERE voucher_id = ?", (voucher_id,))
        status = "Updated"
    else:
        voucher_id = conn.execute("""
            INSERT INTO vouchers (voucher_number, voucher_type, date, party_ledger_id, narration, total_amount,
                                  mobile_entry_id, mobile_revision)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (*values, entry_id, revision)).lastrowid
        status = "Inserted"
    conn.executemany("""
        INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, ?)
    """, ((voucher_id, *entry) for entry in entries))
    return status


def import_voucher(conn, voucher, matched_ids):
    if voucher.get("mobile_entry_id"):
        existing = find_mobile_voucher(conn, voucher["mobile_entry_id"])
        if mobile_revision_is_recorded(voucher, existing):
            voucher["number"] = existing["voucher_number"]
            return "Skipped"
    kind, date = voucher["type"], voucher["date"]
    number, narration, total = voucher["number"], voucher["narration"], float(voucher["total"])
    entries = [(resolve_ledger(conn, name, kind, side), float(amount), side)
               for name, amount, side in voucher["entries"]]
    party = voucher["party"]
    party_id = None
    if party:
        party_side = next((side for name, _, side in voucher["entries"] if name.casefold() == party.casefold()),
                          "Dr" if kind == "Receipt" else "Cr")
        party_id = resolve_ledger(conn, party, kind, party_side)

    if voucher.get("mobile_entry_id"):
        return write_mobile_voucher(conn, voucher, party_id, entries)

    if number:
        candidates = conn.execute("""
            SELECT id, voucher_number, party_ledger_id, narration, total_amount FROM vouchers
            WHERE date = ? AND voucher_type = ? AND voucher_number = ? ORDER BY id
        """, (date, kind, number)).fetchall()
    else:
        candidates = conn.execute("""
            SELECT id, voucher_number, party_ledger_id, narration, total_amount FROM vouchers
            WHERE date = ? AND voucher_type = ? AND ROUND(total_amount, 2) = ?
                AND party_ledger_id IS ? AND COALESCE(narration, '') = ? ORDER BY id
        """, (date, kind, total, party_id, narration)).fetchall()

    for candidate in candidates:
        if candidate["id"] in matched_ids:
            continue
        if (candidate["party_ledger_id"], candidate["narration"] or "", round(candidate["total_amount"], 2)) != (
            party_id, narration, total
        ):
            continue
        old_entries = conn.execute("""
            SELECT ledger_id, amount, entry_type FROM voucher_entries WHERE voucher_id = ?
        """, (candidate["id"],))
        old_lines = sorted((row[0], round(row[1], 2), row[2]) for row in old_entries)
        if old_lines == sorted(entries):
            matched_ids.add(candidate["id"])
            voucher["number"] = candidate["voucher_number"] or ""
            return "Skipped"

    if number and candidates:
        if len(candidates) != 1 or candidates[0]["id"] in matched_ids:
            raise ValueError(f"CSV line {voucher['line']}: multiple vouchers match number {number} on {date}.")
        voucher_id = candidates[0]["id"]
        conn.execute("""
            UPDATE vouchers SET party_ledger_id = ?, narration = ?, total_amount = ?,
                local_revision = local_revision + 1 WHERE id = ?
        """, (party_id, narration, total, voucher_id))
        conn.execute("DELETE FROM voucher_entries WHERE voucher_id = ?", (voucher_id,))
        status = "Updated"
    else:
        if not number:
            number = next_voucher_number(conn, kind, date)
        voucher_id = conn.execute("""
            INSERT INTO vouchers (voucher_number, voucher_type, date, party_ledger_id, narration, total_amount)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (number, kind, date, party_id, narration, total)).lastrowid
        status = "Inserted"

    conn.executemany("""
        INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, ?)
    """, ((voucher_id, *entry) for entry in entries))
    matched_ids.add(voucher_id)
    voucher["number"] = number
    return status


def sync_csv_data(csv_source, is_content=False, file_label="uploaded_data.csv", db_path="esamsara.db"):
    if not is_content:
        path = Path(csv_source)
        file_label = path.name
        csv_source = path.read_bytes()
    try:
        text = read_text(csv_source)
        vouchers = parse_vouchers(text)
    except csv.Error as exc:
        raise ValueError(f"Invalid CSV: {exc}") from exc
    if any(voucher.get("mobile_row") and not voucher.get("mobile_entry_id") for voucher in vouchers):
        # Older mobile exports had no entry IDs. Keep recovery and replay scoped to that file.
        identity = hashlib.sha256()
        identity.update(Path(file_label).name.casefold().encode("utf-8"))
        identity.update(b"\0")
        identity.update(text.replace("\r\n", "\n").encode("utf-8"))
        file_id = identity.hexdigest()
        for voucher in vouchers:
            if voucher.get("mobile_row") and not voucher.get("mobile_entry_id"):
                voucher.update(mobile_entry_id=f"legacy-file-{file_id}-{voucher['line']}",
                               mobile_revision=1, legacy_file=True)

    snapshot = take_safety_snapshot(db_path, prefix="esamsara_pre_csv_import")
    counts = {"Inserted": 0, "Updated": 0, "Skipped": 0}
    entries = []
    type_counts = {}
    with closing(connect_database(db_path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        matched_ids = set()
        for voucher in vouchers:
            status = import_voucher(conn, voucher, matched_ids)
            counts[status] += 1
            kind = voucher["type"]
            type_counts[kind] = type_counts.get(kind, 0) + 1
            entries.append({"date": voucher["date"], "voucher_type": kind, "voucher_number": voucher["number"],
                            "party": voucher["party"] or voucher["entries"][0][0], "amount": float(voucher["total"]),
                            "status": status, "narration": voucher["narration"]})
    dates = [voucher["date"] for voucher in vouchers]
    return {"success": True, "file": file_label, "total_read": len(vouchers),
            "inserted": counts["Inserted"], "updated": counts["Updated"], "skipped_duplicates": counts["Skipped"],
            "date_range": f"{min(dates)} to {max(dates)}", "type_counts": type_counts, "entries": entries,
            "safety_backup": snapshot}

