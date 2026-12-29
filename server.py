import base64
import binascii
import hmac
import http.server
import json
import os
import secrets
import sqlite3
import threading
import urllib.parse
import calendar
import xml.etree.ElementTree as ET
from datetime import datetime
from http.cookies import CookieError, SimpleCookie
from pathlib import Path

import db_manager
import family_handover
import investments_register
import tally_income
import tally_live
import tally_sync
import tally_write
from voucher_data import balanced_total, valid_voucher_date, voucher_amount

PORT = 5723
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
COMPANIES_DIR = os.path.join(BASE_DIR, "companies")
ACTIVE_COMPANY_FILE = os.path.join(COMPANIES_DIR, "active_company.json")
TALLY_CONFIG_FILE = os.path.join(COMPANIES_DIR, "tally_config.json")
DB_PATH = os.path.join(BASE_DIR, "esamsara.db")


def read_tally_config():
    defaults = {"tally_exe_path": "", "tally_port": 9000}
    if not os.path.isfile(TALLY_CONFIG_FILE):
        return defaults
    try:
        with open(TALLY_CONFIG_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            return defaults
        return {
            "tally_exe_path": (data.get("tally_exe_path") or "").strip(),
            "tally_port": int(data.get("tally_port") or 9000),
        }
    except Exception:
        return defaults


def save_tally_config(exe_path, port):
    port = tally_live.tally_port(port)
    clean_path = (exe_path or "").strip().strip('"')
    if clean_path and not os.path.isfile(clean_path):
        raise ValueError(f"Tally executable not found: {clean_path}")
    os.makedirs(COMPANIES_DIR, exist_ok=True)
    cfg = {"tally_exe_path": clean_path, "tally_port": port}
    with open(TALLY_CONFIG_FILE, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=2)
    return cfg


def verify_tally_exe_path(port):
    """If a Tally path is configured, confirm the process listening on `port` matches it."""
    cfg = read_tally_config()
    expected = cfg["tally_exe_path"]
    if not expected:
        return
    import subprocess
    ps_cmd = (
        f"$p = (Get-NetTCPConnection -LocalPort {int(port)} -State Listen -ErrorAction SilentlyContinue "
        f"| Select-Object -First 1 -ExpandProperty OwningProcess); "
        f"if ($p) {{ (Get-Process -Id $p -ErrorAction SilentlyContinue).Path }}"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True, text=True, timeout=6,
        )
        running_path = (res.stdout or "").strip()
    except Exception:
        return
    if running_path and os.path.normcase(os.path.abspath(running_path)) != os.path.normcase(os.path.abspath(expected)):
        raise tally_live.TallyConnectionError(
            f"A different Tally is running on port {port} ({running_path}). "
            f"Expected configured Tally: {expected}."
        )
ACTIVE_COMPANY = ""
UI_DIR = os.path.join(BASE_DIR, "ui")


def _safe_company_filename(company_name):
    cleaned = "".join("_" if ch in '<>:"/\\|?*\x00' else ch for ch in (company_name or "").strip())
    cleaned = cleaned.strip(" .")
    if not cleaned:
        raise ValueError("Select a valid Tally company.")
    return f"{cleaned}.db"


def company_db_path(company_name):
    return os.path.join(COMPANIES_DIR, _safe_company_filename(company_name))


def _using_default_db_location():
    folder = os.path.abspath(os.path.dirname(DB_PATH))
    return folder in (os.path.abspath(BASE_DIR), os.path.abspath(COMPANIES_DIR))


def switch_active_company(company_name):
    global DB_PATH, ACTIVE_COMPANY
    clean_name = (company_name or "").strip()
    if not clean_name:
        raise ValueError("Select a valid Tally company.")
    os.makedirs(COMPANIES_DIR, exist_ok=True)
    target = company_db_path(clean_name)
    if not os.path.exists(target):
        # Create an empty schema for Tally-linked companies so Pull mirrors exact Tally masters without extra aliases.
        with db_manager.connect_database(target) as conn:
            db_manager.initialize_schema(conn, seed_defaults=False, assign_voucher_ids=True)
    else:
        db_manager.initialize_database(target)
    DB_PATH = target
    ACTIVE_COMPANY = clean_name
    with open(ACTIVE_COMPANY_FILE, "w", encoding="utf-8") as fh:
        json.dump({"company": clean_name, "db_file": os.path.basename(target)}, fh, ensure_ascii=False, indent=2)
    return {"company": clean_name, "db_file": os.path.basename(target), "db_path": target}


def list_local_companies():
    if not os.path.isdir(COMPANIES_DIR):
        return []
    return sorted(f[:-3] for f in os.listdir(COMPANIES_DIR) if f.lower().endswith(".db"))


def read_nominee_names():
    path = os.path.join(BASE_DIR, "family_members.txt")
    if not os.path.isfile(path):
        return []
    seen = set()
    names = []
    with open(path, "r", encoding="utf-8-sig") as f:
        for raw in f:
            name = raw.strip()
            if not name or name.startswith("#"):
                continue
            key = name.casefold()
            if key not in seen:
                seen.add(key)
                names.append(name)
    return names


def investment_register_path():
    if ACTIVE_COMPANY:
        safe = _safe_company_filename(ACTIVE_COMPANY)[:-3]
        os.makedirs(COMPANIES_DIR, exist_ok=True)
        return Path(COMPANIES_DIR) / f"{safe}.investments.json"
    return Path(DB_PATH).with_suffix(".investments.json")


def handover_meta_path():
    if ACTIVE_COMPANY:
        safe = _safe_company_filename(ACTIVE_COMPANY)[:-3]
        os.makedirs(COMPANIES_DIR, exist_ok=True)
        return str(Path(COMPANIES_DIR) / f"{safe}.handover_meta.json")
    return str(Path(DB_PATH).with_suffix(".handover_meta.json"))


def push_history_path(company_name=None):
    target = (company_name or ACTIVE_COMPANY or "").strip()
    if target:
        safe = _safe_company_filename(target)[:-3]
        os.makedirs(COMPANIES_DIR, exist_ok=True)
        return Path(COMPANIES_DIR) / f"{safe}.push_history.json"
    return Path(DB_PATH).with_suffix(".push_history.json")


def read_push_history(company_name=None):
    path = push_history_path(company_name)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def append_push_history(company_name, res):
    path = push_history_path(company_name)
    history = read_push_history(company_name)
    entry = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "company": res.get("company") or company_name,
        "success": bool(res.get("success")),
        "groups_pushed": res.get("groups_pushed", 0),
        "ledgers_pushed": res.get("ledgers_pushed", 0),
        "vouchers_pushed": res.get("vouchers_pushed", 0),
        "errors": res.get("errors", []),
        "items": res.get("items", []),
    }
    history.insert(0, entry)
    history = history[:100]
    path.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    return entry


def compute_ledger_balances_for_reconcile(conn):
    """Return {ledger_name: abs_closing_balance_Decimal} from the active SQLite DB."""
    from decimal import Decimal
    balances = {}
    rows = conn.execute(
        """
        SELECT l.id, l.name, l.opening_balance, l.opening_balance_type,
               COALESCE(SUM(CASE WHEN e.entry_type = 'Dr' THEN e.amount ELSE -e.amount END), 0) AS net_delta
        FROM ledgers l
        LEFT JOIN voucher_entries e ON e.ledger_id = l.id
        GROUP BY l.id
        """
    ).fetchall()
    for r in rows:
        op = Decimal(str(r["opening_balance"] or 0))
        if (r["opening_balance_type"] or "Dr").upper() == "CR":
            op = -op
        closing_signed = op + Decimal(str(r["net_delta"] or 0))
        balances[r["name"]] = abs(closing_signed).quantize(Decimal("0.01"))
    return balances


def _load_saved_active_company():
    global DB_PATH, ACTIVE_COMPANY
    if not os.path.isfile(ACTIVE_COMPANY_FILE):
        return
    try:
        with open(ACTIVE_COMPANY_FILE, "r", encoding="utf-8") as fh:
            meta = json.load(fh)
        db_file = os.path.basename(meta.get("db_file") or "")
        company = (meta.get("company") or "").strip()
        candidate = os.path.join(COMPANIES_DIR, db_file) if db_file.lower().endswith(".db") else ""
        if candidate and os.path.isfile(candidate):
            DB_PATH = candidate
            ACTIVE_COMPANY = company or db_file[:-3]
    except Exception:
        pass


_load_saved_active_company()
ACTIVITY_LOG_PATH = os.path.join(BASE_DIR, "activity_logs.json")
MAX_ACTIVE_LOGS = 500
LIVE_XML_LIMIT = 32 * 1024 * 1024


def read_activity_logs():
    if not os.path.exists(ACTIVITY_LOG_PATH):
        return []
    try:
        with open(ACTIVITY_LOG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def write_activity_logs(logs):
    with open(ACTIVITY_LOG_PATH, "w", encoding="utf-8") as f:
        json.dump(logs, f, ensure_ascii=False, indent=2)


def log_activity(action, details="", category="info"):
    try:
        logs = read_activity_logs()
        logs.append({
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "action": action,
            "category": category,
            "details": details
        })
        if len(logs) > MAX_ACTIVE_LOGS:
            archive_name = f"activity_logs_archive_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            archive_path = os.path.join(BASE_DIR, archive_name)
            with open(archive_path, "w", encoding="utf-8") as af:
                json.dump(logs[:-100], af, ensure_ascii=False, indent=2)
            logs = logs[-100:]
        write_activity_logs(logs)
    except Exception:
        pass

def get_db():
    return db_manager.connect_database(DB_PATH)

class SamsaraHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=UI_DIR, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        super().end_headers()

    def request_is_local(self):
        return (
            self.headers.get("Host") == self.server.origin.removeprefix("http://")
            and self.headers.get("Origin") in (None, self.server.origin)
            and self.headers.get("Sec-Fetch-Site") in (None, "none", "same-origin")
        )

    def require_session(self, allow_launch=False):
        if not self.request_is_local():
            self.send_error(403, "Open e-Samsara from its local launcher")
            return False

        parsed = urllib.parse.urlsplit(self.path)
        if allow_launch and parsed.path == "/":
            token = urllib.parse.parse_qs(parsed.query).get("launch", [""])[0]
            if token.isascii() and hmac.compare_digest(token, self.server.launch_token):
                self.send_response(303)
                self.send_header("Set-Cookie", f"esamsara_session={self.server.session_token}; "
                                 "Path=/; HttpOnly; SameSite=Strict")
                self.send_header("Location", "/")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                return False

        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except CookieError:
            cookies.clear()
        cookie = cookies.get("esamsara_session")
        if cookie and cookie.value.isascii() and hmac.compare_digest(cookie.value, self.server.session_token):
            return True

        message = "Open e-Samsara from its launcher to start a local session."
        if parsed.path.startswith("/api/"):
            self.send_json({"error": message}, 401)
        else:
            self.send_error(401, message)
        return False

    def log_request(self, code="-", size="-"):
        # The launch credential should not be copied into access logs.
        path = getattr(self, "path", "").split("?", 1)[0]
        self.log_message('"%s %s %s" %s %s', self.command, path,
                         self.request_version, str(code), str(size))

    def do_OPTIONS(self):
        self.send_error(405, "Cross-origin API requests are disabled")

    def do_HEAD(self):
        if self.require_session():
            super().do_HEAD()

    def send_json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        if not self.require_session(allow_launch=True):
            return
        if urllib.parse.urlsplit(self.path).path.startswith("/api/"):
            with self.server.database_lock:
                self.route_get()
        else:
            super().do_GET()

    def route_get(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path.startswith("/api/"):
            conn = None
            try:
                conn = get_db()
                if path == "/api/summary":
                    self.handle_summary(conn, query)
                elif path == "/api/ledgers":
                    self.handle_get_ledgers(conn, query)
                elif path == "/api/groups":
                    self.handle_get_groups(conn)
                elif path == "/api/vouchers":
                    self.handle_get_vouchers(conn, query)
                elif path == "/api/daybook":
                    self.handle_get_daybook(conn, query)
                elif path == "/api/ledger-statement":
                    self.handle_ledger_statement(conn, query)
                elif path == "/api/ledger-monthly-summary":
                    self.handle_ledger_monthly_summary(conn, query)
                elif path == "/api/group-summary":
                    self.handle_group_summary(conn, query)
                elif path == "/api/balance-sheet":
                    self.handle_balance_sheet(conn, query)
                elif path == "/api/cash-balance":
                    self.handle_get_cash_balance(conn, query)
                elif path == "/api/cash-verifications":
                    self.handle_get_cash_verifications(conn, query)
                elif path == "/api/cash-bank-summary":
                    self.handle_cash_bank_summary(conn)
                elif path == "/api/investments":
                    self.handle_get_investments(conn)
                elif path == "/api/investments/export-csv":
                    self.handle_export_investments_csv(conn)
                elif path == "/api/budgets":
                    self.handle_get_budgets(conn, query)
                elif path == "/api/recurring":
                    self.handle_get_recurring(conn)
                elif path == "/api/recurring/export-csv":
                    self.handle_export_recurring_csv(conn)
                elif path == "/api/projections":
                    self.handle_get_projections(conn, query)
                elif path == "/api/projections/export-csv":
                    self.handle_export_projections_csv(conn)
                elif path == "/api/projections/actual-vs-projected":
                    self.handle_projections_actual_vs_projected(conn, query)
                elif path == "/api/search":
                    self.handle_global_search(conn, query)
                elif path == "/api/monthly-pnl":
                    self.handle_monthly_pnl(conn, query)
                elif path == "/api/next-voucher-number":
                    self.handle_get_next_voucher_number(conn, query)
                elif path == "/api/voucher":
                    self.handle_get_single_voucher(conn, query)
                elif path == "/api/available-xml-files":
                    self.handle_get_xml_files()
                elif path == "/api/backup/export/tally-xml":
                    self.handle_export_tally_xml(query)
                elif path == "/api/backup/export/csv":
                    self.handle_export_csv()
                elif path == "/api/backup/export/db":
                    self.handle_export_db()
                elif path == "/api/backup/export/mobile-masters":
                    self.handle_export_mobile_masters(conn)
                elif path == "/api/backup/handover/meta":
                    self.handle_get_handover_meta()
                elif path == "/api/backup/export/handover-viewer":
                    self.handle_export_handover_viewer()
                elif path == "/api/logs":
                    self.handle_get_logs()
                elif path == "/api/logs/export":
                    self.handle_export_logs()
                elif path == "/api/tally-live/pending":
                    self.send_json(tally_sync.pending_push_counts(conn))
                elif path == "/api/tally-live/active-company":
                    self.send_json({
                        "company": ACTIVE_COMPANY,
                        "db_file": os.path.basename(DB_PATH),
                        "companies": list_local_companies(),
                    })
                elif path == "/api/tally-live/config":
                    cfg = read_tally_config()
                    cfg["exists"] = bool(cfg["tally_exe_path"]) and os.path.isfile(cfg["tally_exe_path"])
                    self.send_json(cfg)
                elif path == "/api/tally-live/push-history":
                    self.send_json({"company": ACTIVE_COMPANY, "history": read_push_history()})
                elif path == "/api/inv-register":
                    reg = investments_register.read_register(investment_register_path())
                    view = investments_register.register_view(reg)
                    balances = compute_ledger_balances_for_reconcile(conn)
                    view["reconciliation"] = investments_register.reconcile_balances(reg, balances)
                    view["nominees"] = read_nominee_names()
                    view["company"] = ACTIVE_COMPANY or os.path.basename(DB_PATH)
                    self.send_json(view)
                else:
                    self.send_json({"error": "Endpoint not found"}, 404)
            except Exception as e:
                self.send_json({"error": str(e)}, 500)
            finally:
                if conn is not None:
                    conn.close()
            return

    def do_POST(self):
        if not self.require_session():
            return
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path == "/api/tally-live/open-xml":
            self.handle_open_tally_xml()
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length < 0:
                raise ValueError("Negative content length")
            raw_data = self.rfile.read(length)
            data = json.loads(raw_data) if raw_data else {}
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object")
        except (ValueError, UnicodeError):
            self.send_json({"error": "Expected a valid JSON request body"}, 400)
            return
        if path in ("/api/tally-live/companies", "/api/tally-live/preview", "/api/tally-live/chart",
                    "/api/tally-live/day-book", "/api/tally-live/income-expenditure"):
            self.handle_live_tally_read(path, data)
            return
        with self.server.database_lock:
            self.route_post(path, data)

    def route_post(self, path, data):
        if path.startswith("/api/"):
            conn = None
            try:
                conn = get_db()
                if path == "/api/vouchers":
                    self.handle_create_voucher(conn, data)
                elif path == "/api/vouchers/update":
                    self.handle_update_voucher(conn, data)
                elif path == "/api/vouchers/delete":
                    self.handle_delete_voucher(conn, data)
                elif path == "/api/vouchers/bulk-delete":
                    self.handle_bulk_delete_vouchers(conn, data)
                elif path == "/api/backup/export/tally-xml-selected":
                    self.handle_export_tally_xml_selected(data)
                elif path == "/api/logs/clear":
                    self.handle_clear_logs(data)
                elif path == "/api/vouchers/bulk":
                    self.handle_create_bulk_vouchers(conn, data)
                elif path == "/api/ledgers":
                    self.handle_create_ledger(conn, data)
                elif path == "/api/ledgers/update":
                    self.handle_update_ledger(conn, data)
                elif path == "/api/ledgers/delete":
                    self.handle_delete_ledger(conn, data)
                elif path == "/api/ledgers/bulk-manage":
                    self.handle_bulk_manage_ledgers(conn, data)
                elif path == "/api/groups":
                    self.handle_create_group(conn, data)
                elif path == "/api/groups/update":
                    self.handle_update_group(conn, data)
                elif path == "/api/groups/delete":
                    self.handle_delete_group(conn, data)
                elif path == "/api/groups/bulk-manage":
                    self.handle_bulk_manage_groups(conn, data)
                elif path == "/api/cash-verifications":
                    self.handle_save_cash_verification(conn, data)
                elif path == "/api/cash-verifications/delete":
                    self.handle_delete_cash_verification(conn, data)
                elif path == "/api/investments":
                    self.handle_save_investment(conn, data)
                elif path == "/api/investments/delete":
                    self.handle_delete_investment(conn, data)
                elif path == "/api/investments/import-csv":
                    self.handle_import_investments_csv(conn, data)
                elif path == "/api/budgets":
                    self.handle_save_budget(conn, data)
                elif path == "/api/budgets/delete":
                    self.handle_delete_budget(conn, data)
                elif path == "/api/recurring":
                    self.handle_save_recurring(conn, data)
                elif path == "/api/recurring/delete":
                    self.handle_delete_recurring(conn, data)
                elif path == "/api/recurring/execute":
                    self.handle_execute_recurring(conn, data)
                elif path == "/api/recurring/toggle-status":
                    self.handle_toggle_recurring_status(conn, data)
                elif path == "/api/recurring/import-csv":
                    self.handle_import_recurring_csv(conn, data)
                elif path == "/api/projections/save":
                    self.handle_save_projection_item(conn, data)
                elif path == "/api/projections/update-cell":
                    self.handle_update_projection_cell(conn, data)
                elif path == "/api/projections/delete":
                    self.handle_delete_projection_item(conn, data)
                elif path == "/api/projections/import-csv":
                    self.handle_import_projections_csv(conn, data)
                elif path == "/api/projections/sync-from-investments":
                    self.handle_sync_projections_from_investments(conn)
                elif path == "/api/backup/auto":
                    self.handle_auto_backup(conn)
                elif path == "/api/backup/handover/snapshot":
                    self.handle_build_handover_snapshot(conn, data)
                elif path == "/api/backup/handover/save-to-folder":
                    self.handle_save_handover_to_folder(data)
                elif path == "/api/backup/handover/export-pdf":
                    self.handle_export_handover_pdf(conn, data)
                elif path == "/api/masters/sync-tally":
                    self.handle_sync_tally_masters(conn, data)
                elif path == "/api/tally-live/import":
                    self.handle_live_tally_import(conn, data)
                elif path == "/api/tally-live/sync":
                    conn.close()
                    conn = None
                    self.handle_live_tally_sync(data)
                elif path == "/api/tally-live/push":
                    conn.close()
                    conn = None
                    self.handle_live_tally_push(data)
                elif path == "/api/tally-live/compare":
                    conn.close()
                    conn = None
                    self.handle_live_tally_compare(data)
                elif path == "/api/tally-live/select-company":
                    conn.close()
                    conn = None
                    self.handle_live_tally_select_company(data)
                elif path == "/api/tally-live/config":
                    conn.close()
                    conn = None
                    self.handle_live_tally_save_config(data)
                elif path == "/api/tally-live/launch":
                    conn.close()
                    conn = None
                    self.handle_live_tally_launch()
                elif path == "/api/inv-register/import-csv":
                    self.handle_inv_register_import_csv(conn, data)
                elif path == "/api/inv-register/investment":
                    self.handle_inv_register_upsert_investment(conn, data)
                elif path == "/api/inv-register/event":
                    self.handle_inv_register_upsert_event(conn, data)
                elif path == "/api/inv-register/event/delete":
                    self.handle_inv_register_delete_event(conn, data)
                elif path == "/api/inv-register/sync-notes":
                    self.handle_inv_register_sync_notes(conn, data)
                elif path in (
                    "/api/tally-live/groups/create",
                    "/api/tally-live/groups/alter",
                    "/api/tally-live/groups/delete",
                    "/api/tally-live/ledgers/create",
                    "/api/tally-live/ledgers/alter",
                    "/api/tally-live/ledgers/delete",
                    "/api/tally-live/vouchers/push",
                ):
                    self.handle_live_tally_master_write(conn, path, data)
                elif path == "/api/sync-xml":
                    self.handle_sync_xml(data)
                elif path in ("/api/backup/import-xml", "/api/backup/import-file"):
                    self.handle_import_uploaded_xml(data)
                elif path == "/api/backup/restore-db":
                    self.handle_restore_db(data)
                elif path == "/api/backup/erase-db":
                    self.handle_erase_db(data)
                else:
                    self.send_json({"error": "Endpoint not found"}, 404)
            except Exception as e:
                self.send_json({"error": str(e)}, 500)
            finally:
                if conn is not None:
                    conn.close()
            return

        self.send_json({"error": "Not Found"}, 404)

    # --- API Handlers ---

    def handle_summary(self, conn, query=None):
        if query is None:
            query = {}
        include_opening = query.get("include_opening", ["false"])[0].lower() in ["true", "1", "yes"]

        cur = conn.cursor()
        cur.execute("SELECT count(*) as total_vouchers, min(date) as min_date, max(date) as max_date FROM vouchers")
        stats = dict(cur.fetchone())

        # Cash in hand
        cur.execute("SELECT COALESCE(SUM(CASE WHEN opening_balance_type = 'Dr' THEN opening_balance ELSE -opening_balance END), 0.0) FROM ledgers l JOIN groups g ON l.group_id = g.id WHERE g.name = 'Cash-in-hand'")
        cash_op = float(cur.fetchone()[0] or 0.0)

        cur.execute("SELECT COALESCE(SUM(CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END), 0.0) FROM voucher_entries ve JOIN ledgers l ON ve.ledger_id = l.id JOIN groups g ON l.group_id = g.id WHERE g.name = 'Cash-in-hand'")
        cash_vch = float(cur.fetchone()[0] or 0.0)

        # Bank Accounts
        cur.execute("SELECT COALESCE(SUM(CASE WHEN opening_balance_type = 'Dr' THEN opening_balance ELSE -opening_balance END), 0.0) FROM ledgers l JOIN groups g ON l.group_id = g.id WHERE g.name = 'Bank Accounts'")
        bank_op = float(cur.fetchone()[0] or 0.0)

        cur.execute("SELECT COALESCE(SUM(CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END), 0.0) FROM voucher_entries ve JOIN ledgers l ON ve.ledger_id = l.id JOIN groups g ON l.group_id = g.id WHERE g.name = 'Bank Accounts'")
        bank_vch = float(cur.fetchone()[0] or 0.0)

        # Deposits & Investments
        dep_groups = ('Deposits & Savings', 'Investments', 'Deposits (Asset)', 'BANK FD', 'KGB-FD', 'SBI-FD', 'DFWA', 'LIC', 'POST OFFICE', 'Others')
        placeholders = ','.join('?' for _ in dep_groups)

        cur.execute(f"SELECT COALESCE(SUM(CASE WHEN opening_balance_type = 'Dr' THEN opening_balance ELSE -opening_balance END), 0.0) FROM ledgers l JOIN groups g ON l.group_id = g.id WHERE g.name IN ({placeholders})", dep_groups)
        dep_op = float(cur.fetchone()[0] or 0.0)

        cur.execute(f"SELECT COALESCE(SUM(CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END), 0.0) FROM voucher_entries ve JOIN ledgers l ON ve.ledger_id = l.id JOIN groups g ON l.group_id = g.id WHERE g.name IN ({placeholders})", dep_groups)
        dep_vch = float(cur.fetchone()[0] or 0.0)

        cash_bal = round((cash_op + cash_vch) if include_opening else cash_vch, 2)
        bank_bal = round((bank_op + bank_vch) if include_opening else bank_vch, 2)
        liquid_bal = round(cash_bal + bank_bal, 2)
        deposit_bal = round((dep_op + dep_vch) if include_opening else dep_vch, 2)

        # Month Income & Expenses
        cur.execute("SELECT strftime('%Y-%m', COALESCE(max(date), CURRENT_DATE)) FROM vouchers")
        latest_month = cur.fetchone()[0] or datetime.now().strftime("%Y-%m")

        cur.execute("""
            SELECT
                COALESCE(SUM(CASE WHEN g.nature = 'Income' THEN (CASE WHEN ve.entry_type = 'Cr' THEN ve.amount ELSE -ve.amount END) ELSE 0 END), 0.0) as inc,
                COALESCE(SUM(CASE WHEN g.nature = 'Expenses' THEN (CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END) ELSE 0 END), 0.0) as exp
            FROM voucher_entries ve
            JOIN vouchers v ON ve.voucher_id = v.id
            JOIN ledgers l ON ve.ledger_id = l.id
            JOIN groups g ON l.group_id = g.id
            WHERE strftime('%Y-%m', v.date) = ?
        """, (latest_month,))
        month_row = cur.fetchone()
        m_inc = month_row["inc"] or 0.0
        m_exp = month_row["exp"] or 0.0

        # Active Bank & Cash Accounts (non-zero balance & active in last 6 months)
        cur.execute("""
            SELECT l.id, l.name,
                   (COALESCE((CASE WHEN l.opening_balance_type = 'Dr' THEN l.opening_balance ELSE -l.opening_balance END), 0.0) +
                    COALESCE(SUM(CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END), 0.0)) as balance,
                   MAX(v.date) as last_txn_date
            FROM ledgers l
            JOIN groups g ON l.group_id = g.id
            LEFT JOIN voucher_entries ve ON l.id = ve.ledger_id
            LEFT JOIN vouchers v ON ve.voucher_id = v.id
            WHERE g.name IN ('Bank Accounts', 'Cash-in-hand')
            GROUP BY l.id
            HAVING abs(balance) > 0.005 AND last_txn_date >= date('now', '-6 months')
            ORDER BY balance DESC
        """)
        top_banks = [dict(r) for r in cur.fetchall()]
        for b in top_banks:
            b["balance"] = round(b["balance"], 2)
            b["abs_balance"] = abs(b["balance"])
            b["balance_type"] = "Dr" if b["balance"] >= 0 else "Cr"

        # Recent Vouchers
        cur.execute("""
            SELECT v.id, v.voucher_number, v.voucher_type, v.date, v.total_amount,
                   pl.name as party_ledger_name, v.narration
            FROM vouchers v
            LEFT JOIN ledgers pl ON v.party_ledger_id = pl.id
            ORDER BY v.date DESC, v.id DESC
            LIMIT 6
        """)
        recent_vouchers = [dict(r) for r in cur.fetchall()]

        stats["include_opening_balances"] = include_opening
        stats["cash_balance"] = round(cash_bal, 2)
        stats["bank_balance"] = round(bank_bal, 2)
        stats["deposit_balance"] = round(deposit_bal, 2)
        stats["total_liquid"] = round(cash_bal + bank_bal, 2)
        stats["latest_month"] = latest_month
        stats["month_income"] = round(m_inc, 2)
        stats["month_expense"] = round(m_exp, 2)
        stats["month_savings"] = round(m_inc - m_exp, 2)
        stats["top_banks"] = top_banks
        stats["recent_vouchers"] = recent_vouchers
        self.send_json(stats)

    def handle_get_ledgers(self, conn, query):
        group_filter = query.get("group", [None])[0]
        cur = conn.cursor()

        sql = """
        SELECT l.id, l.name, l.group_id, g.name as group_name, g.nature,
               l.opening_balance, l.opening_balance_type,
               (COALESCE((CASE WHEN l.opening_balance_type = 'Dr' THEN l.opening_balance ELSE -l.opening_balance END), 0.0) +
                COALESCE(SUM(CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END), 0.0)) as balance,
               (SELECT COUNT(*) FROM voucher_entries WHERE ledger_id = l.id) as voucher_count
        FROM ledgers l
        JOIN groups g ON l.group_id = g.id
        LEFT JOIN voucher_entries ve ON l.id = ve.ledger_id
        """
        params = []
        if group_filter:
            sql += " WHERE g.name = ? "
            params.append(group_filter)

        sql += " GROUP BY l.id ORDER BY l.name ASC"
        cur.execute(sql, params)
        rows = [dict(r) for r in cur.fetchall()]
        for r in rows:
            r["balance"] = round(r["balance"], 2)
            r["balance_type"] = "Dr" if r["balance"] >= 0 else "Cr"
            r["abs_balance"] = abs(r["balance"])
        self.send_json(rows)

    def handle_get_groups(self, conn):
        cur = conn.cursor()
        cur.execute("""
            SELECT g.id, g.name, g.nature, g.parent_id, p.name as parent_name,
                   (SELECT COUNT(*) FROM ledgers l WHERE l.group_id = g.id) as ledger_count,
                   (SELECT COUNT(*) FROM groups cg WHERE cg.parent_id = g.id) as child_group_count
            FROM groups g
            LEFT JOIN groups p ON g.parent_id = p.id
            ORDER BY g.nature, g.name
        """)
        rows = [dict(r) for r in cur.fetchall()]
        self.send_json(rows)

    def handle_get_vouchers(self, conn, query):
        vtype = query.get("type", [None])[0]
        limit = int(query.get("limit", [50])[0])
        search = query.get("q", [None])[0]

        sql = """
        SELECT v.id, v.voucher_number, v.voucher_type, v.date, v.narration, v.total_amount,
               pl.name as party_ledger_name
        FROM vouchers v
        LEFT JOIN ledgers pl ON v.party_ledger_id = pl.id
        WHERE 1=1
        """
        params = []
        if vtype:
            sql += " AND v.voucher_type = ?"
            params.append(vtype)
        if search:
            sql += " AND (v.narration LIKE ? OR pl.name LIKE ?)"
            params.extend([f"%{search}%", f"%{search}%"])

        sql += " ORDER BY v.date DESC, v.id DESC LIMIT ?"
        params.append(limit)

        cur = conn.cursor()
        cur.execute(sql, params)
        vouchers = [dict(r) for r in cur.fetchall()]

        # Attach entries for each voucher
        v_ids = [v["id"] for v in vouchers]
        if v_ids:
            placeholders = ",".join("?" for _ in v_ids)
            cur.execute(f"""
                SELECT ve.voucher_id, ve.ledger_id, l.name as ledger_name, ve.amount, ve.entry_type
                FROM voucher_entries ve
                JOIN ledgers l ON ve.ledger_id = l.id
                WHERE ve.voucher_id IN ({placeholders})
                ORDER BY ve.id ASC
            """, v_ids)
            entries_by_v = {}
            for erow in cur.fetchall():
                ed = dict(erow)
                entries_by_v.setdefault(ed["voucher_id"], []).append(ed)

            for v in vouchers:
                v["entries"] = entries_by_v.get(v["id"], [])

        self.send_json(vouchers)

    def handle_get_daybook(self, conn, query):
        date_str = query.get("date", [datetime.now().strftime("%Y-%m-%d")])[0]
        cur = conn.cursor()
        cur.execute("""
            SELECT v.id, v.voucher_number, v.voucher_type, v.date, v.narration, v.total_amount,
                   v.created_at, pl.name as party_ledger_name
            FROM vouchers v
            LEFT JOIN ledgers pl ON v.party_ledger_id = pl.id
            WHERE v.date = ?
            ORDER BY v.id ASC
        """, (date_str,))
        vouchers = [dict(r) for r in cur.fetchall()]

        v_ids = [v["id"] for v in vouchers]
        if v_ids:
            placeholders = ",".join("?" for _ in v_ids)
            cur.execute(f"""
                SELECT ve.voucher_id, ve.ledger_id, l.name as ledger_name, ve.amount, ve.entry_type
                FROM voucher_entries ve
                JOIN ledgers l ON ve.ledger_id = l.id
                WHERE ve.voucher_id IN ({placeholders})
                ORDER BY ve.id ASC
            """, v_ids)
            entries_by_v = {}
            for erow in cur.fetchall():
                ed = dict(erow)
                entries_by_v.setdefault(ed["voucher_id"], []).append(ed)

            for v in vouchers:
                v["entries"] = entries_by_v.get(v["id"], [])

        self.send_json({"date": date_str, "vouchers": vouchers})

    def handle_cash_bank_summary(self, conn):
        cur = conn.cursor()
        cur.execute("""
            SELECT l.id, l.name, g.name as group_name,
                   (COALESCE((CASE WHEN l.opening_balance_type = 'Dr' THEN l.opening_balance ELSE -l.opening_balance END), 0.0) +
                    COALESCE(SUM(CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END), 0.0)) as balance
            FROM ledgers l
            JOIN groups g ON l.group_id = g.id
            LEFT JOIN voucher_entries ve ON l.id = ve.ledger_id
            WHERE g.name IN ('Bank Accounts', 'Cash-in-hand')
            GROUP BY l.id
            ORDER BY g.name, l.name
        """)
        rows = [dict(r) for r in cur.fetchall()]
        for r in rows:
            r["balance"] = round(r["balance"], 2)
            r["balance_type"] = "Dr" if r["balance"] >= 0 else "Cr"
            r["abs_balance"] = abs(r["balance"])
        self.send_json(rows)

    def handle_ledger_statement(self, conn, query):
        ledger_id = int(query.get("ledger_id", [0])[0])
        from_date = query.get("from_date", ["2023-01-01"])[0]
        to_date = query.get("to_date", ["2099-12-31"])[0]

        cur = conn.cursor()
        cur.execute("SELECT l.id, l.name, g.name as group_name, g.nature, l.opening_balance, l.opening_balance_type FROM ledgers l JOIN groups g ON l.group_id = g.id WHERE l.id = ?", (ledger_id,))
        l_info = cur.fetchone()
        if not l_info:
            self.send_json({"error": "Ledger not found"}, 404)
            return
        l_dict = dict(l_info)

        base_op = float(l_dict.get("opening_balance") or 0.0)
        if l_dict.get("opening_balance_type") == "Cr":
            base_op = -base_op

        # Opening balance before from_date (base opening balance + vouchers prior to from_date)
        cur.execute("""
            SELECT COALESCE(SUM(CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END), 0.0) as prior_bal
            FROM voucher_entries ve
            JOIN vouchers v ON ve.voucher_id = v.id
            WHERE ve.ledger_id = ? AND v.date < ?
        """, (ledger_id, from_date))
        prior_bal = float(cur.fetchone()["prior_bal"] or 0.0)
        op_bal = round(base_op + prior_bal, 2)

        # Transactions in range
        cur.execute("""
            SELECT v.id as voucher_id, v.voucher_number, v.voucher_type, v.date, v.narration,
                   v.created_at, ve.amount, ve.entry_type,
                   (SELECT GROUP_CONCAT(l2.name, ', ') 
                    FROM voucher_entries ve2 
                    JOIN ledgers l2 ON ve2.ledger_id = l2.id 
                    WHERE ve2.voucher_id = v.id AND ve2.ledger_id != ve.ledger_id) as particulars
            FROM voucher_entries ve
            JOIN vouchers v ON ve.voucher_id = v.id
            WHERE ve.ledger_id = ? AND v.date >= ? AND v.date <= ?
            ORDER BY v.date ASC, v.id ASC
        """, (ledger_id, from_date, to_date))
        txs = [dict(r) for r in cur.fetchall()]

        running_bal = op_bal
        for t in txs:
            if t["entry_type"] == "Dr":
                running_bal += t["amount"]
            else:
                running_bal -= t["amount"]
            t["running_balance"] = round(running_bal, 2)
            t["balance_type"] = "Dr" if running_bal >= 0 else "Cr"
            t["abs_running_balance"] = abs(round(running_bal, 2))

        self.send_json({
            "ledger": l_dict,
            "opening_balance": op_bal,
            "opening_balance_type": "Dr" if op_bal >= 0 else "Cr",
            "abs_opening_balance": abs(op_bal),
            "transactions": txs,
            "closing_balance": round(running_bal, 2),
            "closing_balance_type": "Dr" if running_bal >= 0 else "Cr",
            "abs_closing_balance": abs(round(running_bal, 2))
        })

    def handle_ledger_monthly_summary(self, conn, query):
        ledger_id = int(query.get("ledger_id", [0])[0])
        from_date = query.get("from_date", ["2026-01-01"])[0]
        to_date = query.get("to_date", ["2026-12-31"])[0]
        if not valid_voucher_date(from_date) or not valid_voucher_date(to_date) or from_date > to_date:
            self.send_json({"error": "Enter a valid date range."}, 400)
            return

        cur = conn.cursor()
        cur.execute("SELECT l.id, l.name, g.name as group_name, g.nature, l.opening_balance, l.opening_balance_type FROM ledgers l JOIN groups g ON l.group_id = g.id WHERE l.id = ?", (ledger_id,))
        l_info = cur.fetchone()
        if not l_info:
            self.send_json({"error": "Ledger not found"}, 404)
            return
        l_dict = dict(l_info)

        base_op = float(l_dict.get("opening_balance") or 0.0)
        if l_dict.get("opening_balance_type") == "Cr":
            base_op = -base_op

        # Opening balance before from_date
        cur.execute("""
            SELECT COALESCE(SUM(CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END), 0.0) as prior_bal
            FROM voucher_entries ve
            JOIN vouchers v ON ve.voucher_id = v.id
            WHERE ve.ledger_id = ? AND v.date < ?
        """, (ledger_id, from_date))
        prior_bal = float(cur.fetchone()["prior_bal"] or 0.0)
        op_bal = round(base_op + prior_bal, 2)

        # Monthly Dr/Cr and voucher counts within date range
        cur.execute("""
            SELECT 
                strftime('%Y-%m', v.date) as month_str,
                COALESCE(SUM(CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE 0.0 END), 0.0) as dr_total,
                COALESCE(SUM(CASE WHEN ve.entry_type = 'Cr' THEN ve.amount ELSE 0.0 END), 0.0) as cr_total,
                COUNT(DISTINCT v.id) as voucher_count
            FROM voucher_entries ve
            JOIN vouchers v ON ve.voucher_id = v.id
            WHERE ve.ledger_id = ? AND v.date >= ? AND v.date <= ?
            GROUP BY strftime('%Y-%m', v.date)
            ORDER BY month_str ASC
        """, (ledger_id, from_date, to_date))
        monthly_map = {r["month_str"]: dict(r) for r in cur.fetchall()}

        start_dt = datetime.strptime(from_date, "%Y-%m-%d")
        end_dt = datetime.strptime(to_date, "%Y-%m-%d")

        curr_y = start_dt.year
        curr_m = start_dt.month
        end_y = end_dt.year
        end_m = end_dt.month

        running_bal = op_bal
        tot_dr = 0.0
        tot_cr = 0.0
        months_summary = []

        while (curr_y < end_y) or (curr_y == end_y and curr_m <= end_m):
            m_key = f"{curr_y:04d}-{curr_m:02d}"
            m_name = calendar.month_name[curr_m]
            row_data = monthly_map.get(m_key, {})
            dr = float(row_data.get("dr_total", 0.0))
            cr = float(row_data.get("cr_total", 0.0))
            v_count = int(row_data.get("voucher_count", 0))

            running_bal = round(running_bal + dr - cr, 2)
            tot_dr = round(tot_dr + dr, 2)
            tot_cr = round(tot_cr + cr, 2)

            _, last_day = calendar.monthrange(curr_y, curr_m)
            m_from = max(from_date, f"{curr_y:04d}-{curr_m:02d}-01")
            m_to = min(to_date, f"{curr_y:04d}-{curr_m:02d}-{last_day:02d}")

            months_summary.append({
                "month_key": m_key,
                "month_name": m_name,
                "year": curr_y,
                "from_date": m_from,
                "to_date": m_to,
                "debit": dr,
                "credit": cr,
                "closing_balance": running_bal,
                "closing_balance_type": "Dr" if running_bal >= 0 else "Cr",
                "abs_closing_balance": abs(running_bal),
                "voucher_count": v_count
            })

            if curr_m == 12:
                curr_y += 1
                curr_m = 1
            else:
                curr_m += 1

        self.send_json({
            "ledger": l_dict,
            "period": {
                "from_date": from_date,
                "to_date": to_date
            },
            "opening_balance": op_bal,
            "opening_balance_type": "Dr" if op_bal >= 0 else "Cr",
            "abs_opening_balance": abs(op_bal),
            "months": months_summary,
            "totals": {
                "debit": tot_dr,
                "credit": tot_cr,
                "closing_balance": round(running_bal, 2),
                "closing_balance_type": "Dr" if running_bal >= 0 else "Cr",
                "abs_closing_balance": abs(round(running_bal, 2))
            }
        })


    def handle_balance_sheet(self, conn, query):
        """Return a classic Tally-style Balance Sheet (Liabilities vs Assets + P&L) as of `to_date`."""
        to_date = (query.get("to_date", [""])[0] or "").strip()
        if not valid_voucher_date(to_date):
            to_date = "2099-12-31"

        cur = conn.cursor()
        group_rows = cur.execute("SELECT id, name, nature, parent_id FROM groups ORDER BY name").fetchall()
        groups = {r["id"]: dict(r) for r in group_rows}

        # Compute signed closing balance (Dr positive, Cr negative) for every ledger up to to_date.
        ledger_rows = cur.execute(
            """
            SELECT l.id, l.name, l.group_id, l.opening_balance, l.opening_balance_type,
                   COALESCE(SUM(CASE WHEN v.id IS NOT NULL THEN
                       (CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END)
                   ELSE 0.0 END), 0.0) AS net_delta
            FROM ledgers l
            LEFT JOIN voucher_entries ve ON ve.ledger_id = l.id
            LEFT JOIN vouchers v ON v.id = ve.voucher_id AND v.date <= ?
            GROUP BY l.id
            ORDER BY l.name
            """,
            (to_date,),
        ).fetchall()

        def root_group_id(gid):
            seen = set()
            curr = gid
            while curr in groups and curr not in seen:
                seen.add(curr)
                parent_id = groups[curr]["parent_id"]
                if not parent_id or parent_id not in groups:
                    return curr
                curr = parent_id
            return gid

        root_totals = {}
        root_children = {}
        total_income = 0.0
        total_expense = 0.0

        for lr in ledger_rows:
            op = float(lr["opening_balance"] or 0.0)
            if (lr["opening_balance_type"] or "Dr").upper() == "CR":
                op = -op
            signed = round(op + float(lr["net_delta"] or 0.0), 2)
            gid = lr["group_id"]
            grp = groups.get(gid)
            if not grp:
                continue
            nature = grp["nature"]
            if nature == "Income":
                total_income += -signed
                continue
            if nature == "Expenses":
                total_expense += signed
                continue
            if abs(signed) < 0.005:
                continue
            rid = root_group_id(gid)
            root_totals[rid] = round(root_totals.get(rid, 0.0) + signed, 2)
            sub_name = grp["name"]
            bucket = root_children.setdefault(rid, {})
            sub_entry = bucket.setdefault(sub_name, {"group_id": gid, "name": sub_name, "signed": 0.0, "ledgers": []})
            sub_entry["signed"] = round(sub_entry["signed"] + signed, 2)
            sub_entry["ledgers"].append({
                "id": lr["id"],
                "name": lr["name"],
                "signed": signed,
            })

        liabilities = []
        assets = []
        for rid, signed_sum in sorted(root_totals.items(), key=lambda kv: groups[kv[0]]["name"].casefold()):
            if abs(signed_sum) < 0.005:
                continue
            rgrp = groups[rid]
            nature = rgrp["nature"]
            sign_factor = -1.0 if nature == "Liabilities" else 1.0
            amount = round(signed_sum * sign_factor, 2)
            children = []
            for sub in sorted(root_children.get(rid, {}).values(), key=lambda s: s["name"].casefold()):
                sub_amt = round(sub["signed"] * sign_factor, 2)
                if abs(sub_amt) < 0.005:
                    continue
                led_list = [
                    {"id": ld["id"], "name": ld["name"], "amount": round(ld["signed"] * sign_factor, 2)}
                    for ld in sub["ledgers"]
                    if abs(ld["signed"]) >= 0.005
                ]
                children.append({
                    "group_id": sub["group_id"],
                    "name": sub["name"],
                    "amount": sub_amt,
                    "ledgers": led_list,
                })
            entry = {
                "group_id": rid,
                "name": rgrp["name"],
                "amount": amount,
                "children": children,
            }
            if nature == "Liabilities":
                liabilities.append(entry)
            else:
                assets.append(entry)

        # Sort Assets: Investments before Current Assets (classic Tally order requested by user).
        asset_order = {"investments": 0, "current assets": 1, "fixed assets": 2}
        assets.sort(key=lambda item: (asset_order.get(item["name"].casefold(), 5), item["name"].casefold()))
        # Inside Current Assets: Cash-in-hand before Bank Accounts.
        ca_order = {"cash-in-hand": 0, "bank accounts": 1}
        for item in assets:
            if item["name"].casefold() == "current assets":
                item["children"].sort(key=lambda sub: (ca_order.get(sub["name"].casefold(), 5), sub["name"].casefold()))

        # Current Period Profit & Loss (Income - Expenses)
        current_pnl = round(total_income - total_expense, 2)
        if abs(current_pnl) >= 0.005:
            if current_pnl >= 0:
                liabilities.append({
                    "group_id": None,
                    "name": "Profit & Loss A/c (Current Period)",
                    "amount": current_pnl,
                    "children": [],
                    "is_pnl": True,
                })
            else:
                assets.append({
                    "group_id": None,
                    "name": "Profit & Loss A/c (Deficit)",
                    "amount": abs(current_pnl),
                    "children": [],
                    "is_pnl": True,
                })

        liab_total = round(sum(item["amount"] for item in liabilities), 2)
        asset_total = round(sum(item["amount"] for item in assets), 2)
        diff = round(asset_total - liab_total, 2)
        if abs(diff) >= 0.01:
            if diff > 0:
                liabilities.append({
                    "group_id": None,
                    "name": "Diff. in Opening Balances",
                    "amount": diff,
                    "children": [],
                    "is_diff": True,
                })
                liab_total = round(liab_total + diff, 2)
            else:
                assets.append({
                    "group_id": None,
                    "name": "Diff. in Opening Balances",
                    "amount": abs(diff),
                    "children": [],
                    "is_diff": True,
                })
                asset_total = round(asset_total + abs(diff), 2)

        self.send_json({
            "as_of": to_date,
            "liabilities": liabilities,
            "assets": assets,
            "liabilities_total": liab_total,
            "assets_total": asset_total,
            "current_pnl": current_pnl,
            "total_income": round(total_income, 2),
            "total_expense": round(total_expense, 2),
            "difference": diff,
        })

    def handle_group_summary(self, conn, query):
        group_id_param = query.get("group_id", [None])[0]
        group_id = int(group_id_param) if group_id_param and group_id_param != "0" else None
        from_date = query.get("from_date", ["2026-01-01"])[0]
        to_date = query.get("to_date", ["2026-12-31"])[0]
        detailed = query.get("detailed", ["0"])[0] == "1"

        cur = conn.cursor()

        def get_descendant_group_ids(gid):
            return [r[0] for r in cur.execute("""
                WITH RECURSIVE descendants(id) AS (
                    SELECT ?
                    UNION
                    SELECT g.id FROM groups g JOIN descendants d ON g.parent_id = d.id
                )
                SELECT id FROM descendants
            """, (gid,))]

        def get_ledger_balances(l_row):
            base_op = float(l_row["opening_balance"] or 0.0)
            if l_row["opening_balance_type"] == "Cr":
                base_op = -base_op

            cur.execute("""
                SELECT COALESCE(SUM(CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END), 0.0) as prior
                FROM voucher_entries ve JOIN vouchers v ON ve.voucher_id = v.id
                WHERE ve.ledger_id = ? AND v.date < ?
            """, (l_row["id"], from_date))
            prior = float(cur.fetchone()["prior"] or 0.0)
            op_bal = base_op + prior

            cur.execute("""
                SELECT 
                    COALESCE(SUM(CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE 0.0 END), 0.0) as dr,
                    COALESCE(SUM(CASE WHEN ve.entry_type = 'Cr' THEN ve.amount ELSE 0.0 END), 0.0) as cr
                FROM voucher_entries ve JOIN vouchers v ON ve.voucher_id = v.id
                WHERE ve.ledger_id = ? AND v.date >= ? AND v.date <= ?
            """, (l_row["id"], from_date, to_date))
            txn = cur.fetchone()
            dr = float(txn["dr"])
            cr = float(txn["cr"])
            cl_bal = op_bal + dr - cr

            return {
                "id": l_row["id"],
                "name": l_row["name"],
                "group_id": l_row["group_id"],
                "opening_balance": round(abs(op_bal), 2),
                "opening_balance_type": "Dr" if op_bal >= 0 else "Cr",
                "net_opening": op_bal,
                "debit": round(dr, 2),
                "credit": round(cr, 2),
                "closing_balance": round(abs(cl_bal), 2),
                "closing_balance_type": "Dr" if cl_bal >= 0 else "Cr",
                "net_closing": cl_bal
            }

        grp_info = None
        breadcrumbs = [{"id": 0, "name": "Primary (All Groups)"}]

        if group_id:
            cur.execute("SELECT id, name, parent_id, nature FROM groups WHERE id = ?", (group_id,))
            g_row = cur.fetchone()
            if not g_row:
                self.send_json({"error": "Group not found"}, 404)
                return
            grp_info = dict(g_row)

            # Build trail
            trail = []
            curr_p = grp_info["parent_id"]
            visited = {group_id}
            while curr_p and curr_p not in visited:
                visited.add(curr_p)
                cur.execute("SELECT id, name, parent_id FROM groups WHERE id = ?", (curr_p,))
                p_row = cur.fetchone()
                if not p_row:
                    break
                trail.append({"id": p_row["id"], "name": p_row["name"]})
                curr_p = p_row["parent_id"]
            trail.reverse()
            breadcrumbs.extend(trail)
            breadcrumbs.append({"id": grp_info["id"], "name": grp_info["name"]})

            # Direct child groups and direct ledgers
            cur.execute("SELECT id, name, parent_id, nature FROM groups WHERE parent_id = ? ORDER BY name", (group_id,))
            child_groups = [dict(r) for r in cur.fetchall()]
            cur.execute("SELECT id, name, group_id, opening_balance, opening_balance_type FROM ledgers WHERE group_id = ? ORDER BY name", (group_id,))
            direct_ledgers = [dict(r) for r in cur.fetchall()]
        else:
            cur.execute("SELECT id, name, parent_id, nature FROM groups WHERE parent_id IS NULL OR parent_id = 0 ORDER BY nature, name")
            child_groups = [dict(r) for r in cur.fetchall()]
            direct_ledgers = []

        items = []
        tot_op = 0.0
        tot_dr = 0.0
        tot_cr = 0.0

        for cg in child_groups:
            desc_ids = get_descendant_group_ids(cg["id"])
            placeholders = ",".join("?" for _ in desc_ids)
            cur.execute(f"SELECT id, name, group_id, opening_balance, opening_balance_type FROM ledgers WHERE group_id IN ({placeholders}) ORDER BY name", desc_ids)
            g_ledgers_raw = [dict(r) for r in cur.fetchall()]

            cg_op = 0.0
            cg_dr = 0.0
            cg_cr = 0.0
            sub_ledgers_detailed = []

            for l_raw in g_ledgers_raw:
                l_res = get_ledger_balances(l_raw)
                cg_op += l_res["net_opening"]
                cg_dr += l_res["debit"]
                cg_cr += l_res["credit"]
                if detailed:
                    sub_ledgers_detailed.append(l_res)

            cg_cl = cg_op + cg_dr - cg_cr
            item_data = {
                "type": "group",
                "id": cg["id"],
                "name": cg["name"],
                "nature": cg["nature"],
                "parent_id": cg.get("parent_id"),
                "ledger_count": len(g_ledgers_raw),
                "opening_balance": round(abs(cg_op), 2),
                "opening_balance_type": "Dr" if cg_op >= 0 else "Cr",
                "debit": round(cg_dr, 2),
                "credit": round(cg_cr, 2),
                "closing_balance": round(abs(cg_cl), 2),
                "closing_balance_type": "Dr" if cg_cl >= 0 else "Cr",
                "net_closing": round(cg_cl, 2)
            }
            if detailed:
                item_data["ledgers"] = sub_ledgers_detailed

            items.append(item_data)
            tot_op += cg_op
            tot_dr += cg_dr
            tot_cr += cg_cr

        for l_raw in direct_ledgers:
            l_res = get_ledger_balances(l_raw)
            items.append({
                "type": "ledger",
                "id": l_res["id"],
                "name": l_res["name"],
                "group_id": l_res["group_id"],
                "opening_balance": l_res["opening_balance"],
                "opening_balance_type": l_res["opening_balance_type"],
                "debit": l_res["debit"],
                "credit": l_res["credit"],
                "closing_balance": l_res["closing_balance"],
                "closing_balance_type": l_res["closing_balance_type"],
                "net_closing": round(l_res["net_closing"], 2)
            })
            tot_op += l_res["net_opening"]
            tot_dr += l_res["debit"]
            tot_cr += l_res["credit"]

        tot_cl = tot_op + tot_dr - tot_cr

        self.send_json({
            "group": grp_info,
            "breadcrumbs": breadcrumbs,
            "period": {
                "from_date": from_date,
                "to_date": to_date
            },
            "items": items,
            "totals": {
                "opening_balance": round(abs(tot_op), 2),
                "opening_balance_type": "Dr" if tot_op >= 0 else "Cr",
                "debit": round(tot_dr, 2),
                "credit": round(tot_cr, 2),
                "closing_balance": round(abs(tot_cl), 2),
                "closing_balance_type": "Dr" if tot_cl >= 0 else "Cr",
                "net_closing": round(tot_cl, 2)
            }
        })

    def handle_monthly_pnl(self, conn, query):
        year = query.get("year", [datetime.now().strftime("%Y")])[0]
        cur = conn.cursor()
        cur.execute("""
            SELECT strftime('%Y-%m', v.date) as month,
                   COALESCE(SUM(CASE WHEN g.nature = 'Income' THEN (CASE WHEN ve.entry_type = 'Cr' THEN ve.amount ELSE -ve.amount END) ELSE 0 END), 0.0) as total_income,
                   COALESCE(SUM(CASE WHEN g.nature = 'Expenses' THEN (CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END) ELSE 0 END), 0.0) as total_expense
            FROM voucher_entries ve
            JOIN vouchers v ON ve.voucher_id = v.id
            JOIN ledgers l ON ve.ledger_id = l.id
            JOIN groups g ON l.group_id = g.id
            WHERE strftime('%Y', v.date) = ?
            GROUP BY strftime('%Y-%m', v.date)
            ORDER BY month ASC
        """, (year,))
        db_map = {r["month"]: (round(r["total_income"], 2), round(r["total_expense"], 2)) for r in cur.fetchall()}

        months = []
        tot_inc = 0.0
        tot_exp = 0.0
        for m in range(1, 13):
            m_key = f"{year}-{m:02d}"
            m_name = calendar.month_name[m]
            inc, exp = db_map.get(m_key, (0.0, 0.0))
            sav = round(inc - exp, 2)
            tot_inc += inc
            tot_exp += exp
            months.append({
                "month": m_key,
                "month_name": m_name,
                "total_income": inc,
                "total_expense": exp,
                "net_savings": sav
            })

        tot_inc = round(tot_inc, 2)
        tot_exp = round(tot_exp, 2)
        tot_sav = round(tot_inc - tot_exp, 2)

        self.send_json({
            "year": year,
            "months": months,
            "totals": {
                "total_income": tot_inc,
                "total_expense": tot_exp,
                "net_savings": tot_sav
            }
        })

    def handle_get_next_voucher_number(self, conn, query):
        vtype = query.get("type", ["Payment"])[0]
        date_str = query.get("date", [datetime.now().strftime("%Y-%m-%d")])[0]
        cur = conn.cursor()
        cur.execute("""
            SELECT COALESCE(MAX(CAST(voucher_number AS INTEGER)), 0) + 1
            FROM vouchers
            WHERE voucher_type = ? AND strftime('%Y', date) = strftime('%Y', ?)
        """, (vtype, date_str))
        next_num = cur.fetchone()[0]
        self.send_json({"next_number": next_num})

    def handle_get_single_voucher(self, conn, query):
        vid = int(query.get("id", [0])[0])
        cur = conn.cursor()
        cur.execute("""
            SELECT v.id, v.voucher_number, v.voucher_type, v.date, v.narration, v.total_amount,
                   v.party_ledger_id, pl.name as party_ledger_name
            FROM vouchers v
            LEFT JOIN ledgers pl ON v.party_ledger_id = pl.id
            WHERE v.id = ?
        """, (vid,))
        row = cur.fetchone()
        if not row:
            self.send_json({"error": "Voucher not found"}, 404)
            return
        v = dict(row)

        cur.execute("""
            SELECT ve.id, ve.ledger_id, l.name as ledger_name, ve.amount, ve.entry_type,
                   COALESCE(bal.balance, 0.0) as current_balance
            FROM voucher_entries ve
            JOIN ledgers l ON ve.ledger_id = l.id
            LEFT JOIN (
                SELECT l2.id as ledger_id,
                       (COALESCE((CASE WHEN l2.opening_balance_type = 'Dr' THEN l2.opening_balance ELSE -l2.opening_balance END), 0.0) +
                        COALESCE(SUM(CASE WHEN ve2.entry_type = 'Dr' THEN ve2.amount ELSE -ve2.amount END), 0.0)) as balance
                FROM ledgers l2
                LEFT JOIN voucher_entries ve2 ON l2.id = ve2.ledger_id
                GROUP BY l2.id
            ) bal ON l.id = bal.ledger_id
            WHERE ve.voucher_id = ?
            ORDER BY ve.id ASC
        """, (vid,))
        v["entries"] = [dict(r) for r in cur.fetchall()]
        self.send_json(v)

    # --- Write Actions ---

    def handle_update_voucher(self, conn, data):
        vid = int(data.get("id", 0))
        cur = conn.cursor()
        cur.execute("SELECT id FROM vouchers WHERE id = ?", (vid,))
        if not cur.fetchone():
            self.send_json({"error": "Voucher not found"}, 404)
            return

        vtype = data.get("voucher_type", "Payment")
        date_str = data.get("date")
        entries = data.get("entries", [])
        party_lid = data.get("party_ledger_id")
        if not party_lid and entries:
            party_lid = entries[0]["ledger_id"]
        narr = data.get("narration", "")

        if not entries:
            self.send_json({"error": "No entries provided"}, 400)
            return

        try:
            if not valid_voucher_date(date_str):
                raise ValueError("Enter a valid voucher date (YYYY-MM-DD).")
            total_dr = balanced_total((e["amount"], e["entry_type"]) for e in entries)
        except (KeyError, ValueError) as exc:
            self.send_json({"error": str(exc)}, 400)
            return

        vnum = data.get("voucher_number")
        if vnum:
            cur.execute("""
                UPDATE vouchers
                SET voucher_type = ?, voucher_number = ?, date = ?, party_ledger_id = ?, narration = ?, total_amount = ?,
                    local_revision = local_revision + 1
                WHERE id = ?
            """, (vtype, str(vnum), date_str, party_lid, narr, total_dr, vid))
        else:
            cur.execute("""
                UPDATE vouchers
                SET voucher_type = ?, date = ?, party_ledger_id = ?, narration = ?, total_amount = ?,
                    local_revision = local_revision + 1
                WHERE id = ?
            """, (vtype, date_str, party_lid, narr, total_dr, vid))

        cur.execute("DELETE FROM voucher_entries WHERE voucher_id = ?", (vid,))
        for e in entries:
            cur.execute("""
                INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type)
                VALUES (?, ?, ?, ?)
            """, (vid, e["ledger_id"], float(e["amount"]), e["entry_type"]))

        conn.commit()
        log_activity("UPDATE_VOUCHER", f"{vtype} (ID #{vid}) dated {date_str}, ₹{total_dr:,.2f}", "update")
        self.send_json({"success": True, "voucher_id": vid})

    def handle_delete_voucher(self, conn, data):
        vid = int(data.get("id", 0))
        cur = conn.cursor()
        cur.execute("SELECT id, voucher_number, voucher_type, total_amount, date FROM vouchers WHERE id = ?", (vid,))
        v = cur.fetchone()
        if not v:
            self.send_json({"error": "Voucher not found"}, 404)
            return

        cur.execute("DELETE FROM voucher_entries WHERE voucher_id = ?", (vid,))
        cur.execute("DELETE FROM vouchers WHERE id = ?", (vid,))
        conn.commit()
        log_activity("DELETE_VOUCHER", f"{v[2]} #{v[1]} (ID #{vid}) dated {v[4]}, ₹{float(v[3] or 0):,.2f}", "delete")
        self.send_json({"success": True, "deleted_id": vid, "voucher_number": v[1], "voucher_type": v[2]})

    def handle_bulk_delete_vouchers(self, conn, data):
        raw_ids = data.get("ids", [])
        if not isinstance(raw_ids, list):
            self.send_json({"error": "Invalid ids list"}, 400)
            return

        ids = []
        seen = set()
        for item in raw_ids:
            try:
                vid = int(item)
            except (TypeError, ValueError):
                continue
            if vid > 0 and vid not in seen:
                seen.add(vid)
                ids.append(vid)

        if not ids:
            self.send_json({"error": "No valid voucher IDs provided"}, 400)
            return

        cur = conn.cursor()
        placeholders = ",".join(["?"] * len(ids))
        cur.execute(f"SELECT id FROM vouchers WHERE id IN ({placeholders})", ids)
        existing_ids = [row[0] for row in cur.fetchall()]

        if not existing_ids:
            self.send_json({"error": "No matching vouchers found"}, 404)
            return

        del_placeholders = ",".join(["?"] * len(existing_ids))
        cur.execute(f"DELETE FROM voucher_entries WHERE voucher_id IN ({del_placeholders})", existing_ids)
        cur.execute(f"DELETE FROM vouchers WHERE id IN ({del_placeholders})", existing_ids)
        conn.commit()
        log_activity("BULK_DELETE_VOUCHERS", f"Deleted {len(existing_ids)} vouchers (IDs: {existing_ids[:10]}{'...' if len(existing_ids) > 10 else ''})", "delete")
        self.send_json({"success": True, "deleted_count": len(existing_ids), "deleted_ids": existing_ids})


    def handle_get_cash_balance(self, conn, query):
        date_str = query.get("date", [datetime.now().strftime("%Y-%m-%d")])[0]
        cur = conn.cursor()
        cur.execute("""
            SELECT l.id, l.name, l.opening_balance, l.opening_balance_type,
                   COALESCE(SUM(CASE WHEN v.id IS NULL THEN 0
                                     WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END), 0.0) as txn
            FROM ledgers l
            JOIN groups g ON l.group_id = g.id
            LEFT JOIN voucher_entries ve ON l.id = ve.ledger_id
            LEFT JOIN vouchers v ON ve.voucher_id = v.id AND v.date <= ?
            WHERE g.name = 'Cash-in-hand' AND (l.name = 'Cash' OR l.name LIKE '%cash%')
            GROUP BY l.id
            ORDER BY (CASE WHEN l.name = 'Cash' THEN 0 ELSE 1 END), l.id ASC
            LIMIT 1
        """, (date_str,))
        row = cur.fetchone()
        if not row:
            cur.execute("""
                SELECT l.id, l.name, l.opening_balance, l.opening_balance_type,
                       COALESCE(SUM(CASE WHEN v.id IS NULL THEN 0
                                         WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END), 0.0) as txn
                FROM ledgers l
                JOIN groups g ON l.group_id = g.id
                LEFT JOIN voucher_entries ve ON l.id = ve.ledger_id
                LEFT JOIN vouchers v ON ve.voucher_id = v.id AND v.date <= ?
                WHERE g.name = 'Cash-in-hand'
                GROUP BY l.id
                ORDER BY l.id ASC
                LIMIT 1
            """, (date_str,))
            row = cur.fetchone()

        if row:
            base_op = float(row["opening_balance"] or 0.0)
            if row["opening_balance_type"] == "Cr":
                base_op = -base_op
            balance = round(base_op + float(row["txn"] or 0.0), 2)
            self.send_json({
                "date": date_str,
                "ledger_id": row["id"],
                "ledger_name": row["name"],
                "balance": balance,
                "balance_type": "Dr" if balance >= 0 else "Cr",
                "abs_balance": abs(balance)
            })
        else:
            self.send_json({
                "date": date_str,
                "ledger_id": None,
                "ledger_name": "Cash",
                "balance": 0.0,
                "balance_type": "Dr",
                "abs_balance": 0.0
            })

    def handle_get_cash_verifications(self, conn, query):
        cur = conn.cursor()
        cur.execute("SELECT * FROM cash_verifications ORDER BY date DESC, id DESC")
        rows = [dict(r) for r in cur.fetchall()]
        for r in rows:
            if isinstance(r.get("denominations_json"), str):
                try:
                    r["denominations"] = json.loads(r["denominations_json"])
                except Exception:
                    r["denominations"] = {}
        self.send_json(rows)

    def handle_save_cash_verification(self, conn, data):
        date_str = data.get("date") or datetime.now().strftime("%Y-%m-%d")
        sys_bal = float(data.get("system_balance") or 0.0)
        phys_tot = float(data.get("physical_total") or 0.0)
        diff = float(data.get("difference") or round(phys_tot - sys_bal, 2))
        denoms = data.get("denominations") or {}
        denoms_json = json.dumps(denoms) if not isinstance(denoms, str) else denoms
        remarks = data.get("remarks") or ""

        cur = conn.cursor()
        cur.execute("""
            INSERT INTO cash_verifications (date, system_balance, physical_total, difference, denominations_json, remarks)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (date_str, sys_bal, phys_tot, diff, denoms_json, remarks))
        conn.commit()
        new_id = cur.lastrowid
        self.send_json({"success": True, "id": new_id, "message": "Cash verification record saved successfully"})

    def handle_delete_cash_verification(self, conn, data):
        vid = data.get("id")
        if not vid:
            self.send_json({"error": "ID is required"}, 400)
            return
        cur = conn.cursor()
        cur.execute("DELETE FROM cash_verifications WHERE id = ?", (vid,))
        conn.commit()
        self.send_json({"success": True, "id": vid})

    def handle_create_voucher(self, conn, data):
        # Expected:
        # { voucher_type: "Payment"|"Receipt"|"Contra"|"Journal",
        #   date: "YYYY-MM-DD",
        #   party_ledger_id: int,
        #   narration: str,
        #   entries: [ { ledger_id: int, amount: float, entry_type: "Dr"|"Cr" } ] }
        cur = conn.cursor()
        vtype = data.get("voucher_type", "Payment")
        date_str = data.get("date", datetime.now().strftime("%Y-%m-%d"))
        entries = data.get("entries", [])
        party_lid = data.get("party_ledger_id")
        if not party_lid and entries:
            party_lid = entries[0]["ledger_id"]
        narr = data.get("narration", "")

        if not entries:
            self.send_json({"error": "No entries provided"}, 400)
            return

        # Calculate next voucher number for the year/type (continuation)
        cur.execute("""
            SELECT COALESCE(MAX(CAST(voucher_number AS INTEGER)), 0) + 1
            FROM vouchers
            WHERE voucher_type = ? AND strftime('%Y', date) = strftime('%Y', ?)
        """, (vtype, date_str))
        vnum = str(cur.fetchone()[0])

        try:
            if not valid_voucher_date(date_str):
                raise ValueError("Enter a valid voucher date (YYYY-MM-DD).")
            total_dr = balanced_total((e["amount"], e["entry_type"]) for e in entries)
        except (KeyError, ValueError) as exc:
            self.send_json({"error": str(exc)}, 400)
            return

        now_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute("""
            INSERT INTO vouchers (voucher_number, voucher_type, date, party_ledger_id, narration, total_amount, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (vnum, vtype, date_str, party_lid, narr, total_dr, now_ts))
        vid = cur.lastrowid

        for e in entries:
            cur.execute("""
                INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type)
                VALUES (?, ?, ?, ?)
            """, (vid, e["ledger_id"], float(e["amount"]), e["entry_type"]))

        conn.commit()
        log_activity("CREATE_VOUCHER", f"{vtype} #{vnum} dated {date_str}, ₹{total_dr:,.2f}", "create")
        self.send_json({"success": True, "voucher_id": vid, "voucher_number": vnum})

    def handle_create_bulk_vouchers(self, conn, data):
        # Enhanced bulk entries: supports individual payment mode and voucher type per row!
        # { date: "YYYY-MM-DD", voucher_type: "Payment"|"Receipt"|"Contra",
        #   account_ledger_id: int (optional default),
        #   items: [ {
        #       particulars_ledger_id: int,
        #       payment_ledger_id: int,
        #       voucher_type: "Payment"|"Receipt"|"Contra" (optional),
        #       amount: float,
        #       narration: str,
        #       date: str (optional)
        #   } ] }
        cur = conn.cursor()
        default_acc_lid = data.get("account_ledger_id")
        bulk_date = data.get("date", datetime.now().strftime("%Y-%m-%d"))
        default_vtype = data.get("voucher_type", "Payment")
        items = data.get("items", [])

        if not items:
            self.send_json({"error": "No items provided for bulk entry"}, 400)
            return
        if not valid_voucher_date(bulk_date) or any(
            not valid_voucher_date(item.get("date") or bulk_date) for item in items
        ):
            self.send_json({"error": "Every bulk entry needs a valid date (YYYY-MM-DD)."}, 400)
            return

        created_count = 0
        updated_count = 0
        skipped_count = 0
        for item in items:
            try:
                amt = float(voucher_amount(item.get("amount") or 0))
            except ValueError as exc:
                conn.rollback()
                self.send_json({"error": str(exc)}, 400)
                return
            if amt <= 0:
                continue

            part_lid = item.get("particulars_ledger_id") or item.get("ledger_id")
            pay_lid = item.get("payment_ledger_id") or default_acc_lid
            vtype = item.get("voucher_type") or default_vtype
            item_date = item.get("date") or bulk_date
            narr = item.get("narration", "")

            if not part_lid or not pay_lid:
                continue

            if item.get("mobile_entry_id"):
                from sync_csv_vouchers import mobile_metadata, write_mobile_voucher
                try:
                    metadata = mobile_metadata(item["mobile_entry_id"], item.get("mobile_revision"),
                                               item.get("previous_entry"))
                    if vtype not in ("Payment", "Receipt", "Contra") or part_lid == pay_lid:
                        raise ValueError("Choose a valid mobile voucher type and two different ledgers.")
                    side, opposite = ("Cr", "Dr") if vtype == "Receipt" else ("Dr", "Cr")
                    status = write_mobile_voucher(conn, {
                        **metadata, "date": item_date, "type": vtype, "total": amt, "narration": narr,
                    }, pay_lid, [(part_lid, amt, side), (pay_lid, amt, opposite)])
                except ValueError as exc:
                    conn.rollback()
                    self.send_json({"error": str(exc)}, 400)
                    return
                created_count += status == "Inserted"
                updated_count += status == "Updated"
                skipped_count += status == "Skipped"
                continue

            # Sequential voucher number for that voucher type and year
            cur.execute("""
                SELECT COALESCE(MAX(CAST(voucher_number AS INTEGER)), 0) + 1
                FROM vouchers
                WHERE voucher_type = ? AND strftime('%Y', date) = strftime('%Y', ?)
            """, (vtype, item_date))
            vnum = str(cur.fetchone()[0])

            now_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cur.execute("""
                INSERT INTO vouchers (voucher_number, voucher_type, date, party_ledger_id, narration, total_amount, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (vnum, vtype, item_date, pay_lid, narr, amt, now_ts))
            vid = cur.lastrowid

            if vtype == "Payment":
                # Dr Expense/Party, Cr Bank/Cash
                cur.execute("INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, 'Dr')", (vid, part_lid, amt))
                cur.execute("INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, 'Cr')", (vid, pay_lid, amt))
            elif vtype == "Receipt":
                # Dr Bank/Cash, Cr Income/Party
                cur.execute("INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, 'Dr')", (vid, pay_lid, amt))
                cur.execute("INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, 'Cr')", (vid, part_lid, amt))
            elif vtype == "Contra":
                # Contra: Dr Destination (Transfer To), Cr Source (Transfer From)
                cur.execute("INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, 'Dr')", (vid, part_lid, amt))
                cur.execute("INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, 'Cr')", (vid, pay_lid, amt))
            else:
                # Default/Journal
                cur.execute("INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, 'Dr')", (vid, part_lid, amt))
                cur.execute("INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, 'Cr')", (vid, pay_lid, amt))

            created_count += 1

        conn.commit()
        log_activity("BULK_CREATE_VOUCHERS",
                     f"Created {created_count}, updated {updated_count}, skipped {skipped_count} (default date {bulk_date})",
                     "create")
        self.send_json({"success": True, "created_count": created_count, "updated_count": updated_count,
                        "skipped_count": skipped_count})

    def handle_create_ledger(self, conn, data):
        # Alt+C quick ledger creation
        # { name: str, group_id: int, opening_balance: float, opening_balance_type: "Dr"|"Cr" }
        cur = conn.cursor()
        name = data.get("name", "").strip()
        group_id = int(data.get("group_id", 1))
        op_bal = float(data.get("opening_balance", 0.0))
        op_type = data.get("opening_balance_type", "Dr")

        if not name:
            self.send_json({"error": "Ledger name cannot be empty"}, 400)
            return

        cur.execute("SELECT id FROM ledgers WHERE name = ?", (name,))
        if cur.fetchone():
            self.send_json({"error": "Ledger with this name already exists!"}, 400)
            return

        cur.execute("""
            INSERT INTO ledgers (name, group_id, opening_balance, opening_balance_type)
            VALUES (?, ?, ?, ?)
        """, (name, group_id, op_bal, op_type))
        lid = cur.lastrowid
        conn.commit()
        self.send_json({"success": True, "id": lid, "name": name})

    def handle_create_group(self, conn, data):
        # Create a new Account Group
        # { name: str, nature: "Expenses"|"Income"|"Assets"|"Liabilities", parent_id: int|None }
        cur = conn.cursor()
        name = data.get("name", "").strip()
        nature = data.get("nature", "Expenses").strip()
        parent_id = data.get("parent_id")
        if parent_id in ("", None, "null"):
            parent_id = None
        else:
            try:
                parent_id = int(parent_id)
            except (ValueError, TypeError):
                parent_id = None

        if not name:
            self.send_json({"error": "Group name cannot be empty"}, 400)
            return

        cur.execute("SELECT id FROM groups WHERE name = ?", (name,))
        if cur.fetchone():
            self.send_json({"error": f"Group '{name}' already exists!"}, 400)
            return

        cur.execute("""
            INSERT INTO groups (name, nature, parent_id)
            VALUES (?, ?, ?)
        """, (name, nature, parent_id))
        gid = cur.lastrowid
        conn.commit()
        self.send_json({"success": True, "id": gid, "name": name, "nature": nature, "parent_id": parent_id})

    def handle_update_ledger(self, conn, data):
        cur = conn.cursor()
        lid = data.get("id")
        name = data.get("name", "").strip()
        group_id = data.get("group_id")
        op_bal = float(data.get("opening_balance", 0.0))
        op_type = data.get("opening_balance_type", "Dr")

        if not lid or not name or not group_id:
            self.send_json({"error": "Ledger ID, name, and group are required"}, 400)
            return

        cur.execute("SELECT id FROM ledgers WHERE name = ? AND id != ?", (name, lid))
        if cur.fetchone():
            self.send_json({"error": f"Another ledger named '{name}' already exists!"}, 400)
            return

        cur.execute("""
            UPDATE ledgers
            SET name = ?, group_id = ?, opening_balance = ?, opening_balance_type = ?, tally_dirty = 1
            WHERE id = ?
        """, (name, int(group_id), op_bal, op_type, lid))
        conn.commit()
        self.send_json({"success": True, "id": lid, "name": name})

    def handle_delete_ledger(self, conn, data):
        cur = conn.cursor()
        lid = data.get("id")
        if not lid:
            self.send_json({"error": "Ledger ID is required"}, 400)
            return

        cur.execute("SELECT name FROM ledgers WHERE id = ?", (lid,))
        row = cur.fetchone()
        if not row:
            self.send_json({"error": "Ledger not found"}, 404)
            return
        name = row[0]

        cur.execute("SELECT COUNT(*) FROM voucher_entries WHERE ledger_id = ?", (lid,))
        v_count = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM vouchers WHERE party_ledger_id = ?", (lid,))
        p_count = cur.fetchone()[0]
        tot_v = v_count + p_count
        if tot_v > 0:
            self.send_json({
                "error": f"Cannot delete '{name}': {tot_v} voucher transaction entries are linked to this ledger. In accordance with Tally rules, ledgers with transactions cannot be deleted. Please delete or reassign the vouchers first."
            }, 400)
            return

        rules = cur.execute("""
            SELECT COUNT(*) FROM recurring_rules WHERE debit_ledger_id = ? OR credit_ledger_id = ?
        """, (lid, lid)).fetchone()[0]
        if rules:
            self.send_json({
                "error": f"Cannot delete '{name}': it is used by {rules} recurring rule(s). "
                         "Reassign the ledger on those rules or remove the rules first."
            }, 400)
            return

        cur.execute("DELETE FROM ledgers WHERE id = ?", (lid,))
        conn.commit()
        self.send_json({"success": True, "id": lid, "name": name})

    def handle_bulk_manage_ledgers(self, conn, data):
        cur = conn.cursor()
        items = data.get("items", [])
        if not items:
            self.send_json({"error": "No ledger items provided"}, 400)
            return

        created = 0
        updated = 0
        for item in items:
            name = item.get("name", "").strip()
            if not name:
                continue
            group_id = int(item.get("group_id", 1))
            op_bal = float(item.get("opening_balance", 0.0))
            op_type = item.get("opening_balance_type", "Dr")
            lid = item.get("id")

            if lid:
                cur.execute("""
                    UPDATE ledgers
                    SET name = ?, group_id = ?, opening_balance = ?, opening_balance_type = ?
                    WHERE id = ?
                """, (name, group_id, op_bal, op_type, lid))
                updated += 1
            else:
                cur.execute("SELECT id FROM ledgers WHERE name = ?", (name,))
                existing = cur.fetchone()
                if existing:
                    cur.execute("""
                        UPDATE ledgers
                        SET group_id = ?, opening_balance = ?, opening_balance_type = ?
                        WHERE id = ?
                    """, (group_id, op_bal, op_type, existing[0]))
                    updated += 1
                else:
                    cur.execute("""
                        INSERT INTO ledgers (name, group_id, opening_balance, opening_balance_type)
                        VALUES (?, ?, ?, ?)
                    """, (name, group_id, op_bal, op_type))
                    created += 1

        conn.commit()
        self.send_json({"success": True, "created": created, "updated": updated})

    def handle_update_group(self, conn, data):
        cur = conn.cursor()
        gid = data.get("id")
        name = data.get("name", "").strip()
        nature = data.get("nature", "Expenses").strip()
        parent_id = data.get("parent_id")
        if parent_id in ("", None, "null"):
            parent_id = None
        else:
            try:
                parent_id = int(parent_id)
            except:
                parent_id = None

        if not gid or not name:
            self.send_json({"error": "Group ID and name are required"}, 400)
            return

        if parent_id == int(gid):
            self.send_json({"error": "A group cannot be its own parent!"}, 400)
            return

        cur.execute("SELECT id FROM groups WHERE name = ? AND id != ?", (name, gid))
        if cur.fetchone():
            self.send_json({"error": f"Another group named '{name}' already exists!"}, 400)
            return

        cur.execute("""
            UPDATE groups
            SET name = ?, nature = ?, parent_id = ?, tally_dirty = 1
            WHERE id = ?
        """, (name, nature, parent_id, gid))
        try:
            db_manager.validate_group_hierarchy(conn)
        except ValueError as exc:
            conn.rollback()
            self.send_json({"error": str(exc)}, 400)
            return
        conn.commit()
        self.send_json({"success": True, "id": gid, "name": name, "nature": nature, "parent_id": parent_id})

    def handle_delete_group(self, conn, data):
        cur = conn.cursor()
        gid = data.get("id")
        if not gid:
            self.send_json({"error": "Group ID is required"}, 400)
            return

        cur.execute("SELECT name FROM groups WHERE id = ?", (gid,))
        row = cur.fetchone()
        if not row:
            self.send_json({"error": "Group not found"}, 404)
            return
        name = row[0]

        cur.execute("SELECT COUNT(*) FROM ledgers WHERE group_id = ?", (gid,))
        l_count = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM groups WHERE parent_id = ?", (gid,))
        cg_count = cur.fetchone()[0]
        if l_count > 0 or cg_count > 0:
            reasons = []
            if l_count > 0:
                reasons.append(f"{l_count} ledgers")
            if cg_count > 0:
                reasons.append(f"{cg_count} sub-groups")
            self.send_json({
                "error": f"Cannot delete group '{name}': It contains {' and '.join(reasons)}. In accordance with Tally rules, groups can only be deleted when completely empty."
            }, 400)
            return

        cur.execute("DELETE FROM groups WHERE id = ?", (gid,))
        conn.commit()
        self.send_json({"success": True, "id": gid, "name": name})

    def handle_bulk_manage_groups(self, conn, data):
        cur = conn.cursor()
        items = data.get("items", [])
        if not items:
            self.send_json({"error": "No group items provided"}, 400)
            return

        created = 0
        updated = 0
        for item in items:
            name = item.get("name", "").strip()
            if not name:
                continue
            nature = item.get("nature", "Expenses").strip()
            parent_id = item.get("parent_id")
            if parent_id in ("", None, "null"):
                parent_id = None
            else:
                try:
                    parent_id = int(parent_id)
                except:
                    parent_id = None
            gid = item.get("id")

            if gid:
                if parent_id != int(gid):
                    cur.execute("""
                        UPDATE groups
                        SET name = ?, nature = ?, parent_id = ?
                        WHERE id = ?
                    """, (name, nature, parent_id, gid))
                    updated += 1
            else:
                cur.execute("SELECT id FROM groups WHERE name = ?", (name,))
                existing = cur.fetchone()
                if existing:
                    cur.execute("""
                        UPDATE groups
                        SET nature = ?, parent_id = ?
                        WHERE id = ?
                    """, (nature, parent_id, existing[0]))
                    updated += 1
                else:
                    cur.execute("""
                        INSERT INTO groups (name, nature, parent_id)
                        VALUES (?, ?, ?)
                    """, (name, nature, parent_id))
                    created += 1

        try:
            db_manager.validate_group_hierarchy(conn)
        except ValueError as exc:
            conn.rollback()
            self.send_json({"error": str(exc)}, 400)
            return
        conn.commit()
        self.send_json({"success": True, "created": created, "updated": updated})

    def handle_sync_tally_masters(self, conn, data):
        from sync_tally_masters import sync_masters
        try:
            res = sync_masters("Master.xml", "esamsara.db")
            self.send_json({"success": True, **res})
        except Exception as e:
            self.send_json({"error": str(e)}, 500)

    def handle_live_tally_read(self, path, data):
        try:
            port = tally_live.tally_port(data.get("port", 9000))
            if path == "/api/tally-live/companies":
                self.send_json({"companies": tally_live.open_companies(port)})
                return
            company = data.get("company")
            if path == "/api/tally-live/chart":
                snapshot = self.tally_master_snapshot(company)
                try:
                    chart = tally_live.live_chart(port, company, snapshot)
                except tally_live.TallyConnectionError as error:
                    if snapshot is None:
                        raise
                    chart = {**snapshot, "group_source": f"Master.xml ({snapshot['date']})",
                             "archive": True, "warning": str(error)}
                self.send_json(chart)
                return
            if path == "/api/tally-live/day-book":
                day = data.get("date")
                records = tally_live.read_day_book(port, company, day)
                self.send_json({"company": company, "date": day, "vouchers": tally_live.view_vouchers(records)})
                return
            if path == "/api/tally-live/income-expenditure":
                first, days = tally_income.report_period(data.get("from_date"), data.get("to_date"))
                chart = tally_live.live_chart(port, company, self.tally_master_snapshot(company), group_details=True)
                self.send_json(tally_income.live_income_report(port, company, first, days, chart))
                return
            preview = tally_live.day_book(port, data.get("company"), data.get("date"))
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)
            return
        except tally_live.TallyConnectionError as error:
            self.send_json({"error": str(error)}, 502)
            return

        with self.server.database_lock:
            conn = get_db()
            try:
                missing = self.missing_tally_ledgers(conn, preview["ledgers"])
            finally:
                conn.close()
            preview_id = secrets.token_urlsafe(24) if preview["vouchers"] and not missing else ""
            self.server.live_tally_preview = (preview_id, preview) if preview_id else None
        self.send_json({"preview_id": preview_id, "company": preview["company"], "date": preview["date"],
                        "vouchers": preview["vouchers"], "excluded": preview["excluded"], "missing_ledgers": missing})

    def handle_live_tally_sync(self, data):
        try:
            port = tally_live.tally_port(data.get("port", 9000))
            verify_tally_exe_path(port)
            company = data.get("company")
            if _using_default_db_location() and isinstance(company, str) and company.strip():
                switch_active_company(company.strip())
            res = tally_sync.sync_from_tally(
                DB_PATH,
                port,
                company,
                from_date=data.get("from_date"),
                to_date=data.get("to_date"),
                do_masters=bool(data.get("sync_masters", True)),
                do_vouchers=bool(data.get("sync_vouchers", True)),
            )
            res["db_file"] = os.path.basename(DB_PATH)
            self.send_json(res)
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)
        except tally_live.TallyConnectionError as error:
            self.send_json({"error": str(error)}, 502)

    def handle_live_tally_push(self, data):
        try:
            port = tally_live.tally_port(data.get("port", 9000))
            verify_tally_exe_path(port)
            company = data.get("company")
            if _using_default_db_location() and isinstance(company, str) and company.strip():
                switch_active_company(company.strip())
            res = tally_sync.push_pending_to_tally(
                DB_PATH,
                port,
                company,
            )
            res["db_file"] = os.path.basename(DB_PATH)
            append_push_history(company, res)
            self.send_json(res)
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)
        except tally_live.TallyConnectionError as error:
            self.send_json({"error": str(error)}, 502)

    def handle_live_tally_compare(self, data):
        try:
            port = tally_live.tally_port(data.get("port", 9000))
            verify_tally_exe_path(port)
            company = data.get("company")
            if _using_default_db_location() and isinstance(company, str) and company.strip():
                switch_active_company(company.strip())
            res = tally_sync.compare_with_tally(
                DB_PATH, port, company,
                data.get("from_date"), data.get("to_date"),
            )
            self.send_json(res)
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)
        except tally_live.TallyConnectionError as error:
            self.send_json({"error": str(error)}, 502)

    def handle_live_tally_save_config(self, data):
        try:
            cfg = save_tally_config(data.get("tally_exe_path", ""), data.get("tally_port", 9000))
            cfg["exists"] = bool(cfg["tally_exe_path"]) and os.path.isfile(cfg["tally_exe_path"])
            self.send_json({"success": True, **cfg})
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)

    def handle_live_tally_launch(self):
        import subprocess
        cfg = read_tally_config()
        exe_path = cfg["tally_exe_path"]
        if not exe_path:
            self.send_json({"error": "Set Tally.exe path in Live Tally → Connection Hub first."}, 400)
            return
        if not os.path.isfile(exe_path):
            self.send_json({"error": f"Tally executable not found: {exe_path}"}, 400)
            return
        cwd = os.path.dirname(exe_path)
        try:
            subprocess.Popen([exe_path], cwd=cwd)
            self.send_json({"success": True, "tally_exe_path": exe_path})
        except OSError as error:
            if getattr(error, "winerror", None) == 740 and hasattr(os, "startfile"):
                try:
                    import ctypes
                    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe_path, None, cwd, 1)
                    if rc <= 32:
                        self.send_json({"error": "Tally launch was cancelled or blocked by Windows UAC."}, 400)
                        return
                    self.send_json({"success": True, "tally_exe_path": exe_path})
                    return
                except Exception as exc:
                    self.send_json({"error": f"Could not launch Tally: {exc}"}, 500)
                    return
            self.send_json({"error": f"Could not launch Tally: {error}"}, 500)

    def handle_live_tally_select_company(self, data):
        try:
            info = switch_active_company(data.get("company"))
            with db_manager.connect_database(info["db_path"]) as conn:
                pending = tally_sync.pending_push_counts(conn)
            self.send_json({"success": True, "company": info["company"], "db_file": info["db_file"], "pending": pending})
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)

    def handle_live_tally_master_write(self, conn, path, data):
        try:
            port = tally_live.tally_port(data.get("port", 9000))
            company = data.get("company")
            if path == "/api/tally-live/groups/create":
                name = (data.get("name") or "").strip()
                parent = (data.get("parent") or "").strip()
                tally_res = tally_write.create_group(port, company, name, parent)
                chart = tally_live.live_chart(port, company, group_details=True)
                tally_sync.sync_masters_data(conn, chart["groups"], [])
                conn.commit()
                self.send_json({"success": True, "action": "create_group", "name": name, "tally": tally_res})
            elif path == "/api/tally-live/groups/alter":
                old_name = (data.get("old_name") or "").strip()
                new_name = (data.get("new_name") or old_name).strip()
                parent = data.get("parent")
                tally_res = tally_write.alter_group(port, company, old_name, new_name=new_name, parent=parent)
                if new_name.casefold() != old_name.casefold():
                    conn.execute("UPDATE groups SET name = ? WHERE lower(name) = lower(?)", (new_name, old_name))
                chart = tally_live.live_chart(port, company, group_details=True)
                tally_sync.sync_masters_data(conn, chart["groups"], [])
                conn.commit()
                self.send_json({"success": True, "action": "alter_group", "name": new_name, "tally": tally_res})
            elif path == "/api/tally-live/groups/delete":
                tally_write.delete_group(port, company, data.get("name"))
            elif path == "/api/tally-live/ledgers/create":
                name = (data.get("name") or "").strip()
                parent = (data.get("parent") or "").strip()
                op_bal = data.get("opening_balance", 0)
                op_type = data.get("opening_balance_type", "Dr")
                tally_res = tally_write.create_ledger(port, company, name, parent, op_bal, op_type)
                parsed_bal, parsed_type = tally_sync.parse_opening_balance(
                    tally_write._format_opening_balance(op_bal, op_type)
                )
                grp = conn.execute("SELECT id FROM groups WHERE lower(name) = lower(?)", (parent,)).fetchone()
                if grp:
                    conn.execute(
                        "INSERT OR IGNORE INTO ledgers (name, group_id, opening_balance, opening_balance_type) VALUES (?, ?, ?, ?)",
                        (name, grp["id"], parsed_bal, parsed_type),
                    )
                    conn.commit()
                self.send_json({"success": True, "action": "create_ledger", "name": name, "tally": tally_res})
            elif path == "/api/tally-live/ledgers/alter":
                old_name = (data.get("old_name") or "").strip()
                new_name = (data.get("new_name") or old_name).strip()
                parent = data.get("parent")
                op_bal = data.get("opening_balance")
                op_type = data.get("opening_balance_type") or "Dr"
                tally_res = tally_write.alter_ledger(
                    port, company, old_name,
                    new_name=new_name, parent=parent,
                    opening_balance=op_bal, opening_balance_type=op_type,
                )
                row = conn.execute("SELECT id FROM ledgers WHERE lower(name) = lower(?)", (old_name,)).fetchone()
                if row:
                    if new_name.casefold() != old_name.casefold():
                        conn.execute("UPDATE ledgers SET name = ? WHERE id = ?", (new_name, row["id"]))
                    if parent and parent.strip():
                        grp = conn.execute("SELECT id FROM groups WHERE lower(name) = lower(?)", (parent.strip(),)).fetchone()
                        if grp:
                            conn.execute("UPDATE ledgers SET group_id = ? WHERE id = ?", (grp["id"], row["id"]))
                    if op_bal is not None:
                        parsed_bal, parsed_type = tally_sync.parse_opening_balance(
                            tally_write._format_opening_balance(op_bal, op_type)
                        )
                        conn.execute(
                            "UPDATE ledgers SET opening_balance = ?, opening_balance_type = ? WHERE id = ?",
                            (parsed_bal, parsed_type, row["id"]),
                        )
                    conn.commit()
                self.send_json({"success": True, "action": "alter_ledger", "name": new_name, "tally": tally_res})
            elif path == "/api/tally-live/ledgers/delete":
                tally_write.delete_ledger(port, company, data.get("name"))
            elif path == "/api/tally-live/vouchers/push":
                voucher_id = data.get("voucher_id")
                if not voucher_id:
                    raise ValueError("Provide a valid voucher_id.")
                vrow = conn.execute(
                    """
                    SELECT v.*, p.name AS party_name
                    FROM vouchers v
                    LEFT JOIN ledgers p ON p.id = v.party_ledger_id
                    WHERE v.id = ?
                    """,
                    (voucher_id,),
                ).fetchone()
                if not vrow:
                    raise ValueError("Voucher not found in local database.")
                erows = conn.execute(
                    """
                    SELECT l.name AS ledger_name, e.amount, e.entry_type
                    FROM voucher_entries e
                    JOIN ledgers l ON l.id = e.ledger_id
                    WHERE e.voucher_id = ?
                    ORDER BY e.id
                    """,
                    (voucher_id,),
                ).fetchall()
                remote_id = (vrow["remote_id"] or "").strip()
                action = "Alter" if remote_id else "Create"
                payload = {
                    "date": vrow["date"],
                    "voucher_type": vrow["voucher_type"],
                    "voucher_number": vrow["voucher_number"] or "",
                    "narration": vrow["narration"] or "",
                    "party_ledger": vrow["party_name"] or "",
                    "remote_id": remote_id or f"esamsara-{vrow['local_id'] or vrow['id']}",
                    "entries": [dict(r) for r in erows],
                }
                tally_res = tally_write.push_voucher(port, company, payload, action=action)
                if not remote_id:
                    conn.execute(
                        "UPDATE vouchers SET remote_id = ? WHERE id = ?",
                        (payload["remote_id"], voucher_id),
                    )
                    conn.commit()
                self.send_json({"success": True, "action": action.lower(), "voucher_id": voucher_id,
                                "remote_id": payload["remote_id"], "tally": tally_res})
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)
        except tally_live.TallyConnectionError as error:
            self.send_json({"error": str(error)}, 502)

    def handle_inv_register_import_csv(self, conn, data):
        try:
            reg = investments_register.import_register(
                investment_register_path(),
                data.get("investments_csv") or "",
                data.get("events_csv") or "",
            )
            view = investments_register.register_view(reg)
            view["reconciliation"] = investments_register.reconcile_balances(
                reg, compute_ledger_balances_for_reconcile(conn)
            )
            self.send_json({"success": True, **view})
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)

    def handle_inv_register_upsert_investment(self, conn, data):
        try:
            reg = investments_register.upsert_investment(investment_register_path(), data)
            tally_note_status = ""
            inv_id = (data.get("investment_id") or "").strip()
            ledger_name = (data.get("tally_ledger") or "").strip()
            target_company = (ACTIVE_COMPANY or data.get("tally_company") or "").strip()
            if inv_id and ledger_name and target_company:
                cfg = read_tally_config()
                port = cfg.get("tally_port") or 9000
                try:
                    verify_tally_exe_path(port)
                    tally_write.set_ledger_note(port, target_company, ledger_name, inv_id)
                    tally_note_status = f"Tally Notes updated for '{ledger_name}' ({inv_id})."
                except (ValueError, tally_live.TallyConnectionError) as note_err:
                    tally_note_status = f"Saved locally, Tally Note skipped: {note_err}"
            view = investments_register.register_view(reg)
            view["reconciliation"] = investments_register.reconcile_balances(
                reg, compute_ledger_balances_for_reconcile(conn)
            )
            view["tally_note_status"] = tally_note_status
            self.send_json({"success": True, **view})
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)

    def handle_inv_register_upsert_event(self, conn, data):
        try:
            reg = investments_register.upsert_event(investment_register_path(), data)
            view = investments_register.register_view(reg)
            view["reconciliation"] = investments_register.reconcile_balances(
                reg, compute_ledger_balances_for_reconcile(conn)
            )
            self.send_json({"success": True, **view})
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)

    def handle_inv_register_delete_event(self, conn, data):
        try:
            reg = investments_register.delete_event(investment_register_path(), data.get("event_id", ""))
            view = investments_register.register_view(reg)
            view["reconciliation"] = investments_register.reconcile_balances(
                reg, compute_ledger_balances_for_reconcile(conn)
            )
            self.send_json({"success": True, **view})
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)

    def handle_inv_register_sync_notes(self, conn, data):
        try:
            cfg = read_tally_config()
            port = tally_live.tally_port(data.get("port") or cfg.get("tally_port") or 9000)
            target_company = (data.get("company") or ACTIVE_COMPANY or "").strip()
            if not target_company:
                raise ValueError("Connect to a Tally company first.")
            verify_tally_exe_path(port)
            reg = investments_register.read_register(investment_register_path())

            # Fetch all ledgers and their current NARRATION once so unchanged notes are skipped.
            ledger_xml = tally_live.export_xml(port, "List of Accounts", target_company, accounts="Ledgers")
            tally_live.confirm_company(ledger_xml, target_company)
            existing_notes = {}
            for node in ledger_xml.iter("LEDGER"):
                name = (node.get("NAME") or node.findtext("NAME", "")).strip()
                if name:
                    existing_notes[name.casefold()] = (name, (node.findtext("NARRATION") or "").strip())

            updated = skipped = missing = 0
            errors = []
            for item in reg.get("investments", {}).values():
                if item.get("status", "ACTIVE") != "ACTIVE":
                    continue
                inv_id = (item.get("investment_id") or "").strip()
                ledger_name = (item.get("tally_ledger") or "").strip()
                if not inv_id or not ledger_name:
                    continue
                match = existing_notes.get(ledger_name.casefold())
                if not match:
                    missing += 1
                    continue
                canonical_name, current_note = match
                if current_note == inv_id:
                    skipped += 1
                    continue
                try:
                    tally_write.alter_ledger(
                        port, target_company, canonical_name,
                        narration=inv_id, check_exists=False,
                    )
                    existing_notes[ledger_name.casefold()] = (canonical_name, inv_id)
                    updated += 1
                except (ValueError, tally_live.TallyConnectionError) as exc:
                    errors.append(f"{canonical_name}: {exc}")

            self.send_json({
                "success": len(errors) == 0,
                "company": target_company,
                "updated": updated,
                "skipped": skipped,
                "missing": missing,
                "errors": errors,
            })
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)
        except tally_live.TallyConnectionError as error:
            self.send_json({"error": str(error)}, 502)

    @staticmethod
    def tally_master_snapshot(company):
        if not isinstance(company, str) or not company.strip():
            raise ValueError("Select a Tally company.")
        project = Path(BASE_DIR)
        candidates = [project / "Master.xml", project.parent / "Tally" / "Master.xml"]
        try:
            settings = json.loads((project.parent / "TallyApp" / "settings.json").read_text(encoding="utf-8-sig"))
            folder = Path(settings["directory"])
            if folder.is_absolute() and not str(folder).startswith("\\\\"):
                candidates.append(folder / "Master.xml")
        except (OSError, ValueError, TypeError, KeyError):
            pass
        snapshots = []
        for file in set(candidates):
            try:
                modified = file.stat()
                if modified.st_size > LIVE_XML_LIMIT:
                    continue
                root = tally_live.parse_tally_report(file.read_bytes())
            except (OSError, tally_live.TallyConnectionError):
                continue
            if root.findtext(".//SVCURRENTCOMPANY", "").strip() != company:
                continue
            ledgers = tally_live.account_rows(root, "LEDGER")
            if ledgers:
                snapshots.append((modified.st_mtime, {"company": company, "ledgers": ledgers,
                                  "groups": tally_live.account_rows(root, "GROUP"),
                                  "date": datetime.fromtimestamp(modified.st_mtime).date().isoformat()}))
        return max(snapshots, key=lambda item: item[0])[1] if snapshots else None

    def handle_open_tally_xml(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= LIVE_XML_LIMIT or self.headers.get_content_type() != "application/xml":
                raise ValueError("Choose a Tally XML file of 32 MB or less.")
            root = tally_live.parse_tally_report(self.rfile.read(length))
            company = root.findtext(".//SVCURRENTCOMPANY", "").strip()
            groups = tally_live.account_rows(root, "GROUP")
            ledgers = tally_live.account_rows(root, "LEDGER")
            vouchers = tally_live.view_vouchers(root.iter("VOUCHER"))
            if not any((groups, ledgers, vouchers)):
                raise ValueError("Choose a detailed Day Book or Master.xml export from Tally.")
        except (ValueError, tally_live.TallyConnectionError) as error:
            self.send_json({"error": str(error)}, 400)
            return
        self.send_json({"company": company, "groups": groups, "ledgers": ledgers, "vouchers": vouchers})

    @staticmethod
    def missing_tally_ledgers(conn, names):
        return [name for name in names if conn.execute("SELECT 1 FROM ledgers WHERE lower(name) = lower(?)", (name,)).fetchone() is None]

    def handle_live_tally_import(self, conn, data):
        token = data.get("preview_id")
        staged = self.server.live_tally_preview
        if not staged or not isinstance(token, str) or not token.isascii() or not hmac.compare_digest(token, staged[0]):
            self.send_json({"error": "Preview the selected Tally date again before importing."}, 409)
            return
        preview = staged[1]
        missing = self.missing_tally_ledgers(conn, preview["ledgers"])
        if missing:
            self.send_json({"error": "Create the missing e-Samsara ledgers before importing: " + ", ".join(missing)}, 409)
            return
        from sync_tally_vouchers import sync_xml_data
        try:
            result = sync_xml_data(preview["xml"], is_content=True,
                                   file_label=f"Tally · {preview['company']} · {preview['date']}", db_path=DB_PATH)
        except (ValueError, ET.ParseError) as error:
            self.send_json({"error": str(error)}, 400)
            return
        self.server.live_tally_preview = None
        log_activity("LIVE_TALLY_SYNC", f"{preview['date']}: {result['inserted']} inserted, {result['updated']} updated", "import")
        self.send_json(result)

    def handle_get_xml_files(self):
        project_dir = os.path.dirname(os.path.abspath(__file__))
        files = []
        for f in os.listdir(project_dir):
            if f.lower().endswith(".xml"):
                full_p = os.path.join(project_dir, f)
                size_kb = round(os.path.getsize(full_p) / 1024, 1)
                mtime = datetime.fromtimestamp(os.path.getmtime(full_p)).strftime("%Y-%m-%d %H:%M")
                files.append({
                    "name": f,
                    "size_kb": size_kb,
                    "modified": mtime,
                    "is_master": "master" in f.lower()
                })
        self.send_json(files)

    def handle_sync_xml(self, data):
        filename = data.get("filename", "").strip()
        if not filename:
            self.send_json({"error": "No XML filename specified"}, 400)
            return

        project_dir = os.path.dirname(os.path.abspath(__file__))
        xml_path = os.path.join(project_dir, filename) if not os.path.isabs(filename) else filename

        if not os.path.exists(xml_path):
            self.send_json({"error": f"File '{filename}' not found in project directory"}, 404)
            return

        from sync_tally_vouchers import sync_xml_file
        try:
            res = sync_xml_file(xml_path, DB_PATH)
            self.send_json(res)
        except (ValueError, ET.ParseError) as e:
            self.send_json({"error": str(e)}, 400)
        except Exception as e:
            self.send_json({"error": str(e)}, 500)

    def send_file_download(self, content_bytes, content_type, filename):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(content_bytes)))
        self.end_headers()
        self.wfile.write(content_bytes)

    # --- Feature 1: Investments & FDs Tracker ---

    def handle_get_investments(self, conn):
        cur = conn.cursor()
        rows = cur.execute("""
            SELECT im.id, im.ledger_id, l.name as ledger_name, g.name as group_name,
                   im.title, im.institution, im.account_number, im.principal_amount, im.roi,
                   im.start_date, im.maturity_date, im.maturity_amount, im.interest_payout,
                   im.status, im.notes,
                   l.opening_balance, l.opening_balance_type
            FROM investments_meta im
            JOIN ledgers l ON im.ledger_id = l.id
            LEFT JOIN groups g ON l.group_id = g.id
            ORDER BY 
                CASE WHEN im.maturity_date IS NULL OR im.maturity_date = '' THEN 1 ELSE 0 END,
                im.maturity_date ASC, 
                l.name ASC
        """).fetchall()

        today = datetime.now().date()
        investments = []
        total_deposit = 0.0
        total_maturity = 0.0
        maturing_soon_count = 0

        for r in rows:
            lid = r["ledger_id"]
            bal_row = cur.execute("""
                SELECT COALESCE(SUM(CASE WHEN entry_type = 'Dr' THEN amount ELSE -amount END), 0.0)
                FROM voucher_entries
                WHERE ledger_id = ?
            """, (lid,)).fetchone()
            entry_net = bal_row[0] if bal_row else 0.0

            op = r["opening_balance"] or 0.0
            op_type = r["opening_balance_type"] or "Dr"
            op_net = op if op_type == "Dr" else -op
            live_bal = op_net + entry_net

            dep_amt = r["principal_amount"] if (r["principal_amount"] is not None and r["principal_amount"] > 0) else (live_bal if live_bal > 0 else 0.0)
            mat_amt = r["maturity_amount"] if (r["maturity_amount"] is not None and r["maturity_amount"] > 0) else dep_amt

            total_deposit += dep_amt
            total_maturity += mat_amt

            mat_date_str = r["maturity_date"]
            days_left = None
            if mat_date_str:
                try:
                    mat_d = datetime.strptime(mat_date_str[:10], "%Y-%m-%d").date()
                    days_left = (mat_d - today).days
                    if 0 <= days_left <= 60:
                        maturing_soon_count += 1
                except Exception:
                    pass

            investments.append({
                "id": r["id"],
                "ledger_id": r["ledger_id"],
                "ledger_name": r["ledger_name"],
                "group_name": r["group_name"],
                "title": r["title"] or r["ledger_name"],
                "institution": r["institution"] or "",
                "account_number": r["account_number"] or "",
                "principal_amount": dep_amt,
                "roi": r["roi"] or 0.0,
                "start_date": r["start_date"] or "",
                "maturity_date": r["maturity_date"] or "",
                "maturity_amount": mat_amt,
                "interest_payout": r["interest_payout"] or "On Maturity",
                "status": r["status"] or "Active",
                "notes": r["notes"] or "",
                "current_balance": live_bal,
                "days_remaining": days_left
            })

        self.send_json({
            "investments": investments,
            "total_deposit": total_deposit,
            "total_maturity": total_maturity,
            "maturing_soon_count": maturing_soon_count,
            "count": len(investments)
        })

    def handle_save_investment(self, conn, data):
        cur = conn.cursor()
        inv_id = data.get("id")
        ledger_id = data.get("ledger_id")
        title = data.get("title", "").strip() or None
        institution = data.get("institution", "").strip()
        account_number = data.get("account_number", "").strip()
        principal_amount = float(data.get("principal_amount", 0.0) or 0.0)
        roi = float(data.get("roi", 0.0)) if data.get("roi") not in (None, "") else 0.0
        start_date = data.get("start_date") or None
        maturity_date = data.get("maturity_date") or None
        maturity_amount = float(data.get("maturity_amount", 0.0)) if data.get("maturity_amount") not in (None, "") else None
        interest_payout = data.get("interest_payout", "On Maturity")
        status = data.get("status", "Active")
        notes = data.get("notes", "").strip()

        if inv_id:
            cur.execute("""
                UPDATE investments_meta
                SET title=?, institution=?, account_number=?, principal_amount=?, roi=?,
                    start_date=?, maturity_date=?, maturity_amount=?, interest_payout=?, status=?, notes=?
                WHERE id=?
            """, (title, institution, account_number, principal_amount, roi,
                  start_date, maturity_date, maturity_amount, interest_payout, status, notes, inv_id))
        else:
            cur.execute("""
                INSERT INTO investments_meta
                (ledger_id, title, institution, account_number, principal_amount, roi,
                 start_date, maturity_date, maturity_amount, interest_payout, status, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (ledger_id, title, institution, account_number, principal_amount, roi,
                  start_date, maturity_date, maturity_amount, interest_payout, status, notes))
        conn.commit()
        self.send_json({"success": True, "id": inv_id or cur.lastrowid})

    def handle_delete_investment(self, conn, data):
        cur = conn.cursor()
        inv_id = data.get("id")
        if inv_id:
            cur.execute("DELETE FROM investments_meta WHERE id = ?", (inv_id,))
            conn.commit()
        self.send_json({"success": True})

    def handle_export_investments_csv(self, conn):
        cur = conn.cursor()
        rows = cur.execute("""
            SELECT im.id, l.name as ledger_name, im.title, im.institution, im.account_number,
                   im.principal_amount, im.roi, im.start_date, im.maturity_date, im.maturity_amount,
                   im.interest_payout, im.status, im.notes, g.name as group_name
            FROM investments_meta im
            JOIN ledgers l ON im.ledger_id = l.id
            LEFT JOIN groups g ON l.group_id = g.id
            ORDER BY 
                CASE WHEN im.maturity_date IS NULL OR im.maturity_date = '' THEN 1 ELSE 0 END,
                im.maturity_date ASC, 
                l.name ASC
        """).fetchall()

        import csv, io
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow([
            "ID", "Account / Ledger Name", "Title", "Institution / Type", "A/C or Certificate No",
            "Principal Deposit (Rs)", "ROI (% p.a.)", "Start Date", "Maturity Date",
            "Expected Maturity Amount (Rs)", "Interest Payout", "Status", "Notes"
        ])
        for r in rows:
            writer.writerow([
                r["id"],
                r["ledger_name"] or "",
                r["title"] or r["ledger_name"] or "",
                r["institution"] or r["group_name"] or "",
                r["account_number"] or "",
                f"{r['principal_amount'] or 0.0:.2f}",
                f"{r['roi'] or 0.0:.2f}" if r["roi"] is not None else "",
                r["start_date"] or "",
                r["maturity_date"] or "",
                f"{r['maturity_amount'] or 0.0:.2f}" if r["maturity_amount"] is not None else "",
                r["interest_payout"] or "On Maturity",
                r["status"] or "Active",
                r["notes"] or ""
            ])

        csv_bytes = ("\ufeff" + out.getvalue()).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", 'attachment; filename="e-Samsara_Investments_FDs.csv"')
        self.send_header("Content-Length", str(len(csv_bytes)))
        self.end_headers()
        self.wfile.write(csv_bytes)

    def handle_import_investments_csv(self, conn, data):
        cur = conn.cursor()
        csv_text = data.get("csv_content", "").strip()
        update_mode = data.get("update_mode", "MERGE").upper()

        if not csv_text:
            self.send_json({"error": "No CSV content provided"}, 400)
            return

        import csv, io
        delimiter = "\t" if ("\t" in csv_text and "," not in csv_text.splitlines()[0]) else ","
        reader = csv.reader(io.StringIO(csv_text), delimiter=delimiter)
        rows = list(reader)

        if not rows:
            self.send_json({"error": "Empty CSV content"}, 400)
            return

        header = [c.strip().lower() for c in rows[0]]
        
        def find_col(candidates, default=-1):
            for i, h in enumerate(header):
                if any(cand in h for cand in candidates):
                    return i
            return default

        col_id = find_col(["id"])
        col_ledger = find_col(["ledger", "account / ledger"])
        col_title = find_col(["title", "fd", "certificate title", "account / certificate"])
        col_inst = find_col(["institution", "type", "bank"])
        col_accno = find_col(["a/c", "account no", "account_number", "certificate no"])
        col_principal = find_col(["principal", "deposit", "amount", "invest"])
        col_roi = find_col(["roi", "rate", "interest rate", "%"])
        col_start = find_col(["start", "deposit date"])
        col_mat_date = find_col(["maturity date", "meturity", "due date"])
        col_mat_amt = find_col(["maturity amount", "expected maturity", "meturity amount"])
        col_payout = find_col(["payout", "interest payout"])
        col_status = find_col(["status"])
        col_notes = find_col(["notes", "folio", "location", "remarks"])

        if col_title == -1 and col_ledger == -1:
            col_title = 1 if len(header) > 1 else 0

        def parse_date(raw):
            raw = raw.strip() if raw else ""
            if not raw:
                return None
            for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
                try:
                    return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
                except Exception:
                    pass
            if len(raw) >= 10:
                return raw[:10]
            return None

        def parse_float(raw, default=0.0):
            if raw is None:
                return default
            cleaned = str(raw).replace("₹", "").replace("Rs", "").replace("rs", "").replace(",", "").strip()
            try:
                return float(cleaned)
            except Exception:
                return default

        if update_mode == "REPLACE":
            cur.execute("DELETE FROM investments_meta")

        inv_group_row = cur.execute("SELECT id FROM groups WHERE name LIKE '%Investment%' OR name LIKE '%Deposit%' OR name LIKE '%Bank FD%' LIMIT 1").fetchone()
        inv_group_id = inv_group_row[0] if inv_group_row else 1

        updated_count = 0
        inserted_count = 0

        for r in rows[1:]:
            if not r or not any(field.strip() for field in r):
                continue

            inv_id_raw = r[col_id].strip() if (col_id != -1 and col_id < len(r)) else ""
            inv_id = int(inv_id_raw) if (inv_id_raw and inv_id_raw.isdigit()) else None

            ledger_name = r[col_ledger].strip() if (col_ledger != -1 and col_ledger < len(r)) else ""
            title = r[col_title].strip() if (col_title != -1 and col_title < len(r)) else ""
            if not title and ledger_name:
                title = ledger_name
            if not ledger_name and title:
                ledger_name = title

            if not title and not ledger_name:
                continue

            institution = r[col_inst].strip() if (col_inst != -1 and col_inst < len(r)) else ""
            account_number = r[col_accno].strip() if (col_accno != -1 and col_accno < len(r)) else ""
            principal = parse_float(r[col_principal] if (col_principal != -1 and col_principal < len(r)) else None, 0.0)
            roi = parse_float(r[col_roi] if (col_roi != -1 and col_roi < len(r)) else None, 0.0)
            start_date = parse_date(r[col_start] if (col_start != -1 and col_start < len(r)) else "")
            maturity_date = parse_date(r[col_mat_date] if (col_mat_date != -1 and col_mat_date < len(r)) else "")
            mat_amt_raw = r[col_mat_amt].strip() if (col_mat_amt != -1 and col_mat_amt < len(r)) else ""
            maturity_amount = parse_float(mat_amt_raw, principal) if mat_amt_raw else principal
            interest_payout = r[col_payout].strip() if (col_payout != -1 and col_payout < len(r) and r[col_payout].strip()) else "On Maturity"
            status = r[col_status].strip() if (col_status != -1 and col_status < len(r) and r[col_status].strip()) else "Active"
            notes = r[col_notes].strip() if (col_notes != -1 and col_notes < len(r)) else ""

            existing = None
            if inv_id:
                existing = cur.execute("SELECT id, ledger_id FROM investments_meta WHERE id = ?", (inv_id,)).fetchone()
            if not existing and title:
                existing = cur.execute("""
                    SELECT im.id, im.ledger_id 
                    FROM investments_meta im
                    JOIN ledgers l ON im.ledger_id = l.id
                    WHERE im.title = ? OR l.name = ?
                    LIMIT 1
                """, (title, ledger_name)).fetchone()

            if existing:
                ex_id = existing["id"]
                ex_lid = existing["ledger_id"]
                cur.execute("""
                    UPDATE investments_meta
                    SET title=?, institution=?, account_number=?, principal_amount=?, roi=?,
                        start_date=?, maturity_date=?, maturity_amount=?, interest_payout=?, status=?, notes=?
                    WHERE id=?
                """, (title, institution, account_number, principal, roi,
                      start_date, maturity_date, maturity_amount, interest_payout, status, notes, ex_id))
                if principal > 0:
                    cur.execute("UPDATE ledgers SET opening_balance = ? WHERE id = ? AND (opening_balance IS NULL OR opening_balance = 0)", (principal, ex_lid))
                updated_count += 1
            else:
                ledger_row = cur.execute("SELECT id FROM ledgers WHERE name = ? LIMIT 1", (ledger_name,)).fetchone()
                if ledger_row:
                    target_lid = ledger_row[0]
                else:
                    cur.execute("""
                        INSERT INTO ledgers (name, group_id, opening_balance, opening_balance_type)
                        VALUES (?, ?, ?, 'Dr')
                    """, (ledger_name, inv_group_id, principal))
                    target_lid = cur.lastrowid

                cur.execute("""
                    INSERT INTO investments_meta
                    (ledger_id, title, institution, account_number, principal_amount, roi,
                     start_date, maturity_date, maturity_amount, interest_payout, status, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (target_lid, title, institution, account_number, principal, roi,
                      start_date, maturity_date, maturity_amount, interest_payout, status, notes))
                inserted_count += 1

        conn.commit()
        self.send_json({
            "success": True,
            "inserted_count": inserted_count,
            "updated_count": updated_count,
            "total_processed": inserted_count + updated_count
        })

    # --- Feature 2: Monthly Budgets ---

    def handle_get_budgets(self, conn, query):
        month = query.get("month", [datetime.now().strftime("%Y-%m")])[0]
        cur = conn.cursor()

        # All available expense groups that user can choose from
        all_exp_groups = cur.execute("""
            SELECT id, name FROM groups 
            WHERE nature = 'Expenses'
               OR parent_id IN (SELECT id FROM groups WHERE name LIKE '%Expense%' OR name = 'Expenses')
               OR name LIKE '%Expenditure%' OR name LIKE '%Expense%'
            ORDER BY name
        """).fetchall()

        # 1. Groups explicitly saved in monthly_budgets for this month
        saved_budgets = cur.execute("""
            SELECT mb.group_id, g.name as group_name, mb.budget_amount
            FROM monthly_budgets mb
            JOIN groups g ON mb.group_id = g.id
            WHERE mb.month_year = ?
            ORDER BY g.name
        """, (month,)).fetchall()

        target_groups = []
        if saved_budgets:
            for sb in saved_budgets:
                target_groups.append({"id": sb["group_id"], "name": sb["group_name"], "budget_amount": sb["budget_amount"], "is_custom": True})
        else:
            # Defaults if user hasn't set any yet: Regular and Ocassional Expenditure
            for g in all_exp_groups:
                if "Regular" in g["name"] or "Ocassional" in g["name"] or "Household" in g["name"]:
                    target_groups.append({"id": g["id"], "name": g["name"], "budget_amount": 0.0, "is_custom": False})
            if not target_groups:
                for g in all_exp_groups[:4]:
                    target_groups.append({"id": g["id"], "name": g["name"], "budget_amount": 0.0, "is_custom": False})

        results = []
        total_budget = 0.0
        total_spent = 0.0

        for tg in target_groups:
            g_id = tg["id"]
            g_name = tg["name"]
            budget_amt = tg["budget_amount"]

            # Calculate actual spent in this month
            spent_row = cur.execute("""
                WITH RECURSIVE descendants(id) AS (
                    SELECT ?
                    UNION
                    SELECT g.id FROM groups g JOIN descendants d ON g.parent_id = d.id
                )
                SELECT COALESCE(SUM(CASE WHEN ve.entry_type = 'Dr' THEN ve.amount ELSE -ve.amount END), 0.0)
                FROM voucher_entries ve
                JOIN vouchers v ON ve.voucher_id = v.id
                JOIN ledgers l ON ve.ledger_id = l.id
                WHERE l.group_id IN (SELECT id FROM descendants)
                  AND v.date LIKE ?
            """, (g_id, f"{month}%")).fetchone()
            spent_amt = round(float(spent_row[0] if spent_row else 0.0), 2)

            pct = (spent_amt / budget_amt * 100) if budget_amt > 0 else 0.0
            remaining = budget_amt - spent_amt if budget_amt > 0 else 0.0

            total_budget += budget_amt
            total_spent += spent_amt

            status = "normal"
            if budget_amt > 0:
                if spent_amt > budget_amt:
                    status = "exceeded"
                elif pct >= 80:
                    status = "warning"

            results.append({
                "group_id": g_id,
                "group_name": g_name,
                "month_year": month,
                "budget_amount": budget_amt,
                "spent_amount": spent_amt,
                "remaining": remaining,
                "percent_spent": round(pct, 1),
                "status": status,
                "is_saved": tg.get("is_custom", False) or budget_amt > 0
            })

        self.send_json({
            "month": month,
            "budgets": results,
            "total_budget": total_budget,
            "total_spent": total_spent,
            "total_remaining": total_budget - total_spent,
            "available_groups": [{"id": g["id"], "name": g["name"]} for g in all_exp_groups]
        })

    def handle_save_budget(self, conn, data):
        cur = conn.cursor()
        group_id = data.get("group_id")
        month_year = data.get("month_year")
        budget_amount = float(data.get("budget_amount", 0.0) or 0.0)

        cur.execute("""
            INSERT INTO monthly_budgets (group_id, month_year, budget_amount)
            VALUES (?, ?, ?)
            ON CONFLICT(group_id, month_year) DO UPDATE SET budget_amount=excluded.budget_amount
        """, (group_id, month_year, budget_amount))
        conn.commit()
        self.send_json({"success": True})

    def handle_delete_budget(self, conn, data):
        cur = conn.cursor()
        group_id = data.get("group_id")
        month_year = data.get("month_year")

        if group_id and month_year:
            cur.execute("DELETE FROM monthly_budgets WHERE group_id = ? AND month_year = ?", (group_id, month_year))
        elif group_id:
            cur.execute("DELETE FROM monthly_budgets WHERE group_id = ?", (group_id,))
        conn.commit()
        self.send_json({"success": True})


    # --- Feature 3: Annual Financial Schedule & Recurring Rules ---

    def handle_get_recurring(self, conn):
        cur = conn.cursor()
        rows = cur.execute("""
            SELECT r.id, r.title, r.amount, r.debit_ledger_id, dl.name as debit_ledger_name,
                   r.credit_ledger_id, cl.name as credit_ledger_name,
                   r.due_day, r.frequency, r.narration, r.status, r.last_executed_month,
                   r.flow_type, r.due_date, r.completed_date, r.voucher_id
            FROM recurring_rules r
            LEFT JOIN ledgers dl ON r.debit_ledger_id = dl.id
            LEFT JOIN ledgers cl ON r.credit_ledger_id = cl.id
            ORDER BY 
                CASE WHEN r.due_date IS NULL OR r.due_date = '' THEN '9999-99-99' ELSE r.due_date END ASC,
                r.due_day ASC,
                r.id ASC
        """).fetchall()

        running_bal = 0.0
        total_credit = 0.0
        total_debit = 0.0
        completed_count = 0
        due_count = 0
        results = []

        for r in rows:
            flow = r["flow_type"] or "OUTFLOW"
            amt = float(r["amount"] or 0.0)

            if flow == "INFLOW":
                credit_amt = amt
                debit_amt = 0.0
                total_credit += amt
                running_bal += amt
            else:
                credit_amt = 0.0
                debit_amt = amt
                total_debit += amt
                running_bal -= amt

            st = r["status"] or "Due"
            if st == "Completed":
                completed_count += 1
            else:
                due_count += 1

            results.append({
                "id": r["id"],
                "title": r["title"],
                "amount": amt,
                "flow_type": flow,
                "credit_amount": credit_amt,
                "debit_amount": debit_amt,
                "running_balance": round(running_bal, 2),
                "due_date": r["due_date"] or "",
                "due_day": r["due_day"],
                "frequency": r["frequency"] or "Yearly",
                "debit_ledger_id": r["debit_ledger_id"],
                "debit_ledger_name": r["debit_ledger_name"] or "Bank Account",
                "credit_ledger_id": r["credit_ledger_id"],
                "credit_ledger_name": r["credit_ledger_name"] or "Income / Deposit",
                "narration": r["narration"] or "",
                "status": st,
                "is_completed": st == "Completed",
                "completed_date": r["completed_date"] or "",
                "voucher_id": r["voucher_id"]
            })

        self.send_json({
            "rules": results,
            "total_credit": total_credit,
            "total_debit": total_debit,
            "net_balance": total_credit - total_debit,
            "completed_count": completed_count,
            "due_count": due_count,
            "total_count": len(results)
        })

    def handle_save_recurring(self, conn, data):
        cur = conn.cursor()
        rule_id = data.get("id")
        title = data.get("title", "").strip()
        amount = float(data.get("amount", 0.0) or 0.0)
        flow_type = data.get("flow_type", "OUTFLOW").upper()
        debit_ledger_id = data.get("debit_ledger_id")
        credit_ledger_id = data.get("credit_ledger_id")
        due_date = data.get("due_date", "").strip() or None
        due_day = int(data.get("due_day", 1))
        if due_date and len(due_date) >= 10:
            try:
                due_day = int(due_date[8:10])
            except Exception:
                pass
        frequency = data.get("frequency", "Yearly")
        narration = data.get("narration", "").strip()
        status = data.get("status", "Due")

        if rule_id:
            cur.execute("""
                UPDATE recurring_rules
                SET title=?, amount=?, flow_type=?, debit_ledger_id=?, credit_ledger_id=?,
                    due_date=?, due_day=?, frequency=?, narration=?, status=?
                WHERE id=?
            """, (title, amount, flow_type, debit_ledger_id, credit_ledger_id,
                  due_date, due_day, frequency, narration, status, rule_id))
        else:
            cur.execute("""
                INSERT INTO recurring_rules
                (title, amount, flow_type, debit_ledger_id, credit_ledger_id,
                 due_date, due_day, frequency, narration, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (title, amount, flow_type, debit_ledger_id, credit_ledger_id,
                  due_date, due_day, frequency, narration, status))
        conn.commit()
        self.send_json({"success": True, "id": rule_id or cur.lastrowid})

    def handle_delete_recurring(self, conn, data):
        cur = conn.cursor()
        rule_id = data.get("id")
        if rule_id:
            cur.execute("DELETE FROM recurring_rules WHERE id = ?", (rule_id,))
            conn.commit()
        self.send_json({"success": True})

    def handle_toggle_recurring_status(self, conn, data):
        cur = conn.cursor()
        rule_id = data.get("id")
        new_status = data.get("status", "Completed")
        today_str = datetime.now().strftime("%Y-%m-%d")
        comp_date = today_str if new_status == "Completed" else None

        cur.execute("""
            UPDATE recurring_rules
            SET status = ?, completed_date = ?
            WHERE id = ?
        """, (new_status, comp_date, rule_id))
        conn.commit()
        self.send_json({"success": True, "status": new_status, "completed_date": comp_date})

    def handle_execute_recurring(self, conn, data):
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.cursor()
        rule_id = data.get("id")
        rule = cur.execute("SELECT * FROM recurring_rules WHERE id = ?", (rule_id,)).fetchone()
        if not rule:
            self.send_json({"error": "Rule not found"}, 404)
            return

        date_str = data.get("date") or rule["due_date"] or datetime.now().strftime("%Y-%m-%d")
        if not valid_voucher_date(date_str):
            self.send_json({"error": "Enter a valid voucher date (YYYY-MM-DD)."}, 400)
            return

        previous = cur.execute("""
            SELECT v.id, v.voucher_number, v.voucher_type, v.total_amount
            FROM recurring_executions e
            JOIN vouchers v ON v.id = e.voucher_id
            WHERE e.rule_id = ? AND e.execution_date = ?
        """, (rule_id, date_str)).fetchone()
        if previous:
            self.send_json({
                "success": True,
                "already_recorded": True,
                "voucher_id": previous["id"],
                "voucher_number": previous["voucher_number"],
                "voucher_type": previous["voucher_type"],
                "amount": previous["total_amount"],
                "status": rule["status"],
            })
            return

        amount = float(data.get("amount", 0.0) or rule["amount"] or 0.0)
        flow_type = rule["flow_type"] or "OUTFLOW"

        # If Inflow (Credit): Receipt voucher (Dr Bank, Cr Income/Deposit)
        # If Outflow (Debit): Payment voucher (Dr Expense/Insurance, Cr Bank)
        sbi_row = cur.execute("SELECT id FROM ledgers WHERE name = 'SBI' LIMIT 1").fetchone()
        default_bank_id = sbi_row[0] if sbi_row else 1

        if flow_type == "INFLOW":
            vtype = "Receipt"
            dr_ledger_id = rule["debit_ledger_id"] or default_bank_id # Bank receives
            cr_ledger_id = rule["credit_ledger_id"] or default_bank_id # Income source
            party_id = cr_ledger_id
        else:
            vtype = "Payment"
            dr_ledger_id = rule["debit_ledger_id"] or default_bank_id # Expense / Premium
            cr_ledger_id = rule["credit_ledger_id"] or default_bank_id # Bank pays
            party_id = dr_ledger_id

        narr = rule["narration"] or f"Scheduled Entry: {rule['title']}"
        if any(cur.execute("SELECT 1 FROM ledgers WHERE id = ?", (lid,)).fetchone() is None
               for lid in (dr_ledger_id, cr_ledger_id)):
            self.send_json({"error": "A ledger used by this rule is missing. Reassign it before recording the voucher."},
                           400)
            return

        cur.execute("""
            SELECT COALESCE(MAX(CAST(voucher_number AS INTEGER)), 0) + 1
            FROM vouchers
            WHERE voucher_type = ? AND strftime('%Y', date) = strftime('%Y', ?)
        """, (vtype, date_str))
        vnum = str(cur.fetchone()[0])

        cur.execute("""
            INSERT INTO vouchers (voucher_number, voucher_type, date, party_ledger_id, narration, total_amount)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (vnum, vtype, date_str, party_id, narr, amount))
        vid = cur.lastrowid

        cur.execute("""
            INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type)
            VALUES (?, ?, ?, 'Dr')
        """, (vid, dr_ledger_id, amount))

        cur.execute("""
            INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type)
            VALUES (?, ?, ?, 'Cr')
        """, (vid, cr_ledger_id, amount))

        # Mark as Completed
        cur.execute("""
            UPDATE recurring_rules
            SET status = 'Completed', completed_date = ?, voucher_id = ?
            WHERE id = ?
        """, (date_str, vid, rule_id))
        cur.execute("""
            INSERT INTO recurring_executions (rule_id, execution_date, voucher_id) VALUES (?, ?, ?)
        """, (rule_id, date_str, vid))

        conn.commit()
        self.send_json({
            "success": True,
            "voucher_id": vid,
            "voucher_number": vnum,
            "voucher_type": vtype,
            "amount": amount,
            "status": "Completed"
        })

    def handle_import_recurring_csv(self, conn, data):
        cur = conn.cursor()
        csv_text = data.get("csv_content", "").strip()
        clear_existing = data.get("clear_existing", False)

        if not csv_text:
            self.send_json({"error": "No CSV content provided"}, 400)
            return

        import csv, io
        reader = csv.reader(io.StringIO(csv_text))
        rows = list(reader)

        if not rows:
            self.send_json({"error": "Empty CSV"}, 400)
            return

        if clear_existing:
            cur.execute("DELETE FROM recurring_rules")

        header = [c.strip().lower() for c in rows[0]]
        # Find column indices
        col_title = next((i for i, h in enumerate(header) if "title" in h or "desc" in h or "fd" in h or "name" in h), 1)
        col_date = next((i for i, h in enumerate(header) if "date" in h or "meturity" in h or "maturity" in h or "due" in h), 2)
        col_credit = next((i for i, h in enumerate(header) if "credit" in h or "inflow" in h or "receipt" in h), -1)
        col_debit = next((i for i, h in enumerate(header) if "debit" in h or "outflow" in h or "payment" in h), -1)
        col_status = next((i for i, h in enumerate(header) if "status" in h), -1)
        col_freq = next((i for i, h in enumerate(header) if "freq" in h), -1)

        inserted_count = 0
        for r in rows[1:]:
            if not r or len(r) <= col_title or not r[col_title].strip():
                continue

            title = r[col_title].strip()
            dt_raw = r[col_date].strip() if col_date < len(r) else ""
            
            # Parse date DD-MM-YYYY or YYYY-MM-DD
            dt_iso = ""
            if dt_raw:
                parts = dt_raw.replace("/", "-").split("-")
                if len(parts) == 3:
                    if len(parts[0]) == 4: # YYYY-MM-DD
                        dt_iso = f"{parts[0]}-{parts[1].zfill(2)}-{parts[2].zfill(2)}"
                    else: # DD-MM-YYYY
                        dt_iso = f"{parts[2]}-{parts[1].zfill(2)}-{parts[0].zfill(2)}"

            # Parse credit and debit amounts
            def clean_num(s):
                if not s: return 0.0
                s = s.replace("₹", "").replace(",", "").replace(" ", "").strip()
                try: return float(s)
                except Exception: return 0.0

            credit = clean_num(r[col_credit]) if col_credit != -1 and col_credit < len(r) else 0.0
            debit = clean_num(r[col_debit]) if col_debit != -1 and col_debit < len(r) else 0.0

            if credit <= 0 and debit <= 0:
                continue

            flow = "INFLOW" if credit > 0 else "OUTFLOW"
            amt = credit if credit > 0 else debit

            st = "Completed" if col_status != -1 and col_status < len(r) and "comp" in r[col_status].lower() else "Due"
            freq = r[col_freq].strip() if col_freq != -1 and col_freq < len(r) and r[col_freq].strip() else "Yearly"

            day = int(dt_iso.split("-")[2]) if dt_iso and len(dt_iso) >= 10 else 1

            # Match ledgers
            deb_id = 5
            cred_id = 5
            if flow == "INFLOW":
                cr_row = cur.execute("SELECT id FROM ledgers WHERE name LIKE ? LIMIT 1", (f"%{title}%",)).fetchone()
                cred_id = cr_row[0] if cr_row else 29
            else:
                dr_row = cur.execute("SELECT id FROM ledgers WHERE name LIKE ? LIMIT 1", (f"%{title.split('(')[0].split('-')[0].strip()}%",)).fetchone()
                deb_id = dr_row[0] if dr_row else 63

            cur.execute("""
                INSERT INTO recurring_rules
                (title, amount, flow_type, debit_ledger_id, credit_ledger_id,
                 due_date, due_day, frequency, narration, status, completed_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (title, amt, flow, deb_id, cred_id, dt_iso, day, freq, f"Imported: {title}", st, dt_iso if st == "Completed" else None))
            inserted_count += 1

        conn.commit()
        self.send_json({"success": True, "imported_count": inserted_count})

    def handle_export_recurring_csv(self, conn):
        cur = conn.cursor()
        rows = cur.execute("""
            SELECT r.id, r.title, r.due_date, r.amount, r.flow_type, r.frequency, r.status, r.narration
            FROM recurring_rules r
            ORDER BY 
                CASE WHEN r.due_date IS NULL OR r.due_date = '' THEN '9999-99-99' ELSE r.due_date END ASC,
                r.id ASC
        """).fetchall()

        import io, csv
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["SNo", "Title / FD", "Due Date", "Credit (₹)", "Debit (₹)", "Running Balance (₹)", "Frequency", "Status", "Remarks"])

        running_bal = 0.0
        for idx, r in enumerate(rows, 1):
            flow = r["flow_type"] or "OUTFLOW"
            amt = float(r["amount"] or 0.0)
            if flow == "INFLOW":
                cr_str = f"{amt:.2f}"
                dr_str = ""
                running_bal += amt
            else:
                cr_str = ""
                dr_str = f"{amt:.2f}"
                running_bal -= amt

            writer.writerow([
                idx,
                r["title"],
                r["due_date"] or "",
                cr_str,
                dr_str,
                f"{running_bal:.2f}",
                r["frequency"] or "Yearly",
                r["status"] or "Due",
                r["narration"] or ""
            ])

        csv_bytes = out.getvalue().encode("utf-8-sig")
        today = datetime.now().strftime("%Y%m%d")
        fn = f"eSamsara_Annual_Schedule_{today}.csv"
        self.send_file_download(csv_bytes, "text/csv; charset=utf-8", fn)

    # --- Feature 4: Spotlight Universal Search ---

    def handle_global_search(self, conn, query):
        q = query.get("q", [""])[0].strip()
        if not q or len(q) < 1:
            self.send_json({"results": []})
            return

        cur = conn.cursor()
        results = []
        like_q = f"%{q}%"

        # 1. Navigation shortcuts
        quick_navs = [
            {"title": "Investments & Fixed Deposits", "subtitle": "Portfolio Tracker & Maturity Countdown", "action": "open-investments", "keys": ["fd", "invest", "deposit", "post", "lic", "mis", "ppf", "gold"]},
            {"title": "Cash Denomination Counter", "subtitle": "Physical Cash Verification Slip", "action": "open-cash-counter", "keys": ["cash", "counter", "denom", "count", "note", "notes", "500"]},
            {"title": "Monthly Budget Manager", "subtitle": "Expense limits & spending progress", "action": "open-budget-manager", "keys": ["budget", "expense", "limit", "spend", "target"]},
            {"title": "Recurring Bills & Reminders", "subtitle": "Due bills & 1-click payment vouchers", "action": "open-recurring-bills", "keys": ["recur", "bill", "milk", "power", "rent", "reminder", "current"]},
            {"title": "Day Book Register", "subtitle": "Chronological daily transactions", "action": "open-daybook", "keys": ["day", "book", "daily", "transaction", "vouchers"]},
            {"title": "Group Summary", "subtitle": "Tally-style Group balances & drill-down", "action": "open-group-summary", "keys": ["group", "summary", "tree", "schedule"]},
            {"title": "Income & Expenditure", "subtitle": "Monthly Profit & Loss Statement", "action": "open-pnl", "keys": ["pnl", "income", "profit", "loss", "expenditure"]},
            {"title": "Cash & Bank Balances", "subtitle": "Bank and Cash account balances", "action": "open-cash-bank", "keys": ["bank", "sbi", "kgb", "upi", "balance"]},
            {"title": "Sync Tally XML", "subtitle": "Import or re-sync Tally XML backup", "action": "open-sync-tally", "keys": ["sync", "tally", "xml", "import"]},
        ]
        q_lower = q.lower()
        for nav in quick_navs:
            if any(k in q_lower for k in nav["keys"]) or q_lower in nav["title"].lower():
                results.append({
                    "category": "Quick Navigation",
                    "title": nav["title"],
                    "subtitle": nav["subtitle"],
                    "action": nav["action"],
                    "icon": "⚡"
                })

        # 2. Ledgers matching query
        ledger_rows = cur.execute("""
            SELECT l.id, l.name, g.name as group_name, l.opening_balance, l.opening_balance_type
            FROM ledgers l
            LEFT JOIN groups g ON l.group_id = g.id
            WHERE l.name LIKE ? OR g.name LIKE ?
            ORDER BY 
                CASE WHEN l.name LIKE ? THEN 0 ELSE 1 END,
                l.name ASC
            LIMIT 8
        """, (like_q, like_q, f"{q}%")).fetchall()

        for lr in ledger_rows:
            lid = lr["id"]
            bal_row = cur.execute("""
                SELECT COALESCE(SUM(CASE WHEN entry_type = 'Dr' THEN amount ELSE -amount END), 0.0)
                FROM voucher_entries
                WHERE ledger_id = ?
            """, (lid,)).fetchone()
            entry_net = bal_row[0] if bal_row else 0.0
            op = lr["opening_balance"] or 0.0
            op_net = op if (lr["opening_balance_type"] or "Dr") == "Dr" else -op
            net = op_net + entry_net
            bal_str = f"₹{abs(net):,.2f} {'Dr' if net >= 0 else 'Cr'}"

            results.append({
                "category": "Ledger",
                "title": lr["name"],
                "subtitle": f"{lr['group_name'] or 'No Group'} • Balance: {bal_str}",
                "action": "open-ledger-statement",
                "ledger_id": lr["id"],
                "ledger_name": lr["name"],
                "icon": "📖"
            })

        # 3. Groups matching query
        grp_rows = cur.execute("""
            SELECT id, name FROM groups
            WHERE name LIKE ?
            ORDER BY name ASC
            LIMIT 5
        """, (like_q,)).fetchall()

        for gr in grp_rows:
            results.append({
                "category": "Account Group",
                "title": gr["name"],
                "subtitle": "Group Summary & Drill-down",
                "action": "open-group-summary",
                "group_id": gr["id"],
                "icon": "📁"
            })

        # 4. Vouchers matching query
        vch_rows = cur.execute("""
            SELECT v.id, v.voucher_number, v.voucher_type, v.date, v.total_amount, v.narration, pl.name as party_name
            FROM vouchers v
            LEFT JOIN ledgers pl ON v.party_ledger_id = pl.id
            WHERE v.voucher_number LIKE ? 
               OR v.narration LIKE ? 
               OR pl.name LIKE ?
               OR v.date LIKE ?
            ORDER BY v.date DESC, v.id DESC
            LIMIT 8
        """, (like_q, like_q, like_q, like_q)).fetchall()

        for vr in vch_rows:
            narr = (vr["narration"] or "").strip()
            narr_snip = f" - {narr[:40]}..." if len(narr) > 40 else (f" - {narr}" if narr else "")
            party = vr["party_name"] or "General"
            amt = vr["total_amount"] or 0.0
            results.append({
                "category": "Voucher",
                "title": f"#{vr['voucher_number']} {vr['voucher_type']} ({vr['date']})",
                "subtitle": f"{party}: ₹{amt:,.2f}{narr_snip}",
                "action": "edit-voucher",
                "voucher_id": vr["id"],
                "voucher_type": vr["voucher_type"],
                "icon": "📝"
            })

        self.send_json({"results": results})

    # --- Feature 6: Auto & Manual Backup Snapshot ---

    def handle_auto_backup(self, conn):
        try:
            import os
            os.makedirs("backups", exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            dst_fn = f"backups/esamsara_auto_{ts}.db"
            
            bck_conn = sqlite3.connect(dst_fn)
            with bck_conn:
                conn.backup(bck_conn)
            bck_conn.close()

            # Rotate: Keep only latest 15
            auto_backups = sorted([
                os.path.join("backups", f) 
                for f in os.listdir("backups") 
                if f.startswith("esamsara_auto_") and f.endswith(".db")
            ])
            removed = []
            while len(auto_backups) > 15:
                oldest = auto_backups.pop(0)
                try:
                    os.remove(oldest)
                    removed.append(oldest)
                except Exception:
                    pass

            self.send_json({
                "success": True,
                "backup_file": dst_fn,
                "total_retained": len(auto_backups),
                "cleaned": removed
            })
        except Exception as e:
            self.send_json({"error": str(e)}, 500)

    def handle_export_tally_xml(self, query):
        import export_manager
        year = (query.get("year", [""])[0] or "").strip() or None
        from_date = (query.get("from_date", [""])[0] or "").strip() or None
        to_date = (query.get("to_date", [""])[0] or "").strip() or None
        company = (query.get("company", [""])[0] or "").strip() or "Srikanth(2023-26)"
        xml_text = export_manager.generate_tally_xml(
            DB_PATH,
            year=year,
            from_date=from_date,
            to_date=to_date,
            company_name=company
        )
        if from_date or to_date:
            fn = f"eSamsara_Tally_Vouchers_{from_date or 'Start'}_to_{to_date or 'End'}.xml"
        else:
            fn = f"eSamsara_Tally_Vouchers_{year or 'All'}.xml"
        self.send_file_download(xml_text.encode("utf-8"), "application/xml; charset=utf-8", fn)

    def handle_export_tally_xml_selected(self, data):
        import export_manager
        raw_ids = data.get("ids", [])
        if not isinstance(raw_ids, list) or not raw_ids:
            self.send_json({"error": "No voucher IDs provided"}, 400)
            return
        company = (data.get("company") or "").strip() or "Srikanth(2023-26)"
        ledger_name = (data.get("ledger_name") or "Selected").strip()
        safe_ledger = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in ledger_name)
        xml_text = export_manager.generate_tally_xml(DB_PATH, company_name=company, voucher_ids=raw_ids)
        if not xml_text:
            self.send_json({"error": "No valid voucher IDs provided"}, 400)
            return
        fn = f"eSamsara_Tally_{safe_ledger}_{len(set(raw_ids))}_vouchers.xml"
        log_activity("EXPORT_TALLY_XML_SELECTED", f"Exported {len(set(raw_ids))} vouchers for {ledger_name} ({company})", "export")
        self.send_file_download(xml_text.encode("utf-8"), "application/xml; charset=utf-8", fn)

    def handle_export_csv(self):
        import export_manager
        csv_text = export_manager.generate_csv_vouchers(DB_PATH)
        today = datetime.now().strftime("%Y%m%d")
        fn = f"eSamsara_Vouchers_{today}.csv"
        log_activity("EXPORT_CSV", f"Exported all vouchers CSV ({fn})", "export")
        self.send_file_download(csv_text.encode("utf-8-sig"), "text/csv; charset=utf-8", fn)

    def handle_export_db(self):
        with open(DB_PATH, "rb") as f:
            db_bytes = f.read()
        today = datetime.now().strftime("%Y%m%d")
        fn = f"esamsara_backup_{today}.db"
        log_activity("EXPORT_DB", f"Downloaded raw database backup ({fn})", "export")
        self.send_file_download(db_bytes, "application/octet-stream", fn)

    def handle_export_mobile_masters(self, conn):
        cur = conn.cursor()
        cur.execute("""
            SELECT l.id, l.name, g.name as group_name, g.nature
            FROM ledgers l
            JOIN groups g ON l.group_id = g.id
            ORDER BY l.name ASC
        """)
        ledgers = [
            {"id": r[0], "name": r[1], "group_name": r[2], "nature": r[3]}
            for r in cur.fetchall()
        ]
        accounts = [
            l for l in ledgers
            if l["group_name"] in ("Bank Accounts", "Cash-in-hand")
        ]
        payload = {
            "app": "e-Samsara",
            "version": 1,
            "exported_at": datetime.now().isoformat(),
            "ledgers": ledgers,
            "accounts": accounts
        }
        json_bytes = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        log_activity("EXPORT_MOBILE_MASTERS", f"Exported {len(ledgers)} ledgers & {len(accounts)} Cash/Bank accounts", "export")
        self.send_file_download(json_bytes, "application/json; charset=utf-8", "esamsara_masters.json")

    def handle_get_handover_meta(self):
        meta = family_handover.load_handover_meta(handover_meta_path())
        meta["company"] = ACTIVE_COMPANY or "e-Samsara"
        meta["family_members"] = family_handover.read_family_members(
            os.path.join(BASE_DIR, "family_members.txt")
        )
        self.send_json(meta)

    def handle_export_handover_viewer(self):
        viewer_path = os.path.join(UI_DIR, "family_handover_viewer.html")
        if not os.path.isfile(viewer_path):
            self.send_json({"error": "Handover viewer template not found."}, 404)
            return
        with open(viewer_path, "rb") as fh:
            html_bytes = fh.read()
        log_activity("EXPORT_HANDOVER_VIEWER", "Downloaded standalone Family Handover Viewer HTML", "export")
        self.send_file_download(html_bytes, "text/html; charset=utf-8", "eSamsara_Family_Handover_Viewer.html")

    def handle_build_handover_snapshot(self, conn, data):
        meta_file = handover_meta_path()
        save_meta = bool(data.get("save_meta", True))
        notes = str(data.get("emergency_notes") or "")
        contacts = data.get("contacts") if isinstance(data.get("contacts"), list) else []
        drive_folder = str(data.get("drive_folder_path") or "").strip().strip('"')
        if save_meta:
            saved = family_handover.save_handover_meta(meta_file, {
                "emergency_notes": notes,
                "contacts": contacts,
                "drive_folder_path": drive_folder,
                "last_exported_at": datetime.now().isoformat(timespec="seconds"),
            })
            notes = saved["emergency_notes"]
            contacts = saved["contacts"]
        snapshot = family_handover.build_handover_snapshot(
            conn,
            company_name=ACTIVE_COMPANY or "e-Samsara",
            register_path=str(investment_register_path()),
            family_members_path=os.path.join(BASE_DIR, "family_members.txt"),
            emergency_notes=notes,
            contacts=contacts,
        )
        log_activity(
            "EXPORT_HANDOVER_SNAPSHOT",
            f"Prepared encrypted Family Handover snapshot for {snapshot['company']}",
            "export",
        )
        self.send_json(snapshot)

    def handle_save_handover_to_folder(self, data):
        folder = str(data.get("folder_path") or "").strip().strip('"')
        filename = os.path.basename(str(data.get("filename") or "").strip())
        envelope = data.get("envelope")
        include_viewer = bool(data.get("include_viewer", True))
        save_latest_copy = bool(data.get("save_latest_copy", True))
        if not folder or not os.path.isdir(folder):
            self.send_json({"error": f"Folder not found: {folder or '(empty)'}"}, 400)
            return
        if not filename or not filename.endswith(".enc.json"):
            self.send_json({"error": "Invalid encrypted backup filename."}, 400)
            return
        if not isinstance(envelope, dict) or envelope.get("format") != "esamsara-encrypted-handover":
            self.send_json({"error": "Invalid encrypted backup payload."}, 400)
            return
        target_file = os.path.join(folder, filename)
        with open(target_file, "w", encoding="utf-8") as fh:
            json.dump(envelope, fh, ensure_ascii=False, indent=2)
        saved_files = [target_file]
        if save_latest_copy:
            latest_file = os.path.join(folder, "eSamsara_Family_Handover_Latest.enc.json")
            if os.path.normcase(os.path.abspath(latest_file)) != os.path.normcase(os.path.abspath(target_file)):
                with open(latest_file, "w", encoding="utf-8") as fh:
                    json.dump(envelope, fh, ensure_ascii=False, indent=2)
                saved_files.append(latest_file)
        if include_viewer:
            viewer_src = os.path.join(UI_DIR, "family_handover_viewer.html")
            if os.path.isfile(viewer_src):
                viewer_dst = os.path.join(folder, "eSamsara_Family_Handover_Viewer.html")
                with open(viewer_src, "rb") as src, open(viewer_dst, "wb") as dst:
                    dst.write(src.read())
                saved_files.append(viewer_dst)
        family_handover.save_handover_meta(handover_meta_path(), {
            "drive_folder_path": folder,
            "last_exported_at": datetime.now().isoformat(timespec="seconds"),
        })
        log_activity("SAVE_HANDOVER_FOLDER", f"Saved encrypted handover backup to {target_file}", "export")
        self.send_json({"ok": True, "saved_files": saved_files})

    def handle_export_handover_pdf(self, conn, data):
        password = str(data.get("password") or "")
        if len(password) < 8:
            self.send_json({"error": "PDF password must be at least 8 characters."}, 400)
            return
        folder = str(data.get("folder_path") or "").strip().strip('"')
        filename = os.path.basename(str(data.get("filename") or "").strip())
        save_latest_copy = bool(data.get("save_latest_copy", True))
        mask_accounts = bool(data.get("mask_accounts", True))
        notes = str(data.get("emergency_notes") or "")
        contacts = data.get("contacts") if isinstance(data.get("contacts"), list) else []

        snapshot = family_handover.build_handover_snapshot(
            conn,
            company_name=ACTIVE_COMPANY or "e-Samsara",
            register_path=str(investment_register_path()),
            family_members_path=os.path.join(BASE_DIR, "family_members.txt"),
            emergency_notes=notes,
            contacts=contacts,
        )
        pdf_bytes = family_handover.build_handover_pdf(
            snapshot,
            password=password,
            mask_accounts=mask_accounts,
        )
        if not filename or not filename.lower().endswith(".pdf"):
            safe_co = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in snapshot["company"])
            date_str = datetime.now().strftime("%Y-%m-%d")
            filename = f"eSamsara_Family_Handover_{safe_co}_{date_str}.pdf"

        if folder:
            if not os.path.isdir(folder):
                self.send_json({"error": f"Folder not found: {folder}"}, 400)
                return
            target_file = os.path.join(folder, filename)
            with open(target_file, "wb") as fh:
                fh.write(pdf_bytes)
            saved_files = [target_file]
            if save_latest_copy:
                latest_file = os.path.join(folder, "eSamsara_Family_Handover_Latest.pdf")
                if os.path.normcase(os.path.abspath(latest_file)) != os.path.normcase(os.path.abspath(target_file)):
                    with open(latest_file, "wb") as fh:
                        fh.write(pdf_bytes)
                    saved_files.append(latest_file)
            log_activity("EXPORT_HANDOVER_PDF", f"Saved password-protected PDF to {target_file}", "export")
            self.send_json({"ok": True, "saved_files": saved_files})
            return

        log_activity("EXPORT_HANDOVER_PDF", f"Downloaded password-protected PDF ({filename})", "export")
        self.send_file_download(pdf_bytes, "application/pdf", filename)

    def handle_get_logs(self):
        logs = read_activity_logs()
        self.send_json({
            "logs": list(reversed(logs)),
            "count": len(logs),
            "file": os.path.basename(ACTIVITY_LOG_PATH)
        })

    def handle_export_logs(self):
        logs = read_activity_logs()
        json_bytes = json.dumps(logs, ensure_ascii=False, indent=2).encode("utf-8")
        today = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.send_file_download(json_bytes, "application/json; charset=utf-8", f"activity_logs_{today}.json")

    def handle_clear_logs(self, data):
        logs = read_activity_logs()
        archive_file = None
        if logs and data.get("archive", True):
            archive_name = f"activity_logs_archive_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            archive_path = os.path.join(BASE_DIR, archive_name)
            with open(archive_path, "w", encoding="utf-8") as af:
                json.dump(logs, af, ensure_ascii=False, indent=2)
            archive_file = archive_name
        write_activity_logs([])
        log_activity("LOGS_ARCHIVED_CLEARED", f"Archived {len(logs)} logs to {archive_file or 'none'} and cleared active log", "system")
        self.send_json({"success": True, "archived_count": len(logs), "archive_file": archive_file})

    def handle_restore_db(self, data):
        filename = data.get("filename", "backup.db")
        data_b64 = data.get("data_base64", "")
        mode = data.get("mode", "merge")

        if not data_b64:
            self.send_json({"error": "No database file data received"}, 400)
            return
        if mode not in ("replace", "merge"):
            self.send_json({"error": "Choose Merge or Replace to restore a database."}, 400)
            return

        try:
            raw_bytes = base64.b64decode(data_b64, validate=True)
        except (binascii.Error, TypeError, ValueError):
            self.send_json({"error": "Invalid database upload encoding."}, 400)
            return

        try:
            if mode == "replace":
                res = db_manager.restore_database_replace(raw_bytes, DB_PATH)
            else:
                res = db_manager.restore_database_merge(raw_bytes, DB_PATH)
            log_activity("PRE_RESTORE_BACKUP", f"Auto-backup before restore: {res['safety_backup']}", "export")
            log_activity("RESTORE_DB", f"Restored database ({mode}) from {filename}", "system")
            self.send_json(res)
        except ValueError as e:
            self.send_json({"error": str(e)}, 400)

    def handle_erase_db(self, data):
        confirmation = data.get("confirmation")
        if not isinstance(confirmation, str) or confirmation.strip().upper() != "RESET":
            self.send_json({"error": "Type RESET to confirm erasing the database."}, 400)
            return
        res = db_manager.erase_database(DB_PATH)
        log_activity("ERASE_DB", f"Database reset. Safety backup: {res['safety_backup']}", "system")
        self.send_json(res)

    def handle_import_uploaded_xml(self, data):
        filename = data.get("filename", "uploaded_data.xml")
        content = data.get("content", "")
        extension = os.path.splitext(filename)[1].lower()
        if extension in (".db", ".sqlite", ".sqlite3"):
            self.send_json({
                "error": "This is a SQLite .db database backup file. Please use the 'Restore / Import DB' option.",
                "is_db_file": True
            }, 400)
            return

        try:
            if data.get("data_base64"):
                content = base64.b64decode(data["data_base64"], validate=True)
            if not content:
                raise ValueError("No file content received.")
            is_csv = extension == ".csv" or (
                extension != ".xml" and isinstance(content, str)
                and not content.lstrip("\ufeff \t\r\n").startswith("<") and "," in content.split("\n", 1)[0]
            )
            if is_csv:
                from sync_csv_vouchers import sync_csv_data
                res = sync_csv_data(content, is_content=True, file_label=filename, db_path=DB_PATH)
            else:
                from sync_tally_vouchers import sync_xml_data
                res = sync_xml_data(content, is_content=True, file_label=filename, db_path=DB_PATH)
            self.send_json(res)
        except (ValueError, ET.ParseError, binascii.Error) as e:
            self.send_json({"error": str(e)}, 400)

    # ==========================================================================
    # FEATURE: MULTI-YEAR RETIREMENT & INCOME PROJECTIONS (My_Deposits.csv)
    # ==========================================================================
    def handle_sync_projections_from_investments(self, conn):
        """Upsert active instruments from the company's Tally Investment Register into deposit_projections."""
        reg = investments_register.read_register(investment_register_path())
        active = [item for item in reg.get("investments", {}).values() if item.get("status", "ACTIVE") == "ACTIVE"]
        if not active:
            self.send_json({"error": "No active investments found in the Investment Register."}, 400)
            return

        cur = conn.cursor()
        inserted = updated = 0
        next_sno = (cur.execute("SELECT COALESCE(MAX(sno), 0) FROM deposit_projections").fetchone()[0] or 0) + 1
        current_year = datetime.now().year

        for item in active:
            inv_id = (item.get("investment_id") or "").strip()
            if not inv_id:
                continue
            tag = f"[INV:{inv_id}]"
            title = (item.get("tally_ledger") or item.get("plan_or_series") or inv_id).strip()
            ac_ref = (item.get("account_ref") or "").strip()
            policy_type = (item.get("type") or "").strip()
            provider = (item.get("provider") or "").strip()
            nominee = (item.get("nominee") or "").strip()
            opened = (item.get("start_date") or "").strip()
            maturity = (item.get("maturity_date") or "").strip()
            status = (item.get("status") or "ACTIVE").title()
            try:
                principal = float(item.get("principal") or 0)
            except ValueError:
                principal = 0.0
            try:
                roi = float(item.get("rate_percent") or 0)
            except ValueError:
                roi = 0.0
            try:
                approx_int = float(item.get("approx_interest") or 0)
            except ValueError:
                approx_int = 0.0
            payout_freq = (item.get("payout_frequency") or "").strip().upper()
            interval_labels = {
                "MONTHLY": "Monthly",
                "QUARTERLY": "Quarterly",
                "HALF_YEARLY": "Half-Yearly",
                "YEARLY": "Yearly",
                "AT_MATURITY": "At Maturity",
                "AFTER_MATURITY_LIFETIME": "Lifetime",
                "NONE": "None",
            }
            interval_label = interval_labels.get(payout_freq, "")

            if payout_freq == "NONE":
                annual_int = 0.0
            elif principal > 0 and roi > 0 and payout_freq != "AT_MATURITY":
                annual_int = round(principal * roi / 100.0, 2)
            elif approx_int > 0:
                mult = {"MONTHLY": 12, "QUARTERLY": 4, "HALF_YEARLY": 2}.get(payout_freq, 1)
                annual_int = round(approx_int * mult, 2)
            elif principal > 0 and roi > 0:
                annual_int = round(principal * roi / 100.0, 2)
            else:
                annual_int = 0.0

            existing = cur.execute(
                "SELECT id, cashflows_json, remarks, interval FROM deposit_projections WHERE remarks LIKE ? OR (lower(title) = lower(?) AND remarks NOT LIKE '%[INV:%') LIMIT 1",
                (f"%{tag}%", title),
            ).fetchone()

            def _build_auto_cashflows():
                if payout_freq == "NONE" or annual_int <= 0:
                    return {}
                op_y = int(opened[:4]) if len(opened) >= 4 and opened[:4].isdigit() else None
                mat_y = int(maturity[:4]) if len(maturity) >= 4 and maturity[:4].isdigit() else None
                if payout_freq == "AT_MATURITY":
                    return {str(mat_y): annual_int} if mat_y is not None else {}
                if payout_freq == "AFTER_MATURITY_LIFETIME":
                    start_y = mat_y if mat_y is not None else (op_y or current_year)
                    return {str(y): annual_int for y in range(max(2020, start_y), 2083)}
                # Fallback heuristic when payout_frequency is not explicitly set
                if not payout_freq and (
                    policy_type in ("LIC_ANNUITY", "APY")
                    or "jeevan umang" in title.casefold()
                    or "jeevan utsav" in title.casefold()
                ):
                    start_y = mat_y if mat_y is not None else (op_y or current_year)
                    return {str(y): annual_int for y in range(max(2020, start_y), 2083)}
                start_y = op_y if op_y is not None else current_year
                end_y = mat_y if mat_y is not None else min(start_y + 10, 2082)
                return {str(y): annual_int for y in range(max(2020, start_y), min(2082, max(start_y, end_y)) + 1)}

            if existing:
                old_cf = {}
                if existing["cashflows_json"]:
                    try:
                        old_cf = json.loads(existing["cashflows_json"])
                    except Exception:
                        old_cf = {}
                # When payout_frequency is explicitly chosen, rebuild cashflows to avoid stale years.
                if payout_freq:
                    old_cf = _build_auto_cashflows()
                elif not old_cf and annual_int > 0:
                    old_cf = _build_auto_cashflows()
                new_interval = interval_label or (existing["interval"] or "")
                remarks = existing["remarks"] or ""
                if tag not in remarks:
                    remarks = f"{remarks} {tag}".strip()
                cur.execute(
                    """
                    UPDATE deposit_projections
                    SET title=?, account_number=?, policy_type=?, interval=?, institution=?, nominee=?,
                        opened_date=?, maturity_date=?, roi=?, principal=?, expected_interest=?,
                        status=?, remarks=?, cashflows_json=?
                    WHERE id=?
                    """,
                    (title, ac_ref, policy_type, new_interval, provider, nominee, opened, maturity,
                     roi, principal, annual_int, status, remarks, json.dumps(old_cf), existing["id"]),
                )
                updated += 1
            else:
                cf = _build_auto_cashflows()
                cur.execute(
                    """
                    INSERT INTO deposit_projections
                        (sno, title, account_number, policy_type, interval, institution, branch,
                         nominee, opened_date, maturity_date, roi, principal, premium,
                         expected_interest, status, remarks, cashflows_json)
                    VALUES (?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
                    """,
                    (next_sno, title, ac_ref, policy_type, interval_label, provider, nominee, opened, maturity,
                     roi, principal, annual_int, status, tag, json.dumps(cf)),
                )
                next_sno += 1
                inserted += 1

        conn.commit()
        self.send_json({"success": True, "inserted": inserted, "updated": updated, "total": inserted + updated})

    def handle_projections_actual_vs_projected(self, conn, query):
        year_str = (query.get("year", [str(datetime.now().year)])[0] or str(datetime.now().year)).strip()
        if not year_str.isdigit() or len(year_str) != 4:
            self.send_json({"error": "Provide a valid 4-digit year."}, 400)
            return
        cur = conn.cursor()
        projected = 0.0
        for row in cur.execute("SELECT cashflows_json FROM deposit_projections").fetchall():
            if not row["cashflows_json"]:
                continue
            try:
                cf = json.loads(row["cashflows_json"])
                amt = float(cf.get(year_str, 0) or 0)
                if amt > 0:
                    projected += amt
            except Exception:
                pass
        actual_row = cur.execute(
            """
            SELECT COALESCE(SUM(CASE WHEN ve.entry_type = 'Cr' THEN ve.amount ELSE -ve.amount END), 0.0)
            FROM voucher_entries ve
            JOIN vouchers v ON v.id = ve.voucher_id
            JOIN ledgers l ON l.id = ve.ledger_id
            JOIN groups g ON g.id = l.group_id
            WHERE g.nature = 'Income' AND v.date LIKE ?
            """,
            (f"{year_str}-%",),
        ).fetchone()
        actual = round(float(actual_row[0] or 0.0), 2)
        projected = round(projected, 2)
        variance = round(actual - projected, 2)
        pct = round((actual / projected) * 100.0, 1) if projected > 0 else 0.0
        self.send_json({
            "year": year_str,
            "projected_total": projected,
            "actual_total": actual,
            "variance": variance,
            "pct_achieved": pct,
        })

    def handle_get_projections(self, conn, query):
        cur = conn.cursor()
        rows = cur.execute("""
            SELECT id, sno, title, account_number, policy_type, interval, institution,
                   branch, nominee, opened_date, maturity_date, roi, principal,
                   premium, expected_interest, status, remarks, cashflows_json
            FROM deposit_projections
            ORDER BY sno ASC, id ASC
        """).fetchall()

        items = []
        years = list(range(2020, 2083))
        year_totals = {y: 0.0 for y in years}
        year_inflows = {y: 0.0 for y in years}
        year_outflows = {y: 0.0 for y in years}

        import json
        for r in rows:
            cf = {}
            if r["cashflows_json"]:
                try:
                    cf = json.loads(r["cashflows_json"])
                except Exception:
                    cf = {}

            for y_str, amt in cf.items():
                try:
                    y_int = int(y_str)
                    if y_int in year_totals:
                        amt_flt = float(amt)
                        year_totals[y_int] += amt_flt
                        if amt_flt >= 0:
                            year_inflows[y_int] += amt_flt
                        else:
                            year_outflows[y_int] += amt_flt
                except Exception:
                    pass

            items.append({
                "id": r["id"],
                "sno": r["sno"],
                "title": r["title"] or "",
                "account_number": r["account_number"] or "",
                "policy_type": r["policy_type"] or "",
                "interval": r["interval"] or "",
                "institution": r["institution"] or "",
                "branch": r["branch"] or "",
                "nominee": r["nominee"] or "",
                "opened_date": r["opened_date"] or "",
                "maturity_date": r["maturity_date"] or "",
                "roi": r["roi"] or 0.0,
                "principal": r["principal"] or 0.0,
                "premium": r["premium"] or 0.0,
                "expected_interest": r["expected_interest"] or 0.0,
                "status": r["status"] or "Active",
                "remarks": r["remarks"] or "",
                "cashflows": cf
            })

        year_summaries = {}
        for y in years:
            net = year_totals[y]
            year_summaries[str(y)] = {
                "year": y,
                "srikanth_age": y - 1982,
                "bhavana_age": y - 1986,
                "krishna_age": y - 2013,
                "total_inflow": round(year_inflows[y], 2),
                "total_outflow": round(year_outflows[y], 2),
                "net_amount": round(net, 2),
                "monthly_average": round(net / 12.0, 2)
            }

        self.send_json({
            "items": items,
            "years": years,
            "year_summaries": year_summaries,
            "total_count": len(items)
        })

    def handle_update_projection_cell(self, conn, data):
        cur = conn.cursor()
        item_id = data.get("id")
        year = str(data.get("year", "")).strip()
        amount = float(data.get("amount", 0.0) or 0.0)

        if not item_id or not year:
            self.send_json({"error": "Missing item id or year"}, 400)
            return

        row = cur.execute("SELECT cashflows_json FROM deposit_projections WHERE id = ?", (item_id,)).fetchone()
        if not row:
            self.send_json({"error": "Projection item not found"}, 404)
            return

        import json
        cf = json.loads(row[0]) if row[0] else {}
        if amount == 0.0 and year in cf:
            del cf[year]
        else:
            cf[year] = amount

        cur.execute("UPDATE deposit_projections SET cashflows_json = ? WHERE id = ?", (json.dumps(cf), item_id))
        conn.commit()
        self.send_json({"success": True, "id": item_id, "year": year, "amount": amount})

    def handle_save_projection_item(self, conn, data):
        cur = conn.cursor()
        item_id = data.get("id")
        title = data.get("title", "").strip()
        account_number = data.get("account_number", "").strip()
        policy_type = data.get("policy_type", "").strip()
        interval = data.get("interval", "").strip()
        institution = data.get("institution", "").strip()
        branch = data.get("branch", "").strip()
        nominee = data.get("nominee", "").strip()
        opened_date = data.get("opened_date", "").strip()
        maturity_date = data.get("maturity_date", "").strip()
        roi = float(data.get("roi", 0.0) or 0.0)
        principal = float(data.get("principal", 0.0) or 0.0)
        premium = float(data.get("premium", 0.0) or 0.0)
        expected_interest = float(data.get("expected_interest", 0.0) or 0.0)
        status = data.get("status", "Active").strip()
        remarks = data.get("remarks", "").strip()
        cashflows = data.get("cashflows", {})

        import json
        cf_json = json.dumps(cashflows) if isinstance(cashflows, dict) else "{}"

        if item_id:
            cur.execute("""
                UPDATE deposit_projections
                SET title=?, account_number=?, policy_type=?, interval=?, institution=?,
                    branch=?, nominee=?, opened_date=?, maturity_date=?, roi=?, principal=?,
                    premium=?, expected_interest=?, status=?, remarks=?, cashflows_json=?
                WHERE id=?
            """, (title, account_number, policy_type, interval, institution,
                  branch, nominee, opened_date, maturity_date, roi, principal,
                  premium, expected_interest, status, remarks, cf_json, item_id))
        else:
            max_sno = cur.execute("SELECT COALESCE(MAX(sno), 0) + 1 FROM deposit_projections").fetchone()[0]
            cur.execute("""
                INSERT INTO deposit_projections
                (sno, title, account_number, policy_type, interval, institution, branch,
                 nominee, opened_date, maturity_date, roi, principal, premium,
                 expected_interest, status, remarks, cashflows_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (max_sno, title, account_number, policy_type, interval, institution,
                  branch, nominee, opened_date, maturity_date, roi, principal,
                  premium, expected_interest, status, remarks, cf_json))
        conn.commit()
        self.send_json({"success": True, "id": item_id or cur.lastrowid})

    def handle_delete_projection_item(self, conn, data):
        cur = conn.cursor()
        item_id = data.get("id")
        if item_id:
            cur.execute("DELETE FROM deposit_projections WHERE id = ?", (item_id,))
            conn.commit()
        self.send_json({"success": True})

    def handle_export_projections_csv(self, conn):
        cur = conn.cursor()
        rows = cur.execute("""
            SELECT id, sno, title, account_number, policy_type, interval, institution,
                   branch, nominee, opened_date, maturity_date, roi, principal,
                   premium, expected_interest, status, remarks, cashflows_json
            FROM deposit_projections
            ORDER BY sno ASC, id ASC
        """).fetchall()

        import csv, io, json
        years = list(range(2020, 2083))
        out = io.StringIO()
        writer = csv.writer(out)

        # Row 1: Srikanth Age
        r1 = [""] * 16
        r1[15] = "Srikanth Age"
        for y in years:
            r1.append(str(y - 1982))
        writer.writerow(r1)

        # Row 2: Bhavana Age
        r2 = [""] * 16
        r2[15] = "my wife Bhavana Age"
        for y in years:
            r2.append(str(y - 1986))
        writer.writerow(r2)

        # Row 3: Headers
        r3 = ["sno", "Bank-FD Type", "A/c NO", "Type", "Interest_Paid_Interval", "Bank", "Branch",
              "Nomini", "Opened", "Meturity", "I.R", " Principle ", " Premium/Sub ", " App.interest ",
              "Status", "Remarks"]
        for y in years:
            r3.append(str(y))
        writer.writerow(r3)

        year_totals = {y: 0.0 for y in years}

        # Data rows
        for r in rows:
            cf = json.loads(r["cashflows_json"]) if r["cashflows_json"] else {}
            row_data = [
                r["sno"],
                r["title"] or "",
                r["account_number"] or "",
                r["policy_type"] or "",
                r["interval"] or "",
                r["institution"] or "",
                r["branch"] or "",
                r["nominee"] or "",
                r["opened_date"] or "",
                r["maturity_date"] or "",
                f"{r['roi']:.2f}%" if r["roi"] else "",
                f"₹ {r['principal']:,.2f}" if r["principal"] else "",
                f"₹ {r['premium']:,.2f}" if r["premium"] else "",
                f"₹ {r['expected_interest']:,.2f}" if r["expected_interest"] else "",
                r["status"] or "Active",
                r["remarks"] or ""
            ]
            for y in years:
                amt = float(cf.get(str(y), 0.0))
                if amt != 0.0:
                    row_data.append(f"₹ {amt:,.2f}")
                    year_totals[y] += amt
                else:
                    row_data.append("")
            writer.writerow(row_data)

        # Total Row
        tot_row = [""] * 16
        tot_row[15] = "TOTAL ANNUAL INFLOW"
        for y in years:
            tot = year_totals[y]
            tot_row.append(f"₹ {tot:,.2f}" if tot != 0.0 else "")
        writer.writerow(tot_row)

        # Monthly Average Row
        mo_row = [""] * 16
        mo_row[15] = "MONTHLY AVERAGE"
        for y in years:
            tot = year_totals[y]
            mo_row.append(f"₹ {tot/12.0:,.2f}" if tot != 0.0 else "")
        writer.writerow(mo_row)

        csv_bytes = ("\ufeff" + out.getvalue()).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", 'attachment; filename="e-Samsara_LongTerm_Deposit_Projections.csv"')
        self.send_header("Content-Length", str(len(csv_bytes)))
        self.end_headers()
        self.wfile.write(csv_bytes)

    def handle_import_projections_csv(self, conn, data):
        cur = conn.cursor()
        csv_text = data.get("csv_content", "").strip()

        if not csv_text:
            self.send_json({"error": "No CSV content provided"}, 400)
            return

        import csv, io, json, re
        delimiter = "\t" if ("\t" in csv_text and "," not in csv_text.splitlines()[0]) else ","
        reader = csv.reader(io.StringIO(csv_text), delimiter=delimiter)
        rows = list(reader)

        if len(rows) < 4:
            self.send_json({"error": "Invalid format. Expected header and data rows."}, 400)
            return

        header_idx = -1
        for idx, r in enumerate(rows[:5]):
            row_str = " ".join(r).lower()
            if "bank-fd" in row_str or "type" in row_str or "meturity" in row_str or "principle" in row_str:
                header_idx = idx
                break

        if header_idx == -1:
            header_idx = 2 if len(rows) > 2 else 0

        header_row = rows[header_idx]
        year_cols = []
        for idx in range(16, len(header_row)):
            h = header_row[idx]
            cleaned = re.sub(r'[^\d]', '', h)
            if len(cleaned) == 4 and cleaned.isdigit():
                year_cols.append((idx, int(cleaned)))

        def clean_num(val):
            if not val:
                return 0.0
            cleaned = val.replace('?', '').replace('₹', '').replace(',', '').strip()
            is_neg = '-' in cleaned
            cleaned = re.sub(r'[^\d.]', '', cleaned)
            try:
                n = float(cleaned)
                return -n if is_neg else n
            except Exception:
                return 0.0

        cur.execute("DELETE FROM deposit_projections")

        imported_count = 0
        for r_idx in range(header_idx + 1, len(rows)):
            r = rows[r_idx]
            if not r or len(r) < 2 or not r[1].strip():
                continue
            first_col_lower = r[1].strip().lower()
            if "total" in first_col_lower or "average" in first_col_lower:
                continue

            sno_str = r[0].strip()
            sno = int(sno_str) if sno_str.isdigit() else (imported_count + 1)
            title = r[1].strip()
            acc_no = r[2].strip() if len(r) > 2 else ""
            policy_type = r[3].strip() if len(r) > 3 else ""
            interval = r[4].strip() if len(r) > 4 else ""
            bank = r[5].strip() if len(r) > 5 else ""
            branch = r[6].strip() if len(r) > 6 else ""
            nominee = r[7].strip() if len(r) > 7 else ""
            opened = r[8].strip() if len(r) > 8 else ""
            maturity = r[9].strip() if len(r) > 9 else ""
            roi = clean_num(r[10]) if len(r) > 10 else 0.0
            principal = clean_num(r[11]) if len(r) > 11 else 0.0
            premium = clean_num(r[12]) if len(r) > 12 else 0.0
            expected_int = clean_num(r[13]) if len(r) > 13 else 0.0
            status = r[14].strip() if len(r) > 14 else "Active"
            remarks = r[15].strip() if len(r) > 15 else ""

            cashflows = {}
            for col_idx, yr in year_cols:
                if col_idx < len(r):
                    val_str = r[col_idx].strip()
                    if val_str:
                        num = clean_num(val_str)
                        if num != 0:
                            cashflows[str(yr)] = num

            cur.execute("""
                INSERT INTO deposit_projections
                (sno, title, account_number, policy_type, interval, institution, branch, nominee,
                 opened_date, maturity_date, roi, principal, premium, expected_interest, status, remarks, cashflows_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (sno, title, acc_no, policy_type, interval, bank, branch, nominee,
                  opened, maturity, roi, principal, premium, expected_int, status, remarks, json.dumps(cashflows)))
            imported_count += 1

        conn.commit()
        self.send_json({"success": True, "imported_count": imported_count})


def create_server(port=PORT):
    service = http.server.ThreadingHTTPServer(("127.0.0.1", port), SamsaraHandler)
    try:
        db_manager.initialize_database(DB_PATH)
    except BaseException:
        service.server_close()
        raise
    service.origin = f"http://127.0.0.1:{service.server_port}"
    service.launch_token = secrets.token_urlsafe(32)
    service.session_token = secrets.token_urlsafe(32)
    service.launch_url = f"{service.origin}/?launch={service.launch_token}"
    service.database_lock = threading.Lock()
    service.live_tally_preview = None
    return service


def run():
    with create_server() as service:
        print(f"Open e-Samsara at {service.launch_url}")
        try:
            service.serve_forever()
        except KeyboardInterrupt:
            pass

if __name__ == "__main__":
    run()

