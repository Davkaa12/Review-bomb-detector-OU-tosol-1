"""rating_check.py-г Amazon-ы симуляцийн өгөгдөл дээр эцсээс эцэс хүртэл шалгана.

Бүтээгдэхүүн бүрийн үнэлгээг хэрэглэгч оруулсан файл шиг (огноо текстээр, од, текст, хэрэглэгч) болгож
rating_check.run()-д өгнө. Хуурамч (is_injected) үнэлгээ нэмсэн өдрүүд нь бодит шошго.

Хэмжих зүйл:
  * өдрийн түвшний precision / recall / F1 (арга, min_reviews тохиргоо бүрээр);
  * довтолгоо илэрсэн эсэх (40 довтолгооноос хэд нь дор хаяж 1 өдрөөр илэрсэн);
  * довтолгоогүй 160 бүтээгдэхүүнээс хэд нь хуурамч дохио авсан;
  * «бодит» үнэлгээний алдаа: хуурамч үнэлгээгүй жинхэнэ дундаж оноотой харьцуулахад
    анхны оноо ба засварласан оноо хэр зөрүүтэй (1–5 одоор).

Оролт:  data/processed/amazon_simulated.parquet, data/labels/amazon_sim_bombs.csv
Гаралт: reports/rating_check_amazon.csv, reports/rating_check_amazon_items.csv
Ажиллуулах: python src/eval_rating_check.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

import rating_check as rc

ROOT = Path(__file__).resolve().parents[1]
PROC, LABELS, REPORTS = ROOT / "data" / "processed", ROOT / "data" / "labels", ROOT / "reports"
# (нэр, flags()-ийн тохиргоо)
SETTINGS = [
    ("z", dict(method="z", min_reviews=5)),
    ("rf", dict(method="rf", min_reviews=5)),
    ("zrf", dict(method="zrf", min_reviews=5)),
    ("count a=1e-3/1e-2", dict(method="count", min_reviews=0, alpha_pois=1e-3, alpha_binom=1e-2)),
    ("count a=1e-4/1e-3", dict(method="count", min_reviews=0)),
    ("count a=1e-5/1e-4", dict(method="count", min_reviews=0, alpha_pois=1e-5, alpha_binom=1e-4)),
    ("count a=1e-6/1e-5", dict(method="count", min_reviews=0, alpha_pois=1e-6, alpha_binom=1e-5)),
    ("auto", dict(method="auto")),
]


def as_upload(x: pd.DataFrame) -> pd.DataFrame:
    """Хэрэглэгчийн файлтай адил хэлбэр — баганын нэр, огнооны формат нь Amazon-ы экспорттой ижил."""
    return pd.DataFrame({
        "Review Date": pd.to_datetime(x["timestamp_ms"], unit="ms").dt.strftime("%Y-%m-%d %H:%M:%S"),
        "Stars": x["rating"].astype(int),
        "Review Text": x["review"],
        "Customer ID": x["author_hash"],
    })


def main() -> None:
    sim = pd.read_parquet(PROC / "amazon_simulated.parquet")
    bombs = pd.read_csv(LABELS / "amazon_sim_bombs.csv")
    bomb_items = set(bombs["parent_asin"])
    rows, items = [], []
    for asin, x in sim.groupby("parent_asin"):
        up = as_upload(x)
        cols = rc.guess_columns(up)
        assert cols == {"date": "Review Date", "rating": "Stars", "text": "Review Text", "user": "Customer ID"}, cols
        reviews, scale, rep = rc.clean(up, **{f"{k}_col": v for k, v in cols.items()})
        d = rc.daily(reviews)
        truth_days = set(pd.to_datetime(x.loc[x["is_injected"] == 1, "created"]).dt.tz_localize(None).dt.normalize())
        d["truth"] = d["date"].isin(truth_days).astype(int)
        true_mean = 1 + 4 * x.loc[x["is_injected"] == 0, "rating"].sub(1).div(4).mean()
        base = rc.analyze(d)
        for name, kw in SETTINGS:
            a = rc.flags(base.copy(), **kw)
            t = rc.true_rating(reviews, a)
            scored = a["z_n_reviews"].notna()
            rows.append({
                "setting": name, "method": a.attrs["method"], "asin": asin, "has_bomb": asin in bomb_items,
                "tp": int(((a["flag"] == 1) & (a["truth"] == 1) & scored).sum()),
                "fp": int(((a["flag"] == 1) & (a["truth"] == 0) & scored).sum()),
                "fn": int(((a["flag"] == 0) & (a["truth"] == 1) & scored).sum()),
                "err_raw": abs(scale.to_orig(t.raw_mean) - true_mean),
                "err_adj": abs(scale.to_orig(t.adj_mean) - true_mean),
                "removed": t.n_removed,
            })
        items.append({"asin": asin, "has_bomb": asin in bomb_items, "n_in": rep.n_in, "n_clean": rep.n_out,
                      **{f"dropped: {k}": v for k, v in rep.dropped.items()}})

    r = pd.DataFrame(rows)
    out = []
    for name, g in r.groupby("setting", sort=False):
        tp, fp, fn = g["tp"].sum(), g["fp"].sum(), g["fn"].sum()
        p, rec = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
        b, nb = g[g["has_bomb"]], g[~g["has_bomb"]]
        out.append({
            "setting": name, "method": "/".join(sorted(g["method"].unique())), "precision": round(p, 3), "recall": round(rec, 3),
            "f1": round(2 * p * rec / (p + rec) if p + rec else 0, 3),
            "bombs_found": f"{int((b['tp'] > 0).sum())}/{len(b)}",
            "clean_items_with_fp": f"{int((nb['fp'] > 0).sum())}/{len(nb)}",
            "err_raw_bomb": round(b["err_raw"].mean(), 3), "err_adj_bomb": round(b["err_adj"].mean(), 3),
            "err_raw_clean": round(nb["err_raw"].mean(), 3), "err_adj_clean": round(nb["err_adj"].mean(), 3),
        })
    res = pd.DataFrame(out)
    res.to_csv(REPORTS / "rating_check_amazon.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(items).fillna(0).to_csv(REPORTS / "rating_check_amazon_items.csv", index=False, encoding="utf-8-sig")
    pd.set_option("display.width", 200)
    print(res.to_string(index=False))


if __name__ == "__main__":
    main()
