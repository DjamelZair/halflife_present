/* The contract every organ view shares. No three.js in here and no geometry, so it runs in node and
   tests/organ_check.mjs can hold it to its promises.

   The heart was the first organ and the synapse is the second, and the thing they have in common is
   not how they are drawn. It is the rule: only what a finding touches changes, everything else stays
   neutral, and the viewer must be able to point at the lit part without reading the legend. That rule
   lived inside heart-scene.js tangled up with the glTF regions, so a second organ would have meant a
   second copy of it, and two copies of a rule is two rules.

   What is shared: which structures a finding lights, how far everything else steps back, the words the
   legend uses, and the check that a finding never names a structure the organ does not have. What is
   not shared: the geometry, the materials and the lighting, because a heart is a mesh from a CT scan
   and a synapse is a drawing, and pretending those are the same thing would help nobody. */

/** How far a structure moves from its resting tone. One set of numbers for every organ, so the heart
    and the synapse recede by the same amount and the viewer learns the language once.

    litMix is deliberately the smaller number. The signal is a hue, not a brightness: ACES compresses
    anything bright towards white, so pushing the lit structure harder just bleaches it and the colour
    stops meaning anything. The contrast comes from recedeMix instead, pushing everything else down. */
export const TONE = {
  litMix: 0.26,        // how far a lit structure moves towards the lit tone
  recedeMix: 0.68,     // how far an unlit structure moves towards the recede tone, when anything is lit
  recedeAlpha: 0.34,   // how much transparency an unlit structure gains on top of that
  wireRecedeMix: 0.55, // the drawn parts step back a little less, they are thin and vanish easily
};

/** What a finding has to say about one structure. Three states and no fourth: a structure is the
    subject of this finding, or it is not and something else is, or nothing on this organ is lit. */
export function litState(finding, structure) {
  if (finding.lit.includes(structure)) return "lit";
  return finding.lit.length ? "receded" : "neutral";
}

/** The colour mix and opacity for one structure, given how far inside the view has opened (0 to 1).

    Nothing is signalled at all from the outside. The first state is the realistic organ and that is
    its whole job: a hint of the lit tone out there sounded good and was wrong, because emissive is
    only ever small next to a bright base and muscle in linear space is almost pure red, so a little
    pale blue roughly triples the green channel and the organ goes pink. The signal belongs inside,
    where there is a resting structure next to it to compare against. */
export function structureTone(finding, structure, inside, { wire = false } = {}) {
  const state = litState(finding, structure);
  const recedeMix = wire ? TONE.wireRecedeMix : TONE.recedeMix;
  return {
    state,
    litMix: state === "lit" ? TONE.litMix * inside : 0,
    recedeMix: state === "receded" ? recedeMix * inside : 0,
    alphaMix: state === "receded" ? TONE.recedeAlpha * inside : 0,
  };
}

/** The legend, as rows of [structure name, what this finding says about it].

    Every "not lit" line is a statement about the finding, never about the drugs. "Not lit" means this
    finding does not concern that structure. It does not mean the drugs leave it alone: sotalol is a
    beta blocker and does slow the rate, and saying otherwise on the QT card would be a claim we have
    not sourced and that happens to be false. defineOrgan refuses a legend line that breaks this. */
export function legendFor(finding) {
  return finding.legend.map(([name, says]) => ({ name, says, lit: says.startsWith("lit") }));
}

// wording a "not lit" line must never use, because each one says the drugs do nothing to that
// structure rather than saying this finding is not about it
const FORBIDDEN = ["unchanged", "untouched", "not affected", "unaffected", "stays as it is",
                   "leaves it alone", "does not change", "is normal"];

/** Build an organ and refuse a broken one at load, rather than drawing a finding that lights nothing.

    silent is the list of structures that are drawn and lit by nothing: [id, the word a legend must not
    use for it]. The synapse has vesicles and a breakdown enzyme, and both belong in the drawing because
    a synapse without them is not a synapse. Neither has a sourced finding, so neither ever lights, and
    the legend never mentions them either. A line saying why something is dark is a claim about the
    drugs wearing the clothes of a caption, and the reader has no way to tell the two apart. They can be
    lit the moment a row exists: dexamfetamine's vesicular transporter mechanism is in ChEMBL already
    and would light the vesicles, and taking a structure out of silent is the one line that does it.

    A finding naming a structure the organ does not have is the failure that worries me most: it fails
    silently, the card renders, nothing is lit, and it looks exactly like a pair with no finding. A
    typo in one id would be invisible on screen and wrong in the only way that matters. */
export function defineOrgan({ id, structures, findings, wires = [], silent = [] }) {
  const known = new Set([...structures, ...wires]);
  const mute = new Map(silent);
  for (const [structure] of silent) {
    if (!known.has(structure)) {
      throw new Error(`${id} marks "${structure}" silent but does not have it`);
    }
  }
  for (const [key, finding] of Object.entries(findings)) {
    const unknown = finding.lit.filter((s) => !known.has(s));
    if (unknown.length) {
      throw new Error(`${id} finding "${key}" lights structures this organ does not have: ${unknown.join(", ")}`);
    }
    const spoken = finding.lit.filter((s) => mute.has(s));
    if (spoken.length) {
      throw new Error(`${id} finding "${key}" lights ${spoken.join(", ")}, which is drawn on purpose and `
        + "lit by nothing. No sourced finding concerns it yet. Take it out of silent when one does.");
    }
    if (!finding.legend?.length) throw new Error(`${id} finding "${key}" has no legend`);
    for (const [name, says] of finding.legend) {
      const named = [...mute].find(([, word]) => `${name} ${says}`.toLowerCase().includes(word));
      if (named) {
        throw new Error(`${id} finding "${key}" legend mentions "${named[1]}", which is drawn and never `
          + "lit. A legend that explains why something is dark turns a quiet part of the drawing into a "
          + "claim about the drugs. Leave it out.");
      }
      const bad = FORBIDDEN.find((w) => says.toLowerCase().includes(w));
      if (bad) {
        throw new Error(`${id} finding "${key}" legend row "${name}" says "${bad}", which is a claim about `
          + "the drugs. A not lit line says the finding does not concern that structure.");
      }
    }
    // a finding that lights nothing is allowed, that is the neutral baseline, but it may not also
    // claim a structure is lit, or the card contradicts itself
    if (!finding.lit.length && finding.legend.some(([, says]) => says.startsWith("lit"))) {
      throw new Error(`${id} finding "${key}" lights nothing but its legend says something is lit`);
    }
  }
  return { id, structures, wires, findings, silent: silent.map(([s]) => s) };
}
