from flask import Blueprint, request, jsonify, Response
from database.database import connect
from backend.core import parse, parse_manual, summary, transactions, budgets, spent, category_spending, category, CATEGORY_RULES, analytics
from datetime import datetime
from io import BytesIO
api = Blueprint("api", __name__)

def fail(e,status=400): return jsonify({"ok":False,"error":str(e)}),status

@api.get("/summary")
def get_summary():
    d=summary(); d["budgets"]=budgets(); d["spent"]={p:spent(p) for p in ("daily","weekly","monthly")}; d["category_spent"]=category_spending()
    return jsonify({"ok":True,"data":d})

@api.get("/analytics")
def get_analytics():
    try:
        period = request.args.get("period", "weekly")
        return jsonify({"ok": True, "data": analytics(period)})
    except ValueError as e:
        return fail(e)

@api.get("/transactions")
def get_transactions():
    try: return jsonify({"ok":True,"data":transactions(request.args.get("limit",200),request.args.get("q",""),request.args.get("type","all"))})
    except (ValueError,TypeError) as e: return fail(e)

def _create_transaction(d, source):
    """Create a transaction and its activity record atomically."""
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        totals = {r["type"]: int(r["total"] or 0) for r in c.execute(
            "SELECT type, SUM(amount) total FROM transactions GROUP BY type")}
        income, expense = totals.get("income", 0), totals.get("expense", 0)
        savings = max(0, totals.get("saving_deposit", 0) - totals.get("saving_withdrawal", 0))
        debt = max(0, totals.get("debt", 0) - totals.get("debt_payment", 0))
        cash = income - expense + totals.get("debt", 0) - totals.get("saving_deposit", 0) + totals.get("saving_withdrawal", 0) - totals.get("debt_payment", 0)
        settings = {r["key"][7:]: int(r["value"]) for r in c.execute("SELECT * FROM settings WHERE key LIKE 'budget_%'")}
        limit = settings.get("max_transaction", 0)
        if d["type"] == "expense" and limit and d["amount"] > limit:
            raise ValueError("Melebihi batas maksimal per transaksi.")
        if d["type"] == "saving_deposit" and d["amount"] > cash:
            raise ValueError("Saldo kas tidak mencukupi untuk menyetor ke vault/tabungan.")
        if d["type"] == "saving_withdrawal" and d["amount"] > savings:
            raise ValueError("Saldo vault/tabungan tidak mencukupi untuk penarikan ini.")
        if d["type"] == "debt_payment" and d["amount"] > debt:
            raise ValueError("Pembayaran melebihi total utang yang tercatat.")
        if d["type"] == "debt_payment" and d["amount"] > cash:
            raise ValueError("Saldo kas tidak mencukupi untuk membayar utang.")
        tid = int(c.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM transactions").fetchone()[0])
        if d.get("created_at"):
            c.execute("INSERT INTO transactions(id,type,amount,description,category,created_at) VALUES(?,?,?,?,?,?)",
                      (tid, d["type"], d["amount"], d["description"], d["category"], d["created_at"]))
        else:
            c.execute("INSERT INTO transactions(id,type,amount,description,category) VALUES(?,?,?,?,?)",
                      (tid, d["type"], d["amount"], d["description"], d["category"]))
        row = dict(c.execute("SELECT * FROM transactions WHERE id=?", (tid,)).fetchone())
        label = {"income":"pemasukan cash", "expense":"pengeluaran cash", "saving_deposit":"penambahan vault", "saving_withdrawal":"penarikan vault", "debt":"penambahan utang", "debt_payment":"pembayaran utang"}[d["type"]]
        c.execute("INSERT INTO activity_logs(action,description,transaction_id,source) VALUES(?,?,?,?)",
                  ("Tambah", f"Tambah {label}: {d['description']} · Rp{d['amount']:,}".replace(",", "."), tid, source))
    return row


@api.post("/chat")
def chat():
    try:
        d = parse((request.get_json(silent=True) or {}).get("message", ""))
        row = _create_transaction(d, "Chat")
        return jsonify({"ok": True, "transaction": row, "summary": summary()})
    except (ValueError, TypeError) as e:
        return fail(e)


@api.post("/transactions/manual")
def manual_transaction():
    try:
        d = parse_manual(request.get_json(force=True) or {})
        row = _create_transaction(d, "Manual")
        return jsonify({"ok": True, "transaction": row, "summary": summary()})
    except (ValueError, TypeError) as e:
        return fail(e)


@api.get("/logs")
def get_logs():
    try:
        limit = min(max(int(request.args.get("limit", 200)), 1), 1000)
        with connect() as c:
            rows = [dict(r) for r in c.execute("SELECT * FROM activity_logs ORDER BY created_at DESC,id DESC LIMIT ?", (limit,))]
        return jsonify({"ok": True, "data": rows})
    except (ValueError, TypeError) as e:
        return fail(e)

@api.put("/transactions/<int:tid>")
def update_transaction(tid):
    try:
        d=request.get_json(force=True) or {}
        amount=int(d.get("amount",0)); desc=str(d.get("description","")).strip(); raw_date=str(d.get("created_at","")).strip()
        if amount<=0 or amount>10**12: raise ValueError("Nominal harus lebih dari 0 dan maksimal 1 triliun.")
        if not desc or len(desc)>160: raise ValueError("Keterangan wajib diisi (maksimal 160 karakter).")
        parsed=datetime.fromisoformat(raw_date.replace("Z","+00:00"))
        if parsed.tzinfo: parsed=parsed.astimezone().replace(tzinfo=None)
        stamp=parsed.strftime("%Y-%m-%d %H:%M:%S")
        with connect() as c:
            cur=c.execute("UPDATE transactions SET amount=?,description=?,category=?,created_at=? WHERE id=?",(amount,desc,category(desc),stamp,tid))
            if not cur.rowcount: return fail("Transaksi tidak ditemukan.",404)
            row=dict(c.execute("SELECT * FROM transactions WHERE id=?",(tid,)).fetchone())
            c.execute("INSERT INTO activity_logs(action,description,transaction_id,source) VALUES(?,?,?,?)",
                      ("Edit", f"Edit transaksi: {desc} · Rp{amount:,}".replace(",", "."), tid, "Keuangan"))
        return jsonify({"ok":True,"transaction":row})
    except (ValueError,TypeError) as e: return fail(e)

@api.delete("/transactions/<int:tid>")
def delete(tid):
    with connect() as c:
        row = c.execute("SELECT description,amount FROM transactions WHERE id=?", (tid,)).fetchone()
        if not row:
            return fail("Transaksi tidak ditemukan.", 404)
        c.execute("DELETE FROM transactions WHERE id=?", (tid,))
        c.execute("INSERT INTO activity_logs(action,description,transaction_id,source) VALUES(?,?,?,?)",
                  ("Hapus", f"Hapus transaksi: {row['description']} · Rp{int(row['amount']):,}".replace(",", "."), tid, "Keuangan"))
    return jsonify({"ok":True})

@api.get("/budgets")
def get_budgets():
    return jsonify({"ok":True,"data":budgets(),"spent":{p:spent(p) for p in ("daily","weekly","monthly")}})

@api.put("/budgets")
def put_budgets():
    try:
        d=request.get_json(force=True) or {}
        with connect() as c:
            for k in ("daily","weekly","monthly"):
                if k in d:
                    v=int(d[k])
                    if v<0 or v>10**12: raise ValueError("Nominal budget tidak valid.")
                    c.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",("budget_"+k,str(v)))
        return jsonify({"ok":True,"data":budgets()})
    except (ValueError,TypeError) as e: return fail(e)

@api.get("/export.xlsx")
def export_xlsx():
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill,Alignment
        from openpyxl.utils import get_column_letter
        wb=Workbook(); ws=wb.active; ws.title="Keuangan"
        ws.append(["ID","Tanggal","Jenis","Nominal (IDR)","Keterangan","Kategori"])
        labels={"income":"Pemasukan","expense":"Pengeluaran","debt":"Utang bertambah","debt_payment":"Pembayaran utang","saving_deposit":"Setoran tabungan","saving_withdrawal":"Penarikan tabungan"}
        for r in reversed(transactions(1000)): ws.append([r["id"],r["created_at"],labels.get(r["type"],r["type"]),r["amount"],r["description"],r["category"]])
        for cell in ws[1]:
            cell.font=Font(bold=True,color="FFFFFF"); cell.fill=PatternFill("solid",fgColor="172638"); cell.alignment=Alignment(horizontal="center")
        ws.freeze_panes="A2"; ws.auto_filter.ref=ws.dimensions
        for col,width in {1:9,2:22,3:20,4:19,5:38,6:22}.items(): ws.column_dimensions[get_column_letter(col)].width=width
        for row in ws.iter_rows(min_row=2): row[3].number_format='#,##0'
        b=BytesIO(); wb.save(b); b.seek(0)
        return Response(b.getvalue(),mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",headers={"Content-Disposition":"attachment; filename=keuangan.xlsx"})
    except ImportError: return fail("Install openpyxl terlebih dahulu.",500)
