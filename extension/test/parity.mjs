// JS илрүүлэгч Python-тай ижил үр дүн өгч байгааг шалгана: node extension/test/parity.mjs
import { readFileSync } from "node:fs";
import { rfProba, features, analyze } from "../detector.js";

const here = (f) => new URL(f, import.meta.url);
let fail = 0;

const vec = JSON.parse(readFileSync(here("test_vectors.json"), "utf8"));
let maxErr = 0;
for (const { x, p } of vec) maxErr = Math.max(maxErr, Math.abs(rfProba(x.map((v) => (v === null ? NaN : v))) - p));
console.log(`RF магадлал: ${vec.length} жишээ, хамгийн их зөрүү ${maxErr.toExponential(2)}`);
if (maxErr > 1e-4) fail++;

const days = JSON.parse(readFileSync(here("z_vectors.json"), "utf8"));
const f = features(days);
let zErr = 0, nanMismatch = 0;
days.forEach((d, i) => {
  for (const [py, js] of [[d.z_n, f[i].z_n_reviews], [d.z_neg, f[i].z_neg_share]]) {
    if (py === null) { if (Number.isFinite(js)) nanMismatch++; }
    else if (!Number.isFinite(js)) nanMismatch++;
    else zErr = Math.max(zErr, Math.abs(py - js));
  }
});
console.log(`z-score: ${days.length} өдөр, хамгийн их зөрүү ${zErr.toExponential(2)}, NaN зөрүү ${nanMismatch}`);
if (zErr > 1e-3 || nanMismatch) fail++;

const a = analyze(days);
const truth = days.filter((d) => d.is_bomb_day).map((d) => d.date);
console.log(`Helldivers 2: үнэн довтолгоо ${truth[0]}…${truth.at(-1)}; RF цонх`, a.episodes.map((e) => `${e.start}…${e.end}`),
  "z-score цонх", a.zEpisodes.map((e) => `${e.start}…${e.end}`));

console.log(fail ? "АМЖИЛТГҮЙ" : "OK");
process.exit(fail ? 1 : 0);
