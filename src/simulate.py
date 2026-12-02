"""Amazon бүтээгдэхүүнд симуляциар review bomb нэмж, шошготой жишиг (benchmark) өгөгдөл бэлтгэнэ.

Арга:
  - Хангалттай түүхтэй (>= MIN_REVIEWS үнэлгээ, >= 365 хоног) бүтээгдэхүүнээс N_BOMBS-ийг санамсаргүй сонгоно.
  - Бүтээгдэхүүн бүрд санамсаргүй эхлэх өдөр (өмнө нь >= 90 хоногийн түүхтэй), үргэлжлэх хугацаа D ∈ [3, 10] хоног,
    эрчим k ∈ [3, 10] сонгоно. Довтолгооны өдөр бүр max(5, k × суурь өдрийн дундаж) хуурамч үнэлгээ нэмнэ.
  - Хуурамч үнэлгээ: 1 одтой, тухайн ангиллын бодит 1 одтой богино (< 150 тэмдэгт) текстээс санамсаргүй авна,
    шинэ хэрэглэгч (давтагдахгүй author_hash), verified_purchase=False, helpful_vote=0.
  - Довтолгооны эрчим эхний өдөр хамгийн өндөр, дараа нь буурна (Steam-ийн бодит хэлбэртэй ойролцоо).

Оролт:  data/processed/amazon_reviews.parquet
Гаралт: data/processed/amazon_simulated.parquet     (үнэлгээ бүр, is_injected шошготой)
        data/processed/amazon_daily_features.parquet (бүтээгдэхүүн × өдөр, is_bomb_day шошготой)
        data/labels/amazon_sim_bombs.csv              (симуляцийн довтолгоо бүрийн параметр)
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
LABELS = ROOT / "data" / "labels"

SEED = 2026
N_BOMBS = 40
MIN_REVIEWS = 1000
DUR = (3, 10)
INTENSITY = (3, 10)
BASE_WIN, BASE_GAP = 30, 7   # features.py-тай ижил суурь


def daily_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.assign(neg=df["rating"] <= 2, short=df["review_len"] < 50)
    g = df.groupby(["parent_asin", "date"])
    d = pd.DataFrame({
        "n_reviews": g.size(),
        "neg_share": g["neg"].mean(),
        "mean_rating": g["rating"].mean(),
        "len_med": g["review_len"].median(),
        "short_text_share": g["short"].mean(),
        "verified_share": g["verified_purchase"].mean(),
        "n_injected": g["is_injected"].sum(),
    }).reset_index()
    parts = []
    for asin, x in d.groupby("parent_asin"):
        full = pd.date_range(x["date"].min(), x["date"].max(), freq="D")
        x = x.set_index("date").reindex(full).rename_axis("date").reset_index()
        x["parent_asin"] = asin
        x[["n_reviews", "n_injected"]] = x[["n_reviews", "n_injected"]].fillna(0)
        x["log_n"] = np.log1p(x["n_reviews"])
        for col, src in [("n_reviews", "log_n"), ("neg_share", "neg_share")]:
            prev = x[src].shift(BASE_GAP + 1).rolling(BASE_WIN, min_periods=7)
            med = prev.median()
            mad = prev.apply(lambda w: np.nanmedian(np.abs(w - np.nanmedian(w))), raw=True) * 1.4826
            x[f"z_{col}"] = (x[src] - med) / mad.clip(lower=0.05)
        parts.append(x)
    out = pd.concat(parts, ignore_index=True)
    out["is_bomb_day"] = (out["n_injected"] > 0).astype(int)
    return out


def main() -> None:
    rng = np.random.default_rng(SEED)
    df = pd.read_parquet(PROC / "amazon_reviews.parquet")
    df["date"] = pd.to_datetime(df["date"])
    df["is_injected"] = 0

    stats = df.groupby("parent_asin").agg(n=("date", "size"), first=("date", "min"), last=("date", "max"),
                                          category=("category", "first"))
    stats["span"] = (stats["last"] - stats["first"]).dt.days
    elig = stats[(stats["n"] >= MIN_REVIEWS) & (stats["span"] >= 365)]
    chosen = rng.choice(elig.index.to_numpy(), size=min(N_BOMBS, len(elig)), replace=False)
    print(f"нэр дэвшигч {len(elig)} бүтээгдэхүүнээс {len(chosen)}-д довтолгоо нэмнэ")

    pool = {c: x["review"].tolist() for c, x in
            df[(df["rating"] == 1) & (df["review_len"].between(5, 150))].groupby("category")}

    fakes, bombs = [], []
    for i, asin in enumerate(chosen):
        st = elig.loc[asin]
        x = df[df["parent_asin"] == asin]
        start = st["first"] + pd.Timedelta(days=int(rng.integers(90, st["span"] - DUR[1])))
        dur = int(rng.integers(DUR[0], DUR[1] + 1))
        k = float(rng.uniform(*INTENSITY))
        hist = x[(x["date"] < start) & (x["date"] >= start - pd.Timedelta(days=60))]
        base = max(len(hist) / 60, 0.5)
        n_total = 0
        for day in range(dur):
            n = int(max(5, round(k * base * np.exp(-day / max(dur / 2, 1)))))  # эхэндээ өндөр, дараа нь буурна
            texts = rng.choice(pool[st["category"]], size=n)
            ts = (start + pd.Timedelta(days=day)).value // 10**6 + rng.integers(0, 86_400_000, size=n)
            for j in range(n):
                fakes.append({
                    "category": st["category"], "parent_asin": asin,
                    "author_hash": hashlib.sha256(f"sim:{i}:{day}:{j}".encode()).hexdigest()[:16],
                    "rating": 1.0, "title": "", "review": texts[j], "review_len": len(texts[j]),
                    "helpful_vote": 0, "verified_purchase": False, "timestamp_ms": int(ts[j]), "is_injected": 1,
                })
            n_total += n
        bombs.append({"parent_asin": asin, "category": st["category"], "start": start.date(),
                      "end": (start + pd.Timedelta(days=dur - 1)).date(), "duration_days": dur,
                      "intensity_k": round(k, 2), "baseline_per_day": round(base, 2), "n_injected": n_total})

    fk = pd.DataFrame(fakes)
    fk["created"] = pd.to_datetime(fk["timestamp_ms"], unit="ms", utc=True)
    fk["date"] = fk["created"].dt.tz_localize(None).dt.normalize()
    sim = pd.concat([df, fk], ignore_index=True)
    sim.to_parquet(PROC / "amazon_simulated.parquet", index=False)

    b = pd.DataFrame(bombs)
    b.to_csv(LABELS / "amazon_sim_bombs.csv", index=False)

    d = daily_features(sim)
    d.to_parquet(PROC / "amazon_daily_features.parquet", index=False)
    print(f"нэмсэн хуурамч үнэлгээ {len(fk):,}; бүтээгдэхүүн×өдөр {len(d):,}, довтолгооны өдөр {int(d['is_bomb_day'].sum())}")
    print(b.describe().round(2).to_string())


if __name__ == "__main__":
    main()
