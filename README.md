# e-Samsara — Tally 7.2 Household Accounts

A keyboard-first personal and household accounting system with the speed and ergonomics of **Tally 7.2**, backed by a local **SQLite** database.

---

## 🚀 How to Run

Install Python 3.9 or later, then double-click either launcher in this folder:
1. **`e-Samsara.bat`** (Standard launcher)
2. **`e-Samsara-Silent.vbs`** (Silent launcher without background command prompt window)

The app opens in a dedicated Edge or Chrome window when available. It uses your default browser otherwise. To start it from a terminal, run `python server.py` and open the local launch URL it prints. The launcher starts a browser session for the local API.

---

## ⌨️ Tally 7.2 Keyboard Shortcuts

| Shortcut | Action | Description |
|---|---|---|
| **`F4`** | **Contra** | Cash ⇄ Bank Transfers, Bank ⇄ Bank Transfers |
| **`F5`** | **Payment** | Expenses (Groceries, Petrol, Electricity, etc.) & Hand Loans |
| **`F6`** | **Receipt** | Income (Salary, Interest, Dakshine, Loan Returns) |
| **`F7`** | **Journal** | Adjustment entries |
| **`F2`** | **Date** | Focus and change transaction date |
| **`Alt + C`** | **Instant Ledger** | Quick Ledger Creation pop-up from anywhere |
| **`Alt + D`** | **Delete Voucher** | Delete open voucher in Alteration mode (with confirmation) |
| **`Ctrl + A`** | **Accept / Save** | Instantly saves / updates the active voucher or form |
| **`Enter`** | **Next Field / Row** | Moves to the next input or adds a new table row |
| **`Esc`** | **Back / Dashboard** | Goes back to previous screen or Financial Dashboard |
| **`B`** | **Bulk Multi-Mode Grid**| Fast entry with individual payment modes & Contra support |
| **`D`** | **Day Book** | View daily transactions with date navigation |
| **`C`** | **Cash & Bank** | Real-time balances of all cash, banks, and deposits |
| **`L`** | **Ledger Statement** | Detailed account statement with running balance |
| **`M`** | **Monthly P&L** | Month-by-month Income vs Expense & Net Savings |
| **`A`** | **All Ledgers** | Complete chart of accounts and master balances |

---

## 🌟 Modern Features & Ergonomics

1. **Light / Dark Theme Toggle**: Instant one-click toggle in the top-right header with high-contrast text and crisp field visibility.
2. **Split Payment Modes in Single Voucher**:
   - First select **Particulars** (e.g. `Groceries`) and enter **Total Amount** (e.g. `₹5,000`).
   - Allocate across multiple payment accounts (e.g. `Cash: ₹2,000` + `BHIM-UPI: ₹3,000`).
   - Automatically tracks remaining balance to allocate with real-time balance status indicator.
3. **Multi-Mode Bulk Transaction Grid**:
   - Enter multiple transactions in a single grid with **individual payment methods** per row!
   - Supports **Payment**, **Receipt**, and **Contra** (Bank ↔ Cash transfers) in the same grid.
   - Includes quick-mode selector to auto-fill common payment accounts.

---

## 📊 Migrated Data Summary

- **Source Files**: `2023-2025.xml` & `2026.xml`
- **Total Vouchers Migrated**: **2,944**
  - **Payment**: 1,603
  - **Receipt**: 1,164
  - **Contra**: 164
  - **Journal**: 13
- **Total Ledger Accounts**: **112** (Auto-categorized into Bank Accounts, Cash-in-hand, Household & Food, Utilities, Conveyance, Insurance, Investments, etc.)
- **Date Range**: **01-Jan-2023** to **18-Oct-2026**
- **Accounting Balance**: All debits and credits balanced with 100% precision.

---

## 📁 Database

The application stores all data in **`esamsara.db`** (SQLite). If the file is missing, startup creates the schema, common accounting groups and a Cash ledger.

- Use **Settings → Backup, Export & Import** to take a database snapshot or restore a backup. **Merge** keeps existing master records and imports missing accounting and planning records. It applies newer versions of identified vouchers and reports conflicts where it keeps the active version. **Replace** validates the backup and takes a safety snapshot before replacing the active database. **Factory Reset** requires typing `RESET` and takes a safety snapshot first.
- **Start Smart Sync** accepts Tally voucher XML in UTF‑8 or UTF‑16, e-Samsara desktop voucher CSVs and mobile entry CSVs. Tally sync keeps newer revisions and rejects a file with unbalanced vouchers. Ledger names already in the database keep their group assignments. Import your Tally masters first if you need to preserve the original grouping for new ledgers.
- Use **Bulk Entry → Load CSV** to review and map statement rows before saving. Correct any missing or invalid dates in the CSV first.
- To import a Tally voucher XML from the command line, run `python sync_tally_vouchers.py vouchers.xml` from the project folder.

## Mobile entry

The `mobile/` folder contains a separate offline web app. Serve that folder over HTTPS for phone installation. In the desktop app, use **Export Mobile Masters** and import the resulting JSON on the phone. Export mobile entries as CSV and open them in desktop **Bulk Entry** for review or **Start Smart Sync** for direct import.

Keep the **Entry ID** and **Revision** columns in mobile exports. A fresh export of an edited entry updates its desktop voucher in either import screen. Older CSVs without IDs can still be imported. In **Start Smart Sync**, replay detection for those files uses the original filename and content. Use the mobile app's updated export format for future corrections and keep the original names of older files you re-import.

