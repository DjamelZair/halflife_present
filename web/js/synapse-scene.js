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
   mean what they look like, so the same TONE constants give the same result on both views.

   The second version of the drawing. The first one was a semicircle sitting on a bar with grey rounded
   rectangles on it, and the verdict on it was right: it read as clip art next to the heart. The heart
   earns its look from a real mesh and considered materials, and a flat fill cannot answer that however
   carefully the fill is measured. What carries over from the heart is not its geometry, it is the
   material logic, so that is what this borrows:

     light, not paint      a lit structure keeps its own hue and gains a halo that bleeds onto its
                           neighbours, the way the sinus node glows. the fill still does the measured
                           work, because WCAG counts the fill and a blur is not a contrast ratio, but
                           the thing that catches the eye is now the light around it
     volume                every body is a gradient lit from the upper left, not a single flat tone
     soft edges            the bulb has no outline. it has a rim that fades out and a seat halo under
                           it, so nothing in the drawing is bounded by a hard line
     layered translucency  the cleft is painted twice, once behind the transmitter and once in front of
                           it at a lower opacity, so the gap reads as a space with things inside it
     depth                 the two faces are arcs with the same bow, so the gap between them is a
                           curved band seen from slightly above rather than a rectangle, and every
                           transmitter molecule has a depth that sets its size, its softness and where
                           it sits across the band

   The light theme is not the dark one with the numbers flipped. On paper a glow is spreading ink, so
   the halo is the same colour and the same falloff in both and only the substrate changes what it
   means: pale blue haze on near black reads as light, deep navy haze on white reads as emphasis. The
   lit body's core steps further towards the lit tone than its edge in both, which is brighter in dark
   and deeper in light, and both read as the same thing happening. */

import { contrast, legendFor, luminance, mixHex, stepUntilVisible, structureTone, TONE }
  from "./organ-scene.js";
import { FINDINGS, SYNAPSE } from "./synapse-findings.js";

export { FINDINGS, SYNAPSE, legendFor };

const NS = "http://www.w3.org/2000/svg";
const VIEW = { w: 440, h: 340 };

// one release and clear takes this long. slow enough to follow, short enough that a card sitting on a
// page does not feel like it is waiting for you
export const CYCLE = 3.4;
const DOTS = 15;

// three cards live in one document and every gradient needs an id, so each drawing gets its own suffix
let built = 0;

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

// a highlight is light falling on something, so it is the same direction in both themes. in dark it
// lifts a dark body off the panel, in light it keeps a mid plum from reading as a printed block
const SHEEN = "#FFFFFF";
const SHADE = "#000000";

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
  const quiet = mix(behind, palette.recede, 0.25);
  return {
    behind,
    fill: part === "vesicles" ? mix(quiet, palette.transmitter, 0.22) : quiet,
    stroke: stepUntilVisible(behind, palette.ink, TONE.silentFloor),
  };
}

/* ---------- the drawing ---------- */

// The releasing side, the gap and the receiving side, seen from a little above the gap rather than
// straight on. The numbers are a composition, not a measurement: nothing here is drawn to scale and
// the page says so.
//
// Both faces bow the same way by about the same amount, which is what tilts the scene. Two arcs with
// the same bow have a band of near constant width between them, so the cleft reads as a surface
// receding away rather than as a rectangle, and anything standing on either face can be rotated to
// sit normal to it. That rotation is most of what stops the transporter and the receptor reading as
// boxes dropped onto a line.
//
// The gap still gets far more height than a real one. Every finding we have is about something that
// happens at one of its two faces, so a drawing where the two faces nearly touch, which is the honest
// proportion, is a drawing where the subject is too small to see.
const PRE = { x0: 48, y0: 108, x1: 392, bow: 38 };
const POST = { x0: -14, y0: 188, x1: 454, bow: 40 };
const CLEFT_TOP = PRE.y0;
const GATE_X = 130;      // where the reuptake transporter sits in the presynaptic membrane
const RECEPTOR_X = 300;  // where the receptor sits in the postsynaptic membrane

/** A face as a path, and where any point on it is. A quadratic whose ends share a y is flat in x and
 *  a clean parabola in y, so both the height and the slope at one x come out in one line each. */
const faceD = (f) => `M${f.x0} ${f.y0} Q${(f.x0 + f.x1) / 2} ${f.y0 + f.bow * 2} ${f.x1} ${f.y0}`;
const onFace = (f, x) => {
  const t = Math.max(0, Math.min(1, (x - f.x0) / (f.x1 - f.x0)));
  return {
    y: f.y0 + 4 * f.bow * t * (1 - t),
    angle: (Math.atan2(4 * f.bow * (1 - 2 * t), f.x1 - f.x0) * 180) / Math.PI,
  };
};

const SHAPE = {
  // no outline anywhere on this one. it is a body with a gradient and a rim that fades, and the last
  // leg traces its own face arc backwards, so the bulb closes on the membrane it releases through
  bouton: "M48 108 C22 70 30 28 92 10 C150 -8 292 -8 348 8 C404 28 416 72 392 108 "
        + "Q220 184 48 108 Z",
  // the rim is the lit edge only: up the left flank and over the top, stopping before the far side
  // turns away from the light. a stroke that went all the way round would be an outline again
  rim: "M48 108 C22 70 30 28 92 10 C150 -8 292 -8 348 8",
  dendrite: `M${POST.x0} ${POST.y0} Q${(POST.x0 + POST.x1) / 2} ${POST.y0 + POST.bow * 2} `
          + `${POST.x1} ${POST.y0} V352 H${POST.x0} Z`,
  // the extracellular space: flat across the top where the bulb is not, the far face underneath. the
  // bulb is painted over it and bulges down into it, which is what a terminal does
  cleft: `M-14 ${CLEFT_TOP} H454 V${POST.y0} Q${(POST.x0 + POST.x1) / 2} ${POST.y0 + POST.bow * 2} `
       + `-14 ${POST.y0} Z`,
};

// two pools, which is the real arrangement and not decoration: the ones crowding the active zone
// are the ones that can go, the ones further back are the reserve. it is also what gives the
// terminal something inside it, because a body with eight dots in it is a body with nothing in it
const VESICLES = [
  [104, 66, 11], [146, 44, 9], [190, 62, 12], [234, 40, 10], [278, 60, 11], [318, 44, 9],
  [150, 88, 9], [256, 88, 10], [210, 92, 8],
  [94, 108, 7], [128, 118, 8], [166, 126, 7], [206, 129, 8], [248, 128, 7], [288, 123, 8],
  [324, 114, 7],
];

// Where a halo sits for each structure that a finding can light, as cx cy rx ry. Measured off the
// geometry above rather than off getBBox, which costs a layout every frame and returns zeros while
// the card is still off screen. A structure with no entry here still gets the lit fill, it just
// gets no light around it, and the day a finding lights one of those this table is where to look.
const HALO = {
  transporter: [GATE_X, onFace(PRE, GATE_X).y, 86, 64],
  receptor: [RECEPTOR_X, onFace(POST, RECEPTOR_X).y, 94, 68],
  "terminal-membrane": [220, 142, 205, 50],
  "post-membrane": [220, 222, 225, 50],
  "terminal-bouton": [220, 62, 196, 96],
  vesicles: [220, 68, 148, 62],
};
// which of the two halo slots a part belongs in, because a halo has to be painted behind its own
// structure and the two sides of the gap are painted at different depths
const PRE_SIDE = new Set(["terminal-bouton", "terminal-membrane", "transporter", "vesicles"]);

const stops = (parent, offsets) => offsets.map((offset) => {
  const stop = node("stop", { offset });
  parent.append(stop);
  return stop;
});

/** Builds the whole drawing once and hands back the elements the frame loop moves. */
export function buildSynapse(svg) {
  svg.setAttribute("viewBox", `0 0 ${VIEW.w} ${VIEW.h}`);
  svg.setAttribute("role", "img");
  svg.replaceChildren();

  const uid = `s${built++}`;
  const parts = {};
  const paint = {};  // the gradient stops the frame loop recolours
  const add = (id, element) => { parts[id] = element; svg.append(element); return element; };

  /* ---- materials. every stop is set at paint time, because the tone of a body changes with the
     finding and with the theme, and a gradient baked at build time would be a hardcoded colour ---- */
  const defs = node("defs");
  svg.append(defs);
  const gradient = (id, kind, attrs, offsets) => {
    const g = node(kind, { id: `${id}-${uid}`, ...attrs });
    defs.append(g);
    paint[id] = stops(g, offsets);
    return `url(#${id}-${uid})`;
  };

  // a body lit from the upper left: highlight, its own tone, then the side turning away
  const preFill = gradient("pre", "radialGradient", { cx: "0.32", cy: "0.2", r: "0.88" },
                           ["0", "0.5", "1"]);
  // the receiving surface is a dish, so its light pools where the gap is rather than along one edge
  const postFill = gradient("post", "radialGradient", { cx: "0.46", cy: "0.02", r: "0.98" },
                            ["0", "0.5", "1"]);
  // a membrane is thin, so its gradient runs across the thickness and the face side is the lit one
  // the space itself, thickest where you are looking into it
  const cleftFill = gradient("cleft", "radialGradient", { cx: "0.5", cy: "0.1", r: "0.9" },
                             ["0", "0.6", "1"]);
  // the rim: opaque where the light lands, gone before it reaches the far side
  const rimStroke = gradient("rim", "linearGradient", { x1: "0", y1: "1", x2: "0.9", y2: "0" },
                             ["0", "0.45", "1"]);
  // a sphere, its highlight offset up and left like everything else here
  const vesFill = gradient("ves", "radialGradient", { cx: "0.36", cy: "0.3", r: "0.78" },
                           ["0", "0.55", "1"]);
  const enzFill = gradient("enz", "radialGradient", { cx: "0.36", cy: "0.3", r: "0.78" },
                           ["0", "0.55", "1"]);
  // light leaving a lit structure, and the bloom around one transmitter molecule
  const haloFill = gradient("halo", "radialGradient", {}, ["0", "0.45", "1"]);
  const bloomFill = gradient("bloom", "radialGradient", {}, ["0", "0.5", "1"]);
  // the lit body itself: its core steps further towards the lit tone than its edge, so it reads as
  // something emitting rather than something painted. brighter in dark, deeper in light, same code
  const litFill = gradient("lit", "radialGradient", { cx: "0.4", cy: "0.3", r: "0.8" },
                           ["0", "0.6", "1"]);
  const gateFill = gradient("gate", "linearGradient", { x1: "0", y1: "0", x2: "0.25", y2: "1" },
                            ["0", "0.55", "1"]);
  paint.fills = { preFill, postFill, cleftFill, rimStroke, vesFill, enzFill,
                  haloFill, bloomFill, litFill, gateFill };

  const soft = node("filter", { id: `soft-${uid}`, x: "-45%", y: "-45%",
                                width: "190%", height: "190%" });
  soft.append(node("feGaussianBlur", { stdDeviation: "7" }));
  defs.append(soft);

  // the terminal has no top. the axon it sits on carries on past the frame, and a body that stops
  // dead on the edge of the card is the same hard outline problem in another place, so the whole
  // releasing side fades out towards the top instead of ending
  const fade = node("linearGradient", { id: `fade-${uid}`, x1: "0", y1: "0", x2: "0", y2: "1" });
  for (const [offset, white] of [["0", "#000000"], ["0.28", "#9a9a9a"], ["0.6", "#ffffff"]]) {
    fade.append(node("stop", { offset, "stop-color": white }));
  }
  defs.append(fade);
  const mask = node("mask", { id: `top-${uid}`, maskUnits: "userSpaceOnUse",
                              x: 0, y: 0, width: VIEW.w, height: VIEW.h });
  mask.append(node("rect", { x: 0, y: 0, width: VIEW.w, height: 190,
                             fill: `url(#fade-${uid})` }));
  mask.append(node("rect", { x: 0, y: 190, width: VIEW.w, height: VIEW.h - 190, fill: "#ffffff" }));
  defs.append(mask);

  /* ---- painted back to front. the order is the drawing: a thing in front hides a thing behind,
     and anything that wraps another thing is split into a back half and a front half ---- */

  // the seat. a soft shadow under the bulb instead of a line around it, so the body is separated
  // from the panel by light rather than by ink
  parts.seat = node("ellipse", { cx: 220, cy: 156, rx: 182, ry: 17,
                                 filter: `url(#soft-${uid})` });
  svg.append(parts.seat);

  add("post-dendrite", node("path", { d: SHAPE.dendrite, fill: postFill }));
  // the gap, behind everything in it
  add("cleft", node("path", { d: SHAPE.cleft, fill: cleftFill }));

  // everything on the releasing side rides the same fade, or the body would feather out and the
  // vesicles inside it would be left floating on the panel
  const releasing = node("g", { mask: `url(#top-${uid})` });
  svg.append(releasing);
  const into = (id, element) => { parts[id] = element; releasing.append(element); return element; };

  into("terminal-bouton", node("path", { d: SHAPE.bouton, fill: preFill }));
  parts.rim = node("path", { d: SHAPE.rim, fill: "none", stroke: rimStroke,
                             "stroke-width": 2.4, "stroke-linecap": "round" });
  releasing.append(parts.rim);

  // the releasing side's light, behind the vesicles and the membrane so it shows around them
  parts.haloPre = node("ellipse", { fill: haloFill, opacity: 0 });
  releasing.append(parts.haloPre);

  // drawn and lit by nothing. a synapse without vesicles is not a synapse, and the drawing would be
  // telling a half truth if the transmitter were never broken down. synapse-findings.js marks both
  // silent and defineOrgan refuses any finding that lights one or any legend that mentions one.
  // spheres rather than discs: a flat circle in a body full of flat circles was the clip art
  const vesicles = into("vesicles", node("g", { fill: vesFill }));
  for (const [cx, cy, r] of VESICLES) vesicles.append(node("circle", { cx, cy, r }));
  parts.vesicleGleam = node("g", { opacity: 0.5 });
  for (const [cx, cy, r] of VESICLES) {
    parts.vesicleGleam.append(node("circle", { cx: cx - r * 0.3, cy: cy - r * 0.34, r: r * 0.3 }));
  }
  releasing.append(parts.vesicleGleam);

  // the two faces that look at each other across the gap. a band rather than a body, because a
  // membrane is what a finding happens at, and an arc rather than a bar because it is a surface
  const preBand = add("terminal-membrane", node("g", { fill: "none" }));
  preBand.append(node("path", { d: faceD(PRE), "stroke-width": 9, "stroke-linecap": "round" }));
  preBand.append(node("path", { d: faceD(PRE), "stroke-width": 3.4, "stroke-linecap": "round",
                                transform: "translate(0 -2.6)" }));

  // the two parts a finding can be about. both are barrels through a membrane, so the thing that
  // tells them apart is which membrane, not what they look like. each one is turned to sit normal to
  // the surface it is in, which is what makes the surface read as a surface
  const gate = onFace(PRE, GATE_X);
  add("transporter", node("rect", { x: GATE_X - 24, y: gate.y - 19, width: 48, height: 38, rx: 12,
                                    transform: `rotate(${gate.angle.toFixed(2)} ${GATE_X} ${gate.y})` }));

  // one molecule is a soft bloom with a brighter core inside it, so a cloud of them reads as a
  // population rather than as plotted points
  const far = add("transmitterFar", node("g", {}));
  for (let i = 0; i < DOTS; i++) {
    far.append(node("circle", { fill: bloomFill }));
    far.append(node("circle", {}));
  }

  // the front half of the gap, over the transmitter. this one pair of layers is most of why the
  // cleft stopped reading as the space between two bars: there is now something in front of the
  // molecules as well as behind them
  parts.cleftFront = node("path", { d: SHAPE.cleft, fill: cleftFill });
  svg.append(parts.cleftFront);

  const near = add("transmitterNear", node("g", {}));
  for (let i = 0; i < DOTS; i++) {
    near.append(node("circle", { fill: bloomFill }));
    near.append(node("circle", {}));
  }

  parts.haloPost = node("ellipse", { fill: haloFill, opacity: 0 });
  svg.append(parts.haloPost);

  const postBand = add("post-membrane", node("g", { fill: "none" }));
  postBand.append(node("path", { d: faceD(POST), "stroke-width": 13 }));
  postBand.append(node("path", { d: faceD(POST), "stroke-width": 4, transform: "translate(0 -4)" }));
  const seat = onFace(POST, RECEPTOR_X);
  add("receptor", node("rect", { x: RECEPTOR_X - 26, y: seat.y - 20, width: 52, height: 40, rx: 13,
                                 transform: `rotate(${seat.angle.toFixed(2)} ${RECEPTOR_X} ${seat.y})` }));

  const enzyme = add("enzyme", node("g", { fill: enzFill }));
  for (const [cx, cy, r] of [[402, 188, 9.5], [419, 176, 6.5]]) {
    enzyme.append(node("circle", { cx, cy, r }));
  }

  // a line from a label to the part it names, ending on a dot that sits on the part
  const leaders = add("leaders", node("g", { fill: "none" }));
  for (const label of LABELS) {
    if (!label.leader) continue;
    const [x1, y1, x2, y2] = label.leader;
    const one = node("g", {});
    one.append(node("path", { d: `M${x1} ${y1} L${x2} ${y2}`, "stroke-width": 1.1 }));
    one.append(node("circle", { cx: x2, cy: y2, r: 2.4, stroke: "none" }));
    leaders.append(one);
  }

  // what the receiving side does about it. an ellipse here was a solid blob that covered the
  // receptor it was supposed to be coming from, so it is three arcs spreading away instead
  const answer = add("answer", node("g", { fill: "none" }));
  for (let i = 0; i < 3; i++) answer.append(node("path", { "stroke-linecap": "round" }));

  parts.paint = paint;
  return parts;
}

/** Where each label goes and what is behind it, in viewBox units so the page can place them in HTML
 *  at a real font size. They used to be text inside the viewBox, which looked fine at a desk and
 *  rendered at about nine effective pixels on a phone, because the whole drawing scales and the
 *  type scaled with it. Out here a label is 11 px wherever the card is.
 *
 *  Each one still carries the part it sits on, because that part changes tone with the finding and a
 *  fixed ink colour cannot read on all of them. On the neutral card in light mode the dendrite is a
 *  deep plum and the label disappeared into it; on the receded cards the same plum is nearly white.
 *  A halo papered over it and looked like a sticker, so the ink follows the background instead. */
export const LABELS = [
  // the bulb is the biggest body on the card and the label sits on it, so it needs no leader. it
  // reads against the panel rather than against the bouton, because up here the bouton is mostly
  // masked away into the fade and the panel is what is actually behind the words
  { x: 220, y: 22, anchor: "middle", over: "", text: "Presynaptic terminal" },
  // the two gated parts are small and the drawing fills the frame, so their labels live in the
  // quiet corners and reach their part with a line that ends on it. a label floating near a part
  // is a guess about which part it means, and there are two of them that look alike on purpose
  { x: 4, y: 86, anchor: "start", over: "", text: "Reuptake\ntransporter",
    leader: [100, 100, 124, 127] },
  { x: 12, y: 302, anchor: "start", over: "post-dendrite", text: "Postsynaptic receptor",
    leader: [176, 296, 282, 234] },
];
export const LABEL_BOX = VIEW;

/* ---------- where one transmitter molecule is ---------- */

const CROSS = 0.14; // of the cycle spent crossing the gap
const CLEAR = 0.13; // and the trip back in through the transporter, when there is one

/** One molecule's position and how visible it is, at its own point u through its life.
 *
 *  Released at the membrane, across the gap, then it dwells. What happens next is the whole finding:
 *  normally it leaves through the transporter, and when that is the blocked thing it fades where it
 *  is instead. Nothing here is a rate, it is the shape of the claim.
 *
 *  depth is how near the front of the gap this one is, and it is the only thing in the drawing that
 *  stands in for the third dimension: it sets how big the molecule is, how far down the band it sits
 *  and how much of its edge has gone soft. Molecules at the back are small, high and dim, which is
 *  what a crowd looks like when you are looking slightly into it. */
function molecule(u, finding, seed) {
  const depth = (Math.sin(seed * 4.117) + 1) / 2;
  const startX = 76 + 288 * ((seed * 0.6180339887) % 1);
  const release = onFace(PRE, startX).y;
  // just off the far face, and a little further forward the nearer the molecule is to you
  const rest = onFace(POST, startX).y - 38 + (depth - 0.5) * 30;
  const dwellEnd = Math.min(finding.clears ? 1 - CLEAR : 0.86, CROSS + finding.linger);
  const at = (x, y, alpha) => ({ x, y, alpha, depth });
  if (u < CROSS) {
    const k = u / CROSS;
    return at(startX, release + 4 + (rest - release - 4) * k, Math.min(1, k * 2.4));
  }
  if (u < dwellEnd) {
    const k = (u - CROSS) / (dwellEnd - CROSS);
    return at(startX + Math.sin(seed * 7.233 + k * 3.1) * 13, rest - Math.sin(k * Math.PI) * 11, 1);
  }
  if (!finding.clears) {
    // no way back in. it is still out in the gap when it finally fades, not queueing at the door,
    // and because it never leaves early the gap holds about twice as many at once
    return at(startX, rest, 1 - (u - dwellEnd) / (1 - dwellEnd));
  }
  const k = (u - dwellEnd) / CLEAR;
  // once it is through the transporter it is gone and stays gone until the next release. the gap in
  // between is the whole visible difference between a cleft that clears and one that does not
  const gate = onFace(PRE, GATE_X).y;
  if (k >= 1) return at(GATE_X, gate, 0);
  const ease = k * k * (3 - 2 * k);
  return at(startX + (GATE_X - startX) * ease, rest + (gate - rest) * ease, 1 - ease);
}

/* ---------- one frame ---------- */

const setStop = (stop, colour, opacity) => {
  stop.setAttribute("stop-color", colour);
  if (opacity !== undefined) stop.setAttribute("stop-opacity", opacity.toFixed(3));
};

/** Paints the drawing for one finding at one moment. seconds is wall clock, so every card on the page
 *  runs off the same number and they stay in step. */
export function paintSynapse(parts, finding, palette, seconds) {
  const { paint } = parts;
  const tones = {};
  for (const part of SYNAPSE.structures) tones[part] = toneOf(finding, part, palette);
  const breath = 0.5 + 0.5 * Math.sin((seconds / CYCLE) * Math.PI * 2);

  /* ---- the bodies. a gradient rather than a fill, lit from the upper left. the tone the contract
     hands over is the middle stop, so every measurement the test makes still describes the body ---- */
  const volume = (slot, tone, up, down) => {
    setStop(paint[slot][0], mix(tone.colour, SHEEN, up));
    setStop(paint[slot][1], tone.colour);
    setStop(paint[slot][2], mix(tone.colour, SHADE, down));
  };
  volume("pre", tones["terminal-bouton"], 0.22, 0.42);
  volume("post", tones["post-dendrite"], 0.18, 0.4);
  volume("cleft", tones.cleft, 0.1, 0.14);
  for (const slot of ["pre", "post"]) {
    for (const stop of paint[slot]) stop.setAttribute("stop-opacity", "1");
  }
  // the gap is see through, and more so at the front, which is how you end up looking into it
  const clefts = [0.44, 0.32, 0.2];
  paint.cleft.forEach((stop, i) => stop.setAttribute("stop-opacity", clefts[i].toFixed(2)));
  parts.cleftFront.setAttribute("opacity", "0.3");

  // a membrane catches the light on its upper face, like everything else here. the band is the
  // body of it and the thin stroke sitting just above is the lit edge
  const face = (part) => {
    const tone = tones[part];
    const [band, edge] = parts[part].children;
    band.setAttribute("stroke", mix(tone.colour, SHADE, 0.22));
    edge.setAttribute("stroke", mix(tone.colour, SHEEN, 0.44));
  };
  face("terminal-membrane");
  face("post-membrane");

  // the rim, and the seat under the bulb. neither is an outline: one fades out before it reaches the
  // side turning away from the light, the other is a blurred shadow with no edge at all
  setStop(paint.rim[0], mix(tones["terminal-bouton"].colour, SHEEN, 0.1), 0);
  setStop(paint.rim[1], mix(tones["terminal-bouton"].colour, SHEEN, 0.52), 0.85);
  setStop(paint.rim[2], mix(tones["terminal-bouton"].colour, SHEEN, 0.3), 0);
  parts.seat.setAttribute("fill", mix(palette.edge, SHADE, 0.5));
  parts.seat.setAttribute("opacity", "0.42");

  /* ---- the gated parts. these are the only ones a finding is ever about ---- */
  for (const part of ["transporter", "receptor"]) {
    const tone = tones[part];
    const element = parts[part];
    if (tone.state === "lit") {
      // its own hue, with a core pushed further towards the lit tone than its edge. that is light
      // coming off it rather than a second colour painted over it
      element.setAttribute("fill", paint.fills.litFill);
      element.setAttribute("stroke", mix(tone.colour, SHEEN, 0.2));
      element.setAttribute("stroke-width", 1.6);
    } else {
      element.setAttribute("fill", paint.fills.gateFill);
      // a gap rather than a line: at rest the receptor and the dendrite are the same tone, and
      // without this the receptor simply disappears into the surface it sits in
      element.setAttribute("stroke", palette.edge);
      element.setAttribute("stroke-width", 1.4);
    }
    element.setAttribute("fill-opacity", tone.alpha.toFixed(3));
  }
  // one lit body at a time, so the core gradient belongs to whichever one it is
  // the resting barrel. both gated parts are at the same tone when neither is the subject, so one
  // gradient serves both and the thing that tells them apart stays which membrane they sit in
  const gateTone = tones[finding.lit.includes("transporter") ? "receptor" : "transporter"];
  setStop(paint.gate[0], mix(gateTone.colour, SHEEN, 0.3));
  setStop(paint.gate[1], mix(gateTone.colour, SHEEN, 0.08));
  setStop(paint.gate[2], mix(gateTone.colour, SHADE, 0.2));

  const litPart = finding.lit.find((part) => parts[part]);
  if (litPart) {
    const tone = tones[litPart];
    const core = mix(palette.cell, palette.lit, Math.min(1, TONE.litMix.drawing + 0.2));
    setStop(paint.lit[0], mix(core, SHEEN, 0.18));
    setStop(paint.lit[1], tone.colour);
    setStop(paint.lit[2], mix(tone.colour, SHADE, 0.1));
  }

  /* ---- the light. a halo behind the lit structure, bleeding onto its neighbours and breathing, so
     the eye finds the signal by light rather than by the fill having to shout ---- */
  setStop(paint.halo[0], palette.lit, 0.78);
  setStop(paint.halo[1], palette.lit, 0.3);
  setStop(paint.halo[2], palette.lit, 0);
  const onPaper = luminance(palette.edge) > 0.2;
  for (const slot of ["haloPre", "haloPost"]) {
    parts[slot].setAttribute("opacity", "0");
    parts[slot].style.mixBlendMode = onPaper ? "multiply" : "screen";
  }
  for (const part of finding.lit) {
    const box = HALO[part];
    if (!box) continue;
    const halo = parts[PRE_SIDE.has(part) ? "haloPre" : "haloPost"];
    const [cx, cy, rx, ry] = box;
    halo.setAttribute("cx", cx);
    halo.setAttribute("cy", cy);
    halo.setAttribute("rx", rx);
    halo.setAttribute("ry", ry);
    halo.setAttribute("opacity", (0.6 + breath * 0.4).toFixed(3));
  }

  /* ---- the transmitter ---- */
  const phase = (seconds % CYCLE) / CYCLE;
  const ink = mix(palette.transmitter, SHEEN, 0.3);
  const groups = { far: parts.transmitterFar.children, near: parts.transmitterNear.children };
  for (let i = 0; i < DOTS; i++) {
    const u = (phase + i / DOTS) % 1;
    const { x, y, alpha, depth } = molecule(u, finding, i + 1);
    // size, brightness and bloom all follow depth together, which is what makes fifteen identical
    // circles stop looking like fifteen identical circles. the near half is drawn after the front
    // wash and the far half before it, so the cloud is genuinely inside the gap
    const r = 2.9 + depth * 2.4;
    const slot = depth > 0.5 ? groups.near : groups.far;
    const [bloom, core] = [slot[i * 2], slot[i * 2 + 1]];
    const other = depth > 0.5 ? groups.far : groups.near;
    other[i * 2].setAttribute("opacity", "0");
    other[i * 2 + 1].setAttribute("opacity", "0");
    for (const dot of [bloom, core]) {
      dot.setAttribute("cx", x.toFixed(2));
      dot.setAttribute("cy", y.toFixed(2));
    }
    core.setAttribute("r", r.toFixed(2));
    core.setAttribute("fill", ink);
    core.setAttribute("opacity", (alpha * (0.5 + depth * 0.5)).toFixed(3));
    bloom.setAttribute("r", (r * 2.8).toFixed(2));
    bloom.setAttribute("opacity", (alpha * (0.24 + depth * 0.32)).toFixed(3));
  }
  setStop(paint.bloom[0], palette.transmitter, 0.75);
  setStop(paint.bloom[1], palette.transmitter, 0.22);
  setStop(paint.bloom[2], palette.transmitter, 0);

  /* ---- the answer at the far side ---- */
  const since = (phase - CROSS + 1) % 1;
  const travel = Math.max(0, Math.min(1, since / 0.62));
  const strength = finding.answer * Math.sin(travel * Math.PI);
  const arcs = parts.answer.children;
  const under = tones["post-dendrite"].colour;
  // whichever of the two reads over what is under it, measured rather than guessed by a threshold
  const arcInk = [mix(under, SHADE, 0.4), mix(under, SHEEN, 0.4)]
    .reduce((best, option) => (contrast(option, under) > contrast(best, under) ? option : best));
  const base = onFace(POST, RECEPTOR_X).y + 20;
  for (let i = 0; i < arcs.length; i++) {
    const spread = 26 + travel * 54 + i * 19;
    arcs[i].setAttribute("d", `M${RECEPTOR_X - spread} ${base + spread * 0.42} `
      + `Q${RECEPTOR_X} ${base + spread * 0.92} ${RECEPTOR_X + spread} ${base + spread * 0.42}`);
    // not the lit tone. the lit tone is the signal, and the answer is there on the neutral card
    // too, so painting it blue would mean the baseline card was signalling something. it is a
    // tonal step away from whatever the dendrite is doing instead, same trick as the labels
    arcs[i].setAttribute("stroke", arcInk);
    arcs[i].setAttribute("stroke-width", 2.6);
    arcs[i].setAttribute("opacity", Math.max(0, strength * (0.72 - i * 0.17)).toFixed(3));
  }

  /* ---- drawn and lit by nothing, and still plainly there ----
     the vesicles and the enzyme sat at 1.33:1 against the terminal around them, which is under the
     point of being seen, so the contract's floor says how far they step away from it. the fill stays
     close to the host so they add no brightness, the outline does the work, and it is stepped
     towards the secondary text colour rather than the lit tone, which is the one colour that would
     read as a signal. how far it has to go is measured against whatever the host is wearing today.
     the gleam on top is what turns a disc into a sphere, and it is pure sheen, carrying no hue that
     could be mistaken for the lit one */
  for (const part of SYNAPSE.silent) {
    const drawn = silentTone(finding, part, palette);
    const slot = part === "enzyme" ? "enz" : "ves";
    setStop(paint[slot][0], mix(drawn.fill, SHEEN, 0.3));
    setStop(paint[slot][1], drawn.fill);
    setStop(paint[slot][2], mix(drawn.fill, SHADE, 0.22));
    parts[part].setAttribute("stroke", drawn.stroke);
    parts[part].setAttribute("stroke-width", 1.4);
  }
  parts.vesicleGleam.setAttribute("fill", SHEEN);
}

/** Ink the leader lines to match their labels, so a line and the words it comes from are one thing. */
export function paintLeaders(parts, finding, palette) {
  const drawn = LABELS.filter((label) => label.leader);
  [...parts.leaders.children].forEach((one, i) => {
    const ink = labelInk(finding, drawn[i].over, palette);
    const [line, dot] = one.children;
    line.setAttribute("stroke", ink);
    dot.setAttribute("fill", ink);
    one.setAttribute("opacity", "0.72");
  });
}

/** The ink one label wears, measured against whatever is actually behind it. */
export function labelInk(finding, over, palette) {
  const behind = over ? toneOf(finding, over, palette).colour : palette.edge;
  return [mix(palette.cell, SHADE, 0.62), mix(palette.cell, SHEEN, 0.74)]
    .reduce((best, ink) => (contrast(ink, behind) > contrast(best, behind) ? ink : best));
}

/** The one frame a still gets. Chosen so the findings differ at a glance rather than by luck: the
 *  transmitter has crossed the gap and is sitting in it, which is the moment the crowded cleft and
 *  the quiet one look least alike. */
export const STILL_AT = CYCLE * (CROSS + 0.28);
