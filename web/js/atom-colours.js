// One source for the colour of an atom, read by the 3D scene, the flat depiction and the legend.
//
// There used to be two tables, one in the scene and one on the Molecule screen, each with its own
// fallback to chlorine. They agreed for every organic molecule and then both got platinum wrong
// in the same way on the same day: the scene painted it chlorine violet and the legend wrote
// "Chlorine" underneath it. Two tables that must agree are one table, and a fallback that means
// "the colour of chlorine" cannot also mean "the colour of an element we have no colour for".
// That is the third time a token has answered two questions here.
//
// The colours stay in tokens.css, like every colour in this app. What lives here is which token
// an element reads, and what the person has chosen.

// in the order the legend lists them, which is the order a structural formula is read in:
// the organic set first, then everything else, hydrogen last because it is the optional extra
export const ELEMENT_NAMES = {
  C: "Carbon", O: "Oxygen", N: "Nitrogen", S: "Sulphur", Cl: "Chlorine", F: "Fluorine",
  Br: "Bromine", I: "Iodine", P: "Phosphorus", B: "Boron", Si: "Silicon", Se: "Selenium",
  As: "Arsenic", Sb: "Antimony", Li: "Lithium", Na: "Sodium", Mg: "Magnesium", Al: "Aluminium",
  K: "Potassium", Ca: "Calcium", Mn: "Manganese", Fe: "Iron", Co: "Cobalt", Cu: "Copper",
  Zn: "Zinc", Sr: "Strontium", Zr: "Zirconium", Tc: "Technetium", Ag: "Silver",
  La: "Lanthanum", Gd: "Gadolinium", Pt: "Platinum", Au: "Gold", Bi: "Bismuth",
  H: "Hydrogen",
};

export const PALETTES = {
  halflife: {
    label: "Halflife",
    note: "Ours, tuned to the page it sits on. It names the seven elements almost every drug is "
      + "made of, and anything else takes the unnamed tone.",
    tokens: { H: "--atom-h", C: "--atom-c", N: "--atom-n", O: "--atom-o",
              F: "--atom-f", S: "--atom-s", Cl: "--atom-cl" },
  },
  jmol: {
    label: "Jmol",
    note: "The element colours Jmol, PyMOL and most chemistry software use, so they are the ones "
      + "you already know. The same in both themes, because the standard is.",
    tokens: Object.fromEntries(Object.keys(ELEMENT_NAMES)
      .map((el) => [el, `--jmol-${el.toLowerCase()}`])),
  },
};

const UNNAMED = "--atom-other";
const KEY = "halflife-atom-colours";
const listeners = new Set();

function stored() {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY));
    return raw && typeof raw === "object" ? raw : {};
  } catch {
    return {}; // a browser with storage switched off still gets the default palette
  }
}

function write(next) {
  try {
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch { /* nothing is lost that matters: the choice just does not outlive the visit */ }
  for (const fn of listeners) fn();
}

export function paletteName() {
  const name = stored().palette;
  return name in PALETTES ? name : "halflife";
}

export function overrides() {
  const own = stored().overrides;
  return own && typeof own === "object" ? own : {};
}

export function setPalette(name) {
  if (name in PALETTES) write({ ...stored(), palette: name });
}

/** One element's own colour, or null to put it back to the palette's. */
export function setOverride(element, hex) {
  const next = { ...overrides() };
  if (hex) next[element] = hex;
  else delete next[element];
  write({ ...stored(), overrides: next });
}

export function clearOverrides() {
  write({ ...stored(), overrides: {} });
}

export function onColoursChange(fn) {
  listeners.add(fn);
}

/** The colour an atom is drawn in, as a hex string, from whichever of the three sources applies. */
export function colourFor(element) {
  const own = overrides()[element];
  if (own) return own;
  const token = PALETTES[paletteName()].tokens[element] ?? UNNAMED;
  const value = getComputedStyle(document.documentElement).getPropertyValue(token).trim();
  return value || getComputedStyle(document.documentElement).getPropertyValue(UNNAMED).trim();
}

/** Its name, or its symbol when we do not hold one. Never another element's name. */
export function elementName(element) {
  return ELEMENT_NAMES[element] ?? element;
}

/** Its name in the middle of a sentence, where a symbol has to stay a symbol.
 *
 *  elementName falls back to the symbol on purpose, so lowercasing whatever it returns turns
 *  lanthanum into "has no la in it". The case of a symbol is part of the symbol.
 */
export function elementWord(element) {
  return element in ELEMENT_NAMES ? ELEMENT_NAMES[element].toLowerCase() : element;
}

/** True when this element is only getting the unnamed tone, which the legend says out loud. */
export function isUnnamed(element) {
  return !(element in PALETTES[paletteName()].tokens) && !(element in overrides());
}
