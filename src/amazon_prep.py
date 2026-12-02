"""Amazon Reviews 2023 (McAuley Lab)-аас симуляцийн туршилтад хэрэглэх дэд хэсэг бэлтгэнэ.

Ангилал бүрээс хамгийн олон үнэлгээтэй TOP_N бүтээгдэхүүнийг (parent_asin) сонгож,
тэдгээрийн бүх үнэлгээг цэвэрлээд хадгална. user_id-г хэшилнэ.

Оролт:  data/raw/amazon/<Category>.jsonl.gz
Гаралт: data/processed/amazon_reviews.parquet

Ажиллуулах:  python src/amazon_prep.py --top 100
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "amazon"
OUT = ROOT / "data" / "processed" / "amazon_reviews.parquet"
SALT = os.environ.get("RBD_SALT", "rbd-2026")
MIN_YEAR_TS = 1_420_070_400_000  # 2015-01-01 (ms) — хэт хуучин үнэлгээг хасна


def hash_id(x: str) -> str:
    return hashlib.sha256(f"{SALT}:{x}".encode()).hexdigest()[:16]


def iter_reviews(path: Path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def prep_category(path: Path, top: int) -> pd.DataFrame:
    cat = path.name.replace(".jsonl.gz", "")
    counts = Counter(r["parent_asin"] for r in iter_reviews(path) if r.get("timestamp", 0) >= MIN_YEAR_TS)
    keep = {a for a, _ in counts.most_common(top)}
    print(f"[{cat}] бүтээгдэхүүн {len(counts):,}, сонгосон {len(keep)} (хамгийн бага {counts.most_common(top)[-1][1]:,} үнэлгээ)")
    rows = []
    for r in iter_reviews(path):
        if r.get("parent_asin") not in keep or r.get("timestamp", 0) < MIN_YEAR_TS:
            continue
        text = (r.get("text") or "").strip()
        rows.append({
            "category": cat,
            "parent_asin": r["parent_asin"],
            "author_hash": hash_id(r.get("user_id", "")),
            "rating": float(r.get("rating", 0)),
            "title": r.get("title") or "",
            "review": text,
            "review_len": len(text),
            "helpful_vote": int(r.get("helpful_vote", 0)),
            "verified_purchase": bool(r.get("verified_purchase", False)),
            "timestamp_ms": int(r["timestamp"]),
        })
    df = pd.DataFrame(rows)
    n0 = len(df)
    df = df.drop_duplicates(["parent_asin", "author_hash", "timestamp_ms", "review"])
    df = df[df["rating"].between(1, 5)]
    print(f"[{cat}] {n0:,} -> {len(df):,} мөр (давхардал, буруу оноо хассан)")
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=100)
    args = ap.parse_args()
    dfs = [prep_category(p, args.top) for p in sorted(RAW.glob("*.jsonl.gz"))]
    df = pd.concat(dfs, ignore_index=True)
    df["created"] = pd.to_datetime(df["timestamp_ms"], unit="ms", utc=True)
    df["date"] = df["created"].dt.date
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    print(f"нийт {len(df):,} үнэлгээ, {df['parent_asin'].nunique()} бүтээгдэхүүн -> {OUT}")


if __name__ == "__main__":
    main()
