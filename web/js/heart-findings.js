/* The heart's structures and its findings, kept apart from the renderer so node can read them.

   heart-scene.js imports three.js, which does not load outside a browser, so the table lived
   somewhere the tests could not reach it. The findings are the part most worth testing: which
   structures a finding lights and what the legend claims about the rest are exactly the things that
   would be wrong in a way nobody notices on screen. */

import { defineOrgan } from "./organ-scene.js";

export const MUSCLE = [
  "myocardium-left-ventricle", "myocardium-right-ventricle",
  "myocardium-left-atrium", "myocardium-right-atrium",
];
export const VESSELS = ["vessel-aorta", "vessel-pulmonary-artery"];

export const ATRIA = ["myocardium-left-atrium", "myocardium-right-atrium"];
export const VENTRICLES = ["myocardium-left-ventricle", "myocardium-right-ventricle"];

/** The findings. Timings are illustrative shape, never a measurement, and never shown as numbers. */
export const FINDINGS = {
  none: {
    id: "none",
    lit: [],
    period: 0.92, avGap: 0.15, repolarise: 0.30,
    trace: "plain",
    ecg: "Nothing is marked, because nothing is claimed here for this pair.",
    legend: [["Nothing lit", "nothing is claimed here for this pair, so nothing is marked"]],
  },
  conduction: {
    id: "conduction",
    lit: ["sa-node", "av-node"],
    period: 1.34, avGap: 0.29, repolarise: 0.30,
    trace: "pr",
    ecg: "Beats further apart, and the P wave further from the spike. Resting trace dotted behind.",
    legend: [
      ["Sinoatrial node", "lit, this finding is about how fast it fires"],
      ["Atrioventricular node", "lit, this finding is about the delay it adds"],
      ["Ventricular myocardium", "not lit, this finding is not about repolarisation"],
      ["His bundle, branches, Purkinje", "not lit, no finding here names them"],
    ],
  },
  qt: {
    id: "qt",
    lit: VENTRICLES,
    period: 0.92, avGap: 0.15, repolarise: 0.52,
    trace: "qt",
    ecg: "Same rate, but the T wave sits further from the spike. Resting trace dotted behind.",
    legend: [
      ["Ventricular myocardium", "lit, this finding is about how long repolarisation takes"],
      ["Conduction system", "not lit, QT is not a conduction finding"],
      ["Sinoatrial and AV nodes", "not lit, this finding is not about rate. Sotalol is also a "
        + "beta blocker and does slow the rate, but that is a separate finding, not this one"],
      ["Atrial myocardium", "not lit, this finding is about the ventricles"],
    ],
  },
};

// the ids the conduction wires are built with, listed here so defineOrgan can catch a finding that
// names one that does not exist. heart-conduction.js builds them from the landmarks
const WIRES = ["sa-node", "av-node", "internodal", "his", "bundle-left", "bundle-right",
               "purkinje-left-0", "purkinje-left-1", "purkinje-left-2", "purkinje-left-3",
               "purkinje-right-0", "purkinje-right-1", "purkinje-right-2"];

// throws at load if a finding lights a structure this organ does not have, or if a "not lit" line
// slips back into saying the drugs leave a structure alone
export const HEART = defineOrgan({
  id: "heart", structures: [...MUSCLE, ...VESSELS], wires: WIRES, findings: FINDINGS,
});
