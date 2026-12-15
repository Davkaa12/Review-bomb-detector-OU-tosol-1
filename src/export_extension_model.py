"""Chrome extension-д зориулж Random Forest (base, 4 онцлог) загварыг JS руу экспортлоно.

Extension браузер дотор Python-гүй ажилладаг тул модны бүтцийг (босго, хүүхэд зангилаа, навчны магадлал)
JSON болгон extension/model.js-д бичнэ. Файлын хэмжээг багасгахын тулд 100 мод ашиглана (судалгаанд 500).

Мөн:
  * 100 модтой загварыг leave-one-game-out-оор дахин үнэлж, 500 модтойгоос F1 их буураагүйг шалгана;
  * extension/test_vectors.json — Python-ы магадлалыг JS-ийнхтэй тулгах жишээ (extension/test/parity.mjs).

Ажиллуулах: python src/export_extension_model.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import f1_score, precision_score, recall_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline

from classifier import BASE, THRESHOLD
from detector import GAP, WIN, Z_N, Z_NEG

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
EXT = ROOT / "extension"
N_TREES = 100


def make() -> object:
    return make_pipeline(SimpleImputer(strategy="median"),
                         RandomForestClassifier(n_estimators=N_TREES, min_samples_leaf=3,
                                                class_weight="balanced_subsample", random_state=0, n_jobs=-1))


def tree_to_dict(t) -> dict:
    tr = t.tree_
    v = tr.value[:, 0, :]
    p1 = v[:, 1] / v.sum(axis=1)  # навч дахь 1-р ангийн (довтолгоо) жинлэсэн хувь = predict_proba
    leaf = tr.children_left == -1
    return {
        "f": np.where(leaf, -1, tr.feature).tolist(),
        "t": np.where(leaf, 0, tr.threshold).round(9).tolist(),
        "l": tr.children_left.tolist(),
        "r": tr.children_right.tolist(),
        "v": np.where(leaf, p1, 0).round(6).tolist(),
    }


def main() -> None:
    d = pd.read_parquet(PROC / "daily_features.parquet")
    d = d.dropna(subset=["z_n_reviews", "z_neg_share"]).reset_index(drop=True)
    X, y, g = d[BASE], d["is_bomb_day"].to_numpy(), d["appid"].to_numpy()

    proba = np.zeros(len(d))
    for tr, te in GroupKFold(n_splits=d["appid"].nunique()).split(X, y, g):
        proba[te] = make().fit(X.iloc[tr], y[tr]).predict_proba(X.iloc[te])[:, 1]
    # Самбарын дүрэм (detector.js, rating_check.py-тэй ижил): RF магадлал >= босго БА сөрөг хувь хэвийн түвшнээсээ дээш
    # (z_neg_share > 0). Ингэснээр «довтолгоо» гэж тэмдэглэсэн өдрийн сөрөг хувь хэвийнээсээ доогуур байх зөрчил гарахгүй.
    p = ((proba >= THRESHOLD) & (d["z_neg_share"].to_numpy() > 0)).astype(int)
    cv = {"precision": round(precision_score(y, p), 3), "recall": round(recall_score(y, p), 3),
          "f1": round(f1_score(y, p), 3), "n_days": len(d), "n_games": int(d["appid"].nunique())}
    print(f"Leave-one-game-out, RF base, {N_TREES} мод: {cv}")

    model = make().fit(X, y)
    imp, rf = model.named_steps["simpleimputer"], model.named_steps["randomforestclassifier"]
    out = {
        "features": BASE,
        "impute": dict(zip(BASE, imp.statistics_.round(9).tolist())),
        "threshold": THRESHOLD,
        "win": WIN, "gap": GAP, "z_n": Z_N, "z_neg": Z_NEG,
        "cv": cv, "guard": "z_neg_share > 0",
        "trees": [tree_to_dict(t) for t in rf.estimators_],
    }
    EXT.mkdir(exist_ok=True)
    js = ("// Автоматаар үүсгэсэн: python src/export_extension_model.py. Гараар засахгүй.\n"
          "export const MODEL = " + json.dumps(out, separators=(",", ":")) + ";\n")
    (EXT / "model.js").write_text(js, encoding="utf-8")

    # JS-ийн тооцоог шалгах жишээ: NaN-тай мөрүүдийг оруулж импутацийг бас шалгана
    sample = X.sample(200, random_state=1).copy()
    sample.iloc[:5, 1] = np.nan
    vec = [{"x": [None if pd.isna(v) else float(v) for v in row], "p": float(pp)}
           for row, pp in zip(sample.to_numpy(), model.predict_proba(sample)[:, 1])]
    (EXT / "test" ).mkdir(exist_ok=True)
    (EXT / "test" / "test_vectors.json").write_text(json.dumps(vec), encoding="utf-8")
    # z-score-ын тооцоог шалгах: Helldivers 2-ийн өдрийн тоо (fetch_daily_counts.py) ба Python-ы z утга
    man = pd.read_parquet(PROC / "manual_daily_counts.parquet").sort_values("date")
    zvec = [{"date": str(r.date.date()), "n": int(r.n_reviews),
             "neg": int(round(r.neg_share * r.n_reviews)) if r.n_reviews else 0,
             "z_n": None if pd.isna(r.z_n_reviews) else float(r.z_n_reviews),
             "z_neg": None if pd.isna(r.z_neg_share) else float(r.z_neg_share),
             "is_bomb_day": int(r.is_bomb_day)} for r in man.itertuples()]
    (EXT / "test" / "z_vectors.json").write_text(json.dumps(zvec), encoding="utf-8")
    kb = (EXT / "model.js").stat().st_size / 1024
    print(f"-> {EXT / 'model.js'} ({kb:.0f} KB), {len(vec)} шалгах жишээ")


if __name__ == "__main__":
    main()
