/* The synapse view. One drawing, three findings, and nothing in it came from a scan.

   The heart loads a mesh built from CT images and is careful to say which parts of it are drawn. This
   has no such split: every line here is authored, so the honesty problem is the opposite one. There is
   nothing to attribute and nothing to protect, and the only thing the page owes the reader is to say
   plainly that it is a diagram. That is also why this is SVG and the heart is three.js. A diagram that
   arrived through the same loader as a scan would borrow the scan's authority, and I would rather the
   two look like different kinds of object, because they are.

   Every part is an element with its own id, so a finding names one of them and nothing else moves.

   Colour is mixed here in plain sRGB, which is what the heart had to be talked into doing: three.js
   keeps colours linear and lerps there, so a 26% mix of a dark base towards a bright tone landed about
   46% of the way across in sRGB and the lit structure came out white. SVG has no such trap, the numbers
   mean what they look like, so the same TONE constants give the same result on both views. */

import { contrast, legendFor, mixHex, stepUntilVisible, structureTone, TONE }
  from "./organ-scene.js";
import { FINDINGS, SYNAPSE } from "./synapse-findings.js";

export { FINDINGS, SYNAPSE, legendFor };

const NS = "http://www.w3.org/2000/svg";
const VIEW = { w: 440, h: 340 };

// one release and clear takes this long. slow enough to follow, short enough that a card sitting on a
// page does not feel like it is waiting for you
export const CYCLE = 3.4;
const DOTS = 14;

const node = (name, attrs = {}) => {
  const element = document.createElementNS(NS, name);
  for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
  return element;
};

/* ---------- colour ---------- */

// the mixing, the luminance and the contrast ratio all come from organ-scene.js now. they used to
// live here as well, and two implementations of a contrast ratio is how a floor gets measured one
// way in the drawing and another way in the test
const mix = mixHex;

/** The tone one part wears under one finding. inside is 1 here: a synapse has no outside state to
 *  open from, the drawing is the inside. */
export function toneOf(finding, part, palette) {
  const tone = structureTone(finding, part, 1, { renderer: "drawing" });
  let colour = mix(palette.cell, palette.lit, tone.litMix);
  colour = mix(colour, palette.recede, tone.recedeMix);
  return { colour, alpha: 1 - tone.alphaMix, state: tone.state };
}

/** A structure that is drawn and can never light. It still has to be plainly there: the vesicles sat
 *  at 1.33:1 against the terminal around them, under the point of being seen at all, and an
 *  enforcement in defineOrgan about something nobody can see protects nothing.
 *
 *  The fill stays near whatever it sits on, so a silent structure adds no brightness to the card and
 *  can never be mistaken for the signal. The outline does the work, stepped towards the secondary
 *  text colour until it clears the contract's floor against that host. Never towards the lit tone:
 *  that is the one colour on the card that means something, and an outline in it would say the
 *  vesicles were the subject of the finding. */
export function silentTone(finding, part, palette) {
  // the cleft is painted at a third of its opacity, so what is actually behind the enzyme is the
  // panel with a third of the cleft over it rather than the cleft's own colour
  const behind = part === "enzyme"
    ? mix(palette.edge, toneOf(finding, "cleft", palette).colour, 0.34)
    : toneOf(finding, "terminal-bouton", palette).colour;
  return {
    behind,
    fill: mix(behind, palette.recede, 0.25),
    stroke: stepUntilVisible(behind, palette.ink, TONE.silentFloor),
  };
}

/* ---------- the drawing ---------- */

// The releasing side, the gap and the receiving side. The numbers are a composition, not a
// measurement: nothing here is drawn to scale and the page says so.
//
// The gap gets a third of the height, which is nothing like a real synapse and is the point. Every
// finding we have is about something that happens at one of its two faces, so a drawing where the
// two faces nearly touch, which is the honest proportion, is a drawing where the subject is too
// small to see. The receiving side runs off both edges because it is a surface, not an object.
const CLEFT_TOP = 124, CLEFT_FLOOR = 212;
const GATE_X = 104;     // where the reuptake transporter sits in the presynaptic membrane
const RECEPTOR_X = 268; // where the receptor sits in the postsynaptic membrane

const SHAPE = {
  bouton: "M150 -12 H290 C362 8 398 58 398 104 V124 H42 V104 C42 58 78 8 150 -12 Z",
  dendrite: `M-10 ${CLEFT_FLOOR} H450 V344 H-10 Z`,
};
const VESICLES = [[112, 78, 12], [154, 54, 10], [198, 82, 13], [244, 54, 11],
                  [288, 78, 12], [328, 58, 9], [156, 98, 8], [262, 100, 9]];

/** Builds the whole drawing once and hands back the elements the frame loop moves. */
export function buildSynapse(svg) {
  svg.setAttribute("viewBox", `0 0 ${VIEW.w} ${VIEW.h}`);
  svg.setAttribute("role", "img");
  svg.replaceChildren();

  const parts = {};
  const add = (id, element) => { parts[id] = element; svg.append(element); return element; };

  add("cleft", node("rect", { x: -10, y: CLEFT_TOP, width: 460, height: CLEFT_FLOOR - CLEFT_TOP }));
  add("terminal-bouton", node("path", { d: SHAPE.bouton }));
  add("post-dendrite", node("path", { d: SHAPE.dendrite }));

  // the two membranes, the faces that look at each other across the gap. they are the only parts
  // drawn as a band rather than a body, because a membrane is what a finding happens at
  add("terminal-membrane", node("rect", { x: 42, y: CLEFT_TOP - 8, width: 356, height: 9, rx: 4 }));
  add("post-membrane", node("rect", { x: -10, y: CLEFT_FLOOR - 1, width: 460, height: 12 }));

  // drawn and lit by nothing. a synapse without vesicles is not a synapse, and the drawing would be
  // telling a half truth if the transmitter were never broken down. synapse-findings.js marks both
  // silent and defineOrgan refuses any finding that lights one or any legend that mentions one
  const vesicles = add("vesicles", node("g", {}));
  for (const [cx, cy, r] of VESICLES) vesicles.append(node("circle", { cx, cy, r }));
  const enzyme = add("enzyme", node("g", {}));
  enzyme.append(node("circle", { cx: 372, cy: CLEFT_FLOOR - 9, r: 10 }));
  enzyme.append(node("circle", { cx: 387, cy: CLEFT_FLOOR - 16, r: 7 }));

  // the two parts a finding can be about. both are barrels through a membrane, so the thing that
  // tells them apart is which membrane, not what they look like
  add("transporter", node("rect", { x: GATE_X - 24, y: CLEFT_TOP - 22, width: 48, height: 36, rx: 11 }));
  add("receptor", node("rect", { x: RECEPTOR_X - 26, y: CLEFT_FLOOR - 15, width: 52, height: 38, rx: 12 }));

  // what the receiving side does about it. an ellipse here was a solid blob that covered the
  // receptor it was supposed to be coming from, so it is three arcs spreading away instead
  const answer = add("answer", node("g", { fill: "none" }));
  for (let i = 0; i < 3; i++) answer.append(node("path", { "stroke-linecap": "round" }));

  const cloud = add("transmitter", node("g", {}));
  for (let i = 0; i < DOTS; i++) cloud.append(node("circle", { r: 4.6 }));

  // each label carries the part it sits on, because that part changes tone with the finding and a
  // fixed ink colour cannot read on all of them. on the neutral card in light mode the dendrite is
  // a deep plum and the label disappeared into it; on the receded cards the same plum is nearly
  // white. a halo papered over it and looked like a sticker, so the ink follows the background
  const labels = node("g", { class: "syn-labels" });
  for (const [x, y, anchor, over, text] of [
    [220, 30, "middle", "terminal-bouton", "Presynaptic terminal"],
    [GATE_X, CLEFT_TOP + 28, "middle", "", "Reuptake transporter"],
    [RECEPTOR_X, CLEFT_FLOOR + 112, "middle", "post-dendrite", "Postsynaptic receptor"],
    [430, CLEFT_TOP + 22, "end", "", "Synaptic cleft"],
  ]) {
    labels.append(Object.assign(node("text", { x, y, "text-anchor": anchor, "data-over": over }),
                                { textContent: text }));
  }
  svg.append(labels);
  parts.labels = labels;
  return parts;
}

/* ---------- where one transmitter molecule is ---------- */

const CROSS = 0.14; // of the cycle spent crossing the gap
const CLEAR = 0.13; // and the trip back in through the transporter, when there is one

/** One molecule's position and how visible it is, at its own point u through its life.
 *
 *  Released at the membrane, across the gap, then it dwells. What happens next is the whole finding:
 *  normally it leaves through the transporter, and when that is the blocked thing it fades where it
 *  is instead. Nothing here is a rate, it is the shape of the claim. */
function molecule(u, finding, seed) {
  const REST = CLEFT_FLOOR - 18; // where a molecule sits once it has crossed, just off the far face
  const startX = 214 + Math.sin(seed * 12.9898) * 92;
  const dwellEnd = Math.min(finding.clears ? 1 - CLEAR : 0.86, CROSS + finding.linger);
  if (u < CROSS) {
    const k = u / CROSS;
    return { x: startX, y: CLEFT_TOP + 4 + (REST - CLEFT_TOP - 4) * k, alpha: Math.min(1, k * 2.4) };
  }
  if (u < dwellEnd) {
    const k = (u - CROSS) / (dwellEnd - CROSS);
    return { x: startX + Math.sin(seed * 7.233 + k * 3.1) * 13,
             y: REST - Math.sin(k * Math.PI) * 11, alpha: 1 };
  }
  if (!finding.clears) {
    // no way back in. it is still out in the gap when it finally fades, not queueing at the door,
    // and because it never leaves early the gap holds about twice as many at once
    return { x: startX, y: REST, alpha: 1 - (u - dwellEnd) / (1 - dwellEnd) };
  }
  const k = (u - dwellEnd) / CLEAR;
  // once it is through the transporter it is gone and stays gone until the next release. the gap in
  // between is the whole visible difference between a cleft that clears and one that does not
  if (k >= 1) return { x: GATE_X, y: CLEFT_TOP, alpha: 0 };
  const ease = k * k * (3 - 2 * k);
  return { x: startX + (GATE_X - startX) * ease, y: REST + (CLEFT_TOP - REST) * ease, alpha: 1 - ease };
}

/* ---------- one frame ---------- */

/** Paints the drawing for one finding at one moment. seconds is wall clock, so every card on the page
 *  runs off the same number and they stay in step. */
export function paintSynapse(parts, finding, palette, seconds) {
  for (const part of SYNAPSE.structures) {
    const element = parts[part];
    if (!element) continue;
    const tone = toneOf(finding, part, palette);
    element.setAttribute("fill", tone.colour);
    element.setAttribute("fill-opacity", (tone.alpha * (part === "cleft" ? 0.34 : 1)).toFixed(3));
    // every part is outlined in the panel colour behind it, which is a gap rather than a line. at
    // rest the receptor and the dendrite are the same tone, as they should be, and without this the
    // receptor simply disappears into the surface it sits in and the neutral card loses a structure
    element.setAttribute("stroke", tone.state === "lit" ? mix(tone.colour, palette.lit, 0.34)
                                                        : palette.edge);
    element.setAttribute("stroke-width", tone.state === "lit" ? 2 : 1.5);
  }
  // the lit part gets a slow breath so the eye finds it without the colour having to shout. ACES is
  // not in play here but the lesson is: a hue that has to be bright to be read is a hue that failed
  const breath = 0.5 + 0.5 * Math.sin((seconds / CYCLE) * Math.PI * 2);
  for (const part of finding.lit) {
    parts[part]?.setAttribute("fill", mix(toneOf(finding, part, palette).colour, palette.lit,
                                          0.1 + breath * 0.16));
  }

  const phase = (seconds % CYCLE) / CYCLE;
  const dots = parts.transmitter.children;
  for (let i = 0; i < dots.length; i++) {
    const u = (phase + i / dots.length) % 1;
    const { x, y, alpha } = molecule(u, finding, i + 1);
    dots[i].setAttribute("cx", x.toFixed(2));
    dots[i].setAttribute("cy", y.toFixed(2));
    dots[i].setAttribute("opacity", alpha.toFixed(3));
  }
  parts.transmitter.setAttribute("fill", palette.transmitter);

  // the answer leaves the receptor a moment after the transmitter arrives and travels away
  const since = (phase - CROSS + 1) % 1;
  const travel = Math.max(0, Math.min(1, since / 0.5));
  const strength = finding.answer * Math.sin(travel * Math.PI);
  const arcs = parts.answer.children;
  const under = toneOf(finding, "post-dendrite", palette).colour;
  // whichever of the two reads over what is under it, measured rather than guessed by a threshold
  const arcInk = [mix(under, "#000000", 0.4), mix(under, "#FFFFFF", 0.4)]
    .reduce((best, option) => (contrast(option, under) > contrast(best, under) ? option : best));
  for (let i = 0; i < arcs.length; i++) {
    const spread = 26 + travel * 54 + i * 19;
    arcs[i].setAttribute("d", `M${RECEPTOR_X - spread} ${CLEFT_FLOOR + 18 + spread * 0.42} `
      + `Q${RECEPTOR_X} ${CLEFT_FLOOR + 18 + spread * 0.92} ${RECEPTOR_X + spread} `
      + `${CLEFT_FLOOR + 18 + spread * 0.42}`);
    // not the lit tone. the lit tone is the signal, and the answer is there on the neutral card
    // too, so painting it blue would mean the baseline card was signalling something. it is a
    // tonal step away from whatever the dendrite is doing instead, same trick as the labels
    arcs[i].setAttribute("stroke", arcInk);
    arcs[i].setAttribute("stroke-width", 2.2);
    arcs[i].setAttribute("opacity", Math.max(0, strength * (0.4 - i * 0.1)).toFixed(3));
  }

  for (const label of parts.labels.children) {
    const over = label.getAttribute("data-over");
    const behind = over ? toneOf(finding, over, palette).colour : palette.edge;
    label.setAttribute("fill", [mix(palette.cell, "#000000", 0.62), mix(palette.cell, "#FFFFFF", 0.74)]
      .reduce((best, ink) => (contrast(ink, behind) > contrast(best, behind) ? ink : best)));
  }

  // the vesicles and the enzyme are drawn and lit by nothing, and they still have to be plainly
  // there: they sat at 1.33:1 against the terminal around them, which is under the point of being
  // seen, so the contract's floor says how far they step away from it. the fill stays close to the
  // host so they add no brightness, the outline does the work, and it is stepped towards the
  // secondary text colour rather than the lit tone, which is the one colour that would read as a
  // signal. how far it has to go is measured against whatever the host is wearing today
  for (const part of SYNAPSE.silent) {
    const drawn = silentTone(finding, part, palette);
    parts[part].setAttribute("fill", drawn.fill);
    parts[part].setAttribute("stroke", drawn.stroke);
    parts[part].setAttribute("stroke-width", 1.4);
  }
}

/** The one frame a still gets. Chosen so the findings differ at a glance rather than by luck: the
 *  transmitter has crossed the gap and is sitting in it, which is the moment the crowded cleft and
 *  the quiet one look least alike. */
export const STILL_AT = CYCLE * (CROSS + 0.28);
