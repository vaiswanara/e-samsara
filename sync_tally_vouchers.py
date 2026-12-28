"""Import balanced Tally vouchers without replacing newer revisions."""

import io
import os
import xml.etree.ElementTree as ET
from contextlib import closing
from decimal import Decimal, InvalidOperation
from pathlib import Path

from db_manager import connect_database, initialize_database, same_voucher_content, take_safety_snapshot
from voucher_data import balanced_total, valid_voucher_date, voucher_amount


DB_PATH = "esamsara.db"


def format_tally_date(value):
    clean = (value or "").strip()
    if len(clean) == 8 and clean.isdigit():
        return f"{clean[:4]}-{clean[4:6]}-{clean[6:]}"
    return clean


def get_or_create_ledger_safe(conn, name, default_group="Indirect Expenses"):
    if not name:
        return None
    row = conn.execute("SELECT id FROM ledgers WHERE lower(name) = lower(?)", (name,)).fetchone()
    if row:
        return row[0]
    conn.execute("INSERT OR IGNORE INTO groups (name, nature) VALUES (?, 'Expenses')", (default_group,))
    group_id = conn.execute("SELECT id FROM groups WHERE name = ?", (default_group,)).fetchone()[0]
    return conn.execute("INSERT INTO ledgers (name, group_id) VALUES (?, ?)", (name, group_id)).lastrowid


def import_tally_voucher(conn, elem):
    number = (elem.findtext("VOUCHERNUMBER") or "").strip()
    date_str = format_tally_date(elem.findtext("DATE"))
    label = f"Tally voucher {number or '(unnumbered)'} on {date_str or '(missing date)'}"
    if not valid_voucher_date(date_str):
        raise ValueError(f"{label}: enter a valid date.")
    kind = (elem.get("VCHTYPE") or elem.findtext("VOUCHERTYPENAME") or "Journal").strip()
    guid = (elem.get("REMOTEID") or elem.findtext("GUID") or "").strip() or None
    narration = (elem.findtext("NARRATION") or "").strip()
    party = (elem.findtext("PARTYLEDGERNAME") or "").strip()
    try:
        revision = int((elem.findtext("ALTERID") or "0").strip() or "0")
        if revision < 0:
            raise ValueError("Alteration ID must be non-negative.")
        raw_lines = elem.findall(".//ALLLEDGERENTRIES.LIST") or elem.findall(".//LEDGERENTRIES.LIST")
        lines = []
        for line in raw_lines:
            name = (line.findtext("LEDGERNAME") or "").strip()
            if not name:
                raise ValueError("A voucher entry is missing its ledger name.")
            raw_amount = (line.findtext("AMOUNT") or "").strip()
            amount = voucher_amount(Decimal(raw_amount).copy_abs())
            deemed_positive = (line.findtext("ISDEEMEDPOSITIVE") or "").strip().lower()
            side = "Dr" if deemed_positive == "yes" or (not deemed_positive and raw_amount.startswith("-")) else "Cr"
            lines.append((name, amount, side))
        total = balanced_total((amount, side) for _, amount, side in lines)
    except InvalidOperation as exc:
        raise ValueError(f"{label}: invalid voucher amount.") from exc
    except ValueError as exc:
        raise ValueError(f"{label}: {exc}") from exc

    result = {"date": date_str, "voucher_type": kind, "voucher_number": number,
              "party": party or lines[0][0], "amount": total, "narration": narration}
    conn.execute("SAVEPOINT tally_voucher")
    party_id = get_or_create_ledger_safe(conn, party)
    entries = [(get_or_create_ledger_safe(conn, name), float(amount), side) for name, amount, side in lines]
    values = (number, kind, date_str, party_id, narration, total)
    existing = None
    if guid:
        existing = conn.execute("SELECT * FROM vouchers WHERE remote_id = ?", (guid,)).fetchone()
        if existing is None and guid.startswith("esamsara-"):
            existing = conn.execute("""
                SELECT * FROM vouchers WHERE local_id = ? AND NULLIF(remote_id, '') IS NULL
            """, (guid.removeprefix("esamsara-"),)).fetchone()

    if existing is None and number:
        candidates = conn.execute("""
            SELECT * FROM vouchers WHERE date = ? AND voucher_type = ? AND voucher_number = ?
              AND (? IS NULL OR NULLIF(remote_id, '') IS NULL) ORDER BY id
        """, (date_str, kind, number, guid)).fetchall()
        exact = [row for row in candidates if same_voucher_content(conn, row, values, entries)]
        if len(exact) == 1:
            existing = exact[0]
        elif not guid and len(candidates) == 1 and not candidates[0]["remote_id"]:
            existing = candidates[0]
        elif not guid and candidates:
            conn.execute("ROLLBACK TO tally_voucher")
            conn.execute("RELEASE tally_voucher")
            return {**result, "status": "Skipped", "reason": "Ambiguous voucher number without a Tally ID."}

    if existing:
        previous_revision = existing["alter_id"] or 0
        unchanged = same_voucher_content(conn, existing, values, entries)
        if revision < previous_revision or (revision == previous_revision and not unchanged):
            conn.execute("ROLLBACK TO tally_voucher")
            conn.execute("RELEASE tally_voucher")
            return {**result, "status": "Skipped", "reason": "Kept the existing voucher revision."}
        if unchanged:
            if (guid and not existing["remote_id"]) or revision > previous_revision:
                conn.execute("""
                    UPDATE vouchers SET remote_id = COALESCE(?, remote_id), alter_id = ? WHERE id = ?
                """, (guid, revision, existing["id"]))
            conn.execute("RELEASE tally_voucher")
            return {**result, "status": "Skipped"}

        voucher_id = existing["id"]
        conn.execute("""
            UPDATE vouchers SET voucher_number = ?, voucher_type = ?, date = ?, party_ledger_id = ?,
                narration = ?, total_amount = ?, remote_id = COALESCE(?, remote_id),
                alter_id = ?, local_revision = local_revision + 1
            WHERE id = ?
        """, (*values, guid, revision, voucher_id))
        conn.execute("DELETE FROM voucher_entries WHERE voucher_id = ?", (voucher_id,))
        status = "Updated"
    else:
        voucher_id = conn.execute("""
            INSERT INTO vouchers
                (voucher_number, voucher_type, date, party_ledger_id, narration, total_amount, remote_id, alter_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (*values, guid, revision)).lastrowid
        status = "Inserted"

    conn.executemany("""
        INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, ?)
    """, ((voucher_id, *entry) for entry in entries))
    conn.execute("RELEASE tally_voucher")
    return {**result, "status": status}


def sync_xml_data(xml_source, is_content=False, file_label="uploaded_data.xml", db_path=DB_PATH):
    if is_content:
        stream = io.StringIO(xml_source) if isinstance(xml_source, str) else io.BytesIO(xml_source)
    else:
        stream = open(xml_source, "rb")
        file_label = os.path.basename(xml_source)

    counts = {"Inserted": 0, "Updated": 0, "Skipped": 0}
    type_counts = {}
    results = []
    with stream:
        snapshot = take_safety_snapshot(db_path, prefix="esamsara_pre_xml_import")
        with closing(connect_database(db_path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            for _, elem in ET.iterparse(stream, events=("end",)):
                if elem.tag != "VOUCHER":
                    continue
                if any((elem.findtext(tag) or "").strip().lower() == "yes" for tag in ("ISCANCELLED", "ISDELETED")):
                    elem.clear()
                    continue
                result = import_tally_voucher(conn, elem)
                counts[result["status"]] += 1
                kind = result["voucher_type"]
                type_counts[kind] = type_counts.get(kind, 0) + 1
                results.append(result)
                elem.clear()

    dates = [row["date"] for row in results]
    return {"success": True, "file": file_label, "total_read": len(results),
            "inserted": counts["Inserted"], "updated": counts["Updated"], "skipped_duplicates": counts["Skipped"],
            "date_range": f"{min(dates)} to {max(dates)}" if dates else "--", "type_counts": type_counts,
            "entries": results, "safety_backup": snapshot}


def sync_xml_file(xml_path, db_path=DB_PATH):
    return sync_xml_data(xml_path, is_content=False, db_path=db_path)


if __name__ == "__main__":
    import sys

    target_file = sys.argv[1] if len(sys.argv) > 1 else "2026.xml"
    if not Path(target_file).is_file():
        sys.exit(f"XML file not found: {target_file}")
    initialize_database(DB_PATH)
    res = sync_xml_file(target_file)
    print(f"\n--- Sync Summary for {res['file']} ---")
    print(f"Total Vouchers in XML: {res['total_read']}")
    print(f"Newly Inserted:        {res['inserted']}")
    print(f"Modified / Updated:    {res['updated']}")
    print(f"Duplicates Skipped:    {res['skipped_duplicates']}")
    print(f"Date Range:            {res['date_range']}")

