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

### Сканы үр дүн (2026-12-02, 16 тоглоом)

| Тоглоом | Довтолгооны цонх (Valve off-topic) |
|---|---|
| Borderlands 2 | 2019-04-03 … 04-14 |
| Borderlands: The Pre-Sequel | 2019-04-03 … 04-14 |
| Total War: ROME II | 2018-09 … 10; 2021-05 … 06 |
| Cyberpunk 2077 | 2022-03-03 … 03-07 |

Бусад 12 тоглоомд (Helldivers 2, Metro Redux, Firewatch, GTA V г.м.) Valve-ийн тэмдэглэгээ алга.

## Тайлан
`reports/` — долоо хоногийн явцын тайлан (`make_week11.py` загвараас үүсгэнэ).

## 2. Amazon Reviews 2023 (симуляцийн туршилтад)
```
# data/raw/amazon/ руу All_Beauty, Video_Games ангиллыг татна:
# https://mcauleylab.ucsd.edu/public_datasets/data/amazon_2023/raw/review_categories/<Category>.jsonl.gz
python src/amazon_prep.py --top 100   # -> data/processed/amazon_reviews.parquet
```

## 3. Цэвэрлэгээ, өдрийн онцлог, EDA
```
python src/features.py        # -> data/processed/steam_clean.parquet, daily_features.parquet
python notebooks/make_eda.py  # -> notebooks/01_eda.ipynb, reports/figures/*.png
```
