"""Review bomb илрүүлэгч (z-score v2) — веб апп болон судалгааны скриптүүд хамт хэрэглэнэ.

Өдөр бүрийн (n_reviews, neg_share) цуваанаас:
  суурь = [t - GAP - WIN, t - GAP - 1] өдрүүдийн медиан ба MAD (тэсвэртэй),
  z_n   = (log(1+n) - медиан) / MAD,  z_neg = (neg_share - медиан) / MAD,
  довтолгооны өдөр = z_n > Z_N  ба  z_neg > Z_NEG  ба  n >= MIN_REVIEWS.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

WIN, GAP = 30, 7
Z_N, Z_NEG = 3.0, 2.0


def robust_z(df: pd.DataFrame, win: int = WIN, gap: int = GAP) -> pd.DataFrame:
    """df: date, n_reviews, neg_share (нэг тоглоом, өдрөөр эрэмбэлсэн). z_n_reviews, z_neg_share нэмнэ."""
    x = df.sort_values("date").copy()
    x["log_n"] = np.log1p(x["n_reviews"])
    for col, src in [("n_reviews", "log_n"), ("neg_share", "neg_share")]:
        prev = x[src].shift(gap + 1).rolling(win, min_periods=7)
        mad = prev.apply(lambda w: np.nanmedian(np.abs(w - np.nanmedian(w))), raw=True) * 1.4826
        x[f"z_{col}"] = (x[src] - prev.median()) / mad.clip(lower=0.05)
    return x


def detect(df: pd.DataFrame, z_n: float = Z_N, z_neg: float = Z_NEG, min_reviews: int = 0) -> pd.Series:
    return ((df["z_n_reviews"] > z_n) & (df["z_neg_share"] > z_neg) & (df["n_reviews"] >= min_reviews)).astype(int)


def windows(dates: pd.Series, flags: pd.Series, gap: int = 2) -> pd.DataFrame:
    """Илрүүлсэн өдрүүдийг цонх болгоно (gap-аас бага зайтай өдрүүдийг нийлүүлнэ)."""
    days = sorted(pd.to_datetime(dates[flags == 1]))
    out: list[list] = []
    for d in days:
        if out and (d - out[-1][1]).days <= gap:
            out[-1][1] = d
        else:
            out.append([d, d])
    return pd.DataFrame([{"start": a.date(), "end": b.date(), "days": (b - a).days + 1} for a, b in out])
