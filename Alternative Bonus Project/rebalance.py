"""Deterministic one-period portfolio allocations. All amounts are in KRW."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from math import fsum


class InputError(ValueError):
    pass


@dataclass(frozen=True)
class Asset:
    name: str
    holding: float
    weight: float


def number(value, label, maximum, places):
    try:
        n = Decimal(str(value))
    except InvalidOperation:
        raise InputError(f"{label}: 숫자를 입력하세요.") from None
    if not n.is_finite() or not 0 <= n <= maximum:
        raise InputError(f"{label}: 0 이상 {maximum:,} 이하로 입력하세요.")
    if n != n.quantize(Decimal(1).scaleb(-places)):
        raise InputError(f"{label}: 소수 자릿수는 최대 {places}자리입니다.")
    return n


def read_portfolio(data):
    if not isinstance(data, dict):
        raise InputError("포트폴리오 입력 형식을 확인하세요.")
    rows = data.get("assets")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 12:
        raise InputError("자산을 1개 이상 12개 이하로 입력하세요.")
    assets, names, total = [], set(), Decimal(0)
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not isinstance(row.get("name"), str):
            raise InputError(f"{i}번째 자산명을 입력하세요.")
        name = row["name"].strip()
        if not name or len(name) > 32 or name.casefold() in names:
            raise InputError(f"{i}번째 자산명은 중복 없이 1~32자로 입력하세요.")
        names.add(name.casefold())
        holding = number(row.get("holding"), f"{name} 보유액", 10**12, 0)
        weight = number(row.get("target"), f"{name} 목표 비중", 100, 2)
        total += weight
        assets.append(Asset(name, float(holding), float(weight / 100)))
    if total != 100:
        raise InputError(f"목표 비중 합계가 {total}%입니다. 100%로 맞춰 주세요.")
    cash = float(number(data.get("cash"), "추가 투자금", 10**12, 0))
    fee = float(number(data.get("fee_pct"), "거래 수수료율", 5, 3) / 100)
    if not cash and not any(a.holding for a in assets):
        raise InputError("보유액 또는 추가 투자금 중 하나는 0보다 커야 합니다.")
    return assets, cash, fee


def buys_only(assets, cash, fee):
    """Project target shortfalls onto the nonnegative purchase-budget simplex."""
    budget = cash / (1 + fee)
    if budget == 0:
        return [0.0] * len(assets)
    final_value = fsum(a.holding for a in assets) + budget
    gaps = [a.weight * final_value - a.holding for a in assets]
    ordered = sorted(gaps, reverse=True)
    # Only gaps above the common cutoff receive funds.
    for count in range(1, len(ordered) + 1):
        cutoff = (fsum(ordered[:count]) - budget) / count
        if count == len(ordered) or ordered[count] <= cutoff:
            break
    return [max(0.0, gap - cutoff) for gap in gaps]


def exact_target(assets, gross, fee):
    """Solve V + fee * turnover(V) = gross for post-cost portfolio value V."""
    value = gross
    if fee:
        low, high = 0.0, gross
        for _ in range(64):
            value = (low + high) / 2
            turnover = fsum(abs(a.weight * value - a.holding) for a in assets)
            if value + fee * turnover > gross:
                high = value
            else:
                low = value
        value = (low + high) / 2
    return [a.weight * value - a.holding for a in assets]


def summarize(assets, trades, fee):
    positions = [a.holding + d for a, d in zip(assets, trades)]
    value = fsum(positions)
    weights = [p / value for p in positions]
    drift = 50 * fsum(abs(w - a.weight) for w, a in zip(weights, assets))
    return dict(trades=trades, positions=positions, weights=weights,
                value=value, cost=fee * fsum(abs(d) for d in trades), drift=drift)


def analyze(data):
    assets, cash, fee = read_portfolio(data)
    current = fsum(a.holding for a in assets)
    before = [a.holding / current for a in assets] if current else None
    drift = 50 * fsum(abs(w - a.weight) for w, a in zip(before, assets)) if before else None
    blocked = [a.name for a in assets if a.weight == 0 and a.holding > 0]
    minimum = None
    if not blocked:
        required_value = max(a.holding / a.weight for a in assets if a.weight)
        minimum = max(0.0, (required_value - current) * (1 + fee))
    return dict(
        current=current, before=before, drift=drift, minimum=minimum, blocked=blocked,
        buy=summarize(assets, buys_only(assets, cash, fee), fee),
        full=summarize(assets, exact_target(assets, current + cash, fee), fee),
    )
