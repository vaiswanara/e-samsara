"""Offline unit tests for Tally 7.2 mirror sync (tally_sync) and safe writes (tally_write)."""

import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import closing
from unittest import mock

import db_manager
import tally_sync
import tally_write


def _voucher_xml(guid, date_str, number, amount, narration="test", alter_id=1, cancelled="No"):
    return ET.fromstring(f"""
    <VOUCHER REMOTEID="{guid}" VCHTYPE="Payment" ACTION="Create">
      <DATE>{date_str}</DATE>
      <GUID>{guid}</GUID>
      <VOUCHERTYPENAME>Payment</VOUCHERTYPENAME>
      <VOUCHERNUMBER>{number}</VOUCHERNUMBER>
      <NARRATION>{narration}</NARRATION>
      <PARTYLEDGERNAME>Cash</PARTYLEDGERNAME>
      <ALTERID>{alter_id}</ALTERID>
      <ISOPTIONAL>No</ISOPTIONAL>
      <ISCANCELLED>{cancelled}</ISCANCELLED>
      <ISDELETED>No</ISDELETED>
      <ALLLEDGERENTRIES.LIST>
        <LEDGERNAME>Milk</LEDGERNAME>
        <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
        <AMOUNT>-{amount:.2f}</AMOUNT>
      </ALLLEDGERENTRIES.LIST>
      <ALLLEDGERENTRIES.LIST>
        <LEDGERNAME>Cash</LEDGERNAME>
        <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>
        <AMOUNT>{amount:.2f}</AMOUNT>
      </ALLLEDGERENTRIES.LIST>
    </VOUCHER>
    """)


class TallyBridgeTests(unittest.TestCase):
    def test_opening_balance_sign_convention(self):
        self.assertEqual(tally_sync.parse_opening_balance("-502790.00"), (502790.0, "Dr"))
        self.assertEqual(tally_sync.parse_opening_balance("1,250.50"), (1250.5, "Cr"))
        self.assertEqual(tally_sync.parse_opening_balance("0.00"), (0.0, "Dr"))
        self.assertEqual(tally_sync.parse_opening_balance(""), (0.0, "Dr"))

    def test_sync_masters_and_vouchers_mirror_updates_and_deletions(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "esamsara.db")
            db_manager.initialize_database(db_path)

            groups = [
                {"name": "Indirect Expenses", "parent": "", "revenue": "yes", "deemed_positive": "yes"},
                {"name": "Household", "parent": "Indirect Expenses", "revenue": "yes", "deemed_positive": "yes"},
                {"name": "Cash-in-hand", "parent": "Current Assets", "revenue": "no", "deemed_positive": "yes"},
            ]
            ledgers = [
                {"name": "Milk", "parent": "Household", "opening_balance": "-100.00"},
                {"name": "Cash", "parent": "Cash-in-hand", "opening_balance": "-500.00"},
            ]

            with closing(db_manager.connect_database(db_path)) as conn, conn:
                r1 = tally_sync.sync_masters_data(conn, groups, ledgers)
                self.assertEqual(r1["ledgers_created"], 1)  # Cash already seeded
                self.assertEqual(r1["ledgers_updated"], 1)  # Cash opening balance updated

                # Re-run unchanged -> idempotent
                r2 = tally_sync.sync_masters_data(conn, groups, ledgers)
                self.assertEqual(r2["ledgers_created"], 0)
                self.assertEqual(r2["ledgers_updated"], 0)

                # Change opening balance in Tally -> updates in SQLite
                ledgers[0]["opening_balance"] = "-250.00"
                r3 = tally_sync.sync_masters_data(conn, groups, ledgers)
                self.assertEqual(r3["ledgers_updated"], 1)
                bal = conn.execute("SELECT opening_balance, opening_balance_type FROM ledgers WHERE name='Milk'").fetchone()
                self.assertEqual((bal["opening_balance"], bal["opening_balance_type"]), (250.0, "Dr"))

                # Sync voucher
                v1 = _voucher_xml("guid-1", "20270101", "1", 33.0, "first", alter_id=1)
                vr1 = tally_sync.sync_voucher_elements(conn, [v1], "2027-01-01", "2027-01-31")
                self.assertEqual(vr1["vouchers_inserted"], 1)

                # Modify voucher WITHOUT bumping ALTERID -> still updates because Tally is authoritative
                v1_edited = _voucher_xml("guid-1", "20270101", "1", 45.0, "edited", alter_id=1)
                vr2 = tally_sync.sync_voucher_elements(conn, [v1_edited], "2027-01-01", "2027-01-31")
                self.assertEqual(vr2["vouchers_updated"], 1)
                row = conn.execute("SELECT total_amount, narration FROM vouchers WHERE remote_id='guid-1'").fetchone()
                self.assertEqual((row["total_amount"], row["narration"]), (45.0, "edited"))

                # Removed from Tally register -> deleted from SQLite mirror
                vr3 = tally_sync.sync_voucher_elements(conn, [], "2027-01-01", "2027-01-31")
                self.assertEqual(vr3["vouchers_deleted"], 1)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM vouchers").fetchone()[0], 0)

    def test_delete_operations_blocked_to_prevent_tally_72_crash(self):
        with self.assertRaises(tally_write.TallyWriteError):
            tally_write.delete_group(9000, "Srik-2027", "Household")
        with self.assertRaises(tally_write.TallyWriteError):
            tally_write.delete_ledger(9000, "Srik-2027", "Milk")
        with self.assertRaises(tally_write.TallyWriteError):
            tally_write.push_voucher(9000, "Srik-2027", {}, action="Delete")

    def test_push_voucher_formats_classic_tally_72_xml(self):
        captured = {}

        def fake_send(port, company, elem):
            captured["xml"] = ET.tostring(elem, encoding="unicode")
            return {"created": 1, "altered": 0, "deleted": 0, "ignored": 0, "errors": 0}

        with mock.patch.object(tally_write, "_send_voucher_import", side_effect=fake_send):
            res = tally_write.push_voucher(
                9000,
                "Srik-2027",
                {
                    "date": "2027-01-05",
                    "voucher_type": "Payment",
                    "voucher_number": "2",
                    "narration": "Groceries",
                    "party_ledger": "Cash",
                    "remote_id": "esamsara-abc",
                    "entries": [
                        {"ledger_name": "Milk", "amount": 55.5, "entry_type": "Dr"},
                        {"ledger_name": "Cash", "amount": 55.5, "entry_type": "Cr"},
                    ],
                },
                action="Create",
            )
        self.assertEqual(res["created"], 1)
        self.assertIn("<ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE><AMOUNT>-55.50</AMOUNT>", captured["xml"])
        self.assertIn("<ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE><AMOUNT>55.50</AMOUNT>", captured["xml"])

        with self.assertRaises(ValueError):
            tally_write.push_voucher(
                9000,
                "Srik-2027",
                {
                    "date": "2027-01-05",
                    "voucher_type": "Payment",
                    "entries": [
                        {"ledger_name": "Milk", "amount": 50, "entry_type": "Dr"},
                        {"ledger_name": "Cash", "amount": 40, "entry_type": "Cr"},
                    ],
                },
            )

    def test_pending_counts_and_batch_push_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "esamsara.db")
            db_manager.initialize_database(db_path)

            with closing(db_manager.connect_database(db_path)) as conn, conn:
                # Simulate initial Pull marking seeded group & Cash ledger as synced
                tally_sync.sync_masters_data(
                    conn,
                    [{"name": "Indirect Expenses", "parent": "", "revenue": "yes", "deemed_positive": "yes"},
                     {"name": "Cash-in-hand", "parent": "Current Assets", "revenue": "no", "deemed_positive": "yes"}],
                    [{"name": "Cash", "parent": "Cash-in-hand", "opening_balance": "0.00"}],
                )
                # Mark remaining default groups synced for a clean baseline
                conn.execute("UPDATE groups SET tally_name = name, tally_dirty = 0")
                self.assertEqual(tally_sync.pending_push_counts(conn)["total"], 0)

                # Create local Group -> Ledger -> Voucher
                gid = conn.execute(
                    "INSERT INTO groups (name, nature, parent_id) VALUES ('Travel', 'Expenses', (SELECT id FROM groups WHERE name='Indirect Expenses'))"
                ).lastrowid
                lid = conn.execute(
                    "INSERT INTO ledgers (name, group_id, opening_balance, opening_balance_type) VALUES ('Petrol', ?, 0.0, 'Dr')",
                    (gid,),
                ).lastrowid
                cash_id = conn.execute("SELECT id FROM ledgers WHERE name='Cash'").fetchone()[0]
                vid = conn.execute(
                    "INSERT INTO vouchers (voucher_number, voucher_type, date, party_ledger_id, narration, total_amount) VALUES ('1', 'Payment', '2027-01-10', ?, 'fuel', 500.0)",
                    (cash_id,),
                ).lastrowid
                conn.executemany(
                    "INSERT INTO voucher_entries (voucher_id, ledger_id, amount, entry_type) VALUES (?, ?, ?, ?)",
                    [(vid, lid, 500.0, "Dr"), (vid, cash_id, 500.0, "Cr")],
                )
                self.assertEqual(tally_sync.pending_push_counts(conn), {"groups": 1, "ledgers": 1, "vouchers": 1, "total": 3})

            calls = []
            fake_chart = {
                "groups": [{"name": "Indirect Expenses", "parent": ""}, {"name": "Cash-in-hand", "parent": "Current Assets"}],
                "ledgers": [{"name": "Cash", "parent": "Cash-in-hand"}],
            }
            ok_create = {"created": 1, "altered": 0, "deleted": 0, "ignored": 0, "errors": 0}
            ok_alter = {"created": 0, "altered": 1, "deleted": 0, "ignored": 0, "errors": 0}
            with (
                mock.patch.object(tally_sync.tally_live, "live_chart", return_value=fake_chart),
                mock.patch.object(tally_sync.tally_write, "create_group", side_effect=lambda *a, **k: calls.append(("create_group", a[2])) or ok_create),
                mock.patch.object(tally_sync.tally_write, "create_ledger", side_effect=lambda *a, **k: calls.append(("create_ledger", a[2])) or ok_create),
                mock.patch.object(tally_sync.tally_write, "push_voucher", side_effect=lambda *a, **k: calls.append(("push_voucher", k.get("action"))) or (ok_create if k.get("action") == "Create" else ok_alter)),
            ):
                res = tally_sync.push_pending_to_tally(db_path, 9000, "Srik-2027")
                self.assertTrue(res["success"])
                self.assertEqual(calls, [("create_group", "Travel"), ("create_ledger", "Petrol"), ("push_voucher", "Create")])
                self.assertEqual(res["pending_after"]["total"], 0)

                # Local edit on synced voucher -> marked pending again -> pushed as Alter
                with closing(db_manager.connect_database(db_path)) as conn, conn:
                    conn.execute("UPDATE vouchers SET narration = 'fuel edited', local_revision = local_revision + 1 WHERE id = ?", (vid,))
                    self.assertEqual(tally_sync.pending_push_counts(conn)["vouchers"], 1)

                calls.clear()
                res2 = tally_sync.push_pending_to_tally(db_path, 9000, "Srik-2027")
                self.assertTrue(res2["success"])
                self.assertEqual(calls, [("push_voucher", "Alter")])
                self.assertEqual(res2["pending_after"]["total"], 0)


if __name__ == "__main__":
    unittest.main()
