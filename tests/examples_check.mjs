// does the examples row ever contain the pair you are already looking at?
// python sends the pairs to ask about, this runs the lab's own filter on them.
// node tests/examples_check.mjs  < payload.json
import { readFileSync } from "node:fs";
import { EXAMPLES, examplePairs } from "../web/js/lab-story-model.js";

const asked = JSON.parse(readFileSync(0, "utf8"));
console.log(JSON.stringify({
  all: EXAMPLES,
  offered: asked.map(([a, b]) => ({ pair: [a, b], shown: examplePairs(a, b) })),
}));
