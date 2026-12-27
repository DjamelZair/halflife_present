// the name folds, run through the app's own code, so the test cannot drift from the browser.
import { readFileSync } from "node:fs";
import { euKey } from "../web/js/eu.js";

const { names, typed } = JSON.parse(readFileSync(0, "utf8"));
const buckets = new Map();
for (const n of names) {
  const k = euKey(n);
  buckets.set(k, [...(buckets.get(k) ?? []), n]);
}
console.log(JSON.stringify({
  keys: buckets.size,
  collisions: [...buckets.values()].filter((v) => v.length > 1),
  // what a typed spelling finds, which is the whole point of folding both sides
  found: Object.fromEntries(typed.map((t) => [t, buckets.get(euKey(t))?.[0] ?? null])),
  // what each fold has to work on, counted on the table itself rather than asserted in prose
  reachable: names.filter((n) => n.includes("ph")).length,
  endingInE: names.filter((n) => /e$/.test(n.toLowerCase())).length,
  doubleVowel: names.filter((n) => /^(chlor|brom)/.test(n.toLowerCase())).length,
}));
