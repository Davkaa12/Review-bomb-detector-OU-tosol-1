# Review Bomb Detector

Өгөгдлийн ухааны төсөл (F.ITC351) — Б.Энх-Амгалан, Г.Давааням.

## Суулгах
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## 1. Өгөгдөл цуглуулах (Steam)

Эх сурвалж: `IUserReviewsService/GetAppReviews` (түлхүүргүй). Хуучин
`store.steampowered.com/appreviews` 2026-10-22-нд хаагдсан.

**Шошго гаргах санаа.** Ижил хугацаанд `filter_offtopic_activity=false` (бүх үнэлгээ)
ба `true` (Valve-ийн тэмдэглэсэн довтолгоог хассан) үед `total_matching`-ийн зөрүү нь
тэмдэглэгдсэн довтолгооны үнэлгээний тоо болно. Valve довтолгооны цонхонд хамаарах
бүх үнэлгээг хасдаг тул өдрийн off-topic хувь ≥ 50% бол **довтолгооны өдөр** гэнэ.

```
python src/scan_offtopic.py           # games.csv -> data/labels/daily_<appid>.csv, scan_summary.csv
python src/fetch_reviews.py --pad 60  # довтолгоо ±60 хоногийн бүтэн үнэлгээ -> data/raw, data/processed/steam_reviews.parquet
```

Хоёр скрипт хоёулаа тасарсан газраасаа үргэлжилнэ. Хэрэглэгчийн `steamid`-г давстай SHA-256-аар
хэшилдэг (`RBD_SALT` орчны хувьсагч).

| Файл | Агуулга |
|---|---|
| `games.csv` | Нэр дэвшигч тоглоомууд (appid, нэр) |
| `data/labels/daily_<appid>.csv` | date, n_all, n_filtered, n_offtopic, is_bomb_day |
| `data/processed/steam_reviews.parquet` | Үнэлгээ бүр + `is_offtopic` шошго |
