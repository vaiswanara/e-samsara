"""Mirror masters and vouchers from live Tally 7.2 into esamsara.db."""

from calendar import monthrange
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

import tally_live
import tally_write
from db_manager import (
    connect_database,
    same_voucher_content,
    take_safety_snapshot,
    validate_group_hierarchy,
)
from sync_tally_masters import BASE_NATURE
from sync_tally_vouchers import format_tally_date
from voucher_data import balanced_total, valid_voucher_date, voucher_amount


def parse_opening_balance(raw_value):
    """Parse Tally opening balance XML value.

    In Tally 7.2 XML, negative values are Debit (Dr) and positive values are Credit (Cr).
    """
    clean = (raw_value or "").replace(",", "").strip()
    if not clean:
        return 0.0, "Dr"
    try:
        dec = Decimal(clean)
    except InvalidOperation:
        return 0.0, "Dr"
    if dec == 0:
        return 0.0, "Dr"
    if dec < 0:
        return float(abs(dec)), "Dr"
    return float(dec), "Cr"


def _resolve_group_nature(group_name, group_map):
    base_lookup = {name.casefold(): nature for name, nature in BASE_NATURE.items()}
    curr = group_name
    visited = set()
    while curr:
        key = curr.casefold()
        if key in visited:
            break
        visited.add(key)
        if key in base_lookup:
            return base_lookup[key]
        info = group_map.get(key)
        if not info:
            break
        parent = (info.get("parent") or "").strip()
        if not parent or parent.casefold() == "primary":
            if info.get("revenue") == "yes":
                return "Expenses" if info.get("deemed_positive") == "yes" else "Income"
            if info.get("revenue") == "no":
                return "Assets" if info.get("deemed_positive") == "yes" else "Liabilities"
            break
        curr = parent
    return "Expenses"


def sync_masters_data(conn, groups, ledgers):
    """Upsert Tally groups and ledgers into SQLite so local masters mirror Tally."""
    group_map = {g["name"].casefold(): g for g in groups if g.get("name")}
    existing_groups = {
        row["name"].strip().casefold(): row
        for row in conn.execute("SELECT id, name, nature, parent_id FROM groups").fetchall()
    }
    group_ids = {key: row["id"] for key, row in existing_groups.items()}

    groups_created = groups_updated = groups_unchanged = 0
    remaining = list(group_map.values())
    max_loops = len(remaining) + 5
    while remaining and max_loops > 0:
        max_loops -= 1
        progress = False
        for g in list(remaining):
            name = g["name"].strip()
            key = name.casefold()
            parent_name = (g.get("parent") or "").strip()
            if parent_name.casefold() == "primary":
                parent_name = ""
            parent_key = parent_name.casefold()
            if parent_name and parent_key not in group_ids:
                continue

            nature = _resolve_group_nature(name, group_map)
            parent_id = group_ids[parent_key] if parent_name else None
            if key in existing_groups:
                row = existing_groups[key]
                if row["nature"] != nature or row["parent_id"] != parent_id:
                    conn.execute(
                        "UPDATE groups SET nature = ?, parent_id = ?, tally_name = ?, tally_dirty = 0 WHERE id = ?",
                        (nature, parent_id, name, row["id"]),
                    )
                    groups_updated += 1
                else:
                    conn.execute(
                        "UPDATE groups SET tally_name = ?, tally_dirty = 0 WHERE id = ?",
                        (name, row["id"]),
                    )
                    groups_unchanged += 1
                group_ids[key] = row["id"]
            else:
                gid = conn.execute(
                    "INSERT INTO groups (name, nature, parent_id, tally_name, tally_dirty) VALUES (?, ?, ?, ?, 0)",
                    (name, nature, parent_id, name),
                ).lastrowid
                group_ids[key] = gid
                existing_groups[key] = {"id": gid, "name": name, "nature": nature, "parent_id": parent_id}
                groups_created += 1

            remaining.remove(g)
            progress = True
        if not progress:
            for g in remaining:
                name = g["name"].strip()
                key = name.casefold()
                nature = _resolve_group_nature(name, group_map)
                if key not in group_ids:
                    gid = conn.execute(
                        "INSERT INTO groups (name, nature, parent_id) VALUES (?, ?, NULL)",
                        (name, nature),
                    ).lastrowid
                    group_ids[key] = gid
                    groups_created += 1
                else:
                    groups_unchanged += 1
            break

    validate_group_hierarchy(conn)

    # Ensure fallback group exists for ungrouped ledgers (e.g. Profit & Loss A/c).
    def _fallback_group_id(name):
        key = name.casefold()
        if key in group_ids:
            return group_ids[key]
        gid = conn.execute(
            "INSERT INTO groups (name, nature, parent_id) VALUES (?, 'Liabilities', NULL)",
            (name,),
        ).lastrowid
        group_ids[key] = gid
        return gid

    existing_ledgers = {
        row["name"].strip().casefold(): row
        for row in conn.execute(
            "SELECT id, name, group_id, opening_balance, opening_balance_type FROM ledgers"
        ).fetchall()
    }
    ledgers_created = ledgers_updated = ledgers_unchanged = 0

    for led in ledgers:
        name = (led.get("name") or "").strip()
        if not name:
            continue
        key = name.casefold()
        parent_name = (led.get("parent") or "").strip()
        if parent_name and parent_name.casefold() in group_ids:
            target_group_id = group_ids[parent_name.casefold()]
        elif key == "profit & loss a/c":
            target_group_id = _fallback_group_id("Primary" if "primary" in group_ids else "Capital Account")
        else:
            target_group_id = (
                group_ids.get("indirect expenses")
                or _fallback_group_id("Indirect Expenses")
            )

        op_bal, op_type = parse_opening_balance(led.get("opening_balance", ""))
        if key in existing_ledgers:
            row = existing_ledgers[key]
            old_bal = float(row["opening_balance"] or 0.0)
            old_type = row["opening_balance_type"] or "Dr"
            if (
                row["group_id"] != target_group_id
                or abs(old_bal - op_bal) > 0.001
                or old_type != op_type
            ):
                conn.execute(
                    "UPDATE ledgers SET group_id = ?, opening_balance = ?, opening_balance_type = ?, tally_name = ?, tally_dirty = 0 WHERE id = ?",
                    (target_group_id, op_bal, op_type, name, row["id"]),
                )
                ledgers_updated += 1
            else:
                conn.execute(
                    "UPDATE ledgers SET tally_name = ?, tally_dirty = 0 WHERE id = ?",
                    (name, row["id"]),
                )
                ledgers_unchanged += 1
        else:
            lid = conn.execute(
                "INSERT INTO ledgers (name, group_id, opening_balance, opening_balance_type, tally_name, tally_dirty) VALUES (?, ?, ?, ?, ?, 0)",
                (name, target_group_id, op_bal, op_type, name),
            ).lastrowid
            existing_ledgers[key] = {
                "id": lid,
                "name": name,
                "group_id": target_group_id,
                "opening_balance": op_bal,
                "opening_balance_type": op_type,
            }
            ledgers_created += 1

    return {
        "groups_total": len(group_map),
        "groups_created": groups_created,
        "groups_updated": groups_updated,
        "groups_unchanged": groups_unchanged,
        "ledgers_total": len(ledgers),
        "ledgers_created": ledgers_created,
        "ledgers_updated": ledgers_updated,
        "ledgers_unchanged": ledgers_unchanged,
    }


def _iter_month_chunks(from_date, to_date):
    start = date.fromisoformat(from_date)
    end = date.fromisoformat(to_date)
    cur = start
    while cur <= end:
        last_day = monthrange(cur.year, cur.month)[1]
        chunk_end = min(date(cur.year, cur.month, last_day), end)
        yield cur.isoformat(), chunk_end.isoformat()
        cur = chunk_end + timedelta(days=1)


def _get_or_create_ledger(conn, name):
    if not name:
        return None
    row = conn.execute("SELECT id FROM ledgers WHERE lower(name) = lower(?)", (name,)).fetchone()
    if row:
        return row["id"]
    conn.execute("INSERT OR IGNORE INTO groups (name, nature) VALUES ('Indirect Expenses', 'Expenses')")
    gid = conn.execute("SELECT id FROM groups WHERE lower(name) = lower('Indirect Expenses')").fetchone()["id"]
    return conn.execute("INSERT INTO ledgers (name, group_id) VALUES (?, ?)", (name, gid)).lastrowid


def _parse_voucher_element(elem):
    number = (elem.findtext("VOUCHERNUMBER") or "").strip()
    date_str = format_tally_date(elem.findtext("DATE"))
    if not valid_voucher_date(date_str):
        raise ValueError(f"Voucher {number or '(unnumbered)'} has an invalid date: {date_str!r}")
    kind = (elem.get("VCHTYPE") or elem.findtext("VOUCHERTYPENAME") or "Journal").strip()
    guid = (elem.get("REMOTEID") or elem.findtext("GUID") or "").strip() or None
    narration = (elem.findtext("NARRATION") or "").strip()
    party = (elem.findtext("PARTYLEDGERNAME") or "").strip()
    revision = int((elem.findtext("ALTERID") or "0").strip() or "0")
    flags = {
        tag for tag in ("ISOPTIONAL", "ISCANCELLED", "ISDELETED")
        if (elem.findtext(tag) or "").strip().casefold() == "yes"
    }
    raw_lines = elem.findall(".//ALLLEDGERENTRIES.LIST") or elem.findall(".//LEDGERENTRIES.LIST")
    lines = []
    for line in raw_lines:
        name = (line.findtext("LEDGERNAME") or "").strip()
        if not name:
            continue
        raw_amount = (line.findtext("AMOUNT") or "").strip()
        if not raw_amount:
            continue
        amount = voucher_amount(Decimal(raw_amount).copy_abs())
        deemed_positive = (line.findtext("ISDEEMEDPOSITIVE") or "").strip().casefold()
        side = "Dr" if deemed_positive == "yes" or (not deemed_positive and raw_amount.startswith("-")) else "Cr"
        lines.append((name, amount, side))
    return {
        "number": number,
        "date": date_str,
        "kind": kind,
        "guid": guid,
        "narration": narration,
        "party": party,
        "revision": max(revision, 0),
        "excluded": bool(flags),
        "lines": lines,
    }


def _delete_voucher_safely(conn, voucher_id):
    ref = conn.execute("SELECT 1 FROM recurring_executions WHERE voucher_id = ? LIMIT 1", (voucher_id,)).fetchone()
    if ref:
        return False
    conn.execute("DELETE FROM vouchers WHERE id = ?", (voucher_id,))
    return True


def sync_voucher_elements(conn, elements, from_date, to_date):
    """Mirror parsed Tally voucher elements for [from_date, to_date] into SQLite.

    Tally is treated as the authoritative source: modified vouchers are updated
    even if Tally 7.2 did not bump ALTERID, and cancelled/deleted/removed Tally
    vouchers within the date range are removed from SQLite.
    """
    inserted = updated = deleted = unchanged = skipped = 0
    seen_remote_ids = set()

    for elem in elements:
        parsed = _parse_voucher_element(elem)
        guid = parsed["guid"]
        if parsed["excluded"]:
            if guid:
                row = conn.execute("SELECT id FROM vouchers WHERE remote_id = ?", (guid,)).fetchone()
                if row and _delete_voucher_safely(conn, row["id"]):
                    deleted += 1
            continue

        if not parsed["lines"]:
            skipped += 1
            continue
        try:
            total = balanced_total((amt, side) for _, amt, side in parsed["lines"])
        except ValueError:
            skipped += 1
            continue

        if guid:
            seen_remote_ids.add(guid)

        party_id = _get_or_create_ledger(conn, parsed["party"])
        entries = [(_get_or_create_ledger(conn, name), float(amt), side) for name, amt, side in parsed["lines"]]
        values = (parsed["number"], parsed["kind"], parsed["date"], party_id, parsed["narration"], total)

        existing = None
        if guid:
            existing = conn.execute("SELECT * FROM vouchers WHERE remote_id = ?", (guid,)).fetchone()
        if existing is None and parsed["number"]:
            candidates = conn.execute(
                """
                SELECT * FROM vouchers
                WHERE date = ? AND voucher_type = ? AND voucher_number = ?
                  AND (? IS NULL OR NULLIF(remote_id, '') IS NULL)
                ORDER BY id
                """,
                (parsed["date"], parsed["kind"], parsed["number"], guid),
            ).fetchall()
            if len(candidates) == 1:
                existing = candidates[0]

        if existing:
            is_same = same_voucher_content(conn, existing, values, entries)
            if is_same:
                conn.execute(
                    "UPDATE vouchers SET remote_id = COALESCE(?, remote_id), alter_id = ?, synced_revision = local_revision WHERE id = ?",
                    (guid, parsed["revision"], existing["id"]),
                )
                unchanged += 1
            else:
                conn.execute(
                    """
                    UPDATE vouchers
                    SET voucher_number = ?, voucher_type = ?, date = ?, party_ledger_id = ?,
                        narration = ?, total_amount = ?, remote_id = COALESCE(?, remote_id),
                        alter_id = ?, local_revision = local_revision + 1,
                        synced_revision = local_revision + 1
                    WHERE id = ?
                    """,
                    (*values, guid, parsed["revision"], existing["id"]),
                )
                conn.execute("DELETE FROM voucher_entries WHERE voucher_id = ?", (existing["id"],))
                conn.executemany(
                    "INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, ?)",
                    ((existing["id"], *entry) for entry in entries),
                )
                updated += 1
        else:
            voucher_id = conn.execute(
                """
                INSERT INTO vouchers
                    (voucher_number, voucher_type, date, party_ledger_id, narration, total_amount, remote_id, alter_id, synced_revision)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (*values, guid, parsed["revision"]),
            ).lastrowid
            conn.executemany(
                "INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, ?)",
                ((voucher_id, *entry) for entry in entries),
            )
            inserted += 1

    # Remove Tally-originated vouchers in [from_date, to_date] that no longer exist in Tally.
    local_tally_rows = conn.execute(
        """
        SELECT id, remote_id FROM vouchers
        WHERE date BETWEEN ? AND ? AND NULLIF(remote_id, '') IS NOT NULL
        """,
        (from_date, to_date),
    ).fetchall()
    for row in local_tally_rows:
        if row["remote_id"] not in seen_remote_ids:
            if _delete_voucher_safely(conn, row["id"]):
                deleted += 1

    return {
        "from_date": from_date,
        "to_date": to_date,
        "vouchers_inserted": inserted,
        "vouchers_updated": updated,
        "vouchers_deleted": deleted,
        "vouchers_unchanged": unchanged,
        "vouchers_skipped": skipped,
        "vouchers_total": inserted + updated + unchanged,
    }


def sync_from_tally(
    db_path,
    port,
    company,
    from_date=None,
    to_date=None,
    *,
    do_masters=True,
    do_vouchers=True,
):
    """Fetch live Tally 7.2 data and mirror it atomically into SQLite."""
    port = tally_live.tally_port(port)
    if not isinstance(company, str) or not company.strip():
        raise ValueError("Select a Tally company.")
    company = company.strip()

    if do_vouchers:
        if not (valid_voucher_date(from_date) and valid_voucher_date(to_date)):
            raise ValueError("Choose valid From and To dates.")
        if from_date > to_date:
            raise ValueError("From date must be on or before To date.")

    # Pull all data from Tally before opening the SQLite write transaction.
    chart = None
    if do_masters:
        chart = tally_live.live_chart(port, company, group_details=True, opening_balance=True)

    elements = []
    if do_vouchers:
        for chunk_start, chunk_end in _iter_month_chunks(from_date, to_date):
            elements.extend(tally_live.read_voucher_register(port, company, chunk_start, chunk_end))

    snapshot = take_safety_snapshot(db_path, prefix="esamsara_pre_tally_sync")

    with closing(connect_database(db_path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        result = {
            "success": True,
            "company": company,
            "safety_backup": snapshot,
        }
        if do_masters:
            result["masters"] = sync_masters_data(conn, chart["groups"], chart["ledgers"])
        if do_vouchers:
            result["vouchers"] = sync_voucher_elements(conn, elements, from_date, to_date)
        result["pending_after"] = pending_push_counts(conn)
    return result


def pending_push_counts(conn):
    """Return counts of local groups, ledgers, and vouchers not yet pushed to Tally."""
    groups = conn.execute(
        "SELECT COUNT(*) FROM groups WHERE tally_name IS NULL OR tally_dirty = 1"
    ).fetchone()[0]
    ledgers = conn.execute(
        "SELECT COUNT(*) FROM ledgers WHERE tally_name IS NULL OR tally_dirty = 1"
    ).fetchone()[0]
    vouchers = conn.execute(
        "SELECT COUNT(*) FROM vouchers WHERE NULLIF(remote_id, '') IS NULL OR local_revision > synced_revision"
    ).fetchone()[0]
    return {"groups": groups, "ledgers": ledgers, "vouchers": vouchers, "total": groups + ledgers + vouchers}


def push_pending_to_tally(db_path, port, company):
    """Push all locally created or modified Groups, Ledgers, and Vouchers to Tally 7.2."""
    port = tally_live.tally_port(port)
    if not isinstance(company, str) or not company.strip():
        raise ValueError("Select a Tally company.")
    company = company.strip()

    # Check live Tally connectivity and snapshot existing master names.
    chart = tally_live.live_chart(port, company)
    tally_groups = {row["name"].casefold(): row["name"] for row in chart["groups"]}
    tally_ledgers = {row["name"].casefold(): row["name"] for row in chart["ledgers"]}

    groups_pushed = ledgers_pushed = vouchers_pushed = 0
    errors = []
    items = []

    with closing(connect_database(db_path)) as conn:
        # 1. Groups (ordered so parents go before children)
        group_rows = conn.execute(
            """
            SELECT g.id, g.name, g.parent_id, g.tally_name, g.tally_dirty, p.name AS parent_name
            FROM groups g
            LEFT JOIN groups p ON p.id = g.parent_id
            ORDER BY g.id
            """
        ).fetchall()
        pending_groups = [r for r in group_rows if r["tally_name"] is None or r["tally_dirty"] == 1]
        remaining = list(pending_groups)
        resolved_keys = set(tally_groups.keys())
        max_loops = len(remaining) + 5
        while remaining and max_loops > 0:
            max_loops -= 1
            progressed = False
            for r in list(remaining):
                parent_name = (r["parent_name"] or "Primary").strip()
                if parent_name.casefold() != "primary" and parent_name.casefold() not in resolved_keys:
                    continue
                try:
                    tname = (r["tally_name"] or "").strip()
                    if tname and tname.casefold() in tally_groups:
                        tally_write.alter_group(port, company, tally_groups[tname.casefold()], new_name=r["name"], parent=parent_name, check_exists=False)
                        tally_groups.pop(tname.casefold(), None)
                    elif r["name"].casefold() in tally_groups:
                        tally_write.alter_group(port, company, tally_groups[r["name"].casefold()], new_name=r["name"], parent=parent_name, check_exists=False)
                    else:
                        tally_write.create_group(port, company, r["name"], parent_name, check_exists=False)
                    tally_groups[r["name"].casefold()] = r["name"]
                    resolved_keys.add(r["name"].casefold())
                    with conn:
                        conn.execute("UPDATE groups SET tally_name = ?, tally_dirty = 0 WHERE id = ?", (r["name"], r["id"]))
                    groups_pushed += 1
                    items.append({"kind": "Group", "action": "Alter" if (tname and tname.casefold() in tally_groups) or r["name"].casefold() in tally_groups else "Create", "label": r["name"], "status": "ok"})
                    progressed = True
                except (ValueError, tally_live.TallyConnectionError) as exc:
                    errors.append(f"Group '{r['name']}': {exc}")
                    items.append({"kind": "Group", "action": "Push", "label": r["name"], "status": "error", "error": str(exc)})
                remaining.remove(r)
            if not progressed:
                for r in remaining:
                    errors.append(f"Group '{r['name']}': parent group '{r['parent_name']}' is missing in Tally.")
                break

        # 2. Ledgers
        ledger_rows = conn.execute(
            """
            SELECT l.id, l.name, l.opening_balance, l.opening_balance_type,
                   l.tally_name, l.tally_dirty, g.name AS group_name
            FROM ledgers l
            JOIN groups g ON g.id = l.group_id
            WHERE l.tally_name IS NULL OR l.tally_dirty = 1
            ORDER BY l.id
            """
        ).fetchall()
        for r in ledger_rows:
            try:
                tname = (r["tally_name"] or "").strip()
                op_bal = r["opening_balance"] or 0.0
                op_type = r["opening_balance_type"] or "Dr"
                if tname and tname.casefold() in tally_ledgers:
                    tally_write.alter_ledger(
                        port, company, tally_ledgers[tname.casefold()],
                        new_name=r["name"], parent=r["group_name"],
                        opening_balance=op_bal, opening_balance_type=op_type,
                        check_exists=False,
                    )
                    tally_ledgers.pop(tname.casefold(), None)
                elif r["name"].casefold() in tally_ledgers:
                    tally_write.alter_ledger(
                        port, company, tally_ledgers[r["name"].casefold()],
                        new_name=r["name"], parent=r["group_name"],
                        opening_balance=op_bal, opening_balance_type=op_type,
                        check_exists=False,
                    )
                else:
                    tally_write.create_ledger(port, company, r["name"], r["group_name"], op_bal, op_type, check_exists=False)
                tally_ledgers[r["name"].casefold()] = r["name"]
                with conn:
                    conn.execute("UPDATE ledgers SET tally_name = ?, tally_dirty = 0 WHERE id = ?", (r["name"], r["id"]))
                ledgers_pushed += 1
                items.append({"kind": "Ledger", "action": "Alter" if tname else "Create", "label": r["name"], "status": "ok"})
            except (ValueError, tally_live.TallyConnectionError) as exc:
                errors.append(f"Ledger '{r['name']}': {exc}")
                items.append({"kind": "Ledger", "action": "Push", "label": r["name"], "status": "error", "error": str(exc)})

        # 3. Vouchers
        voucher_rows = conn.execute(
            """
            SELECT v.*, p.name AS party_name
            FROM vouchers v
            LEFT JOIN ledgers p ON p.id = v.party_ledger_id
            WHERE NULLIF(v.remote_id, '') IS NULL OR v.local_revision > v.synced_revision
            ORDER BY v.date, v.id
            """
        ).fetchall()
        for v in voucher_rows:
            erows = conn.execute(
                """
                SELECT l.name AS ledger_name, e.amount, e.entry_type
                FROM voucher_entries e
                JOIN ledgers l ON l.id = e.ledger_id
                WHERE e.voucher_id = ?
                ORDER BY e.id
                """,
                (v["id"],),
            ).fetchall()
            remote_id = (v["remote_id"] or "").strip()
            action = "Alter" if remote_id else "Create"
            target_remote_id = remote_id or f"esamsara-{v['local_id'] or v['id']}"
            payload = {
                "date": v["date"],
                "voucher_type": v["voucher_type"],
                "voucher_number": v["voucher_number"] or "",
                "narration": v["narration"] or "",
                "party_ledger": v["party_name"] or "",
                "remote_id": target_remote_id,
                "entries": [dict(e) for e in erows],
            }
            try:
                tally_write.push_voucher(port, company, payload, action=action)
                with conn:
                    conn.execute(
                        "UPDATE vouchers SET remote_id = ?, synced_revision = local_revision WHERE id = ?",
                        (target_remote_id, v["id"]),
                    )
                vouchers_pushed += 1
                items.append({
                    "kind": "Voucher",
                    "action": action,
                    "label": f"{v['date']} {v['voucher_type']} #{v['voucher_number'] or v['id']} ₹{v['total_amount']:.2f}",
                    "status": "ok",
                })
            except (ValueError, tally_live.TallyConnectionError) as exc:
                errors.append(f"Voucher {v['date']} {v['voucher_type']} #{v['voucher_number'] or v['id']}: {exc}")
                items.append({
                    "kind": "Voucher",
                    "action": action,
                    "label": f"{v['date']} {v['voucher_type']} #{v['voucher_number'] or v['id']} ₹{v['total_amount']:.2f}",
                    "status": "error",
                    "error": str(exc),
                })

        pending_after = pending_push_counts(conn)

    return {
        "success": len(errors) == 0,
        "company": company,
        "groups_pushed": groups_pushed,
        "ledgers_pushed": ledgers_pushed,
        "vouchers_pushed": vouchers_pushed,
        "errors": errors,
        "items": items,
        "pending_after": pending_after,
    }


def compare_with_tally(db_path, port, company, from_date, to_date):
    """Compare local SQLite DB against live Tally 7.2/9 for masters and vouchers in [from_date, to_date]."""
    port = tally_live.tally_port(port)
    if not isinstance(company, str) or not company.strip():
        raise ValueError("Select a Tally company.")
    company = company.strip()
    if not (valid_voucher_date(from_date) and valid_voucher_date(to_date)) or from_date > to_date:
        raise ValueError("Choose a valid From and To date period.")

    chart = tally_live.live_chart(port, company, group_details=True, opening_balance=True)
    tally_groups = {g["name"].casefold(): g["name"] for g in chart["groups"]}
    tally_ledgers = {l["name"].casefold(): l["name"] for l in chart["ledgers"]}

    raw_elements = []
    for chunk_start, chunk_end in _iter_month_chunks(from_date, to_date):
        raw_elements.extend(tally_live.read_voucher_register(port, company, chunk_start, chunk_end))

    tally_vouchers = {}
    for elem in raw_elements:
        parsed = _parse_voucher_element(elem)
        if parsed["excluded"] or not parsed["lines"]:
            continue
        try:
            total = balanced_total((amt, side) for _, amt, side in parsed["lines"])
        except ValueError:
            continue
        key = parsed["guid"] or f"{parsed['date']}|{parsed['kind']}|{parsed['number']}|{total:.2f}"
        tally_vouchers[key] = {
            "id": key,
            "date": parsed["date"],
            "type": parsed["kind"],
            "number": parsed["number"],
            "amount": float(total),
            "narration": parsed["narration"],
        }

    with closing(connect_database(db_path)) as conn:
        local_groups = {r["name"].casefold(): r["name"] for r in conn.execute("SELECT name FROM groups").fetchall()}
        local_ledgers = {r["name"].casefold(): r["name"] for r in conn.execute("SELECT name FROM ledgers").fetchall()}
        local_vrows = conn.execute(
            "SELECT id, remote_id, date, voucher_type, voucher_number, total_amount, narration FROM vouchers WHERE date BETWEEN ? AND ?",
            (from_date, to_date),
        ).fetchall()

    local_vouchers = {}
    for r in local_vrows:
        rid = (r["remote_id"] or "").strip()
        key = rid or f"local-{r['id']}"
        local_vouchers[key] = {
            "id": key,
            "date": r["date"],
            "type": r["voucher_type"],
            "number": r["voucher_number"] or "",
            "amount": float(r["total_amount"] or 0),
            "narration": (r["narration"] or "").strip(),
        }

    local_only_groups = sorted(local_groups[k] for k in local_groups.keys() - tally_groups.keys())
    tally_only_groups = sorted(tally_groups[k] for k in tally_groups.keys() - local_groups.keys())
    local_only_ledgers = sorted(local_ledgers[k] for k in local_ledgers.keys() - tally_ledgers.keys())
    tally_only_ledgers = sorted(tally_ledgers[k] for k in tally_ledgers.keys() - local_ledgers.keys())

    local_only_vouchers = [local_vouchers[k] for k in local_vouchers.keys() - tally_vouchers.keys()]
    tally_only_vouchers = [tally_vouchers[k] for k in tally_vouchers.keys() - local_vouchers.keys()]
    modified_vouchers = []
    for k in local_vouchers.keys() & tally_vouchers.keys():
        lv, tv = local_vouchers[k], tally_vouchers[k]
        if (
            lv["date"] != tv["date"]
            or lv["type"] != tv["type"]
            or abs(lv["amount"] - tv["amount"]) > 0.009
            or lv["narration"] != tv["narration"]
            or lv["number"] != tv["number"]
        ):
            modified_vouchers.append({"id": k, "local": lv, "tally": tv})

    local_only_vouchers.sort(key=lambda v: (v["date"], v["type"], v["number"]))
    tally_only_vouchers.sort(key=lambda v: (v["date"], v["type"], v["number"]))
    modified_vouchers.sort(key=lambda x: (x["local"]["date"], x["local"]["type"]))

    in_sync = not any([
        local_only_groups, tally_only_groups,
        local_only_ledgers, tally_only_ledgers,
        local_only_vouchers, tally_only_vouchers,
        modified_vouchers,
    ])
    return {
        "company": company,
        "from_date": from_date,
        "to_date": to_date,
        "in_sync": in_sync,
        "counts": {
            "local_groups": len(local_groups),
            "tally_groups": len(tally_groups),
            "local_ledgers": len(local_ledgers),
            "tally_ledgers": len(tally_ledgers),
            "local_vouchers": len(local_vouchers),
            "tally_vouchers": len(tally_vouchers),
        },
        "local_only_groups": local_only_groups,
        "tally_only_groups": tally_only_groups,
        "local_only_ledgers": local_only_ledgers,
        "tally_only_ledgers": tally_only_ledgers,
        "local_only_vouchers": local_only_vouchers,
        "tally_only_vouchers": tally_only_vouchers,
        "modified_vouchers": modified_vouchers,
    }
