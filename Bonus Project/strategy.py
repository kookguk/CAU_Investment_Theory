"""Rules frozen before the forward mock evaluation. Times are in Seoul."""
from dataclasses import dataclass
from datetime import date, time, timedelta

START = date(2026, 12, 7)
END = date(2026, 12, 10)


@dataclass
class Signal:
    side: str
    qty: int
    reason: str
    fast: float = 0
    slow: float = 0


def fresh(bars, now):
    return bool(bars and bars[-1][0].date() == now.date()
                and timedelta(minutes=5) <= now - bars[-1][0] < timedelta(minutes=10))


def decide(bars, balance, now):
    if not fresh(bars, now):
        return Signal("hold", 0, "no_fresh_completed_bar")
    price = bars[-1][1]
    if balance.quantity and now.time() >= time(15, 15):
        return Signal("sell", balance.sellable, "session_exit")
    if balance.quantity and balance.average > 0 and price * 100 <= balance.average * 99:
        return Signal("sell", balance.sellable, "one_percent_stop")
    recent = bars[-9:]
    if (len(recent) < 9 or recent[0][0].date() != now.date()
            or recent[0][0].time() < time(9)
            or recent[-1][0] - recent[0][0] != timedelta(minutes=40)
            or any(b[0] - a[0] != timedelta(minutes=5) for a, b in zip(recent, recent[1:]))):
        return Signal("hold", 0, "warming_up_or_missing_bar")
    prices = [p for _, p in recent]
    # Cross-multiply integer sums for the previous and current 3/8-bar averages.
    def spread(window):
        return 8 * sum(window[-3:]) - 3 * sum(window[-8:])
    previous, current = spread(prices[:-1]), spread(prices)
    fast, slow = sum(prices[-3:]) / 3, sum(prices[-8:]) / 8
    if balance.quantity and previous >= 0 > current:
        return Signal("sell", balance.sellable, "cross_down", fast, slow)
    if not balance.quantity and previous <= 0 < current and now.time() < time(15, 10):
        budget = min(balance.equity // 5, balance.available, balance.cash)
        qty = max(0, budget * 99 // (price * 100))
        return Signal("buy", qty, "cross_up", fast, slow)
    return Signal("hold", 0, "no_entry_or_exit", fast, slow)
