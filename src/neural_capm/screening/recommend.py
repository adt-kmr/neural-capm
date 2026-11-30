"""
Turns a TOPSIS rank plus the trend state into an action and its timing.

What: the TOPSIS rank within the risk profile decides whether a stock is
a candidate at all. When: the 50/200-day trend, the golden-cross outlook
and RSI decide the timing.

Not held                                   Held
  Top N and within risk capacity -> BUY      Outside risk capacity        -> SELL
  Top 20% and within capacity    -> WATCH    Bottom 30% of the ranking    -> SELL
  Outside capacity or bottom 30% -> AVOID    Below median and in downtrend -> SELL
  Otherwise                      -> NEUTRAL  Top N and in uptrend          -> ADD
                                             Otherwise                     -> HOLD
"""

TOP_N = 10


def timing(tech: dict) -> dict:
    """When to act, from the 50/200 DMA state, golden-cross outlook and RSI."""
    gc = tech.get("golden") or {}
    rsi = tech.get("rsi")
    sma50 = gc.get("fast_value")
    state = gc.get("state")
    last = gc.get("last_cross") or {}

    if state is None:
        return {"code": "UNKNOWN", "label": "Not enough history", "detail": "Fewer than 200 sessions of prices."}
    if state == "golden":
        fresh = last.get("type") == "golden" and last.get("bars_ago", 999) <= 20
        if rsi is not None and rsi >= 70:
            lvl = f" near INR {sma50:,.0f} (50-day average)" if sma50 else ""
            return {"code": "ON_PULLBACK", "label": "On a pullback",
                    "detail": f"Uptrend, but RSI {rsi:.0f} is overbought. Buy on a dip{lvl} or once RSI falls below 60."}
        detail = "50-day average is above the 200-day average (uptrend)"
        if fresh:
            detail = f"Fresh golden cross {last['bars_ago']} sessions ago; uptrend confirmed"
        if rsi is not None:
            detail += f", RSI {rsi:.0f}."
        return {"code": "NOW", "label": "Now", "detail": detail}

    # death state: below the 200-day trend
    sess, trig, lik = gc.get("sessions_if_flat"), gc.get("trigger_price"), gc.get("likelihood")
    if lik in ("High", "Medium") and sess is not None:
        price = tech.get("price")
        near = trig and price and abs(trig / price - 1) <= 0.15   # a one-day trigger far away is meaningless
        trig_txt = f" A close above INR {trig:,.0f} would cross it at the next session." if near else ""
        return {"code": "ON_GOLDEN_CROSS", "label": f"On golden cross (~{sess} sessions)",
                "detail": f"Golden cross likelihood {lik.lower()}: in about {sess} sessions if the price holds.{trig_txt}"}
    return {"code": "WAIT", "label": "Wait for uptrend",
            "detail": "50-day average is below the 200-day average and no golden cross is near. Wait for the trend to turn."}


def recommend(rank_in_universe: int, universe_size: int, eligible_rank: int | None,
              risk_reasons: list[str], held: bool, tech: dict, top_n: int = TOP_N) -> dict:
    """
    rank_in_universe: TOPSIS rank among all scored companies (1 = best)
    eligible_rank: rank among companies within the profile's risk capacity (None if outside)
    """
    pct = 1 - (rank_in_universe - 1) / max(universe_size, 1)   # 1.0 = best
    eligible = not risk_reasons
    in_top = eligible and eligible_rank is not None and eligible_rank <= top_n
    t = timing(tech)
    uptrend = (tech.get("golden") or {}).get("state") == "golden"

    if not held:
        if in_top:
            action, why = "BUY", f"Rank {eligible_rank} of the companies within your risk capacity"
        elif not eligible:
            action, why = "AVOID", "Outside your risk capacity: " + "; ".join(risk_reasons)
        elif pct >= 0.8:
            action, why = "WATCH", f"Top {100 - pct * 100:.0f}% on fundamentals, just outside the top {top_n}"
        elif pct < 0.3:
            action, why = "AVOID", "Bottom 30% on fundamentals for this profile"
        else:
            action, why = "NEUTRAL", "Mid-ranked on fundamentals"
    else:
        if not eligible:
            action, why = "SELL", "Outside your risk capacity: " + "; ".join(risk_reasons)
        elif pct < 0.3:
            action, why = "SELL", "Bottom 30% on fundamentals for this profile"
        elif pct < 0.5 and not uptrend:
            action, why = "SELL", "Below-median fundamentals and the price is below its 200-day trend"
        elif in_top and uptrend:
            action, why = "ADD", f"Rank {eligible_rank} within your risk capacity and in an uptrend"
        else:
            action, why = "HOLD", f"Fundamentals in the top {100 - pct * 100:.0f}%" + ("" if uptrend else "; price below its 200-day trend, review your stop-loss")

    return {"action": action, "why": why, "timing": t, "percentile": round(pct, 4)}
