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


C13 = "8ccb68c"       # baseline, H1, симуляц, Helldivers 2
C13_APP = "210d07f"   # веб апп
C13_SCAN = sys.argv[2] if WEEK == "13" and len(sys.argv) > 2 else None  # өргөжүүлсэн скан
APP_URL = "https://review-bomb-detector-ou-tosol-1-8o4inphzunchwbdz5sscdp.streamlit.app/"


def week13():
    R = ROOT / "reports"
    m1 = pd.read_csv(R / "baseline_metrics_v1.csv")
    m2 = pd.read_csv(R / "baseline_metrics.csv")
    mm = pd.read_csv(R / "baseline_metrics_manual.csv")
    ma = pd.read_csv(R / "baseline_metrics_amazon.csv")
    h1 = pd.read_csv(R / "h1_mannwhitney.csv")
    h1m = pd.read_csv(R / "h1_mannwhitney_manual.csv")
    h1a = pd.read_csv(R / "h1_mannwhitney_amazon.csv")
    se = pd.read_csv(R / "episode_start_error.csv")
    se_z = se[se["method"] == "pred_z"]["start_error_days"]
    sims = pd.read_csv(ROOT / "data/labels/amazon_sim_bombs.csv")
    z1, i1, z2, i2 = m1.iloc[0], m1.iloc[1], m2.iloc[0], m2.iloc[1]
    zm, za, ia = mm.iloc[0], ma.iloc[0], ma.iloc[1]
    f = lambda r: f"precision {r.precision:.2f}, recall {r.recall:.2f}, F1 {r.f1:.2f}"
    n_ep_steam = len(h1[["appid", "episode_start"]].drop_duplicates())

    stage = "4. Загварчлал (baseline) → 5. Үнэлгээ"
    done = [
        ["Baseline илрүүлэгч: (1) z-score дүрэм — өдрийн үнэлгээний тоо ба сөрөг хувь хоёулаа өөрийн хэвийн түвшнээс "
         f"огцом өссөн өдрийг довтолгоо гэнэ (z_тоо > 3, z_сөрөг > 2); (2) Isolation Forest — аномали илрүүлэх загвар. "
         f"Эхний хувилбарт (v1, суурь = өмнөх 30 хоногийн дундаж) z-score {f(z1)}; Isolation Forest {f(i1)}. "
         "Суурийг сайжруулсны дараа (v2, өмнөх 7 хоногийг алгасаж 30 хоногийн медиан ба MAD) "
         f"z-score {f(z2)}; Isolation Forest {f(i2)}",
         "Дууссан", links("src/baseline.py", "src/features.py", "reports/baseline_metrics.csv",
                          "reports/baseline_metrics_v1.csv", c=C13)],
        ["Довтолгооны эхлэлийн алдаа (загварын илрүүлсэн эхний өдөр ба Valve-ийн эхлэх өдрийн зөрүү, хоногоор): "
         f"z-score {int(se_z.notna().sum())}/{len(se_z)} эпизодыг илрүүлсэн, үүнээс "
         f"{int(se_z.abs().le(1).sum())} нь ±1 хоногийн дотор", "Дууссан",
         links("reports/episode_start_error.csv", c=C13)],
        ["H1 шалгалт (довтолгооны өдөр үнэлгээний тоо, сөрөг хувь өмнөх 30 хоногоос мэдэгдэхүйц өндөр; Isolation Forest "
         f"довтолгооны өдрийн ≥ 70%-ийг илрүүлнэ): Steam-ийн {n_ep_steam} эпизодод Mann–Whitney U тестийн "
         f"{int(h1['significant'].sum())}/{len(h1)} нь p < 0.05 — статистик хэсэг батлагдсан; Isolation Forest-ийн recall "
         f"{i2.recall:.2f} тул ≥ 0.70 зорилтод хүрээгүй (H1 хэсэгчлэн батлагдсан)",
         "Дууссан", links("reports/h1_mannwhitney.csv", c=C13)],
        [f"Steam тоглоомын жагсаалтыг {n_scanned} болгож дахин скан хийсэн: Valve-ийн шошготой {len(bomb_games)} тоглоом "
         f"({', '.join(bomb_games)}), нийт {n_eps} довтолгооны эпизод",
         "Дууссан", links("games.csv", "data/labels/scan_summary.csv", c=C13_SCAN)],
        ["Valve тэмдэглээгүй довтолгоо — Helldivers 2 (2024-05-03…06)-г мэдээний огноогоор гар аргаар шошголж, "
         "өдрийн үнэлгээний тоог API-ийн хураангуйгаас (бүтэн 400 мянган үнэлгээ татахгүйгээр) авч шалгасан: "
         f"z-score {f(zm)}; H1 тест {int(h1m['significant'].sum())}/{len(h1m)} p < 0.05",
         "Дууссан", links("data/labels/manual_labels.csv", "src/fetch_daily_counts.py",
                          "reports/baseline_metrics_manual.csv", c=C13)],
        [f"Amazon симуляц: {len(sims)} бүтээгдэхүүнд {sims['duration_days'].min()}–{sims['duration_days'].max()} хоногийн "
         f"довтолгоо нэмсэн (нийт {int(sims['n_injected'].sum()):,} хуурамч 1 одтой үнэлгээ). Ижил baseline: "
         f"z-score {f(za)}; Isolation Forest {f(ia)}; H1 тест {int(h1a['significant'].sum())}/{len(h1a)} p < 0.05",
         "Дууссан", links("src/simulate.py", "data/labels/amazon_sim_bombs.csv", "reports/baseline_metrics_amazon.csv",
                          c=C13)],
        ["Веб апп (Streamlit, саналын 14–15-р долоо хоногийн ажлыг эрт эхлүүлсэн): хэрэглэгч Steam тоглоомын нэр эсвэл "
         "App ID оруулахад Steam-ээс өгөгдөл шууд татаж довтолгооны өдрийг илрүүлнэ; судалгааны үр дүн, арга зүйн хуудастай",
         "Дууссан", f"{APP_URL}; " + links("app/streamlit_app.py", "src/detector.py", c=C13_APP)],
    ]
    members = [
        ["Б.Энх-Амгалан", "Тоглоомын жагсаалт өргөжүүлэх, Helldivers 2-ийн гар шошго, Amazon симуляц, веб апп", ""],
        ["Г.Давааням", "Baseline загвар (z-score, Isolation Forest), суурийн сайжруулалт, H1 шалгалт, үнэлгээ", ""],
    ]
    problems = [
        ["Эхний z-score (v1)-ийн recall маш бага (0.10): довтолгоо олон хоног үргэлжилдэг тул эхний өдрүүдийн өсөлт "
         "«өмнөх 30 хоног»-ийн суурьт орж, дараагийн өдрүүдийн z утгыг бууруулж байсан", "Их",
         "Суурийг өмнөх 7 хоногийг алгасаж тооцож, дундаж/стандарт хазайлтын оронд медиан/MAD ашигласан (v2): "
         f"F1 {z1.f1:.2f} → {z2.f1:.2f}. Шинжилгээг 4-р шат (загварчлал)-аас 3-р шат (өгөгдөл бэлтгэх) руу буцаж хийсэн",
         "Үгүй"],
        [f"Илрүүлэлтийн recall ({z2.recall:.2f}–{i2.recall:.2f}) H1-ийн 0.70 зорилтоос доогуур: урт (ROME II, 51 хоног) "
         "довтолгооны сүүлийн өдрүүдэд тоо хэвийн түвшинд ойртдог", "Дунд",
         "14-р долоо хоногт Random Forest / Logistic Regression ангилагчид олон онцлог (текст, шүүмжлэгч, өмнөх өдрүүдийн "
         "төлөв) өгч, тоглоомоор бүлэглэсэн GroupKFold-оор сургана", "Үгүй"],
        [f"Amazon-д z-score {int(za.n_pred):,} хуурамч дохио өгсөн (precision {za.precision:.2f}): бүтээгдэхүүнүүд өдөрт 1–2 "
         "үнэлгээ авдаг тул бага тоон дээр z-score тогтворгүй", "Дунд",
         "Өдрийн хамгийн бага үнэлгээний босго (веб апп-д нэмсэн) болон ангилагч загвараар шийднэ; энгийн дүрэм өөр "
         "платформд ерөнхийлөгдөхгүй гэдгийг эцсийн тайланд хязгаарлалт болгон тусгана", "Үгүй"],
        ["Helldivers 2-ийн довтолгооны хугацаанд 400 мянга гаруй үнэлгээ байгаа тул бүтнээр нь татахад хэт удаан", "Бага",
         "API-ийн query_summary-аас өдөр тутмын нийт ба сөрөг үнэлгээний тоог өдөрт 1 хүсэлтээр авсан", "Үгүй"],
        ["Веб апп-ыг олон хүн зэрэг ашиглавал Steam-ийн түлхүүргүй API-ийн хязгаарт (HTTP 429) хүрч болзошгүй", "Бага",
         "Өдөр тутмын хариуг 24 цаг кэшлэх, 429 үед хүлээж дахин оролдох; хугацааг 180 хоногоор хязгаарласан", "Үгүй"],
    ]
    plan = [
        [f"Шинээр олдсон Valve эпизодуудын өмнө, дараах 60 хоногийн үнэлгээг татаж, өдрийн онцлог ба baseline-ийг "
         f"{n_eps} эпизод дээр дахин тооцох", "Б.Энх-Амгалан", "data/processed/daily_features.csv, reports/baseline_metrics.csv"],
        ["Random Forest / Logistic Regression ангилагч: тоглоомоор бүлэглэсэн GroupKFold (сургалтад ороогүй тоглоом дээр "
         "шалгана); тоглоом бүрийн precision / recall / F1", "Г.Давааням", "src/train.py, reports/classifier_metrics.csv"],
        ["H2 шалгах: ΔF1 = (текст, тоглосон хугацаа, шүүмжлэгчийн онцлогтой загварын F1) − (зөвхөн тоо, сөрөг хувьтай "
         "загварын F1); H2: ΔF1 ≥ 0.05", "Г.Давааням", "reports/h2_ablation.csv"],
        ["Amazon симуляц дээр ангилагчийн ерөнхийшлийг шалгах (Steam дээр сургаад Amazon дээр турших)", "Г.Давааням",
         "reports/classifier_metrics_amazon.csv"],
        ["Веб апп-ын судалгааны хэсгийг шинэ үр дүнгээр шинэчлэх; эцсийн тайлангийн өгөгдөл, апп-ын хэсгийн ноорог",
         "Б.Энх-Амгалан", f"{APP_URL}, тайлангийн ноорог"],
    ]
    return stage, done, members, problems, plan


if WEEK == "13":
    stage, done, members, problems, plan = week13()
elif WEEK == "11":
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
