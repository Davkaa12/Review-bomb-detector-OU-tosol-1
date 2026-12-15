"""Дурын бүтээгдэхүүний үнэлгээний өгөгдлөөс довтолгоог илрүүлж, «бодит» үнэлгээг гаргана.

Хэрэглэгч өөрийн өгөгдлийг (CSV / Excel / JSON) оруулна. Хамгийн багадаа огноо ба үнэлгээ
(од, оноо эсвэл эерэг/сөрөг) гэсэн хоёр багана хэрэгтэй; текст, хэрэглэгчийн ID байвал давхардлыг илүү
сайн цэвэрлэнэ.

Дараалал:
  read_any  -> guess_columns -> clean -> daily -> analyze -> true_rating
  1. clean:   огноо/үнэлгээг задлах, буруу мөр ба давхардлыг хасах, үнэлгээг 0..1 хэмжээс руу шилжүүлэх
              (сөрөг = 0.25-аас бага буюу тэнцүү, жишээ нь 1–2 од; эерэг = 0.75-аас их буюу тэнцүү, жишээ нь 4–5 од);
  2. daily:   өдөр бүрийн үнэлгээний тоо, сөрөг хувь, дундаж оноо (үнэлгээгүй өдрийг 0-ээр нөхнө);
  3. analyze: detector.py-ийн робаст z-score дүрэм + Steam дээр сурсан Random Forest (extension/model.js);
  4. true_rating: довтолгоо гэж илэрсэн өдрүүдийн үнэлгээг хасаад дахин тооцсон оноо.

Ажиллуулах (CLI):  python src/rating_check.py <файл> [--date col] [--rating col] [--text col] [--user col]
"""
from __future__ import annotations

import argparse
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from detector import GAP, WIN, Z_N, Z_NEG, robust_z, windows

ROOT = Path(__file__).resolve().parents[1]
MODEL_JS = ROOT / "extension" / "model.js"

NEG_MAX, POS_MIN = 0.25, 0.75      # 0..1 хэмжээс дээрх сөрөг/эерэг хил
MIN_HISTORY_DAYS = WIN + GAP        # суурь тооцоход хэрэгтэй хамгийн бага түүх
DEFAULT_MIN_REVIEWS = 5             # цөөн үнэлгээтэй өдөрт хуурамч дохио гарахаас сэргийлнэ

# ------------------------------------------------------------------ оролт


def read_any(src, name: str | None = None) -> pd.DataFrame:
    """CSV (таслал, цэг таслал, tab), Excel, JSON, JSON Lines файл уншина. src = зам эсвэл bytes/файл объект."""
    name = (name or str(getattr(src, "name", src))).lower()
    data = src.read() if hasattr(src, "read") else Path(src).read_bytes()
    if name.endswith((".xlsx", ".xls")):
        return pd.read_excel(io.BytesIO(data))
    if name.endswith((".jsonl", ".ndjson")):
        return pd.read_json(io.BytesIO(data), lines=True)
    if name.endswith(".json"):
        try:
            return pd.read_json(io.BytesIO(data))
        except ValueError:
            return pd.read_json(io.BytesIO(data), lines=True)
    if name.endswith(".parquet"):
        return pd.read_parquet(io.BytesIO(data))
    for enc in ("utf-8-sig", "cp1251", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    return pd.read_csv(io.StringIO(text), sep=None, engine="python")


_HINTS = {
    "date": ["date", "time", "timestamp", "created", "posted", "огноо", "өдөр", "on", "at"],
    "rating": ["rating", "score", "stars", "star", "overall", "voted_up", "recommended", "recommend",
               "үнэлгээ", "оноо", "од", "санал", "grade", "rate", "vote", "sentiment", "label"],
    "text": ["review", "text", "comment", "body", "content", "сэтгэгдэл", "текст", "message"],
    "user": ["user", "author", "reviewer", "customer", "steamid", "хэрэглэгч", "account", "id"],
}


def guess_columns(df: pd.DataFrame) -> dict[str, str | None]:
    """Баганын нэр болон агуулгаар огноо, үнэлгээ, текст, хэрэглэгчийн баганыг таамаглана."""
    cols = list(df.columns)
    low = {c: re.sub(r"[^a-zа-яөү0-9]", "", str(c).lower()) for c in cols}
    out: dict[str, str | None] = {}
    used: set[str] = set()

    def score(c: str, role: str) -> float:
        s = 0.0
        for i, h in enumerate(_HINTS[role]):
            if low[c] == h:
                s = max(s, 10 - i * 0.1)
            elif len(h) > 2 and h in low[c]:
                s = max(s, 5 - i * 0.1)
        x = df[c].dropna().head(200)
        if x.empty:
            return s - 5
        if role == "date":
            if pd.api.types.is_datetime64_any_dtype(x):
                s += 6
            elif x.dtype == object and pd.to_datetime(x.astype(str), errors="coerce", format="mixed").notna().mean() > .8:
                s += 4
        if role == "rating":
            num = pd.to_numeric(x, errors="coerce") if x.dtype != bool else x.astype(int)
            if num.notna().mean() > .9 and num.nunique() <= 11:
                s += 4
            elif x.astype(str).str.strip().str.lower().isin(_BOOL.keys()).mean() > .9:
                s += 4
        if role == "text" and x.dtype == object and x.astype(str).str.len().median() > 20:
            s += 4
        return s

    for role in ["date", "rating", "text", "user"]:
        best = max((c for c in cols if c not in used), key=lambda c: score(c, role), default=None)
        if best is not None and score(best, role) >= 4:
            out[role] = best
            used.add(best)
        else:
            out[role] = None
    return out


# ------------------------------------------------------------------ цэвэрлэгээ

@dataclass
class Scale:
    kind: str          # "binary" | "stars"
    lo: float
    hi: float

    def label(self) -> str:
        return "эерэг / сөрөг" if self.kind == "binary" else f"{self.lo:g}–{self.hi:g} оноо"

    def to_orig(self, s: float) -> float:
        return self.lo + s * (self.hi - self.lo)


_BOOL = {"true": 1, "false": 0, "yes": 1, "no": 0, "1": 1, "0": 0, "y": 1, "n": 0,
         "positive": 1, "negative": 0, "pos": 1, "neg": 0, "recommended": 1, "not recommended": 0,
         "up": 1, "down": 0, "like": 1, "dislike": 0, "тийм": 1, "үгүй": 0, "эерэг": 1, "сөрөг": 0}


def parse_rating(s: pd.Series) -> tuple[pd.Series, Scale]:
    """Үнэлгээг тоо болгоод хэмжээсийг тодорхойлно. Буцаах: 0..1 оноо, хэмжээс."""
    if s.dtype == bool:
        return s.astype(float), Scale("binary", 0, 1)
    num = pd.to_numeric(s, errors="coerce")
    if num.notna().mean() < 0.5:   # текст хэлбэрийн (Recommended / Not recommended г.м.)
        num = s.astype(str).str.strip().str.lower().map(_BOOL)
        return num.astype(float), Scale("binary", 0, 1)
    # "4.5/5", "4 stars" гэх мэт
    if num.notna().mean() < 0.95 and s.dtype == object:
        num = pd.to_numeric(s.astype(str).str.extract(r"(-?\d+(?:[.,]\d+)?)")[0].str.replace(",", "."), errors="coerce")
    vals = num.dropna()
    lo, hi = float(vals.min()), float(vals.max())
    uniq = set(vals.unique())
    if uniq <= {0, 1}:
        return num, Scale("binary", 0, 1)
    # нийтлэг хэмжээсийг сонгоно (өгөгдөлд хамгийн их/бага утга байхгүй байж болно)
    for a, b in [(1, 5), (0, 5), (1, 10), (0, 10), (0, 100), (1, 100)]:
        if lo >= a and hi <= b and (hi > b / 2):
            lo, hi = a, b
            break
    return ((num - lo) / (hi - lo)).clip(0, 1), Scale("stars", lo, hi)


@dataclass
class CleanReport:
    n_in: int = 0
    dropped: dict[str, int] = field(default_factory=dict)
    n_out: int = 0
    scale: str = ""
    first: str = ""
    last: str = ""
    warnings: list[str] = field(default_factory=list)

    def table(self) -> pd.DataFrame:
        rows = [("Оруулсан мөр", self.n_in)] + [(f"Хассан: {k}", v) for k, v in self.dropped.items()] \
            + [("Цэвэр мөр", self.n_out)]
        return pd.DataFrame(rows, columns=["Алхам", "Мөр"])


def _parse_dates(s: pd.Series) -> pd.Series:
    if not pd.api.types.is_datetime64_any_dtype(s) and not pd.api.types.is_numeric_dtype(s):
        num = pd.to_numeric(s, errors="coerce")
        if num.notna().mean() > 0.9 and num.median() > 1e8:   # текст болон хадгалагдсан unix timestamp
            s = num
    if pd.api.types.is_datetime64_any_dtype(s):
        d = s
    elif pd.api.types.is_numeric_dtype(s):
        v = pd.to_numeric(s, errors="coerce")
        med = v.median()
        unit = "ms" if med > 1e11 else "s"   # unix timestamp (секунд эсвэл миллисекунд)
        d = pd.to_datetime(v, unit=unit, errors="coerce", utc=True)
    else:
        d = pd.to_datetime(s.astype(str), errors="coerce", format="mixed", utc=True)
    if getattr(d.dt, "tz", None) is not None:
        d = d.dt.tz_convert("UTC").dt.tz_localize(None)
    return d.dt.normalize()


def clean(df: pd.DataFrame, date_col: str, rating_col: str, text_col: str | None = None,
          user_col: str | None = None) -> tuple[pd.DataFrame, Scale, CleanReport]:
    """Хэрэглэхэд бэлэн цэвэр хүснэгт: date, score (0..1), rating (анхны хэмжээс), neg, pos, [text, user]."""
    rep = CleanReport(n_in=len(df))
    x = pd.DataFrame({"date": _parse_dates(df[date_col])})
    x["score"], scale = parse_rating(df[rating_col])
    if text_col:
        x["text"] = df[text_col].fillna("").astype(str).str.strip()
    if user_col:
        x["user"] = df[user_col].astype(str).str.strip()

    def drop(mask: pd.Series, why: str) -> None:
        nonlocal x
        k = int(mask.sum())
        if k:
            rep.dropped[why] = rep.dropped.get(why, 0) + k
            x = x[~mask]

    drop(x["date"].isna(), "огноо уншигдаагүй")
    drop(x["score"].isna(), "үнэлгээ уншигдаагүй")
    now = pd.Timestamp.now().normalize()
    drop((x["date"] > now + pd.Timedelta(days=1)) | (x["date"] < pd.Timestamp("1995-01-01")), "огноо боломжгүй")
    if user_col:
        # нэг хэрэглэгч нэг бүтээгдэхүүнд нэг л үнэлгээ — хамгийн сүүлийнхийг үлдээнэ
        drop(x.duplicated(["user"], keep="last") & (x["user"] != "") & (x["user"].str.lower() != "nan"),
             "нэг хэрэглэгчийн давхар үнэлгээ")
    if text_col:
        drop(x.duplicated(["date", "score", "text"]) & (x["text"].str.len() > 0), "яг ижил мөр (огноо, оноо, текст)")
    elif not user_col:
        pass  # текст, хэрэглэгчгүй бол ижил өдөр ижил оноо нь хэвийн — хасахгүй

    x = x.sort_values("date").reset_index(drop=True)
    x["rating"] = scale.to_orig(x["score"]) if scale.kind == "stars" else x["score"]
    x["neg"] = x["score"] <= NEG_MAX
    x["pos"] = x["score"] >= POS_MIN
    rep.n_out, rep.scale = len(x), scale.label()
    if len(x):
        rep.first, rep.last = str(x["date"].min().date()), str(x["date"].max().date())
        span = (x["date"].max() - x["date"].min()).days + 1
        if span < MIN_HISTORY_DAYS + 7:
            rep.warnings.append(f"Хугацаа {span} хоног — суурь тооцоход дор хаяж {MIN_HISTORY_DAYS + 7} хоног хэрэгтэй.")
        per_day = len(x) / span
        if per_day < 3:
            rep.warnings.append(f"Өдөрт дунджаар {per_day:.1f} үнэлгээ — цөөн тул зөвхөн том довтолгоо илэрнэ.")
    return x, scale, rep


# ------------------------------------------------------------------ өдрийн цуваа ба илрүүлэлт

def daily(x: pd.DataFrame) -> pd.DataFrame:
    g = x.groupby("date")
    d = pd.DataFrame({"n_reviews": g.size(), "n_neg": g["neg"].sum(), "mean_score": g["score"].mean()})
    full = pd.date_range(d.index.min(), d.index.max(), freq="D")
    d = d.reindex(full).rename_axis("date").reset_index()
    d[["n_reviews", "n_neg"]] = d[["n_reviews", "n_neg"]].fillna(0).astype(int)
    d["neg_share"] = np.where(d["n_reviews"] > 0, d["n_neg"] / d["n_reviews"].where(d["n_reviews"] > 0), np.nan)
    return d


class Forest:
    """extension/model.js-д экспортолсон Random Forest-ийг numpy-гаар ажиллуулна (sklearn шаардлагагүй)."""

    def __init__(self, path: Path = MODEL_JS):
        txt = path.read_text(encoding="utf-8")
        m = json.loads(txt[txt.index("{"): txt.rindex("}") + 1])
        self.features, self.threshold, self.cv = m["features"], m["threshold"], m["cv"]
        self.impute = np.array([m["impute"][f] for f in self.features])
        self.trees = [{k: np.asarray(t[k]) for k in "ftlrv"} for t in m["trees"]]

    def proba(self, X: np.ndarray) -> np.ndarray:
        X = np.where(np.isnan(X), self.impute, X)
        out = np.zeros(len(X))
        rows = np.arange(len(X))
        for t in self.trees:
            node = np.zeros(len(X), dtype=int)
            for _ in range(64):  # модны гүн
                f = t["f"][node]
                inner = f >= 0
                if not inner.any():
                    break
                go_left = X[rows, np.maximum(f, 0)] <= t["t"][node]
                node = np.where(inner, np.where(go_left, t["l"][node], t["r"][node]), node)
            out += t["v"][node]
        return out / len(self.trees)


_FOREST: Forest | None = None


def forest() -> Forest:
    global _FOREST
    if _FOREST is None:
        _FOREST = Forest()
    return _FOREST


def count_tests(x: pd.DataFrame, win: int = WIN, gap: int = GAP) -> pd.DataFrame:
    """Цөөн тоонд тохирох тест (өдөрт хэдхэн үнэлгээтэй бүтээгдэхүүнд z-score тогтворгүй байдаг).

    Суурь цонх нь robust_z-тэй ижил: [t-gap-win, t-gap-1].
      p_pois  = P(сөрөг үнэлгээний тоо >= ажигласан | Poisson(суурийн өдрийн дундаж сөрөг тоо)) — сөрөг үнэлгээ огцом олширсон уу;
      p_binom = P(сөрөг >= ажигласан | Binomial(n, суурийн сөрөг хувь))                        — сөрөг хувь өссөн үү.
    Суурийн хувийг (сөрөг+1)/(нийт+2)-оор зөөлрүүлнэ; дундаж сөрөг тоог 1/win-ээс багагүй гэж үзнэ.
    """
    from scipy.stats import binom, poisson

    n, k = x["n_reviews"].astype(float), x["n_neg"].astype(float)
    sn = n.shift(gap + 1).rolling(win, min_periods=7)
    sk = k.shift(gap + 1).rolling(win, min_periods=7)
    n_sum, k_sum, cnt = sn.sum(), sk.sum(), sn.count()
    lam = (k_sum / cnt).clip(lower=1 / win)
    p0 = (k_sum + 1) / (n_sum + 2)
    x["p_pois"] = np.where(cnt.notna() & (cnt > 0), poisson.sf(k - 1, lam), np.nan)
    x["p_binom"] = np.where(cnt.notna() & (cnt > 0), binom.sf(k - 1, n, p0), np.nan)
    x["base_neg_per_day"], x["base_neg_share"] = lam, p0
    return x


ALPHA_POIS, ALPHA_BINOM = 1e-4, 1e-3   # олон өдөр шалгадаг тул хатуу босго
MIN_NEG = 3


def analyze(d: pd.DataFrame, min_reviews: int = DEFAULT_MIN_REVIEWS, z_n: float = Z_N, z_neg: float = Z_NEG,
            method: str = "auto") -> pd.DataFrame:
    """Бүх онооны багана (z, p_rf, p_pois, p_binom) тооцоод flags()-аар тэмдэглэнэ."""
    x = count_tests(robust_z(d))
    m = forest()
    ok = x["z_n_reviews"].notna() & x["z_neg_share"].notna()
    x["p_rf"] = np.where(ok, m.proba(x[m.features].to_numpy(dtype=float)), np.nan)
    return flags(x, method=method, min_reviews=min_reviews, z_n=z_n, z_neg=z_neg)


def pick_method(x: pd.DataFrame) -> str:
    """Өдрийн медиан үнэлгээ 20-оос их бол (Steam шиг) z-score+RF, цөөн бол тоон тест."""
    med = x.loc[x["n_reviews"] > 0, "n_reviews"].median()
    return "zrf" if med >= 20 else "count"


METHODS = {
    "auto": "Автомат (өгөгдлийн хэмжээгээр сонгоно)",
    "count": "Тоон тест (Poisson + binomial) — цөөн үнэлгээтэй",
    "zrf": "z-score ба Random Forest — олон үнэлгээтэй (Steam)",
    "z": "Зөвхөн z-score дүрэм",
    "rf": "Зөвхөн Random Forest",
}


def flags(x: pd.DataFrame, method: str = "auto", min_reviews: int = DEFAULT_MIN_REVIEWS, z_n: float = Z_N,
          z_neg: float = Z_NEG, alpha_pois: float = ALPHA_POIS, alpha_binom: float = ALPHA_BINOM,
          min_neg: int = MIN_NEG) -> pd.DataFrame:
    """flag_z, flag_rf, flag_count ба flag (сонгосон арга) баганыг нэмнэ. Өдрийн үнэлгээ min_reviews-ээс цөөн бол тэмдэглэхгүй."""
    enough = x["n_reviews"] >= min_reviews
    x["flag_z"] = ((x["z_n_reviews"] > z_n) & (x["z_neg_share"] > z_neg) & enough).astype(int)
    # RF нь Steam-ийн өдөрт олон зуун үнэлгээтэй өгөгдөл дээр сурсан тул сөрөг хувь өссөн байхыг нэмж шаардана
    x["flag_rf"] = ((x["p_rf"] >= forest().threshold) & enough & (x["z_neg_share"] > 0)).astype(int)
    x["flag_count"] = ((x["p_pois"] < alpha_pois) & (x["p_binom"] < alpha_binom) & (x["n_neg"] >= min_neg)
                       & enough).astype(int)
    if method == "auto":
        method = pick_method(x)
    x.attrs["method"] = method
    x["flag"] = {"z": x["flag_z"], "rf": x["flag_rf"], "count": x["flag_count"],
                 "zrf": x["flag_z"] | x["flag_rf"]}[method]
    return x


def episodes(x: pd.DataFrame, flag: str = "flag") -> pd.DataFrame:
    w = windows(x["date"], x[flag])
    if w.empty:
        return pd.DataFrame(columns=["start", "end", "days", "n_reviews", "neg_share", "base_neg_share"])
    rows = []
    for r in w.itertuples():
        s = x[(x["date"] >= pd.Timestamp(r.start)) & (x["date"] <= pd.Timestamp(r.end))]
        n = int(s["n_reviews"].sum())
        base = s["base_neg_share"].iloc[0] if "base_neg_share" in s else np.nan
        rows.append({"start": r.start, "end": r.end, "days": r.days, "n_reviews": n,
                     "neg_share": s["n_neg"].sum() / n if n else np.nan, "base_neg_share": base})
    return pd.DataFrame(rows)


@dataclass
class TrueRating:
    raw_mean: float
    adj_mean: float
    raw_pos: float
    adj_pos: float
    n_raw: int
    n_removed: int
    n_flag_days: int


def true_rating(reviews: pd.DataFrame, x: pd.DataFrame, flag: str = "flag", start=None, end=None) -> TrueRating:
    """Илэрсэн довтолгооны өдрүүдийн үнэлгээг хасаад дундаж оноо ба эерэг хувийг дахин тооцно.

    start/end өгвөл зөвхөн тэр хугацааны үнэлгээгээр тооцно (жишээ нь сүүлийн 90 хоног).
    """
    r = reviews
    if start is not None:
        r = r[r["date"] >= pd.Timestamp(start)]
    if end is not None:
        r = r[r["date"] <= pd.Timestamp(end)]
    bad = set(x.loc[x[flag] == 1, "date"])
    keep = ~r["date"].isin(bad)
    k = r[keep]
    nan = float("nan")
    return TrueRating(raw_mean=float(r["score"].mean()) if len(r) else nan,
                      adj_mean=float(k["score"].mean()) if len(k) else nan,
                      raw_pos=float(r["pos"].mean()) if len(r) else nan,
                      adj_pos=float(k["pos"].mean()) if len(k) else nan,
                      n_raw=len(r), n_removed=int((~keep).sum()), n_flag_days=int(r.loc[~keep, "date"].nunique()))


def run(df: pd.DataFrame, cols: dict[str, str | None], **kw) -> dict:
    missing = [k for k in ("date", "rating") if not cols.get(k)]
    if missing:
        raise ValueError(f"Багана сонгогдоогүй: {', '.join(missing)}")
    reviews, scale, rep = clean(df, cols["date"], cols["rating"], cols.get("text"), cols.get("user"))
    if reviews.empty:
        return {"reviews": reviews, "scale": scale, "report": rep}
    x = analyze(daily(reviews), **kw)
    return {"reviews": reviews, "scale": scale, "report": rep, "days": x,
            "episodes": episodes(x), "rating": true_rating(reviews, x)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    for c in ["date", "rating", "text", "user"]:
        ap.add_argument(f"--{c}")
    ap.add_argument("--method", default="auto", choices=list(METHODS))
    ap.add_argument("--min-reviews", type=int, default=DEFAULT_MIN_REVIEWS)
    a = ap.parse_args()
    df = read_any(a.file)
    cols = guess_columns(df)
    cols.update({k: v for k, v in vars(a).items() if k in cols and v})
    print("баганууд:", cols)
    out = run(df, cols, method=a.method, min_reviews=a.min_reviews)
    rep, sc = out["report"], out["scale"]
    print(rep.table().to_string(index=False))
    print(f"хэмжээс: {rep.scale} | {rep.first} – {rep.last}")
    for w in rep.warnings:
        print("  !", w)
    if "rating" in out:
        t = out["rating"]
        if sc.kind == "stars":
            print(f"дундаж оноо: {sc.to_orig(t.raw_mean):.2f} -> {sc.to_orig(t.adj_mean):.2f}")
        print(f"эерэг хувь:  {t.raw_pos:.1%} -> {t.adj_pos:.1%}  (хассан {t.n_removed} үнэлгээ, {t.n_flag_days} өдөр)")
        print(out["episodes"].to_string(index=False) if len(out["episodes"]) else "довтолгоо илрээгүй")


if __name__ == "__main__":
    main()
