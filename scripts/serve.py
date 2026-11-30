"""
Local server for the MVP: serves app/ and keeps the NIFTY 500 screen fresh.

    python scripts/serve.py                 # http://localhost:8765
    python scripts/serve.py --port 8000 --interval 10

- During NSE market hours (Mon-Fri 09:15-15:30 IST) prices are re-downloaded
  and every company re-ranked every `--interval` minutes (default 15).
  Outside market hours it refreshes once an hour.
- Prices come from Yahoo Finance and are delayed; this is near-real-time,
  not a tick feed. Fundamentals are read from the weekly cache built by
  scripts/fetch_fundamentals.py.

API:
  GET  /api/status   -> last refresh time, next refresh, market state, errors
  POST /api/refresh  -> start a refresh now (returns immediately)
"""

import argparse
import json
import sys
import threading
import time
import traceback
from datetime import datetime, timedelta
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from neural_capm.data.universe import INDEX_TICKER, load_nifty500  # noqa: E402
from neural_capm.screening import pipeline  # noqa: E402

STATE = {"last_refresh": None, "next_refresh": None, "refreshing": False, "last_error": None,
         "interval_min": 15, "last_duration_s": None}
LOCK = threading.Lock()
WAKE = threading.Event()


def refresh(fetch: bool = True) -> None:
    with LOCK:
        if STATE["refreshing"]:
            return
        STATE["refreshing"] = True
    t0 = time.time()
    try:
        if fetch:
            pipeline.fetch_prices(load_nifty500()["ticker"].tolist() + [INDEX_TICKER])
        pipeline.build()
        STATE["last_refresh"] = datetime.now(pipeline.IST).isoformat(timespec="seconds")
        STATE["last_error"] = None
        print(f"[{STATE['last_refresh']}] refreshed in {time.time() - t0:.0f}s", flush=True)
    except Exception as e:  # keep serving the previous screen
        STATE["last_error"] = f"{type(e).__name__}: {e}"
        traceback.print_exc()
    finally:
        STATE["last_duration_s"] = round(time.time() - t0, 1)
        STATE["refreshing"] = False


def scheduler(interval_min: int, fetch_on_start: bool) -> None:
    refresh(fetch=fetch_on_start)
    while True:
        wait = interval_min * 60 if pipeline.market_open() else 3600
        STATE["next_refresh"] = (datetime.now(pipeline.IST) + timedelta(seconds=wait)).isoformat(timespec="seconds")
        WAKE.wait(wait)
        WAKE.clear()
        refresh(fetch=True)


class Handler(SimpleHTTPRequestHandler):
    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/status"):
            return self._json({**STATE, "market_open": pipeline.market_open(),
                               "server_time": datetime.now(pipeline.IST).isoformat(timespec="seconds")})
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith("/api/refresh"):
            if STATE["refreshing"]:
                return self._json({"started": False, "reason": "already refreshing"}, 409)
            WAKE.set()
            return self._json({"started": True})
        self.send_error(404)

    def end_headers(self):
        if self.path.startswith("/data/"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):  # quiet: only errors
        if args and str(args[1]).startswith(("4", "5")) and not str(args[1]).startswith("404"):
            super().log_message(fmt, *args)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--interval", type=int, default=15, help="minutes between refreshes during market hours")
    ap.add_argument("--no-fetch-on-start", action="store_true", help="rank cached prices at startup instead of downloading")
    args = ap.parse_args()
    STATE["interval_min"] = args.interval

    threading.Thread(target=scheduler, args=(args.interval, not args.no_fetch_on_start), daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), partial(Handler, directory=str(ROOT / "app")))
    print(f"Serving on http://localhost:{args.port}  (refresh every {args.interval} min during market hours)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
