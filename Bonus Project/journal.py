"""Persistent order intents and broker-confirmed fills; CSV export is repeatable."""
import csv
import sqlite3
from contextlib import closing
from datetime import datetime
from kiwoom import BrokerError, KST, Rejected, SYMBOL, number, order_number

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS orders (
 intent TEXT PRIMARY KEY, day TEXT, phase TEXT, submitted_at TEXT, side TEXT,
 quantity INTEGER, limit_price INTEGER, status TEXT, broker_no TEXT,
 UNIQUE(day, broker_no));
CREATE TABLE IF NOT EXISTS fills (
 day TEXT, broker_no TEXT, fill_no TEXT, phase TEXT, fill_time TEXT, side TEXT,
 quantity INTEGER, price INTEGER, PRIMARY KEY(day, broker_no, fill_no));
CREATE TABLE IF NOT EXISTS reported_costs (
 day TEXT, broker_no TEXT, phase TEXT, observed_at TEXT, broker_order_time TEXT,
 execution_qty INTEGER, remaining_qty INTEGER, commission_krw INTEGER, tax_krw INTEGER,
 UNIQUE(day,broker_no,execution_qty,remaining_qty,commission_krw,tax_krw));
CREATE TABLE IF NOT EXISTS portfolio (
 observed_at TEXT PRIMARY KEY, phase TEXT, cash_d2 INTEGER, available INTEGER,
 quantity INTEGER, holdings_value INTEGER, equity INTEGER,
 benchmark_price INTEGER, benchmark_bar TEXT, cumulative_cost_krw INTEGER);
CREATE TABLE IF NOT EXISTS signals (
 observed_at TEXT PRIMARY KEY, bar TEXT, price INTEGER, sma3 REAL, sma8 REAL,
 side TEXT, quantity INTEGER, reason TEXT, order_block TEXT);
CREATE TABLE IF NOT EXISTS events (observed_at TEXT, message TEXT);
"""


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db


def event(db, message):
    with db:
        db.execute("INSERT INTO events VALUES (?,?)", (datetime.now(KST).isoformat(), message))
    print(message, flush=True)


def setting(db, key):
    row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row[0] if row else None


def remember(db, key, value):
    with db:
        db.execute("INSERT INTO meta VALUES (?,?)", (key, str(value)))


def submit(db, broker, intent, now, phase, side, qty, limit=0):
    if qty < 1:
        return
    with db:
        saved = db.execute("INSERT OR IGNORE INTO orders VALUES (?,?,?,?,?,?,?,'unknown',NULL)",
                           (intent, now.date().isoformat(), phase, now.isoformat(), side, qty, limit))
    if not saved.rowcount:
        return
    # Commit before the network call. A lost response must never trigger a second POST.
    try:
        broker_no = broker.order(side, qty, limit)
    except Rejected as exc:
        with db:
            db.execute("UPDATE orders SET status='rejected' WHERE intent=?", (intent,))
        event(db, str(exc))
        return
    with db:
        db.execute("UPDATE orders SET broker_no=?,status='accepted' WHERE intent=?",
                   (broker_no, intent))
    event(db, f"{phase} {side} {qty}주 주문 접수 (주문번호 {broker_no})")




def matches(row, order):
    side_name = "매수" if order["side"] == "buy" else "매도"
    return (row["stk_cd"].strip().removeprefix("A") == SYMBOL
            and side_name in row["io_tp_nm"] and number(row, "ord_qty") == order["quantity"])


def record_costs(db, broker, now):
    day = now.date().isoformat()
    known = dict(db.execute("SELECT broker_no, phase FROM orders WHERE day=? AND broker_no IS NOT NULL",
                            (day,)))
    if not known:
        return
    with db:
        for row in broker.cost_rows():
            ident = order_number(row["ord_no"])
            if ident not in known or not str(row["cntr_qty"]).strip() or number(row, "cntr_qty") <= 0:
                continue
            fee, tax = (str(row[k]).strip() for k in ("tdy_trde_cmsn", "tdy_trde_tax"))
            if not fee or not tax:
                continue
            db.execute("INSERT OR IGNORE INTO reported_costs VALUES (?,?,?,?,?,?,?,?,?)",
                       (day, ident, known[ident], now.isoformat(), row["ord_tm"],
                        number(row, "cntr_qty"), number(row, "oso_qty"), int(fee), int(tax)))


def reconcile(db, broker, now):
    """Refresh outstanding orders, including earlier dates after a disconnect."""
    active = db.execute("SELECT * FROM orders WHERE status IN ('accepted','partial')").fetchall()
    opened = broker.open_orders()
    open_ids = {order_number(r["ord_no"]) for r in opened if number(r, "oso_qty") > 0}
    new_fills = False
    for day in sorted({o["day"] for o in active}):
        history = broker.history(day)
        for order in (o for o in active if o["day"] == day):
            ident = order["broker_no"]
            with db:
                for row in history:
                    if order_number(row["ord_no"]) != ident or not matches(row, order):
                        continue
                    q = number(row, "cntr_qty") if str(row["cntr_qty"]).strip() else 0
                    if q <= 0:
                        continue
                    price = number(row, "cntr_uv")
                    if price <= 0:
                        raise BrokerError("체결단가 누락")
                    inserted = db.execute("INSERT OR IGNORE INTO fills VALUES (?,?,?,?,?,?,?,?)",
                               (day, ident, order_number(row["cntr_no"]), order["phase"],
                                row["cntr_tm"], order["side"], q, price))
                    new_fills |= bool(inserted.rowcount) and day == now.date().isoformat()
                q = db.execute("SELECT COALESCE(SUM(quantity),0) FROM fills "
                               "WHERE day=? AND broker_no=?", (day, ident)).fetchone()[0]
                if q > order["quantity"]:
                    raise BrokerError("누적 체결량이 주문량을 초과합니다.")
                status = "partial" if q else "accepted"
                if q == order["quantity"]:
                    status = "filled"
                elif (day < now.date().isoformat() or
                      (now.hour, now.minute) >= (15, 31) and ident not in open_ids):
                    status = "expired_partial" if q else "expired"
                db.execute("UPDATE orders SET status=? WHERE intent=?", (status, order["intent"]))
    if new_fills:
        try:
            record_costs(db, broker, now)
        except (BrokerError, KeyError, ValueError) as exc:
            event(db, f"키움 비용 항목 조회 보류: {exc}")
    return bool(open_ids)


def pending(db):
    return db.execute("SELECT intent,status FROM orders WHERE status IN "
                      "('unknown','accepted','partial') LIMIT 1").fetchone()


def net_fills(db, phase):
    return db.execute("""SELECT
        COALESCE(SUM(CASE side WHEN 'buy' THEN quantity ELSE -quantity END),0),
        COALESCE(SUM(CASE side WHEN 'sell' THEN quantity*price ELSE -quantity*price END),0)
        FROM fills WHERE phase=?""", (phase,)).fetchone()


def snapshot(db, now, phase, bal, bars, cost=None):
    bar, price = bars[-1] if bars else (None, None)
    with db:
        db.execute("INSERT OR REPLACE INTO portfolio VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (now.isoformat(), phase, bal.cash, bal.available, bal.quantity,
                    bal.market_value, bal.equity, price, bar.isoformat() if bar else None, cost))


def export(db, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for table in ("orders", "fills", "reported_costs", "portfolio", "signals", "events"):
        tmp = folder / (table + ".tmp")
        with closing(db.execute(f"SELECT * FROM {table} ORDER BY rowid")) as rows:
            with tmp.open("w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.writer(stream)
                writer.writerow([c[0] for c in rows.description])
                writer.writerows(rows)
        tmp.replace(folder / (table + ".csv"))
