const segs = [...document.querySelectorAll(".seg button")];
const mark = (p) => segs.forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.p) === p)));
chrome.storage.sync.get({ period: 30 }).then(({ period }) => mark(period));
segs.forEach((b) => b.addEventListener("click", async () => {
  const p = Number(b.dataset.p);
  await chrome.storage.sync.set({ period: p });
  mark(p);
}));

document.getElementById("clear").addEventListener("click", async () => {
  await chrome.runtime.sendMessage({ type: "clearCache" });
  document.getElementById("msg").textContent = "✓ Цэвэрлэлээ";
});

chrome.runtime.sendMessage({ type: "modelInfo" }).then((m) => {
  if (!m) return;
  document.getElementById("p").textContent = m.cv.precision.toFixed(2);
  document.getElementById("r").textContent = m.cv.recall.toFixed(2);
  document.getElementById("f").textContent = m.cv.f1.toFixed(2);
  document.getElementById("info").textContent =
    `${m.cv.n_games} тоглоом · ${m.cv.n_days} өдөр`;
});

const auto = document.getElementById("auto");
chrome.storage.sync.get({ auto: true }).then((v) => (auto.checked = v.auto));
auto.addEventListener("change", () => chrome.storage.sync.set({ auto: auto.checked }));
const countCache = () => chrome.storage.local.get(null).then((all) => {
  const n = Object.keys(all).filter((k) => k.startsWith("days:")).length;
  document.getElementById("cached").textContent = `Кэшэд ${n} тоглоом хадгалагдсан`;
});
countCache();
document.getElementById("clear").addEventListener("click", () => setTimeout(countCache, 300));
