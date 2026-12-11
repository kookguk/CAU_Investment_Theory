"""Offline regression tests. All values are synthetic and stored in temporary folders."""
import csv
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import journal
import trading
from kiwoom import Balance, BrokerError, KST, MockBroker, Rejected, SYMBOL
from strategy import decide

NOW = datetime(2026, 12, 7, 9, 45, 5, tzinfo=KST)


class BrokerFixture(MockBroker):
    def __init__(self):
        super().__init__("fixture", "fixture")
        self.now = NOW
        self.prices = [100] * 8 + [105]
        self.trade_rows = []
        self.cost_records = []
        self.open_rows = []
        self.qty, self.cash = 0, 10000
        self.requests = []
        self.error = None

    def _post(self, path, tr, body, cursor=""):
        self.requests.append((tr, body))
        if tr == "au10001":
            return {"token": "dummy", "expires_dt": "20991231235959"}, ""
        if tr == "ka10080":
            rows = [{"cur_prc": str(-price), "cntr_tm":
                     (self.now.replace(second=0) - timedelta(minutes=5 * i)).strftime("%Y%m%d%H%M%S")}
                    for i, price in enumerate([999] + self.prices[::-1])]
            return {"stk_min_pole_chart_qry": rows}, ""
        if tr == "kt00001":
            return {"d2_entra": self.cash, "ord_alow_amt": self.cash}, ""
        if tr == "kt00018":
            return {"acnt_evlt_remn_indv_tot": [{"stk_cd": "A" + SYMBOL, "rmnd_qty": self.qty,
                    "trde_able_qty": self.qty, "pur_pric": "105", "cur_prc": self.prices[-1]}]}, ""
        if tr == "ka10075":
            return {"oso": self.open_rows}, ""
        if tr == "kt00009":
            return {"acnt_ord_cntr_prst_array": self.trade_rows}, ""
        if tr == "ka10076":
            return {"cntr": self.cost_records}, ""
        if tr in ("kt10000", "kt10001"):
            if self.error:
                raise self.error
            return {"ord_no": str(self.num_orders).zfill(7)}, ""
        raise AssertionError(tr)

    @property
    def num_orders(self):
        return sum(tr in ("kt10000", "kt10001") for tr, body in self.requests)

    def register_fill(self, broker_id, fill_no, qty, price, side, order_qty, cost=0):
        self.trade_rows.append({"ord_no": str(broker_id), "stk_cd": "A"+SYMBOL,
            "io_tp_nm": "현금매수" if side == "buy" else "현금매도", "ord_qty": order_qty,
            "cntr_qty": qty, "cntr_uv": price, "cntr_no": str(fill_no), "cntr_tm": "09:46:00"})
        total = sum(r["cntr_qty"] for r in self.trade_rows if r["ord_no"] == str(broker_id))
        self.cost_records.append({"ord_no": str(broker_id), "cntr_qty": qty, "ord_tm": "094600",
                                 "oso_qty": order_qty-total, "tdy_trde_cmsn": cost, "tdy_trde_tax": 0})
        signed_qty = qty if side == "buy" else -qty
        self.qty += signed_qty
        self.cash -= signed_qty * price + cost


class TradingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.db = journal.connect(self.folder / "test.db")
        self.addCleanup(self.db.close)
        self.broker = BrokerFixture()

    def tick(self, now):
        self.broker.now = now
        with patch("trading.now_kst", return_value=now):
            trading.evaluate_tick(self.db, self.broker)

    def test_order_to_partial_to_exit_and_csv(self):
        self.tick(NOW)
        self.assertEqual(self.broker.requests[-1][1]["ord_uv"], "105")
        self.assertEqual(journal.net_fills(self.db, "strategy")[0], 0)
        self.broker.register_fill(1, 1, 5, 104, "buy", 18, cost=1)
        self.broker.open_rows = [{"ord_no": "0000001", "oso_qty": "13"}]
        self.tick(NOW + timedelta(seconds=20))
        self.assertEqual(journal.pending(self.db)["status"], "partial")
        self.assertEqual(self.broker.num_orders, 1)
        self.broker.register_fill(1, 2, 13, 105, "buy", 18, cost=2)
        self.broker.open_rows = []
        self.tick(NOW + timedelta(seconds=30))
        self.assertIsNone(journal.pending(self.db))
        self.assertEqual(journal.net_fills(self.db, "strategy")[0], 18)
        self.broker.prices = [105] * 8 + [103]
        self.tick(NOW + timedelta(minutes=5))
        self.assertEqual(self.broker.requests[-1][0], "kt10001")
        self.broker.register_fill(2, 3, 18, 103, "sell", 18, cost=3)
        self.tick(NOW + timedelta(minutes=5, seconds=20))
        journal.export(self.db, self.folder)
        with (self.folder / "portfolio.csv").open(encoding="utf-8-sig") as stream:
            row = list(csv.DictReader(stream))[-1]
        self.assertEqual(int(row["cumulative_cost_krw"]), 6)
        self.assertEqual(int(row["equity"]), self.broker.cash)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM fills").fetchone()[0], 3)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM reported_costs").fetchone()[0], 3)

    def test_lost_ack_survives_restart(self):
        self.broker.error = BrokerError("timeout")
        with self.assertRaises(BrokerError):
            self.tick(NOW)
        reopened = journal.connect(self.folder / "test.db")
        self.addCleanup(reopened.close)
        self.assertEqual(journal.pending(reopened)["status"], "unknown")
        self.tick(NOW + timedelta(minutes=5))
        self.assertEqual(self.broker.num_orders, 1)
        self.broker.register_fill(1, 1, 18, 105, "buy", 18)
        intent = journal.pending(reopened)["intent"]
        with self.assertRaises(BrokerError):
            trading.resolve(reopened, self.broker, intent, "absent")
        trading.resolve(reopened, self.broker, intent, "1")
        journal.reconcile(reopened, self.broker, NOW)
        self.assertEqual(journal.net_fills(reopened, "strategy")[0], 18)

    def test_rejection_same_bar_and_unfilled_expiry(self):
        self.broker.error = Rejected("mock rejection")
        self.tick(NOW)
        self.tick(NOW + timedelta(seconds=20))
        self.assertEqual(self.broker.num_orders, 1)
        self.broker.error = None
        self.tick(NOW + timedelta(minutes=5))
        self.assertEqual(journal.pending(self.db)["status"], "accepted")
        journal.reconcile(self.db, self.broker, NOW + timedelta(days=1))
        self.assertIsNone(journal.pending(self.db))
        self.assertEqual(journal.net_fills(self.db, "strategy")[0], 0)

    def test_freshness_cross_and_close_exit(self):
        bars = self.broker.bars(NOW)
        self.assertEqual(bars[-1][1], 105)  # excludes in-progress price of 999
        bal = Balance(10000, 10000, 0, 0, 0, 0, False)
        self.assertEqual(decide(bars, bal, NOW).qty, 18)
        self.assertEqual(decide(bars[:-2], bal, NOW).qty, 0)
        self.assertEqual(decide(bars[1:], bal, NOW).qty, 0)
        self.broker.now = NOW.replace(hour=15, minute=15)
        bal.quantity = bal.sellable = 2
        self.assertEqual(decide(self.broker.bars(self.broker.now), bal, self.broker.now).reason,
                         "session_exit")

    def test_smoke_roundtrip_separate_from_strategy(self):
        with patch("trading.now_kst", return_value=NOW):
            trading.smoke(self.db, self.broker, "buy")
            self.broker.register_fill(1, 1, 1, 105, "buy", 1, cost=1)
            trading.smoke(self.db, self.broker, "sell")
            self.broker.register_fill(2, 1, 1, 105, "sell", 1, cost=1)
            self.tick(NOW)
        self.assertEqual(journal.setting(self.db, "initial_cash"), "9998")
        self.assertEqual(journal.net_fills(self.db, "strategy")[0], 0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM fills WHERE phase='test'").fetchone()[0], 2)

    def test_nontrading_hours_block_test_order(self):
        saturday = NOW - timedelta(days=2)
        with patch("trading.now_kst", return_value=saturday), self.assertRaises(BrokerError):
            trading.smoke(self.db, self.broker, "buy")
        self.assertEqual(self.broker.num_orders, 0)


if __name__ == "__main__":
    unittest.main()
