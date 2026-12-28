import base64
import json
import shutil
import sqlite3
import tempfile
import unittest
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from urllib.parse import urlsplit

import db_manager
import export_manager
import server
import sync_csv_vouchers
import sync_tally_vouchers


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.active = self.folder / "active.db"
        db_manager.initialize_database(self.active)

    def connect(self, path=None):
        return closing(db_manager.connect_database(path or self.active))

    def old_backup(self):
        backup = self.folder / "backup.db"
        db_manager.initialize_database(backup)
        with self.connect(backup) as db, db:
            db.execute("DROP TABLE recurring_executions")
            parent = db.execute("INSERT INTO groups (name, nature) VALUES ('Fixture Parent','Expenses')").lastrowid
            child = db.execute("""
                INSERT INTO groups (name, nature, parent_id) VALUES ('Fixture Child','Expenses',?)
            """, (parent,)).lastrowid
            expense = db.execute("INSERT INTO ledgers (name, group_id) VALUES ('Fixture Expense', ?)",
                                 (child,)).lastrowid
            db.execute("INSERT INTO monthly_budgets (group_id,month_year,budget_amount) VALUES (?, '2031-01',25)",
                       (child,))
            db.execute("""
                INSERT INTO cash_verifications (date,system_balance,physical_total,difference,denominations_json)
                VALUES ('2031-01-01',0,0,0,'{}')
            """)
            db.executemany("""
                INSERT INTO recurring_rules (title,amount,debit_ledger_id,credit_ledger_id,due_day,due_date)
                VALUES ('Recurring fixture',10,?,1,1,'2031-01-01')
            """, [(expense,), (expense,)])
        return backup

    def test_replace_rejects_unrelated_sqlite_before_overwrite(self):
        before = self.active.read_bytes()
        other = self.folder / "other.db"
        with closing(sqlite3.connect(other)) as db:
            db.execute("CREATE TABLE unrelated (id INTEGER PRIMARY KEY)")
        with self.assertRaisesRegex(ValueError, "Missing table"):
            db_manager.restore_database_replace(other.read_bytes(), self.active)
        self.assertEqual(before, self.active.read_bytes())

    def test_replace_adds_new_tables_to_old_backups(self):
        result = db_manager.restore_database_replace(self.old_backup().read_bytes(), self.active)
        self.assertTrue(result["success"])
        with self.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM recurring_rules").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT count(*) FROM recurring_executions").fetchone()[0], 0)

    def test_merge_remaps_references_and_preserves_duplicate_schedules(self):
        backup = self.old_backup()
        with self.connect() as db, db:
            db.execute("INSERT INTO groups (name, nature) VALUES ('Unrelated', 'Assets')")
        for expected_count in (2, 0):
            result = db_manager.restore_database_merge(backup.read_bytes(), self.active)
            self.assertEqual(result["stats"]["rules_merged"], expected_count)
        with self.connect() as db:
            self.assertEqual(db.execute("""
                SELECT parent.name FROM groups child JOIN groups parent ON parent.id = child.parent_id
                WHERE child.name = 'Fixture Child'
            """).fetchone()[0], "Fixture Parent")
            self.assertEqual(db.execute("""
                SELECT b.budget_amount FROM monthly_budgets b JOIN groups g ON g.id=b.group_id
                WHERE g.name = 'Fixture Child'
            """).fetchone()[0], 25)
            self.assertEqual(db.execute("SELECT count(*) FROM cash_verifications").fetchone()[0], 1)
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())

    def test_late_merge_error_rolls_back_prior_tables(self):
        backup = self.old_backup()
        with self.connect() as db:
            db.execute("""
                CREATE TRIGGER reject_budget BEFORE INSERT ON monthly_budgets
                BEGIN SELECT RAISE(ABORT,'test budget write error'); END
            """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "test budget write error"):
            db_manager.restore_database_merge(backup.read_bytes(), self.active)
        with self.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM groups WHERE name LIKE 'Fixture%'").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM recurring_rules").fetchone()[0], 0)

    def test_desktop_csv_accounts_for_legacy_float_totals(self):
        mobile_csv = (
            "Date,Type,Ledger,Debit,Credit,Account,Narration\n"
            "2031-01-02,Payment,Fixture Expense,0.30,,Cash,fixture\n"
        )
        sync_csv_vouchers.sync_csv_data(mobile_csv, is_content=True, db_path=self.active)
        with self.connect() as db, db:
            db.execute("UPDATE vouchers SET total_amount = ?", (0.1 + 0.2,))
        exported = export_manager.generate_csv_vouchers(self.active)
        result = sync_csv_vouchers.sync_csv_data(exported, is_content=True, db_path=self.active)
        self.assertEqual(result["skipped_duplicates"], 1)
        self.assertEqual(result["inserted"] + result["updated"], 0)

    def test_desktop_csv_imports_numberless_split_vouchers(self):
        data = (
            "Voucher No,Voucher Type,Date,Party / Account,Narration,Total Voucher Amount,"
            "Line Ledger,Line Amount,Debit/Credit\n"
            ",Payment,2031-01-02,Cash,fixture,10,Fixture Expense,6,Dr\n"
            ",Payment,2031-01-02,Cash,fixture,10,Fixture Expense,4,Dr\n"
            ",Payment,2031-01-02,Cash,fixture,10,Cash,10,Cr\n"
        )
        result = sync_csv_vouchers.sync_csv_data(data, is_content=True, db_path=self.active)
        self.assertEqual(result["inserted"], 1)
        with self.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM voucher_entries").fetchone()[0], 3)

    def test_mobile_ids_keep_separate_payments_and_apply_only_newer_edits(self):
        header = "Date,Type,Ledger,Debit,Credit,Account,Narration,Entry ID,Revision,Previous Entry\n"
        def import_row(entry_id, revision, amount):
            row = f"2031-01-02,Payment,Expense,{amount},,Cash,fixture,{entry_id},{revision},\n"
            return sync_csv_vouchers.sync_csv_data(header + row, is_content=True, db_path=self.active)

        self.assertEqual(import_row("mobile-a", 1, 10)["inserted"], 1)
        self.assertEqual(import_row("mobile-b", 1, 10)["inserted"], 1)
        self.assertEqual(import_row("mobile-a", 2, 12)["updated"], 1)
        self.assertEqual(import_row("mobile-a", 1, 10)["skipped_duplicates"], 1)
        with self.connect() as db:
            self.assertEqual([tuple(row) for row in db.execute(
                "SELECT mobile_entry_id, total_amount FROM vouchers ORDER BY id"
            )], [("mobile-a", 12), ("mobile-b", 10)])

    def test_legacy_mobile_file_replay_remains_linked_after_correction(self):
        header = "Date,Type,Ledger,Debit,Credit,Account,Narration"
        original = header + "\n2031-01-02,Payment,Expense,10,,Cash,fixture\n"
        legacy = {"is_content": True, "db_path": self.active, "file_label": "phone.csv"}
        self.assertEqual(sync_csv_vouchers.sync_csv_data(original, **legacy)["inserted"], 1)
        corrected = (
            header + ",Entry ID,Revision,Previous Entry\n"
            '2031-01-02,Payment,Expense,12,,Cash,fixture,mobile-a,2,'
            '"[""2031-01-02"",""Payment"",""Expense"",""10"","""",""Cash"",""fixture""]"\n'
        )
        self.assertEqual(sync_csv_vouchers.sync_csv_data(corrected, **legacy)["updated"], 1)
        self.assertEqual(sync_csv_vouchers.sync_csv_data(original, **legacy)["skipped_duplicates"], 1)
        with self.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM vouchers").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT total_amount FROM vouchers").fetchone()[0], 12)

    def test_tally_uses_identity_and_rejects_imbalanced_file_atomically(self):
        def xml_voucher(remote, revision, debit, credit, number=7):
            return f"""<VOUCHER VCHTYPE="Payment" REMOTEID="{remote}">
               <DATE>20310102</DATE><VOUCHERNUMBER>{number}</VOUCHERNUMBER><ALTERID>{revision}</ALTERID>
               <PARTYLEDGERNAME>Cash</PARTYLEDGERNAME>
               <ALLLEDGERENTRIES.LIST><LEDGERNAME>Expense</LEDGERNAME><AMOUNT>{-debit}</AMOUNT>
                 <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE></ALLLEDGERENTRIES.LIST>
               <ALLLEDGERENTRIES.LIST><LEDGERNAME>Cash</LEDGERNAME><AMOUNT>{credit}</AMOUNT>
                 <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE></ALLLEDGERENTRIES.LIST></VOUCHER>"""

        def upload(*vouchers):
            return sync_tally_vouchers.sync_xml_data("<ENVELOPE>" + "".join(vouchers) + "</ENVELOPE>",
                                                      is_content=True, db_path=self.active)
        self.assertEqual(upload(xml_voucher("a", 2, 20, 20), xml_voucher("b", 1, 30, 30))["inserted"], 2)
        self.assertEqual(upload(xml_voucher("a", 1, 10, 10))["skipped_duplicates"], 1)
        with self.assertRaisesRegex(ValueError, "must balance"):
            upload(xml_voucher("c", 1, 5, 5, 8), xml_voucher("d", 1, 12, 11, 9))
        with self.connect() as db:
            self.assertEqual([tuple(row) for row in db.execute(
                "SELECT remote_id, total_amount, alter_id FROM vouchers ORDER BY id"
            )], [("a", 20, 2), ("b", 30, 1)])


class ApiTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db_path = Path(temp.name) / "api.db"
        env = patch.multiple(server, DB_PATH=str(self.db_path),
                             ACTIVITY_LOG_PATH=str(Path(temp.name) / "activity_logs.json"))
        env.start()
        self.addCleanup(env.stop)
        self.service = server.create_server(port=0)
        self.addCleanup(self.service.server_close)
        worker = Thread(target=self.service.serve_forever)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(self.service.shutdown)
        params = urlsplit(self.service.launch_url)
        status, headers, _ = self.request("/?" + params.query, authenticated=False)
        self.assertEqual(status, 303)
        self.cookie = headers["Set-Cookie"].split(";", 1)[0]

    def request(self, route, json_body=None, authenticated=True, headers=None):
        request_headers = dict(headers or {})
        if authenticated:
            request_headers["Cookie"] = self.cookie
        body = None if json_body is None else json.dumps(json_body).encode()
        if body is not None:
            request_headers["Content-Type"] = "application/json"
        with closing(HTTPConnection("127.0.0.1", self.service.server_port, timeout=5)) as client:
            client.request("GET" if body is None else "POST", route, body, request_headers)
            with client.getresponse() as response:
                result = response.read()
                if response.getheader("Content-Type", "").startswith("application/json"):
                    result = json.loads(result)
                return response.status, dict(response.getheaders()), result

    def test_live_tally_previews_posted_vouchers_and_imports_only_confirmed_day(self):
        def voucher(remote_id, day, flag="", debit_ledger="Live Expense"):
            return f"""<VOUCHER REMOTEID="{remote_id}" VCHTYPE="Payment">
                <DATE>{day}</DATE><VOUCHERNUMBER>1</VOUCHERNUMBER>{flag}
                <ALLLEDGERENTRIES.LIST><LEDGERNAME>{debit_ledger}</LEDGERNAME><AMOUNT>-1.25</AMOUNT></ALLLEDGERENTRIES.LIST>
                <ALLLEDGERENTRIES.LIST><LEDGERNAME>Cash</LEDGERNAME><AMOUNT>1.25</AMOUNT></ALLLEDGERENTRIES.LIST>
            </VOUCHER>"""

        def preview(expected_company="Test Company"):
            return self.request("/api/tally-live/preview", {"port": 9000, "company": expected_company, "date": "2031-01-02"})

        report = ET.fromstring("<ENVELOPE><SVCURRENTCOMPANY>Test Company</SVCURRENTCOMPANY>"
            + voucher("posted", "20310102") + voucher("optional", "20310102", "<ISOPTIONAL>Yes</ISOPTIONAL>")
            + voucher("cancelled", "20310102", "<ISCANCELLED>Yes</ISCANCELLED>")
            + voucher("other-day", "20310103") + "</ENVELOPE>")
        with patch("tally_live.export_xml", return_value=report):
            self.assertEqual(preview("Other Company")[0], 502)
            status, _, missing = preview()
            self.assertEqual(status, 200)
            self.assertEqual(missing["missing_ledgers"], ["Live Expense"])
            self.assertEqual(missing["preview_id"], "")
            self.ledger("Live Expense", self.group("Live group"))
            _, _, staged = preview()
            self.assertEqual((staged["vouchers"], staged["excluded"]), (1, 2))
            with closing(sqlite3.connect(self.db_path)) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM vouchers").fetchone()[0], 0)
            status, _, imported = self.request("/api/tally-live/import", {"preview_id": staged["preview_id"]})
            self.assertEqual((status, imported["inserted"], imported["total_read"]), (200, 1, 1))
            self.assertEqual(self.request("/api/tally-live/import", {"preview_id": staged["preview_id"]})[0], 409)
            _, _, again = preview()
            _, _, replayed = self.request("/api/tally-live/import", {"preview_id": again["preview_id"]})
            self.assertEqual((replayed["inserted"], replayed["skipped_duplicates"]), (0, 1))
            self.assertEqual(self.request("/api/tally-live/preview", {"port": "https://example.com"})[0], 400)

    def test_live_tally_view_reads_vouchers_and_masters_without_local_import(self):
        report = ET.fromstring("""<ENVELOPE><SVCURRENTCOMPANY>Test Company</SVCURRENTCOMPANY>
            <GROUP NAME="Groceries"><PARENT>Indirect Expenses</PARENT></GROUP>
            <VOUCHER REMOTEID="posted" VCHTYPE="Payment"><DATE>20310102</DATE>
              <ALLLEDGERENTRIES.LIST><LEDGERNAME>Milk &amp; Dairy</LEDGERNAME><AMOUNT>-1.25</AMOUNT></ALLLEDGERENTRIES.LIST>
            </VOUCHER></ENVELOPE>""")
        snapshot = {"date": "2031-01-01", "ledgers": [{"name": "Milk & Dairy", "parent": "Groceries"}]}
        choice = {"port": 9000, "company": "Test Company", "date": "2031-01-02"}
        with patch("tally_live.export_xml", return_value=report), \
             patch("tally_live.export_report", return_value=b'"Groceries","",\n"Milk & Dairy","",\n"New ledger","",'), \
             patch.object(server.SamsaraHandler, "tally_master_snapshot", return_value=snapshot):
            status, _, chart = self.request("/api/tally-live/chart", choice)
            self.assertEqual(status, 200)
            self.assertEqual(chart["groups"], [{"name": "Groceries", "parent": "Indirect Expenses"}])
            self.assertEqual(chart["ledgers"], [{"name": "Milk & Dairy", "parent": "Groceries"},
                                               {"name": "New ledger", "parent": ""}])
            status, _, day = self.request("/api/tally-live/day-book", choice)
            self.assertEqual(status, 200)
            self.assertEqual(day["vouchers"][0]["postings"], [{"ledger": "Milk & Dairy", "side": "Dr", "amount": "1.25"}])
        with closing(sqlite3.connect(self.db_path)) as db:
            self.assertIsNone(db.execute("SELECT id FROM ledgers WHERE name = ?", ("Milk & Dairy",)).fetchone())
            self.assertEqual(db.execute("SELECT count(*) FROM vouchers").fetchone()[0], 0)

    def test_manifest_uses_authenticated_browser_session(self):
        status, _, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn(b'<link rel="manifest" href="manifest.json?v=5" crossorigin="use-credentials">', page)
        self.assertEqual(self.request("/manifest.json?v=5")[0], 200)
        self.assertEqual(self.request("/manifest.json?v=5", authenticated=False)[0], 401)

    def test_tally_xml_opens_for_viewing_without_live_connection(self):
        export = b"""<ENVELOPE><SVCURRENTCOMPANY>Archive Company</SVCURRENTCOMPANY>
          <LEDGER NAME="Archive ledger"><PARENT>Indirect Expenses</PARENT></LEDGER>
          <VOUCHER VCHTYPE="Payment"><DATE>20310102</DATE></VOUCHER>
        </ENVELOPE>"""
        with closing(HTTPConnection("127.0.0.1", self.service.server_port, timeout=5)) as client:
            client.request("POST", "/api/tally-live/open-xml", export,
                           {"Cookie": self.cookie, "Content-Type": "application/xml"})
            with client.getresponse() as response:
                self.assertEqual(response.status, 200)
                result = json.loads(response.read())
        self.assertEqual(result["company"], "Archive Company")
        self.assertEqual(result["ledgers"], [{"name": "Archive ledger", "parent": "Indirect Expenses"}])
        self.assertEqual(result["vouchers"][0]["date"], "2031-01-02")

    def group(self, name, parent=None):
        status, _, result = self.request("/api/groups", {"name": name, "nature": "Expenses", "parent_id": parent})
        self.assertEqual(status, 200)
        return result["id"]

    def ledger(self, name, group):
        status, _, result = self.request("/api/ledgers", {"name": name, "group_id": group})
        self.assertEqual(status, 200)
        return result["id"]

    def payment(self, date, expense, amount):
        return {"date": date, "voucher_type": "Payment", "party_ledger_id": 1, "entries": [
            {"ledger_id": expense, "amount": amount, "entry_type": "Dr"},
            {"ledger_id": 1, "amount": amount, "entry_type": "Cr"},
        ]}

    def test_historical_cash_and_partial_month_agree_with_ledger(self):
        expense = self.ledger("History expense", self.group("History"))
        for day, amount in (("2031-01-02", 25), ("2031-01-20", 10), ("2031-02-01", 50)):
            self.assertEqual(self.request("/api/vouchers", self.payment(day, expense, amount))[0], 200)
        _, _, cash = self.request("/api/cash-balance?date=2031-01-31")
        self.assertEqual(cash["balance"], -35)
        _, _, monthly = self.request("/api/ledger-monthly-summary?ledger_id=1&from_date=2031-01-15&to_date=2031-01-31")
        self.assertEqual(len(monthly["months"]), 1)
        row = monthly["months"][0]
        self.assertEqual((row["from_date"], row["to_date"], row["voucher_count"]), ("2031-01-15", "2031-01-31", 1))
        _, _, detail = self.request(f"/api/ledger-statement?ledger_id=1&from_date={row['from_date']}&to_date={row['to_date']}")
        self.assertEqual(detail["closing_balance"], row["closing_balance"])
        self.assertEqual(len(detail["transactions"]), row["voucher_count"])

    def test_nested_budgets_and_group_cycle_rejection(self):
        root = self.group("Budget parent")
        child = self.group("Budget child", root)
        grandchild = self.group("Budget grandchild", child)
        expense = self.ledger("Nested expense", grandchild)
        self.assertEqual(self.request("/api/vouchers", self.payment("2031-01-02", expense, 70))[0], 200)
        self.assertEqual(self.request("/api/budgets", {"group_id": root, "month_year": "2031-01",
                                                      "budget_amount": 100})[0], 200)
        self.assertEqual(self.request("/api/budgets?month=2031-01")[2]["budgets"][0]["spent_amount"], 70)
        cycle = {"id": root, "name": "Budget parent", "nature": "Expenses", "parent_id": grandchild}
        self.assertEqual(self.request("/api/groups/update", cycle)[0], 400)
        self.assertEqual(self.request("/api/groups/bulk-manage", {"items": [cycle]})[0], 400)
        self.assertEqual(self.request(f"/api/group-summary?group_id={root}")[0], 200)

    def test_recurring_reference_blocks_ledger_deletion(self):
        expense = self.ledger("Scheduled expense", self.group("Scheduled"))
        status, _, rule = self.request("/api/recurring", {"title": "Fixture", "amount": 10,
                                        "debit_ledger_id": expense, "credit_ledger_id": 1})
        self.assertEqual(status, 200)
        self.assertEqual(self.request("/api/ledgers/delete", {"id": expense})[0], 400)
        self.assertEqual(self.request("/api/recurring/execute", {"id": rule["id"], "date": "2031-01-02"})[0], 200)

    def test_merge_updates_edited_local_voucher_and_rejects_paisa_difference(self):
        expense = self.ledger("Merge expense", self.group("Merge"))
        bad = self.payment("2031-01-02", expense, 150)
        bad["entries"][1]["amount"] = 149.99
        self.assertEqual(self.request("/api/vouchers", bad)[0], 400)
        status, _, created = self.request("/api/vouchers", self.payment("2031-01-02", expense, 20))
        self.assertEqual(status, 200)
        old_database = self.db_path.with_name("before_edit.db")
        shutil.copyfile(self.db_path, old_database)
        edited = self.payment("2031-01-03", expense, 30)
        edited["id"] = created["voucher_id"]
        self.assertEqual(self.request("/api/vouchers/update", edited)[0], 200)
        result = db_manager.restore_database_merge(self.db_path.read_bytes(), old_database)
        self.assertEqual(result["stats"]["vouchers_inserted"], 0)
        self.assertEqual(result["stats"]["vouchers_updated"], 1)
        with closing(db_manager.connect_database(old_database)) as db:
            self.assertEqual([tuple(row) for row in db.execute("SELECT date, total_amount FROM vouchers")],
                             [("2031-01-03", 30)])

    def test_mobile_identity_survives_review_in_bulk_entry(self):
        expense = self.ledger("Bulk expense", self.group("Bulk"))
        row = {"date": "2031-01-02", "voucher_type": "Payment", "particulars_ledger_id": expense,
               "payment_ledger_id": 1, "amount": 10, "mobile_entry_id": "mobile-bulk", "mobile_revision": 1}
        bulk = {"date": row["date"], "items": [row]}
        self.assertEqual(self.request("/api/vouchers/bulk", bulk)[2]["created_count"], 1)
        row.update(amount=20, mobile_revision=2)
        self.assertEqual(self.request("/api/vouchers/bulk", bulk)[2]["updated_count"], 1)
        self.assertEqual(self.request("/api/vouchers/bulk", bulk)[2]["skipped_count"], 1)
        self.assertEqual(self.request("/api/summary")[2]["total_vouchers"], 1)

    def test_new_setup_local_session_and_confirmed_reset(self):
        self.assertEqual(self.request("/api/summary", authenticated=False)[0], 401)
        self.assertEqual(self.request("/api/summary", headers={"Origin": "https://example.invalid"})[0], 403)
        status, headers, data = self.request("/api/summary")
        self.assertEqual(status, 200)
        self.assertEqual(data["total_vouchers"], 0)
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        self.assertEqual(self.request("/api/backup/erase-db", {})[0], 400)
        self.assertEqual(self.request("/api/backup/erase-db", {"confirmation": "RESET"})[0], 200)

    def test_recurring_retry_and_concurrent_calls_return_same_voucher(self):
        with closing(db_manager.connect_database(self.db_path)) as db, db:
            expense = db.execute("INSERT INTO ledgers (name, group_id) SELECT 'Fixture Expense', id "
                                 "FROM groups WHERE name = 'Indirect Expenses'").lastrowid
        status, _, rule = self.request("/api/recurring", {
            "title": "Fixture rule", "amount": 10, "due_date": "2031-01-02",
            "debit_ledger_id": expense, "credit_ledger_id": 1,
        })
        self.assertEqual(status, 200)
        args = {"id": rule["id"], "date": "2031-01-02"}
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.request("/api/recurring/execute", args), range(2)))
        self.assertTrue(all(status == 200 for status, _, _ in results))
        self.assertEqual(len({result["voucher_id"] for _, _, result in results}), 1)
        self.assertEqual(sum(result.get("already_recorded", False) for _, _, result in results), 1)
        self.assertEqual(self.request("/api/summary")[2]["total_vouchers"], 1)

    def test_csv_import_rejects_bad_dates_and_replays_mobile_entries(self):
        header = "Date,Type,Ledger,Debit,Credit,Account,Narration\n"
        rows = "2031-01-02,Payment,Fixture Expense,12.50,,Cash,fixture\n"
        invalid = rows + "31/02/2031,Payment,Fixture Expense,2,,Cash,bad date\n"
        route = "/api/backup/import-xml"
        def upload(content):
            encoded = base64.b64encode(content.encode("utf-8-sig")).decode()
            return self.request(route, {"filename": "mobile.csv", "data_base64": encoded})

        self.assertEqual(upload(header + invalid)[0], 400)
        self.assertEqual(self.request("/api/vouchers/bulk", {
            "date": "2031-01-02", "items": [{"date": "2031-02-31", "amount": 10}]
        })[0], 400)
        self.assertEqual(self.request("/api/summary")[2]["total_vouchers"], 0)
        self.assertEqual(upload(header + rows)[2]["inserted"], 1)
        self.assertEqual(upload(header + rows)[2]["skipped_duplicates"], 1)

    def test_tally_xml_import_preserves_utf16_bytes(self):
        xml = """<?xml version="1.0" encoding="UTF-16"?>
           <ENVELOPE><VOUCHER VCHTYPE="Payment" REMOTEID="fixture-xml">
           <DATE>20310102</DATE><VOUCHERNUMBER>7</VOUCHERNUMBER>
           <PARTYLEDGERNAME>Cash</PARTYLEDGERNAME>
           <ALLLEDGERENTRIES.LIST><LEDGERNAME>Fixture Expense</LEDGERNAME>
           <AMOUNT>-10</AMOUNT><ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE></ALLLEDGERENTRIES.LIST>
           <ALLLEDGERENTRIES.LIST><LEDGERNAME>Cash</LEDGERNAME>
           <AMOUNT>10</AMOUNT><ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE></ALLLEDGERENTRIES.LIST>
           </VOUCHER></ENVELOPE>"""
        status, _, data = self.request("/api/backup/import-xml", {
            "filename": "fixture.xml", "data_base64": base64.b64encode(xml.encode("utf-16")).decode()
        })
        self.assertEqual(status, 200)
        self.assertEqual(data["inserted"], 1)

