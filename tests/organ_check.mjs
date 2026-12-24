// prints what the shared organ contract says, so tests/test_halflife.py can compare it.
// node tests/organ_check.mjs

import { defineOrgan, litState, structureTone, legendFor, TONE } from "../web/js/organ-scene.js";

// the heart's own findings, imported without three.js: heart-scene.js pulls in the renderer, so the
// table is restated here and the test checks the two stay in step
const { FINDINGS } = await import("../web/js/heart-findings.js");
// the synapse is the second organ and the reason the contract was pulled out at all. it imports
// cleanly here because synapse-findings.js holds no drawing either
const { FINDINGS: SYN, SYNAPSE } = await import("../web/js/synapse-findings.js");
// the painter itself, not a copy of its arithmetic: it imports cleanly in node because the drawing
// only touches the DOM inside its functions, and measuring a copy would measure the copy
const { silentTone, toneOf } = await import("../web/js/synapse-scene.js");
// the effect group to scene map. it imports in node because organ-views.js holds no DOM and pulls
// the card modules in only inside mountScene, which is the whole reason it is a separate file
const { SCENES } = await import("../web/js/organ-views.js");
const { contrast } = await import("../web/js/organ-scene.js");

/* The two palettes as the app actually sets them, read out of the tokens file rather than restated,
   so a token edit moves the numbers below instead of quietly leaving them behind. This used to read
   web/synapse.html, because that page carried its own copy of the organ colours while it was an
   unlinked prototype. They are in web/css/tokens.css now, which is where the one rule about colours
   always said they belonged, and the Lab needed them there to draw an organ at all. */
import { readFileSync } from "node:fs";
const page = readFileSync(new URL("../web/css/tokens.css", import.meta.url), "utf8");
const palettes = {};
for (const [theme, selector] of [["dark", ':root[data-theme="dark"] {'], ["light", ':root[data-theme="light"] {']]) {
  const block = page.slice(page.indexOf(selector), page.indexOf("}", page.indexOf(selector)));
  const token = (name) => block.match(new RegExp(`--${name}:\\s*(#[0-9A-Fa-f]{6})`))[1];
  palettes[theme] = {
    cell: token("syn-cell"), lit: token("syn-lit"), recede: token("syn-recede"),
    edge: token("panel"), ink: token("muted"), transmitter: token("syn-transmitter"),
  };
}

/* What the two fixes are for, measured end to end. The lit cue has to be comfortably clear of the
   3:1 floor for telling two graphical things apart and not sitting on it, the no finding card must
   not outshine a card that has one, and a structure that can never light has to be visible anyway. */
const measured = {};
for (const [theme, palette] of Object.entries(palettes)) {
  const litPart = SYN.reuptake.lit[0];
  const lit = toneOf(SYN.reuptake, litPart, palette).colour;
  const receded = toneOf(SYN.reuptake, "terminal-bouton", palette).colour;
  const resting = toneOf(SYN.none, "terminal-bouton", palette).colour;
  const silent = silentTone(SYN.none, "vesicles", palette);
  measured[theme] = {
    litAgainstReceded: +contrast(lit, receded).toFixed(2),
    // the inversion: the same structure on the card with no finding, against the card with one
    restingAgainstReceded: +contrast(resting, receded).toFixed(2),
    silentOutlineAgainstHost: +contrast(silent.stroke, silent.behind).toFixed(2),
    // and the silent structure's own fill must stay quiet, or it becomes a second signal
    silentFillAgainstHost: +contrast(silent.fill, silent.behind).toFixed(2),
  };
}

const organ = defineOrgan({
  id: "heart",
  structures: ["myocardium-left-ventricle", "myocardium-right-ventricle",
               "myocardium-left-atrium", "myocardium-right-atrium",
               "vessel-aorta", "vessel-pulmonary-artery"],
  wires: ["sa-node", "av-node", "internodal", "his", "bundle-left", "bundle-right",
          "purkinje-left-0", "purkinje-left-1", "purkinje-left-2", "purkinje-left-3",
          "purkinje-right-0", "purkinje-right-1", "purkinje-right-2"],
  findings: FINDINGS,
});

const refused = (organDef) => {
  try { defineOrgan(organDef); return null; } catch (error) { return error.message; }
};

/* Every effect group gets a drawing, and the drawing it gets exists.
   A group with no scene does not break anything: it renders a finding card with a hole where the
   picture goes, which looks exactly like a picture that has not loaded. That is the reachability
   shape, so it is checked here against the real effect table rather than left to be noticed. */
const scenes = {};
for (const [effect, { organ, finding }] of Object.entries(SCENES)) {
  const table = organ === "heart" ? FINDINGS : organ === "synapse" ? SYN : null;
  scenes[effect] = { organ, finding, drawable: Boolean(table && table[finding]) };
}

console.log(JSON.stringify({
  tone: TONE,
  scenes,
  // the mesh's lit mix stays below the recede mix, because ACES bleaches anything bright and the
  // contrast has to come from pushing everything else down instead
  meshLitIsGentlerThanRecede: TONE.litMix.mesh < TONE.recedeMix,
  // the drawing's does not, and that is the point: there is no tone mapper in an SVG, so the number
  // is free to be what the contrast needs. it was 0.26 for a while purely by inheritance
  drawingLitIsStronger: TONE.litMix.drawing > TONE.litMix.mesh,
  // a scene with nothing lit steps back as far as a receded structure, so the resting drawing is
  // the same on every card and only the light a finding adds ever differs
  restIsAsFarBackAsRecede: TONE.restMix === TONE.recedeMix,
  // the two renderers are the only two, and a typo in the key would silently mean a lit mix of
  // undefined, which paints NaN and fails quietly
  litMixKeys: Object.keys(TONE.litMix).sort(),
  states: {
    qtVentricle: litState(FINDINGS.qt, "myocardium-left-ventricle"),
    qtAtrium: litState(FINDINGS.qt, "myocardium-left-atrium"),
    qtWire: litState(FINDINGS.qt, "his"),
    conductionSa: litState(FINDINGS.conduction, "sa-node"),
    conductionVentricle: litState(FINDINGS.conduction, "myocardium-left-ventricle"),
    // nothing is lit on the baseline card, which is its own state and no longer its own brightness
    noneVentricle: litState(FINDINGS.none, "myocardium-left-ventricle"),
  },
  // outside, no finding is signalled at all, whatever the finding is
  solidStateIsSilent: ["qt", "conduction"].every((key) =>
    organ.structures.every((s) => {
      const t = structureTone(FINDINGS[key], s, 0);
      return t.litMix === 0 && t.recedeMix === 0 && t.alphaMix === 0;
    })),
  legendQt: legendFor(FINDINGS.qt).map((row) => [row.name, row.lit]),
  measured,

  // the second organ, held to the same contract by the same function
  synapse: {
    silent: SYNAPSE.silent,
    // the two findings are about opposite sides of the gap, so they must never light the same part
    reuptakeLights: SYN.reuptake.lit,
    receptorLights: SYN.receptor.lit,
    sharesNothing: SYN.reuptake.lit.every((s) => !SYN.receptor.lit.includes(s)),
    // the vesicles and the enzyme are drawn and lit by nothing, and no legend anywhere mentions them
    silentIsNeverLit: SYNAPSE.silent.every((part) =>
      Object.values(SYN).every((f) => !f.lit.includes(part))),
    silentIsNeverExplained: ["vesicle", "enzyme"].every((word) =>
      Object.values(SYN).every((f) =>
        f.legend.every(([name, says]) => !`${name} ${says}`.toLowerCase().includes(word)))),
    // whatever a finding is about, the other side of the gap recedes rather than going dark
    receptorStateUnderReuptake: litState(SYN.reuptake, "receptor"),
    transporterStateUnderReceptor: litState(SYN.receptor, "transporter"),
    noneIsNeutral: litState(SYN.none, "receptor"),
  },
  refusals: {
    unknownStructure: refused({ id: "x", structures: ["a"], findings: {
      f: { lit: ["typo"], legend: [["A", "lit, yes"]] } } }),
    drugClaim: refused({ id: "x", structures: ["a"], findings: {
      f: { lit: ["a"], legend: [["A", "lit, yes"], ["B", "not lit, the rate is unchanged"]] } } }),
    contradictsItself: refused({ id: "x", structures: ["a"], findings: {
      f: { lit: [], legend: [["A", "lit, yes"]] } } }),
    // the two the synapse needs: a silent part may not be lit, and may not be explained away either
    lightingASilentPart: refused({ id: "x", structures: ["a", "vesicles"],
      silent: [["vesicles", "vesicle"]], findings: {
        f: { lit: ["vesicles"], legend: [["A", "lit, yes"]] } } }),
    explainingASilentPart: refused({ id: "x", structures: ["a", "vesicles"],
      silent: [["vesicles", "vesicle"]], findings: {
        f: { lit: ["a"], legend: [["A", "lit, yes"], ["Vesicles", "not lit, no finding names them"]] } } }),
    silentPartDoesNotExist: refused({ id: "x", structures: ["a"], silent: [["ghost", "ghost"]],
      findings: { f: { lit: ["a"], legend: [["A", "lit, yes"]] } } }),
  },
}, null, 1));
