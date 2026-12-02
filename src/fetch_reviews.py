"""Довтолгооны цонхны өмнө, дараах ±N хоногийн бүтэн үнэлгээг татаж шошголно.

scan_offtopic.py-ийн гаргасан data/labels/daily_<appid>.csv-ээс довтолгооны
өдрүүдийг уншаад [эхний өдөр - N, сүүлийн өдөр + N] хугацааг өдөр өдрөөр татна.
Өдөр бүрийг тусад нь хадгалдаг тул тасарвал дахин ажиллуулахад үргэлжилнэ.

Үнэлгээ бүрийн шошго:
  is_offtopic = Valve довтолгоо гэж тэмдэглэсэн эсэх
  (тухайн өдөр filter_offtopic_activity=true-аар буцсан ID-д байхгүй бол 1)

Хувийн мэдээлэл: steamid-г давстай SHA-256-аар хэшилж, түүхий ID хадгалахгүй.

Гаралт: data/raw/<appid>/<YYYY-MM-DD>.parquet,  нэгтгэл: data/processed/steam_reviews.parquet

Ажиллуулах:
  python src/fetch_reviews.py                 # шошготой бүх тоглоом
  python src/fetch_reviews.py --appids 49520 --pad 60
  python src/fetch_reviews.py --merge-only    # зөвхөн нэгтгэл
"""
from __future__ import annotations

import argparse
import hashlib
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from steam_api import get_reviews

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "data" / "labels"
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"

SALT = os.environ.get("RBD_SALT", "rbd-2026")


def hash_id(steamid: str) -> str:
    return hashlib.sha256(f"{SALT}:{steamid}".encode()).hexdigest()[:16]


def day_bounds(d: date) -> tuple[int, int]:
    s = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())
    return s, s + 86399


def fetch_all(appid: int, d: date, include_offtopic: bool) -> list[dict]:
    s, e = day_bounds(d)
    cursor, seen_cursors, out = "*", set(), []
    while True:
        resp = get_reviews(appid, include_offtopic=include_offtopic, start=s, end=e, cursor=cursor)
        page = resp.get("reviews", [])
        out.extend(page)
        cursor = resp.get("cursor")
        if not page or not cursor or cursor in seen_cursors:
            return out
        seen_cursors.add(cursor)


def flatten(r: dict, appid: int) -> dict:
    a = r.get("author", {})
    text = r.get("review", "") or ""
    return {
        "appid": appid,
        "recommendationid": str(r["recommendationid"]),
        "author_hash": hash_id(str(a.get("steamid", ""))),
        "author_num_reviews": a.get("num_reviews"),
        "playtime_forever": a.get("playtime_forever"),
        "playtime_at_review": a.get("playtime_at_review"),
        "last_played": a.get("last_played"),
        "language": r.get("language"),
        "review": text,
        "review_len": len(text),
        "timestamp_created": r.get("timestamp_created"),
        "timestamp_updated": r.get("timestamp_updated"),
        "voted_up": r.get("voted_up"),
        "votes_up": r.get("votes_up"),
        "votes_funny": r.get("votes_funny"),
        "weighted_vote_score": r.get("weighted_vote_score"),
        "comment_count": r.get("comment_count"),
        "steam_purchase": r.get("steam_purchase"),
        "received_for_free": r.get("received_for_free"),
        "written_during_early_access": r.get("written_during_early_access"),
        "primarily_steam_deck": r.get("primarily_steam_deck"),
        "refunded": r.get("refunded"),
        "has_dev_response": bool(r.get("developer_response")),
    }


def bomb_episodes(appid: int, gap: int = 14) -> list[tuple[date, date]]:
    """Довтолгооны өдрүүдийг эпизод болгоно (gap-аас их зайтай бол тусдаа эпизод)."""
    path = LABELS / f"daily_{appid}.csv"
    if not path.exists():
        return []
    df = pd.read_csv(path, parse_dates=["date"])
    days = sorted(df.loc[df["is_bomb_day"] == 1, "date"].dt.date)
    eps: list[list[date]] = []
    for d in days:
        if eps and (d - eps[-1][1]).days <= gap:
            eps[-1][1] = d
        else:
            eps.append([d, d])
    return [(a, b) for a, b in eps]


def fetch_ranges(appid: int, pad: int) -> list[tuple[date, date]]:
    """Эпизод бүрийг ±pad хоногоор тэлж, давхцсаныг нийлүүлнэ."""
    today = date.today()
    ranges: list[list[date]] = []
    for a, b in bomb_episodes(appid):
        s, e = a - timedelta(days=pad), min(b + timedelta(days=pad), today)
        if ranges and s <= ranges[-1][1]:
            ranges[-1][1] = max(ranges[-1][1], e)
        else:
            ranges.append([s, e])
    return [(s, e) for s, e in ranges]


def offtopic_days(appid: int) -> dict[date, bool]:
    """Довтолгооны өдөр -> тухайн өдрийн бүх үнэлгээ хасагдсан эсэх (n_filtered == 0)."""
    df = pd.read_csv(LABELS / f"daily_{appid}.csv", parse_dates=["date"])
    bomb = df[df["is_bomb_day"] == 1]
    return {d.date(): f == 0 for d, f in zip(bomb["date"], bomb["n_filtered"])}


def fetch_game(appid: int, pad: int) -> None:
    ranges = fetch_ranges(appid, pad)
    if not ranges:
        print(f"[{appid}] довтолгооны шошго алга, алгасав")
        return
    off_days = offtopic_days(appid)
    out_dir = RAW / str(appid)
    out_dir.mkdir(parents=True, exist_ok=True)
    for start, end in ranges:
        print(f"[{appid}] {start} .. {end} ({(end - start).days + 1} өдөр)")
        fetch_range(appid, start, end, off_days, out_dir)


def fetch_range(appid: int, start: date, end: date, off_days: dict[date, bool], out_dir: Path) -> None:
    d = start
    while d <= end:
        path = out_dir / f"{d.isoformat()}.parquet"
        if not path.exists():
            reviews = fetch_all(appid, d, include_offtopic=True)
            rows = [flatten(r, appid) for r in reviews]
            df = pd.DataFrame(rows)
            if not df.empty:
                df = df.drop_duplicates("recommendationid")
                if off_days.get(d):        # Valve бүх өдрийг хассан
                    df["is_offtopic"] = 1
                elif d in off_days:        # цонхны зах: хэсэгчлэн хассан
                    kept = {str(r["recommendationid"]) for r in fetch_all(appid, d, include_offtopic=False)}
                    df["is_offtopic"] = (~df["recommendationid"].isin(kept)).astype("int8")
                else:
                    df["is_offtopic"] = 0
            df.to_parquet(path, index=False)
            n_off = int(df["is_offtopic"].sum()) if not df.empty else 0
            print(f"  {d}: {len(df):,} үнэлгээ, off-topic {n_off:,}")
        d += timedelta(days=1)


def merge() -> None:
    files = sorted(RAW.glob("*/*.parquet"))
    dfs = [pd.read_parquet(f) for f in files]
    dfs = [x for x in dfs if not x.empty]
    if not dfs:
        print("нэгтгэх өгөгдөл алга")
        return
    df = pd.concat(dfs, ignore_index=True).drop_duplicates(["appid", "recommendationid"])
    df["created"] = pd.to_datetime(df["timestamp_created"], unit="s", utc=True)
    df["date"] = df["created"].dt.date
    PROCESSED.mkdir(parents=True, exist_ok=True)
    out = PROCESSED / "steam_reviews.parquet"
    df.to_parquet(out, index=False)
    print(f"нэгтгэл: {len(df):,} үнэлгээ, {df['appid'].nunique()} тоглоом -> {out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--appids", type=int, nargs="*")
    ap.add_argument("--pad", type=int, default=60, help="довтолгооны өмнө, дараах хоног")
    ap.add_argument("--merge-only", action="store_true")
    args = ap.parse_args()

    if not args.merge_only:
        appids = args.appids or sorted(int(p.stem.split("_")[1]) for p in LABELS.glob("daily_*.csv"))
        for appid in appids:
            fetch_game(appid, args.pad)
    merge()


if __name__ == "__main__":
    main()
