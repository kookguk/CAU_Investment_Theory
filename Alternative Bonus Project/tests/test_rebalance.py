import json
import random
import unittest
from pathlib import Path

from rebalance import InputError, analyze


def portfolio(holdings=(7_000_000, 3_000_000), weights=(60, 40), cash=1_000_000, fee=0):
    return {"assets": [{"name": f"자산 {i}", "holding": h, "target": w}
                       for i, (h, w) in enumerate(zip(holdings, weights))],
            "cash": cash, "fee_pct": fee}


class RebalanceTests(unittest.TestCase):
    def test_worked_example(self):
        r = analyze(portfolio())
        self.assertEqual(r["buy"]["trades"], [0, 1_000_000])
        self.assertEqual(r["full"]["trades"], [-400_000, 1_400_000])
        self.assertAlmostEqual(r["buy"]["drift"], 40 / 11)
        self.assertAlmostEqual(r["minimum"], 5_000_000 / 3)

    def test_both_side_fees_against_closed_form(self):
        # Starting entirely in A, switch entirely to B at a 1% commission.
        r = analyze(portfolio((101_000, 0), (0, 100), cash=0, fee=1))
        self.assertAlmostEqual(r["full"]["value"], (101_000 - 1_010) / 1.01)
        self.assertAlmostEqual(sum(r["full"]["trades"]) + r["full"]["cost"], 0)
        self.assertIsNone(r["minimum"])
        self.assertEqual(r["blocked"], ["자산 0"])

    def test_minimum_includes_commissions(self):
        r = analyze(portfolio((60_000, 20_000), (50, 50), cash=40_400, fee=1))
        self.assertAlmostEqual(r["minimum"], 40_400)
        self.assertAlmostEqual(r["buy"]["drift"], 0)
        self.assertAlmostEqual(r["buy"]["cost"], 400)

    def test_new_account(self):
        r = analyze(portfolio((0, 0), cash=101_000, fee=1))
        self.assertIsNone(r["before"])
        self.assertIsNone(r["drift"])
        self.assertEqual(r["buy"]["positions"], [60_000, 40_000])

    def test_no_cash_already_at_target(self):
        r = analyze(portfolio((60, 40), cash=0, fee=0.5))
        self.assertEqual(r["minimum"], 0)
        for key in ("buy", "full"):
            self.assertAlmostEqual(r[key]["cost"], 0)
            self.assertAlmostEqual(r[key]["drift"], 0)

    def test_multiple_underweight_assets(self):
        r = analyze(portfolio((80, 15, 5), (40, 30, 30), cash=30))
        self.assertEqual(r["buy"]["trades"], [0, 10, 20])
        # Exhaustively compare every feasible integer allocation of these 30 won.
        targets = (52, 39, 39)
        def loss(buys):
            return sum((h + b - t) ** 2 for h, b, t in zip((80, 15, 5), buys, targets))
        optimum = min(loss((a, b, 30-a-b)) for a in range(31) for b in range(31-a))
        self.assertEqual(loss(r["buy"]["trades"]), optimum)

    def test_invalid_inputs(self):
        cases = [portfolio(cash=-1), portfolio(fee=5.001), portfolio(cash="NaN"),
                 portfolio(weights=(40, 40)), portfolio(holdings=(0, 0), cash=0),
                 portfolio(holdings=(20.5, 30)), portfolio(weights=(60.001, 39.999)),
                 portfolio(holdings=(), weights=()), {}, None]
        duplicate = portfolio()
        duplicate["assets"][1]["name"] = duplicate["assets"][0]["name"]
        for case in cases + [duplicate]:
            with self.subTest(data=case), self.assertRaises(InputError):
                analyze(case)

    def test_bundled_examples(self):
        path = Path(__file__).resolve().parents[1] / "samples/portfolios.json"
        for sample in json.loads(path.read_text(encoding="utf-8")):
            with self.subTest(sample=sample["title"]):
                self.assertAlmostEqual(analyze(sample)["full"]["drift"], 0)

    def test_randomized_budget_and_weights(self):
        rng = random.Random(2026)
        for _ in range(500):
            n = rng.randint(1, 12)
            cuts = sorted([0, 100] + [rng.randint(0, 100) for _ in range(n - 1)])
            weights = [b - a for a, b in zip(cuts, cuts[1:])]
            holdings = [rng.randrange(1_000_000) for _ in range(n)]
            cash = rng.randrange(10_000_000)
            r = analyze(portfolio(holdings, weights, cash, rng.choice([0, .015, 1, 5])))
            self.assertGreaterEqual(min(r["buy"]["trades"]), 0)
            for key in ("buy", "full"):
                plan = r[key]
                self.assertAlmostEqual(sum(plan["trades"]) + plan["cost"], cash, places=6)
                self.assertAlmostEqual(plan["value"] + plan["cost"], sum(holdings) + cash, places=6)
                self.assertGreaterEqual(min(plan["positions"]), 0)
            for actual, target in zip(r["full"]["weights"], weights):
                self.assertAlmostEqual(actual, target / 100)
