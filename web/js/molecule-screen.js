// the Molecule screen: everything else about the molecule of the day, the 3D itself stays on the one canvas

import { renderDrugInfo, renderWhyToday } from "./drug-info.js";
import { labelInteractions } from "./label-interactions.js";
import { nameCandidates } from "./resolve.js";
import { pdKnows } from "./pd.js";
import { WEAK_LINE } from "./lab-story-model.js";
import { ELEMENT_NAMES, PALETTES, clearOverrides, colourFor, elementName, isUnnamed, overrides,
         paletteName, setOverride, setPalette } from "./atom-colours.js";


const ROWS = [
  ["Molecular weight", "Molecular weight", " g/mol"],
  ["logP", "logP", ""],
  ["TPSA", "TPSA", " Å²"],
  ["H bond donors", "H bond donors", ""],
  ["H bond acceptors", "H bond acceptors", ""],
  ["Rotatable bonds", "Rotatable bonds", ""],
  ["Rings", "Rings", ""],
  ["Rule of five violations", "Rule of five violations", ""],
];

const byId = (id) => document.getElementById(id);

const el = (tag, className, text) => Object.assign(document.createElement(tag), { className, textContent: text });

// where the 3D shape came from, said plainly. a calculated shape is one likely shape, not the measured one
const STRUCTURE_NOTES = {
  "PubChem 3D": "Structure: 3D shape from PubChem",
  "RDKit conformer": "Structure: computed 3D model (RDKit)",
  "OpenChemLib conformer": "Structure: computed in this browser (OpenChemLib), one likely shape",
};

export function formulaNodes(formula) {
  // C48H48 becomes C, subscript 48, H, subscript 48
  return formula.split(/(\d+)/).filter(Boolean).map((part) => {
    if (!/^\d+$/.test(part)) return document.createTextNode(part);
    const sub = document.createElement("sub");
    sub.textContent = part;
    return sub;
  });
}

const ORDER = Object.keys(ELEMENT_NAMES);
const place = (element) => (ORDER.indexOf(element) + 1 || ORDER.length + 1);

function legend(structure, hydrogens) {
  const present = new Set(structure.atoms.map((a) => a[0]));
  if (!hydrogens) present.delete("H");
  const items = [...present].sort((a, b) => place(a) - place(b));
  byId("molecule-legend").replaceChildren(...items.map((element) => {
    const li = document.createElement("li");
    // the swatch is the control for that element's colour, not a picture of it. A legend is
    // already a list of "this colour means this element", so the place to change one is the
    // place it is explained. The native picker is the whole widget on a phone
    const label = document.createElement("label");
    label.className = "swatch-pick";
    const field = document.createElement("input");
    field.type = "color";
    field.value = colourFor(element);
    field.setAttribute("aria-label", `Colour for ${elementName(element).toLowerCase()}`);
    field.addEventListener("input", () => setOverride(element, field.value));
    const swatch = document.createElement("span");
    swatch.className = "swatch";
    swatch.style.background = colourFor(element);
    label.append(field, swatch);
    // the element's own name, never another one's. "Chlorine" under a platinum atom was the bug
    li.append(label, elementName(element));
    if (isUnnamed(element)) li.append(" ", el("span", "legend-unnamed", "no colour of its own"));
    return li;
  }));
  byId("molecule-hydrogens-note").hidden = hydrogens;
  paletteControls();
}

/** The palette picker, and the way back from a colour somebody has changed. */
function paletteControls() {
  const host = byId("molecule-palette");
  const chosen = paletteName();
  const parts = Object.entries(PALETTES).map(([name, palette]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button-quiet palette-choice";
    button.textContent = palette.label;
    button.setAttribute("aria-pressed", String(name === chosen));
    button.title = palette.note;
    button.addEventListener("click", () => setPalette(name));
    return button;
  });
  if (Object.keys(overrides()).length) {
    const back = document.createElement("button");
    back.type = "button";
    back.className = "button-quiet palette-choice";
    back.textContent = "Put the colours back";
    back.addEventListener("click", clearOverrides);
    parts.push(back);
  }
  // no label of its own: the heading two lines up is "Atom colours" and saying it twice is
  // the noise. The hint is the part nobody can guess, because a swatch has never been a
  // control here before
  host.replaceChildren(...parts, el("p", "palette-hint", "Tap a colour to change it."));
}

export function showHydrogensInLegend(structure, hydrogens) {
  if (structure) legend(structure, hydrogens);
}

// its enzyme and transporter roles, from the FDA tables only
function fdaRoles(cyp, name, names) {
  if (!cyp) return [];
  // PubChem's title can be "Cyclosporin A" where the table says ciclosporin, so try every name it goes by
  const key = nameCandidates(name, names).find((n) =>
    cyp.rows.some((r) => r.drug.toLowerCase() === n) || cyp.transporters.some((r) => r.drug.toLowerCase() === n));
  if (!key) return [];
  return [
    ...cyp.rows.filter((r) => r.drug.toLowerCase() === key).map((r) => ({ text: `${r.role}, ${r.enzyme}`, weak: r.role.startsWith("weak"), drug: r.drug })),
    ...cyp.transporters.filter((r) => r.drug.toLowerCase() === key).map((r) => ({ text: `${r.role}, ${r.transporter}`, weak: false, drug: r.drug })),
  ];
}

// the FDA table section: the roles, or an honest "no data here", and the way into the Lab
function renderFdaRoles(cyp, name, names, pd) {
  const roles = fdaRoles(cyp, name, names);
  const list = byId("molecule-roles");
  list.replaceChildren(...roles.map(({ text, weak }) => {
    const li = document.createElement("li");
    li.textContent = text.charAt(0).toUpperCase() + text.slice(1);
    if (weak) li.className = "weak";
    return li;
  }));
  list.hidden = !roles.length;
  const none = byId("molecule-no-roles");
  // not being in a list of examples says nothing about whether a drug interacts
  none.textContent = `${name.charAt(0).toUpperCase() + name.slice(1)} is not in FDA's example table, so there is no `
    + "data here for it. The table holds examples, so that is not the same as having no interactions.";
  none.hidden = roles.length > 0;
  const weak = byId("molecule-weak");
  weak.textContent = WEAK_LINE;
  weak.hidden = !roles.some((r) => r.weak);
  /* The way into the Lab, by either of the Lab's two lists.
   *
   * It went by the FDA table alone, which is the third time reachability has bitten: the Lab's drug
   * list has been the FDA table plus every drug we hold a body target for since the PD side existed,
   * and 106 of the 147 drugs with a body finding have no FDA row at all. For every one of those the
   * Molecule screen showed the honest "not in FDA's example table" and then no way through, so the
   * finding was correct, rendered, and had no route to it.
   *
   * The button says which kind of answer is waiting, because "see interactions" over a drug with no
   * FDA row would promise a ratio that cannot come. */
  const button = byId("molecule-to-lab");
  const known = roles.length ? roles[0].drug
    : nameCandidates(name, names).find((candidate) => pdKnows(pd, candidate)) ?? null;
  button.hidden = !known;
  if (known) {
    // both forms name the subject, the kind of answer and where it lands, in that order, and
    // neither is long enough to leave "Lab" alone on a second line at 390 px
    button.textContent = roles.length ? `See ${known} interactions in the Lab`
      : `See ${known}'s body effects in the Lab`;
    button.onclick = () => { location.hash = `#lab?a=${encodeURIComponent(known)}&b=`; };
  }
}

// FDA's own label text, fetched per drug. it arrives late, so an older lookup never overwrites a newer one
let labelAt = 0;
async function renderLabel(name, names) {
  const id = ++labelAt;
  const section = byId("molecule-label");
  section.hidden = true;
  byId("molecule-label-quote").textContent = "";
  byId("molecule-label-bound").textContent = "";
  const found = await labelInteractions(name, names);
  if (id !== labelAt || !found) return;
  const quote = byId("molecule-label-quote");
  if (found.reason === "combination") {
    // say it, because a drug that shows nothing at all looks like the app is broken. this is the
    // whole answer rather than a bound on one, so it goes in the visible line and not in the fold
    quote.hidden = true;
    byId("molecule-label-bound").textContent =
      "No single-ingredient FDA label with an interactions section. The ones openFDA has for this drug are all "
      + "combination products, and another product's interactions are not this drug's.";
    byId("molecule-label-source").textContent = "";
    section.hidden = false;
    return;
  }
  quote.hidden = false;
  quote.textContent = found.text;
  /* The provenance used to be one paragraph at body weight under the quote, and it was three
     different kinds of thing in a row. Which regulator wrote it bounds what the quote covers, and
     a Dutch pharmacist reading an American interaction section needs that sentence whether or not
     he opens anything. The version, the route in and the link say where the file came from, which
     is what a fold is for. So the bound stays and the rest goes down into "For the nerds". */
  byId("molecule-label-bound").textContent = "FDA's own words, not the European SmPC.";
  byId("molecule-label-source").replaceChildren(
    document.createTextNode(`Quoted from the US prescribing information for ${found.generic}`
      + `${found.effective ? `, version of ${found.effective}` : ""}, through openFDA. `),
    Object.assign(document.createElement("a"), { className: "text-link", href: found.url, target: "_blank",
                                                 rel: "noopener", textContent: "Read the label" }),
  );
  section.hidden = false;
}

export function renderMoleculeScreen(mol, structure, cyp, names = {}, pd = null) {
  const empty = !mol;
  byId("molecule-stage").hidden = empty || !structure;
  byId("molecule-sheet").hidden = empty;
  byId("molecule-empty").hidden = !empty;
  if (empty) return;

  byId("molecule-title").textContent = mol.name.charAt(0).toUpperCase() + mol.name.slice(1);
  const formula = byId("molecule-formula");
  formula.replaceChildren(...formulaNodes(mol.Formula));

  byId("molecule-properties").replaceChildren(...ROWS.flatMap(([label, key, unit]) => {
    if (mol[key] === undefined) return [];
    const row = document.createElement("div");
    const dt = document.createElement("dt");
    const dd = document.createElement("dd");
    dt.textContent = label;
    dd.textContent = `${mol[key]}${unit}`;
    row.append(dt, dd);
    return [row];
  }));

  renderWhyToday(byId("molecule-why"), mol.reason);
  renderDrugInfo(byId("drug-info-full"), mol, { open: true });
  renderFdaRoles(cyp, mol.name, names, pd);
  renderLabel(mol.name, names);

  const source = byId("molecule-source");
  source.hidden = !mol.url;
  if (mol.url) {
    source.href = mol.url;
    source.textContent = `View ${mol.name} on ${mol.source}`;
  }
  byId("molecule-props-note").textContent = mol.lookup ? "Computed by PubChem." : "Calculated with RDKit from the structure.";
  const note = byId("molecule-structure");
  note.textContent = STRUCTURE_NOTES[structure?.coords] ?? "";
  note.hidden = !structure || (!mol.lookup && structure.coords === "PubChem 3D");
  const no3d = byId("molecule-no-3d");
  no3d.textContent = mol.lookup ? "No 3D shape for this one, the properties are all here." : "No 3D structure today, the properties are all here.";
  no3d.hidden = Boolean(structure);
  if (structure) legend(structure, false);
}
