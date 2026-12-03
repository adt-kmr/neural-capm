"""
Risk profiles: how much weight each factor group gets, how beta is
treated, and which companies are outside a profile's risk capacity.

Fundamentals carry 86-90% of the weight in every profile; technical
factors are a minority input and mainly drive the timing ("when").
"""

from dataclasses import dataclass, field

from neural_capm.screening.factors import FACTORS, VAL, PROF, GROW, QTR, BAL, CASH, SHR, OWN, TECH, RISK


@dataclass(frozen=True)
class RiskProfile:
    key: str
    label: str
    description: str
    group_weights: dict[str, float]
    beta_mode: str                   # "low" (lower is better), "target" (closest to 1), "high"
    max_beta: float | None
    max_volatility: float | None     # annualized, e.g. 0.30
    max_debt_to_equity: float | None  # non-lenders only
    min_market_cap: float | None     # INR
    require_profit: bool = True
    notes: list[str] = field(default_factory=list)


def _norm(w: dict[str, float]) -> dict[str, float]:
    t = sum(w.values())
    return {k: v / t for k, v in w.items()}


# Group weights are written as raw shares and scaled to sum to 1. "Recent
# quarters" and market cap (in Risk, beside beta) were added later; the
# other groups keep their original proportions.
PROFILES: dict[str, RiskProfile] = {
    "conservative": RiskProfile(
        "conservative", "Conservative",
        "Capital preservation first: strong balance sheets, steady cash, dividends, lower market sensitivity.",
        _norm({VAL: 0.20, PROF: 0.20, GROW: 0.10, QTR: 0.06, BAL: 0.18, CASH: 0.14, SHR: 0.06, OWN: 0.06, TECH: 0.02, RISK: 0.08}),
        beta_mode="low", max_beta=1.0, max_volatility=0.30, max_debt_to_equity=1.0, min_market_cap=2e11,
    ),
    "moderate": RiskProfile(
        "moderate", "Moderate",
        "Balanced quality and growth at a fair price, with market-like risk.",
        _norm({VAL: 0.20, PROF: 0.22, GROW: 0.18, QTR: 0.10, BAL: 0.12, CASH: 0.12, SHR: 0.03, OWN: 0.05, TECH: 0.05, RISK: 0.05}),
        beta_mode="target", max_beta=1.3, max_volatility=0.40, max_debt_to_equity=2.0, min_market_cap=5e10,
    ),
    "aggressive": RiskProfile(
        "aggressive", "Aggressive",
        "Growth and momentum first; accepts higher volatility and market sensitivity for higher expected return.",
        _norm({VAL: 0.15, PROF: 0.20, GROW: 0.28, QTR: 0.12, BAL: 0.08, CASH: 0.09, SHR: 0.00, OWN: 0.05, TECH: 0.12, RISK: 0.04}),
        beta_mode="high", max_beta=None, max_volatility=None, max_debt_to_equity=None, min_market_cap=None,
    ),
}


def factor_weights(profile: RiskProfile) -> dict[str, float]:
    """Splits each group's weight equally across the factors in that group."""
    groups: dict[str, list[str]] = {}
    for f in FACTORS:
        groups.setdefault(f.group, []).append(f.key)
    return {k: profile.group_weights.get(g, 0.0) / len(keys) for g, keys in groups.items() for k in keys}


def beta_criterion(beta: float, mode: str) -> tuple[float, bool]:
    """Returns (criterion value, benefit flag) for beta under a profile."""
    if beta != beta:  # NaN
        return beta, True
    if mode == "low":
        return beta, False
    if mode == "target":
        return -abs(beta - 1.0), True
    if mode == "high":
        return beta, True
    raise ValueError(mode)


def risk_check(profile: RiskProfile, row: dict) -> list[str]:
    """Reasons a company is outside the profile's risk capacity (empty list = eligible)."""
    out = []
    beta, vol = row.get("beta"), row.get("volatility")
    if profile.max_beta is not None and beta is not None and beta == beta and beta > profile.max_beta:
        out.append(f"Beta {beta:.2f} above {profile.max_beta:.1f}")
    if profile.max_volatility is not None and vol is not None and vol == vol and vol > profile.max_volatility:
        out.append(f"Volatility {vol:.0%} above {profile.max_volatility:.0%}")
    de = row.get("debt_to_equity")
    if profile.max_debt_to_equity is not None and not row.get("lender") and de is not None and de == de and de > profile.max_debt_to_equity:
        out.append(f"Debt to equity {de:.2f} above {profile.max_debt_to_equity:.1f}")
    mc = row.get("market_cap")
    if profile.min_market_cap is not None and mc is not None and mc == mc and mc < profile.min_market_cap:
        out.append(f"Market cap below INR {profile.min_market_cap / 1e7:,.0f} Cr")
    if profile.require_profit and row.get("net_income") is not None and row["net_income"] == row["net_income"] and row["net_income"] <= 0:
        out.append("Loss-making in the latest year")
    return out
