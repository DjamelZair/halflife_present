// renameNote, run through the app's own code, so the test cannot drift from the browser.
import { readFileSync } from "node:fs";
import { renameNote } from "../web/js/lookup.js";

const cases = JSON.parse(readFileSync(0, "utf8"));
console.log(JSON.stringify(cases.map((c) => renameNote(c))));
