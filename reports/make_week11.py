"""DS-2203 долоо хоногийн явцын тайлан (11-р долоо хоног)-г загвараас бөглөнө."""
import copy
import csv
import sys
from pathlib import Path

import docx

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = Path(r"C:\Users\Davaanyam\Downloads\DS-2203 Долоо хоногийн явцын тайлан (загвар).docx")
NAME = "ReviewBombDetector_11-r_doloo_honog.docx"
OUTS = [ROOT / "reports" / NAME, Path(r"C:\Users\Davaanyam\Downloads") / NAME]
REPO = "https://github.com/Davkaa12/Review-bomb-detector-OU-tosol-1"
COMMIT = sys.argv[1] if len(sys.argv) > 1 else None  # нотолгооны commit hash


def blob(path: str) -> str:
    kind = "tree" if path.endswith("/") else "blob"
    return f"{REPO}/{kind}/main/{path.rstrip('/')}"


def commit_link() -> str:
    return f"; commit: {REPO}/commit/{COMMIT}" if COMMIT else ""


# ---- сканы үр дүн ----
rows = list(csv.DictReader((ROOT / "data/labels/scan_summary.csv").open(encoding="utf-8")))
scanned = {r["appid"] for r in rows}
bombs = [r for r in rows if r["month"]]
bomb_games = sorted({r["name"] for r in bombs})
no_bomb = [r["name"] for r in rows if not r["month"]]
n_off = sum(int(r["n_offtopic"]) for r in bombs)
n_total = sum(1 for _ in (ROOT / "games.csv").open(encoding="utf-8")) - 1
scan_done = len(scanned) >= n_total
bomb_days = 0
for p in (ROOT / "data/labels").glob("daily_*.csv"):
    bomb_days += sum(int(r["is_bomb_day"]) for r in csv.DictReader(p.open(encoding="utf-8")))

doc = docx.Document(TEMPLATE)
T = doc.tables
ref_rpr = None
for r in T[0].rows[1].cells[0].paragraphs[0].runs:
    if r._r.rPr is not None:
        ref_rpr = r._r.rPr
        break


def put(cell, text: str) -> None:
    for p in cell.paragraphs[1:]:
        p._p.getparent().remove(p._p)
    p = cell.paragraphs[0]
    for r in list(p.runs):
        r._r.getparent().remove(r._r)
    run = p.add_run(text)
    if ref_rpr is not None:
        run._r.insert(0, copy.deepcopy(ref_rpr))


def fill(table, data: list[list[str]]) -> None:
    while len(table.rows) - 1 < len(data):  # мөр хүрэхгүй бол сүүлийн мөрийг хуулна
        table._tbl.append(copy.deepcopy(table.rows[-1]._tr))
    for i, vals in enumerate(data, start=1):
        for j, v in enumerate(vals):
            put(table.rows[i].cells[j], v)


# 1. Үндсэн мэдээлэл
fill(T[0], [
    ["Багийн нэр / дугаар", "Review Bomb Detector"],
    ["Төслийн нэр", "Review Bomb Detector — үнэлгээний довтолгоог аномали илрүүлэлт ба текст шинжилгээгээр тодорхойлох нь"],
    ["Долоо хоног №", "11"],
    ["Одоогийн CRISP-DM шат", "2. Өгөгдлийн ойлголт (өгөгдөл цуглуулалт)"],
    ["Төлөвлөгөөтэй харьцуулахад", "1 долоо хоног хоцорсон"],
    ["GitHub repo-ийн холбоос", REPO],
])

# 2. Хийсэн ажил
scan_txt = (f"{len(scanned)}/{n_total} тоглоом шалгасан; Valve-ийн тэмдэглэсэн довтолгоо "
            f"{len(bomb_games)} тоглоомд ({', '.join(bomb_games)}), нийт {n_off:,} off-topic үнэлгээ, "
            f"{bomb_days} довтолгооны өдөр илэрсэн")
fill(T[1], [
    ["Steam-ийн шинэ IUserReviewsService/GetAppReviews API-г судалж, татах клиент бичих "
     "(хуучин appreviews хаяг 2026-10-22-нд хаагдсан)", "Дууссан", blob("src/steam_api.py") + commit_link()],
    ["Шошготой довтолгооны жагсаалт: filter_offtopic_activity=true/false-ийн зөрүүгээр "
     "Valve-ийн довтолгооны цонхыг жил→сар→өдрөөр хайх. " + scan_txt,
     "Дууссан" if scan_done else "Хагас",
     f"{blob('src/scan_offtopic.py')}; {blob('data/labels/scan_summary.csv')}; {blob('data/labels/')} (daily_<appid>.csv)"],
    ["Steam түүхий өгөгдөл: довтолгоо ±60 хоногийн бүтэн үнэлгээ татах, үнэлгээ бүрийг "
     "is_offtopic-оор шошголох, steamid-г хэшлэх", "Хагас (скрипт бэлэн; бүрэн татах ажил 12-р долоо хоногт)", blob("src/fetch_reviews.py")],
    ["Amazon Reviews 2023 дэд хэсэг татах", "Эхлээгүй", "—"],
])

# 3. Гишүүдийн оролцоо
fill(T[2], [
    ["Г.Давааням", "Steam API-ийн шинэ аргыг судалсан; steam_api.py, fetch_reviews.py бичсэн; "
     "off-topic шүүлтүүрийн зөрүүгээр өдрийн шошго гаргах аргыг олж, Borderlands 2 дээр баталгаажуулсан "
     "(2019-04-03…14, 7,019 үнэлгээ)", "__ цаг"],
    ["Б.Энх-Амгалан", "Steam-ийн довтолгооны цонхны сканыг (scan_offtopic.py, games.csv) хамтран хийсэн",
     "__ цаг"],
])
for tr in list(T[2].rows)[3:]:
    T[2]._tbl.remove(tr._tr)

# 4. Асуудал ба шийдэл
fill(T[3], [
    ["Steam-ийн хуучин appreviews хаяг 2026-10-22-нд хаагдсан; шинэ API-д num_games_owned талбар байхгүй",
     "Дунд", "IUserReviewsService/GetAppReviews руу шилжсэн; шүүмжлэгчийн туршлагыг num_reviews, playtime-аар орлуулна", "Үгүй"],
    ["Түлхүүргүй хүсэлтийн rate limit бага (HTTP 429), сканнер ба татах үйл ажиллагаа удаан",
     "Дунд", "Хүсэлт хооронд 1с, 429 үед экспоненциал хүлээлт; өдөр бүрийг тусад нь хадгалж тасарвал үргэлжлүүлнэ; "
     "зөвхөн довтолгоо ±60 хоногийг татна", "Үгүй"],
    ["Valve довтолгооны цонх доторх БҮХ үнэлгээг хасдаг тул үнэлгээ түвшинд цонх доторх жинхэнэ шүүмж ч "
     "«довтолгоо» гэж шошгологдоно; мөн хямдралын өдрүүдэд 1–10 ширхэг шуугиант зөрүү гардаг",
     "Дунд", "Шошгыг саналын дагуу өдрийн түвшинд (off-topic хувь ≥ 50%) тодорхойлсон; шуугиант сарыг (хувь < 3%) хассан; "
     "H2-т энэ хязгаарлалтыг тэмдэглэнэ", "Үгүй"],
    [f"Valve бүх довтолгоог тэмдэглэдэггүй: {len(no_bomb)} тоглоомд ({', '.join(no_bomb)}) off-topic "
     "тэмдэглэгээ 0, үүнд мэдээнд гарсан Helldivers 2 (2024-05, PSN шаардлага) ч орно. "
     f"Шошготой тоглоом {len(bomb_games)}, саналд заасан ≥10 довтолгоонд хүрэхгүй байж болзошгүй",
     "Их", "Нэр дэвшигч тоглоомын жагсаалтыг 30+ болгож өргөжүүлэх; Valve тэмдэглээгүй боловч мэдээнд баримтжсан "
     "довтолгоог (Helldivers 2 гэх мэт) огноогоор нь гар аргаар шошголж тусдаа тест болгох", "Тийм — гар шошгыг ground truth-д "
     "нэмэхийг зөвшөөрөх эсэх"],
    ["Amazon өгөгдөл эхлээгүй, өгөгдөл цуглуулалт 11-р долоо хоногт бүрэн дуусахгүй",
     "Дунд", "12-р долоо хоногийн эхний 2 өдөрт Amazon-ийг татаж, цэвэрлэгээг зэрэг эхлүүлнэ", "Үгүй"],
])

# 5. Дараагийн долоо хоног
fill(T[4], [
    ["Илэрсэн бүх довтолгооны ±60 хоногийн Steam үнэлгээг татаж data/processed/steam_reviews.parquet-д нэгтгэх",
     "Б.Энх-Амгалан", "≥10 довтолгооны цонхтой нэгдсэн parquet файл, мөрийн тоо, тоглоом бүрийн хураангуй"],
    ["games.csv-г 30+ нэр дэвшигч тоглоом болгож өргөжүүлэн дахин скан хийх; Valve тэмдэглээгүй "
     "довтолгооны огноог эх сурвалжтай нь manual_labels.csv-д бичих", "Б.Энх-Амгалан, Г.Давааням",
     "≥10 шошготой довтолгооны цонхны жагсаалт"],
    ["Amazon Reviews 2023-ийн 2 ангиллын дэд хэсгийг татаж, өдрөөр нэгтгэх", "Б.Энх-Амгалан",
     "data/processed/amazon_*.parquet"],
    ["Өдрийн онцлогийн хүснэгт гаргах: үнэлгээний тоо, сөрөг хувь, playtime_at_review медиан, review_len медиан, "
     "шинэ шүүмжлэгчийн (num_reviews ≤ 1) хувь", "Г.Давааням", "src/features.py, data/processed/daily_features.parquet"],
    ["EDA notebook: довтолгоо/хэвийн өдрийн 5+ график, Mann–Whitney U-ээр H1-ийн урьдчилсан шалгалт",
     "Г.Давааням", "notebooks/01_eda.ipynb"],
])

for out in OUTS:
    doc.save(out)
    print("saved", out)
print("scan_done:", scan_done, "|", scan_txt)
