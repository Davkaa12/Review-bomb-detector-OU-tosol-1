"""Хяналттай ангилагч (Logistic Regression, Random Forest) ба H2-ийн шалгалт.

Оролт:  data/processed/daily_features.parquet  (+ manual_daily_counts.parquet — гар шошготой тест)
Гаралт: reports/classifier_metrics.csv        — нэгтгэсэн (out-of-fold) precision/recall/F1
        reports/classifier_per_game.csv       — тоглоом бүрийн (fold бүрийн) F1
        reports/h2_delta_f1.csv               — H2: бүтэн онцлог − зөвхөн тоо/сөрөг хувь
        reports/classifier_start_error.csv    — довтолгооны эхлэлийн алдаа (өдөр)
        reports/classifier_importance.csv     — RF-ийн онцлогийн ач холбогдол (permutation)
        reports/classifier_metrics_manual.csv — Helldivers 2 (Valve тэмдэглээгүй) дээрх тест
        data/processed/classifier_predictions.parquet

Үнэлгээ: тоглоомоор бүлэглэсэн cross-validation (GroupKFold = leave-one-game-out),
  өөрөөр хэлбэл загвар тухайн тоглоомыг сургалтад огт хараагүй байхад таамаглана.

H2: Тоглосон хугацаа, текстийн урт/ижил төстэй байдал, шүүмжлэгчийн мета-өгөгдлийг нэмэхэд
    F1 нь зөвхөн тоо, сөрөг хувьд суурилсан загвараас >= 0.05-аар өснө.

Тоглоом бүрийн түвшин өөр (жишээ нь тоглосон хугацааны медиан) тул зан төлөвийн онцлог бүрийн
хувьд тухайн тоглоомын өмнөх WIN хоногийн медианаас зөрүүг (d_*) нэмж тооцно — detector.py-ийн
z-score-той ижил цонх (өнөөдрөөс GAP хоног алгасна).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_score, recall_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from baseline import episodes, start_error
from detector import GAP, WIN

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"

H2_MIN_GAIN = 0.05
THRESHOLD = 0.5

BASE = ["log_n", "neg_share", "z_n_reviews", "z_neg_share"]
# зан төлөвийн онцлог; log-оор хувиргах нь (баруун тийш хазайсан тархалттай)
BEHAVIOR = ["playtime_med_h", "short_play_share", "len_med", "short_text_share",
            "new_reviewer_share", "author_reviews_med", "free_share", "english_share", "text_sim"]
LOG_COLS = {"playtime_med_h", "len_med", "author_reviews_med"}
FEATURE_SETS = {
    "base": BASE,
    "full": BASE + BEHAVIOR + [f"d_{c}" for c in BEHAVIOR],
}


def add_relative(d: pd.DataFrame) -> pd.DataFrame:
    """d_<col> = өнөөдрийн утга − тухайн тоглоомын [t-GAP-WIN, t-GAP-1] өдрүүдийн медиан."""
    parts = []
    for _, x in d.sort_values("date").groupby("appid"):
        x = x.copy()
        for c in BEHAVIOR:
            v = np.log1p(x[c]) if c in LOG_COLS else x[c]
            base = v.shift(GAP + 1).rolling(WIN, min_periods=7).median()
            x[f"d_{c}"] = v - base
        parts.append(x)
    return pd.concat(parts, ignore_index=True)


def models() -> dict:
    return {
        "LogReg": lambda: make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                        LogisticRegression(class_weight="balanced", C=1.0, max_iter=2000)),
        "RandomForest": lambda: make_pipeline(SimpleImputer(strategy="median"),
                                              RandomForestClassifier(n_estimators=500, min_samples_leaf=3,
                                                                     class_weight="balanced_subsample",
                                                                     random_state=0, n_jobs=-1)),
    }


def scores(y, p) -> dict:
    return {"precision": precision_score(y, p, zero_division=0),
            "recall": recall_score(y, p, zero_division=0),
            "f1": f1_score(y, p, zero_division=0)}


def main() -> None:
    d = pd.read_parquet(PROC / "daily_features.parquet")
    d = add_relative(d)
    d = d.dropna(subset=["z_n_reviews", "z_neg_share"]).reset_index(drop=True)  # baseline-тэй ижил 624 өдөр
    y, groups = d["is_bomb_day"].to_numpy(), d["appid"].to_numpy()
    cv = GroupKFold(n_splits=d["appid"].nunique())

    metrics, per_game, se = [], [], []
    for mname, make in models().items():
        for fset, cols in FEATURE_SETS.items():
            col = f"pred_{mname}_{fset}"
            proba = np.zeros(len(d))
            for tr, te in cv.split(d, y, groups):
                m = make().fit(d.loc[tr, cols], y[tr])
                proba[te] = m.predict_proba(d.loc[te, cols])[:, 1]
            d[f"proba_{mname}_{fset}"] = proba
            d[col] = (proba >= THRESHOLD).astype(int)
            metrics.append({"model": mname, "features": fset, "n_features": len(cols),
                            **scores(y, d[col]), "n_pred": int(d[col].sum()), "n_true": int(y.sum()),
                            "n_days": len(d)})
            for appid, x in d.groupby("appid"):
                per_game.append({"model": mname, "features": fset, "appid": appid,
                                 "n_true": int(x["is_bomb_day"].sum()), **scores(x["is_bomb_day"], x[col])})
            se.append(start_error(d, episodes(d), col))

    m = pd.DataFrame(metrics).round(3)
    pg = pd.DataFrame(per_game).round(3)
    se = pd.concat(se)

    # H2: ΔF1 = full − base (нэгтгэсэн ба тоглоом бүрээр)
    h2 = []
    for mname in models():
        f = m.set_index(["model", "features"]).loc[mname, "f1"]
        g = pg[pg["model"] == mname].pivot(index="appid", columns="features", values="f1")
        dg = g["full"] - g["base"]
        h2.append({"model": mname, "f1_base": f["base"], "f1_full": f["full"],
                   "delta_f1": round(f["full"] - f["base"], 3),
                   "games_improved": int((dg > 0).sum()), "games_worse": int((dg < 0).sum()),
                   "n_games": len(dg), "h2_supported": f["full"] - f["base"] >= H2_MIN_GAIN})
    h2 = pd.DataFrame(h2)

    # Ач холбогдол: бүх Steam өгөгдөл дээр сургасан RF (full), permutation (F1-ээр)
    cols = FEATURE_SETS["full"]
    rf = models()["RandomForest"]().fit(d[cols], y)
    pi = permutation_importance(rf, d[cols], y, scoring="f1", n_repeats=20, random_state=0, n_jobs=-1)
    imp = (pd.DataFrame({"feature": cols, "importance_mean": pi.importances_mean, "importance_std": pi.importances_std})
           .sort_values("importance_mean", ascending=False).round(4))

    # Helldivers 2 (Valve тэмдэглээгүй): зөвхөн тоо/сөрөг хувь байгаа тул base загварыг бүх Steam дээр сургаад шалгана
    man = pd.read_parquet(PROC / "manual_daily_counts.parquet").dropna(subset=["z_n_reviews", "z_neg_share"])
    man_rows = []
    for mname, make in models().items():
        mm = make().fit(d[BASE], y)
        p = (mm.predict_proba(man[BASE])[:, 1] >= THRESHOLD).astype(int)
        man_rows.append({"model": mname, "features": "base", **scores(man["is_bomb_day"], p),
                         "n_pred": int(p.sum()), "n_true": int(man["is_bomb_day"].sum()), "n_days": len(man)})
    man_m = pd.DataFrame(man_rows).round(3)

    REPORTS.mkdir(exist_ok=True)
    m.to_csv(REPORTS / "classifier_metrics.csv", index=False)
    pg.to_csv(REPORTS / "classifier_per_game.csv", index=False)
    h2.to_csv(REPORTS / "h2_delta_f1.csv", index=False)
    se.to_csv(REPORTS / "classifier_start_error.csv", index=False)
    imp.to_csv(REPORTS / "classifier_importance.csv", index=False)
    man_m.to_csv(REPORTS / "classifier_metrics_manual.csv", index=False)
    keep = ["appid", "date", "is_bomb_day"] + [c for c in d.columns if c.startswith(("pred_", "proba_"))]
    d[keep].to_parquet(PROC / "classifier_predictions.parquet", index=False)

    pd.set_option("display.width", 200)
    print("Leave-one-game-out (out-of-fold):")
    print(m.to_string(index=False))
    print("\nТоглоом бүрийн F1:")
    print(pg.pivot_table(index="appid", columns=["model", "features"], values="f1").to_string())
    print(f"\nH2 (ΔF1 >= {H2_MIN_GAIN}):")
    print(h2.to_string(index=False))
    print("\nДовтолгооны эхлэлийн алдаа (өдөр):")
    print(se.pivot_table(index=["appid", "episode_start"], columns="method", values="start_error_days").to_string())
    print("\nОнцлогийн ач холбогдол (RF full, permutation ΔF1), эхний 10:")
    print(imp.head(10).to_string(index=False))
    print("\nHelldivers 2 (гар шошго):")
    print(man_m.to_string(index=False))


if __name__ == "__main__":
    main()
