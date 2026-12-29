"""
family_handover.py - Builds a clean, read-only Family Handover JSON snapshot
from an e-Samsara SQLite database, investments register JSON, and optional
trusted contacts / emergency notes.

Note: Encryption (AES-256-GCM + PBKDF2-SHA256) is performed client-side in the
browser via the Web Crypto API so there are zero external Python dependencies
and the standalone HTML viewer uses the exact same standard crypto primitive.
"""

from __future__ import annotations

import html
import io
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import investments_register


CASH_BANK_GROUPS = ("Bank Accounts", "Cash-in-hand")
RECEIVABLE_GROUP_KEYWORDS = (
    "loans & advances",
    "sundry debtors",
    "receivable",
    "deposits (asset)",
)
LIABILITY_NATURES = ("liability", "liabilities")
INVESTMENT_GROUP_KEYWORDS = (
    "investment",
    "fixed deposit",
    "deposit",
    "ppf",
    "mutual fund",
    "insurance",
    "bonds",
    "shares",
)


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return default


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    if not _table_exists(conn, table_name):
        return set()
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()}


def read_family_members(path: str | None) -> list[str]:
    if not path or not os.path.isfile(path):
        return []
    members: list[str] = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                cleaned = line.strip()
                if cleaned and not cleaned.startswith("#"):
                    members.append(cleaned)
    except OSError:
        return []
    return members


def load_handover_meta(meta_path: str | None) -> dict[str, Any]:
    defaults: dict[str, Any] = {
        "emergency_notes": "",
        "contacts": [],
        "drive_folder_path": "",
        "last_exported_at": "",
    }
    if not meta_path or not os.path.isfile(meta_path):
        return defaults
    try:
        with open(meta_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            return defaults
        contacts = data.get("contacts") if isinstance(data.get("contacts"), list) else []
        cleaned_contacts = []
        for item in contacts:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            role = str(item.get("role") or "").strip()
            phone = str(item.get("phone") or "").strip()
            email = str(item.get("email") or "").strip()
            notes = str(item.get("notes") or "").strip()
            if name or role or phone or email or notes:
                cleaned_contacts.append({
                    "name": name,
                    "role": role,
                    "phone": phone,
                    "email": email,
                    "notes": notes,
                })
        return {
            "emergency_notes": str(data.get("emergency_notes") or ""),
            "contacts": cleaned_contacts,
            "drive_folder_path": str(data.get("drive_folder_path") or "").strip(),
            "last_exported_at": str(data.get("last_exported_at") or "").strip(),
        }
    except Exception:
        return defaults


def save_handover_meta(meta_path: str, payload: dict[str, Any]) -> dict[str, Any]:
    current = load_handover_meta(meta_path)
    if "emergency_notes" in payload:
        current["emergency_notes"] = str(payload.get("emergency_notes") or "")
    if "drive_folder_path" in payload:
        current["drive_folder_path"] = str(payload.get("drive_folder_path") or "").strip().strip('"')
    if "last_exported_at" in payload:
        current["last_exported_at"] = str(payload.get("last_exported_at") or "").strip()
    if "contacts" in payload and isinstance(payload.get("contacts"), list):
        cleaned_contacts = []
        for item in payload["contacts"]:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            role = str(item.get("role") or "").strip()
            phone = str(item.get("phone") or "").strip()
            email = str(item.get("email") or "").strip()
            notes = str(item.get("notes") or "").strip()
            if name or role or phone or email or notes:
                cleaned_contacts.append({
                    "name": name,
                    "role": role,
                    "phone": phone,
                    "email": email,
                    "notes": notes,
                })
        current["contacts"] = cleaned_contacts

    os.makedirs(os.path.dirname(os.path.abspath(meta_path)), exist_ok=True)
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(current, fh, ensure_ascii=False, indent=2)
    return current


def _compute_ledger_balances(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT l.id, l.name, g.name AS group_name, COALESCE(g.nature, '') AS nature,
               (COALESCE((CASE WHEN l.opening_balance_type = 'Dr'
                               THEN l.opening_balance
                               ELSE -l.opening_balance END), 0.0)
                + COALESCE(SUM(CASE WHEN ve.entry_type = 'Dr'
                                    THEN ve.amount
                                    ELSE -ve.amount END), 0.0)) AS balance
        FROM ledgers l
        JOIN groups g ON l.group_id = g.id
        LEFT JOIN voucher_entries ve ON l.id = ve.ledger_id
        GROUP BY l.id
        ORDER BY g.name, l.name
        """
    )
    rows = []
    for r in cur.fetchall():
        bal = round(float(r[4] or 0.0), 2)
        rows.append({
            "id": r[0],
            "name": r[1],
            "group_name": r[2],
            "nature": r[3],
            "balance": bal,
            "balance_type": "Dr" if bal >= 0 else "Cr",
            "abs_balance": round(abs(bal), 2),
        })
    return rows


def build_handover_snapshot(
    conn: sqlite3.Connection,
    company_name: str = "",
    register_path: str | None = None,
    family_members_path: str | None = None,
    emergency_notes: str = "",
    contacts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Collect a clean, human-readable snapshot for the encrypted handover file."""
    ledgers = _compute_ledger_balances(conn)
    ledger_balance_by_name = {l["name"].casefold(): l for l in ledgers}

    # 1. Cash & Bank accounts
    cash_and_bank = [
        {
            "name": l["name"],
            "group": l["group_name"],
            "balance": l["balance"],
            "balance_type": l["balance_type"],
        }
        for l in ledgers
        if l["group_name"] in CASH_BANK_GROUPS
    ]
    total_cash_and_bank = round(sum(item["balance"] for item in cash_and_bank), 2)

    # 2. Investments (merge structured register JSON + SQLite investments_meta + deposit_projections)
    investments_list: list[dict[str, Any]] = []
    upcoming_events: list[dict[str, Any]] = []
    seen_account_refs: set[str] = set()
    seen_ledgers: set[str] = set()

    if register_path and os.path.isfile(register_path):
        try:
            reg = investments_register.read_register(Path(register_path))
            raw_invs = reg.get("investments", {})
            inv_items = raw_invs.values() if isinstance(raw_invs, dict) else (raw_invs or [])
            for inv in inv_items:
                if not isinstance(inv, dict):
                    continue
                acct_ref = str(inv.get("account_ref") or "").strip()
                t_ledger = str(inv.get("tally_ledger") or "").strip()
                ledger_match = ledger_balance_by_name.get(t_ledger.casefold()) if t_ledger else None
                if acct_ref:
                    seen_account_refs.add(acct_ref.casefold())
                if t_ledger:
                    seen_ledgers.add(t_ledger.casefold())

                principal = _safe_float(inv.get("principal"))
                live_bal = ledger_match["balance"] if ledger_match else None
                investments_list.append({
                    "id": str(inv.get("investment_id") or ""),
                    "source": "register",
                    "type": str(inv.get("type") or "INVESTMENT"),
                    "title": str(inv.get("plan_or_series") or inv.get("provider") or t_ledger or "Investment"),
                    "provider": str(inv.get("provider") or ""),
                    "account_ref": acct_ref,
                    "tally_ledger": t_ledger,
                    "principal": principal,
                    "live_ledger_balance": live_bal,
                    "roi": _safe_float(inv.get("rate_percent")),
                    "rate_type": str(inv.get("rate_type") or ""),
                    "start_date": str(inv.get("start_date") or ""),
                    "maturity_date": str(inv.get("maturity_date") or ""),
                    "payout_frequency": str(inv.get("payout_frequency") or ""),
                    "holder_name": str(inv.get("holder_name") or ""),
                    "nominee": str(inv.get("nominee") or ""),
                    "status": str(inv.get("status") or "ACTIVE"),
                    "notes": str(inv.get("narration") or ""),
                })

            inv_title_by_id = {
                i["id"]: f"{i['provider']} {i['title']}".strip()
                for i in investments_list
                if i["id"]
            }
            raw_events = reg.get("events", {})
            event_items = raw_events.values() if isinstance(raw_events, dict) else (raw_events or [])
            for ev in event_items:
                if not isinstance(ev, dict):
                    continue
                ev_status = str(ev.get("status") or "ACTIVE").upper()
                if ev_status in ("CANCELLED", "CLOSED", "COMPLETED"):
                    continue
                inv_id = str(ev.get("investment_id") or "")
                upcoming_events.append({
                    "investment_id": inv_id,
                    "investment_title": inv_title_by_id.get(inv_id, inv_id),
                    "event_type": str(ev.get("event_type") or ""),
                    "due_date": str(ev.get("due_date") or ""),
                    "frequency": str(ev.get("frequency") or "ONCE"),
                    "amount": _safe_float(ev.get("amount")),
                    "beneficiary": str(ev.get("beneficiary_ref") or ""),
                    "status": ev_status,
                })
            upcoming_events.sort(key=lambda e: (e["due_date"] == "", e["due_date"]))
        except Exception:
            pass

    if _table_exists(conn, "investments_meta"):
        cur = conn.execute(
            """
            SELECT im.title, im.institution, im.account_number, im.principal_amount, im.roi,
                   im.start_date, im.maturity_date, im.maturity_amount, im.interest_payout,
                   im.status, im.notes, l.name AS ledger_name
            FROM investments_meta im
            LEFT JOIN ledgers l ON im.ledger_id = l.id
            ORDER BY im.maturity_date ASC, im.title ASC
            """
        )
        for r in cur.fetchall():
            acct = str(r[2] or "").strip()
            lname = str(r[11] or "").strip()
            if (acct and acct.casefold() in seen_account_refs) or (lname and lname.casefold() in seen_ledgers):
                continue
            if acct:
                seen_account_refs.add(acct.casefold())
            if lname:
                seen_ledgers.add(lname.casefold())
            ledger_match = ledger_balance_by_name.get(lname.casefold()) if lname else None
            investments_list.append({
                "id": "",
                "source": "investments_meta",
                "type": "DEPOSIT",
                "title": str(r[0] or lname or "Deposit"),
                "provider": str(r[1] or ""),
                "account_ref": acct,
                "tally_ledger": lname,
                "principal": _safe_float(r[3]),
                "maturity_amount": _safe_float(r[7]),
                "live_ledger_balance": ledger_match["balance"] if ledger_match else None,
                "roi": _safe_float(r[4]),
                "rate_type": "",
                "start_date": str(r[5] or ""),
                "maturity_date": str(r[6] or ""),
                "payout_frequency": str(r[8] or ""),
                "holder_name": "",
                "nominee": "",
                "status": str(r[9] or "ACTIVE"),
                "notes": str(r[10] or ""),
            })

    if _table_exists(conn, "deposit_projections"):
        cur = conn.execute(
            """
            SELECT title, account_number, policy_type, interval, institution, branch,
                   nominee, opened_date, maturity_date, roi, principal, premium,
                   expected_interest, status, remarks
            FROM deposit_projections
            ORDER BY maturity_date ASC, title ASC
            """
        )
        for r in cur.fetchall():
            acct = str(r[1] or "").strip()
            if acct and acct.casefold() in seen_account_refs:
                continue
            if acct:
                seen_account_refs.add(acct.casefold())
            provider = " - ".join(part for part in [str(r[4] or "").strip(), str(r[5] or "").strip()] if part)
            investments_list.append({
                "id": "",
                "source": "deposit_projections",
                "type": str(r[2] or "DEPOSIT"),
                "title": str(r[0] or provider or "Deposit / Policy"),
                "provider": provider,
                "account_ref": acct,
                "tally_ledger": "",
                "principal": _safe_float(r[10]) or _safe_float(r[11]),
                "live_ledger_balance": None,
                "roi": _safe_float(r[9]),
                "rate_type": "",
                "start_date": str(r[7] or ""),
                "maturity_date": str(r[8] or ""),
                "payout_frequency": str(r[3] or ""),
                "holder_name": "",
                "nominee": str(r[6] or ""),
                "status": str(r[13] or "ACTIVE"),
                "notes": str(r[14] or ""),
            })

    # Add unlinked Investment-group ledgers with non-zero balance so nothing is hidden
    for l in ledgers:
        if l["group_name"] in CASH_BANK_GROUPS:
            continue
        if l["name"].casefold() in seen_ledgers:
            continue
        g_low = l["group_name"].casefold()
        if any(kw in g_low for kw in INVESTMENT_GROUP_KEYWORDS) and abs(l["balance"]) > 0.01:
            if l["balance"] > 0:
                investments_list.append({
                    "id": "",
                    "source": "ledger",
                    "type": l["group_name"].upper(),
                    "title": l["name"],
                    "provider": l["group_name"],
                    "account_ref": "",
                    "tally_ledger": l["name"],
                    "principal": l["balance"],
                    "live_ledger_balance": l["balance"],
                    "roi": 0.0,
                    "rate_type": "",
                    "start_date": "",
                    "maturity_date": "",
                    "payout_frequency": "",
                    "holder_name": "",
                    "nominee": "",
                    "status": "ACTIVE",
                    "notes": "Auto-included from ledger balance.",
                })

    active_investments = [
        i for i in investments_list
        if str(i.get("status") or "ACTIVE").upper() not in ("CLOSED", "MATURED", "SURRENDERED", "CANCELLED")
    ]
    total_investments = round(
        sum(
            (i["principal"] if i["principal"] > 0 else (i.get("live_ledger_balance") or 0.0))
            for i in active_investments
        ),
        2,
    )

    # 3. Receivables (money others owe us) & Liabilities (loans / money we owe)
    receivables: list[dict[str, Any]] = []
    liabilities: list[dict[str, Any]] = []
    for l in ledgers:
        if l["group_name"] in CASH_BANK_GROUPS:
            continue
        if abs(l["balance"]) < 0.01:
            continue
        g_low = l["group_name"].casefold()
        n_low = l["nature"].casefold()
        if n_low in LIABILITY_NATURES or "loan" in g_low and "asset" not in g_low and "advance" not in g_low:
            if l["balance"] < 0:
                liabilities.append({
                    "name": l["name"],
                    "group": l["group_name"],
                    "amount": round(abs(l["balance"]), 2),
                    "balance_type": "Cr",
                })
            elif any(kw in g_low for kw in RECEIVABLE_GROUP_KEYWORDS):
                receivables.append({
                    "name": l["name"],
                    "group": l["group_name"],
                    "amount": round(l["balance"], 2),
                    "balance_type": "Dr",
                })
        elif any(kw in g_low for kw in RECEIVABLE_GROUP_KEYWORDS) and l["balance"] > 0:
            receivables.append({
                "name": l["name"],
                "group": l["group_name"],
                "amount": round(l["balance"], 2),
                "balance_type": "Dr",
            })

    total_receivables = round(sum(r["amount"] for r in receivables), 2)
    total_liabilities = round(sum(li["amount"] for li in liabilities), 2)
    net_worth = round(total_cash_and_bank + total_investments + total_receivables - total_liabilities, 2)

    # 4. Active Recurring Rules (EMIs, Premiums, Bills, Pensions)
    recurring_items: list[dict[str, Any]] = []
    if _table_exists(conn, "recurring_rules"):
        cols = _table_columns(conn, "recurring_rules")
        flow_expr = "COALESCE(rr.flow_type, 'OUTFLOW')" if "flow_type" in cols else "'OUTFLOW'"
        due_date_expr = "COALESCE(rr.due_date, '')" if "due_date" in cols else "''"
        cur = conn.execute(
            f"""
            SELECT rr.title, rr.amount, rr.due_day, rr.frequency, rr.narration, rr.status,
                   {flow_expr} AS flow_type, {due_date_expr} AS due_date,
                   dl.name AS debit_ledger, cl.name AS credit_ledger
            FROM recurring_rules rr
            LEFT JOIN ledgers dl ON rr.debit_ledger_id = dl.id
            LEFT JOIN ledgers cl ON rr.credit_ledger_id = cl.id
            WHERE COALESCE(rr.status, 'Active') = 'Active'
            ORDER BY rr.due_day ASC, rr.title ASC
            """
        )
        for r in cur.fetchall():
            recurring_items.append({
                "title": str(r[0] or ""),
                "amount": _safe_float(r[1]),
                "due_day": int(r[2] or 1),
                "frequency": str(r[3] or "Monthly"),
                "narration": str(r[4] or ""),
                "flow_type": str(r[6] or "OUTFLOW"),
                "due_date": str(r[7] or ""),
                "debit_ledger": str(r[8] or ""),
                "credit_ledger": str(r[9] or ""),
            })

    # 5. Record counts / date span
    voucher_count = 0
    date_from = ""
    date_to = ""
    if _table_exists(conn, "vouchers"):
        row = conn.execute(
            "SELECT COUNT(*), MIN(date), MAX(date) FROM vouchers"
        ).fetchone()
        if row:
            voucher_count = int(row[0] or 0)
            date_from = str(row[1] or "")
            date_to = str(row[2] or "")

    return {
        "schema": "esamsara-family-handover",
        "version": 1,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "company": company_name or "e-Samsara",
        "summary": {
            "total_cash_and_bank": total_cash_and_bank,
            "total_investments": total_investments,
            "total_receivables": total_receivables,
            "total_liabilities": total_liabilities,
            "net_worth_estimate": net_worth,
            "active_investments_count": len(active_investments),
            "cash_bank_count": len(cash_and_bank),
            "receivables_count": len(receivables),
            "liabilities_count": len(liabilities),
            "recurring_count": len(recurring_items),
        },
        "cash_and_bank": cash_and_bank,
        "investments": investments_list,
        "upcoming_events": upcoming_events,
        "receivables": receivables,
        "liabilities": liabilities,
        "recurring_rules": recurring_items,
        "family_members": read_family_members(family_members_path),
        "emergency_contacts": contacts or [],
        "emergency_notes": emergency_notes or "",
        "data_counts": {
            "vouchers": voucher_count,
            "ledgers": len(ledgers),
            "date_from": date_from,
            "date_to": date_to,
        },
    }


def _format_inr_ascii(value: Any) -> str:
    """Format INR using ASCII 'Rs.' so standard PDF fonts never drop the rupee glyph."""
    try:
        n = float(value or 0.0)
    except (TypeError, ValueError):
        return "Rs. 0"
    neg = n < 0
    abs_n = abs(n)
    show_decimals = abs(abs_n % 1.0) > 0.004
    formatted = f"{abs_n:,.2f}" if show_decimals else f"{abs_n:,.0f}"
    # Convert standard western commas to Indian grouping (e.g. 1,234,567 -> 12,34,567)
    int_part, dot, dec_part = formatted.partition(".")
    digits = int_part.replace(",", "")
    if len(digits) > 3:
        last3 = digits[-3:]
        rest = digits[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        int_part = ",".join(reversed(groups)) + "," + last3
    out = int_part + (dot + dec_part if dot else "")
    return f"-Rs. {out}" if neg else f"Rs. {out}"


def _mask_account(raw: Any, mask: bool = True) -> str:
    s = str(raw or "").strip()
    if not s:
        return "-"
    if not mask or len(s) <= 4:
        return s
    return "XXXXX" + s[-4:]


def _fmt_date(raw: Any) -> str:
    s = str(raw or "").strip()
    if not s:
        return "-"
    return s[:10]


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""))


def build_handover_pdf(
    snapshot: dict[str, Any],
    password: str,
    mask_accounts: bool = True,
) -> bytes:
    """Render a clean, multi-page A4 PDF and encrypt it with AES-256."""
    import pymupdf

    if not password or len(password) < 8:
        raise ValueError("PDF password must be at least 8 characters long.")

    company = str(snapshot.get("company") or "e-Samsara")
    generated_at = str(snapshot.get("generated_at") or "").replace("T", " ")
    summary = snapshot.get("summary") or {}
    notes = str(snapshot.get("emergency_notes") or "").strip()
    contacts = snapshot.get("emergency_contacts") or []
    members = snapshot.get("family_members") or []
    banks = snapshot.get("cash_and_bank") or []
    investments = snapshot.get("investments") or []
    events = snapshot.get("upcoming_events") or []
    receivables = snapshot.get("receivables") or []
    liabilities = snapshot.get("liabilities") or []
    recurring = snapshot.get("recurring_rules") or []
    counts = snapshot.get("data_counts") or {}

    parts: list[str] = [
        f"""
        <div class="header">
          <h1>{_esc(company)} &mdash; Family Financial Handbook</h1>
          <div class="sub">Last Updated: {_esc(generated_at)} &nbsp;|&nbsp; Confidential &amp; Password-Protected Snapshot</div>
        </div>
        """,
        f"""
        <table class="kpi">
          <tr>
            <td class="kpi-box kpi-hi">
              <div class="kpi-lbl">Estimated Net Worth</div>
              <div class="kpi-val">{_esc(_format_inr_ascii(summary.get("net_worth_estimate")))}</div>
            </td>
            <td class="kpi-box">
              <div class="kpi-lbl">Cash &amp; Banks</div>
              <div class="kpi-val">{_esc(_format_inr_ascii(summary.get("total_cash_and_bank")))}</div>
            </td>
            <td class="kpi-box">
              <div class="kpi-lbl">Investments</div>
              <div class="kpi-val">{_esc(_format_inr_ascii(summary.get("total_investments")))}</div>
            </td>
            <td class="kpi-box">
              <div class="kpi-lbl">Receivables</div>
              <div class="kpi-val pos">{_esc(_format_inr_ascii(summary.get("total_receivables")))}</div>
            </td>
            <td class="kpi-box">
              <div class="kpi-lbl">Liabilities</div>
              <div class="kpi-val neg">{_esc(_format_inr_ascii(summary.get("total_liabilities")))}</div>
            </td>
          </tr>
        </table>
        """,
    ]

    # Emergency Notes
    if notes:
        formatted_notes = _esc(notes).replace("\n", "<br/>")
        parts.append(f"""
        <h2>Important Instructions &amp; Emergency Notes</h2>
        <div class="notes">{formatted_notes}</div>
        """)

    # Trusted Contacts
    parts.append("<h2>Trusted Contacts (Whom to Call)</h2>")
    if contacts:
        rows = "".join(
            f"<tr><td><b>{_esc(c.get('name'))}</b></td>"
            f"<td>{_esc(c.get('role') or '-')}</td>"
            f"<td>{_esc(c.get('phone') or '-')}</td>"
            f"<td>{_esc(c.get('email') or c.get('notes') or '-')}</td></tr>"
            for c in contacts
        )
        parts.append(
            "<table><thead><tr><th>Name</th><th>Role</th><th>Phone</th><th>Email / Notes</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
        )
    else:
        parts.append('<p class="muted">No trusted contacts recorded in this snapshot.</p>')

    # Family Members
    if members:
        parts.append("<h2>Family Members / Nominees</h2>")
        parts.append(f'<p>{", ".join(_esc(m) for m in members)}</p>')

    # Cash & Banks
    parts.append("<h2>Cash &amp; Bank Accounts</h2>")
    if banks:
        rows = "".join(
            f"<tr><td><b>{_esc(b.get('name'))}</b></td>"
            f"<td>{_esc(b.get('group'))}</td>"
            f"<td class=\"num\">{_esc(_format_inr_ascii(b.get('balance')))}</td></tr>"
            for b in banks
        )
        rows += (
            f"<tr class=\"tot\"><td colspan=\"2\"><b>Total Cash &amp; Bank</b></td>"
            f"<td class=\"num\"><b>{_esc(_format_inr_ascii(summary.get('total_cash_and_bank')))}</b></td></tr>"
        )
        parts.append(
            "<table><thead><tr><th>Account</th><th>Group</th><th class=\"num\">Balance</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
        )
    else:
        parts.append('<p class="muted">No cash or bank accounts found.</p>')

    # Investments & Insurance
    parts.append("<h2>Investments, Deposits &amp; Insurance</h2>")
    if investments:
        rows = ""
        for inv in investments:
            principal = float(inv.get("principal") or 0.0)
            amt = principal if principal > 0 else float(inv.get("live_ledger_balance") or 0.0)
            acct = _mask_account(inv.get("account_ref"), mask=mask_accounts)
            provider = str(inv.get("provider") or "").strip()
            inv_type = str(inv.get("type") or "").strip()
            roi = float(inv.get("roi") or 0.0)
            sub_info = " | ".join(p for p in [provider, inv_type] if p)
            date_info = []
            if inv.get("start_date"):
                date_info.append(f"Start: {_fmt_date(inv.get('start_date'))}")
            if inv.get("maturity_date"):
                date_info.append(f"Mat: {_fmt_date(inv.get('maturity_date'))}")
            if roi > 0:
                date_info.append(f"{roi:g}%")
            note_txt = str(inv.get("notes") or "").strip()
            rows += (
                "<tr>"
                f"<td><b>{_esc(inv.get('title'))}</b>"
                + (f"<br/><span class=\"muted\">{_esc(sub_info)}</span>" if sub_info else "")
                + (f"<br/><span class=\"muted\">{_esc(note_txt)}</span>" if note_txt else "")
                + "</td>"
                f"<td class=\"mono\">{_esc(acct)}</td>"
                f"<td>{_esc(inv.get('holder_name') or '-')}<br/><span class=\"muted\">Nom: {_esc(inv.get('nominee') or '-')}</span></td>"
                f"<td>{_esc(' | '.join(date_info) if date_info else '-')}</td>"
                f"<td>{_esc(inv.get('status') or 'ACTIVE')}</td>"
                f"<td class=\"num\"><b>{_esc(_format_inr_ascii(amt))}</b></td>"
                "</tr>"
            )
        parts.append(
            "<table><thead><tr>"
            "<th>Investment / Policy</th><th>Ref / A/C No.</th><th>Holder &amp; Nominee</th>"
            "<th>Dates / Rate</th><th>Status</th><th class=\"num\">Amount</th>"
            f"</tr></thead><tbody>{rows}</tbody></table>"
        )
    else:
        parts.append('<p class="muted">No investments recorded.</p>')

    # Upcoming Events
    if events:
        parts.append("<h2>Scheduled Payouts &amp; Reminders</h2>")
        rows = "".join(
            f"<tr><td>{_esc(_fmt_date(ev.get('due_date')))}</td>"
            f"<td><b>{_esc(ev.get('investment_title'))}</b></td>"
            f"<td>{_esc(ev.get('event_type'))}</td>"
            f"<td>{_esc(ev.get('frequency'))}</td>"
            f"<td class=\"num\">{_esc(_format_inr_ascii(ev.get('amount')) if float(ev.get('amount') or 0) > 0 else '-')}</td></tr>"
            for ev in events
        )
        parts.append(
            "<table><thead><tr><th>Due Date</th><th>Investment</th><th>Event</th><th>Frequency</th><th class=\"num\">Amount</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
        )

    # Receivables & Liabilities
    if receivables or liabilities:
        parts.append("<h2>Receivables &amp; Liabilities</h2>")
        if receivables:
            rows = "".join(
                f"<tr><td>{_esc(r.get('name'))}</td><td>{_esc(r.get('group'))}</td>"
                f"<td class=\"num pos\">{_esc(_format_inr_ascii(r.get('amount')))}</td></tr>"
                for r in receivables
            )
            parts.append(
                "<p class=\"lbl\"><b>Money Owed To Us (Receivables)</b></p>"
                "<table><thead><tr><th>Name</th><th>Group</th><th class=\"num\">Amount</th></tr></thead>"
                f"<tbody>{rows}</tbody></table>"
            )
        if liabilities:
            rows = "".join(
                f"<tr><td>{_esc(li.get('name'))}</td><td>{_esc(li.get('group'))}</td>"
                f"<td class=\"num neg\">{_esc(_format_inr_ascii(li.get('amount')))}</td></tr>"
                for li in liabilities
            )
            parts.append(
                "<p class=\"lbl\"><b>Loans &amp; Liabilities (To Pay)</b></p>"
                "<table><thead><tr><th>Name</th><th>Group</th><th class=\"num\">Amount</th></tr></thead>"
                f"<tbody>{rows}</tbody></table>"
            )

    # Recurring Bills & Income
    if recurring:
        parts.append("<h2>Active Recurring Bills, EMIs &amp; Income</h2>")
        rows = "".join(
            f"<tr><td><b>{_esc(r.get('title'))}</b></td>"
            f"<td>{_esc('Income' if str(r.get('flow_type') or '').upper() == 'INFLOW' else 'Payment')}</td>"
            f"<td>{_esc(r.get('frequency'))} (Day {_esc(r.get('due_day'))})</td>"
            f"<td class=\"num\">{_esc(_format_inr_ascii(r.get('amount')))}</td></tr>"
            for r in recurring
        )
        parts.append(
            "<table><thead><tr><th>Title</th><th>Type</th><th>Schedule</th><th class=\"num\">Amount</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
        )

    # Footer metadata
    if counts.get("vouchers") or counts.get("ledgers"):
        span = ""
        if counts.get("date_from"):
            span = f" &nbsp;|&nbsp; Date Range: {_esc(counts.get('date_from'))} to {_esc(counts.get('date_to'))}"
        parts.append(
            f"<p class=\"meta\">Accounts/Ledgers: {_esc(counts.get('ledgers', 0))} &nbsp;|&nbsp; "
            f"Recorded Vouchers: {_esc(counts.get('vouchers', 0))}{span}</p>"
        )

    html_doc = "\n".join(parts)
    css = """
    body { font-family: sans-serif; font-size: 9pt; color: #0f172a; line-height: 1.4; }
    .header { border-bottom: 2pt solid #1d4ed8; padding-bottom: 8pt; margin-bottom: 12pt; }
    h1 { font-size: 16pt; margin: 0 0 3pt 0; color: #0f172a; }
    .sub { font-size: 8.5pt; color: #475569; }
    h2 { font-size: 11pt; margin: 14pt 0 5pt 0; color: #1e3a8a; border-bottom: 0.6pt solid #cbd5e1; padding-bottom: 2pt; }
    p { margin: 4pt 0; }
    p.lbl { margin: 8pt 0 3pt 0; font-size: 9pt; }
    p.muted, span.muted { color: #64748b; font-size: 7.8pt; }
    p.meta { margin-top: 14pt; padding-top: 6pt; border-top: 0.5pt solid #cbd5e1; font-size: 7.8pt; color: #64748b; }
    .notes { background: #fffbeb; border: 0.8pt solid #f59e0b; padding: 8pt 10pt; font-size: 9pt; color: #78350f; }
    table { width: 100%; border-collapse: collapse; margin: 4pt 0 6pt 0; }
    table.kpi { margin: 6pt 0 10pt 0; }
    td.kpi-box { border: 0.7pt solid #cbd5e1; background: #f8fafc; padding: 6pt 7pt; width: 20%; vertical-align: top; }
    td.kpi-hi { background: #eff6ff; border-color: #93c5fd; }
    div.kpi-lbl { font-size: 7pt; text-transform: uppercase; color: #475569; margin-bottom: 2pt; }
    div.kpi-val { font-size: 10.5pt; font-weight: bold; color: #0f172a; }
    th { background: #f1f5f9; border: 0.5pt solid #cbd5e1; padding: 4.5pt 5pt; text-align: left; font-size: 7.5pt; color: #334155; }
    td { border: 0.5pt solid #e2e8f0; padding: 4.5pt 5pt; vertical-align: top; font-size: 8.2pt; }
    tr.tot td { background: #f8fafc; border-top: 1pt solid #94a3b8; }
    .num { text-align: right; white-space: nowrap; }
    .mono { font-family: monospace; font-size: 7.8pt; white-space: nowrap; }
    .pos { color: #047857; }
    .neg { color: #b91c1c; }
    """

    story = pymupdf.Story(html=html_doc, user_css=css)
    raw_buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(raw_buf)
    rect = pymupdf.paper_rect("a4")
    where = rect + (32, 32, -32, -40)
    more = 1
    while more:
        dev = writer.begin_page(rect)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()

    doc = pymupdf.open(stream=raw_buf.getvalue(), filetype="pdf")
    total_pages = len(doc)
    for idx, page in enumerate(doc, start=1):
        footer = f"Page {idx} of {total_pages}  |  e-Samsara Family Handover  |  Confidential"
        page.insert_text(
            (32, rect.height - 20),
            footer,
            fontsize=7.5,
            color=(0.39, 0.45, 0.55),
        )

    out_buf = io.BytesIO()
    doc.save(
        out_buf,
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        user_pw=password,
        owner_pw=password,
        garbage=4,
        deflate=True,
    )
    doc.close()
    return out_buf.getvalue()
