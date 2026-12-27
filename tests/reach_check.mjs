// what answer shape does each pair land on? python sends the pairs and the tables, this runs the
// lab's own classifier on them so the test can never drift from what the screen actually decides.
// node tests/reach_check.mjs  < payload.json
import { readFileSync } from "node:fs";
import { buildNoFinding } from "../web/js/lab-story-model.js";
import { checkPair, checkTransporters } from "../web/js/m12.js";

const input = JSON.parse(readFileSync(0, "utf8"));
const cyp = { rows: input.rows, transporters: input.transporters };

console.log(JSON.stringify({
  shapes: input.pairs.map(([a, b]) => {
    // the same two questions lab.js asks, in the same order: is there a kinetic finding at all,
    // and if not, which of the three silences is it
    const kinetic = checkPair(input.rows, a, b, input.model.roles).length > 0
                 || checkTransporters(input.transporters, a, b).length > 0;
    if (kinetic) return { pair: [a, b], shape: "pk" };
    return { pair: [a, b], shape: buildNoFinding({ cyp, model: input.model, a, b }).reason };
  }),
}));
