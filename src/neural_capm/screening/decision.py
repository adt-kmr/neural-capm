"""
Combines the quality checklist ("what to buy") with the multi-timeframe
trend screen ("when to buy") into one verdict per stock.

                      daily long trend up      daily long trend not up
                      + entry trigger   none
    quality passes    BUY               WATCHLIST    WAIT
    quality fails     SPECULATIVE       IGNORE       AVOID (if any SELL or long trend down) else IGNORE

An entry trigger is a BUY state from trend_snapshot on any timeframe: a
fresh, volume-confirmed bullish 5/20 cross while that timeframe's 50/200
trend is up.
"""

TIMEFRAMES = ["1d", "1h", "15m", "5m"]           # highest first
TF_WEIGHTS = {"1d": 4, "1h": 3, "15m": 2, "5m": 1}


def _tf_points(snap: dict) -> int:
    pts = 0
    for key in ("short", "long"):
        trend = snap[key]["trend"]
        pts += 1 if trend == "up" else -1 if trend == "down" else 0
    pts += 2 if snap["signal"] == "BUY" else -2 if snap["signal"] == "SELL" else 0
    return pts


def timing_score(snapshots: dict) -> float | None:
    """
    Weighted trend agreement across timeframes, scaled to [-100, 100].
    +100 = both trends up and a fresh confirmed buy on every timeframe.
    """
    num = den = 0
    for tf, w in TF_WEIGHTS.items():
        if tf in snapshots and snapshots[tf] is not None:
            num += w * _tf_points(snapshots[tf])
            den += w * 4
    return None if den == 0 else round(100 * num / den, 1)


def decide(quality_score: float | None, snapshots: dict, quality_threshold: float = 0.65) -> dict:
    daily = snapshots.get("1d")
    daily_up = bool(daily and daily["long"]["trend"] == "up")
    daily_down = bool(daily and daily["long"]["trend"] == "down")
    triggers = [tf for tf in TIMEFRAMES if snapshots.get(tf) and snapshots[tf]["signal"] == "BUY"]
    sells = [tf for tf in TIMEFRAMES if snapshots.get(tf) and snapshots[tf]["signal"] == "SELL"]
    quality_ok = quality_score is not None and quality_score >= quality_threshold

    if quality_ok:
        if daily_up and triggers:
            verdict, reason = "BUY", f"Quality passes, daily 50/200 trend is up, confirmed entry on {', '.join(triggers)}"
        elif daily_up:
            verdict, reason = "WATCHLIST", "Quality passes and the daily trend is up; wait for a volume-confirmed 5/20 cross"
        else:
            verdict, reason = "WAIT", "Quality passes but the daily 50/200 trend is not up"
    else:
        if daily_up and triggers:
            verdict, reason = "SPECULATIVE", f"Trend entry on {', '.join(triggers)}, but quality is below the threshold"
        elif sells or daily_down:
            verdict, reason = "AVOID", "Quality below threshold and the trend is down"
        else:
            verdict, reason = "IGNORE", "Quality below threshold"

    return {
        "verdict": verdict,
        "reason": reason,
        "quality_ok": quality_ok,
        "daily_trend_up": daily_up,
        "triggers": triggers,
        "sells": sells,
        "timing_score": timing_score(snapshots),
    }
