"""Regression and inference routines shared by every notebook.

Each reference formula (CP3, CP9, CP12) is implemented literally so notebook 02 can prove it equals the modern route.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from .config import SEED


# ----------------------------------------------------------------------------- reference SQL formulas
def sql_ols(x, y) -> dict:
    """CP3 / CP5: slope, intercept and R² from sufficient statistics (n, Sx, Sy, Sxx, Sxy, Syy)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    n, Sx, Sy, Sxx, Sxy, Syy = len(x), x.sum(), y.sum(), (x * x).sum(), (x * y).sum(), (y * y).sum()
    b1 = (n * Sxy - Sx * Sy) / (n * Sxx - Sx * Sx)
    b0 = (Sy - Sx * b1) / n
    r2 = (n * Sxy - Sx * Sy) ** 2 / ((n * Sxx - Sx * Sx) * (n * Syy - Sy * Sy))
    return dict(n=n, slope=b1, intercept=b0, r2=r2)


def sql_wls(x, y, w) -> dict:
    """CP9: the same formulas with every sum weighted by the group size."""
    x, y, w = (np.asarray(v, float) for v in (x, y, w))
    n, Sx, Sy = w.sum(), (w * x).sum(), (w * y).sum()
    Sxx, Sxy, Syy = (w * x * x).sum(), (w * x * y).sum(), (w * y * y).sum()
    b1 = (n * Sxy - Sx * Sy) / (n * Sxx - Sx * Sx)
    return dict(n=n, slope=b1, intercept=(Sy - Sx * b1) / n,
                r2=(n * Sxy - Sx * Sy) ** 2 / ((n * Sxx - Sx * Sx) * (n * Syy - Sy * Sy)))


def sql_two_predictors(x1, x2, y) -> dict:
    """CP12: two-variable regression by explicit 3x3 matrix algebra (cofactors / determinant), as in the SQL listing."""
    x1, x2, y = (np.asarray(v, float) for v in (x1, x2, y))
    n = len(y)
    Sx1, Sx2, Sy = x1.sum(), x2.sum(), y.sum()
    Sx1x1, Sx1x2, Sx2x2 = (x1 * x1).sum(), (x1 * x2).sum(), (x2 * x2).sum()
    Sx1y, Sx2y, Syy = (x1 * y).sum(), (x2 * y).sum(), (y * y).sum()
    det = n * (Sx1x1 * Sx2x2 - Sx1x2 * Sx1x2) - Sx1 * (Sx1 * Sx2x2 - Sx1x2 * Sx2) + Sx2 * (Sx1 * Sx1x2 - Sx1x1 * Sx2)
    a11, a12, a13 = Sx1x1 * Sx2x2 - Sx1x2 * Sx1x2, Sx2 * Sx1x2 - Sx1 * Sx2x2, Sx1 * Sx1x2 - Sx2 * Sx1x1
    a21, a22, a23 = Sx1x2 * Sx2 - Sx1 * Sx2x2, n * Sx2x2 - Sx2 * Sx2, Sx2 * Sx1 - n * Sx1x2
    a31, a32, a33 = Sx1 * Sx1x2 - Sx1x1 * Sx2, Sx1 * Sx2 - n * Sx1x2, n * Sx1x1 - Sx1 * Sx1
    b0 = (a11 * Sy + a12 * Sx1y + a13 * Sx2y) / det
    b1 = (a21 * Sy + a22 * Sx1y + a23 * Sx2y) / det
    b2 = (a31 * Sy + a32 * Sx1y + a33 * Sx2y) / det
    sse = (Syy - 2 * (b1 * Sx1y + b2 * Sx2y + b0 * Sy) + b1 * b1 * Sx1x1 + b2 * b2 * Sx2x2 + b0 * b0 * n
           + 2 * (b1 * b2 * Sx1x2 + b1 * b0 * Sx1 + b2 * b0 * Sx2))
    return dict(n=n, b0=b0, b1=b1, b2=b2, r2=1 - sse / (Syy - Sy * Sy / n))


# ----------------------------------------------------------------------------- modern routes
def ols(df: pd.DataFrame, y: str, xs: list[str], weights=None, hac_lags: int | None = None, robust: bool = False):
    X = sm.add_constant(df[xs].astype(float), has_constant="add")
    yy = df[y].astype(float)
    model = sm.WLS(yy, X, weights=weights) if weights is not None else sm.OLS(yy, X)
    if hac_lags is not None:
        return model.fit(cov_type="HAC", cov_kwds={"maxlags": hac_lags})
    return model.fit(cov_type="HC3") if robust else model.fit()


def slope_summary(res, name: str) -> dict:
    ci = res.conf_int().loc[name]
    return dict(estimate=res.params[name], se=res.bse[name], ci_low=ci[0], ci_high=ci[1], p_value=res.pvalues[name],
                r2=res.rsquared, n=int(res.nobs))


def standardized_coefficients(df: pd.DataFrame, y: str, xs: list[str]) -> pd.DataFrame:
    """Beta coefficients: regression on z-scored predictors and outcome, with 95% CIs."""
    z = df[[y] + xs].astype(float)
    z = (z - z.mean()) / z.std(ddof=0)
    res = ols(z, y, xs)
    ci = res.conf_int()
    return pd.DataFrame({"predictor": xs, "beta": res.params[xs].values, "ci_low": ci.loc[xs, 0].values,
                         "ci_high": ci.loc[xs, 1].values, "p_value": res.pvalues[xs].values})


def vif(df: pd.DataFrame, xs: list[str]) -> pd.Series:
    from statsmodels.stats.outliers_influence import variance_inflation_factor
    X = sm.add_constant(df[xs].astype(float))
    return pd.Series([variance_inflation_factor(X.values, i + 1) for i in range(len(xs))], index=xs, name="VIF")


def kfold_r2(df: pd.DataFrame, y: str, xs: list[str], k: int = 5, weights: str | None = None, seed: int = SEED) -> float:
    """Out-of-fold R² (pooled predictions vs actuals) for an OLS/WLS model."""
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(df))
    folds = np.array_split(idx, k)
    pred = np.empty(len(df))
    for f in folds:
        train = np.setdiff1d(idx, f)
        tr = df.iloc[train]
        res = ols(tr, y, xs, weights=None if weights is None else tr[weights])
        X = sm.add_constant(df.iloc[f][xs].astype(float), has_constant="add")
        pred[f] = res.predict(X)
    yy = df[y].to_numpy(float)
    return 1 - ((yy - pred) ** 2).sum() / ((yy - yy.mean()) ** 2).sum()


def wilson(successes, n, z: float = 1.959963984540054):
    successes, n = np.asarray(successes, float), np.asarray(n, float)
    p = successes / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def beta_binomial_eb(successes, n):
    """Empirical-Bayes shrinkage of group rates towards the pooled rate (method-of-moments beta prior)."""
    successes, n = np.asarray(successes, float), np.asarray(n, float)
    p = successes / n
    m = successes.sum() / n.sum()
    var = np.average((p - m) ** 2, weights=n)   # n-weighted spread of the group rates
    within = m * (1 - m) * len(n) / n.sum()     # its expected binomial part under n-weights: sum(n * pq/n) / sum(n)
    between = max(var - within, 1e-12)
    kappa = max(m * (1 - m) / between - 1, 1e-6)
    a, b = m * kappa, (1 - m) * kappa
    return (successes + a) / (n + a + b), dict(prior_mean=m, prior_strength=kappa)


def lowess(x, y, frac: float = 0.3):
    from statsmodels.nonparametric.smoothers_lowess import lowess as _lw
    out = _lw(np.asarray(y, float), np.asarray(x, float), frac=frac, return_sorted=True)
    return out[:, 0], out[:, 1]


def moving_average_by_x(x, y, window: int = 50):
    """CP2/CP3 moving average done correctly: sort by X before averaging."""
    order = np.argsort(np.asarray(x, float), kind="mergesort")
    xs, ys = np.asarray(x, float)[order], np.asarray(y, float)[order]
    k = np.ones(window) / window
    return np.convolve(xs, k, "valid"), np.convolve(ys, k, "valid")


def ntile_desc(score: np.ndarray, k: int = 10) -> np.ndarray:
    """SQL NTILE(k) OVER (ORDER BY score DESC): first (n mod k) tiles get one extra row."""
    n = len(score)
    order = np.argsort(-np.asarray(score, float), kind="mergesort")
    q, r = divmod(n, k)
    sizes = [q + 1 if i < r else q for i in range(k)]
    tiles = np.repeat(np.arange(1, k + 1), sizes)
    out = np.empty(n, dtype=int)
    out[order] = tiles
    return out


def morans_i(values, lat, lon, k: int = 8, permutations: int = 499, seed: int = SEED) -> dict:
    """Moran's I with row-standardised k-nearest-neighbour weights (haversine) and a permutation p-value."""
    from sklearn.neighbors import BallTree
    v = np.asarray(values, float)
    coords = np.radians(np.column_stack([lat, lon]))
    tree = BallTree(coords, metric="haversine")
    _, nn = tree.query(coords, k=k + 1)
    nn = nn[:, 1:]
    z = v - v.mean()
    denom = (z * z).sum()

    def stat(zz):
        # row-standardised weights: S0 = n, so I = sum(z_i * mean(z_neighbours)) / sum(z_i^2)
        return (zz * zz[nn].mean(axis=1)).sum() / (zz * zz).sum()

    obs = stat(z)
    rng = np.random.default_rng(seed)
    perm = np.array([stat(rng.permutation(z)) for _ in range(permutations)])
    p = (1 + (perm >= obs).sum()) / (permutations + 1)
    return dict(I=obs, expected=-1 / (len(v) - 1), p_value=p, k=k, permutations=permutations, perm_mean=perm.mean(),
                perm_sd=perm.std())


def weighted_auc(score, positives, negatives) -> float:
    """AUC from grouped data: each cell has a score and counts of positives / negatives (ties count half)."""
    d = pd.DataFrame({"s": score, "p": positives, "n": negatives}).groupby("s", as_index=False).sum().sort_values("s")
    neg_below = d["n"].cumsum() - d["n"]
    num = (d["p"] * (neg_below + 0.5 * d["n"])).sum()
    return float(num / (d["p"].sum() * d["n"].sum()))


def kaplan_meier(tenure, event, counts) -> pd.DataFrame:
    """Kaplan-Meier survival from aggregated (tenure, event, count) rows."""
    d = pd.DataFrame({"t": tenure, "e": event, "c": counts})
    deaths = d[d["e"] == 1].groupby("t")["c"].sum()
    removed = d.groupby("t")["c"].sum()
    times = removed.index.sort_values()
    at_risk = removed.sort_index()[::-1].cumsum()[::-1]
    s, rows = 1.0, []
    for t in times:
        dth = deaths.get(t, 0)
        n = at_risk[t]
        if dth:
            s *= 1 - dth / n
        rows.append((t, n, dth, s))
    return pd.DataFrame(rows, columns=["tenure", "at_risk", "stops", "survival"])


def bootstrap_wls_slope(x, stops, n, reps: int = 2000, seed: int = SEED) -> np.ndarray:
    """Parametric bootstrap of the CP9 weighted slope: redraw each group's stops ~ Binomial(n, p)."""
    rng = np.random.default_rng(seed)
    x, stops, n = (np.asarray(v, float) for v in (x, stops, n))
    p = stops / n
    out = np.empty(reps)
    for i in range(reps):
        s = rng.binomial(n.astype(int), p)
        out[i] = sql_wls(x, s / n, n)["slope"]
    return out


def verdict(supported: bool, partly: bool = False) -> str:
    return "Supported" if supported else ("Partly supported" if partly else "Rejected")
