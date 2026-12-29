// renameNote, run through the app's own code, so the test cannot drift from the browser.
import { readFileSync } from "node:fs";
import { renameNote } from "../web/js/lookup.js";

const cases = JSON.parse(readFileSync(0, "utf8"));
// the two halves come back separately now: our own prose, and anything of PubChem's the screen
// is repeating. The test reads both, so a title cannot drift back into the sentence unnoticed
console.log(JSON.stringify(cases.map((c) => renameNote(c))));
