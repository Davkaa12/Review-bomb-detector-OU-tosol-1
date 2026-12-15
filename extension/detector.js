// Review bomb илрүүлэгч — src/detector.py ба src/classifier.py-ийн JS хувилбар.
// Оролт: өдрөөр эрэмбэлсэн [{date:"YYYY-MM-DD", n, neg}] (тухайн өдрийн нийт ба сөрөг үнэлгээ).

import { MODEL } from "./model.js";

const nanMedian = (a) => {
  const v = a.filter((x) => Number.isFinite(x)).sort((x, y) => x - y);
  if (!v.length) return NaN;
  const m = v.length >> 1;
  return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
};

// Тэсвэртэй z: суурь = [t-gap-win, t-gap-1] өдрүүдийн медиан, MAD*1.4826 (доод хязгаар 0.05), 7-оос цөөн утгатай бол NaN.
function robustZ(series, win = MODEL.win, gap = MODEL.gap) {
  return series.map((x, i) => {
    const hi = i - gap - 1;
    if (hi < 0) return NaN;
    const w = series.slice(Math.max(0, hi - win + 1), hi + 1).filter((v) => Number.isFinite(v));
    if (w.length < 7) return NaN;
    const med = nanMedian(w);
    const mad = nanMedian(w.map((v) => Math.abs(v - med))) * 1.4826;
    return (x - med) / Math.max(mad, 0.05);
  });
}

// Суурь цонхны медиан (хэвийн түвшин) — robustZ-тэй ижил цонх; самбарт «хэвийн үеийн сөрөг хувь» болгон харуулна.
function baseMedian(series, win = MODEL.win, gap = MODEL.gap) {
  return series.map((_, i) => {
    const hi = i - gap - 1;
    if (hi < 0) return NaN;
    const w = series.slice(Math.max(0, hi - win + 1), hi + 1).filter((v) => Number.isFinite(v));
    return w.length < 7 ? NaN : nanMedian(w);
  });
}

export function features(days) {
  const logN = days.map((d) => Math.log1p(d.n));
  const neg = days.map((d) => (d.n ? d.neg / d.n : NaN));
  const zN = robustZ(logN);
  const zNeg = robustZ(neg);
  const baseNeg = baseMedian(neg);
  const baseN = baseMedian(days.map((d) => d.n));
  return days.map((d, i) => ({ ...d, log_n: logN[i], neg_share: neg[i], z_n_reviews: zN[i], z_neg_share: zNeg[i],
    base_neg: baseNeg[i], base_n: baseN[i] }));
}

export function rfProba(x) {
  // x: MODEL.features дарааллаар; NaN/null -> сургалтын медиан (SimpleImputer)
  const v = MODEL.features.map((f, k) => (Number.isFinite(x[k]) ? x[k] : MODEL.impute[f]));
  let s = 0;
  for (const t of MODEL.trees) {
    let n = 0;
    while (t.f[n] !== -1) n = v[t.f[n]] <= t.t[n] ? t.l[n] : t.r[n];
    s += t.v[n];
  }
  return s / MODEL.trees.length;
}

// Илрүүлсэн өдрүүдийг цонх болгоно (2-оос бага зайтай өдрүүдийг нийлүүлнэ) — detector.windows
export function windows(rows, key, gap = 2) {
  const out = [];
  for (const r of rows) {
    if (!r[key]) continue;
    const t = Date.parse(r.date);
    const last = out[out.length - 1];
    if (last && (t - Date.parse(last.end)) / 86400000 <= gap) last.end = r.date;
    else out.push({ start: r.date, end: r.date });
  }
  for (const w of out) {
    const span = rows.filter((r) => r.date >= w.start && r.date <= w.end);
    w.days = Math.round((Date.parse(w.end) - Date.parse(w.start)) / 86400000) + 1;
    w.n = span.reduce((a, r) => a + r.n, 0);
    w.neg = span.reduce((a, r) => a + r.neg, 0);
    w.baseNeg = span[0]?.base_neg ?? NaN;            // эхлэхээс өмнөх хэвийн сөрөг хувь
    w.baseN = span[0]?.base_n ?? NaN;                // хэвийн өдрийн үнэлгээний тоо
    w.peak = Math.max(...span.map((r) => r.proba ?? 0));
  }
  return out;
}

const RECENT = 30;

// fromDate: зөвхөн энэ өдрөөс хойшхийг үнэлнэ (өмнөх өдрүүд нь зөвхөн суурь тооцоход хэрэглэгдэнэ)
export function analyze(days, fromDate = "") {
  const rows = features(days).map((r) => {
    const scored = r.date >= fromDate && Number.isFinite(r.z_n_reviews) && Number.isFinite(r.z_neg_share);
    const p = scored ? rfProba(MODEL.features.map((f) => r[f])) : null;
    return {
      ...r,
      scored,
      proba: p,
      // сөрөг хувь хэвийн түвшнээсээ дээш байх шаардлагатай (export_extension_model.py-ийн CV-тэй ижил дүрэм)
      rf: scored && p >= MODEL.threshold && r.z_neg_share > 0 ? 1 : 0,
      z: scored && r.z_n_reviews > MODEL.z_n && r.z_neg_share > MODEL.z_neg ? 1 : 0,
      // эерэг огцом өсөлт: үнэлгээ хэвийнээс хэт олширсон ч сөрөг хувь хэвийнээсээ өсөөгүй (хямдрал, шинэчлэлт, хуурамч эерэг)
      surge: scored && r.z_n_reviews > MODEL.z_n && !(r.z_neg_share > 0) ? 1 : 0,
    };
  });
  // Steam-ийн «Recent Reviews» = сүүлийн 30 хоногийн эерэг хувь. Өдөр бүрд: харагдаж буй ба довтолгооны өдрүүдийг хассан.
  rows.forEach((r, i) => {
    let n = 0, neg = 0, nc = 0, negc = 0;
    for (let k = Math.max(0, i - RECENT + 1); k <= i; k++) {
      n += rows[k].n; neg += rows[k].neg;
      if (!rows[k].rf) { nc += rows[k].n; negc += rows[k].neg; }
    }
    r.recent_all = i >= RECENT - 1 && n ? 1 - neg / n : NaN;
    r.recent_clean = i >= RECENT - 1 && nc ? 1 - negc / nc : NaN;
  });
  const scored = rows.filter((r) => r.scored);
  const pos = (rs) => {
    const n = rs.reduce((a, r) => a + r.n, 0);
    return n ? 1 - rs.reduce((a, r) => a + r.neg, 0) / n : NaN;
  };
  const episodes = windows(rows, "rf");
  // довтолгооноос өмнөх 30 хоног (эхний довтолгоо эхлэхийн өмнөх өдрүүд, татсан суурь хугацааг оруулаад)
  const first = episodes[0]?.start;
  const pre = first ? rows.filter((r) => r.date < first).slice(-RECENT) : [];
  return {
    rows,
    episodes,
    surges: windows(rows, "surge"),
    before: pre.length ? { pos: pos(pre), n: pre.reduce((a, r) => a + r.n, 0), start: pre[0].date, end: pre.at(-1).date } : null,
    during: episodes.length ? { pos: pos(rows.filter((r) => r.rf)), n: rows.filter((r) => r.rf).reduce((a, r) => a + r.n, 0) } : null,
    zEpisodes: windows(rows, "z"),
    posAll: pos(scored),
    posClean: pos(scored.filter((r) => !r.rf)),
    nScored: scored.length,
  };
}

export const MODEL_INFO = { cv: MODEL.cv, nTrees: MODEL.trees.length, threshold: MODEL.threshold };
