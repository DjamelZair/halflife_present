// look up any molecule by name. PubChem finds it, the 3D shape comes from PubChem, then from my own prepared
// set (RDKit for the big ones PubChem has no 3D for, measured coordinates for the metal complexes),
// and only then from a calculation in this browser

// the one table of what an element is called. A second list of element names here is the exact bug
// that file exists to stop, which was two tables disagreeing about platinum
import { elementWord } from "./atom-colours.js";

const PUG = "https://pubchem.ncbi.nlm.nih.gov/rest/pug";
const AUTOCOMPLETE = "https://pubchem.ncbi.nlm.nih.gov/rest/autocomplete/compound";
const PROPERTIES = "Title,MolecularFormula,MolecularWeight,XLogP,TPSA,HBondDonorCount,HBondAcceptorCount,RotatableBondCount,ConformerCount3D";
const WORKER_LIMIT_MS = 120000;

export class LookupError extends Error {
  constructor(kind, message) {
    super(message);
    this.kind = kind; // "unknown" when PubChem has no such name, "offline" when PubChem could not be reached
  }
}

async function get(url, as = "json") {
  let response;
  try {
    response = await fetch(url);
  } catch (e) {
    throw new LookupError("offline", "PubChem could not be reached");
  }
  if (response.status === 404) return null;
  if (!response.ok) throw new LookupError("offline", `PubChem answered ${response.status}`);
  return as === "json" ? response.json() : response.text();
}

async function cidFor(name, parent) {
  const cids = await get(`${PUG}/compound/name/${name}/cids/JSON${parent ? "?cids_type=parent" : ""}`);
  return cids?.IdentifierList?.CID?.find((c) => c > 0) ?? null;
}

/** The elements in a molecular formula, as a set.
 *
 *  Two records are the same substance when they hold the same elements, and this is the only test
 *  that answers it, which was measured rather than assumed. The connectivity cannot: PubChem
 *  stores carboplatin's platinum as a free atom of degree 0, indistinguishable from sodium
 *  valproate's sodium, so "was the dropped atom bonded to anything" has nothing to read.
 */
export function elementsOf(formula) {
  return new Set([...(formula ?? "").matchAll(/([A-Z][a-z]?)/g)].map((m) => m[1]));
}

/** What folding to the parent compound would leave out, and whether any of it is a metal.
 *
 *  It compares element sets and not whole formulas on purpose, so it stays quiet about a
 *  protonation state: serdexmethylphenidate's parent is the same substance as a cation, one
 *  hydrogen and one charge different, and nothing was dropped there.
 */
export function foldCost(wholeFormula, parentFormula) {
  const parent = elementsOf(parentFormula);
  const dropped = [...elementsOf(wholeFormula)].filter((el) => !parent.has(el));
  return { dropped, metals: dropped.filter((el) => el !== "H" && !NON_METALS.has(el)) };
}

/**
 * PubChem's record for a typed name, and never a structure for a different substance.
 *
 * Two questions are asked here, together, where the app only ever asked one. **cids_type=parent
 * is defined as the largest organic covalent unit**, which is what folds a salt or a hydrate to
 * the molecule itself and what turns a brand name into a record, and both of those are wanted.
 * For a coordination compound it does something else entirely: it hands back **the ligand with
 * the metal taken out**. Carboplatin came back as 1,1-cyclobutanedicarboxylic acid, which has
 * three conformers of its own, so the screen drew a clean confident molecule with no platinum in
 * it; lithium carbonate and lanthanum carbonate both came back as carbonic acid, the same wrong
 * answer for two different drugs; and the fragment rule could never see any of it, because one
 * connected piece with a 3D record is exactly the case that is allowed.
 *
 * So the record for the name as typed is fetched as well, and the two are compared on their
 * element sets. **Where folding would drop a metal the fold is not taken at all**, because for
 * those drugs the metal is the part worth seeing, and where it drops anything else the fold
 * stands and the line under the field says what is missing. Either way nothing is dropped in
 * silence, which is the whole rule.
 *
 * It also stops the screen saying something false. Where there is no parent compound the answer
 * used to be "PubChem does not know cisplatin", and PubChem knows it perfectly well, at CID
 * 5702198. A name with no parent now draws its own record.
 *
 * Measured on all 381 drugs the Lab holds: 364 fold to themselves, 2 fold to the same element set,
 * 4 have no parent at all and 11 are not in PubChem under any spelling, so **not one of them loses
 * an element to the fold**. This costs the drug list nothing and only ever fires on a name typed
 * into the field, which is where the fault was.
 */
export async function findCompound(query, { knownDrug = null } = {}) {
  const name = encodeURIComponent(query.trim());
  const [whole, parent] = await Promise.all([cidFor(name, false), cidFor(name, true)]);
  if (!whole && !parent) throw new LookupError("unknown", `PubChem does not know ${query}`);
  const wanted = [...new Set([whole, parent].filter(Boolean))];
  const table = await get(`${PUG}/compound/cid/${wanted.join(",")}/property/${PROPERTIES}/JSON`);
  const rows = new Map((table?.PropertyTable?.Properties ?? []).map((p) => [p.CID, p]));
  if (!rows.size) throw new LookupError("unknown", `PubChem has no record for ${query}`);
  if (!whole || !parent || whole === parent) {
    const cid = rows.has(parent) ? parent : whole;
    return { cid, props: rows.get(cid), substance: null };
  }
  const cost = foldCost(rows.get(whole)?.MolecularFormula, rows.get(parent)?.MolecularFormula);
  // a metal fold is refused unless the parent is itself a drug, which is the one question that
  // separates a counter ion from the drug and the only one we can answer from what we hold
  // the gate hands back the name **we** hold the parent under, not a yes. When the fold is taken
  // the parent is the substance on screen, so the typed word is the wrong heading for it: sodium
  // valproate over a formula with no sodium in it is the app contradicting itself in two lines
  const rescued = cost.metals.length > 0 && knownDrug
    ? await knownDrug(rows.get(parent)?.Title ?? "")
    : false;
  const cid = cost.metals.length && !rescued ? whole : parent;
  return {
    cid,
    props: rows.get(cid),
    // only where the parent is what is drawn, because that is the only case where it is the subject
    ourName: cid === parent && typeof rescued === "string" ? rescued : "",
    substance: cost.dropped.length
      ? { ...cost, kept: cid === whole, parentTitle: rows.get(parent)?.Title ?? "" }
      : null,
  };
}

export async function suggestions(text) {
  if (text.trim().length < 3) return [];
  const data = await get(`${AUTOCOMPLETE}/${encodeURIComponent(text.trim())}/json?limit=8`).catch(() => null);
  const seen = new Set();
  return (data?.dictionary_terms?.compound ?? []).map((t) => t.toLowerCase()).filter((t) => !seen.has(t) && seen.add(t));
}

/**
 * The name the app puts on screen, which is **ours and never PubChem's title**.
 *
 * The title is what the record is filed under, and that is a different job from what this app
 * calls a drug. Adopting it printed **Kaletra** as our own heading for lopinavir and ritonavir,
 * **Chembl461101** for eltrombopag, **Dextroamphetamine** where the app says dexamfetamine, and
 * six raw IUPAC strings, glimepiride's running to 97 characters. Measured on the 381 drugs the
 * Lab holds: 370 are in PubChem and **23 come back under a title that is not the INN**, none of
 * them a mere capitalisation. The oldest rule in this project is always the INN and never a
 * brand, and this was breaking it on the Molecule screen's largest piece of text.
 *
 * So the title is used for **matching** and never for display, and four sources answer in order.
 * `names` is our own US to INN table, which is the one place we hold an explicit mapping and so
 * goes first. `held` is every drug the app holds a row for, the FDA tables plus the body side,
 * 381 of them, keyed lowercase to our own spelling: it catches 21 of the 23 and it keeps working
 * as both tables grow, which 62 more hand written entries would not.
 *
 * **And where we hold the drug under no name at all, the answer is the word that was typed.**
 * Not the title, because calling it ours would be the claim we have nothing behind, and
 * `renameNote` says PubChem matched it and names what to. The one exception is a title that is
 * the same word in a different case, which is not a renaming and never was.
 */
export function nameWeHold(typed, title, names = {}, held = null) {
  const key = (n) => n.trim().toLowerCase();
  const ours = (n) => (n && held ? held.get(key(n)) ?? null : null);
  // our own table first, from either end, because it is the only sourced mapping we have
  return names[key(title)] ?? (typed ? names[key(typed)] : null) ?? ours(typed) ?? ours(title);
}

export function displayName(title, names = {}, { typed = "", held = null } = {}) {
  const key = (n) => n.trim().toLowerCase();
  const ours = nameWeHold(typed, title, names, held);
  if (ours) return ours;
  if (typed && key(typed) !== key(title)) return typed.trim();
  const plain = title.charAt(0).toUpperCase() + title.slice(1).toLowerCase();
  return title === plain ? title.toLowerCase() : title; // keeps names like L-DOPA as they are
}

/**
 * What to say when the name on screen is not the name that was typed, and "" when it is.
 *
 * A field that quietly rewrites itself is the oseltamivir bug wearing a friendly face, so the
 * screen says what it did. Only when the name really changed: "Showing paracetamol, the name you
 * typed" is noise, and the comparison ignores case because displayName lowercases a plainly
 * capitalised title and that is not a renaming.
 *
 * Where the reason is ours it is given, and where it is not it is not invented. **PubChem is
 * asked for the parent compound, so a salt is folded to its parent before we see anything**: we
 * never learn that a fold happened, only that the record came back under another name. A salt
 * folding and a brand name resolving are the same event from here, and guessing which would be
 * a claim of ours with nothing under it. So that case names both ends and says who did it.
 *
 * It answers with two things, because they are two kinds of thing. `text` is our own prose about
 * what happened, and `quoted` is a string of PubChem's that the screen is repeating. Carboplatin
 * is why they came apart: its title is "Platinum(II),1-cyclobutanedicarboxylato)diammine-, cis-",
 * a 53 character CAS style string with an unbalanced bracket in it, and quoting it inline pushed
 * one sentence to five lines of which four were a machine's filing name. An explanation never
 * outranks the thing it explains, and a quoted source string is an explanation, so it goes in
 * the fold and the sentence says in one line that there is one.
 */
export function renameNote({ typed = "", searched = "", title = "", shown = "",
                             substance = null, ours = true }) {
  const matched = matchedNote({ typed, title, shown, ours });
  const renamed = nameChanged({ typed, searched, title, shown }) || matched;
  return {
    text: [renamed, substanceNote(substance, typed)].filter(Boolean).join(" "),
    // only the branch that is about PubChem's filing name has one to show
    quoted: matched ? title : "",
  };
}

/** The heading is the typed word and nothing of ours is under it, so PubChem's match is named.
 *
 *  Only here. Where the name comes from our own table the heading is sourced and PubChem's
 *  filing name is trivia, and printing it would put a brand on screen for 21 of the 23 drugs
 *  whose title is not the INN. Where it comes from the typed string there is nothing under it
 *  at all, so the record it was matched to is the one thing worth saying. PubChem's title is a
 *  quote with its source named, which is why a brand may appear in it, and it is the string the
 *  caller puts in the fold rather than in the sentence.
 */
function matchedNote({ typed = "", title = "", shown = "", ours = true }) {
  const same = (a, b) => a.trim().toLowerCase() === b.trim().toLowerCase();
  if (ours || !typed || !title || same(typed, title) || !same(typed, shown)) return "";
  return `${shown} is the word you typed, and PubChem files its record under another name.`;
}

function nameChanged({ typed = "", searched = "", title = "", shown = "" }) {
  const same = (a, b) => a.trim().toLowerCase() === b.trim().toLowerCase();
  if (!shown || same(typed, shown)) return "";
  // a title that is only capitalised is PubChem's house style rather than a spelling, and the
  // sentence reads as a proper noun if it is left alone mid sentence
  const plain = title === title.charAt(0).toUpperCase() + title.slice(1).toLowerCase()
    ? title.toLowerCase() : title;
  // the substitution we made ourselves, and the only one we can give a reason for
  if (searched && !same(typed, searched)) return `Showing ${shown}, the EU spelling of ${typed}.`;
  // our own names table: PubChem's record is under a US name and the app only ever says the INN
  if (!same(title, shown)) {
    return same(typed, title)
      ? `Showing ${shown}, the European name for ${plain}.`
      : `Showing ${shown}, the European name for ${plain}, which is the record PubChem `
        + `returned for ${typed}.`;
  }
  return `Showing ${shown}, which is the record PubChem returned for ${typed}.`;
}

function listed(elements) {
  const names = elements.map(elementWord);
  if (names.length < 2) return names[0] ?? "";
  return `${names.slice(0, -1).join(", ")} or ${names[names.length - 1]}`;
}

/**
 * What the screen says when the two records PubChem holds for a name are not the same substance.
 *
 * This is the one thing a single request for the parent could never tell us, and the reason the
 * note above says a fold and a brand name are the same event from here. Asking for both records
 * is new information and it is checkable: these are the elements in one formula and not the other,
 * so the sentence names them and still never guesses why they differ.
 */
function substanceNote(substance, typed) {
  if (!substance?.dropped?.length) return "";
  const missing = listed(substance.dropped);
  // the parent is what is on screen here, so the sentence has to say whose parent it is, which is
  // the name that was typed and not the one it was folded to
  // the parent is what is drawn here, so it is named either way: the heading may be the word that
  // was typed, and then nothing else on screen says which substance the picture is of
  if (!substance.kept) {
    const is = substance.parentTitle ? `is ${substance.parentTitle}, which` : "";
    return `PubChem's parent compound for ${typed} ${is} has no ${missing} in it.`.replace("  ", " ");
  }
  const parent = substance.parentTitle ? ` is ${substance.parentTitle} and` : "";
  return `PubChem's parent compound for ${typed}${parent} has no ${missing} in it, `
    + "so the whole record is drawn instead.";
}

// everything else with an atomic number above hydrogen is a metal or metalloid. A set of the
// non-metals is a rule; a list of the metals we happen to have met is a list of special cases.
// The same set is in halflife/molecules/structure.py, because the same rule has to hold whether
// the molecule came from the nightly job or from a search typed into the field
const NON_METALS = new Set(["H", "He", "B", "C", "N", "O", "F", "Ne", "Si", "P", "S", "Cl", "Ar",
                            "Ge", "As", "Se", "Br", "Kr", "Sb", "Te", "I", "Xe", "At", "Rn"]);

/** How many separate heavy pieces the source's own bond list leaves this molecule in. */
export function heavyPieces({ atoms, bonds }) {
  const parent = atoms.map((_, i) => i);
  const top = (i) => (parent[i] === i ? i : (parent[i] = top(parent[i])));
  for (const [i, j] of bonds) parent[top(i)] = top(j);
  const roots = new Set();
  atoms.forEach((a, i) => { if (a[0] !== "H") roots.add(top(i)); });
  return roots.size;
}

/** The molfile as it stands, before any piece of it is dropped, which is what the fragment rule
 *  has to see: largestPiece is the thing that threw cisplatin's two ammines away. */
export function parseMolfile(text, name, coords) {
  const lines = text.split(/\r?\n/);
  const counts = lines[3] ?? "";
  if (counts.includes("V3000")) throw new Error("V3000 molfiles are not read here");
  const atomCount = parseInt(counts.slice(0, 3), 10);
  const bondCount = parseInt(counts.slice(3, 6), 10);
  if (!(atomCount > 0)) throw new Error("No atoms in this molfile");
  const atoms = [];
  for (let i = 0; i < atomCount; i++) {
    const line = lines[4 + i];
    atoms.push([line.slice(31, 34).trim(), parseFloat(line.slice(0, 10)), parseFloat(line.slice(10, 20)), parseFloat(line.slice(20, 30))]);
  }
  const bonds = [];
  for (let i = 0; i < bondCount; i++) {
    const line = lines[4 + atomCount + i];
    const order = parseInt(line.slice(6, 9), 10);
    bonds.push([parseInt(line.slice(0, 3), 10) - 1, parseInt(line.slice(3, 6), 10) - 1, order >= 1 && order <= 3 ? order : 1]);
  }
  return { name, coords, atoms, bonds };
}

// the same shape as data/molecule.json, so the scene and the legend need nothing new
export function moleculeFromMolfile(text, name, coords) {
  return largestPiece(parseMolfile(text, name, coords));
}

/** The flat structure, when the source's own bonds leave this molecule in more than one piece.
 *
 *  Null when they do not, which is the ordinary case: measured on 28 December 2026, all 381
 *  drugs the Lab holds come back from PubChem in one piece, because the lookup asks for the
 *  parent compound and a salt is folded before we ever see it. So this rule costs nothing and
 *  only ever fires where we would otherwise have invented a shape. */
export function flatIfInPieces(mol) {
  const pieces = heavyPieces(mol);
  if (pieces < 2) return null;
  const metals = [...new Set(mol.atoms.map(([el]) => el))]
    .filter((el) => el !== "H" && !NON_METALS.has(el)).sort();
  return { ...mol, coords: "PubChem 2D", flat: true, pieces, metals };
}

// only the biggest connected piece stays: a counter ion or a water would float next to the molecule otherwise
export function largestPiece(mol) {
  const parent = mol.atoms.map((_, i) => i);
  const top = (i) => (parent[i] === i ? i : (parent[i] = top(parent[i])));
  for (const [i, j] of mol.bonds) parent[top(i)] = top(j);
  const heavy = new Map();
  mol.atoms.forEach((a, i) => { if (a[0] !== "H") heavy.set(top(i), (heavy.get(top(i)) ?? 0) + 1); });
  const keepRoot = [...heavy.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] ?? top(0);
  const index = new Map();
  mol.atoms.forEach((_, i) => { if (top(i) === keepRoot) index.set(i, index.size); });
  const atoms = [...index.keys()].map((i) => mol.atoms[i]);
  const heavyAtoms = atoms.filter((a) => a[0] !== "H");
  const centre = [1, 2, 3].map((k) => heavyAtoms.reduce((sum, a) => sum + a[k], 0) / (heavyAtoms.length || 1));
  return {
    name: mol.name,
    coords: mol.coords,
    atoms: atoms.map(([element, x, y, z]) => [element, ...[x, y, z].map((v, k) => Math.round((v - centre[k]) * 1000) / 1000)]),
    bonds: mol.bonds.filter(([i, j]) => index.has(i) && index.has(j)).map(([i, j, order]) => [index.get(i), index.get(j), order]),
  };
}

let prepared = null;
async function preparedSet() {
  prepared ??= fetch("structures/index.json").then((r) => (r.ok ? r.json() : [])).catch(() => []);
  return new Set(await prepared);
}

function calculate(molfile, onSlow) {
  return new Promise((resolve, reject) => {
    const worker = new Worker(new URL("./conformer-worker.js", import.meta.url), { type: "module" });
    const slow = setTimeout(onSlow, 1500);
    const limit = setTimeout(() => { worker.terminate(); reject(new Error("took too long")); }, WORKER_LIMIT_MS);
    const done = () => { clearTimeout(slow); clearTimeout(limit); worker.terminate(); };
    worker.onmessage = ({ data }) => { done(); if (data.molfile) resolve(data.molfile); else reject(new Error(data.error)); };
    worker.onerror = (e) => { done(); reject(new Error(e.message)); };
    worker.postMessage({ molfile, resources: new URL("../vendor/openchemlib/resources.json", import.meta.url).href });
  });
}

// the 3D shape, or null when there is none. onSlow tells the page a calculation has started that can take a while
// has3d comes from PubChem's own count, so there is no request for a 3D record that is not there
export async function structureFor(cid, name, { has3d = true, onSlow = () => {} } = {}) {
  const sdf3d = has3d ? await get(`${PUG}/compound/cid/${cid}/record/SDF?record_type=3d`, "text") : null;
  if (sdf3d) return moleculeFromMolfile(sdf3d, name, "PubChem 3D");
  if ((await preparedSet()).has(cid)) {
    const ready = await fetch(`structures/${cid}.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    if (ready) return { ...ready, name };
  }
  const sdf2d = await get(`${PUG}/compound/cid/${cid}/record/SDF?record_type=2d`, "text");
  if (!sdf2d) return null;
  // before anything is calculated and before any piece is dropped: a molecule the source's own
  // bonds do not hold together gets no conformer of ours, because there is nothing to compute it
  // from and a drawing is a claim the same way a sentence is
  const flat = flatIfInPieces(parseMolfile(sdf2d, name, "PubChem 2D"));
  if (flat) return flat;
  try {
    return moleculeFromMolfile(await calculate(sdf2d, onSlow), name, "OpenChemLib conformer");
  } catch (e) {
    console.warn(`No 3D shape for ${name}:`, e.message);
    return null;
  }
}

export function pubchemUrl(cid) {
  return `https://pubchem.ncbi.nlm.nih.gov/compound/${cid}`;
}

// PubChem's numbers in the same rows the Molecule screen already has
export function moleculeCard(cid, props, name) {
  const mol = { name, Formula: props.MolecularFormula, url: pubchemUrl(cid), source: "PubChem", lookup: true };
  const put = (key, value, round) => { if (value !== undefined && value !== null && value !== "") mol[key] = round ? Math.round(Number(value) * 100) / 100 : value; };
  put("Molecular weight", props.MolecularWeight, true);
  put("logP", props.XLogP, true);
  put("TPSA", props.TPSA, true);
  put("H bond donors", props.HBondDonorCount);
  put("H bond acceptors", props.HBondAcceptorCount);
  put("Rotatable bonds", props.RotatableBondCount);
  return mol;
}
