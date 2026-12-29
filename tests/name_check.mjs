// displayName and nameWeHold, run through the app's own code, so the test cannot drift from the
// browser. `held` arrives as a list of our own spellings and becomes the Map app.js builds.
import { readFileSync } from "node:fs";
import { displayName, nameWeHold } from "../web/js/lookup.js";

const cases = JSON.parse(readFileSync(0, "utf8"));
console.log(JSON.stringify(cases.map(({ typed = "", title = "", names = {}, held = [] }) => {
  const map = new Map(held.map((d) => [d.toLowerCase(), d]));
  return { name: displayName(title, names, { typed, held: map }),
           ours: Boolean(nameWeHold(typed, title, names, map)) };
})));
