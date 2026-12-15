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

// Steam API-аас JSON авна: 429/5xx/сүлжээний алдаанд хүлээгээд дахин оролдоно
async function apiGet(url) {
  let delay = 2000;
  for (let attempt = 0; attempt < 6; attempt++) {
    await throttle();
    let r;
    try {
      r = await fetch(url, { credentials: "omit" });
    } catch (e) {
      r = null;
    }
    if (r && r.ok) return r.json();
    if (r && r.status < 500 && r.status !== 429) throw new Error(`Steam API HTTP ${r.status}`);
    await sleep(delay);
    delay = Math.min(delay * 2, 30000);
  }
  throw new Error("Steam API хариу өгөхгүй байна (HTTP 429 / сүлжээ). Түр хүлээгээд дахин оролдоно уу.");
}

const reviewsUrl = (params) => `${API}?input_json=${encodeURIComponent(JSON.stringify(params))}`;
const dayStart = (d) => Date.parse(d + "T00:00:00Z") / 1000;

// Нэг өдрийн (UTC) нийт ба сөрөг үнэлгээний тоо — fetch_daily_counts.day_counts-тай ижил хүсэлт
async function dayCounts(appid, date) {
  const s = dayStart(date);
  const j = await apiGet(reviewsUrl({
    appid, filter: 1, languages: ["all"], purchase_type: 1, num_per_page: 1, cursor: "*",
    filter_offtopic_activity: false, date_range_start: s, date_range_end: s + 86399,
  }));
  const q = j?.response?.query_summary ?? {};
  return [q.total_reviews | 0, q.total_negative | 0];
}

// Хөгжүүлэгчийн албан ёсны мэдэгдлүүд (шинэчлэлт, хямдрал, үйл явдал) — үнэлгээ өөрчлөгдсөн шалтгааныг тайлбарлахад
async function officialNews(appid, fromDate) {
  const url = `https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=${appid}&count=100&maxlength=1` +
    `&feeds=steam_community_announcements&format=json`;
  const items = (await apiGet(url))?.appnews?.newsitems ?? [];
  const from = dayStart(fromDate);
  return items.filter((n) => n.date >= from).map((n) => {
    const t = n.title || "";
    const kind = (n.tags || []).includes("patchnotes") || /update|patch|hotfix|season|\b\d+\.\d+(\.\d+)?\b/i.test(t) ? "update"
      : /sale|free|discount|% off|weekend|giveaway|price/i.test(t) ? "sale" : "news";
    return { date: iso(n.date * 1000), title: t, url: /^https:\/\//.test(n.url) ? n.url : "", kind };
  }).sort((a, b) => a.date.localeCompare(b.date));
}

// Тухайн хугацааны хамгийн их «тустай» гэж санал авсан сэтгэгдлүүд (review_type 1 = эерэг, 2 = сөрөг)
async function topReviews(appid, start, end, type) {
  for (const languages of [["english"], ["all"]]) {
    const j = await apiGet(reviewsUrl({
      appid, filter: 0, languages, review_type: type, purchase_type: 1, num_per_page: 3, cursor: "*",
      filter_offtopic_activity: false, date_range_start: dayStart(start), date_range_end: dayStart(end) + 86399,
    }));
    const rs = (j?.response?.reviews ?? []).filter((r) => (r.review || "").trim().length >= 15);
    if (rs.length) return rs.slice(0, 2).map((r) => ({
      text: r.review.replace(/\[\/?[a-z0-9*]+[^\]]*\]/gi, "").replace(/\s+/g, " ").trim().slice(0, 260),
      votes: r.votes_up | 0,
      hours: Math.round((r.author?.playtime_at_review ?? 0) / 60),
      up: !!r.voted_up,
    }));
  }
  return [];
}

// Илэрсэн үйл явдал бүрд: ойролцоох мэдэгдэл (эхлэхээс 7 хоногийн өмнөөс дуустал) ба жишээ сэтгэгдэл
async function explain(appid, events, news, type) {
  for (const w of events) {
    const lo = iso(Date.parse(w.start) - 7 * 86400e3);
    w.news = news.filter((n) => n.date >= lo && n.date <= w.end);
    const key = `rev:${appid}:${type}:${w.start}:${w.end}`;
    let got = (await chrome.storage.local.get(key))[key];
    if (!got) {
      try {
        got = await topReviews(appid, w.start, w.end, type);
        await chrome.storage.local.set({ [key]: got });
      } catch (e) {
        got = [];
      }
    }
    w.reviews = got;
  }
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
  // шалтгааны тайлбар нь нэмэлт: алдаа гарвал үндсэн үр дүнг хаахгүй
  let news = [];
  try {
    news = await officialNews(appid, dates[BASELINE_DAYS - 7]);
  } catch (e) {
    news = [];
  }
  await explain(appid, res.episodes, news, 2);
  await explain(appid, res.surges, news, 1);
  return { appid, period, ...res, news: news.filter((n) => n.date >= dates[BASELINE_DAYS]),
    rows: res.rows.filter((r) => r.scored), model: MODEL_INFO };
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
