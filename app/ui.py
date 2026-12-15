"""Апп-ын дизайн систем: өнгө, CSS, HTML компонент, Plotly графикууд.

Өнгө (dataviz validator-оор шалгасан: blue↔red ΔE 33, CVD ΔE 12):
  ACCENT  #257de0 — үндсэн цуваа, «бодит» утга, Valve-ийн шошго
  ATTACK  #dc3c3d — илэрсэн довтолгоо (статус, үргэлж дүрс + бичигтэй)
  NEUTRAL #c4cad3 — хэвийн өдрүүд (тодотголгүй)
Текст нь өгөгдлийн өнгө хэзээ ч өмсөхгүй — зөвхөн INK / INK_2.
"""
from __future__ import annotations

import html

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

# ------------------------------------------------------------------ токенууд
PAGE, SURFACE = "#f6f7f9", "#ffffff"
INK, INK_2, INK_3 = "#191919", "#5f6670", "#6b727c"
GRID, AXIS, BORDER = "#eceef1", "#c9ced6", "rgba(11,11,11,0.09)"
ACCENT, ACCENT_SOFT = "#257de0", "rgba(37,125,224,0.10)"
ATTACK, ATTACK_SOFT = "#dc3c3d", "rgba(220,60,61,0.08)"
NEUTRAL, RAW = "#c4cad3", "#9aa1ab"
GOOD_TEXT, BAD_TEXT = "#006c10", "#b42318"
CAT = ["#257de0", "#f47230", "#00b894"]   # эхний 3 слот — бүх хосоороо шалгагдсан
FONT = "Inter, system-ui, -apple-system, 'Segoe UI', sans-serif"

ICONS = {  # 16px stroke дүрс (Lucide-ийн хэлбэр)
    "alert": '<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>',
    "check": '<circle cx="12" cy="12" r="10"/><path d="m8 12 3 3 5-6"/>',
    "info": '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
    "upload": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m17 8-5-5-5 5M12 3v12"/>',
    "github": '<path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.9a3.4 3.4 0 0 0-.9-2.6c3.1-.3 6.4-1.5 6.4-7A5.4 5.4 0 0 0 20 4.8 5 5 0 0 0 19.9 1S18.7.7 16 2.5a13.4 13.4 0 0 0-7 0C6.3.7 5.1 1 5.1 1A5 5 0 0 0 5 4.8a5.4 5.4 0 0 0-1.5 3.7c0 5.5 3.3 6.7 6.4 7a3.4 3.4 0 0 0-.9 2.6V22"/>',
}


def icon(name: str, size: int = 16, color: str = "currentColor") -> str:
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


# ------------------------------------------------------------------ CSS
CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, .stApp, .stMarkdown, p, h1, h2, h3, h4, label, button, input, textarea, select, li, td, th {{ font-family: {FONT}; }}
[data-testid="stIconMaterial"], .material-symbols-rounded {{ font-family: "Material Symbols Rounded" !important; }}
.stApp {{ background: {PAGE}; }}
#MainMenu, footer, header[data-testid="stHeader"] {{ visibility: hidden; height: 0; }}
.block-container {{ max-width: 1240px; padding-top: 1.2rem; padding-bottom: 4rem; }}
h1, h2, h3, h4 {{ color: {INK}; letter-spacing: -0.015em; }}
p, li {{ color: {INK}; }}

/* топ бар */
.rb-top {{ display:flex; align-items:center; justify-content:space-between; padding: 6px 0 18px; }}
.rb-brand {{ display:flex; align-items:center; gap:12px; }}
.rb-logo {{ width:36px; height:36px; border-radius:10px; background:{INK}; display:grid; place-items:center; }}
.rb-name {{ font-size:17px; font-weight:650; color:{INK}; line-height:1.15; }}
.rb-sub {{ font-size:12.5px; color:{INK_2}; }}
.rb-links {{ display:flex; gap:8px; align-items:center; }}
.rb-pill {{ font-size:12px; color:{INK_2}; border:1px solid {BORDER}; background:{SURFACE}; padding:5px 10px;
           border-radius:999px; display:inline-flex; gap:6px; align-items:center; text-decoration:none !important; }}
.rb-pill:hover {{ color:{INK}; border-color:{AXIS}; }}

/* табууд — доогуур зураастай навигаци (Streamlit 1.68: react-aria) */
[data-testid="stTabs"] [role="tablist"] {{ gap: 6px; }}
[data-testid="stTab"] {{ font-weight: 500; color: {INK_2}; padding: 10px 12px; }}
[data-testid="stTab"] p {{ font-size: 14.5px; font-weight: 500; }}
[data-testid="stTab"][aria-selected="true"] p {{ color: {INK}; font-weight: 600; }}
[data-testid="stTab"]:hover p {{ color: {INK}; }}
[role="tabpanel"] {{ padding-top: 14px; }}

/* картууд */
[class*="st-key-card"] {{ background:{SURFACE}; border:1px solid {BORDER} !important; border-radius:14px;
   box-shadow: 0 1px 2px rgba(16,24,40,.04); padding: 18px 20px; }}

/* хэсгийн гарчиг */
.rb-h {{ display:flex; align-items:baseline; gap:10px; margin: 6px 0 2px; }}
.rb-step {{ font-size:12px; font-weight:600; color:{INK_2}; border:1px solid {BORDER}; border-radius:999px;
           width:24px; height:24px; display:inline-grid; place-items:center; background:{SURFACE}; flex:none; }}
.rb-h h3 {{ font-size:18px; font-weight:650; margin:0; padding:0; }}
.rb-hsub {{ color:{INK_2}; font-size:13.5px; margin: 2px 0 14px 34px; }}
.rb-hsub.flush {{ margin-left:0; }}

/* hero */
.rb-hero h1 {{ font-size:30px; font-weight:700; margin:0 0 6px; padding:0; line-height:1.2; }}
.rb-hero p {{ color:{INK_2}; font-size:15px; margin:0 0 18px; max-width:760px; }}

/* stat tile */
.rb-tiles {{ display:grid; grid-template-columns: repeat(var(--n), minmax(0,1fr)); gap:12px; margin: 4px 0 8px; }}
.rb-tile {{ background:{SURFACE}; border:1px solid {BORDER}; border-radius:14px; padding:16px 18px;
           box-shadow: 0 1px 2px rgba(16,24,40,.04); min-width:0; }}
.rb-tile .l {{ font-size:12.5px; color:{INK_2}; font-weight:500; margin-bottom:6px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.rb-tile .v {{ font-size:28px; font-weight:650; color:{INK}; letter-spacing:-0.02em; line-height:1.1; }}
.rb-tile .v small {{ font-size:15px; color:{INK_3}; font-weight:500; margin-left:4px; }}
.rb-tile .d {{ font-size:12.5px; margin-top:6px; color:{INK_2}; display:flex; gap:6px; align-items:center; }}
.rb-tile .d b {{ font-weight:600; }}
.rb-tile.hero {{ border-color: rgba(37,125,224,.35); box-shadow: 0 0 0 3px rgba(37,125,224,.08); }}
.rb-tile.hero .v {{ font-size:34px; }}
.up {{ color:{GOOD_TEXT}; }} .down {{ color:{BAD_TEXT}; }}
@media (max-width: 900px) {{ .rb-tiles {{ grid-template-columns: repeat(2, minmax(0,1fr)); }} }}

/* status banner */
.rb-banner {{ display:flex; gap:12px; align-items:flex-start; border-radius:12px; padding:14px 16px; margin: 6px 0 14px;
             border:1px solid {BORDER}; background:{SURFACE}; }}
.rb-banner .t {{ font-weight:600; color:{INK}; font-size:14.5px; }}
.rb-banner .s {{ color:{INK_2}; font-size:13.5px; margin-top:2px; }}
.rb-banner.bad {{ border-color: rgba(220,60,61,.30); background: #fffafa; }}
.rb-banner.good {{ border-color: rgba(10,172,35,.30); background: #fbfefb; }}
.rb-banner.info {{ border-color: rgba(37,125,224,.25); background: #fafcff; }}
.rb-banner .ic {{ margin-top:1px; flex:none; }}

/* chip, legend key */
.rb-chip {{ display:inline-flex; gap:6px; align-items:center; font-size:12px; color:{INK_2}; background:{PAGE};
           border:1px solid {BORDER}; border-radius:999px; padding:3px 9px; margin: 0 6px 6px 0; }}
.rb-dot {{ width:8px; height:8px; border-radius:2px; display:inline-block; }}

/* episode list */
.rb-ep {{ display:grid; grid-template-columns: 28px 1.4fr 1fr 1fr 1.6fr; gap:12px; align-items:center;
         padding: 12px 4px; border-top:1px solid {GRID}; font-size:13.5px; color:{INK}; }}
.rb-ep:first-of-type {{ border-top:0; }}
.rb-ep .n {{ width:24px; height:24px; border-radius:7px; background:{ATTACK_SOFT}; color:{BAD_TEXT}; font-weight:600;
            display:grid; place-items:center; font-size:12px; }}
.rb-ep .m {{ color:{INK_2}; font-size:12px; }}
.rb-ep.head {{ color:{INK_3}; font-size:11.5px; font-weight:600; text-transform:uppercase; letter-spacing:.04em; padding-top:0; }}
.rb-bar {{ height:6px; border-radius:99px; background:{GRID}; position:relative; overflow:hidden; }}
.rb-bar > span {{ position:absolute; left:0; top:0; bottom:0; border-radius:99px; }}

/* pipeline (арга зүй) */
.rb-flow {{ display:grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap:12px; margin: 8px 0 18px; }}
.rb-flow > div {{ background:{SURFACE}; border:1px solid {BORDER}; border-radius:14px; padding:16px; }}
.rb-flow .k {{ font-size:12px; color:{ACCENT}; font-weight:600; margin-bottom:6px; }}
.rb-flow .t {{ font-weight:600; color:{INK}; margin-bottom:4px; }}
.rb-flow .s {{ font-size:13px; color:{INK_2}; line-height:1.45; }}
@media (max-width: 900px) {{ .rb-flow {{ grid-template-columns: 1fr 1fr; }} }}

/* widgets */
.stButton > button[kind="primary"], .stDownloadButton > button {{ border-radius:10px; font-weight:600; }}
.stDownloadButton > button {{ background:{SURFACE}; border:1px solid {BORDER}; color:{INK}; }}
[data-testid="stFileUploaderDropzone"] {{ background:{SURFACE}; border:1.5px dashed {AXIS}; border-radius:14px; }}
[data-testid="stExpander"] details {{ border-radius:12px; border:1px solid {BORDER}; background:{SURFACE}; }}
[data-testid="stDataFrame"] {{ border-radius: 10px; overflow:hidden; }}
.rb-foot {{ color:{INK_3}; font-size:12.5px; border-top:1px solid {GRID}; margin-top:40px; padding-top:16px; }}
.rb-foot a {{ color:{INK_2}; }}
</style>
"""


def inject() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def esc(s) -> str:
    return html.escape(str(s))


def topbar(github: str) -> None:
    st.markdown(f"""
<div class="rb-top">
  <div class="rb-brand">
    <div class="rb-logo">{icon("shield", 20, "#ffffff")}</div>
    <div><div class="rb-name">Review Bomb Detector</div>
         <div class="rb-sub">Үнэлгээний довтолгоог илрүүлж, бодит үнэлгээг гаргах систем</div></div>
  </div>
  <div class="rb-links">
    <span class="rb-pill"><span class="rb-dot" style="background:#0aac23;border-radius:99px"></span>v2 · F.ITC351</span>
    <a class="rb-pill" href="{github}" target="_blank">{icon("github", 14)} GitHub</a>
  </div>
</div>""", unsafe_allow_html=True)


def hero(title: str, sub: str) -> None:
    st.markdown(f'<div class="rb-hero"><h1>{esc(title)}</h1><p>{esc(sub)}</p></div>', unsafe_allow_html=True)


def checklist(items: list[tuple[str, str, bool]]) -> None:
    """(нэр, тайлбар, заавал) — ✓ тэмдэгтэй богино жагсаалт."""
    st.markdown("".join(
        f'<div style="display:flex;gap:8px;align-items:flex-start;font-size:13px;color:{INK_2};margin-bottom:6px">'
        f'{icon("check" if req else "info", 16, GOOD_TEXT if req else INK_3)}'
        f'<span><b style="color:{INK};font-weight:600">{esc(n)}</b> · {esc(d)}</span></div>' for n, d, req in items),
        unsafe_allow_html=True)


def source_note(name: str, rows: int, sample: bool) -> None:
    tag = f'<span class="rb-chip" style="margin:0 0 0 8px">Жишээ</span>' if sample else ""
    st.markdown(f'<div style="margin:14px 0 0;font-size:13px;color:{INK_2}">Одоо харуулж буй өгөгдөл: '
                f'<b style="color:{INK}">{esc(name)}</b> · {rows:,} мөр{tag}'
                f'{" · өөрийн файлаа оруулахад солигдоно" if sample else ""}</div>', unsafe_allow_html=True)


def section(title: str, sub: str = "", step: int | None = None) -> None:
    badge = f'<span class="rb-step">{step}</span>' if step is not None else ""
    st.markdown(f'<div class="rb-h">{badge}<h3>{esc(title)}</h3></div>'
                + (f'<div class="rb-hsub{"" if step is not None else " flush"}">{esc(sub)}</div>' if sub else
                   '<div style="height:10px"></div>'), unsafe_allow_html=True)


def tiles(items: list[dict]) -> None:
    """items: {label, value, unit?, delta?, good?(True/False/None), note?, hero?}"""
    cells = []
    for it in items:
        d = ""
        if it.get("delta") is not None:
            good = it.get("good")
            cls = "" if good is None else ("up" if good else "down")
            d = f'<div class="d"><b class="{cls}">{esc(it["delta"])}</b>{esc(it.get("note", ""))}</div>'
        elif it.get("note"):
            d = f'<div class="d">{esc(it["note"])}</div>'
        unit = f'<small>{esc(it["unit"])}</small>' if it.get("unit") else ""
        cells.append(f'<div class="rb-tile{" hero" if it.get("hero") else ""}"><div class="l" title="{esc(it["label"])}">'
                     f'{esc(it["label"])}</div><div class="v">{esc(it["value"])}{unit}</div>{d}</div>')
    st.markdown(f'<div class="rb-tiles" style="--n:{len(items)}">{"".join(cells)}</div>', unsafe_allow_html=True)


def banner(kind: str, title: str, sub: str = "") -> None:
    ic = {"bad": ("alert", ATTACK), "good": ("check", "#0aac23"), "info": ("info", ACCENT)}[kind]
    st.markdown(f'<div class="rb-banner {kind}"><div class="ic">{icon(ic[0], 18, ic[1])}</div><div>'
                f'<div class="t">{esc(title)}</div>{f"<div class=s>{esc(sub)}</div>" if sub else ""}</div></div>',
                unsafe_allow_html=True)


def chips(items: list[tuple[str, str]]) -> None:
    st.markdown("".join(f'<span class="rb-chip"><span class="rb-dot" style="background:{c}"></span>{esc(t)}</span>'
                        for t, c in items), unsafe_allow_html=True)


def episode_list(ep: pd.DataFrame) -> None:
    rows = ['<div class="rb-ep head"><div>#</div><div>Хугацаа</div><div>Үнэлгээ</div><div>Сөрөг хувь</div>'
            '<div>Хэвийн үеэс</div></div>']
    for i, r in enumerate(ep.itertuples(), 1):
        neg = r.neg_share if pd.notna(r.neg_share) else 0
        base = getattr(r, "base_neg_share", np.nan)
        base_txt = f"хэвийн үед {base:.0%}" if pd.notna(base) else ""
        mult = f"{neg / base:.1f}× их" if pd.notna(base) and base > 0 else "—"
        rng = f"{r.start:%Y-%m-%d}" + (f" – {r.end:%m-%d}" if r.days > 1 else "")
        rows.append(
            f'<div class="rb-ep"><div class="n">{i}</div>'
            f'<div>{rng}<div class="m">{r.days} хоног</div></div>'
            f'<div>{int(r.n_reviews):,}</div>'
            f'<div>{neg:.0%}<div class="rb-bar" style="margin-top:6px"><span style="width:{neg * 100:.0f}%;background:{ATTACK}"></span></div></div>'
            f'<div><b>{mult}</b><div class="m">{base_txt}</div></div></div>')
    st.markdown("".join(rows), unsafe_allow_html=True)


def flow(steps: list[tuple[str, str, str]]) -> None:
    st.markdown('<div class="rb-flow">' + "".join(
        f'<div><div class="k">{esc(k)}</div><div class="t">{esc(t)}</div><div class="s">{esc(s)}</div></div>'
        for k, t, s in steps) + "</div>", unsafe_allow_html=True)


def footer(github: str) -> None:
    st.markdown(f'<div class="rb-foot">Өгөгдлийн ухааны төсөл (F.ITC351), ШУТИС МХТС · Б.Энх-Амгалан, Г.Давааням · '
                f'<a href="{github}" target="_blank">Эх код</a></div>', unsafe_allow_html=True)


# ------------------------------------------------------------------ Plotly
PLOT_CONFIG = {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d", "toImage"],
               "displayModeBar": "hover"}


def _base_layout(fig: go.Figure, height: int, legend: bool = True) -> go.Figure:
    fig.update_layout(
        height=height, template="none", paper_bgcolor=SURFACE, plot_bgcolor=SURFACE,
        font=dict(family=FONT, size=12, color=INK_2),
        margin=dict(l=8, r=16, t=44 if legend else 16, b=8),
        hoverlabel=dict(bgcolor=SURFACE, bordercolor=AXIS, font=dict(family=FONT, size=12, color=INK)),
        legend=dict(orientation="h", x=0, xanchor="left", y=1.02, yanchor="bottom", font=dict(size=12, color=INK_2),
                    bgcolor="rgba(0,0,0,0)", itemclick="toggle", itemdoubleclick="toggleothers"),
        showlegend=legend, bargap=0.18, barcornerradius=3,
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, linewidth=1, ticks="outside", tickcolor=AXIS, ticklen=4,
                     tickfont=dict(color=INK_2), showspikes=True, spikemode="across", spikesnap="cursor",
                     spikecolor=AXIS, spikethickness=1, spikedash="solid")
    fig.update_yaxes(gridcolor=GRID, gridwidth=1, zeroline=False, linecolor="rgba(0,0,0,0)", tickfont=dict(color=INK_2),
                     separatethousands=True, ticklabelstandoff=6)
    return fig


def _spans(dates: pd.Series, flags: pd.Series, gap: int = 2) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    out: list[list[pd.Timestamp]] = []
    for d in sorted(pd.to_datetime(dates[flags == 1])):
        if out and (d - out[-1][1]).days <= gap:
            out[-1][1] = d
        else:
            out.append([d, d])
    return [(a, b) for a, b in out]


def fig_timeline(x: pd.DataFrame, flag_col: str = "flag", truth_col: str | None = None,
                 baseline_col: str | None = None, flag_name: str = "Илэрсэн довтолгоо") -> go.Figure:
    """Өдрийн үнэлгээний тоо (дээд) ба сөрөг хувь (доод) — нэг x тэнхлэг, тус бүр өөрийн y (хоёр тэнхлэгтэй биш)."""
    x = x.sort_values("date")
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.6, 0.4], vertical_spacing=0.08)
    flagged = x[flag_col] == 1
    # цөөн үнэлгээтэй өдөрт өдрийн сөрөг хувь 0/100%-ийн хооронд үсэрдэг тул 7 хоногийн нийлбэрээр тооцно
    smooth = x.loc[x["n_reviews"] > 0, "n_reviews"].median() < 20 if (x["n_reviews"] > 0).any() else False
    if smooth:
        nn = x["n_neg"] if "n_neg" in x else x["n_reviews"] * x["neg_share"].fillna(0)
        # цонх дунджаар >= 30 үнэлгээ агуулахаар (7–60 хоног)
        w = int(np.clip(np.ceil(30 / max(x["n_reviews"].mean(), 1e-9)), 7, 60))
        neg_pct = nn.rolling(w, min_periods=1).sum() / x["n_reviews"].rolling(w, min_periods=1).sum().where(lambda v: v > 0) * 100
        neg_name = f"Сөрөг хувь ({w} хоногийн)"
    else:
        neg_pct, neg_name = x["neg_share"] * 100, "Сөрөг хувь"
    cd = None
    fig.add_bar(x=x["date"], y=x["n_reviews"].where(~flagged), name="Хэвийн өдөр", marker_color=NEUTRAL,
                hovertemplate="%{y:,} үнэлгээ<extra>Хэвийн</extra>", row=1, col=1)
    fig.add_bar(x=x["date"], y=x["n_reviews"].where(flagged), name=flag_name, marker_color=ATTACK,
                hovertemplate="<b>%{y:,}</b> үнэлгээ<extra>Довтолгоо</extra>", row=1, col=1)
    if baseline_col and baseline_col in x:
        fig.add_scatter(x=x["date"], y=x[baseline_col] * 100, mode="lines", name="Хэвийн сөрөг хувь",
                        line=dict(color=RAW, width=1.5, shape="hv"),
                        hovertemplate="%{y:.0f}%<extra>Хэвийн түвшин</extra>", row=2, col=1)
    fig.add_scatter(x=x["date"], y=neg_pct, mode="lines", name=neg_name, connectgaps=False,
                    line=dict(color=ACCENT, width=2), hovertemplate=f"<b>%{{y:.0f}}%</b><extra>{neg_name}</extra>",
                    row=2, col=1)
    if truth_col and truth_col in x and x[truth_col].sum() > 0:
        for a, b in _spans(x["date"], x[truth_col]):
            fig.add_vrect(x0=a - pd.Timedelta(hours=12), x1=b + pd.Timedelta(hours=12), fillcolor=ACCENT_SOFT,
                          line_width=0, layer="below")
        fig.add_scatter(x=[None], y=[None], mode="markers", name="Бодит шошго (Valve)",
                        marker=dict(color="rgba(37,125,224,0.35)", size=11, symbol="square"))
    else:
        for i, (a, b) in enumerate(_spans(x["date"], x[flag_col]), 1):
            fig.add_vrect(x0=a - pd.Timedelta(hours=12), x1=b + pd.Timedelta(hours=12), fillcolor=ATTACK_SOFT,
                          line_width=0, layer="below")
            fig.add_annotation(x=a + (b - a) / 2, y=1, yref="y domain", text=str(i), showarrow=False,
                               font=dict(size=11, color=BAD_TEXT), yanchor="bottom", row=1, col=1)
    _base_layout(fig, 520)
    fig.update_layout(barmode="stack", hovermode="x unified")
    fig.update_yaxes(title=dict(text="Өдрийн үнэлгээ", font=dict(size=12, color=INK_2)), row=1, col=1)
    fig.update_yaxes(title=dict(text=neg_name, font=dict(size=12, color=INK_2)), ticksuffix="%",
                     range=[0, 102], row=2, col=1)
    return fig


def fig_trend(reviews: pd.DataFrame, flagged: set, scale, window: int = 30) -> go.Figure:
    """Хугацааны явц дахь үнэлгээ: харагдаж буй (саарал) ба довтолгоог хассан бодит (цэнхэр), window хоногийн хөдөлгөөнт дундаж."""
    r = reviews.assign(score=reviews["score"])
    clean = r[~r["date"].isin(flagged)]

    def roll(df: pd.DataFrame) -> pd.Series:
        g = df.groupby("date")["score"].agg(["sum", "count"])
        full = pd.date_range(r["date"].min(), r["date"].max(), freq="D")
        g = g.reindex(full, fill_value=0)
        s = g["sum"].rolling(window, min_periods=1).sum() / g["count"].rolling(window, min_periods=1).sum()
        ok = g["count"].rolling(window, min_periods=1).sum() >= 5
        return s.where(ok)

    stars = scale.kind == "stars"
    conv = (lambda s: scale.to_orig(s)) if stars else (lambda s: s * 100)
    a, b = conv(roll(r)), conv(roll(clean))
    fig = go.Figure()
    fmt = "%{y:.2f}" if stars else "%{y:.0f}%"
    fig.add_scatter(x=a.index, y=a, mode="lines", name="Харагдаж буй", line=dict(color=RAW, width=2),
                    hovertemplate=f"{fmt}<extra>Харагдаж буй</extra>")
    fig.add_scatter(x=b.index, y=b, mode="lines", name="Бодит (довтолгоогүй)", line=dict(color=ACCENT, width=2),
                    hovertemplate=f"<b>{fmt}</b><extra>Бодит</extra>")
    for s, name, col in [(a, "Харагдаж буй", INK_2), (b, "Бодит", ACCENT)]:
        last = s.dropna()
        if len(last):
            fig.add_scatter(x=[last.index[-1]], y=[last.iloc[-1]], mode="markers", showlegend=False, hoverinfo="skip",
                            marker=dict(size=8, color=col if col == ACCENT else RAW, line=dict(color=SURFACE, width=2)))
    lo, hi = r["date"].min(), r["date"].max()
    vis = pd.Series(sorted(d for d in flagged if lo <= d <= hi))
    for a0, b0 in _spans(vis, pd.Series(1, index=vis.index)):
        fig.add_vrect(x0=a0 - pd.Timedelta(hours=12), x1=b0 + pd.Timedelta(hours=12), fillcolor=ATTACK_SOFT,
                      line_width=0, layer="below")
    _base_layout(fig, 320)
    fig.update_layout(hovermode="x unified")
    if stars:
        fig.update_yaxes(tickformat=".1f")
    else:
        fig.update_yaxes(ticksuffix="%")
    return fig


def fig_distribution(reviews: pd.DataFrame, flagged: set, scale) -> go.Figure:
    """Онооны тархалт (%) — харагдаж буй ба бодит. Хэвтээ багана, ангилал бүрд 2 цуваа."""
    r = reviews
    k = r[~r["date"].isin(flagged)]
    if scale.kind == "stars" and scale.hi - scale.lo <= 10:
        lv = np.round(r["rating"]).astype(int)
        kv = np.round(k["rating"]).astype(int)
        cats = list(range(int(scale.hi), int(scale.lo) - 1, -1))
        labels = [f"{c} ★" if scale.hi <= 5 else str(c) for c in cats]
    else:
        def bucket(s):
            return np.select([s <= 0.25, s >= 0.75], ["Сөрөг", "Эерэг"], "Дунд")
        lv, kv = pd.Series(bucket(r["score"])), pd.Series(bucket(k["score"]))
        cats = ["Эерэг", "Дунд", "Сөрөг"] if scale.kind == "stars" else ["Эерэг", "Сөрөг"]
        labels = cats
    a = pd.Series(lv).value_counts(normalize=True).reindex(cats, fill_value=0) * 100
    b = pd.Series(kv).value_counts(normalize=True).reindex(cats, fill_value=0) * 100
    fig = go.Figure()
    fig.add_bar(y=labels, x=a.values, orientation="h", name="Харагдаж буй", marker_color=RAW,
                text=[f"{v:.0f}%" for v in a.values], textposition="outside", textfont=dict(color=INK_2, size=11),
                hovertemplate="%{x:.1f}%<extra>Харагдаж буй</extra>", width=0.36)
    fig.add_bar(y=labels, x=b.values, orientation="h", name="Бодит", marker_color=ACCENT,
                text=[f"{v:.0f}%" for v in b.values], textposition="outside", textfont=dict(color=INK, size=11),
                hovertemplate="<b>%{x:.1f}%</b><extra>Бодит</extra>", width=0.36)
    _base_layout(fig, 300)
    fig.update_layout(barmode="group", bargroupgap=0.12, hovermode="y unified")
    fig.update_xaxes(showspikes=False, ticksuffix="%", range=[0, max(a.max(), b.max()) * 1.18 + 1], showgrid=True,
                     gridcolor=GRID, linecolor="rgba(0,0,0,0)", ticks="")
    fig.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)", tickfont=dict(color=INK, size=12))
    return fig


def fig_metrics(m: pd.DataFrame, label_col: str) -> go.Figure:
    """Аргуудын precision / recall / F1 — хэвтээ бүлэглэсэн багана (3 слот, бүх хосоор шалгасан)."""
    fig = go.Figure()
    for metric, name, color in [("f1", "F1", CAT[0]), ("precision", "Precision", CAT[1]), ("recall", "Recall", CAT[2])]:
        fig.add_bar(y=m[label_col], x=m[metric], orientation="h", name=name, marker_color=color, width=0.24,
                    hovertemplate=f"<b>%{{x:.2f}}</b><extra>{name}</extra>",
                    text=[f"{v:.2f}" for v in m[metric]] if metric == "f1" else None,
                    textposition="outside", textfont=dict(color=INK, size=11))
    _base_layout(fig, 90 + 70 * len(m))
    fig.update_layout(barmode="group", bargroupgap=0.08, hovermode="y unified")
    fig.update_xaxes(range=[0, 1.08], showspikes=False, showgrid=True, gridcolor=GRID, linecolor="rgba(0,0,0,0)",
                     ticks="", tickformat=".1f")
    fig.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)", tickfont=dict(color=INK, size=12))
    return fig
