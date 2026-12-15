"""Dashboard (веб апп)-д зориулсан цэвэр хүснэгтүүд (CSV, UTF-8 BOM) үүсгэнэ.

Оролт:  data/processed/*.parquet, reports/*.csv, games.csv, data/labels/*.csv
Гаралт: dashboard/
  dim_item.csv     — тоглоом / бүтээгдэхүүн (item_id, нэр, эх сурвалж)
  fact_daily.csv   — item × өдөр: тоо, сөрөг хувь, онцлог, z-score, шошго, загварын таамаг, үр дүнгийн ангилал
  metrics.csv      — арга × өгөгдөл: precision, recall, F1
  h1_tests.csv     — Mann–Whitney U тестүүд
  episodes.csv     — довтолгооны эпизод бүр ба эхлэлийн алдаа
  summary.csv      — гол тоонууд (картанд)

Ажиллуулах: python src/export_dashboard.py
"""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
REP = ROOT / "reports"
OUT = ROOT / "dashboard"
AMAZON_PAD = 60  # Amazon: симуляцийн довтолгооны ±60 хоногийг л оруулна

SRC_STEAM = "Steam (Valve шошго)"
SRC_MANUAL = "Steam (гар шошго)"
SRC_AMAZON = "Amazon (симуляц)"


def outcome(truth: pd.Series, pred: pd.Series) -> pd.Series:
    return pd.Series(np.select(
        [(truth == 1) & (pred == 1), (truth == 0) & (pred == 1), (truth == 1) & (pred == 0)],
        ["Зөв илрүүлсэн", "Хуурамч дохио", "Алдсан довтолгоо"], "Хэвийн"), index=truth.index)


def count_preds(fact: pd.DataFrame) -> pd.Series:
    """rating_check.py-ийн тоон тест (Poisson + binomial)-ийг item бүрийн өдрийн цуваанд ажиллуулна."""
    import rating_check as rc
    out = pd.Series(0, index=fact.index)
    for _, x in fact.groupby(["source", "item_id"]):
        d = x.sort_values("date")
        d = d.assign(n_neg=(d["n_reviews"] * d["neg_share"].fillna(0)).round())
        t = rc.count_tests(d.copy())
        flag = ((t["p_pois"] < rc.ALPHA_POIS) & (t["p_binom"] < rc.ALPHA_BINOM) & (t["n_neg"] >= rc.MIN_NEG)
                & (t["n_reviews"] >= rc.DEFAULT_MIN_REVIEWS))
        out.loc[d.index] = flag.astype(int).to_numpy()
    return out


def save(df: pd.DataFrame, name: str) -> None:
    df.to_csv(OUT / name, index=False, encoding="utf-8-sig", float_format="%.4f")
    print(f"{name:16s} {len(df):>7,} мөр")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    names = {r["appid"]: r["name"] for r in csv.DictReader((ROOT / "games.csv").open(encoding="utf-8"))}

    # ---- fact_daily ----
    steam = pd.read_parquet(PROC / "daily_features.parquet")
    steam = steam.merge(pd.read_parquet(PROC / "baseline_predictions.parquet")[["appid", "date", "pred_z", "pred_if"]],
                        on=["appid", "date"], how="left")
    steam["source"] = SRC_STEAM

    man = pd.read_parquet(PROC / "manual_daily_counts.parquet")
    man = man.merge(pd.read_parquet(PROC / "baseline_predictions_manual.parquet")[["appid", "date", "pred_z", "pred_if"]],
                    on=["appid", "date"], how="left")
    man["source"] = SRC_MANUAL
    for d in (steam, man):
        d["item_id"] = d["appid"].astype(str)

    amz = pd.read_parquet(PROC / "amazon_daily_features.parquet")
    bombs = pd.read_csv(ROOT / "data/labels/amazon_sim_bombs.csv", parse_dates=["start", "end"])
    keep = []
    for b in bombs.itertuples():
        m = (amz["parent_asin"] == b.parent_asin) & amz["date"].between(
            b.start - pd.Timedelta(days=AMAZON_PAD), b.end + pd.Timedelta(days=AMAZON_PAD))
        keep.append(amz[m])
    amz = pd.concat(keep).drop_duplicates(["parent_asin", "date"])
    amz = amz.merge(pd.read_parquet(PROC / "baseline_predictions_amazon.parquet")[["parent_asin", "date", "pred_z", "pred_if"]],
                    on=["parent_asin", "date"], how="left")
    amz["item_id"] = amz["parent_asin"]
    amz["source"] = SRC_AMAZON

    # Random Forest (base) — тоглоомоор бүлэглэсэн CV-ийн out-of-fold таамаг (зөвхөн Valve шошготой Steam)
    rf = pd.read_parquet(PROC / "classifier_predictions.parquet")[["appid", "date", "pred_RandomForest_base"]]
    steam = steam.merge(rf.rename(columns={"pred_RandomForest_base": "pred_rf"}), on=["appid", "date"], how="left")

    cols = ["item_id", "source", "date", "n_reviews", "neg_share", "playtime_med_h", "len_med", "new_reviewer_share",
            "text_sim", "z_n_reviews", "z_neg_share", "is_bomb_day", "pred_z", "pred_if", "pred_rf"]
    fact = pd.concat([x.reindex(columns=cols) for x in (steam, man, amz)], ignore_index=True)
    fact["pred_count"] = count_preds(fact)
    fact["date"] = pd.to_datetime(fact["date"]).dt.date
    for c in ["pred_z", "pred_if", "pred_rf", "pred_count", "is_bomb_day"]:
        fact[c] = fact[c].fillna(0).astype(int)
    fact["n_reviews"] = fact["n_reviews"].fillna(0).astype(int)
    # графикт өнгөөр ялгахад: довтолгооны / хэвийн өдрийн тоог тусад нь
    fact["n_bomb"] = np.where(fact["is_bomb_day"] == 1, fact["n_reviews"], np.nan)
    fact["n_normal"] = np.where(fact["is_bomb_day"] == 0, fact["n_reviews"], np.nan)
    fact["outcome_z"] = outcome(fact["is_bomb_day"], fact["pred_z"])
    fact["outcome_if"] = outcome(fact["is_bomb_day"], fact["pred_if"])
    save(fact, "fact_daily.csv")

    # ---- dim_item ----
    cats = pd.read_parquet(PROC / "amazon_reviews.parquet", columns=["parent_asin", "category"]).drop_duplicates()
    cat = dict(zip(cats["parent_asin"], cats["category"]))
    items = fact[["item_id", "source"]].drop_duplicates()
    items["name"] = [names.get(i, f"{cat.get(i, 'Amazon')} · {i}") if s != SRC_AMAZON else f"{cat.get(i, 'Amazon')} · {i}"
                     for i, s in zip(items["item_id"], items["source"])]
    items["platform"] = np.where(items["source"] == SRC_AMAZON, "Amazon", "Steam")
    save(items.sort_values(["source", "name"]), "dim_item.csv")

    # ---- metrics ----
    mets = []
    for f, src, ver in [("baseline_metrics_v1.csv", SRC_STEAM, "v1"), ("baseline_metrics.csv", SRC_STEAM, "v2"),
                        ("baseline_metrics_manual.csv", SRC_MANUAL, "v2"), ("baseline_metrics_amazon.csv", SRC_AMAZON, "v2")]:
        m = pd.read_csv(REP / f)
        m["method"] = np.where(m["method"].str.startswith("z-score"), "z-score", "Isolation Forest")
        m["source"], m["version"] = src, ver
        mets.append(m)
    cm = pd.read_csv(REP / "classifier_metrics.csv")
    cm["method"] = np.where(cm["model"] == "RandomForest", "Random Forest", "Logistic Regression") + " (" + cm["features"] + ")"
    cm["source"], cm["version"] = SRC_STEAM, "v2"
    mets.append(cm)
    # тоон тест — fact_daily дээрх таамгаас (суурь цонх бүрдсэн өдрүүд)
    for src in [SRC_STEAM, SRC_MANUAL]:
        f = fact[(fact["source"] == src) & fact["z_n_reviews"].notna()]
        tp = int(((f["pred_count"] == 1) & (f["is_bomb_day"] == 1)).sum())
        npred, ntrue = int(f["pred_count"].sum()), int(f["is_bomb_day"].sum())
        p, r = tp / max(npred, 1), tp / max(ntrue, 1)
        mets.append(pd.DataFrame([{"source": src, "version": "v2", "method": "Тоон тест (Poisson + binomial)",
                                   "precision": p, "recall": r, "f1": 2 * p * r / (p + r) if p + r else 0,
                                   "n_pred": npred, "n_true": ntrue, "n_days": len(f)}]))
    # Amazon: 200 бүтээгдэхүүний бүх хугацаан дээрх эцсээс эцэс хүртэлх үнэлгээ (eval_rating_check.py)
    rca = pd.read_csv(REP / "rating_check_amazon.csv")
    a = rca[rca["setting"] == "auto"].iloc[0]
    mets.append(pd.DataFrame([{"source": SRC_AMAZON, "version": "v2", "method": "Тоон тест (Poisson + binomial)",
                               "precision": a["precision"], "recall": a["recall"], "f1": a["f1"]}]))
    save(pd.concat(mets)[["source", "version", "method", "precision", "recall", "f1", "n_pred", "n_true", "n_days"]],
         "metrics.csv")

    # ---- h1 ----
    h1s = []
    for f, src in [("h1_mannwhitney.csv", SRC_STEAM), ("h1_mannwhitney_manual.csv", SRC_MANUAL),
                   ("h1_mannwhitney_amazon.csv", SRC_AMAZON)]:
        h = pd.read_csv(REP / f).rename(columns={"appid": "item_id"})
        h["item_id"] = h["item_id"].astype(str)
        h["source"] = src
        h["feature"] = h["feature"].map({"n_reviews": "Үнэлгээний тоо", "neg_share": "Сөрөг хувь"})
        h["significant"] = np.where(h["significant"], "Тийм (p<0.05)", "Үгүй")
        h1s.append(h)
    save(pd.concat(h1s)[["source", "item_id", "episode_start", "feature", "bomb_median", "prev30_median", "U",
                         "p_value", "significant"]], "h1_tests.csv")

    # ---- episodes ----
    eps = []
    for f, src in [("episode_start_error.csv", SRC_STEAM), ("episode_start_error_manual.csv", SRC_MANUAL),
                   ("episode_start_error_amazon.csv", SRC_AMAZON)]:
        e = pd.read_csv(REP / f).rename(columns={"appid": "item_id"})
        e["item_id"] = e["item_id"].astype(str)
        e = (e.drop_duplicates(["item_id", "episode_start", "method"])
             .set_index(["item_id", "episode_start", "method"])["start_error_days"].unstack().reset_index())
        e = e.rename(columns={"pred_z": "start_error_z", "pred_if": "start_error_if"})
        e["source"] = src
        eps.append(e)
    eps = pd.concat(eps, ignore_index=True)
    eps["detected_z"] = np.where(eps["start_error_z"].notna(), "Тийм", "Үгүй")
    eps["detected_if"] = np.where(eps["start_error_if"].notna(), "Тийм", "Үгүй")
    save(eps[["source", "item_id", "episode_start", "start_error_z", "start_error_if", "detected_z", "detected_if"]],
         "episodes.csv")

    # ---- summary ----
    scan = pd.read_csv(ROOT / "data/labels/scan_summary.csv")
    raw = pd.read_parquet(PROC / "steam_reviews.parquet", columns=["is_offtopic"])
    summ = [
        ("Шалгасан Steam тоглоом", scan["appid"].nunique()),
        ("Valve-ийн шошготой тоглоом", scan.loc[scan["month"].notna(), "appid"].nunique()),
        ("Steam довтолгооны эпизод (Valve)", int((eps["source"] == SRC_STEAM).sum())),
        ("Татсан Steam үнэлгээ", len(raw)),
        ("Valve-ийн довтолгооны үнэлгээ", int(raw["is_offtopic"].sum())),
        ("Amazon симуляцийн довтолгоо", len(bombs)),
    ]
    save(pd.DataFrame(summ, columns=["metric", "value"]), "summary.csv")


if __name__ == "__main__":
    main()
