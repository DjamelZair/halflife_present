/* The synapse's parts and its findings, kept apart from the drawing so node can read them.

   The heart is a mesh from CT images and this is not. Every line of the synapse is authored, there is
   no scan behind it and no atlas it was traced from, and the page says so where it cannot be missed.
   That difference is the reason the two views are drawn with different machinery: the heart loads a
   glTF and this loads nothing, because a diagram that arrived through the same pipeline as a scan
   starts to look like one.

   Two findings here, and they are deliberately about opposite ends of the same gap. Reuptake blockade
   happens on the releasing side and shows as transmitter staying in the cleft. Receptor blockade
   happens on the receiving side and shows as transmitter arriving at a receptor that does not answer.
   If both looked like "the synapse gets busier" the drawing would be decoration. */

import { defineOrgan } from "./organ-scene.js";

// the releasing side, the gap, and the receiving side. every one of these is its own element with its
// own id in the drawing, so a finding can name exactly one of them and nothing else moves
export const TERMINAL = ["terminal-bouton", "terminal-membrane"];
export const CLEFT = ["cleft", "transmitter"];
export const POST = ["post-membrane", "post-dendrite"];

/** Drawn and lit by nothing.
 *
 *  A synapse without vesicles is not a synapse, and a transmitter that is never broken down is a
 *  half truth, so both are in the picture. Neither has a row in data/target_effects.csv, so neither
 *  is ever the subject of a finding, and the legend does not mention them. defineOrgan enforces all
 *  three of those. The renderer gives them the same tone pipeline as everything else, so the day a
 *  vesicular transporter row exists they light with no new drawing code. */
const SILENT = [["vesicles", "vesicle"], ["enzyme", "enzyme"]];

/** The findings. Every timing here is the shape of the thing, never a measurement, and the page never
 *  puts a number on any of it. */
export const FINDINGS = {
  none: {
    id: "none",
    lit: [],
    // how long transmitter lingers in the cleft as a fraction of one release cycle, whether it leaves
    // through the transporter, and how strongly the receiving side answers. the resting values, which
    // the other two are read against
    linger: 0.26, clears: true, answer: 1,
    legend: [["Nothing lit", "no pharmacodynamic finding for this pair, so nothing is marked"]],
  },
  reuptake: {
    id: "reuptake",
    lit: ["transporter"],
    // the transmitter is not carried back in, so it does not leave through the transporter. it fades
    // where it is instead, which is the honest shape of the claim: the way out is the thing blocked
    linger: 0.88, clears: false, answer: 1,
    legend: [
      ["Reuptake transporter", "lit, this finding is about carrying the transmitter back in"],
      ["Postsynaptic receptor", "not lit, this finding is not about the receiving side"],
      ["Presynaptic terminal", "not lit, this finding is not about how much is released"],
    ],
  },
  receptor: {
    id: "receptor",
    lit: ["receptor"],
    // this finding is not about clearing, only about the answer at the far side. a drug that is an
    // antagonist at the receptor is one the transmitter reaches and the receptor does not answer
    linger: 0.26, clears: true, answer: 0.12,
    legend: [
      ["Postsynaptic receptor", "lit, this finding is about the receptor the transmitter arrives at"],
      ["Reuptake transporter", "not lit, this finding is not about clearing the cleft"],
      ["Presynaptic terminal", "not lit, this finding is about the receiving side of the gap"],
    ],
  },
};

// throws at load if a finding names a part this drawing does not have, if a "not lit" line slips into
// saying the drugs leave something alone, or if the vesicles or the enzyme are lit or explained
export const SYNAPSE = defineOrgan({
  id: "synapse",
  structures: [...TERMINAL, ...CLEFT, ...POST, "vesicles", "enzyme", "transporter", "receptor"],
  silent: SILENT,
  findings: FINDINGS,
});
