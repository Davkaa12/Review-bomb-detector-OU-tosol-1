"""Review Bomb Detector — веб апп.

Ажиллуулах:  streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import io
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app"))
import rating_check as rc  # noqa: E402
import steam_api  # noqa: E402
import ui  # noqa: E402
from detector import GAP, WIN, Z_N, Z_NEG  # noqa: E402

DASH = ROOT / "dashboard"
SAMPLE = ROOT / "data" / "sample" / "amazon_beauty_sample.csv"
GITHUB = "https://github.com/Davkaa12/Review-bomb-detector-OU-tosol-1"
steam_api.MIN_INTERVAL = 0.3

st.set_page_config(page_title="Review Bomb Detector — бодит үнэлгээ", page_icon="🛡️", layout="wide")
ui.inject()
ui.topbar(GITHUB)


def plot(fig) -> None:
    st.plotly_chart(fig, width="stretch", config=ui.PLOT_CONFIG)


def fmt_rating(scale, s: float) -> str:
    return f"{scale.to_orig(s):.2f}" if scale.kind == "stars" else f"{s:.0%}"


def period_filter(x: pd.DataFrame, ep: pd.DataFrame, key: str) -> tuple[date, date]:
    """Огнооны шүүлтүүр — бүх график, тоог нэг дор хамарна (preset + өөрөө сонгох)."""
    d0, d1 = x["date"].min().date(), x["date"].max().date()
    presets = {"Бүх хугацаа": (d0, d1)}
    if not ep.empty:
        a = max(d0, pd.Timestamp(ep["start"].min()).date() - timedelta(days=45))
        b = min(d1, pd.Timestamp(ep["end"].max()).date() + timedelta(days=45))
        presets["Довтолгооны орчим"] = (a, b)
    if (d1 - d0).days > 400:
        presets["Сүүлийн 1 жил"] = (d1 - timedelta(days=364), d1)
    if (d1 - d0).days > 120:
        presets["Сүүлийн 90 хоног"] = (d1 - timedelta(days=89), d1)
    presets["Өөрөө сонгох"] = None
    c1, c2 = st.columns([5, 2], vertical_alignment="bottom")
    choice = c1.segmented_control("Хугацаа", list(presets), default="Бүх хугацаа", key=f"{key}_preset")
    if choice == "Өөрөө сонгох":
        rng = c2.date_input("Огноо", value=(d0, d1), min_value=d0, max_value=d1, key=f"{key}_range",
                            label_visibility="collapsed")
        return tuple(rng) if isinstance(rng, (list, tuple)) and len(rng) == 2 else (d0, d1)
    return presets.get(choice or "Бүх хугацаа")


# ================================================================== Tab 1: өөрийн өгөгдөл
@st.cache_data(show_spinner=False)
def read_upload(data: bytes, name: str) -> pd.DataFrame:
    return rc.read_any(io.BytesIO(data), name)


@st.cache_data(show_spinner=False)
def read_sample() -> pd.DataFrame:
    return pd.read_csv(SAMPLE)


@st.cache_data(show_spinner="Шинжилж байна...")
def analyze_upload(df: pd.DataFrame, cols: tuple, method: str, min_reviews: int) -> dict:
    return rc.run(df, dict(cols), method=method, min_reviews=min_reviews)


def tab_upload() -> None:
    ui.hero("Бүтээгдэхүүний бодит үнэлгээг гаргах",
            "Ямар ч бүтээгдэхүүний (апп, тоглоом, бараа, үйлчилгээ) үнэлгээний файлыг оруулна уу. Систем өгөгдлийг "
            "цэвэрлэж, зохион байгуулалттай довтолгоо болсон өдрүүдийг илрүүлээд, тэдгээрийг хассан бодит үнэлгээг тооцно.")

    with st.container(key="card_upload"):
        c1, c2 = st.columns([3, 2], gap="large")
        with c1:
            up = st.file_uploader("Үнэлгээний файл", type=["csv", "tsv", "txt", "xlsx", "xls", "json", "jsonl"],
                                  label_visibility="collapsed")
        with c2:
            st.markdown("**Шаардлага**")
            st.markdown(
                "<div style='color:#5f6670;font-size:13.5px;line-height:1.55'>Огноо ба үнэлгээ гэсэн 2 багана заавал. "
                "Үнэлгээ нь од (1–5), оноо (1–10, 0–100) эсвэл эерэг/сөрөг байж болно. Сэтгэгдэл, хэрэглэгчийн ID "
                "байвал давхардлыг илүү сайн цэвэрлэнэ.</div>", unsafe_allow_html=True)
            ui.chips([("CSV", ui.AXIS), ("Excel", ui.AXIS), ("JSON", ui.AXIS)])
            use_sample = st.toggle("Жишээ өгөгдлөөр үзэх", value=up is None,
                                   help="Amazon Reviews 2023 — гоо сайхны бараа, симуляциар 8 хоногийн довтолгоо нэмсэн")

    if up is not None and not use_sample:
        try:
            df, fname = read_upload(up.getvalue(), up.name), up.name
        except Exception as e:
            ui.banner("bad", "Файл уншиж чадсангүй", str(e))
            return
    elif use_sample:
        df, fname = read_sample(), "Жишээ: Amazon гоо сайхны бараа (симуляцтай довтолгоо)"
    else:
        return
    if df.empty:
        ui.banner("bad", "Файл хоосон байна")
        return

    # ---- 1. багана
    ui.section("Багана тааруулах", f"{fname} · {len(df):,} мөр, {df.shape[1]} багана. Систем автоматаар таньсан — "
               "шаардлагатай бол засна уу.", step=1)
    guess = rc.guess_columns(df)
    opts = [None] + list(df.columns)
    lab = {"date": "Огноо", "rating": "Үнэлгээ", "text": "Сэтгэгдэл · заавал биш", "user": "Хэрэглэгч · заавал биш"}
    with st.container(key="card_cols"):
        cc = st.columns(4)
        cols = {k: cc[i].selectbox(lab[k], opts, index=opts.index(guess[k]) if guess[k] in opts else 0,
                                   format_func=lambda v: "— сонгоогүй —" if v is None else str(v), key=f"col_{k}")
                for i, k in enumerate(lab)}
        e1, e2 = st.columns(2)
        with e1.expander("Түүхий өгөгдлийн эхний мөрүүд"):
            st.dataframe(df.head(50), hide_index=True, height=260)
        with e2.expander("Илрүүлэлтийн тохиргоо"):
            method = st.selectbox("Арга", list(rc.METHODS), format_func=rc.METHODS.get)
            min_rev = st.number_input("Өдрийн хамгийн бага үнэлгээ", 0, 10_000, rc.DEFAULT_MIN_REVIEWS,
                                      help="Үүнээс цөөн үнэлгээтэй өдрийг довтолгоо гэж тэмдэглэхгүй")
    if not cols["date"] or not cols["rating"]:
        ui.banner("info", "Огноо ба үнэлгээний баганыг сонгоно уу")
        return
    try:
        out = analyze_upload(df, tuple(cols.items()), method, int(min_rev))
    except Exception as e:
        ui.banner("bad", "Боловсруулж чадсангүй", str(e))
        return
    rep, scale, reviews = out["report"], out["scale"], out["reviews"]
    if reviews.empty:
        ui.banner("bad", "Цэвэрлэгээний дараа мөр үлдсэнгүй", "Баганын сонголтоо шалгана уу.")
        return
    x, ep = out["days"], out["episodes"]
    used = x.attrs.get("method", method)
    flagged = set(x.loc[x["flag"] == 1, "date"])

    # ---- 2. үр дүн
    ui.section("Бодит үнэлгээ", "Довтолгооны өдрүүдийн үнэлгээг хассаны дараах оноо. Хугацааны шүүлтүүр доорх бүх "
               "тоо, графикт үйлчилнэ.", step=2)
    p0, p1 = period_filter(x, ep, "up")
    t = rc.true_rating(reviews, x, start=p0, end=p1)
    ep_in = ep[(pd.to_datetime(ep["end"]) >= pd.Timestamp(p0)) & (pd.to_datetime(ep["start"]) <= pd.Timestamp(p1))] \
        if not ep.empty else ep
    if ep_in.empty:
        ui.banner("good", "Довтолгоо илрээгүй", "Энэ хугацаанд харагдаж буй үнэлгээ бодит үнэлгээтэй ижил байна.")
    else:
        ui.banner("bad", f"{len(ep_in)} сэжигтэй довтолгоо илэрлээ",
                  f"{t.n_removed:,} үнэлгээ ({t.n_flag_days} өдөр) бодит үнэлгээнээс хасагдсан. "
                  f"Арга: {rc.METHODS.get(used, used)}.")

    if pd.isna(t.raw_mean):
        ui.banner("info", "Сонгосон хугацаанд үнэлгээ алга")
        return
    diff = (t.adj_mean - t.raw_mean) * ((scale.hi - scale.lo) if scale.kind == "stars" else 100)
    unit = f"/ {scale.hi:g}" if scale.kind == "stars" else ""
    main_label = "Бодит дундаж оноо" if scale.kind == "stars" else "Бодит эерэг хувь"
    raw_label = "Харагдаж буй оноо" if scale.kind == "stars" else "Харагдаж буй эерэг хувь"
    ui.tiles([
        {"label": main_label, "value": fmt_rating(scale, t.adj_mean if scale.kind == "stars" else t.adj_pos),
         "unit": unit, "hero": True,
         "delta": (f"{diff:+.2f}" if scale.kind == "stars" else f"{(t.adj_pos - t.raw_pos) * 100:+.1f} нэгж"),
         "good": None if abs(diff) < 1e-9 else True, "note": "харагдаж буйгаас"},
        {"label": raw_label, "value": fmt_rating(scale, t.raw_mean if scale.kind == "stars" else t.raw_pos),
         "unit": unit, "note": f"{t.n_raw:,} үнэлгээнээс"},
        {"label": "Эерэг үнэлгээ (бодит)", "value": f"{t.adj_pos:.1%}",
         "note": f"харагдаж буй {t.raw_pos:.1%}"},
        {"label": "Хассан үнэлгээ", "value": f"{t.n_removed:,}",
         "note": f"{t.n_flag_days} өдөр · {t.n_removed / max(t.n_raw, 1):.1%}"},
    ])

    xp = x[(x["date"] >= pd.Timestamp(p0)) & (x["date"] <= pd.Timestamp(p1))]
    with st.container(key="card_timeline"):
        st.markdown("**Өдөр тутмын үнэлгээ ба сөрөг хувь**")
        st.caption("Улаан багана — довтолгоо гэж илэрсэн өдөр, саарал шугам — тухайн өдрийн хэвийн (суурь) сөрөг хувь.")
        plot(ui.fig_timeline(xp, "flag", baseline_col="base_neg_share"))
    rp = reviews[(reviews["date"] >= pd.Timestamp(p0)) & (reviews["date"] <= pd.Timestamp(p1))]
    g1, g2 = st.columns([3, 2], gap="medium")
    with g1, st.container(key="card_trend"):
        st.markdown("**Үнэлгээний явц — харагдаж буй ба бодит**")
        st.caption("30 хоногийн хөдөлгөөнт дундаж. Довтолгооны үед хоёр шугам салж, бодит үнэлгээ тогтвортой үлдэнэ.")
        plot(ui.fig_trend(rp, flagged, scale))
    with g2, st.container(key="card_dist"):
        st.markdown("**Онооны тархалт**")
        st.caption("Довтолгоог хассаны дараа сөрөг онооны хувь хэрхэн өөрчлөгдсөн.")
        plot(ui.fig_distribution(rp, flagged, scale))

    if not ep_in.empty:
        with st.container(key="card_eps"):
            st.markdown("**Илэрсэн довтолгоонууд**")
            ui.episode_list(ep_in)
    st.caption("Илрүүлэлт нь «сэжигтэй» гэсэн дохио: жинхэнэ олон нийтийн шүүмжлэл (чанарын асуудал г.м.) ч ижил хэлбэртэй "
               "харагдаж болно. Шийдвэр гаргахаас өмнө тухайн өдрүүдийн сэтгэгдлийг шалгана уу.")

    # ---- 3. өгөгдлийн чанар
    ui.section("Өгөгдлийн цэвэрлэгээ", f"Хэмжээс: {rep.scale} · Хугацаа: {rep.first} – {rep.last}", step=3)
    dropped = sum(rep.dropped.values())
    ui.tiles([
        {"label": "Оруулсан мөр", "value": f"{rep.n_in:,}"},
        {"label": "Хассан мөр", "value": f"{dropped:,}", "note": f"{dropped / max(rep.n_in, 1):.1%}"},
        {"label": "Цэвэр мөр", "value": f"{rep.n_out:,}"},
        {"label": "Шинжилсэн өдөр", "value": f"{int(x['z_n_reviews'].notna().sum()):,}",
         "note": f"эхний {rc.MIN_HISTORY_DAYS} хоног суурьт"},
    ])
    if rep.dropped:
        ui.chips([(f"{k}: {v:,}", ui.RAW) for k, v in rep.dropped.items()])
    for w in rep.warnings:
        ui.banner("info", w)

    # ---- 4. татах
    ui.section("Татаж авах", "Цэвэрлэсэн өгөгдлийг өөр шинжилгээнд шууд ашиглаж болно.", step=4)
    clean_out = reviews.assign(attack_day=reviews["date"].isin(flagged).astype(int))
    keep = ["date", "n_reviews", "n_neg", "neg_share", "mean_score", "z_n_reviews", "z_neg_share", "p_rf",
            "p_pois", "p_binom", "flag"]
    b1, b2, b3 = st.columns(3)
    b1.download_button("Цэвэр өгөгдөл · тэмдэглэгээтэй", clean_out.to_csv(index=False).encode("utf-8-sig"),
                       "cleaned_reviews.csv", width="stretch")
    b2.download_button("Довтолгоогүй өгөгдөл", clean_out[clean_out["attack_day"] == 0].to_csv(index=False)
                       .encode("utf-8-sig"), "true_reviews.csv", width="stretch")
    b3.download_button("Өдрийн шинжилгээ", x[keep].to_csv(index=False).encode("utf-8-sig"), "daily_analysis.csv",
                       width="stretch")


# ================================================================== Tab 2: Steam
@st.cache_data(ttl=3600, show_spinner=False)
def search_games(term: str) -> list[dict]:
    r = requests.get("https://store.steampowered.com/api/storesearch/",
                     params={"term": term, "l": "english", "cc": "US"}, timeout=15)
    r.raise_for_status()
    return [{"appid": it["id"], "name": it["name"]} for it in r.json().get("items", [])]


@st.cache_data(ttl=24 * 3600, show_spinner=False, max_entries=20_000)
def day_query(appid: int, day: date, with_valve: bool) -> dict:
    """Нэг өдрийн үнэлгээний тоо, сөрөг тоо (+ Valve-ийн off-topic хувь)."""
    s = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())
    qs = steam_api.get_reviews(appid, include_offtopic=True, start=s, end=s + 86399,
                               num_per_page=1).get("query_summary", {})
    n, neg = int(qs.get("total_reviews", 0)), int(qs.get("total_negative", 0))
    row = {"date": pd.Timestamp(day), "n_reviews": n, "n_neg": neg, "neg_share": neg / n if n else float("nan")}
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
        bar.progress((i + 1) / len(days), text=f"Steam-ээс өгөгдөл татаж байна · {d} ({i + 1}/{len(days)})")
    bar.empty()
    return pd.DataFrame(rows)


def tab_steam() -> None:
    ui.hero("Steam тоглоом шалгах", "Тоглоомын нэр эсвэл App ID оруулж, сонгосон хугацаанд review bomb болсон эсэхийг "
            "Steam-ийн албан ёсны API-аас шууд шалгана.")
    with st.container(key="card_steam"):
        c1, c2 = st.columns([3, 2])
        term = c1.text_input("Тоглоом", value="Borderlands 2", placeholder="Нэр эсвэл App ID")
        appid, name = None, None
        if term.strip().isdigit():
            appid, name = int(term.strip()), f"App {term.strip()}"
            c2.text_input("Сонгосон", value=name, disabled=True)
        elif term.strip():
            try:
                res = search_games(term.strip())
            except requests.RequestException:
                res = []
                c2.error("Steam-ийн хайлт ажилласангүй — App ID-гаар оролдоно уу.")
            if res:
                pick = c2.selectbox("Олдсон тоглоом", res, format_func=lambda g: f"{g['name']} · {g['appid']}")
                appid, name = pick["appid"], pick["name"]
            else:
                c2.selectbox("Олдсон тоглоом", ["Олдсонгүй"], disabled=True)
        c3, c4, c5 = st.columns(3)
        end = c3.date_input("Дуусах өдөр", value=date(2019, 5, 15) if term == "Borderlands 2" else date.today(),
                            max_value=date.today())
        span = c4.select_slider("Хугацаа", [30, 60, 90, 120, 180], value=90, format_func=lambda v: f"{v} хоног")
        method = c5.selectbox("Арга", ["zrf", "z", "rf", "count"], format_func=rc.METHODS.get)
        with st.expander("Нарийвчилсан тохиргоо"):
            a1, a2, a3 = st.columns(3)
            min_rev = a1.number_input("Өдрийн хамгийн бага үнэлгээ", 0, 10_000, 20,
                                      help="Цөөн үнэлгээтэй өдөрт хуурамч дохио гарахаас сэргийлнэ")
            z_n = a2.slider("z (үнэлгээний тоо) босго", 1.0, 6.0, Z_N, 0.5)
            z_neg = a3.slider("z (сөрөг хувь) босго", 1.0, 6.0, Z_NEG, 0.5)
            with_valve = st.checkbox("Valve-ийн тэмдэглэгээтэй харьцуулах", value=True,
                                     help="Хүсэлтийн тоо 2 дахин өснө (удаан)")
        start = end - timedelta(days=span - 1)
        fetch_start = start - timedelta(days=WIN + GAP)
        n_req = ((end - fetch_start).days + 1) * (2 if with_valve else 1)
        b1, b2 = st.columns([1, 3], vertical_alignment="center")
        go_btn = b1.button("Шалгах", type="primary", disabled=appid is None, width="stretch")
        b2.caption(f"Суурь тооцоход {WIN + GAP} хоногийн өмнөх өгөгдөл нэмж татна · ~{n_req} хүсэлт · "
                   f"~{max(1, round(n_req * 0.6 / 60))}–{max(1, round(n_req / 60))} минут")

    if go_btn:
        try:
            st.session_state["steam_raw"] = (appid, name, start, end, with_valve,
                                             daily_counts(appid, fetch_start, end, with_valve))
        except Exception as e:
            ui.banner("bad", "Өгөгдөл татаж чадсангүй", str(e))
            return
    saved = st.session_state.get("steam_raw")
    if not saved:
        return
    appid, name, start, end, with_valve, raw = saved
    if raw["n_reviews"].sum() == 0:
        ui.banner("info", "Энэ хугацаанд үнэлгээ алга")
        return
    x = rc.analyze(raw.copy(), min_reviews=int(min_rev), z_n=z_n, z_neg=z_neg, method=method)
    if with_valve and "valve_offtopic_share" in x:
        x["valve"] = (x["valve_offtopic_share"] >= 0.5).astype(int)
    x = x[x["date"] >= pd.Timestamp(start)]
    ep = rc.episodes(x)

    ui.section(f"{name}", f"{start} – {end} · App ID {appid}")
    if ep.empty:
        ui.banner("good", "Review bomb илрээгүй", "Өдрийн үнэлгээний тоо ба сөрөг хувь хэвийн хэлбэлзлийн дотор байна.")
    else:
        ui.banner("bad", f"{len(ep)} сэжигтэй довтолгоо илэрлээ", f"Нийт {int(x['flag'].sum())} өдөр тэмдэглэгдсэн.")
    n_tot = int(x["n_reviews"].sum())
    neg_all = x["n_neg"].sum() / max(n_tot, 1)
    clean = x[x["flag"] == 0]
    neg_clean = clean["n_neg"].sum() / max(clean["n_reviews"].sum(), 1)
    items = [
        {"label": "Эерэг үнэлгээ (бодит)", "value": f"{1 - neg_clean:.1%}", "hero": True,
         "delta": f"{(neg_all - neg_clean) * 100:+.1f} нэгж", "good": None if neg_all == neg_clean else True,
         "note": "харагдаж буйгаас"},
        {"label": "Эерэг үнэлгээ (харагдаж буй)", "value": f"{1 - neg_all:.1%}"},
        {"label": "Нийт үнэлгээ", "value": f"{n_tot:,}"},
        {"label": "Довтолгооны өдөр", "value": f"{int(x['flag'].sum())}",
         "note": f"Valve тэмдэглэсэн: {int(x['valve'].sum())}" if with_valve and "valve" in x else None},
    ]
    ui.tiles(items)
    with st.container(key="card_steam_tl"):
        st.markdown("**Өдөр тутмын үнэлгээ ба сөрөг хувь**")
        st.caption("Улаан — илэрсэн довтолгоо" + (", цэнхэр дэвсгэр — Valve-ийн off-topic гэж тэмдэглэсэн өдөр."
                                                   if with_valve else "."))
        plot(ui.fig_timeline(x, "flag", "valve" if with_valve else None, baseline_col="base_neg_share"))
    if not ep.empty:
        with st.container(key="card_steam_eps"):
            st.markdown("**Илэрсэн довтолгоонууд**")
            ui.episode_list(ep)
    with st.expander("Өдрийн өгөгдөл"):
        show = ["date", "n_reviews", "neg_share", "z_n_reviews", "z_neg_share", "p_rf", "flag"] + \
               (["valve_offtopic_share"] if with_valve else [])
        st.dataframe(x[show], hide_index=True, column_config={
            "date": st.column_config.DateColumn("Огноо"), "n_reviews": st.column_config.NumberColumn("Үнэлгээ"),
            "neg_share": st.column_config.NumberColumn("Сөрөг", format="percent"),
            "z_n_reviews": st.column_config.NumberColumn("z тоо", format="%.2f"),
            "z_neg_share": st.column_config.NumberColumn("z сөрөг", format="%.2f"),
            "p_rf": st.column_config.ProgressColumn("RF магадлал", min_value=0, max_value=1, format="%.2f"),
            "flag": st.column_config.CheckboxColumn("Довтолгоо"),
            "valve_offtopic_share": st.column_config.NumberColumn("Valve off-topic", format="percent")})
        st.download_button("CSV татах", x.to_csv(index=False).encode("utf-8-sig"), f"review_bomb_{appid}.csv")


# ================================================================== Tab 3: судалгаа
@st.cache_data
def load_dash() -> dict[str, pd.DataFrame]:
    return {n: pd.read_csv(DASH / f"{n}.csv", encoding="utf-8-sig")
            for n in ["fact_daily", "dim_item", "metrics", "h1_tests", "episodes", "summary"]}


METHOD_COLS = {"Random Forest": "pred_rf", "Тоон тест": "pred_count", "z-score": "pred_z",
               "Isolation Forest": "pred_if"}


def tab_research() -> None:
    ui.hero("Судалгааны үр дүн", "Steam-ийн Valve-ийн тэмдэглэгээ (бодит шошго) ба Amazon-ы симуляц дээр аргуудыг "
            "харьцуулсан үнэлгээ. Загварууд тухайн тоглоомыг сургалтад хараагүй (leave-one-game-out).")
    if not (DASH / "fact_daily.csv").exists():
        ui.banner("info", "dashboard/*.csv алга", "python src/export_dashboard.py ажиллуулна уу.")
        return
    D = load_dash()
    sm = dict(zip(D["summary"]["metric"], D["summary"]["value"]))
    m = D["metrics"]
    best = m[(m["source"] == "Steam (Valve шошго)") & (m["version"] == "v2")].sort_values("f1", ascending=False).iloc[0]
    ui.tiles([
        {"label": "Шилдэг F1 · Steam", "value": f"{best['f1']:.2f}", "hero": True, "note": best["method"]},
        {"label": "Valve-ийн довтолгооны эпизод", "value": f"{int(sm.get('Steam довтолгооны эпизод (Valve)', 0))}",
         "note": f"{int(sm.get('Valve-ийн шошготой тоглоом', 0))} тоглоом"},
        {"label": "Татсан Steam үнэлгээ", "value": f"{int(sm.get('Татсан Steam үнэлгээ', 0)):,}",
         "note": f"шалгасан {int(sm.get('Шалгасан Steam тоглоом', 0))} тоглоом"},
        {"label": "Amazon симуляцийн довтолгоо", "value": f"{int(sm.get('Amazon симуляцийн довтолгоо', 0))}",
         "note": "200 бүтээгдэхүүн"},
    ])

    ui.section("Аргуудын харьцуулалт", "Өдрийн түвшний precision, recall, F1 (суурь цонх бүрдсэн өдрүүд).")
    srcs = list(m["source"].unique())
    src = st.segmented_control("Өгөгдөл", srcs, default=srcs[0], key="met_src") or srcs[0]
    mv = m[(m["source"] == src) & (m["version"] == "v2")].sort_values("f1", ascending=False)
    with st.container(key="card_metrics"):
        plot(ui.fig_metrics(mv, "method"))
        with st.expander("Хүснэгтээр"):
            st.dataframe(mv[["method", "precision", "recall", "f1", "n_pred", "n_true", "n_days"]], hide_index=True,
                         column_config={"method": "Арга",
                                        "precision": st.column_config.NumberColumn("Precision", format="%.3f"),
                                        "recall": st.column_config.NumberColumn("Recall", format="%.3f"),
                                        "f1": st.column_config.NumberColumn("F1", format="%.3f"),
                                        "n_pred": "Таамагласан өдөр", "n_true": "Бодит өдөр", "n_days": "Нийт өдөр"})

    ui.section("Тоглоом / бүтээгдэхүүн бүрээр", "Бодит шошго (цэнхэр дэвсгэр) ба загварын илрүүлсэн өдрүүд (улаан).")
    items = D["dim_item"]
    f = D["fact_daily"]
    c1, c2, c3 = st.columns([1.2, 2, 2])
    order = ["Steam (Valve шошго)", "Steam (гар шошго)", "Amazon (симуляц)"]
    s2 = c1.selectbox("Өгөгдөл", sorted(items["source"].unique(), key=lambda v: order.index(v) if v in order else 9),
                      key="it_src")
    it = c2.selectbox("Тоглоом / бүтээгдэхүүн", list(items[items["source"] == s2].itertuples()),
                      format_func=lambda r: r.name, key="it_item")
    x = f[f["item_id"].astype(str) == str(it.item_id)].copy()
    # RF-ийн out-of-fold таамаг зөвхөн Valve шошготой Steam тоглоомуудад бий
    avail = [k for k in METHOD_COLS if k != "Random Forest" or s2 == "Steam (Valve шошго)"]
    meth = c3.segmented_control("Арга", avail, default=avail[0], key="it_meth") or avail[0]
    col = METHOD_COLS[meth]
    x["date"] = pd.to_datetime(x["date"])
    x[col] = x[col].fillna(0).astype(int)
    tp = int(((x[col] == 1) & (x["is_bomb_day"] == 1)).sum())
    fp = int(((x[col] == 1) & (x["is_bomb_day"] == 0)).sum())
    fn = int(((x[col] == 0) & (x["is_bomb_day"] == 1)).sum())
    p = tp / (tp + fp) if tp + fp else 0
    r = tp / (tp + fn) if tp + fn else 0
    ui.tiles([
        {"label": "Precision", "value": f"{p:.2f}"}, {"label": "Recall", "value": f"{r:.2f}"},
        {"label": "F1", "value": f"{2 * p * r / (p + r) if p + r else 0:.2f}"},
        {"label": "Зөв илрүүлсэн / алдсан / хуурамч", "value": f"{tp} / {fn} / {fp}", "note": "өдөр"},
    ])
    with st.container(key="card_item"):
        plot(ui.fig_timeline(x, col, "is_bomb_day", flag_name=f"Илрүүлсэн ({meth})"))

    ui.section("H1: довтолгооны өдрүүд хэвийн үеэс ялгаатай юу?",
               "Mann–Whitney U тест — довтолгооны өдрүүд ба өмнөх 30 хоног (үнэлгээний тоо, сөрөг хувь).")
    h = D["h1_tests"].merge(items[["item_id", "name"]].astype(str), on="item_id", how="left")
    hs = st.segmented_control("Өгөгдөл ", list(h["source"].unique()), default=h["source"].iloc[0], key="h1_src") \
        or h["source"].iloc[0]
    hh = h[h["source"] == hs].copy()
    hh["p_value"] = [("< 0.001" if v < 1e-3 else f"{v:.3f}") for v in hh["p_value"]]
    sig = int(hh["significant"].str.startswith("Тийм").sum())
    ui.tiles([{"label": "p < 0.05 тест", "value": f"{sig} / {len(hh)}", "hero": True,
               "note": f"{sig / max(len(hh), 1):.0%} нь статистикийн хувьд ялгаатай"}])
    st.dataframe(hh[["name", "episode_start", "feature", "bomb_median", "prev30_median", "p_value", "significant"]],
                 hide_index=True, width="stretch", column_config={
                     "name": "Нэр", "episode_start": "Эхэлсэн", "feature": "Онцлог",
                     "bomb_median": st.column_config.NumberColumn("Довтолгооны медиан", format="%.3g"),
                     "prev30_median": st.column_config.NumberColumn("Өмнөх 30 хоногийн медиан", format="%.3g"),
                     "p_value": "p", "significant": "Ялгаатай"})


# ================================================================== Tab 4: арга зүй
def tab_about() -> None:
    ui.hero("Арга зүй", "Систем өдрийн үнэлгээний тоо ба сөрөг хувийг тухайн бүтээгдэхүүний өөрийн хэвийн түвшинтэй "
            "харьцуулж, зохион байгуулалттай довтолгоог статистик ба машин сургалтын аргаар илрүүлнэ.")
    ui.flow([
        ("01 · Өгөгдөл", "Импорт ба цэвэрлэгээ", "CSV/Excel/JSON эсвэл Steam API. Буруу огноо, давхар үнэлгээг хасаж, "
         "онооны хэмжээсийг 0..1 болгоно."),
        ("02 · Суурь", "Хэвийн түвшин", f"Өдөр бүрд {GAP} хоногийг алгасаад өмнөх {WIN} хоногийн медиан ба MAD — "
         "довтолгоо суурийг өөрөө бохирдуулахгүй."),
        ("03 · Илрүүлэлт", "Статистик + ML", "Олон үнэлгээтэй бол z-score + Random Forest, цөөн бол Poisson ба "
         "binomial тест. Дараалсан өдрүүдийг эпизод болгоно."),
        ("04 · Үр дүн", "Бодит үнэлгээ", "Довтолгооны өдрүүдийн үнэлгээг хасаж, дундаж оноо ба эерэг хувийг дахин "
         "тооцно. Цэвэр өгөгдлийг татаж авна."),
    ])
    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.markdown(f"""
#### Review bomb гэж юу вэ
Богино хугацаанд зохион байгуулалттайгаар олон сөрөг үнэлгээ оруулж, оноог зориудаар унагах үзэгдэл. Шалтгаан нь
ихэвчлэн бүтээгдэхүүний чанартай холбоогүй (үнэ, компанийн шийдвэр, улс төр).

#### Илрүүлэх дүрэм
- **z-score:** `z_n = (log(1+n) − медиан) / MAD`, `z_neg` — сөрөг хувийн хазайлт. `z_n > {Z_N}` ба `z_neg > {Z_NEG}`.
- **Random Forest:** 4 онцлог (log тоо, сөрөг хувь, хоёр z), Valve-ийн шошгоор сурсан, 100 мод.
- **Тоон тест:** сөрөг үнэлгээний тоо Poisson-оор (p < 10⁻⁴), сөрөг хувь Binomial-аар (p < 10⁻³) суурьтайгаа
  харьцуулахад хэт их.
- **Автомат сонголт:** өдрийн медиан ≥ 20 үнэлгээ бол z-score + RF, бусад үед тоон тест.
""")
    with c2:
        st.markdown("""
#### Шалгалт
- **Steam:** Valve-ийн «off-topic review activity» тэмдэглэгээ — `filter_offtopic_activity` шүүлтүүртэй ба
  шүүлтүүргүй тооны зөрүү. 7 тоглоом, 11 эпизод, 1430 өдөр.
- **Amazon:** 200 бүтээгдэхүүнд 40 довтолгоог симуляциар нэмсэн; файл оруулахаас эхлээд эцэс хүртэл шалгасан.

#### Хязгаарлалт
Илрүүлэлт нь «сэжигтэй» гэсэн дохио. Жинхэнэ олон нийтийн шүүмжлэл ч ижил хэлбэртэй харагдаж болно. Цөөн
үнэлгээтэй бүтээгдэхүүнд зөвхөн том довтолгоо илэрнэ. Удаан үргэлжилсэн довтолгоо суурийг өөрөө өсгөвөл z-score
алддаг — RF ба тоон тест үүнийг хэсэгчлэн нөхнө.
""")


# ================================================================== layout
t0, t1, t2, t3 = st.tabs(["Бодит үнэлгээ", "Steam шалгах", "Судалгааны үр дүн", "Арга зүй"])
with t0:
    tab_upload()
with t1:
    tab_steam()
with t2:
    tab_research()
with t3:
    tab_about()
ui.footer(GITHUB)
