"""Steam үнэлгээг цэвэрлэж, тоглоом × өдрийн онцлогийн хүснэгт гаргана.

Оролт:  data/processed/steam_reviews.parquet, data/labels/daily_<appid>.csv
Гаралт: data/processed/steam_clean.parquet   (цэвэрлэсэн үнэлгээ)
        data/processed/daily_features.parquet (тоглоом × өдөр, шошготой)

Онцлогууд (өдөр бүр):
  n_reviews, neg_share                — тоо, сөрөг үнэлгээний хувь
  playtime_med_h, short_play_share    — тоглосон хугацааны медиан (цаг), < 2 цаг тоглосон хувь
  len_med, short_text_share           — текстийн уртын медиан, < 50 тэмдэгттэй хувь
  new_reviewer_share, author_reviews_med — анхны үнэлгээтэй шүүмжлэгчийн хувь, шүүмжлэгчийн үнэлгээний тоо
  free_share, english_share           — үнэгүй авсан, англи хэлтэй үнэлгээний хувь
  text_sim                            — TF-IDF вектор ба өдрийн центроидын дундаж cosine
  z_n_reviews, z_neg_share            — өмнөх 30 хоногийн түвшнээс хазайлт (z-score)
Шошго: is_bomb_day (Valve off-topic хувь >= 50%)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
LABELS = ROOT / "data" / "labels"
RAW = ROOT / "data" / "raw"

SHORT_PLAY_MIN = 120   # минут
SHORT_TEXT = 50        # тэмдэгт
BASE_WIN = 30          # z-score-ийн суурь цонх (хоног)
BASE_GAP = 7           # суурь цонхны өмнө алгасах хоног (v2)
SIM_SAMPLE = 400       # өдөрт text_sim тооцох хамгийн их үнэлгээ


def clean(df: pd.DataFrame) -> pd.DataFrame:
    n0 = len(df)
    df = df.drop_duplicates(["appid", "recommendationid"]).copy()
    df["review"] = df["review"].fillna("").str.strip()
    df["review_len"] = df["review"].str.len()
    df["voted_up"] = df["voted_up"].astype(bool)
    for c in ["playtime_at_review", "author_num_reviews"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["date"] = pd.to_datetime(df["timestamp_created"], unit="s", utc=True).dt.tz_localize(None).dt.normalize()
    print(f"цэвэрлэгээ: {n0:,} -> {len(df):,} мөр; хоосон текст {int((df['review_len'] == 0).sum()):,}; "
          f"playtime дутуу {int(df['playtime_at_review'].isna().sum()):,}")
    return df


def text_similarity(texts: pd.Series, vec: TfidfVectorizer) -> float:
    texts = texts[texts.str.len() > 0]
    if len(texts) < 3:
        return np.nan
    if len(texts) > SIM_SAMPLE:
        texts = texts.sample(SIM_SAMPLE, random_state=0)
    X = normalize(vec.transform(texts))
    centroid = normalize(np.asarray(X.mean(axis=0)))
    return float(np.asarray(X @ centroid.T).mean())


def daily(df: pd.DataFrame) -> pd.DataFrame:
    vec = TfidfVectorizer(max_features=20000, ngram_range=(1, 2), min_df=3, sublinear_tf=True)
    vec.fit(df["review"].sample(min(len(df), 100_000), random_state=0))
    g = df.groupby(["appid", "date"])
    out = pd.DataFrame({
        "n_reviews": g.size(),
        "neg_share": 1 - g["voted_up"].mean(),
        "playtime_med_h": g["playtime_at_review"].median() / 60,
        "short_play_share": g["playtime_at_review"].apply(lambda s: (s < SHORT_PLAY_MIN).mean()),
        "len_med": g["review_len"].median(),
        "short_text_share": g["review_len"].apply(lambda s: (s < SHORT_TEXT).mean()),
        "new_reviewer_share": g["author_num_reviews"].apply(lambda s: (s <= 1).mean()),
        "author_reviews_med": g["author_num_reviews"].median(),
        "free_share": g["received_for_free"].mean(),
        "english_share": g["language"].apply(lambda s: (s == "english").mean()),
        "text_sim": g["review"].apply(lambda s: text_similarity(s, vec)),
    }).reset_index()
    return out


def add_baseline_z(d: pd.DataFrame) -> pd.DataFrame:
    """Тоглоом бүрийн өмнөх BASE_WIN хоногийн медиан/стандарт хазайлтаас z-score (өнөөдрийг оруулахгүй)."""
    parts = []
    for appid, x in d.groupby("appid"):
        # өдөр алгасахгүйн тулд бүтэн календарь болгоно (үнэлгээгүй өдөр = 0)
        # зөвхөн бодитоор татсан өдрүүд (data/raw/<appid>/<date>.parquet, хоосон ч гэсэн)
        full = pd.DatetimeIndex(sorted(pd.to_datetime(p.stem) for p in (RAW / str(appid)).glob("*.parquet")))
        x = x.set_index("date").reindex(full).rename_axis("date").reset_index()
        x["appid"] = appid
        x["n_reviews"] = x["n_reviews"].fillna(0)
        x["log_n"] = np.log1p(x["n_reviews"])
        # v2: тэсвэртэй z-score. Суурь = [t-BASE_GAP-BASE_WIN, t-BASE_GAP-1] өдрүүдийн медиан ба MAD.
        # BASE_GAP хоногийг алгасах нь олон хоног үргэлжлэх довтолгооны эхний өдрүүд суурийг «бохирдуулахаас» сэргийлнэ.
        for col, src in [("n_reviews", "log_n"), ("neg_share", "neg_share")]:
            prev = x[src].shift(BASE_GAP + 1).rolling(BASE_WIN, min_periods=7)
            med = prev.median()
            mad = prev.apply(lambda w: np.nanmedian(np.abs(w - np.nanmedian(w))), raw=True) * 1.4826
            x[f"z_{col}"] = (x[src] - med) / mad.clip(lower=0.05)
        parts.append(x)
    return pd.concat(parts, ignore_index=True)


def add_labels(d: pd.DataFrame) -> pd.DataFrame:
    labs = []
    for p in LABELS.glob("daily_*.csv"):
        lab = pd.read_csv(p, parse_dates=["date"])[["date", "is_bomb_day"]]
        lab["appid"] = int(p.stem.split("_")[1])
        labs.append(lab)
    lab = pd.concat(labs)
    d = d.merge(lab, on=["appid", "date"], how="left")
    d["is_bomb_day"] = d["is_bomb_day"].fillna(0).astype(int)
    return d


def main() -> None:
    df = clean(pd.read_parquet(PROC / "steam_reviews.parquet"))
    df.to_parquet(PROC / "steam_clean.parquet", index=False)
    d = add_labels(add_baseline_z(daily(df)))
    d.to_parquet(PROC / "daily_features.parquet", index=False)
    d.round(4).to_csv(PROC / "daily_features.csv", index=False)  # repo-д хадгалагдах хувилбар
    print(f"өдрийн онцлог: {len(d):,} мөр ({d['appid'].nunique()} тоглоом), довтолгооны өдөр {int(d['is_bomb_day'].sum())}")
    print(d.groupby("is_bomb_day")[["n_reviews", "neg_share", "playtime_med_h", "len_med",
                                    "new_reviewer_share", "text_sim"]].median().round(3).T)


if __name__ == "__main__":
    main()
