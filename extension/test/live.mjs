// Background-ийг Chrome-гүйгээр бодит Steam API дээр турших: node extension/test/live.mjs <appid> [period]
const [appid = "553850", period = "30"] = process.argv.slice(2);
const store = {};
let onConnect;
globalThis.chrome = {
  storage: {
    local: { get: async (k) => ({ [k]: store[k] }), set: async (o) => Object.assign(store, o), clear: async () => {} },
    sync: { get: async (d) => ({ ...d, period: Number(period) }) },
  },
  runtime: { onConnect: { addListener: (f) => (onConnect = f) }, onMessage: { addListener: () => {} } },
};
await import("../background.js");
const t0 = Date.now();
await new Promise((resolve) => {
  onConnect({
    name: "rbd",
    onMessage: { addListener: (f) => setTimeout(() => f({ type: "analyze", appid }), 0) },
    postMessage: (m) => {
      if (m.type === "progress" && (m.done % 20 === 0 || m.done === m.total)) console.log(`  ${m.done}/${m.total}`);
      if (m.type === "error") { console.log("АЛДАА:", m.message); resolve(); }
      if (m.type === "result") {
        const r = m.result;
        console.log(`appid ${appid}: ${r.nScored} өдөр шинжилсэн, ${((Date.now() - t0) / 1000).toFixed(0)}с`);
        console.log("RF цонх:", r.episodes, "\nz-score цонх:", r.zEpisodes);
        console.log(`эерэг: ${(r.posAll * 100).toFixed(1)}% -> хассанаар ${(r.posClean * 100).toFixed(1)}%`);
        console.log("хамгийн өндөр магадлалтай 5 өдөр:", r.rows.sort((a, b) => b.proba - a.proba).slice(0, 5)
          .map((x) => `${x.date} n=${x.n} neg=${(x.neg_share * 100).toFixed(0)}% p=${x.proba.toFixed(2)}`));
        resolve();
      }
    },
  });
});
