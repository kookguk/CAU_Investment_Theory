"""Local web application. Run python3 app.py, then visit the printed URL."""

import argparse
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from rebalance import InputError, analyze

ROOT = Path(__file__).resolve().parent


class Handler(SimpleHTTPRequestHandler):
    def send_json(self, value, status=200):
        body = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if urlsplit(self.path).path == "/api/samples":
            samples = json.loads((ROOT / "samples/portfolios.json").read_text(encoding="utf-8"))
            self.send_json(samples)
        else:
            super().do_GET()

    def do_POST(self):
        if self.path != "/api/analyze":
            return self.send_error(404)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 32768:
                raise InputError("입력 데이터 크기를 확인하세요.")
            data = json.loads(self.rfile.read(size))
            result = analyze(data)
        except InputError as exc:
            self.send_json({"error": str(exc)}, 400)
        except (ValueError, RecursionError):
            self.send_json({"error": "입력 데이터 형식을 확인하세요."}, 400)
        else:
            self.send_json(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Weightfolio 리밸런싱 분석기")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    handler = partial(Handler, directory=str(ROOT / "static"))
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"Weightfolio  http://127.0.0.1:{server.server_port}  (종료: Ctrl+C)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
