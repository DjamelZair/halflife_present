// prints what the shared organ contract says, so tests/test_halflife.py can compare it.
// node tests/organ_check.mjs

import { defineOrgan, litState, structureTone, legendFor, TONE } from "../web/js/organ-scene.js";

// the heart's own findings, imported without three.js: heart-scene.js pulls in the renderer, so the
// table is restated here and the test checks the two stay in step
const { FINDINGS } = await import("../web/js/heart-findings.js");
// the synapse is the second organ and the reason the contract was pulled out at all. it imports
// cleanly here because synapse-findings.js holds no drawing either
const { FINDINGS: SYN, SYNAPSE } = await import("../web/js/synapse-findings.js");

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

console.log(JSON.stringify({
  tone: TONE,
  // the lit mix has to stay below the recede mix: the signal is a hue, and brightness bleaches
  litIsGentlerThanRecede: TONE.litMix < TONE.recedeMix,
  states: {
    qtVentricle: litState(FINDINGS.qt, "myocardium-left-ventricle"),
    qtAtrium: litState(FINDINGS.qt, "myocardium-left-atrium"),
    qtWire: litState(FINDINGS.qt, "his"),
    conductionSa: litState(FINDINGS.conduction, "sa-node"),
    conductionVentricle: litState(FINDINGS.conduction, "myocardium-left-ventricle"),
    // nothing is lit on the baseline card, so nothing recedes either
    noneVentricle: litState(FINDINGS.none, "myocardium-left-ventricle"),
  },
  // outside, no finding is signalled at all, whatever the finding is
  solidStateIsSilent: ["qt", "conduction"].every((key) =>
    organ.structures.every((s) => {
      const t = structureTone(FINDINGS[key], s, 0);
      return t.litMix === 0 && t.recedeMix === 0 && t.alphaMix === 0;
    })),
  legendQt: legendFor(FINDINGS.qt).map((row) => [row.name, row.lit]),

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
