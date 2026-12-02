"""Гар шошготой тоглоомын өдрийн үнэлгээний тоо, сөрөг хувийг (бүтэн үнэлгээ татахгүйгээр) авна.

GetAppReviews-ийн query_summary нь date_range-д тохирох total_positive/total_negative-ийг өгдөг тул
өдөрт 1 хүсэлтээр n_reviews ба neg_share гарна. Valve тэмдэглээгүй довтолгоог (data/labels/manual_labels.csv)
z-score / Isolation Forest-оор шалгахад ашиглана.

Гаралт: data/processed/manual_daily_counts.parquet
Ажиллуулах: python src/fetch_daily_counts.py --pad 60
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from steam_api import get_reviews

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "data" / "labels"
PROC = ROOT / "data" / "processed"
BASE_WIN, BASE_GAP = 30, 7  # features.py-тай ижил


def day_counts(appid: int, d: datetime) -> tuple[int, int]:
    s = int(d.timestamp())
    q = get_reviews(appid, include_offtopic=True, start=s, end=s + 86399, num_per_page=1).get("query_summary", {})
    return int(q.get("total_reviews", 0)), int(q.get("total_negative", 0))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pad", type=int, default=60)
    args = ap.parse_args()
    labels = pd.read_csv(LABELS / "manual_labels.csv", parse_dates=["start", "end"])
    rows = []
    for lab in labels.itertuples():
        d0 = lab.start.to_pydatetime().replace(tzinfo=timezone.utc) - timedelta(days=args.pad)
        d1 = lab.end.to_pydatetime().replace(tzinfo=timezone.utc) + timedelta(days=args.pad)
        print(f"[{lab.name}] {d0.date()} .. {d1.date()}")
        d = d0
        while d <= d1:
            n, neg = day_counts(lab.appid, d)
            rows.append({"appid": lab.appid, "date": pd.Timestamp(d.date()), "n_reviews": n,
                         "neg_share": neg / n if n else np.nan,
                         "is_bomb_day": int(lab.start <= pd.Timestamp(d.date()) <= lab.end)})
            d += timedelta(days=1)
    df = pd.DataFrame(rows)
    parts = []
    for _, x in df.groupby("appid"):
        x = x.sort_values("date").copy()
        x["log_n"] = np.log1p(x["n_reviews"])
        for col, src in [("n_reviews", "log_n"), ("neg_share", "neg_share")]:
            prev = x[src].shift(BASE_GAP + 1).rolling(BASE_WIN, min_periods=7)
            mad = prev.apply(lambda w: np.nanmedian(np.abs(w - np.nanmedian(w))), raw=True) * 1.4826
            x[f"z_{col}"] = (x[src] - prev.median()) / mad.clip(lower=0.05)
        parts.append(x)
    out = pd.concat(parts, ignore_index=True)
    out.to_parquet(PROC / "manual_daily_counts.parquet", index=False)
    print(f"{len(out)} өдөр, довтолгооны өдөр {int(out['is_bomb_day'].sum())} -> {PROC / 'manual_daily_counts.parquet'}")


if __name__ == "__main__":
    main()
