const sel = document.getElementById("period");
chrome.storage.sync.get({ period: 30 }).then(({ period }) => (sel.value = String(period)));
sel.addEventListener("change", () => chrome.storage.sync.set({ period: Number(sel.value) }));

document.getElementById("clear").addEventListener("click", async () => {
  await chrome.runtime.sendMessage({ type: "clearCache" });
  document.getElementById("msg").textContent = "Цэвэрлэлээ";
});

chrome.runtime.sendMessage({ type: "modelInfo" }).then((m) => {
  if (!m) return;
  document.getElementById("info").textContent =
    `Загвар: Random Forest, ${m.nTrees} мод. Сургалтад ороогүй тоглоом дээр precision ${m.cv.precision}, ` +
    `recall ${m.cv.recall}, F1 ${m.cv.f1} (${m.cv.n_games} тоглоом, ${m.cv.n_days} өдөр).`;
});
