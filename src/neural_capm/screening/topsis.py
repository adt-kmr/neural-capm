"""
TOPSIS (Technique for Order of Preference by Similarity to Ideal Solution).

Each company is a point in criteria space. TOPSIS scores it by how close
it is to the ideal company (best value on every criterion) relative to the
anti-ideal one (worst on every criterion):

    closeness_i = D-_i / (D+_i + D-_i),   in [0, 1], higher is better

Implementation choices, all aimed at fair ranking of real financial data:

1. Winsorization (default 5th-95th percentile) per criterion, so a single
   P/E of 900 does not compress everyone else into a narrow band.
2. Min-max normalization after winsorization (option: classic vector
   normalization). Min-max gives every criterion the same 0-1 span, so
   the stated weights are the weights actually applied. With vector
   normalization, criteria with a large mean relative to their spread
   are silently down-weighted.
3. Cost criteria are flipped so 1 is always best: ideal = 1, anti-ideal = 0.
4. Missing or not-applicable values are excluded per company, and that
   company's weights are renormalized over the criteria it has. A bank is
   therefore not penalised for having no EBITDA margin. `coverage` reports
   the share of total weight that was available.
"""

import numpy as np
import pandas as pd


def winsorize(X: pd.DataFrame, lower: float = 0.05, upper: float = 0.95) -> pd.DataFrame:
    lo = X.quantile(lower)
    hi = X.quantile(upper)
    return X.clip(lower=lo, upper=hi, axis=1)


def normalize(X: pd.DataFrame, benefit: pd.Series, method: str = "minmax") -> pd.DataFrame:
    """Returns R with values in [0, 1] (minmax) where 1 is best for every criterion."""
    if method == "minmax":
        mn, mx = X.min(), X.max()
        span = (mx - mn).replace(0, np.nan)      # constant column carries no information
        R = (X - mn) / span
        R.loc[:, ~benefit] = 1 - R.loc[:, ~benefit]
        return R
    if method == "vector":
        norm = np.sqrt((X ** 2).sum()).replace(0, np.nan)
        R = X / norm
        # rescale to [0, 1] between column min and max so ideal = 1, anti-ideal = 0
        mn, mx = R.min(), R.max()
        R = (R - mn) / (mx - mn).replace(0, np.nan)
        R.loc[:, ~benefit] = 1 - R.loc[:, ~benefit]
        return R
    raise ValueError(f"unknown normalization {method!r}")


def topsis(
    X: pd.DataFrame,
    weights: pd.Series,
    benefit: pd.Series,
    winsor: tuple[float, float] | None = (0.05, 0.95),
    method: str = "minmax",
    applicable: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """
    X: companies x criteria (NaN allowed). weights: per criterion (any scale).
    benefit: True if higher is better. applicable: optional bool mask of the
    criteria that apply to each company (e.g. no EBITDA margin for banks).
    Returns a DataFrame indexed like X with closeness, d_pos, d_neg, coverage,
    rank, per-criterion contributions ("c_": weight share x normalized score)
    and normalized scores ("r_").

    coverage = weight of criteria with data / weight of criteria that apply.
    A criterion missing for every company (no data source) does not count.
    """
    cols = list(X.columns)
    w = weights.reindex(cols).fillna(0.0).astype(float)
    b = benefit.reindex(cols).fillna(True).astype(bool)
    Xw = winsorize(X, *winsor) if winsor else X
    R = normalize(Xw, b, method)

    has_source = X.notna().any(axis=0)
    if applicable is not None:
        app = applicable.reindex(index=X.index, columns=cols).fillna(False).astype(bool)
        # not applicable (e.g. EBITDA margin for a bank): neutral mid score, so the
        # company is neither rewarded nor penalised and its weight is not shifted
        # onto the criteria it does have
        neutral = (~app) & has_source & R.columns.isin(R.columns[R.notna().any()])
        R = R.mask(neutral, 0.5)
    else:
        app = pd.DataFrame(True, index=X.index, columns=cols)

    avail = R.notna() & (w > 0)
    W = avail.mul(w, axis=1)                     # weight where data exists, else 0
    wsum = W.sum(axis=1)
    Wn = W.div(wsum.replace(0, np.nan), axis=0)  # renormalized per company

    Rf = R.fillna(0.0)
    d_pos = np.sqrt(((Wn * (1 - Rf)) ** 2).where(avail, 0.0).sum(axis=1))
    d_neg = np.sqrt(((Wn * Rf) ** 2).where(avail, 0.0).sum(axis=1))
    closeness = d_neg / (d_pos + d_neg).replace(0, np.nan)

    app_src = app & has_source                   # criteria with no data source at all do not count
    app_w = app_src.mul(w, axis=1).sum(axis=1)
    have_w = (avail & app_src).mul(w, axis=1).sum(axis=1)
    out = pd.DataFrame({
        "closeness": closeness,
        "d_pos": d_pos,
        "d_neg": d_neg,
        "coverage": (have_w / app_w.replace(0, np.nan)).clip(upper=1.0),
    })
    out["rank"] = out["closeness"].rank(ascending=False, method="min")
    contrib = (Wn * Rf).where(avail)
    for c in cols:
        out[f"c_{c}"] = contrib[c]
        out[f"r_{c}"] = R[c]
    return out


def entropy_weights(X: pd.DataFrame, benefit: pd.Series, winsor: tuple[float, float] | None = (0.05, 0.95)) -> pd.Series:
    """
    Objective (data-driven) weights by the entropy method: criteria whose
    values differ more across companies carry more information and get
    more weight. Useful as a cross-check on judgement-based weights.
    """
    Xw = winsorize(X, *winsor) if winsor else X
    R = normalize(Xw, benefit.reindex(X.columns).fillna(True).astype(bool), "minmax") + 1e-9
    out = {}
    for c in R.columns:
        col = R[c].dropna()
        n = len(col)
        if n < 2 or col.max() - col.min() < 1e-12:
            out[c] = 0.0
            continue
        p = col / col.sum()
        e = -(p * np.log(p)).sum() / np.log(n)
        out[c] = max(0.0, 1 - e)
    s = pd.Series(out)
    return s / s.sum() if s.sum() > 0 else s
