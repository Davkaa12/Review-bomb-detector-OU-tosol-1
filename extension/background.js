// Service worker: Steam API-аас өдөр тутмын үнэлгээний тоог татаж, кэшлэж, илрүүлэгчийг ажиллуулна.
import { analyze, MODEL_INFO } from "./detector.js";

const API = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/";
const BASELINE_DAYS = 37;        // суурь: өмнөх 30 хоног + алгасах 7 хоног
const MIN_INTERVAL_MS = 350;     // хүсэлт хоорондын хамгийн бага зай
const CONCURRENCY = 2;
const FRESH_MS = 6 * 3600e3;     // сүүлийн 2 өдрийн тоо өөрчлөгдөж болох тул 6 цагийн дараа дахин татна
const DEFAULTS = { period: 30 };

const iso = (t) => new Date(t).toISOString().slice(0, 10);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let lastCall = 0;
async function throttle() {
  const now = Date.now();
  const at = Math.max(now, lastCall + MIN_INTERVAL_MS);
  lastCall = at;
  if (at > now) await sleep(at - now);
}

// Нэг өдрийн (UTC) нийт ба сөрөг үнэлгээний тоо — fetch_daily_counts.day_counts-тай ижил хүсэлт
async function dayCounts(appid, date) {
  const s = Date.parse(date + "T00:00:00Z") / 1000;
  const params = {
    appid, filter: 1, languages: ["all"], purchase_type: 1, num_per_page: 1, cursor: "*",
    filter_offtopic_activity: false, date_range_start: s, date_range_end: s + 86399,
  };
  const url = `${API}?input_json=${encodeURIComponent(JSON.stringify(params))}`;
  let delay = 2000;
  for (let attempt = 0; attempt < 6; attempt++) {
    await throttle();
    let r;
    try {
      r = await fetch(url, { credentials: "omit" });
    } catch (e) {
      r = null;
    }
    if (r && r.ok) {
      const q = (await r.json())?.response?.query_summary ?? {};
      return [q.total_reviews | 0, q.total_negative | 0];
    }
    if (r && r.status < 500 && r.status !== 429) throw new Error(`Steam API HTTP ${r.status}`);
    await sleep(delay);
    delay = Math.min(delay * 2, 30000);
  }
  throw new Error("Steam API хариу өгөхгүй байна (HTTP 429 / сүлжээ). Түр хүлээгээд дахин оролдоно уу.");
}

async function loadCache(appid) {
  const key = `days:${appid}`;
  return (await chrome.storage.local.get(key))[key] ?? {};
}

async function run(appid, onProgress) {
  const { period } = { ...DEFAULTS, ...(await chrome.storage.sync.get(DEFAULTS)) };
  const today = Date.parse(iso(Date.now()) + "T00:00:00Z");
  const dates = [];
  for (let k = period + BASELINE_DAYS; k >= 1; k--) dates.push(iso(today - k * 86400e3)); // өнөөдрийг (дуусаагүй) оруулахгүй

  const cache = await loadCache(appid);
  const stale = (d) => {
    const c = cache[d];
    if (!c) return true;
    const recent = today - Date.parse(d + "T00:00:00Z") <= 2 * 86400e3;
    return recent && Date.now() - c[2] > FRESH_MS;
  };
  const todo = dates.filter(stale);
  let done = 0;
  onProgress(0, todo.length);

  const queue = [...todo];
  const worker = async () => {
    while (queue.length) {
      const d = queue.shift();
      let n, neg;
      try {
        [n, neg] = await dayCounts(appid, d);
      } catch (e) {
        queue.length = 0; // нөгөө worker-ийг зогсооно
        throw e;
      }
      cache[d] = [n, neg, Date.now()];
      onProgress(++done, todo.length);
    }
  };
  try {
    await Promise.all(Array.from({ length: Math.min(CONCURRENCY, todo.length) }, worker));
  } finally {
    // алдаа гарсан ч татсан өдрүүдээ хадгална; зөвхөн хэрэгтэй хугацааг үлдээнэ
    const keep = Object.fromEntries(dates.filter((d) => cache[d]).map((d) => [d, cache[d]]));
    await chrome.storage.local.set({ [`days:${appid}`]: keep });
  }

  const days = dates.map((d) => ({ date: d, n: cache[d][0], neg: cache[d][1] }));
  const res = analyze(days, dates[BASELINE_DAYS]);
  return { appid, period, ...res, rows: res.rows.filter((r) => r.scored), model: MODEL_INFO };
}

chrome.runtime.onConnect.addListener((port) => {
  if (port.name !== "rbd") return;
  port.onMessage.addListener(async (msg) => {
    if (msg.type !== "analyze") return;
    try {
      const result = await run(Number(msg.appid), (done, total) => port.postMessage({ type: "progress", done, total }));
      port.postMessage({ type: "result", result });
    } catch (e) {
      port.postMessage({ type: "error", message: String(e.message || e) });
    }
  });
});

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  if (msg?.type === "clearCache") {
    chrome.storage.local.clear().then(() => reply({ ok: true }));
    return true;
  }
  if (msg?.type === "modelInfo") reply(MODEL_INFO);
});
