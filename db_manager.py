
import os
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path


SCHEMA = Path(__file__).with_name("schema.sql")
CORE_TABLES = ("groups", "ledgers", "vouchers", "voucher_entries")
LEGACY_COLUMNS = {
    "groups": {
        "tally_name": "TEXT",
        "tally_dirty": "INTEGER NOT NULL DEFAULT 0",
    },
    "ledgers": {
        "tally_name": "TEXT",
        "tally_dirty": "INTEGER NOT NULL DEFAULT 0",
    },
    "vouchers": {
        "alter_id": "INTEGER DEFAULT 0",
        "created_at": "DATETIME",
        "local_id": "TEXT",
        "local_revision": "INTEGER NOT NULL DEFAULT 0",
        "synced_revision": "INTEGER NOT NULL DEFAULT -1",
        "mobile_entry_id": "TEXT",
        "mobile_legacy_id": "TEXT",
        "mobile_revision": "INTEGER NOT NULL DEFAULT 0",
    },
    "recurring_rules": {
        "flow_type": "TEXT DEFAULT 'OUTFLOW'",
        "due_date": "TEXT",
        "completed_date": "TEXT",
        "voucher_id": "INTEGER",
    },
}
DEFAULT_GROUPS = [
    ("Current Assets", "Assets", None),
    ("Cash-in-hand", "Assets", "Current Assets"),
    ("Bank Accounts", "Assets", "Current Assets"),
    ("Investments", "Assets", None),
    ("Deposits (Asset)", "Assets", "Current Assets"),
    ("Current Liabilities", "Liabilities", None),
    ("Capital Account", "Liabilities", None),
    ("Indirect Incomes", "Income", None),
    ("Direct Incomes", "Income", None),
    ("Indirect Expenses", "Expenses", None),
    ("Direct Expenses", "Expenses", None),
]


def connect_database(path):
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def table_columns(conn, table):
    return {row[1] for row in conn.execute("PRAGMA table_info(" + table + ")")}


def assign_legacy_voucher_ids(conn, include_undated=True):
    conn.execute("""
        UPDATE vouchers SET local_id = 'legacy-' || CASE
            WHEN created_at IS NULL OR created_at = '' THEN lower(hex(randomblob(16)))
            ELSE lower(hex(created_at)) || '-' || id END
        WHERE local_id IS NULL AND (? OR COALESCE(created_at, '') <> '')
    """, (include_undated,))


def initialize_schema(conn, seed_defaults=False, assign_voucher_ids=False):
    with conn:
        conn.executescript("BEGIN IMMEDIATE;\n" + SCHEMA.read_text(encoding="utf-8"))
        for table, additions in LEGACY_COLUMNS.items():
            existing = table_columns(conn, table)
            for column, declaration in additions.items():
                if column not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_vouchers_local_id ON vouchers(local_id)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_vouchers_mobile_id ON vouchers(mobile_entry_id)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_vouchers_mobile_legacy_id ON vouchers(mobile_legacy_id)")
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS assign_voucher_id AFTER INSERT ON vouchers
            WHEN new.local_id IS NULL
            BEGIN
                UPDATE vouchers SET local_id = lower(hex(randomblob(16))) WHERE id = new.id;
            END
        """)
        if assign_voucher_ids:
            assign_legacy_voucher_ids(conn)
        conn.execute("""
            INSERT OR IGNORE INTO recurring_executions
                (rule_id, execution_date, voucher_id)
            SELECT r.id, COALESCE(NULLIF(r.completed_date, ''), v.date), v.id
            FROM recurring_rules r
            JOIN vouchers v ON v.id = r.voucher_id
            WHERE NOT EXISTS (
                SELECT 1 FROM recurring_executions e WHERE e.rule_id = r.id AND e.voucher_id = v.id
            )
        """)
        if seed_defaults:
            group_ids = {}
            for name, nature, parent in DEFAULT_GROUPS:
                group_ids[name] = conn.execute(
                    "INSERT INTO groups (name, nature, parent_id) VALUES (?, ?, ?)",
                    (name, nature, group_ids.get(parent)),
                ).lastrowid
            conn.execute("INSERT INTO ledgers (name, group_id) VALUES ('Cash', ?)",
                         (group_ids["Cash-in-hand"],))


def initialize_database(path):
    with closing(connect_database(path)) as conn:
        fresh = not any(table_columns(conn, table) for table in CORE_TABLES)
        initialize_schema(conn, seed_defaults=fresh, assign_voucher_ids=True)


def take_safety_snapshot(active_db_path, prefix="esamsara_pre_restore_safety"):
    folder = Path(active_db_path).resolve().parent / "backups"
    folder.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    snapshot = folder / f"{prefix}_{stamp}.db"
    with closing(connect_database(active_db_path)) as source, closing(sqlite3.connect(snapshot)) as target:
        source.backup(target)
    return os.path.relpath(snapshot, folder.parent)


def validate_backup(conn):
    with closing(sqlite3.connect(":memory:")) as expected:
        initialize_schema(expected)
        expected_tables = [row[0] for row in expected.execute(
            "SELECT name FROM sqlite_schema WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )]
        for table in expected_tables:
            missing = table_columns(expected, table) - table_columns(conn, table)
            if missing:
                raise ValueError(f"Backup is missing required {table} columns: {', '.join(sorted(missing))}.")
    if conn.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Backup contains broken database references.")
    validate_group_hierarchy(conn)


def validate_group_hierarchy(conn):
    parents = dict(conn.execute("SELECT id, parent_id FROM groups"))
    checked = set()
    for group in parents:
        seen = set()
        while group in parents and group not in checked:
            if group in seen:
                raise ValueError("A group cannot be its own ancestor.")
            seen.add(group)
            group = parents[group]
        checked.update(seen)


@contextmanager
def open_uploaded_backup(raw_bytes):
    if not raw_bytes.startswith(b"SQLite format 3\x00"):
        raise ValueError("Selected file is not a valid SQLite database (.db).")
    with tempfile.TemporaryDirectory(prefix="esamsara_restore_") as folder:
        path = Path(folder) / "backup.db"
        path.write_bytes(raw_bytes)
        try:
            with closing(connect_database(path)) as conn:
                if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise ValueError("Uploaded database did not pass SQLite's integrity check.")
                for table in CORE_TABLES:
                    exists = conn.execute(
                        "SELECT 1 FROM sqlite_schema WHERE name = ? AND type = 'table'", (table,)
                    ).fetchone()
                    if not exists:
                        raise ValueError(f"Selected file is not an e-Samsara backup. Missing table: {table}.")
                initialize_schema(conn)
                validate_backup(conn)
                with conn:
                    assign_legacy_voucher_ids(conn, include_undated=False)
            # Database errors raised by the caller concern the active database.
        except sqlite3.DatabaseError as exc:
            raise ValueError(f"Could not read the e-Samsara backup: {exc}") from exc
        with closing(connect_database(path)) as conn:
            yield conn


def restore_database_replace(raw_bytes, active_db_path):
    with open_uploaded_backup(raw_bytes) as source:
        with source:
            assign_legacy_voucher_ids(source)
        voucher_count = source.execute("SELECT count(*) FROM vouchers").fetchone()[0]
        ledger_count = source.execute("SELECT count(*) FROM ledgers").fetchone()[0]
        safety = take_safety_snapshot(active_db_path, prefix="esamsara_pre_replace_safety")
        with closing(connect_database(active_db_path)) as dest:
            source.backup(dest)
    return {
        "success": True,
        "mode": "replace",
        "safety_backup": safety,
        "vouchers_count": voucher_count,
        "ledgers_count": ledger_count,
        "message": f"Database restored with {voucher_count} vouchers and {ledger_count} ledgers. "
                   f"Safety snapshot saved at {safety}.",
    }


def merge_groups(source, dest):
    ids = {}
    inserted = []
    for group in source.execute("SELECT id, name, nature, parent_id FROM groups"):
        existing = dest.execute("SELECT id FROM groups WHERE name = ?", (group["name"],)).fetchone()
        if existing:
            ids[group["id"]] = existing[0]
        else:
            ids[group["id"]] = dest.execute("INSERT INTO groups (name, nature) VALUES (?, ?)",
                                           (group["name"], group["nature"])).lastrowid
            inserted.append(group)
    for group in inserted:
        if group["parent_id"] is not None:
            dest.execute("UPDATE groups SET parent_id = ? WHERE id = ?",
                         (ids[group["parent_id"]], ids[group["id"]]))
    return ids, len(inserted)


def merge_ledgers(source, dest, group_ids):
    ids = {}
    inserted = 0
    for ledger in source.execute("SELECT id, name, group_id, opening_balance, opening_balance_type FROM ledgers"):
        existing = dest.execute("SELECT id FROM ledgers WHERE name = ?", (ledger["name"],)).fetchone()
        if existing:
            ids[ledger["id"]] = existing[0]
        else:
            ids[ledger["id"]] = dest.execute("""
                INSERT INTO ledgers (name, group_id, opening_balance, opening_balance_type) VALUES (?, ?, ?, ?)
            """, (ledger["name"], group_ids[ledger["group_id"]], ledger["opening_balance"],
                  ledger["opening_balance_type"])).lastrowid
            inserted += 1
    return ids, inserted


def same_voucher_content(conn, row, values, entries):
    if (row["voucher_number"], row["voucher_type"], row["date"], row["party_ledger_id"],
        row["narration"] or "", round(row["total_amount"], 2)) != (
        *values[:4], values[4] or "", round(values[5], 2)
    ):
        return False
    lines = conn.execute("""
        SELECT ledger_id, amount, entry_type FROM voucher_entries WHERE voucher_id = ?
    """, (row["id"],))
    return sorted((lid, round(amt, 2), side) for lid, amt, side in lines) == sorted(
        (lid, round(amt, 2), side) for lid, amt, side in entries
    )


def match_backup_voucher(dest, voucher, values, entries):
    matches = dest.execute("""
        SELECT * FROM vouchers WHERE local_id = ? OR remote_id = ?
            OR mobile_entry_id IN (?, ?) OR mobile_legacy_id IN (?, ?)
    """, (voucher["local_id"], voucher["remote_id"] or None,
          voucher["mobile_entry_id"], voucher["mobile_legacy_id"],
          voucher["mobile_entry_id"], voucher["mobile_legacy_id"])).fetchall()
    if len(matches) > 1:
        raise ValueError(f"Backup voucher {voucher['voucher_number']} has conflicting source identifiers.")
    if matches:
        return matches[0], True
    if not voucher["voucher_number"]:
        return None, False
    # Older backups have no stable record ID. Compare content before using a display number.
    candidates = dest.execute("""
        SELECT * FROM vouchers WHERE date = ? AND voucher_type = ? AND voucher_number = ?
          AND (? IS NULL OR NULLIF(remote_id, '') IS NULL)
          AND (? IS NULL OR mobile_entry_id IS NULL)
          AND (? IS NULL OR local_id IS NULL OR (? LIKE 'legacy-%' AND local_id LIKE 'legacy-%'))
        ORDER BY id
    """, (voucher["date"], voucher["voucher_type"], voucher["voucher_number"],
          voucher["remote_id"] or None, voucher["mobile_entry_id"],
          voucher["local_id"], voucher["local_id"])).fetchall()
    matches = [row for row in candidates if same_voucher_content(dest, row, values, entries)]
    if len(matches) == 1:
        return matches[0], False
    if len(candidates) > 1:
        raise ValueError(f"Backup voucher {voucher['voucher_number']} on {voucher['date']} has ambiguous legacy matches.")
    return (candidates[0] if candidates else None), False


def merge_vouchers(source, dest, ledger_ids, stats):
    ids = {}
    for voucher in source.execute("SELECT * FROM vouchers ORDER BY date, id"):
        entries = [(ledger_ids[e[0]], e[1], e[2]) for e in source.execute("""
            SELECT ledger_id, amount, entry_type FROM voucher_entries WHERE voucher_id = ? ORDER BY id
        """, (voucher["id"],))]
        values = (voucher["voucher_number"], voucher["voucher_type"], voucher["date"],
                  ledger_ids.get(voucher["party_ledger_id"]), voucher["narration"], voucher["total_amount"])
        existing, identified = match_backup_voucher(dest, voucher, values, entries)
        identifiers = (voucher["remote_id"], voucher["alter_id"], voucher["local_id"], voucher["local_revision"],
                       voucher["mobile_entry_id"], voucher["mobile_legacy_id"], voucher["mobile_revision"])
        if existing:
            dest_id = existing["id"]
            ids[voucher["id"]] = dest_id
            same_local = voucher["local_id"] and voucher["local_id"] == existing["local_id"]
            incoming_version = (voucher["alter_id"] or 0, voucher["mobile_revision"],
                                voucher["local_revision"] if same_local else 0)
            active_version = (existing["alter_id"] or 0, existing["mobile_revision"],
                              existing["local_revision"] if same_local else 0)
            if not identified or incoming_version <= active_version:
                if same_voucher_content(dest, existing, values, entries) or (
                    identified and incoming_version < active_version
                ):
                    stats["vouchers_skipped"] += 1
                else:
                    stats["vouchers_conflicted"] += 1
                continue
            dest.execute("""
                UPDATE vouchers SET voucher_number = ?, voucher_type = ?, date = ?, party_ledger_id = ?,
                    narration = ?, total_amount = ?, remote_id = COALESCE(NULLIF(remote_id, ''), ?),
                    alter_id = ?, local_id = COALESCE(local_id, ?), local_revision = MAX(local_revision, ?),
                    mobile_entry_id = COALESCE(?, mobile_entry_id),
                    mobile_legacy_id = COALESCE(?, mobile_legacy_id), mobile_revision = MAX(mobile_revision, ?)
                WHERE id = ?
            """, (*values, *identifiers, dest_id))
            dest.execute("DELETE FROM voucher_entries WHERE voucher_id = ?", (dest_id,))
            stats["vouchers_updated"] += 1
        else:
            dest_id = dest.execute("""
                INSERT INTO vouchers (voucher_number, voucher_type, date, party_ledger_id, narration, total_amount,
                    remote_id, alter_id, local_id, local_revision, mobile_entry_id, mobile_legacy_id,
                    mobile_revision, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP))
            """, (*values, *identifiers, voucher["created_at"])).lastrowid
            stats["vouchers_inserted"] += 1

        ids[voucher["id"]] = dest_id
        dest.executemany("""
            INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, ?)
        """, ((dest_id, *entry) for entry in entries))
    return ids


def merge_rows(source, dest, table, key_columns, references=None, preserve_occurrences=False):
    # Table and column names come from the app schema and the fixed merge calls below.
    columns = [row[1] for row in dest.execute(f"PRAGMA table_info({table})") if row[1] != "id"]
    fields = ", ".join(columns)
    placeholders = ", ".join("?" for _ in columns)
    match = " AND ".join(f"{column} IS ?" for column in key_columns)
    ids = {}
    matched = set()
    inserted = 0
    for row in source.execute(f"SELECT id, {fields} FROM {table} ORDER BY id"):
        values = dict(row)
        for column, id_map in (references or {}).items():
            values[column] = id_map.get(values[column])
        candidates = dest.execute(f"SELECT id, {fields} FROM {table} WHERE {match} ORDER BY id",
                                  tuple(values[column] for column in key_columns)).fetchall()
        if preserve_occurrences:
            candidates = [candidate for candidate in candidates if candidate["id"] not in matched]
        existing = next((candidate for candidate in candidates
                         if all(candidate[column] == values[column] for column in columns)),
                        candidates[0] if candidates else None)
        if existing:
            ids[row["id"]] = existing[0]
        else:
            ids[row["id"]] = dest.execute(f"INSERT INTO {table} ({fields}) VALUES ({placeholders})",
                                          tuple(values[column] for column in columns)).lastrowid
            inserted += 1
        matched.add(ids[row["id"]])
    return ids, inserted


def restore_database_merge(raw_bytes, active_db_path):
    stats = {"vouchers_inserted": 0, "vouchers_updated": 0, "vouchers_skipped": 0, "vouchers_conflicted": 0}
    with open_uploaded_backup(raw_bytes) as source:
        safety = take_safety_snapshot(active_db_path, prefix="esamsara_pre_merge_safety")
        with closing(connect_database(active_db_path)) as dest, dest:
            dest.execute("BEGIN IMMEDIATE")
            group_ids, stats["groups_inserted"] = merge_groups(source, dest)
            ledger_ids, stats["ledgers_inserted"] = merge_ledgers(source, dest, group_ids)
            voucher_ids = merge_vouchers(source, dest, ledger_ids, stats)
            rule_ids, stats["rules_merged"] = merge_rows(
                source, dest, "recurring_rules",
                ("title", "due_date", "amount", "debit_ledger_id", "credit_ledger_id", "due_day", "frequency"),
                {"debit_ledger_id": ledger_ids, "credit_ledger_id": ledger_ids, "voucher_id": voucher_ids},
                preserve_occurrences=True,
            )
            dest.executemany("""
                INSERT OR IGNORE INTO recurring_executions (rule_id, execution_date, voucher_id) VALUES (?, ?, ?)
            """, ((rule_ids[row["rule_id"]], row["execution_date"], voucher_ids[row["voucher_id"]])
                  for row in source.execute("SELECT rule_id, execution_date, voucher_id FROM recurring_executions")))
            _, stats["investments_merged"] = merge_rows(
                source, dest, "investments_meta", ("title", "account_number"), {"ledger_id": ledger_ids}
            )
            _, stats["projections_merged"] = merge_rows(
                source, dest, "deposit_projections", ("sno", "title")
            )
            _, stats["budgets_merged"] = merge_rows(
                source, dest, "monthly_budgets", ("group_id", "month_year"), {"group_id": group_ids}
            )
            _, stats["cash_verifications_merged"] = merge_rows(
                source, dest, "cash_verifications",
                ("date", "system_balance", "physical_total", "difference", "denominations_json", "remarks", "created_at"),
                preserve_occurrences=True,
            )

    conflicts = stats["vouchers_conflicted"]
    conflict_note = f" Kept the active version for {conflicts} conflicting voucher(s)." if conflicts else ""
    return {
        "success": True,
        "mode": "merge",
        "stats": stats,
        "safety_backup": safety,
        "message": f"Merged {stats['vouchers_inserted']} new vouchers "
                   f"({stats['vouchers_updated']} updated, {stats['vouchers_skipped']} duplicates skipped), "
                   f"{stats['budgets_merged']} budgets and {stats['cash_verifications_merged']} cash verifications. "
                   f"Safety snapshot saved at {safety}." + conflict_note,
    }


def erase_database(active_db_path):
    safety_fn = take_safety_snapshot(active_db_path, prefix="esamsara_pre_erase_safety")

    conn = connect_database(active_db_path)
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM voucher_entries")
        cur.execute("DELETE FROM vouchers")
        cur.execute("DELETE FROM cash_verifications")
        cur.execute("DELETE FROM monthly_budgets")
        cur.execute("DELETE FROM recurring_rules")
        cur.execute("DELETE FROM investments_meta")
        cur.execute("DELETE FROM deposit_projections")
        cur.execute("DELETE FROM sqlite_sequence")
        # Reset ledger opening balances to 0
        cur.execute("UPDATE ledgers SET opening_balance = 0.0")
        conn.commit()
        cur.execute("VACUUM")
    finally:
        conn.close()

    return {
        "success": True,
        "safety_backup": safety_fn,
        "message": f"All database vouchers and entries have been erased. A safety backup was saved to {safety_fn}."
    }

