"""Investment Theory bonus project. Run python3 trading.py --help."""
import argparse
import fcntl
import hashlib
import json
import os
import sys
import time as clock
from datetime import datetime, time
from getpass import getpass
from pathlib import Path

import journal
from kiwoom import BrokerError, KST, MockBroker, order_number
from strategy import END, START, decide, fresh

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / ".local"
KEYFILE = LOCAL / "mock_keys.json"


def credentials():
    key = os.environ.get("KIWOOM_MOCK_APPKEY")
    secret = os.environ.get("KIWOOM_MOCK_SECRETKEY")
    if key and secret:
        return key, secret
    if KEYFILE.exists():
        data = json.loads(KEYFILE.read_text())
        return data["appkey"], data["secretkey"]
    raise BrokerError("모의투자 키가 필요합니다. python3 trading.py configure 를 실행하세요.")


def configure():
    key = getpass("모의 App Key (입력 숨김): ").strip()
    secret = getpass("모의 Secret Key (입력 숨김): ").strip()
    if not key or not secret:
        raise BrokerError("두 키를 모두 입력하세요.")
    tmp = KEYFILE.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600), "w") as stream:
        json.dump({"appkey": key, "secretkey": secret}, stream)
    tmp.replace(KEYFILE)
    print("이 Mac의 .local 폴더에 모의 키를 저장했습니다.")


def now_kst():
    return datetime.now(KST)


def in_order_window(now):
    return now.weekday() < 5 and time(9, 5) <= now.time() < time(15, 20)


def inspect_account(db, broker, phase):
    opened = journal.reconcile(db, broker, now_kst())
    bal = broker.balance()
    bars = broker.bars(now_kst())
    now = now_kst()
    journal.snapshot(db, now, phase, bal, bars)
    if phase == "check":
        try:
            journal.record_costs(db, broker, now)
        except (BrokerError, KeyError, ValueError) as exc:
            journal.event(db, f"키움 비용 항목 조회 보류: {exc}")
    print(f"모의조회 완료 | D+2 현금 {bal.cash:,}원 | 주문가능 {bal.available:,}원 | "
          f"KODEX 200 {bal.quantity}주 | 평가액 {bal.equity:,}원")
    if bars:
        print(f"최근 완성 5분봉 {bars[-1][0]:%Y-%m-%d %H:%M} KST, 종가 {bars[-1][1]:,}원")
    if not bars:
        raise BrokerError("시세에서 완성된 5분봉을 확인하지 못했습니다.")
    p = journal.pending(db)
    if p:
        print(f"확인 중인 주문 {p['intent']} ({p['status']})")
    last_fill = db.execute("SELECT * FROM fills ORDER BY rowid DESC LIMIT 1").fetchone()
    if last_fill:
        print(f"최근 확인한 체결 | {last_fill['phase']} {last_fill['day']} {last_fill['fill_time']} | "
              f"{last_fill['side']} {last_fill['quantity']}주 × {last_fill['price']:,}원")
    return now, opened, bal, bars


def smoke(db, broker, side):
    now, opened, bal, bars = inspect_account(db, broker, "test")
    if journal.setting(db, "initial_cash"):
        raise BrokerError("평가 시작 후에는 테스트 주문을 분리할 수 없습니다.")
    if not in_order_window(now) or not fresh(bars, now):
        raise BrokerError("장중 최신 완성봉이 필요합니다. 평일 09:05~15:20 KST에 확인하세요.")
    if opened or journal.pending(db) or bal.other_positions:
        raise BrokerError("미확인 주문·미체결·기타 보유종목을 확인하세요.")
    if side == "buy" and (bal.quantity or min(bal.cash, bal.available) < bars[-1][1]):
        raise BrokerError("현금만 보유한 계좌와 1주 매수 가능 금액이 필요합니다.")
    if side == "sell" and (journal.net_fills(db, "test")[0] != 1 or bal.sellable != 1):
        raise BrokerError("이 프로그램의 테스트 매수 1주 체결을 먼저 확인하세요.")
    # Use one fixed intent per side, even if invoked again on another day.
    intent = f"test-{side}"
    if db.execute("SELECT 1 FROM orders WHERE intent=? AND status NOT IN "
                  "('rejected','expired','verified_absent')", (intent,)).fetchone():
        print("이미 기록된 테스트 주문입니다.")
        return
    # An explicitly failed attempt may be repeated while preserving its audit trail.
    with db:
        db.execute("UPDATE orders SET intent=intent||'-'||submitted_at WHERE intent=? "
                   "AND status IN ('rejected','expired','verified_absent')", (intent,))
    journal.submit(db, broker, intent, now, "test", side, 1)
    inspect_account(db, broker, "test")


def evaluate_tick(db, broker):
    now = now_kst()
    opened = journal.reconcile(db, broker, now)
    bal = broker.balance()
    bars = broker.bars(now_kst())
    now = now_kst()
    if not START <= now.date() <= END or not time(9, 45) <= now.time() < time(15, 37):
        return
    active = journal.pending(db)
    tracked, cash_flow = journal.net_fills(db, "strategy")
    issue = ""
    if active:
        issue = f"{active['intent']} {active['status']}"
    elif opened or bal.other_positions or bal.quantity != tracked:
        issue = "계좌 잔고·미체결을 프로그램 기록과 대조하세요."
    initial = journal.setting(db, "initial_cash")
    if initial is None:
        if issue or bal.cash <= 0 or bal.quantity or not fresh(bars, now) or now.time() >= time(15, 20):
            raise BrokerError("평가 시작 보류. 현금만 보유한 모의계좌, 최신 시세와 장중 시간 확인. " + issue)
        journal.remember(db, "initial_cash", bal.cash)
        initial = str(bal.cash)
    cost = None if issue else int(initial) + cash_flow - bal.cash
    journal.snapshot(db, now, "strategy", bal, bars, cost)
    signal = decide(bars, bal, now)
    bar, price = bars[-1] if bars else (None, None)
    if not in_order_window(now):
        issue = issue or "outside_order_window"
    with db:
        db.execute("INSERT INTO signals VALUES (?,?,?,?,?,?,?,?,?)",
                   (now.isoformat(), bar.isoformat() if bar else None, price,
                    signal.fast or None, signal.slow or None, signal.side, signal.qty,
                    signal.reason, issue))
    if issue or signal.qty == 0 or signal.side == "hold":
        return
    journal.submit(db, broker, "strategy-" + bar.isoformat() + "-" + signal.side,
                   now, "strategy", signal.side, signal.qty, price if signal.side == "buy" else 0)


def run(db, broker):
    now = now_kst()
    if (not START <= now.date() <= END or now.weekday() >= 5
            or now.time() >= time(15, 37)):
        raise BrokerError(f"운용 예정일 {START}~{END}, 평일 15:37 이전에 시작하세요.")
    session = now.date()
    print("장중 모의전략 실행 중. 09:45부터 기록하고 15:37에 종료합니다.", flush=True)
    while now_kst().date() == session and now_kst().time() < time(15, 37):
        if now_kst().time() >= time(9, 45):
            try:
                evaluate_tick(db, broker)
            except (BrokerError, KeyError, ValueError) as exc:
                journal.event(db, f"조회·처리 보류: {exc}")
        clock.sleep(25)


def resolve(db, broker, intent, result):
    row = db.execute("SELECT * FROM orders WHERE intent=? AND status='unknown'", (intent,)).fetchone()
    if not row:
        raise BrokerError("해당 미확인 주문이 없습니다.")
    history = broker.history(row["day"])
    candidates = {order_number(r["ord_no"]) for r in history if journal.matches(r, row)}
    if result == "absent":
        known = {r[0] for r in db.execute("SELECT broker_no FROM orders WHERE day=?", (row["day"],))}
        if candidates - known:
            raise BrokerError("주문내역에 일치 가능성이 있는 주문번호가 있습니다.")
        status, broker_no = "verified_absent", None
    else:
        status, broker_no = "accepted", order_number(result)
        if broker_no not in candidates:
            raise BrokerError("주문일·종목·수량·방향이 일치하는 키움 주문을 찾지 못했습니다.")
    with db:
        db.execute("UPDATE orders SET status=?, broker_no=? WHERE intent=?", (status, broker_no, intent))
    journal.event(db, f"대조 처리 {intent} {status}")


def main():
    p = argparse.ArgumentParser(description="키움 KRX 모의투자 과제")
    sub = p.add_subparsers(dest="cmd", required=True)
    for cmd, label in [("configure", "모의 키 로컬 저장"), ("check", "조회 및 체결 대조"),
                       ("run", "해당 평가일 장중 운용"), ("export", "기록을 CSV로 내보내기")]:
        sub.add_parser(cmd, help=label)
    sub.add_parser("test-order", help="1주 모의 테스트 주문").add_argument("side", choices=["buy", "sell"])
    recovery = sub.add_parser("resolve", help="키움 화면 대조 후 응답 유실 주문 연결")
    recovery.add_argument("intent")
    recovery.add_argument("order_number_or_absent")
    args = p.parse_args()
    LOCAL.mkdir(mode=0o700, exist_ok=True)
    with (LOCAL / "runner.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise BrokerError("프로그램이 이미 실행 중입니다.") from None
        if args.cmd == "configure":
            configure()
            return
        db = journal.connect(LOCAL / "journal.sqlite3")
        try:
            if args.cmd == "export":
                return
            key, secret = credentials()
            signature = hashlib.sha256(key.encode()).hexdigest()
            prior = journal.setting(db, "key_signature")
            if prior and signature != prior:
                raise BrokerError("저장된 운용 기록과 다른 모의 키입니다.")
            broker = MockBroker(key, secret)
            broker.authenticate()
            if not prior:
                journal.remember(db, "key_signature", signature)
            if args.cmd == "check":
                inspect_account(db, broker, "check")
            elif args.cmd == "test-order":
                smoke(db, broker, args.side)
            elif args.cmd == "resolve":
                resolve(db, broker, args.intent, args.order_number_or_absent)
            else:
                run(db, broker)
        finally:
            journal.export(db, ROOT / "results")
            db.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("기록을 저장하고 종료했습니다.")
    except (BrokerError, KeyError, ValueError, OSError) as exc:
        sys.exit(str(exc))
