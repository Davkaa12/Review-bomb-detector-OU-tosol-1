// Steam дэлгүүрийн тоглоомын хуудсанд review bomb шалгалтын самбар нэмнэ.
(() => {
  const m = location.pathname.match(/^\/app\/(\d+)/);
  if (!m || document.getElementById("rbd-panel")) return;
  const appid = m[1];

  const el = (tag, attrs = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) k === "class" ? (e.className = v) : e.setAttribute(k, v);
    for (const c of kids) e.append(c);
    return e;
  };
  const pct = (x) => (Number.isFinite(x) ? `${Math.round(x * 100)}%` : "—");
  const fmt = (n) => n.toLocaleString("en-US");
  const md = (d) => d.slice(5).replace("-", ".");

  const body = el("div", { class: "rbd-body" }, "Шалгаж байна…");
  const btn = el("button", { class: "rbd-btn", type: "button", title: "Дахин шалгах" }, "↻");
  const panel = el("div", { id: "rbd-panel" },
    el("div", { class: "rbd-head" }, el("span", { class: "rbd-title" }, "Review Bomb Detector"), btn),
    body);

  const anchor = document.querySelector("#game_area_purchase") ||
    document.querySelector(".game_page_autocollapse_ctn") ||
    document.querySelector(".page_content_ctn");
  if (!anchor) return;
  anchor.parentNode.insertBefore(panel, anchor);

  function chart(rows) {
    const W = 600, H = 120, pad = 18, bw = W / rows.length;
    const max = Math.max(1, ...rows.map((r) => r.n));
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", `0 0 ${W} ${H + pad}`);
    svg.setAttribute("class", "rbd-chart");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "Өдөр тутмын эерэг ба сөрөг үнэлгээний тоо; илэрсэн довтолгооны өдрүүд тодруулсан");
    const rect = (x, y, w, h, cls) => {
      const r = document.createElementNS(ns, "rect");
      Object.entries({ x, y, width: w, height: Math.max(h, 0), class: cls }).forEach(([k, v]) => r.setAttribute(k, v));
      return r;
    };
    rows.forEach((r, i) => {
      const x = i * bw;
      const g = document.createElementNS(ns, "g");
      if (r.rf) g.append(rect(x, 0, bw, H, "rbd-flag"));
      const hNeg = (r.neg / max) * H, hPos = ((r.n - r.neg) / max) * H;
      g.append(rect(x + 1, H - hPos - hNeg, bw - 2, hPos, "rbd-pos"));
      g.append(rect(x + 1, H - hNeg, bw - 2, hNeg, "rbd-neg"));
      const t = document.createElementNS(ns, "title");
      t.textContent = `${r.date}: ${fmt(r.n)} үнэлгээ, ${pct(r.neg_share)} сөрөг; довтолгооны магадлал ${pct(r.proba)}`;
      g.append(t);
      svg.append(g);
    });
    [0, rows.length - 1].forEach((i) => {
      const t = document.createElementNS(ns, "text");
      t.setAttribute("x", i ? W : 0);
      t.setAttribute("y", H + 14);
      t.setAttribute("text-anchor", i ? "end" : "start");
      t.textContent = md(rows[i].date);
      svg.append(t);
    });
    return svg;
  }

  function render(res) {
    body.textContent = "";
    const eps = res.episodes;
    if (eps.length) {
      body.append(el("div", { class: "rbd-status rbd-warn" },
        `⚠ Сүүлийн ${res.period} хоногт review bomb илэрсэн (${eps.length} удаа)`));
      const ul = el("ul", { class: "rbd-eps" });
      for (const e of eps) {
        ul.append(el("li", {}, `${e.start === e.end ? e.start : `${e.start} … ${md(e.end)}`}: ` +
          `${e.days} хоног, ${fmt(e.n)} үнэлгээ, ${pct(e.n ? e.neg / e.n : NaN)} нь сөрөг`));
      }
      body.append(ul);
      body.append(el("div", { class: "rbd-score" },
        `Эерэг үнэлгээ (${res.period} хоног): ${pct(res.posAll)} → довтолгооны өдрийг хасвал `,
        el("b", {}, pct(res.posClean))));
    } else {
      body.append(el("div", { class: "rbd-status rbd-ok" },
        `✓ Сүүлийн ${res.period} хоногт review bomb илрээгүй`));
      body.append(el("div", { class: "rbd-score" }, `Эерэг үнэлгээ (${res.period} хоног): ${pct(res.posAll)}`));
    }
    if (res.rows.length) body.append(chart(res.rows));
    body.append(el("div", { class: "rbd-legend" },
      el("span", { class: "rbd-sw rbd-pos" }), "эерэг ",
      el("span", { class: "rbd-sw rbd-neg" }), "сөрөг ",
      el("span", { class: "rbd-sw rbd-flag" }), "илэрсэн довтолгоо"));
    const z = res.zEpisodes.length ? res.zEpisodes.map((e) => `${md(e.start)}–${md(e.end)}`).join(", ") : "илрээгүй";
    body.append(el("div", { class: "rbd-note" },
      `Random Forest (${res.model.nTrees} мод; судалгаанд шинэ тоглоом дээр F1 ${res.model.cv.f1}). ` +
      `Энгийн z-score дүрэм: ${z}. Valve-ийн off-topic тэмдэглэгээнд суралцсан тул магадлалын үнэлгээ, баталгаа биш.`));
  }

  function start() {
    body.textContent = "Steam-ээс өдөр тутмын үнэлгээг татаж байна…";
    btn.disabled = true;
    const port = chrome.runtime.connect({ name: "rbd" });
    port.onMessage.addListener((msg) => {
      if (msg.type === "progress" && msg.total) {
        body.textContent = `Steam-ээс өдөр тутмын үнэлгээг татаж байна… ${msg.done}/${msg.total} өдөр`;
      } else if (msg.type === "result") {
        render(msg.result);
        btn.disabled = false;
        port.disconnect();
      } else if (msg.type === "error") {
        body.textContent = "";
        body.append(el("div", { class: "rbd-status rbd-err" }, `Алдаа: ${msg.message}`));
        btn.disabled = false;
        port.disconnect();
      }
    });
    port.postMessage({ type: "analyze", appid });
  }

  btn.addEventListener("click", start);
  start();
})();
