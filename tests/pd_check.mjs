// prints what the app makes of a pharmacodynamic pair, so tests/test_halflife.py can check the browser
// logic against the real tables rather than against a fixture that agrees with it
// node tests/pd_check.mjs pd.json a,b c,d

import { readFileSync } from "node:fs";
import { pdFindings, pdKnows, restsOn } from "../web/js/pd.js";

const [pdPath, ...pairs] = process.argv.slice(2);
const pd = JSON.parse(readFileSync(pdPath, "utf8"));

const out = pairs.map((pair) => {
  const [a, b] = pair.split(",");
  const found = pdFindings(pd, a, b);
  return {
    pair,
    knows: { a: pdKnows(pd, a), b: pdKnows(pd, b) },
    count: found.length,
    findings: found.map((f) => ({
      effect: f.effect,
      says: f.says,
      qt: f.qt,
      basis: f.basis.map((row) => row.target),
      sides: f.sides.map((s) => ({
        drug: s.drug,
        targets: (s.targets ?? []).map((t) => `${t.target} (${t.action}) ${t.source}`),
        qtLabel: s.qt ? s.qt.label : null,
      })),
      restsOn: restsOn(f),
    })),
  };
});

console.log(JSON.stringify(out));
