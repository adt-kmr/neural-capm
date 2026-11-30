"""
Builds app/data/mvp/screen.json: NIFTY 500 ranked by TOPSIS for each risk
profile, with buy/hold/sell actions and timing.

    python scripts/fetch_fundamentals.py   # weekly
    python scripts/build_mvp.py            # fetch prices and rank (add --no-fetch to reuse cached prices)

For automatic refresh during market hours use scripts/serve.py instead.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from neural_capm.data.universe import INDEX_TICKER, load_nifty500  # noqa: E402
from neural_capm.screening import pipeline  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true", help="reuse cached prices")
    args = ap.parse_args()
    if not args.no_fetch:
        print("fetching prices ...", flush=True)
        pipeline.fetch_prices(load_nifty500()["ticker"].tolist() + [INDEX_TICKER])
    print("ranking ...", flush=True)
    out = pipeline.build()
    for k, p in out["profiles"].items():
        print(f"  {p['label']:<12} scored {p['scored']}, within risk capacity {p['eligible']}, top: {', '.join(p['top'])}")
    print(f"built in {out['build_seconds']}s -> app/data/mvp/screen.json")


if __name__ == "__main__":
    main()
