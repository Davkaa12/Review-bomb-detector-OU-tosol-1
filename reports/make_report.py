"""DS-2203 долоо хоногийн явцын тайланг загвараас бөглөнө.

Ажиллуулах: python reports/make_report.py <долоо_хоног> [commit_hash]
  жишээ: python reports/make_report.py 11 3adc4e3
Тоонуудыг data/ болон reports/-ийн үр дүнгийн файлуудаас уншина.
"""
import copy
import csv
import sys
from pathlib import Path

import docx
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "docs" / "DS-2203 Долоо хоногийн явцын тайлан (загвар).docx"
REPO = "https://github.com/Davkaa12/Review-bomb-detector-OU-tosol-1"
WEEK = sys.argv[1]  # "11", "12" эсвэл "11-12"
C10 = "7b937d3"  # Steam скриптүүд
C11 = sys.argv[2] if len(sys.argv) > 2 else None  # Amazon
C12 = sys.argv[3] if len(sys.argv) > 3 else None  # цэвэрлэгээ, онцлог, EDA
TITLE = f"ReviewBombDetector ажлын явц ({WEEK}-р долоо хоног)"
NAME = f"ReviewBombDetector_ажлын_явц_{WEEK}.docx"
OUTS = [ROOT / "reports" / NAME]


def link(path: str) -> str:
    kind = "tree" if path.endswith("/") else "blob"
    return f"{REPO}/{kind}/main/{path.rstrip('/')}"


def links(*paths: str, c: str | None = None) -> str:
    s = "; ".join(link(p) for p in paths)
    return s + (f"; commit: {REPO}/commit/{c}" if c else "")


# ---------------- тоонууд ----------------
PROC = ROOT / "data/processed"
rows = list(csv.DictReader((ROOT / "data/labels/scan_summary.csv").open(encoding="utf-8")))
n_scanned = len({r["appid"] for r in rows})
bomb_games = sorted({r["name"] for r in rows if r["month"]})
no_bomb = [r["name"] for r in rows if not r["month"]]
n_eps = 0
for p in (ROOT / "data/labels").glob("daily_*.csv"):
    days = sorted(pd.read_csv(p, parse_dates=["date"]).query("is_bomb_day == 1")["date"])
    n_eps += 1 + sum((b - a).days > 14 for a, b in zip(days, days[1:])) if days else 0
raw = pd.read_parquet(PROC / "steam_reviews.parquet", columns=["appid", "is_offtopic"])
amazon = pd.read_parquet(PROC / "amazon_reviews.parquet", columns=["category", "parent_asin"])
cats = ", ".join(sorted(amazon["category"].unique()))

COMMON_PROBLEMS = {
    "api": ["Steam-ийн хуучин appreviews хаяг 2026-10-22-нд хаагдсан; шинэ API-д num_games_owned талбар байхгүй",
            "Дунд", "IUserReviewsService/GetAppReviews руу шилжсэн; шүүмжлэгчийн туршлагыг num_reviews, playtime-аар орлуулна",
            "Үгүй"],
    "rate": ["Түлхүүргүй хүсэлтийн rate limit бага (HTTP 429)", "Бага",
             "Хүсэлт хооронд 1с, 429 үед экспоненциал хүлээлт; өдөр бүрийг тусад нь хадгалж тасарвал үргэлжлүүлдэг; "
             "зөвхөн довтолгоо ±60 хоногийг татсан", "Үгүй"],
    "coverage": [f"Valve бүх довтолгоог тэмдэглэдэггүй: {len(no_bomb)} тоглоомд (Helldivers 2 г.м.) тэмдэглэгээ 0; "
                 f"шошготой эпизод {n_eps} (саналд ≥10)", "Их",
                 "Нэр дэвшигч тоглоомыг 30+ болгож дахин скан хийнэ; мэдээнд баримтжсан довтолгоог (Helldivers 2) "
                 "огноогоор гар аргаар шошголж тусдаа тест болгоно; Amazon-д симуляциар довтолгоо нэмнэ",
                 "Тийм — гар шошгыг ground truth-д нэмэхийг зөвшөөрөх эсэх"],
}

def week11():
    stage = "2. Өгөгдлийн ойлголт (өгөгдөл цуглуулалт)"
    done = [
        ["Steam-ийн шинэ IUserReviewsService/GetAppReviews API-ийн клиент (rate limit, дахин оролдлого)",
         "Дууссан", links("src/steam_api.py", c=C10)],
        [f"Шошготой довтолгооны жагсаалт: {n_scanned} тоглоомын хувьд Valve-ийн off-topic шүүлтүүртэй ба шүүлтүүргүй "
         "үнэлгээний тоог жил → сар → өдрөөр харьцуулж, Valve-ийн довтолгоо гэж тэмдэглэсэн үеийг олсон. "
         f"{len(bomb_games)} тоглоомд {n_eps} довтолгооны эпизод илэрсэн ({', '.join(bomb_games)})",
         "Дууссан", links("src/scan_offtopic.py", "data/labels/scan_summary.csv", "data/labels/", c=C10)],
        [f"Steam түүхий өгөгдөл: эпизод бүрийн өмнө, дараах 60 хоногийн {len(raw):,} үнэлгээ; үүнээс Valve-ийн "
         f"довтолгоо (off-topic) гэж тэмдэглэсэн үнэлгээ {int(raw['is_offtopic'].sum()):,}; хэрэглэгчийн ID-г хэшилсэн", "Дууссан", links("src/fetch_reviews.py", c=C10)],
        [f"Amazon Reviews 2023 дэд хэсэг: {cats} ангиллын хамгийн олон үнэлгээтэй "
         f"{amazon['parent_asin'].nunique()} бүтээгдэхүүний {len(amazon):,} үнэлгээ. Зорилго: Valve-ийн шошготой "
         "тохиолдол цөөн тул Amazon-ийг хоёр дахь домэйн болгож, симуляциар довтолгоо нэмэн илрүүлэгчийг өөр "
         "платформ дээр шалгана",
         "Дууссан", links("src/amazon_prep.py", c=C11)],
    ]
    members = [
        ["Б.Энх-Амгалан", "Довтолгооны скан (scan_offtopic.py, games.csv), Steam үнэлгээ татах (fetch_reviews.py), "
         "Amazon дэд хэсэг бэлтгэх (amazon_prep.py)", "__ цаг"],
        ["Г.Давааням", "Steam API клиент (steam_api.py); off-topic шүүлтүүрийн зөрүүгээр өдрийн шошго гаргах аргыг "
         "боловсруулж Borderlands 2 дээр баталгаажуулсан", "__ цаг"],
    ]
    problems = [COMMON_PROBLEMS["api"], COMMON_PROBLEMS["rate"], COMMON_PROBLEMS["coverage"]]
    plan = [
        ["Steam, Amazon өгөгдөл цэвэрлэх: давхардал, хоосон текст, дутуу playtime/num_reviews-д шийдэл гаргах",
         "Б.Энх-Амгалан", "data/processed/steam_clean.parquet, цэвэрлэгээний тайлбар"],
        ["Өдрийн онцлогийн хүснэгт: тоо, сөрөг хувь, playtime медиан, текстийн урт, шинэ шүүмжлэгчийн хувь, "
         "TF-IDF ижил төстэй байдал, 30 хоногийн z-score", "Г.Давааням",
         "src/features.py, data/processed/daily_features.parquet"],
        ["EDA notebook: довтолгоо/хэвийн өдрийн 5+ график", "Г.Давааням", "notebooks/01_eda.ipynb, reports/figures/"],
    ]
    return stage, done, members, problems, plan


def week12():
    steam = pd.read_parquet(PROC / "steam_clean.parquet", columns=["review_len", "playtime_at_review"])
    daily = pd.read_parquet(PROC / "daily_features.parquet", columns=["appid", "is_bomb_day"])
    n_figs = len(list((ROOT / "reports/figures").glob("*.png")))
    stage = "3. Өгөгдөл бэлтгэх"
    done = [
        [f"Steam, Amazon өгөгдөл цэвэрлэх: Steam {len(steam):,} үнэлгээнд давхардал {len(raw) - len(steam)}, "
         f"хоосон текст {int((steam['review_len'] == 0).sum()):,} (текстийн ижил төстэй байдлын тооцоонд оруулаагүй), "
         f"тоглосон хугацаа дутуу {int(steam['playtime_at_review'].isna().sum()):,} (медианд оруулаагүй); Amazon 507,967 → {len(amazon):,} мөр "
         "(давхардал, 1–5-аас гадуурх оноо хассан), user_id хэшилсэн",
         "Дууссан", links("src/features.py", "src/amazon_prep.py", c=C12)],
        ["Өдрийн онцлогийн хүснэгт: үнэлгээний тоо, сөрөг хувь, тоглосон хугацааны медиан, текстийн урт, "
         "шинэ шүүмжлэгчийн хувь (Steam дээр анхны үнэлгээгээ бичсэн, num_reviews ≤ 1), текстийн ижил төстэй байдал "
         "(TF-IDF cosine), өмнөх 30 хоногоос хазайлт (z-score). "
         f"{len(daily):,} тоглоом×өдөр, үүнээс довтолгооны өдөр {int(daily['is_bomb_day'].sum())} "
         "(тухайн өдрийн үнэлгээний ≥ 50%-ийг Valve довтолгоо гэж тэмдэглэсэн бол)",
         "Дууссан", links("src/features.py", "data/processed/daily_features.csv", c=C12)],
        [f"EDA notebook: цаг хугацааны цуваа, довтолгоо/хэвийн өдрийн харьцуулалт, тархалт, хамаарал ({n_figs} график). "
         "Гол олдвор: довтолгооны өдөр үнэлгээний тоо ~2 дахин, сөрөг хувь 0.16 → 0.50 болж өссөн; харин тоглосон "
         "хугацаа, текстийн урт өндөр гарсан (дэлгэрэнгүйг 4-р хэсгээс харна уу)",
         "Дууссан", links("notebooks/01_eda.ipynb", "reports/figures/", c=C12)],
    ]
    members = [
        ["Б.Энх-Амгалан", "Steam, Amazon өгөгдлийн цэвэрлэгээ (давхардал, хоосон текст, дутуу утга)", "__ цаг"],
        ["Г.Давааням", "Өдрийн онцлог (features.py), EDA notebook ба графикууд", "__ цаг"],
    ]
    problems = [
        ["Valve довтолгооны цонх доторх бүх үнэлгээг хасдаг тул үнэлгээ түвшний шошго цонхонд бүгд «довтолгоо» болно",
         "Дунд", "Шошгыг саналын дагуу өдрийн түвшинд (off-topic хувь ≥ 50%) тодорхойлсон; H2-т хязгаарлалт болгон "
         "тэмдэглэнэ", "Үгүй"],
        ["Үнэлгээгүй өдөр болон эпизодын хоорондох татаагүй хугацаа (ROME II: 2018-12…2021-03) z-score-ийн суурийг "
         "гажуудуулж байсан (эхний хувилбарт 1,512 өдөр гарсан)", "Бага",
         "Зөвхөн татсан өдрүүдээр календарь үүсгэж (680 өдөр), үнэлгээгүй өдрийг 0 гэж бөглөсөн; суурь цонхонд тухайн "
         "өдрийг оруулаагүй", "Үгүй"],
        ["EDA: довтолгооны өдөр тоглосон хугацааны медиан (52 → 81 цаг) ба текстийн урт (56 → 78 тэмдэгт) өндөр, "
         "текстийн ижил төстэй байдал бараг ялгаагүй. Энэ нь H2-ийн (довтолгооны үнэлгээ бага тоглосон, богино, "
         "хоорондоо төстэй тексттэй тул эдгээр онцлогийг нэмэхэд F1 ≥ 0.05-аар өснө) таамаглалын эсрэг", "Дунд",
         "H2-ийг загварын түвшинд шалгана: ΔF1 = (текст, шүүмжлэгчийн онцлогтой загварын F1) − (зөвхөн тоо, сөрөг "
         "хувьтай загварын F1). Чиглэл нь эсрэг гарвал тайланд гипотезийг няцаагдсан гэж тусгана", "Үгүй"],
        COMMON_PROBLEMS["coverage"],
    ]
    plan = [
        ["Baseline илрүүлэгч: z-score дүрэм ба Isolation Forest. Өдрийн түвшний precision, recall, F1 болон "
         "довтолгооны эхлэлийн алдаа (загварын илрүүлсэн эхний өдөр ба Valve-ийн эхлэх өдрийн зөрүү, хоногоор; зорилт ≤ 1)",
         "Г.Давааням", "src/baseline.py, reports/baseline_metrics.csv, reports/episode_start_error.csv"],
        ["H1 шалгах (довтолгооны өдөр үнэлгээний тоо, сөрөг хувь өмнөх 30 хоногоос мэдэгдэхүйц өндөр; Isolation Forest "
         "довтолгооны өдрийн ≥ 70%-ийг илрүүлнэ): 5 эпизод тус бүрд Mann–Whitney U (p < 0.05), recall ≥ 0.70 эсэх",
         "Г.Давааням", "reports/h1_mannwhitney.csv"],
        ["games.csv-г 30+ тоглоом болгож дахин скан хийх, Helldivers 2-ийн довтолгоог мэдээний огноогоор гар аргаар шошголох",
         "Б.Энх-Амгалан", "≥ 10 шошготой довтолгооны эпизод, data/labels/manual_labels.csv"],
        ["Amazon симуляц: 200 бүтээгдэхүүнээс 40-д нь санамсаргүй өдрөөс эхэлсэн 3–10 хоногийн довтолгоо нэмэх "
         "(өдөрт хэвийн тооны 3–10 дахин олон 1 одтой, богино үнэлгээ)", "Б.Энх-Амгалан",
         "src/simulate.py, 40 симуляцийн довтолгоотой шошготой өгөгдөл (data/processed/amazon_simulated.parquet)"],
    ]
    return stage, done, members, problems, plan


if WEEK == "11":
    stage, done, members, problems, plan = week11()
elif WEEK == "12":
    stage, done, members, problems, plan = week12()
elif WEEK == "11-12":
    s11, d11, m11, p11, _ = week11()
    s12, d12, m12, p12, plan = week12()
    stage = "2. Өгөгдлийн ойлголт → 3. Өгөгдөл бэлтгэх"
    done = d11 + d12
    members = [
        ["Б.Энх-Амгалан", "Steam, Amazon өгөгдөл цуглуулалт ба цэвэрлэгээ", ""],
        ["Г.Давааням", "Steam API-ийн судалгаа, шошгожуулалт, өдрийн онцлог гаргах, EDA", ""],
    ]
    problems = p11[:2] + p12  # api, rate, цонхны шошго, z-score, coverage
else:
    raise SystemExit("долоо хоног: 11, 12 эсвэл 11-12")

# ---------------- бөглөх ----------------
doc = docx.Document(TEMPLATE)
h = doc.paragraphs[0]  # гарчиг: «DS-2203 ... (загвар)» -> TITLE
for r in h.runs[1:]:
    r._r.getparent().remove(r._r)
h.runs[0].text = TITLE
doc.core_properties.title = TITLE
T = doc.tables
ref_rpr = next((r._r.rPr for r in T[0].rows[1].cells[0].paragraphs[0].runs if r._r.rPr is not None), None)


def put(cell, text: str) -> None:
    for p in cell.paragraphs[1:]:
        p._p.getparent().remove(p._p)
    p = cell.paragraphs[0]
    for r in list(p.runs):
        r._r.getparent().remove(r._r)
    run = p.add_run(text)
    if ref_rpr is not None:
        run._r.insert(0, copy.deepcopy(ref_rpr))


def fill(table, data) -> None:
    while len(table.rows) - 1 < len(data):
        table._tbl.append(copy.deepcopy(table.rows[-1]._tr))
    while len(table.rows) - 1 > len(data):
        table._tbl.remove(table.rows[-1]._tr)
    for i, vals in enumerate(data, start=1):
        for j, v in enumerate(vals):
            put(table.rows[i].cells[j], v)


fill(T[0], [
    ["Багийн нэр / дугаар", "Review Bomb Detector"],
    ["Төслийн нэр", "Review Bomb Detector — үнэлгээний довтолгоог аномали илрүүлэлт ба текст шинжилгээгээр тодорхойлох нь"],
    ["Долоо хоног №", WEEK],
    ["Одоогийн CRISP-DM шат", stage],
    ["Төлөвлөгөөтэй харьцуулахад", "Хуваарьтайгаа"],
    ["GitHub repo-ийн холбоос", REPO],
])
fill(T[1], done)
fill(T[2], members)
fill(T[3], problems)
fill(T[4], plan)

for out in OUTS:
    try:
        doc.save(out)
        print("saved", out)
    except PermissionError:
        print("SKIP (файл нээлттэй):", out)
