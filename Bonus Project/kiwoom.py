"""Kiwoom REST adapter for KRX simulated trading. Standard library only."""
import json
import socket
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
HOST = "https://mockapi.kiwoom.com"
SYMBOL = "069500"
ACCOUNT = "/api/dostk/acnt"


class BrokerError(Exception):
    pass


class Rejected(BrokerError):
    """The broker returned an explicit nonzero application code."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


@dataclass
class Balance:
    cash: int  # D+2 expected cash, including unsettled transactions
    available: int
    quantity: int
    sellable: int
    average: int
    market_value: int
    other_positions: bool

    @property
    def equity(self):
        return self.cash + self.market_value


def number(row, key):
    return int(str(row[key]).replace(",", "").strip())


def order_number(value):
    value = str(value).strip()
    if not value.isdigit() or int(value) <= 0:
        raise BrokerError("유효한 주문·체결 번호가 없습니다.")
    return str(int(value))


class MockBroker:
    def __init__(self, key, secret):
        self.key, self.secret = key, secret
        self.opener = build_opener(NoRedirect())
        self.token = None
        self.expiry = None
        self.last_call = 0.0

    def _post(self, path, tr, body, cursor=""):
        time.sleep(max(0, 1.05 - (time.monotonic() - self.last_call)))
        header = {"Content-Type": "application/json;charset=UTF-8", "api-id": tr}
        if path != "/oauth2/token":
            header["authorization"] = f"Bearer {self.token}"
        if cursor:
            header.update({"cont-yn": "Y", "next-key": cursor})
        req = Request(HOST + path, json.dumps(body).encode(), header, method="POST")
        self.last_call = time.monotonic()
        try:
            with self.opener.open(req, timeout=10) as response:
                data = json.load(response)
                more = response.headers.get("cont-yn", "N") == "Y"
                key = response.headers.get("next-key", "")
        except HTTPError as exc:
            if exc.code == 401:
                self.token = None
            raise BrokerError(f"{tr} HTTP {exc.code}") from None
        except (URLError, HTTPException, socket.timeout, OSError, ValueError) as exc:
            raise BrokerError(f"{tr} 응답 확인 실패 ({type(exc).__name__})") from None
        if not isinstance(data, dict) or "return_code" not in data:
            raise BrokerError(f"{tr} 응답 형식 오류")
        if str(data["return_code"]) != "0":
            self.token = None  # Reauthenticate on the next poll.
            raise Rejected(f"{tr} 키움 오류코드 {data['return_code']}")
        if more and not key:
            raise BrokerError(f"{tr} 연속조회 키 누락")
        return data, key if more else ""

    def authenticate(self):
        if self.token and datetime.now(KST) + timedelta(minutes=2) < self.expiry:
            return
        data, _ = self._post("/oauth2/token", "au10001", {
            "grant_type": "client_credentials", "appkey": self.key, "secretkey": self.secret})
        self.expiry = datetime.strptime(data["expires_dt"], "%Y%m%d%H%M%S").replace(tzinfo=KST)
        self.token = data["token"]
        if not self.token:
            raise BrokerError("토큰 누락")

    def call(self, path, tr, body, cursor=""):
        self.authenticate()
        return self._post(path, tr, body, cursor)

    def rows(self, tr, body, field):
        cursor, seen = "", set()
        while True:
            data, cursor = self.call(ACCOUNT, tr, body, cursor)
            if not isinstance(data[field], list):
                raise BrokerError(f"{tr} 목록 형식 오류")
            yield from data[field]
            if not cursor:
                return
            if cursor in seen:
                raise BrokerError(f"{tr} 연속조회 키 반복")
            seen.add(cursor)

    def balance(self):
        deposit, _ = self.call(ACCOUNT, "kt00001", {"qry_tp": "3"})
        rows = self.rows("kt00018", {"qry_tp": "1", "dmst_stex_tp": "KRX"},
                         "acnt_evlt_remn_indv_tot")
        quantity = sellable = average = market_value = 0
        other = False
        for row in rows:
            qty = number(row, "rmnd_qty")
            if not qty:
                continue
            market_value += qty * abs(number(row, "cur_prc"))
            if row["stk_cd"].strip().removeprefix("A") == SYMBOL:
                quantity += qty
                sellable += number(row, "trde_able_qty")
                average = number(row, "pur_pric")
            else:
                other = True
        return Balance(number(deposit, "d2_entra"), number(deposit, "ord_alow_amt"),
                       quantity, sellable, average, market_value, other)

    def bars(self, now):
        data, _ = self.call("/api/dostk/chart", "ka10080", {
            "stk_cd": SYMBOL, "tic_scope": "5", "upd_stkpc_tp": "1",
            "base_dt": now.strftime("%Y%m%d")})
        bars = {}
        for row in data["stk_min_pole_chart_qry"]:
            stamp = datetime.strptime(row["cntr_tm"], "%Y%m%d%H%M%S").replace(tzinfo=KST)
            price = abs(number(row, "cur_prc"))
            if price > 0 and stamp + timedelta(minutes=5) <= now:
                bars[stamp] = price
        return sorted(bars.items())

    def open_orders(self):
        return list(self.rows("ka10075", {"all_stk_tp": "0", "trde_tp": "0",
                              "stk_cd": "", "stex_tp": "1"}, "oso"))

    def history(self, day):
        return list(self.rows("kt00009", {
            "ord_dt": day.replace("-", ""), "stk_bond_tp": "1", "mrkt_tp": "0",
            "sell_tp": "0", "qry_tp": "0", "stk_cd": SYMBOL, "fr_ord_no": "",
            "dmst_stex_tp": "KRX"}, "acnt_ord_cntr_prst_array"))

    def cost_rows(self):
        return self.rows("ka10076", {"stk_cd": SYMBOL, "qry_tp": "1", "sell_tp": "0",
                         "ord_no": "", "stex_tp": "1"}, "cntr")

    def order(self, side, qty, limit):
        data, _ = self.call("/api/dostk/ordr", "kt10000" if side == "buy" else "kt10001", {
            "dmst_stex_tp": "KRX", "stk_cd": SYMBOL, "ord_qty": str(qty),
            "ord_uv": str(limit) if limit else "", "trde_tp": "0" if limit else "3",
            "cond_uv": ""})
        return order_number(data["ord_no"])
