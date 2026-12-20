// prints what the Lab makes of typed names and of pairs with no PK finding.
// tests/test_halflife.py compares it, so the browser logic is checked against the real FDA tables
// node tests/resolve_check.mjs cyp.json model.json typed1 typed2 -- a,b c,d

import { readFileSync } from "node:fs";
import { matchList, nearest, resolveMessage, resolveName } from "../web/js/resolve.js";
import { buildNoFinding, noFindingWords } from "../web/js/lab-story-model.js";

const args = process.argv.slice(2);
const [cypPath, modelPath, ...rest] = args;
const split = rest.indexOf("--");
const typed = rest.slice(0, split);
const pairs = rest.slice(split + 1);
const read = (path) => JSON.parse(readFileSync(path, "utf8"));
const cyp = read(cypPath);
const model = read(modelPath);
const drugs = [...new Set([...cyp.rows, ...cyp.transporters].map((r) => r.drug))].sort((x, y) => x.localeCompare(y));

console.log(JSON.stringify({
  drugs: drugs.length,
  resolved: typed.map((text) => {
    const result = resolveName(text, drugs, model.names);
    return { ...result, matchCount: result.matches.length, matches: result.matches.slice(0, 5), message: resolveMessage(result) };
  }),
  lists: typed.map((text) => matchList(text, drugs, 5)),
  nearestTo: typed.map((text) => nearest(text.toLowerCase(), drugs)),
  noFinding: pairs.map((pair) => {
    const [a, b] = pair.split(",");
    const result = buildNoFinding({ cyp, model, a, b });
    return {
      reason: result.reason,
      sharedNames: result.sharedNames,
      gateCount: { a: result.gates.a.length, b: result.gates.b.length },
      inTable: result.inTable,
      anyWeak: [...result.gates.a, ...result.gates.b].some((g) => g.weak),
      words: noFindingWords(result),
    };
  }),
}));
