import sqlite3
from pathlib import Path
DB = Path(__file__).resolve().parent / "finance.db"
SCHEMA = Path(__file__).resolve().parent / "schema.sql"

def connect():
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA busy_timeout=15000")
    return c

def init_db():
    with connect() as c:
        c.executescript(SCHEMA.read_text(encoding="utf-8"))
        cols = {r[1] for r in c.execute("PRAGMA table_info(transactions)")}
        if "id" not in cols:
            raise RuntimeError("Kolom ID transaksi tidak ditemukan.")
        # Migrasi aman: transaksi tabungan lama menjadi setoran tabungan.
        sql = c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='transactions'").fetchone()[0]
        if "debt_payment" not in sql or "saving_withdrawal" not in sql:
            c.execute("ALTER TABLE transactions RENAME TO transactions_old")
            c.execute("""CREATE TABLE transactions (
                id INTEGER PRIMARY KEY,
                type TEXT NOT NULL CHECK(type IN ('income','expense','debt','debt_payment','saving_deposit','saving_withdrawal')),
                amount INTEGER NOT NULL CHECK(amount > 0),
                description TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Tanpa kategori',
                created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            )""")
            c.execute("""INSERT INTO transactions(id,type,amount,description,category,created_at)
                SELECT id, CASE type WHEN 'saving' THEN 'saving_deposit' ELSE type END, amount, description,
                CASE WHEN category='Lainnya' THEN 'Tanpa kategori' ELSE category END, created_at
                FROM transactions_old""")
            c.execute("DROP TABLE transactions_old")
        c.execute("UPDATE transactions SET category='Tanpa kategori' WHERE category='Lainnya'")
        for k, v in {"daily":0,"weekly":100000,"monthly":400000,"max_transaction":0}.items():
            c.execute("INSERT OR IGNORE INTO settings VALUES(?,?)", ("budget_"+k, str(v)))
