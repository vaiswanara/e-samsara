CREATE TABLE IF NOT EXISTS groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    nature TEXT NOT NULL,
    parent_id INTEGER REFERENCES groups(id)
);

CREATE TABLE IF NOT EXISTS ledgers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    group_id INTEGER NOT NULL REFERENCES groups(id),
    opening_balance REAL DEFAULT 0.0,
    opening_balance_type TEXT DEFAULT 'Dr'
);

CREATE TABLE IF NOT EXISTS vouchers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    voucher_number TEXT,
    voucher_type TEXT NOT NULL,
    date TEXT NOT NULL,
    party_ledger_id INTEGER REFERENCES ledgers(id),
    narration TEXT,
    total_amount REAL NOT NULL,
    remote_id TEXT UNIQUE,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    alter_id INTEGER DEFAULT 0,
    local_id TEXT,
    local_revision INTEGER NOT NULL DEFAULT 0,
    mobile_entry_id TEXT,
    mobile_legacy_id TEXT,
    mobile_revision INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS voucher_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    voucher_id INTEGER NOT NULL REFERENCES vouchers(id) ON DELETE CASCADE,
    ledger_id INTEGER NOT NULL REFERENCES ledgers(id),
    amount REAL NOT NULL,
    entry_type TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cash_verifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    system_balance REAL NOT NULL,
    physical_total REAL NOT NULL,
    difference REAL NOT NULL,
    denominations_json TEXT NOT NULL,
    remarks TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS investments_meta (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ledger_id INTEGER,
    title TEXT NOT NULL,
    institution TEXT,
    account_number TEXT,
    principal_amount REAL NOT NULL,
    roi REAL DEFAULT 0.0,
    start_date TEXT,
    maturity_date TEXT,
    maturity_amount REAL,
    interest_payout TEXT DEFAULT 'On Maturity',
    status TEXT DEFAULT 'Active',
    notes TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS monthly_budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL,
    month_year TEXT NOT NULL,
    budget_amount REAL NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(group_id, month_year)
);

CREATE TABLE IF NOT EXISTS recurring_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    amount REAL NOT NULL,
    debit_ledger_id INTEGER NOT NULL,
    credit_ledger_id INTEGER NOT NULL,
    due_day INTEGER NOT NULL,
    frequency TEXT DEFAULT 'Monthly',
    narration TEXT,
    status TEXT DEFAULT 'Active',
    last_executed_month TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    flow_type TEXT DEFAULT 'OUTFLOW',
    due_date TEXT,
    completed_date TEXT,
    voucher_id INTEGER
);

CREATE TABLE IF NOT EXISTS deposit_projections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sno INTEGER,
    title TEXT,
    account_number TEXT,
    policy_type TEXT,
    interval TEXT,
    institution TEXT,
    branch TEXT,
    nominee TEXT,
    opened_date TEXT,
    maturity_date TEXT,
    roi REAL,
    principal REAL,
    premium REAL,
    expected_interest REAL,
    status TEXT,
    remarks TEXT,
    cashflows_json TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_vouchers_date ON vouchers(date);

CREATE INDEX IF NOT EXISTS idx_vouchers_type ON vouchers(voucher_type);

CREATE INDEX IF NOT EXISTS idx_entries_ledger ON voucher_entries(ledger_id);

CREATE INDEX IF NOT EXISTS idx_entries_voucher ON voucher_entries(voucher_id);

CREATE TABLE IF NOT EXISTS recurring_executions (
    rule_id INTEGER NOT NULL REFERENCES recurring_rules(id) ON DELETE CASCADE,
    execution_date TEXT NOT NULL,
    voucher_id INTEGER NOT NULL REFERENCES vouchers(id) ON DELETE CASCADE,
    PRIMARY KEY (rule_id, execution_date)
);

CREATE INDEX IF NOT EXISTS idx_recurring_executions_voucher ON recurring_executions(voucher_id);
