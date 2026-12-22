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
    and the synapse recede by the same amount and the viewer learns the language once. */
export const TONE = {
  /* How far a lit structure moves towards the lit tone. Two numbers, one per renderer, each with its
     own reason, because for a while there was one number carrying a reason that only applied to one
     of them and the other inherited it silently. */
  litMix: {
    /* three.js. ACES tone mapping compresses anything bright towards white, so pushing the lit
       structure harder bleaches the hue out and the colour stops meaning anything: past about 0.3
       the lit myocardium goes pale rather than blue. Here the contrast has to come from recedeMix,
       pushing everything else down, and this number stays small on purpose. */
    mesh: 0.26,
    /* An SVG, painted in plain sRGB. There is no tone mapper, nothing compresses, and a number means
       what it looks like, so none of the reason above applies. It was 0.26 anyway, copied across
       with structureTone, which put the signal on #7282ac, a steel grey, and is why the lit part was
       hard to find. This one is set by measurement instead of by inheritance: at 0.74 a lit
       structure is 6.65:1 against a receded neighbour in dark and 4.51:1 in light, both well clear
       of the 3:1 floor for telling two graphical things apart. */
    drawing: 0.74,
  },
  recedeMix: 0.68,     // how far an unlit structure moves towards the recede tone, when anything is lit
  recedeAlpha: 0.34,   // how much transparency an unlit structure gains on top of that
  wireRecedeMix: 0.55, // the drawn parts step back a little less, they are thin and vanish easily
  /* Nothing on this scene is lit at all. Every structure steps back by exactly as much as a receded
     one, and the two being equal is the decision rather than a coincidence: the resting drawing then
     looks the same on every card, and the only thing that ever differs between two cards is the
     light a finding adds. At the full tone instead, the no finding card was the brightest thing in a
     row of three, measured 1.70:1 above the same structure on the cards that did have a finding. The
     inversion was in the area, not in the peak: one small bright part on a receded body is less
     light than a whole drawing at full strength. */
  restMix: 0.68,
  /* A structure drawn on purpose and lit by nothing still has to be clearly drawn. The synapse's
     vesicles sat at 1.33:1 against the terminal they live in, under the point of being seen at all,
     and an enforcement in defineOrgan about something nobody can see protects nothing. How a
     renderer reaches this is its own business, the number is the promise. */
  silentFloor: 2.2,
};

/* Colour arithmetic in plain sRGB, for the promises above. It lives here rather than in a renderer
   because the drawing and the tests both need it and two implementations of a contrast ratio drift.
   heart-scene.js keeps its own linear space version on purpose: three.js mixes in linear sRGB, where
   a 26% mix lands where a 46% mix lands here, and that difference cost a day once. */
const channels = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const toHex = (rgb) => `#${rgb.map((c) => Math.round(Math.max(0, Math.min(255, c)))
  .toString(16).padStart(2, "0")).join("")}`;

export function mixHex(from, towards, amount) {
  if (amount <= 0) return from;
  const target = channels(towards);
  return toHex(channels(from).map((c, i) => c + (target[i] - c) * amount));
}

export function luminance(hex) {
  const channel = (c) => (c / 255 <= 0.03928 ? c / 255 / 12.92 : ((c / 255 + 0.055) / 1.055) ** 2.4);
  const [r, g, b] = channels(hex).map(channel);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** WCAG contrast ratio, 1 to 21. Used for the signal and for the silent floor, so both are measured
    rather than judged by eye. */
export function contrast(a, b) {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (high + 0.05) / (low + 0.05);
}

/** Steps away from what a shape sits on until it can be seen, and says how far it got. Used for the
    structures that may never light: they have to be found without being signalled. */
export function stepUntilVisible(host, towards, floor) {
  for (let amount = 0.2; amount <= 1.0001; amount += 0.1) {
    const candidate = mixHex(host, towards, Math.min(amount, 1));
    if (contrast(candidate, host) >= floor) return candidate;
  }
  return towards;
}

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
export function structureTone(finding, structure, inside, { wire = false, renderer = "mesh" } = {}) {
  const state = litState(finding, structure);
  // a wire is thin and vanishes easily, so it steps back less whichever of the two reasons applies
  const back = wire ? TONE.wireRecedeMix : (state === "neutral" ? TONE.restMix : TONE.recedeMix);
  return {
    state,
    litMix: state === "lit" ? TONE.litMix[renderer] * inside : 0,
    // neutral steps back as far as receded does, so the resting drawing is the same on every card
    recedeMix: state === "lit" ? 0 : back * inside,
    alphaMix: state === "lit" ? 0 : TONE.recedeAlpha * inside,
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
