// Steam дэлгүүрийн тоглоомын хуудсанд review bomb шалгалтын самбар нэмнэ.
(() => {
  const m = location.pathname.match(/^\/app\/(\d+)/);
  if (!m || document.getElementById("rbd-panel")) return;
  const appid = m[1];
  const NS = "http://www.w3.org/2000/svg";
  const PERIODS = [30, 60, 90];

  // ---------------------------------------------------------------- туслах
  const el = (tag, attrs = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "class") e.className = v;
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else e.setAttribute(k, v);
    }
    for (const c of kids) if (c != null) e.append(c);
    return e;
  };
  const svgEl = (tag, attrs = {}) => {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    return e;
  };
  const ICON = {
    shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
    alert: '<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>',
    check: '<circle cx="12" cy="12" r="10"/><path d="m8 12 3 3 5-6"/>',
    refresh: '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>',
    arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
    error: '<circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/>',
    chevron: '<path d="m6 9 6 6 6-6"/>',
  };
  const icon = (name, size = 16) => {
    const s = svgEl("svg", { width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
      "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" });
    s.innerHTML = ICON[name];
    return s;
  };
  const pct = (x, d = 0) => (Number.isFinite(x) ? `${(x * 100).toFixed(d)}%` : "—");
  const fmt = (n) => Math.round(n).toLocaleString("en-US");
  const day = (d) => `${+d.slice(5, 7)}-р сарын ${+d.slice(8, 10)}`;
  const short = (d) => `${+d.slice(5, 7)}/${+d.slice(8, 10)}`;
  const range = (a, b) => (a === b ? day(a) : `${day(a)} – ${a.slice(5, 7) === b.slice(5, 7) ? +b.slice(8, 10) : day(b)}`);

  // Steam-ийн үнэлгээний нэршил (эерэг хувь ба үнэлгээний тоогоор)
  function steamLabel(pos, n) {
    if (!Number.isFinite(pos) || n < 10) return { text: "Үнэлгээ цөөн", cls: "mixed" };
    const p = pos * 100;
    if (p >= 80) return { text: p >= 95 && n >= 500 ? "Overwhelmingly Positive" : n >= 50 ? "Very Positive" : "Positive", cls: "pos" };
    if (p >= 70) return { text: "Mostly Positive", cls: "pos" };
    if (p >= 40) return { text: "Mixed", cls: "mixed" };
    if (p >= 20) return { text: "Mostly Negative", cls: "neg" };
    return { text: n >= 500 ? "Overwhelmingly Negative" : n >= 50 ? "Very Negative" : "Negative", cls: "neg" };
  }

  // ---------------------------------------------------------------- бүтэц
  let period = 30;
  const body = el("div", { class: "rbd-body", "aria-live": "polite" });
  const refresh = el("button", { class: "rbd-iconbtn", type: "button", title: "Дахин шалгах", "aria-label": "Дахин шалгах",
    onclick: () => start(true) }, icon("refresh", 15));
  const seg = el("div", { class: "rbd-seg", role: "group", "aria-label": "Шинжлэх хугацаа" });
  const segBtns = PERIODS.map((p) => {
    const b = el("button", { type: "button", "aria-pressed": "false", onclick: async () => {
      if (p === period) return;
      await chrome.storage.sync.set({ period: p });
      start(true);
    } }, `${p} хоног`);
    seg.append(b);
    return [p, b];
  });
  const panel = el("section", { id: "rbd-panel", "aria-label": "Review Bomb Detector" },
    el("header", { class: "rbd-top" },
      el("div", { class: "rbd-brand" }, el("span", { class: "rbd-logo" }, icon("shield", 14)),
        el("span", {}, "Review Bomb Detector")),
      el("div", { class: "rbd-tools" }, seg, refresh)),
    body);

  const anchor = document.querySelector("#game_area_purchase") ||
    document.querySelector(".game_page_autocollapse_ctn") ||
    document.querySelector(".page_content_ctn");
  if (!anchor) return;
  anchor.parentNode.insertBefore(panel, anchor);

  const setPeriodUI = () => segBtns.forEach(([p, b]) => b.setAttribute("aria-pressed", String(p === period)));

  const LETTER = (k) => String.fromCharCode(65 + k);

  // ---------------------------------------------------------------- график
  function chart(rows, episodes, surges = []) {
    const W = 640, L = 40, R = 8, T = 24, H1 = 132, GAP = 30, H2 = 74, XB = 22;
    const PW = W - L - R, H = T + H1 + GAP + H2 + XB;
    const n = rows.length, bw = PW / n, x0 = (i) => L + i * bw;
    const nice = (v) => { const e = 10 ** Math.floor(Math.log10(v)); return [1, 2, 2.5, 5, 10].map((k) => k * e).find((k) => k >= v); };
    const maxN = nice(Math.max(4, ...rows.map((r) => r.n)));
    const y1 = (v) => T + H1 - (v / maxN) * H1;
    const top2 = T + H1 + GAP, y2 = (v) => top2 + H2 - v * H2;

    const wrap = el("div", { class: "rbd-chartwrap" });
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, class: "rbd-chart", role: "img",
      "aria-label": `Өдөр тутмын эерэг ба сөрөг үнэлгээний тоо болон сөрөг хувь; ${episodes.length} довтолгоо тодруулсан` });

    // довтолгооны тууз (хоёр графикийг хамарна) + дугаар
    const idx = new Map(rows.map((r, i) => [r.date, i]));
    episodes.forEach((e, k) => {
      const a = idx.get(e.start), b = idx.get(e.end);
      if (a == null || b == null) return;
      const x = x0(a), w = (b - a + 1) * bw;
      svg.append(svgEl("rect", { x, y: T - 4, width: w, height: H1 + GAP + H2 + 4, class: "rbd-band" }));
      svg.append(svgEl("rect", { x, y: T - 4, width: w, height: 2, class: "rbd-bandtop" }));
      const cx = x + w / 2;
      svg.append(svgEl("circle", { cx, cy: T - 14, r: 8, class: "rbd-bandnum" }));
      const t = svgEl("text", { x: cx, y: T - 10.5, "text-anchor": "middle", class: "rbd-bandtxt" });
      t.textContent = String(k + 1);
      svg.append(t);
    });

    surges.forEach((e, k) => {
      const a = idx.get(e.start), b = idx.get(e.end);
      if (a == null || b == null) return;
      const x = x0(a), w = (b - a + 1) * bw, cx = x + w / 2;
      svg.append(svgEl("rect", { x, y: T - 4, width: w, height: H1 + 4, class: "rbd-sband" }));
      svg.append(svgEl("rect", { x, y: T - 4, width: w, height: 2, class: "rbd-sbandtop" }));
      svg.append(svgEl("circle", { cx, cy: T - 14, r: 8, class: "rbd-sbandnum" }));
      const t = svgEl("text", { x: cx, y: T - 10.5, "text-anchor": "middle", class: "rbd-bandtxt" });
      t.textContent = LETTER(k);
      svg.append(t);
    });

    // тор ба тэнхлэг
    const grid = (y, label) => {
      svg.append(svgEl("line", { x1: L, x2: W - R, y1: y, y2: y, class: "rbd-grid" }));
      const t = svgEl("text", { x: L - 6, y: y + 3.5, "text-anchor": "end", class: "rbd-tick" });
      t.textContent = label;
      svg.append(t);
    };
    [0, maxN / 2, maxN].forEach((v) => grid(y1(v), v >= 1000 ? `${v / 1000}k` : String(v)));
    [0, 0.5, 1].forEach((v) => grid(y2(v), `${v * 100}%`));
    const cap = svgEl("text", { x: L, y: top2 - 10, class: "rbd-cap" });
    cap.textContent = "Сөрөг хувь · саарал = хэвийн түвшин";
    svg.append(cap);

    // багана: эерэг (доор) + сөрөг (дээр)
    const g = bw > 4 ? 1.5 : 0.5;
    rows.forEach((r, i) => {
      const pos = r.n - r.neg, yPos = y1(pos), yAll = y1(r.n);
      if (pos > 0) svg.append(svgEl("rect", { x: x0(i) + g / 2, y: yPos, width: bw - g, height: T + H1 - yPos, class: "rbd-pos" }));
      if (r.neg > 0) svg.append(svgEl("rect", { x: x0(i) + g / 2, y: yAll, width: bw - g,
        height: Math.max(yPos - yAll - (pos > 0 ? 1 : 0), 0.75), class: "rbd-neg" }));
    });

    // сөрөг хувь ба хэвийн түвшин
    const line = (key, cls) => {
      let d = "", pen = false;
      rows.forEach((r, i) => {
        const v = r[key];
        if (!Number.isFinite(v)) { pen = false; return; }
        d += `${pen ? "L" : "M"}${(x0(i) + bw / 2).toFixed(1)},${y2(Math.min(1, Math.max(0, v))).toFixed(1)}`;
        pen = true;
      });
      svg.append(svgEl("path", { d, class: cls }));
    };
    line("base_neg", "rbd-baseline");
    line("neg_share", "rbd-negline");

    // x тэнхлэг: ~6 шошго
    const step = Math.max(1, Math.round(n / 6));
    for (let i = 0; i < n; i += step) {
      const t = svgEl("text", { x: x0(i) + bw / 2, y: H - 6, "text-anchor": "middle", class: "rbd-tick" });
      t.textContent = short(rows[i].date);
      svg.append(t);
    }

    // hover: босоо тодруулга + tooltip (өдрийн бүх утга)
    const cross = svgEl("rect", { x: 0, y: T, width: bw, height: H1 + GAP + H2, class: "rbd-cross", visibility: "hidden" });
    svg.append(cross);
    const tip = el("div", { class: "rbd-tip", role: "tooltip" });
    tip.hidden = true;
    const row = (cls, label, value) => el("div", { class: "rbd-tip-r" }, cls ? el("span", { class: `rbd-key ${cls}` }) : null,
      el("span", { class: "l" }, label), el("b", {}, value));
    rows.forEach((r, i) => {
      const hit = svgEl("rect", { x: x0(i), y: 0, width: bw, height: H, class: "rbd-hit" });
      hit.addEventListener("mouseenter", () => {
        cross.setAttribute("x", x0(i));
        cross.setAttribute("visibility", "visible");
        tip.replaceChildren(
          el("div", { class: "rbd-tip-d" }, day(r.date), r.rf ? el("span", { class: "rbd-tag" }, "Довтолгоо") : null),
          row("pos", "Эерэг", fmt(r.n - r.neg)),
          row("neg", "Сөрөг", fmt(r.neg)),
          row("line", "Сөрөг хувь", pct(r.neg_share)),
          row("base", "Хэвийн үед", pct(r.base_neg)),
          row(null, "Довтолгооны магадлал", pct(r.proba)));
        tip.hidden = false;
        const rect = svg.getBoundingClientRect(), sc = rect.width / W;
        const px = (x0(i) + bw / 2) * sc, tw = tip.offsetWidth || 190;
        tip.style.left = `${px > rect.width / 2 ? px - tw - 14 : px + 14}px`;
        tip.style.top = `${T * sc}px`;
      });
      hit.addEventListener("mouseleave", () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); });
      svg.append(hit);
    });
    wrap.append(svg, tip);
    return wrap;
  }

  // Steam-ийн «Recent Reviews» (сүүлийн 30 хоногийн эерэг хувь) өдөр бүр: харагдаж буй ба довтолгоог хассан
  function recentChart(rows, episodes) {
    const W = 640, L = 40, R = 118, T = 10, H1 = 150, XB = 22, H = T + H1 + XB, PW = W - L - R;
    const n = rows.length, bw = PW / n, xc = (i) => L + (i + 0.5) * bw;
    const vals = rows.flatMap((r) => [r.recent_all, r.recent_clean]).filter(Number.isFinite);
    if (!vals.length) return null;
    let lo = Math.floor(Math.min(...vals) * 10) / 10 - 0.05, hi = Math.ceil(Math.max(...vals) * 10) / 10 + 0.02;
    lo = Math.max(0, lo); hi = Math.min(1, Math.max(hi, lo + 0.2));
    const y = (v) => T + H1 - ((v - lo) / (hi - lo)) * H1;
    const wrap = el("div", { class: "rbd-chartwrap" });
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, class: "rbd-chart", role: "img",
      "aria-label": "Steam-ийн сүүлийн 30 хоногийн эерэг хувь өдөр бүр: харагдаж буй ба довтолгоог хассан" });
    const idx = new Map(rows.map((r, i) => [r.date, i]));
    episodes.forEach((e) => {
      const a = idx.get(e.start), b = idx.get(e.end);
      if (a == null || b == null) return;
      svg.append(svgEl("rect", { x: L + a * bw, y: T, width: (b - a + 1) * bw, height: H1, class: "rbd-band" }));
    });
    // Steam-ийн нэршлийн босго (баруун талд нэртэй)
    [[0.95, "Overwhelmingly Pos."], [0.8, "Very Positive"], [0.7, "Mostly Positive"], [0.4, "Mixed"], [0.2, "Mostly Negative"]]
      .filter(([v]) => v > lo && v < hi).forEach(([v, name]) => {
        svg.append(svgEl("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: "rbd-thr" }));
        const t = svgEl("text", { x: L - 6, y: y(v) + 3.5, "text-anchor": "end", class: "rbd-tick" });
        t.textContent = `${Math.round(v * 100)}%`;
        const t2 = svgEl("text", { x: W - R + 6, y: y(v) - 3, class: "rbd-thrlab" });
        t2.textContent = `${name} ↑`;
        svg.append(t, t2);
      });
    svg.append(svgEl("line", { x1: L, x2: W - R, y1: T + H1, y2: T + H1, class: "rbd-grid" }));
    const line = (key, cls) => {
      let d = "", pen = false;
      rows.forEach((r, i) => {
        if (!Number.isFinite(r[key])) { pen = false; return; }
        d += `${pen ? "L" : "M"}${xc(i).toFixed(1)},${y(r[key]).toFixed(1)}`;
        pen = true;
      });
      svg.append(svgEl("path", { d, class: cls }));
    };
    line("recent_all", "rbd-visline");
    line("recent_clean", "rbd-trueline");
    // төгсгөлийн утгыг шууд шошголно
    const last = rows.length - 1, la = rows[last].recent_all, lc = rows[last].recent_clean;
    const endLab = (v, txt, dy) => {
      svg.append(svgEl("circle", { cx: xc(last), cy: y(v), r: 3.5, class: dy < 0 ? "rbd-truedot" : "rbd-visdot" }));
      const t = svgEl("text", { x: xc(last) + 8, y: y(v) + 4 + dy, class: "rbd-endlab" });
      t.textContent = `${txt} ${pct(v)}`;
      svg.append(t);
    };
    if (Number.isFinite(la) && Number.isFinite(lc)) {
      const close = Math.abs(y(la) - y(lc)) < 14;
      endLab(lc, "Бодит", close && lc >= la ? -7 : close ? 7 : 0);
      endLab(la, "Steam", close && lc >= la ? 7 : close ? -7 : 0);
    }
    const step = Math.max(1, Math.round(n / 6));
    for (let i = 0; i < n; i += step) {
      const t = svgEl("text", { x: xc(i), y: H - 6, "text-anchor": "middle", class: "rbd-tick" });
      t.textContent = short(rows[i].date);
      svg.append(t);
    }
    const cross = svgEl("line", { x1: 0, x2: 0, y1: T, y2: T + H1, class: "rbd-crossline", visibility: "hidden" });
    svg.append(cross);
    const tip = el("div", { class: "rbd-tip", role: "tooltip" });
    tip.hidden = true;
    const row = (cls, label, value) => el("div", { class: "rbd-tip-r" }, el("span", { class: `rbd-key ${cls}` }),
      el("span", { class: "l" }, label), el("b", {}, value));
    rows.forEach((r, i) => {
      const hit = svgEl("rect", { x: L + i * bw, y: 0, width: bw, height: H, class: "rbd-hit" });
      hit.addEventListener("mouseenter", () => {
        cross.setAttribute("x1", xc(i)); cross.setAttribute("x2", xc(i)); cross.setAttribute("visibility", "visible");
        tip.replaceChildren(el("div", { class: "rbd-tip-d" }, day(r.date)),
          row("vis", "Steam-д харагдсан", `${pct(r.recent_all)} · ${steamLabel(r.recent_all, 999).text}`),
          row("true", "Бодит үнэлгээ", `${pct(r.recent_clean)} · ${steamLabel(r.recent_clean, 999).text}`));
        tip.hidden = false;
        const rect = svg.getBoundingClientRect(), sc = rect.width / W, px = xc(i) * sc, tw = tip.offsetWidth || 230;
        tip.style.left = `${px > rect.width / 2 ? px - tw - 14 : px + 14}px`;
        tip.style.top = `${T * sc}px`;
      });
      hit.addEventListener("mouseleave", () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); });
      svg.append(hit);
    });
    wrap.append(svg, tip);
    return wrap;
  }

  // ---------------------------------------------------------------- харагдац
  function scoreCard(label, pos, n, extra, hero = false) {
    const lab = steamLabel(pos, n);
    return el("div", { class: `rbd-score${hero ? " hero" : ""}` },
      el("div", { class: "rbd-score-l" }, label),
      el("div", { class: "rbd-score-v" }, pct(pos), el("span", {}, "нь эерэг үнэлгээ")),
      el("div", { class: `rbd-steam ${lab.cls}` }, lab.text),
      extra ? el("div", { class: "rbd-score-n" }, extra) : null);
  }

  // нэг мөр: нэр, 0–100% зурвас (Steam-ийн босготой), утга, Steam нэршил
  function cmpRow(label, sub, pos, n, cls = "") {
    const lab = steamLabel(pos, n);
    const bar = el("span", { class: "rbd-cbar" }, el("b", { style: `width:${Number.isFinite(pos) ? pos * 100 : 0}%` }));
    [40, 70, 80].forEach((v) => bar.append(el("i", { style: `left:${v}%` })));
    return el("div", { class: `rbd-crow ${cls}` },
      el("div", { class: "rbd-cl" }, label, el("small", {}, sub)),
      bar,
      el("div", { class: "rbd-cv" }, pct(pos)),
      el("div", { class: `rbd-steam ${lab.cls}` }, lab.text));
  }

  function comparison(res, nAll, nClean) {
    const card = el("div", { class: "rbd-card" }, el("div", { class: "rbd-card-h" },
      el("span", { class: "rbd-card-t" }, "Үнэлгээний өөрчлөлт")));
    const b = res.before, d = res.during;
    if (b) card.append(cmpRow("Довтолгооноос өмнө", `${short(b.start)}–${short(b.end)} · ${fmt(b.n)} үнэлгээ`, b.pos, b.n));
    if (d) card.append(cmpRow("Довтолгооны өдрүүдэд", `${fmt(d.n)} үнэлгээ`, d.pos, d.n, "bad"));
    card.append(cmpRow("Steam-д харагдаж буй", `${res.period} хоног · ${fmt(nAll)} үнэлгээ`, res.posAll, nAll));
    card.append(cmpRow("Бодит үнэлгээ", `довтолгоогүй · ${fmt(nClean)} үнэлгээ`,
      res.posClean, nClean, "true"));
    const L = (p, n) => `${pct(p)} (${steamLabel(p, n).text})`;
    card.append(el("p", { class: "rbd-story" }, `Steam ${L(res.posAll, nAll)} → довтолгоогүй бол ${L(res.posClean, nClean)}.`));
    // өмнөх хугацаа ч довтолгоотой адил муу бол: шүүмжлэл шинжилсэн хугацаанаас өмнө эхэлсэн байж магадгүй
    if (b && d && b.pos <= d.pos + 0.1) card.append(el("div", { class: "rbd-info" }, icon("error", 15), el("span", {},
      `Өмнөх үед ч эерэг хувь бага (${pct(b.pos)}) — сөрөг давалгаа эрт эхэлсэн байж болно.` +
      `${res.period < 90 ? " Илүү урт хугацаагаар шалгана уу." : ""}`)));
    const rc = recentChart(res.rows, res.episodes);
    if (rc) {
      card.append(el("div", { class: "rbd-card-h sub" },
        el("span", { class: "rbd-card-t" }, "Steam-ийн «Recent Reviews» өдөр бүр"),
        el("span", { class: "rbd-legend" }, el("span", { class: "rbd-key vis" }), "Steam-д харагдсан",
          el("span", { class: "rbd-key true" }), "Бодит үнэлгээ")), rc);
    }
    return card;
  }

  const KIND = { update: "Шинэчлэлт", sale: "Хямдрал / үнэгүй", news: "Мэдэгдэл" };
  function quote(r) {
    return el("blockquote", { class: "rbd-quote" }, `“${r.text}${r.text.length >= 260 ? "…" : ""}”`,
      el("small", {}, `${r.up ? "👍 Санал болгосон" : "👎 Санал болгоогүй"} · ${fmt(r.hours)} цаг тоглосон · ${fmt(r.votes)} хүн тустай гэсэн`));
  }
  function newsLink(nw) {
    const t = nw.url ? el("a", { href: nw.url, target: "_blank", rel: "noopener noreferrer" }, nw.title) : el("span", {}, nw.title);
    return el("span", { class: "rbd-cause" }, el("span", { class: `rbd-chip ${nw.kind}` }, KIND[nw.kind]), t,
      el("small", {}, ` · ${short(nw.date)}`));
  }

  function timeline(res) {
    const items = [];
    res.episodes.forEach((e, k) => items.push({ date: e.start, type: "bomb", e, k }));
    (res.surges || []).forEach((e, k) => items.push({ date: e.start, type: "surge", e, k }));
    const used = new Set([...res.episodes, ...(res.surges || [])].flatMap((e) => (e.news || []).map((n) => n.url + n.date)));
    (res.news || []).filter((n) => !used.has(n.url + n.date)).forEach((n) => items.push({ date: n.date, type: "news", n }));
    if (!items.length) return null;
    items.sort((a, b) => a.date.localeCompare(b.date) || (a.type === "news" ? -1 : 1));
    const list = el("ol", { class: "rbd-tl" });
    for (const it of items) {
      if (it.type === "news") {
        list.append(el("li", { class: "news" }, el("span", { class: "rbd-tld" }, short(it.date)),
          el("div", {}, newsLink(it.n))));
        continue;
      }
      const e = it.e, bomb = it.type === "bomb";
      const neg = e.n ? e.neg / e.n : NaN;
      const vol = Number.isFinite(e.baseN) && e.baseN > 0 ? e.n / e.days / e.baseN : NaN;
      const stats = `${e.days} хоног · ${fmt(e.n)} үнэлгээ` +
        (Number.isFinite(vol) && vol >= 1.2 ? ` (өдөрт хэвийнээс ${vol.toFixed(1)}× олон)` : "") +
        ` · сөрөг ${pct(neg)}` + (Number.isFinite(e.baseNeg) ? `, хэвийн үед ${pct(e.baseNeg)}` : "");
      const box = el("div", {},
        el("div", { class: "rbd-tlt" },
          el("span", { class: bomb ? "rbd-num" : "rbd-num s" }, bomb ? String(it.k + 1) : LETTER(it.k)),
          bomb ? "Review bomb — сөрөг үнэлгээний довтолгоо" : "Эерэг үнэлгээний огцом өсөлт",
          el("span", { class: "rbd-tlr" }, range(e.start, e.end))),
        el("div", { class: "rbd-tls" }, stats));
      if (e.news && e.news.length) {
        box.append(el("div", { class: "rbd-why" }, el("span", { class: "rbd-whyl" }, "Ойролцоо болсон үйл явдал:"),
          ...e.news.slice(-3).map(newsLink)));
      } else {
        box.append(el("div", { class: "rbd-why none" }, bomb
          ? "Албан ёсны мэдэгдэл олдсонгүй."
          : "Албан ёсны мэдэгдэл олдсонгүй — сэтгэгдлийг шалгана уу."));
      }
      if (!bomb && e.news && e.news.length) box.append(el("div", { class: "rbd-tls" },
        "Сөрөг хувь хэвийн тул үнэлгээг засаагүй."));
      (e.reviews || []).slice(0, bomb ? 2 : 1).forEach((r) => box.append(quote(r)));
      list.append(el("li", { class: bomb ? "bomb" : "surge" }, el("span", { class: "rbd-tld" }, short(e.start)), box));
    }
    return el("div", { class: "rbd-card" }, el("div", { class: "rbd-card-h" },
      el("span", { class: "rbd-card-t" }, "Үйл явдлын дараалал"),
      null), list);
  }

  function verdict(kind, ic, title, text) {
    return el("div", { class: `rbd-verdict ${kind}` }, el("span", { class: "rbd-vic" }, icon(ic, 20)),
      el("div", {}, el("div", { class: "rbd-vt" }, title), text ? el("div", { class: "rbd-vs" }, text) : null));
  }

  // хураалттай самбарын жижиг график: эерэг/сөрөг багана + довтолгооны туузууд
  function miniChart(rows, eps, surges) {
    const n = rows.length, max = Math.max(1, ...rows.map((r) => r.n));
    const wrap = el("div", { class: "rbd-mini" });
    const plot = el("div", { class: "rbd-mini-plot", role: "img",
      "aria-label": `Сүүлийн ${n} хоногийн өдөр тутмын үнэлгээ; ${eps.length} довтолгоо тодруулсан` });
    const idx = new Map(rows.map((r, i) => [r.date, i]));
    const band = (e, tag, cls) => {
      const a = idx.get(e.start), b = idx.get(e.end);
      if (a == null || b == null) return;
      const left = (a / n) * 100, w = ((b - a + 1) / n) * 100;
      plot.append(el("div", { class: `rbd-mini-band ${cls}`, style: `left:${left}%;width:${w}%` }),
        el("span", { class: `rbd-mini-tag ${cls}`, style: `left:${left + w / 2}%` }, tag));
    };
    eps.forEach((e, k) => band(e, String(k + 1), "bomb"));
    surges.forEach((e, k) => band(e, LETTER(k), "surge"));
    const bars = el("div", { class: "rbd-mini-bars" });
    const tip = el("div", { class: "rbd-tip", role: "tooltip" });
    tip.hidden = true;
    const trow = (cls, label, value) => el("div", { class: "rbd-tip-r" }, cls ? el("span", { class: `rbd-key ${cls}` }) : null,
      el("span", { class: "l" }, label), el("b", {}, value));
    rows.forEach((r) => {
      const col = el("div", { class: "rbd-mini-col" },
        el("i", { class: "neg", style: `height:${(r.neg / max) * 100}%` }),
        el("i", { class: "pos", style: `height:${((r.n - r.neg) / max) * 100}%` }));
      col.addEventListener("mouseenter", () => {
        tip.replaceChildren(
          el("div", { class: "rbd-tip-d" }, day(r.date), r.rf ? el("span", { class: "rbd-tag" }, "Довтолгоо") : null),
          trow("pos", "Эерэг", fmt(r.n - r.neg)), trow("neg", "Сөрөг", fmt(r.neg)),
          trow("line", "Сөрөг хувь", pct(r.neg_share)), trow("base", "Хэвийн үед", pct(r.base_neg)));
        tip.hidden = false;
        const pr = plot.getBoundingClientRect(), cr = col.getBoundingClientRect(), tw = tip.offsetWidth || 190;
        const cx = cr.left - pr.left + cr.width / 2;
        tip.style.left = `${cx > pr.width / 2 ? cx - tw - 10 : cx + 10}px`;
        tip.style.top = "0px";
      });
      col.addEventListener("mouseleave", () => { tip.hidden = true; });
      bars.append(col);
    });
    plot.append(bars, tip);
    const ticks = el("div", { class: "rbd-mini-x" });
    [0, 0.25, 0.5, 0.75, 1].forEach((f) => ticks.append(el("span", {}, short(rows[Math.min(n - 1, Math.round(f * (n - 1)))].date))));
    wrap.append(plot, ticks);
    return wrap;
  }

  const TABS = [["change", "Өөрчлөлт"], ["daily", "Өдөр тутам"], ["events", "Үйл явдал"]];
  let ui = { open: false, tab: "change" };

  function render(res) {
    const eps = res.episodes, rows = res.rows, surges = res.surges || [];
    const nAll = rows.reduce((a, r) => a + r.n, 0);
    const nBad = rows.filter((r) => r.rf).reduce((a, r) => a + r.n, 0);
    const nClean = nAll - nBad;
    body.replaceChildren();

    // 1. дүгнэлт + 2 гол тоо
    const top = el("div", { class: eps.length ? "rbd-grid2" : "rbd-grid2 one" });
    if (eps.length) {
      top.append(verdict("bad", "alert", `Review bomb илэрлээ · ${eps.length} довтолгоо`,
        `Сүүлийн ${res.period} хоногт бичигдсэн бүх үнэлгээний ${pct(nBad / nAll)} нь довтолгоо илэрсэн өдрүүдэд харьяалагдаж байна.`),
        el("div", { class: "rbd-scores" },
          scoreCard("Steam-д харагдаж буй", res.posAll, nAll),
          el("span", { class: "rbd-arrow" }, icon("arrow", 16)),
          scoreCard("Бодит үнэлгээ", res.posClean, nClean, null, true)));
    } else {
      const bases = rows.map((r) => r.base_neg).filter(Number.isFinite).sort((a, b) => a - b);
      const base = bases.length ? bases[bases.length >> 1] : NaN;
      top.append(verdict("good", "check", "Review bomb илрээгүй",
        `Сүүлийн ${res.period} хоног хэвийн` + (Number.isFinite(base) ? ` · сөрөг ${pct(1 - res.posAll)}, хэвийн үед ${pct(base)}` : "") + "."),
        scoreCard(`${res.period} хоногийн үнэлгээ`, res.posAll, nAll, `${fmt(nAll)} үнэлгээ`, true));
    }
    body.append(top);

    // 2. жижиг график
    if (rows.length) body.append(miniChart(rows, eps, surges));

    // 3. «Дэлгэрэнгүй» товч + хураалттай хэсэг
    const detail = el("div", { class: "rbd-detail" });
    detail.hidden = !ui.open;
    const toggle = el("button", { class: "rbd-more", type: "button", "aria-expanded": String(ui.open), onclick: () => {
      ui.open = !ui.open;
      detail.hidden = !ui.open;
      toggle.setAttribute("aria-expanded", String(ui.open));
      toggle.firstChild.textContent = ui.open ? "Хураах" : "Дэлгэрэнгүй харах";
      chrome.storage.sync.set({ open: ui.open });
      if (ui.open) showTab(ui.tab);
    } }, el("span", {}, ui.open ? "Хураах" : "Дэлгэрэнгүй харах"), icon("chevron", 14));
    body.append(el("div", { class: "rbd-foot" }, toggle,
      el("span", { class: "rbd-foot-n" }, `${eps.length + surges.length ? `${eps.length + surges.length} үйл явдал` : "Үйл явдалгүй"}`)));

    // 4. табууд (идэвхтэй табыг л зурна)
    const tabbar = el("div", { class: "rbd-tabs", role: "tablist" });
    const pane = el("div", { class: "rbd-pane", role: "tabpanel" });
    const tabBtns = TABS.map(([k, label]) => {
      const b = el("button", { type: "button", role: "tab", onclick: () => showTab(k) }, label);
      tabbar.append(b);
      return [k, b];
    });
    function showTab(k) {
      ui.tab = k;
      chrome.storage.sync.set({ tab: k });
      tabBtns.forEach(([t, b]) => b.setAttribute("aria-selected", String(t === k)));
      pane.replaceChildren();
      if (k === "change") {
        if (eps.length) pane.append(comparison(res, nAll, nClean));
        else pane.append(el("div", { class: "rbd-note" }, "Довтолгоо илрээгүй тул үнэлгээ өөрчлөгдөөгүй."));
      } else if (k === "daily") {
        pane.append(el("div", { class: "rbd-card" },
          el("div", { class: "rbd-card-h" }, el("span", { class: "rbd-card-t" }, "Өдөр тутмын үнэлгээ"),
            el("span", { class: "rbd-legend" }, el("span", { class: "rbd-key pos" }), "Эерэг", el("span", { class: "rbd-key neg" }), "Сөрөг",
              eps.length ? el("span", { class: "rbd-key band" }) : null, eps.length ? "Довтолгоо" : null,
              surges.length ? el("span", { class: "rbd-key sband" }) : null, surges.length ? "Өсөлт" : null)),
          chart(rows, eps, surges)));
      } else {
        pane.append(timeline(res) || el("div", { class: "rbd-note" }, "Тэмдэглэх үйл явдал олдсонгүй."));
      }
    }
    const bs = rows.map((r) => r.base_neg).filter(Number.isFinite).sort((a, b) => a - b);
    const baseMed = bs.length ? bs[bs.length >> 1] : NaN;
    const z = res.zEpisodes.length ? res.zEpisodes.map((e) => range(e.start, e.end)).join(", ") : "илрээгүй";
    detail.append(tabbar, pane,
      baseMed >= 0.4 ? el("div", { class: "rbd-info" }, icon("error", 15), el("span", {},
        `Сөрөг хувь өмнө нь ч өндөр (${pct(baseMed)}) байсан тул «хэвийн түвшин» өссөн; зөвхөн түүнээс дээш өдрүүд тэмдэглэгдэнэ.`)) : null,
      el("details", { class: "rbd-how" }, el("summary", {}, "Хэрхэн тооцогддог вэ?"),
        el("div", {},
          el("p", {}, "Өдрийн үнэлгээний тоо, сөрөг хувийг тоглоомын хэвийн түвшинтэй (өмнөх 30 хоногийн медиан) харьцуулна."),
          el("p", {}, `Random Forest (${res.model.nTrees} мод): precision ${res.model.cv.precision}, recall ${res.model.cv.recall}, ` +
            `F1 ${res.model.cv.f1}. z-score: ${z}.`),
          el("p", { class: "muted" }, "Энэ нь «сэжигтэй» гэсэн дохио — сэтгэгдлийг уншиж шийдээрэй."))));
    body.append(detail);
    if (ui.open) showTab(ui.tab);
  }

  let timer = null, cancelled = false, port = null;
  function loading(done, total, t0) {
    const p = total ? done / total : 0;
    const left = total && done > 2 ? Math.max(1, Math.round(((Date.now() - t0) / done) * (total - done) / 1000)) : null;
    body.replaceChildren(el("div", { class: "rbd-loading" },
      el("div", { class: "rbd-lrow" },
        el("div", { class: "rbd-lt" }, total ? `Татаж байна · ${done}/${total} өдөр` : "Шалгаж байна…"),
        el("button", { class: "rbd-retry ghost", type: "button", onclick: cancel }, "Цуцлах")),
      el("div", { class: "rbd-progress", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": "100",
        "aria-valuenow": String(Math.round(p * 100)) }, el("b", { style: `width:${Math.max(3, p * 100)}%` })),
      el("div", { class: "rbd-ls" }, left ? `~${left} секунд үлдсэн` : "Анх удаа 30–60 секунд, дараа нь кэшээс."),
      el("div", { class: "rbd-skel" }, el("i"), el("i"), el("i"))));
  }

  function fail(message) {
    const v = verdict("err", "error", "Шалгаж чадсангүй", "Steam-тэй холбогдож чадсангүй. Түр хүлээгээд дахин оролдоно уу.");
    v.lastChild.append(el("button", { class: "rbd-retry", type: "button", onclick: () => start() }, "Дахин оролдох"),
      el("details", { class: "rbd-how" }, el("summary", {}, "Техникийн мэдээлэл"), el("div", {}, el("p", { class: "muted" }, String(message)))));
    body.replaceChildren(v);
  }

  function manual() {
    body.replaceChildren(el("div", { class: "rbd-manual" },
      el("span", {}, "Автомат шалгалт унтраалттай."),
      el("button", { class: "rbd-retry", type: "button", onclick: () => start(true) }, "Шалгах")));
  }

  function cancel() {
    cancelled = true;
    if (port) port.disconnect();
    port = null;
    refresh.disabled = false;
    segBtns.forEach(([, b]) => (b.disabled = false));
    manual();
  }

  async function start(force = false) {
    const st = await chrome.storage.sync.get({ period: 30, auto: true, open: false, tab: "change" });
    period = st.period;
    ui = { open: st.open, tab: st.tab };
    setPeriodUI();
    if (!st.auto && !force) { manual(); return; }
    cancelled = false;
    const t0 = Date.now();
    loading(0, 0, t0);
    refresh.disabled = true;
    segBtns.forEach(([, b]) => (b.disabled = true));
    port = chrome.runtime.connect({ name: "rbd" });
    const p = port;
    const finish = () => { refresh.disabled = false; segBtns.forEach(([, b]) => (b.disabled = false)); p.disconnect(); };
    p.onMessage.addListener((msg) => {
      if (cancelled) return;
      if (msg.type === "progress" && msg.total) loading(msg.done, msg.total, t0);
      else if (msg.type === "result") { render(msg.result); finish(); }
      else if (msg.type === "error") { fail(msg.message); finish(); }
    });
    p.postMessage({ type: "analyze", appid });
  }

  start();
})();
