"""Valve-ийн «off-topic» (review bomb) гэж тэмдэглэсэн хугацааг тоглоом бүрээр хайна.

Санаа: ижил хугацаанд filter_offtopic_activity=false (бүгд) ба true (довтолгоог
хассан) хоёрын total_matching-ийн зөрүү = тэмдэглэгдсэн довтолгооны үнэлгээний тоо.
Бүтэн үнэлгээ татахгүйгээр жил -> сар -> өдөр гэж нарийсган хайна.

Гаралт:
  data/labels/daily_<appid>.csv   — довтолгоотой сар бүрийн өдөр тутмын тоо
  data/labels/scan_summary.csv    — тоглоом бүрийн илэрсэн довтолгооны сарууд

Ажиллуулах:
  python src/scan_offtopic.py                  # games.csv дахь бүх тоглоом
  python src/scan_offtopic.py --appids 49520   # зөвхөн сонгосон
"""
from __future__ import annotations

import argparse
import calendar
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

from steam_api import count_reviews

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "data" / "labels"
GAMES_CSV = ROOT / "games.csv"

FIRST_YEAR = 2017
MIN_OFFTOPIC = 20        # жил/сард үүнээс цөөн off-topic бол шуугиан гэж үзнэ
MIN_SHARE_MONTH = 0.03   # сарын off-topic хувь үүнээс бага бол өдрөөр задлахгүй
BOMB_SHARE = 0.5         # өдрийн off-topic хувь >= үүнээс бол довтолгооны өдөр


def ts(dt: datetime) -> int:
    return int(dt.timestamp())


def counts(appid: int, start: datetime, end: datetime) -> tuple[int, int]:
    """(бүх үнэлгээ, довтолгоог хассан) тоо. end нь онцгой (exclusive)."""
    s, e = ts(start), ts(end) - 1
    n_all = count_reviews(appid, s, e, include_offtopic=True)
    n_filt = count_reviews(appid, s, e, include_offtopic=False) if n_all else 0
    return n_all, n_filt


def scan_game(appid: int, name: str) -> list[dict]:
    now = datetime.now(timezone.utc)
    found_months = []
    daily_rows = []
    for year in range(FIRST_YEAR, now.year + 1):
        y0 = datetime(year, 1, 1, tzinfo=timezone.utc)
        y1 = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
        n_all, n_filt = counts(appid, y0, y1)
        off = n_all - n_filt
        print(f"[{name}] {year}: бүгд={n_all:,} хассан={n_filt:,} off-topic={off:,}")
        if off < MIN_OFFTOPIC:
            continue
        for month in range(1, 13):
            m0 = datetime(year, month, 1, tzinfo=timezone.utc)
            if m0 > now:
                break
            m1 = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=timezone.utc)
            n_all, n_filt = counts(appid, m0, m1)
            off = n_all - n_filt
            if off < MIN_OFFTOPIC or off / n_all < MIN_SHARE_MONTH:
                continue
            print(f"   {year}-{month:02d}: off-topic={off:,} / {n_all:,} -> өдрөөр задална")
            found_months.append({"appid": appid, "name": name, "month": f"{year}-{month:02d}",
                                 "n_all": n_all, "n_offtopic": off})
            for day in range(1, calendar.monthrange(year, month)[1] + 1):
                d0 = datetime(year, month, day, tzinfo=timezone.utc)
                if d0 > now:
                    break
                d_all, d_filt = counts(appid, d0, d0 + timedelta(days=1))
                off_d = d_all - d_filt
                daily_rows.append({"date": d0.date().isoformat(), "n_all": d_all,
                                   "n_filtered": d_filt, "n_offtopic": off_d,
                                   "is_bomb_day": int(d_all > 0 and off_d / d_all >= BOMB_SHARE)})

    if daily_rows:
        out = LABELS / f"daily_{appid}.csv"
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(daily_rows[0]))
            w.writeheader()
            w.writerows(daily_rows)
        print(f"   -> {out}")
    return found_months


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--appids", type=int, nargs="*")
    ap.add_argument("--reverse", action="store_true", help="урвуу дарааллаар (зэрэгцээ ажиллуулахад)")
    args = ap.parse_args()

    with GAMES_CSV.open(encoding="utf-8") as f:
        games = [(int(r["appid"]), r["name"]) for r in csv.DictReader(f)]
    if args.appids:
        games = [g for g in games if g[0] in args.appids] or [(a, str(a)) for a in args.appids]

    LABELS.mkdir(parents=True, exist_ok=True)
    summary_path = LABELS / "scan_summary.csv"
    done = set()
    if summary_path.exists():
        with summary_path.open(encoding="utf-8") as f:
            done = {int(r["appid"]) for r in csv.DictReader(f)}

    if args.reverse:
        games = games[::-1]
    for appid, name in games:
        if summary_path.exists():  # зэрэгцээ процесс шалгасан бол алгасна
            with summary_path.open(encoding="utf-8") as f:
                done |= {int(r["appid"]) for r in csv.DictReader(f)}
        if appid in done and not args.appids:
            print(f"[{name}] өмнө нь шалгасан, алгасав")
            continue
        months = scan_game(appid, name)
        if not months:  # довтолгоогүй тоглоомыг ч шалгасан гэж тэмдэглэнэ
            months = [{"appid": appid, "name": name, "month": "", "n_all": 0, "n_offtopic": 0}]
        new = not summary_path.exists()
        with summary_path.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(months[0]))
            if new:
                w.writeheader()
            w.writerows(months)


if __name__ == "__main__":
    main()
