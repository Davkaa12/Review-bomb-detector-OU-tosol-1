"""Review Bomb Detector — веб апп.

Ажиллуулах:  streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import rating_check as rc  # noqa: E402
import steam_api  # noqa: E402
from detector import GAP, WIN, Z_N, Z_NEG, detect, robust_z, windows  # noqa: E402

DASH = ROOT / "dashboard"
RED, GRAY, GREEN, ORANGE, BLUE = "#D64545", "#B0B7C3", "#2E9E5B", "#F2A33A", "#3B6FD8"
steam_api.MIN_INTERVAL = 0.3

st.set_page_config(page_title="Review Bomb Detector", page_icon="💣", layout="wide")


# ---------------------------------------------------------------- Steam
@st.cache_data(ttl=3600, show_spinner=False)
def search_games(term: str) -> list[dict]:
    r = requests.get("https://store.steampowered.com/api/storesearch/",
                     params={"term": term, "l": "english", "cc": "US"}, timeout=15)
    r.raise_for_status()
    return [{"appid": it["id"], "name": it["name"]} for it in r.json().get("items", [])]


@st.cache_data(ttl=24 * 3600, show_spinner=False, max_entries=20_000)
def day_query(appid: int, day: date, with_valve: bool) -> dict:
    """Нэг өдрийн үнэлгээний тоо, сөрөг хувь (+ Valve-ийн off-topic хувь)."""
    s = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())
    qs = steam_api.get_reviews(appid, include_offtopic=True, start=s, end=s + 86399,
                               num_per_page=1).get("query_summary", {})
    n, neg = int(qs.get("total_reviews", 0)), int(qs.get("total_negative", 0))
    row = {"date": pd.Timestamp(day), "n_reviews": n, "neg_share": neg / n if n else float("nan")}
    if with_valve:
        n_f = steam_api.count_reviews(appid, s, s + 86399, include_offtopic=False) if n else 0
        row["valve_offtopic_share"] = (n - n_f) / n if n else 0.0
    return row


def daily_counts(appid: int, start: date, end: date, with_valve: bool) -> pd.DataFrame:
    days = [d.date() for d in pd.date_range(start, end, freq="D")]
    bar = st.progress(0.0, text="Steam-ээс өгөгдөл татаж байна...")
    rows = []
    for i, d in enumerate(days):
        rows.append(day_query(appid, d, with_valve))
        bar.progress((i + 1) / len(days), text=f"Steam-ээс өгөгдөл татаж байна... {d} ({i + 1}/{len(days)})")
    bar.empty()
    return pd.DataFrame(rows)


def timeseries_fig(x: pd.DataFrame, flag_col: str, truth_col: str | None = None) -> go.Figure:
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.62, 0.38], vertical_spacing=0.06,
                        subplot_titles=("Өдрийн үнэлгээний тоо", "Сөрөг үнэлгээний хувь"))
    flagged = x[flag_col] == 1
    fig.add_bar(x=x["date"], y=x["n_reviews"].where(~flagged), name="Хэвийн өдөр", marker_color=GRAY, row=1, col=1)
    fig.add_bar(x=x["date"], y=x["n_reviews"].where(flagged), name="Илрүүлсэн довтолгоо", marker_color=RED, row=1, col=1)
    fig.add_scatter(x=x["date"], y=x["neg_share"], mode="lines", name="Сөрөг хувь", line_color=BLUE, row=2, col=1)
    if truth_col and truth_col in x and x[truth_col].sum() > 0:
        for d in x.loc[x[truth_col] == 1, "date"]:
            fig.add_vrect(x0=d - pd.Timedelta(hours=12), x1=d + pd.Timedelta(hours=12),
                          fillcolor=ORANGE, opacity=0.18, line_width=0)
        fig.add_scatter(x=[None], y=[None], mode="markers", marker=dict(color=ORANGE, size=12, symbol="square"),
                        name="Valve тэмдэглэсэн өдөр")
    fig.update_layout(barmode="stack", height=560, legend=dict(orientation="h", y=1.08), margin=dict(t=60, b=20))
    fig.update_yaxes(tickformat=".0%", range=[0, 1], row=2, col=1)
    return fig


# ---------------------------------------------------------------- Tab 1
def tab_check() -> None:
    st.subheader("Steam тоглоом шалгах")
    st.caption("Тоглоомын нэр эсвэл Steam App ID оруулж, тухайн хугацаанд review bomb болсон эсэхийг шалгана.")

    c1, c2 = st.columns([2, 1])
    term = c1.text_input("Тоглоомын нэр эсвэл App ID", value="Borderlands 2")
    appid, name = None, None
    if term.strip().isdigit():
        appid, name = int(term.strip()), f"App {term.strip()}"
    elif term.strip():
        try:
            res = search_games(term.strip())
        except requests.RequestException:
            res = []
            st.error("Steam-ийн хайлт ажилласангүй. App ID-гаар оролдоно уу.")
        if res:
            pick = c2.selectbox("Олдсон тоглоом", res, format_func=lambda g: f"{g['name']} ({g['appid']})")
            appid, name = pick["appid"], pick["name"]
        elif term.strip():
            c2.warning("Тоглоом олдсонгүй")

    c3, c4, c5 = st.columns(3)
    end = c3.date_input("Дуусах өдөр", value=date(2019, 5, 15) if term == "Borderlands 2" else date.today(),
                        max_value=date.today())
    span = c4.slider("Хугацаа (хоног)", 30, 180, 90, step=15)
    min_rev = c5.number_input("Өдрийн хамгийн бага үнэлгээ", 0, 10_000, 20,
                              help="Цөөн үнэлгээтэй өдрүүдэд хуурамч дохио гарахаас сэргийлнэ")
    with st.expander("Нарийвчилсан тохиргоо"):
        a1, a2, a3 = st.columns(3)
        z_n = a1.slider("z (үнэлгээний тоо) босго", 1.0, 6.0, Z_N, 0.5)
        z_neg = a2.slider("z (сөрөг хувь) босго", 1.0, 6.0, Z_NEG, 0.5)
        with_valve = a3.checkbox("Valve-ийн тэмдэглэгээтэй харьцуулах", value=True,
                                 help="Хүсэлтийн тоо 2 дахин өснө (удаан)")

    start = end - timedelta(days=span - 1)
    fetch_start = start - timedelta(days=WIN + GAP)  # суурь тооцоход өмнөх өгөгдөл хэрэгтэй
    n_req = (end - fetch_start).days + 1
    st.caption(f"Суурь тооцоход {WIN + GAP} хоногийн өмнөх өгөгдөл нэмж татна: ~{n_req * (2 if with_valve else 1)} хүсэлт, "
               f"~{n_req * (2 if with_valve else 1) * 0.6 / 60:.0f}–{n_req * (2 if with_valve else 1) / 60:.0f} минут.")

    if not st.button("Шалгах", type="primary", disabled=appid is None):
        return
    try:
        raw = daily_counts(appid, fetch_start, end, with_valve)
    except Exception as e:  # сүлжээ, rate limit
        st.error(f"Өгөгдөл татаж чадсангүй: {e}")
        return
    if raw["n_reviews"].sum() == 0:
        st.warning("Энэ хугацаанд үнэлгээ алга.")
        return

    x = robust_z(raw)
    x["flag"] = detect(x, z_n, z_neg, min_rev)
    if with_valve:
        x["valve"] = (x["valve_offtopic_share"] >= 0.5).astype(int)
    x = x[x["date"] >= pd.Timestamp(start)]
    win = windows(x["date"], x["flag"])

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Нийт үнэлгээ", f"{int(x['n_reviews'].sum()):,}")
    m2.metric("Дундаж сөрөг хувь", f"{x['neg_share'].mean():.0%}")
    m3.metric("Илрүүлсэн довтолгооны өдөр", int(x["flag"].sum()))
    if with_valve:
        m4.metric("Valve тэмдэглэсэн өдөр", int(x["valve"].sum()))

    if win.empty:
        st.success(f"**{name}**: {start} – {end} хооронд review bomb илрээгүй.")
    else:
        st.error(f"**{name}**: {len(win)} сэжигтэй довтолгооны цонх илэрлээ.")
        st.dataframe(win.rename(columns={"start": "Эхэлсэн", "end": "Дууссан", "days": "Хоног"}), hide_index=True)

    st.plotly_chart(timeseries_fig(x, "flag", "valve" if with_valve else None), width="stretch")
    with st.expander("Өдрийн өгөгдөл"):
        st.dataframe(x[["date", "n_reviews", "neg_share", "z_n_reviews", "z_neg_share", "flag"]
                       + (["valve_offtopic_share"] if with_valve else [])].round(3), hide_index=True)
    st.download_button("CSV татах", x.to_csv(index=False).encode("utf-8-sig"), f"review_bomb_{appid}.csv")


# ---------------------------------------------------------------- Tab: өөрийн өгөгдөл
SAMPLE = ROOT / "data" / "sample" / "amazon_beauty_sample.csv"


@st.cache_data(show_spinner=False)
def _read_upload(data: bytes, name: str) -> pd.DataFrame:
    return rc.read_any(__import__("io").BytesIO(data), name)


@st.cache_data(show_spinner=False)
def _analyze(df: pd.DataFrame, cols: tuple, method: str, min_reviews: int) -> dict:
    return rc.run(df, dict(cols), method=method, min_reviews=min_reviews)


def tab_upload() -> None:
    st.subheader("Өөрийн өгөгдлөөр бодит үнэлгээг гаргах")
    st.caption("Ямар ч бүтээгдэхүүний (апп, тоглоом, бараа, ресторан...) үнэлгээний файлыг оруулна. Систем өгөгдлийг "
               "цэвэрлэж, зохион байгуулалттай довтолгоо болсон өдрүүдийг илрүүлээд, тэдгээрийг хассан бодит үнэлгээг тооцно.")
    c1, c2 = st.columns([3, 1])
    up = c1.file_uploader("CSV, Excel эсвэл JSON файл", type=["csv", "tsv", "txt", "xlsx", "xls", "json", "jsonl"],
                          help="Хамгийн багадаа огноо ба үнэлгээ (од, оноо эсвэл эерэг/сөрөг) гэсэн 2 багана хэрэгтэй. "
                               "Сэтгэгдэл, хэрэглэгчийн ID байвал давхардлыг илүү сайн цэвэрлэнэ.")
    use_sample = c2.toggle("Жишээ өгөгдөл", value=up is None,
                           help="Amazon Reviews 2023-ын гоо сайхны бараа, симуляциар 8 хоногийн довтолгоо нэмсэн")
    if up is not None and not use_sample:
        try:
            df = _read_upload(up.getvalue(), up.name)
        except Exception as e:
            st.error(f"Файл уншиж чадсангүй: {e}")
            return
        fname = up.name
    elif use_sample:
        df, fname = pd.read_csv(SAMPLE), SAMPLE.name
    else:
        return
    if df.empty:
        st.warning("Файл хоосон байна.")
        return

    st.markdown(f"**{fname}** — {len(df):,} мөр, {df.shape[1]} багана")
    with st.expander("Түүхий өгөгдлийн эхний мөрүүд"):
        st.dataframe(df.head(20), hide_index=True)

    st.markdown("##### 1. Багана тааруулах")
    guess = rc.guess_columns(df)
    opts = [None] + list(df.columns)
    lab = {"date": "Огноо *", "rating": "Үнэлгээ *", "text": "Сэтгэгдэл (заавал биш)", "user": "Хэрэглэгч (заавал биш)"}
    cc = st.columns(4)
    cols = {k: cc[i].selectbox(lab[k], opts, index=opts.index(guess[k]) if guess[k] in opts else 0,
                               format_func=lambda v: "— сонгоогүй —" if v is None else str(v), key=f"col_{k}")
            for i, k in enumerate(lab)}
    if not cols["date"] or not cols["rating"]:
        st.info("Огноо ба үнэлгээний баганыг сонгоно уу.")
        return

    with st.expander("Илрүүлэлтийн тохиргоо"):
        a1, a2 = st.columns(2)
        method = a1.selectbox("Арга", list(rc.METHODS), format_func=rc.METHODS.get)
        min_rev = a2.number_input("Өдрийн хамгийн бага үнэлгээ", 0, 10_000, rc.DEFAULT_MIN_REVIEWS,
                                  help="Үүнээс цөөн үнэлгээтэй өдрийг довтолгоо гэж тэмдэглэхгүй")

    try:
        out = _analyze(df, tuple(cols.items()), method, int(min_rev))
    except Exception as e:
        st.error(f"Боловсруулж чадсангүй: {e}")
        return
    rep, scale, reviews = out["report"], out["scale"], out["reviews"]

    st.markdown("##### 2. Цэвэрлэгээ")
    k1, k2 = st.columns([1, 2])
    k1.dataframe(rep.table(), hide_index=True)
    k2.markdown(f"- Үнэлгээний хэмжээс: **{rep.scale}** (сөрөг ≤ {rc.NEG_MAX:.0%}, эерэг ≥ {rc.POS_MIN:.0%} "
                f"хэмжээсийн дотор)\n- Хугацаа: **{rep.first} – {rep.last}**")
    for w in rep.warnings:
        k2.warning(w)
    if reviews.empty:
        st.error("Цэвэрлэгээний дараа мөр үлдсэнгүй — баганын сонголтоо шалгана уу.")
        return

    x, ep = out["days"], out["episodes"]
    used = x.attrs.get("method", method)
    st.markdown("##### 3. Довтолгоо ба бодит үнэлгээ")
    d0, d1 = x["date"].min().date(), x["date"].max().date()
    period = st.date_input("Үнэлгээ тооцох хугацаа", value=(d0, d1), min_value=d0, max_value=d1,
                           help="Бүх хугацаа эсвэл сүүлийн үе (жишээ нь довтолгооны орчмын сар)")
    p0, p1 = (period if isinstance(period, (list, tuple)) and len(period) == 2 else (d0, d1))
    t = rc.true_rating(reviews, x, start=p0, end=p1)

    m1, m2, m3, m4 = st.columns(4)
    if scale.kind == "stars":
        raw, adj = scale.to_orig(t.raw_mean), scale.to_orig(t.adj_mean)
        m1.metric("Харагдаж буй дундаж оноо", f"{raw:.2f}")
        m2.metric("Бодит дундаж оноо", f"{adj:.2f}", f"{adj - raw:+.2f}")
    m3.metric("Эерэг үнэлгээний хувь (бодит)", f"{t.adj_pos:.1%}", f"{(t.adj_pos - t.raw_pos) * 100:+.1f} нэгж",
              help=f"Харагдаж буй: {t.raw_pos:.1%}")
    m4.metric("Хассан үнэлгээ", f"{t.n_removed:,}", f"{t.n_flag_days} өдөр", delta_color="off")

    if ep.empty:
        st.success("Довтолгоо илрээгүй — харагдаж буй үнэлгээ бодит үнэлгээтэй ижил.")
    else:
        st.error(f"{len(ep)} сэжигтэй довтолгоо илэрлээ (арга: {rc.METHODS.get(used, used)}).")
        st.dataframe(ep.rename(columns={"start": "Эхэлсэн", "end": "Дууссан", "days": "Хоног", "n_reviews": "Үнэлгээ",
                                        "neg_share": "Сөрөг хувь", "base_neg_share": "Хэвийн үеийн сөрөг хувь"}),
                     hide_index=True, column_config={c: st.column_config.NumberColumn(format="percent")
                                                     for c in ["Сөрөг хувь", "Хэвийн үеийн сөрөг хувь"]})
    xp = x[(x["date"] >= pd.Timestamp(p0)) & (x["date"] <= pd.Timestamp(p1))]
    st.plotly_chart(timeseries_fig(xp, "flag"), width="stretch")
    st.caption("Илрүүлэлт нь «сэжигтэй» гэсэн дохио: жинхэнэ олон нийтийн шүүмжлэл (чанарын асуудал г.м.) ч ижил "
               "хэлбэртэй харагдаж болно. Шийдвэр гаргахаас өмнө тухайн өдрүүдийн сэтгэгдлийг шалгана уу.")

    st.markdown("##### 4. Татах")
    flagged = set(x.loc[x["flag"] == 1, "date"])
    clean_out = reviews.assign(attack_day=reviews["date"].isin(flagged).astype(int))
    b1, b2, b3 = st.columns(3)
    b1.download_button("Цэвэр өгөгдөл (бүгд, тэмдэглэгээтэй)", clean_out.to_csv(index=False).encode("utf-8-sig"),
                       "cleaned_reviews.csv")
    b2.download_button("Довтолгоогүй өгөгдөл", clean_out[clean_out["attack_day"] == 0].to_csv(index=False)
                       .encode("utf-8-sig"), "true_reviews.csv")
    keep = ["date", "n_reviews", "n_neg", "neg_share", "mean_score", "z_n_reviews", "z_neg_share", "p_rf",
            "p_pois", "p_binom", "flag"]
    b3.download_button("Өдрийн шинжилгээ", x[keep].to_csv(index=False).encode("utf-8-sig"), "daily_analysis.csv")


# ---------------------------------------------------------------- Tab 2
@st.cache_data
def load_dash() -> dict[str, pd.DataFrame]:
    return {n: pd.read_csv(DASH / f"{n}.csv", encoding="utf-8-sig")
            for n in ["fact_daily", "dim_item", "metrics", "h1_tests", "episodes", "summary"]}


def tab_research() -> None:
    st.subheader("Судалгааны үр дүн")
    if not (DASH / "fact_daily.csv").exists():
        st.info("dashboard/*.csv алга. `python src/export_dashboard.py` ажиллуулна уу.")
        return
    D = load_dash()
    cols = st.columns(len(D["summary"]))
    for c, r in zip(cols, D["summary"].itertuples()):
        c.metric(r.metric, f"{int(r.value):,}")

    st.markdown("#### Довтолгоо ба илрүүлэлт")
    items = D["dim_item"]
    s1, s2, s3 = st.columns([1, 2, 1])
    src = s1.selectbox("Өгөгдөл", items["source"].unique())
    it = s2.selectbox("Тоглоом / бүтээгдэхүүн", items[items["source"] == src].itertuples(),
                      format_func=lambda r: r.name)
    method = s3.radio("Арга", ["z-score", "Isolation Forest"], horizontal=True)
    f = D["fact_daily"]
    x = f[f["item_id"].astype(str) == str(it.item_id)].copy()
    x["date"] = pd.to_datetime(x["date"])
    col = "pred_z" if method == "z-score" else "pred_if"
    st.plotly_chart(timeseries_fig(x.sort_values("date"), col, "is_bomb_day"), width="stretch")
    tp = int(((x[col] == 1) & (x["is_bomb_day"] == 1)).sum())
    fp = int(((x[col] == 1) & (x["is_bomb_day"] == 0)).sum())
    fn = int(((x[col] == 0) & (x["is_bomb_day"] == 1)).sum())
    p = tp / (tp + fp) if tp + fp else 0
    r = tp / (tp + fn) if tp + fn else 0
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Precision", f"{p:.2f}")
    k2.metric("Recall", f"{r:.2f}")
    k3.metric("F1", f"{2 * p * r / (p + r) if p + r else 0:.2f}")
    k4.metric("Хуурамч дохио", fp)
    st.caption("Улбар шар дэвсгэр = Valve (эсвэл гар шошго / симуляц)-ийн довтолгооны өдөр, улаан багана = загварын илрүүлсэн өдөр.")

    st.markdown("#### Загварын харьцуулалт")
    m = D["metrics"]
    ver = st.radio("Хувилбар", ["v2", "v1"], horizontal=True,
                   help="v1: өмнөх 30 хоногийн дундаж/стандарт хазайлт; v2: 7 хоног алгассан медиан/MAD")
    mv = m[m["version"] == ver]
    fig = go.Figure()
    for metric, color in [("precision", BLUE), ("recall", ORANGE), ("f1", GREEN)]:
        fig.add_bar(x=[f"{s}<br>{me}" for s, me in zip(mv["source"], mv["method"])], y=mv[metric],
                    name=metric.capitalize(), marker_color=color)
    fig.update_layout(barmode="group", height=400, yaxis_range=[0, 1], legend=dict(orientation="h", y=1.1))
    st.plotly_chart(fig, width="stretch")
    st.dataframe(m, hide_index=True)

    st.markdown("#### H1: довтолгооны өдөр vs өмнөх 30 хоног (Mann–Whitney U)")
    h = D["h1_tests"].merge(items[["item_id", "name"]].astype(str), on="item_id", how="left")
    hs = st.selectbox("Өгөгдөл ", h["source"].unique())
    hh = h[h["source"] == hs]
    st.metric("p < 0.05 тест", f"{(hh['significant'].str.startswith('Тийм')).sum()} / {len(hh)}")
    st.dataframe(hh[["name", "episode_start", "feature", "bomb_median", "prev30_median", "p_value", "significant"]],
                 hide_index=True)


# ---------------------------------------------------------------- Tab 3
def tab_about() -> None:
    st.subheader("Арга зүй")
    st.markdown(f"""
**Review bomb** — богино хугацаанд зохион байгуулалттайгаар олон сөрөг үнэлгээ оруулж, оноог зориудаар унагах үзэгдэл.

**Өгөгдөл.** Steam-ийн албан ёсны `IUserReviewsService/GetAppReviews` API (түлхүүргүй). Өдөр бүрийн үнэлгээний тоо
ба сөрөг үнэлгээний хувийг `query_summary`-аас авна.

**Илрүүлэгч (z-score v2).** Өдөр бүрийг өөрийн «хэвийн» түвшинтэй харьцуулна:
- суурь = {GAP} хоногийг алгасаад түүнээс өмнөх {WIN} хоногийн **медиан** ба **MAD** (гажилтад тэсвэртэй);
- `z_n` = log(1 + үнэлгээний тоо)-ийн хазайлт, `z_neg` = сөрөг хувийн хазайлт;
- **довтолгооны өдөр** = `z_n > {Z_N}` ба `z_neg > {Z_NEG}` (хоёулаа зэрэг өссөн).

Хямдрал, шинэчлэлтээр үнэлгээ олширсон ч сөрөг хувь өсөөгүй бол довтолгоо гэж үзэхгүй.

**Өөрийн өгөгдөл (дурын бүтээгдэхүүн).** Оруулсан файлыг цэвэрлэж (буруу огноо/оноо, давхар үнэлгээ), үнэлгээг
0..1 хэмжээс рүү шилжүүлнэ (сөрөг ≤ 0.25, эерэг ≥ 0.75). Өдөрт олон үнэлгээтэй бол z-score + Random Forest, цөөн бол
**тоон тест**: сөрөг үнэлгээний тоо Poisson-оор (p < 1e-4), сөрөг хувь Binomial-аар (p < 1e-3) суурьтайгаа харьцуулахад
хэт их байх. Довтолгооны өдрүүдийг хасаад **бодит үнэлгээг** тооцно. Amazon симуляц дээр F1 = 0.70 (40 довтолгооноос 34).

**Шалгалт.** Valve-ийн «off-topic review activity» тэмдэглэгээг (Steam өөрөө довтолгоо гэж тооцоогүй хугацаа) бодит
шошго болгон харьцуулсан. Valve тэмдэглэгээг `filter_offtopic_activity` шүүлтүүртэй ба шүүлтүүргүй үнэлгээний тооны
зөрүүгээр гаргана.

**Хязгаарлалт.** Илрүүлэлт нь «сэжигтэй» гэсэн дохио бөгөөд жинхэнэ олон нийтийн шүүмжлэл (жишээ нь чанарын
асуудал) ч ижил хэлбэртэй харагдаж болно. Цөөн үнэлгээтэй тоглоомд хуурамч дохио ихсэнэ.

---
Өгөгдлийн ухааны төсөл (F.ITC351), ШУТИС МХТС — Б.Энх-Амгалан, Г.Давааням.
Код: [GitHub](https://github.com/Davkaa12/Review-bomb-detector-OU-tosol-1)
""")


st.title("💣 Review Bomb Detector")
t0, t1, t2, t3 = st.tabs(["📂 Өөрийн өгөгдөл", "🔍 Steam тоглоом шалгах", "📊 Судалгааны үр дүн", "ℹ️ Арга зүй"])
with t0:
    tab_upload()
with t1:
    tab_check()
with t2:
    tab_research()
with t3:
    tab_about()
