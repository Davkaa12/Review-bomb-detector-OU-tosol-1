"""Baseline илрүүлэгчид (z-score, Isolation Forest) ба H1-ийн шалгалт.

Оролт:  data/processed/daily_features.parquet
Гаралт: reports/baseline_metrics.csv, reports/h1_mannwhitney.csv, reports/episode_start_error.csv

H1: Довтолгооны өдрүүдэд үнэлгээний тоо ба сөрөг хувь өмнөх 30 хоногоос мэдэгдэхүйц өндөр
    (Mann–Whitney U, p < 0.05), Isolation Forest нь довтолгооны өдрийн >= 70%-ийг илрүүлнэ.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu
from sklearn.ensemble import IsolationForest
from sklearn.metrics import f1_score, precision_score, recall_score

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"

Z_N, Z_NEG = 3.0, 2.0          # z-score дүрмийн босго
IF_FEATURES = ["z_n_reviews", "z_neg_share"]
IF_CONTAMINATION = 0.10        # хүлээгдэж буй аномалийн хувь (таамаг)


def episodes(d: pd.DataFrame, gap: int = 14) -> pd.DataFrame:
    rows = []
    for appid, x in d[d["is_bomb_day"] == 1].groupby("appid"):
        days = sorted(x["date"])
        s = p = days[0]
        for day in days[1:] + [None]:
            if day is None or (day - p).days > gap:
                rows.append({"appid": appid, "start": s, "end": p})
                if day is not None:
                    s = day
            if day is not None:
                p = day
    return pd.DataFrame(rows)


def h1_test(d: pd.DataFrame, eps: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for e in eps.itertuples():
        x = d[d["appid"] == e.appid]
        bomb = x[(x["date"] >= e.start) & (x["date"] <= e.end) & (x["is_bomb_day"] == 1)]
        prev = x[(x["date"] < e.start) & (x["date"] >= e.start - pd.Timedelta(days=30))]
        for col in ["n_reviews", "neg_share"]:
            a, b = bomb[col].dropna(), prev[col].dropna()
            if len(a) < 2 or len(b) < 5:
                continue
            u, p = mannwhitneyu(a, b, alternative="greater")
            rows.append({"appid": e.appid, "episode_start": e.start.date(), "feature": col,
                         "bomb_median": round(a.median(), 3), "prev30_median": round(b.median(), 3),
                         "U": u, "p_value": p, "significant": p < 0.05})
    return pd.DataFrame(rows)


def start_error(d: pd.DataFrame, eps: pd.DataFrame, col: str) -> pd.DataFrame:
    rows = []
    for e in eps.itertuples():
        x = d[(d["appid"] == e.appid) & (d["date"] >= e.start - pd.Timedelta(days=7)) & (d["date"] <= e.end)]
        hit = x[x[col] == 1]
        err = (hit["date"].min() - e.start).days if not hit.empty else np.nan
        rows.append({"appid": e.appid, "episode_start": e.start.date(), "method": col, "start_error_days": err})
    return pd.DataFrame(rows)


DATASETS = {
    # нэр: (өдрийн онцлогийн файл, бүлгийн багана, гаралтын дагавар, IF contamination)
    "steam": ("daily_features.parquet", "appid", "", IF_CONTAMINATION),
    # Amazon-д довтолгооны өдөр нийт өдрийн ~0.06% тул contamination-ийг бага (0.002) авсан
    "amazon": ("amazon_daily_features.parquet", "parent_asin", "_amazon", 0.002),
    # Valve тэмдэглээгүй, гар шошготой довтолгоо (Helldivers 2) — зөвхөн тест
    "manual": ("manual_daily_counts.parquet", "appid", "_manual", IF_CONTAMINATION),
}


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", choices=list(DATASETS), default="steam")
    args = ap.parse_args()
    fname, key, sfx, contamination = DATASETS[args.data]
    d = pd.read_parquet(PROC / fname).rename(columns={key: "appid"})
    d = d.dropna(subset=IF_FEATURES).copy()
    y = d["is_bomb_day"]

    d["pred_z"] = ((d["z_n_reviews"] > Z_N) & (d["z_neg_share"] > Z_NEG)).astype(int)
    iso = IsolationForest(n_estimators=300, contamination=contamination, random_state=0)
    d["pred_if"] = (iso.fit_predict(d[IF_FEATURES]) == -1).astype(int)

    metrics = []
    for col, name in [("pred_z", f"z-score (z_n>{Z_N}, z_neg>{Z_NEG})"),
                      ("pred_if", f"Isolation Forest ({', '.join(IF_FEATURES)})")]:
        metrics.append({"method": name,
                        "precision": precision_score(y, d[col], zero_division=0),
                        "recall": recall_score(y, d[col], zero_division=0),
                        "f1": f1_score(y, d[col], zero_division=0),
                        "n_pred": int(d[col].sum()), "n_true": int(y.sum()), "n_days": len(d)})
    m = pd.DataFrame(metrics).round(3)

    eps = episodes(d)
    h1 = h1_test(d, eps)
    se = pd.concat([start_error(d, eps, "pred_z"), start_error(d, eps, "pred_if")])

    REPORTS.mkdir(exist_ok=True)
    m.to_csv(REPORTS / f"baseline_metrics{sfx}.csv", index=False)
    h1.to_csv(REPORTS / f"h1_mannwhitney{sfx}.csv", index=False)
    se.to_csv(REPORTS / f"episode_start_error{sfx}.csv", index=False)
    d[["appid", "date", "is_bomb_day", "pred_z", "pred_if"]].rename(columns={"appid": key}).to_parquet(
        PROC / f"baseline_predictions{sfx}.parquet", index=False)

    print(m.to_string(index=False))
    print("\nH1 (Mann–Whitney U, alternative=greater):")
    print(h1.to_string(index=False))
    print("\nДовтолгооны эхлэлийн алдаа (өдөр):")
    print(se.to_string(index=False))


if __name__ == "__main__":
    main()
