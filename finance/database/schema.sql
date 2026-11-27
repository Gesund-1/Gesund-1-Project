CREATE TABLE IF NOT EXISTS transactions (
 id INTEGER PRIMARY KEY,
 type TEXT NOT NULL CHECK(type IN ('income','expense','debt','debt_payment','saving_deposit','saving_withdrawal')),
 amount INTEGER NOT NULL CHECK(amount > 0),
 description TEXT NOT NULL,
 category TEXT NOT NULL DEFAULT 'Tanpa kategori',
 created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS savings_goals (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 name TEXT NOT NULL, target INTEGER NOT NULL CHECK(target > 0),
 saved INTEGER NOT NULL DEFAULT 0 CHECK(saved >= 0),
 created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS category_budgets (
 category TEXT PRIMARY KEY,
 amount INTEGER NOT NULL CHECK(amount >= 0)
);

CREATE TABLE IF NOT EXISTS activity_logs (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 action TEXT NOT NULL,
 description TEXT NOT NULL,
 transaction_id INTEGER,
 source TEXT NOT NULL DEFAULT 'finance',
 created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
