import re
from datetime import datetime, timedelta
from database.database import connect

CATEGORY_RULES = {
    "Makanan": ("makan", "nasi", "bakso", "mie", "mi ayam", "roti", "ayam", "soto", "warteg"),
    "Minuman": ("eskrim", "es krim", "kopi", "teh", "jus", "minum", "boba"),
    "Transportasi": ("bensin", "parkir", "ojek", "bus", "angkot", "kereta", "grab", "gojek"),
    "Pendidikan": ("buku", "pulpen", "pensil", "sekolah", "kursus", "fotokopi"),
    "Hiburan": ("game", "film", "bioskop", "musik", "hiburan"),
    "Belanja": ("baju", "sepatu", "celana", "tas", "belanja"),
    "Kesehatan": ("obat", "dokter", "klinik", "vitamin", "rumah sakit"),
    "Tagihan": ("listrik", "air", "internet", "wifi", "pulsa", "paket data"),
    "Rumah": ("sewa", "kos", "kontrakan", "perabot"),
}

def category(text):
    t = text.lower()
    for name, words in CATEGORY_RULES.items():
        if any(w in t for w in words): return name
    return "Tanpa kategori"

def parse(message):
    """Parse chat-only prefixes: cash, vault, and dept."""
    m = re.fullmatch(r"(\+cash|-cash|\+vault|-vault|\+dept|-dept)\s*([0-9][0-9.,]*)\s+(.+)", str(message).strip(), re.I)
    if not m:
        raise ValueError("Format chat: -cash 10000 jajan, +cash 10000 uang saku, -vault 10000 beli bakso, +vault 10000000 gaji, +dept 10000000 pinjam bank, atau -dept 100000 bayar pinjaman bank.")
    prefix, num, desc = m.groups()
    prefix = prefix.lower()
    amount = int(re.sub(r"[.,]", "", num)); desc = desc.strip()
    if amount <= 0 or amount > 10**12 or not desc or len(desc) > 160:
        raise ValueError("Nominal atau keterangan tidak valid.")
    kind = {
        "+cash": "income", "-cash": "expense",
        "+vault": "saving_deposit", "-vault": "saving_withdrawal",
        "+dept": "debt", "-dept": "debt_payment",
    }[prefix]
    return {"type": kind, "amount": amount, "description": desc, "category": category(desc)}


def parse_manual(data):
    """Manual form deliberately uses structured fields, never chat parsing."""
    if not isinstance(data, dict):
        raise ValueError("Data transaksi tidak valid.")
    sign = str(data.get("sign", "")).strip()
    account = str(data.get("account", "")).strip().lower()
    mapping = {
        ("+", "cash"): "income", ("-", "cash"): "expense",
        ("+", "vault"): "saving_deposit", ("-", "vault"): "saving_withdrawal",
        ("+", "dept"): "debt", ("-", "dept"): "debt_payment",
    }
    kind = mapping.get((sign, account))
    if not kind:
        raise ValueError("Arah dan jenis transaksi tidak valid.")
    try:
        amount = int(data.get("amount", 0))
    except (ValueError, TypeError):
        raise ValueError("Nominal harus berupa angka bulat.")
    desc = str(data.get("description", "")).strip()
    raw_date = str(data.get("created_at", "")).strip()
    if amount <= 0 or amount > 10**12:
        raise ValueError("Nominal harus lebih dari 0 dan maksimal 1 triliun.")
    if not desc or len(desc) > 160:
        raise ValueError("Keterangan wajib diisi (maksimal 160 karakter).")
    try:
        parsed = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("Tanggal transaksi tidak valid.")
    if parsed.tzinfo:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return {"type": kind, "amount": amount, "description": desc,
            "category": category(desc), "created_at": parsed.strftime("%Y-%m-%d %H:%M:%S")}

def summary():
    with connect() as c:
        totals = {r["type"]: int(r["total"]) for r in c.execute("SELECT type,SUM(amount) total FROM transactions GROUP BY type")}
        debt_count = c.execute("SELECT COUNT(*) FROM transactions WHERE type='debt'").fetchone()[0]
    inc, exp = totals.get("income",0), totals.get("expense",0)
    debt = max(0, totals.get("debt",0)-totals.get("debt_payment",0))
    sav = max(0, totals.get("saving_deposit",0)-totals.get("saving_withdrawal",0))
    cash = inc-exp+totals.get("debt",0)-totals.get("saving_deposit",0)+totals.get("saving_withdrawal",0)-totals.get("debt_payment",0)
    return {"income":inc,"expense":exp,"debt":debt,"debt_count":debt_count,"savings":sav,"balance":cash}

def transactions(limit=200, q="", kind="all"):
    sql = "SELECT * FROM transactions WHERE 1=1"; args=[]
    if kind in ("income","expense","debt","debt_payment","saving_deposit","saving_withdrawal"):
        sql += " AND type=?"; args.append(kind)
    if q:
        sql += " AND (description LIKE ? OR category LIKE ?)"; args += ["%"+q+"%","%"+q+"%"]
    sql += " ORDER BY created_at DESC,id DESC LIMIT ?"; args.append(min(max(int(limit),1),1000))
    with connect() as c: return [dict(x) for x in c.execute(sql,args).fetchall()]

def budgets():
    with connect() as c:
        settings={r["key"][7:]:int(r["value"]) for r in c.execute("SELECT * FROM settings WHERE key LIKE 'budget_%'")}
        cats={r["category"]:int(r["amount"]) for r in c.execute("SELECT category,amount FROM category_budgets")}
    settings["categories"]=cats
    return settings

def spent(period):
    now=datetime.now()
    if period=="daily": start=now.replace(hour=0,minute=0,second=0,microsecond=0)
    elif period=="weekly": start=(now-timedelta(days=now.weekday())).replace(hour=0,minute=0,second=0,microsecond=0)
    else: start=now.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
    with connect() as c:
        return int(c.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE type='expense' AND datetime(created_at)>=datetime(?)",(start.strftime("%Y-%m-%d %H:%M:%S"),)).fetchone()[0])

def category_spending():
    with connect() as c:
        return {r["category"]:int(r["total"]) for r in c.execute("SELECT category,SUM(amount) total FROM transactions WHERE type='expense' AND strftime('%Y-%m',created_at)=strftime('%Y-%m','now','localtime') GROUP BY category")}


def analytics(period="weekly"):
    """Return transaction totals for the last 14 days, 12 weeks, or 12 months."""
    from datetime import date

    now = datetime.now()
    today = now.date()
    if period == "daily":
        starts = [today - timedelta(days=i) for i in range(13, -1, -1)]
        labels = [d.strftime("%d %b") for d in starts]
        first_day = starts[0]
        def bucket(dt):
            return dt.date()
        keys = starts
    elif period == "weekly":
        this_monday = today - timedelta(days=today.weekday())
        starts = [this_monday - timedelta(weeks=i) for i in range(11, -1, -1)]
        labels = [f"{d.strftime('%d %b')}" for d in starts]
        first_day = starts[0]
        def bucket(dt):
            d = dt.date()
            return d - timedelta(days=d.weekday())
        keys = starts
    elif period == "monthly":
        year, month = today.year, today.month
        starts = []
        for offset in range(11, -1, -1):
            absolute = year * 12 + (month - 1) - offset
            y, m0 = divmod(absolute, 12)
            starts.append(date(y, m0 + 1, 1))
        labels = [d.strftime("%b %y") for d in starts]
        first_day = starts[0]
        def bucket(dt):
            return date(dt.year, dt.month, 1)
        keys = starts
    else:
        raise ValueError("Periode analitik harus daily, weekly, atau monthly.")

    totals = {name: {key: 0 for key in keys} for name in (
        "income", "expense", "saving_deposit", "saving_withdrawal", "debt", "debt_payment"
    )}
    with connect() as c:
        rows = c.execute(
            "SELECT type, amount, created_at FROM transactions WHERE date(created_at)>=date(?) AND datetime(created_at)<=datetime(?)",
            (first_day.isoformat(), now.strftime("%Y-%m-%d %H:%M:%S")),
        ).fetchall()
    for row in rows:
        try:
            dt = datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00"))
            if dt.tzinfo:
                dt = dt.astimezone().replace(tzinfo=None)
            key = bucket(dt)
            kind = row["type"]
            if key in totals.get(kind, {}):
                totals[kind][key] += int(row["amount"])
        except (TypeError, ValueError):
            continue
    return {
        "period": period,
        "labels": labels,
        **{name: [values[key] for key in keys] for name, values in totals.items()},
    }
