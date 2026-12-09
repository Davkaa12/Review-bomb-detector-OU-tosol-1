# Review Bomb Detector

🔗 **Веб апп:** https://review-bomb-detector-ou-tosol-1-8o4inphzunchwbdz5sscdp.streamlit.app/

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

## 4. Baseline илрүүлэгч, H1, симуляц (13-р долоо хоног)
```
python src/baseline.py                 # Steam (Valve шошго)  -> reports/baseline_metrics.csv, h1_mannwhitney.csv, episode_start_error.csv
python src/simulate.py                 # Amazon-д 40 довтолгоо нэмнэ -> data/labels/amazon_sim_bombs.csv
python src/baseline.py --data amazon   # -> reports/*_amazon.csv
python src/fetch_daily_counts.py       # гар шошготой (data/labels/manual_labels.csv) тоглоомын өдрийн тоо
python src/baseline.py --data manual   # Helldivers 2 -> reports/*_manual.csv
```

| Өгөгдөл | Арга | Precision | Recall | F1 |
|---|---|---|---|---|
| Steam (5 эпизод) | z-score v1 (өмнөх 30 хоног) | 0.89 | 0.10 | 0.18 |
| Steam (5 эпизод) | z-score v2 (медиан/MAD, 7 хоног алгассан) | 0.97 | 0.36 | 0.53 |
| Steam (5 эпизод) | Isolation Forest v2 | 0.56 | 0.44 | 0.49 |
| Helldivers 2 (гар шошго) | z-score v2 | 1.00 | 0.75 | 0.86 |
| Amazon (40 симуляц) | z-score v2 | 0.01 | 0.35 | 0.03 |
| Amazon (40 симуляц) | Isolation Forest v2 | 0.17 | 0.23 | 0.19 |

## 4b. Ангилагч (Logistic Regression, Random Forest) ба H2
```
python src/classifier.py   # leave-one-game-out CV -> reports/classifier_*.csv, h2_delta_f1.csv
```
`base` = log_n, neg_share, z_n_reviews, z_neg_share; `full` = base + тоглосон хугацаа, текстийн урт,
TF-IDF ижил төстэй байдал, шүүмжлэгчийн мета-өгөгдөл (түүхий утга ба өмнөх 30 хоногийн медианаас зөрүү).

| Загвар | Онцлог | Precision | Recall | F1 |
|---|---|---|---|---|
| Random Forest | base | 0.72 | 0.58 | 0.64 |
| Random Forest | full | 0.88 | 0.54 | 0.67 |
| Logistic Regression | base | 0.22 | 0.66 | 0.33 |

H2 (ΔF1 ≥ 0.05): RF-д ΔF1 = +0.03 (4 тоглоомын 3-т өссөн) — **батлагдаагүй**.

## 5. Веб апп (Streamlit)
**Онлайн:** https://review-bomb-detector-ou-tosol-1-8o4inphzunchwbdz5sscdp.streamlit.app/

Хэрэглэгч Steam тоглоомын нэр / App ID оруулж review bomb болсон эсэхийг шалгана; судалгааны үр дүнг харуулна.
```
python src/export_dashboard.py      # судалгааны үр дүн -> dashboard/*.csv
streamlit run app/streamlit_app.py  # http://localhost:8501
```

## 6. Chrome extension
Steam тоглоомын хуудсанд шууд review bomb шалгалтын самбар нэмнэ (Random Forest-ийг JS руу экспортлосон, сервер хэрэггүй).
```
python src/export_extension_model.py   # -> extension/model.js
node extension/test/parity.mjs         # JS = Python эсэхийг шалгана
```
Суулгах: `chrome://extensions` → Developer mode → Load unpacked → `extension/`. Дэлгэрэнгүй: [extension/README.md](extension/README.md).
