// the shell: loads the data, switches views, keeps the theme. the screens do the rest

import { renderToday, renderTodayError } from "./today.js";
import { renderMoleculeScreen, showHydrogensInLegend } from "./molecule-screen.js";
import { labUnavailable, openFromHash, setupLab } from "./lab.js";
import { setStoryActive, setStoryTheme, setupStory } from "./lab-story.js";
import { euMatch, euMatchFolded, foldSalts, loadEu } from "./eu.js";
import { renderGroups } from "./groups.js";
import { displayName, findCompound, moleculeCard, nameWeHold, renameNote, structureFor,
         suggestions } from "./lookup.js";
import { flatReason, flatSvg } from "./flat-structure.js";
import { onColoursChange } from "./atom-colours.js";
import { repaintOrgans } from "./organ-card.js";

// groups is a view and not a tab: see the comment on the way in, in the Lab
const VIEWS = ["today", "molecule", "lab", "groups"];
const THEME_KEY = "halflife-theme";
let labReady = false;
const root = document.documentElement;
let scene = null;
let brief = null;
let structure = null; // today's 3D structure
let cyp = null;
let model = null;
let pdTable = null; // the body side, so the Molecule screen knows the Lab's other list too
let dataReady = false;
let wanted; // the structure the scene should show, also before the scene exists
let shown; // the structure the scene shows now
let found = null; // the molecule looked up last: its query, card and structure
let lookupId = 0;
let pauseReady = false;
let flatNow = false; // the 3D scene stands down while a molecule is drawn flat

const currentTheme = () => (root.dataset.theme === "light" ? "light" : "dark");

// the colour of the phone's own status bar when the app is launched from the home screen.
// it reads the live --page token rather than carrying a copy, so it can never drift from the
// theme, and the manifest's theme_color only has to cover the moment before any of this runs
function paintStatusBar() {
  let tag = document.querySelector('meta[name="theme-color"]');
  if (!tag) {
    tag = document.createElement("meta");
    tag.name = "theme-color";
    document.head.appendChild(tag);
  }
  tag.setAttribute("content", getComputedStyle(root).getPropertyValue("--page").trim());
}

function paintTheme() {
  const theme = currentTheme();
  const next = theme === "dark" ? "light" : "dark";
  document.getElementById("theme").setAttribute("aria-label", `Switch to ${next} mode`);
  paintStatusBar();
  scene?.setTheme(theme);
  setStoryTheme(theme);
  // every organ card on the page, however many body findings the pair has. a card that misses this
  // is a card painted for the other theme, and in light that means a signal pushing the wrong way
  repaintOrgans();
}

function toggleTheme() {
  const next = currentTheme() === "dark" ? "light" : "dark";
  root.dataset.theme = next;
  try {
    localStorage.setItem(THEME_KEY, next);
  } catch (e) { /* private window, the choice just lasts until the page closes */ }
  paintTheme();
}

function showView() {
  // the lab link carries the pair after a question mark, so only the first part is the view
  const name = location.hash.slice(1).split("?")[0];
  const view = VIEWS.includes(name) ? name : "today";
  for (const v of VIEWS) document.getElementById(`view-${v}`).hidden = v !== view;
  document.querySelector(".topbar .date-pill").style.visibility = view === "today" ? "" : "hidden";
  document.querySelectorAll("[data-tab]").forEach((tab) => {
    if (tab.dataset.tab === view) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  });
  placeCanvas(view);
  if (view === "lab" && labReady) {
    openFromHash(brief?.pair);
  }
  setStoryActive(view === "lab");
  if (view === "groups") {
    renderGroups(pdTable, new URLSearchParams(location.hash.split("?")[1] ?? "").get("e"));
  }
  if (dataReady) showLookup(view === "molecule" ? new URLSearchParams(location.hash.split("?")[1] ?? "").get("q") : null, view);
  window.scrollTo(0, 0);
}

// one canvas and one 3D scene for both screens, a phone should not run two of them
function placeCanvas(view) {
  const canvas = document.getElementById("scene");
  const flat = document.getElementById("flat-stage");
  const home = view === "molecule" ? document.getElementById("molecule-stage") : document.querySelector(".hero");
  if (canvas.parentElement !== home) home.prepend(canvas);
  if (flat.parentElement !== home) home.prepend(flat);
  canvas.tabIndex = view === "molecule" ? 0 : -1;
  scene?.setMode(view === "molecule" ? "full" : "hero");
  // a hidden canvas that keeps rendering is a phone battery spent on nothing
  scene?.setActive(view !== "lab" && !flatNow);
}

/** Either the 3D scene or the flat drawing is on screen, never both and never neither.
 *
 *  A molecule the source's own bonds leave in pieces has no 3D shape we are allowed to build,
 *  so the canvas stands down and PubChem's own flat drawing takes its place with the reason
 *  beside it. The reason is worth a pharmacist's time rather than an apology: it says what
 *  PubChem does and does not record about a metal. */
// a colour choice has to reach the scene, the flat drawing and the legend together, or the
// three disagree again by a different route
onColoursChange(() => {
  scene?.refreshColours();
  if (wanted) showStructure(wanted);
  showHydrogensInLegend(wanted, scene?.hydrogens ?? false);
});

function showStructure(next) {
  flatNow = Boolean(next?.flat);
  const canvas = document.getElementById("scene");
  const stage = document.getElementById("flat-stage");
  const isFlat = flatNow;
  canvas.hidden = isFlat;
  stage.hidden = !isFlat;
  document.getElementById("pause").hidden = isFlat || !pauseReady;
  document.getElementById("pause-full").hidden = isFlat || !pauseReady;
  const why = isFlat ? flatReason(next) : "";
  for (const id of ["flat-why-today", "flat-why-molecule"]) {
    const slot = document.getElementById(id);
    slot.textContent = why;
    slot.hidden = !isFlat;
  }
  stage.replaceChildren(...(isFlat ? [flatSvg(next)] : []));
  scene?.setActive(!isFlat && location.hash.slice(1).split("?")[0] !== "lab");
}

async function getJson(name) {
  const response = await fetch(`data/${name}.json`, { cache: "no-cache" });
  if (!response.ok) throw new Error(`${name}.json: ${response.status}`);
  return response.json();
}

// anything moving for more than five seconds needs a way to stop it (WCAG 2.2.2)
function showPause() {
  const buttons = [document.getElementById("pause"), document.getElementById("pause-full")];
  const paint = () => buttons.forEach((button) => {
    button.toggleAttribute("data-paused", scene.paused);
    button.setAttribute("aria-label", scene.paused ? "Start rotation" : "Pause rotation");
  });
  buttons.forEach((button) => {
    button.addEventListener("click", () => {
      scene.setPaused(!scene.paused);
      paint();
    });
    button.hidden = false;
  });
  paint();
}

function paintHydrogens(show) {
  const button = document.getElementById("hydrogens");
  button.hidden = !shown?.atoms.some((a) => a[0] === "H");
  button.setAttribute("aria-pressed", show);
  button.textContent = show ? "Hide hydrogens" : "Show hydrogens";
}

function setupHydrogens() {
  const button = document.getElementById("hydrogens");
  paintHydrogens(false);
  button.addEventListener("click", () => {
    const show = button.getAttribute("aria-pressed") !== "true";
    paintHydrogens(show);
    scene?.setHydrogens(show);
    showHydrogensInLegend(shown, show);
  });
}

// one scene for Today and the Molecule screen, so a looked up molecule only stays while the Molecule screen is open
function putInScene(next) {
  wanted = next;
  showStructure(next);
  if (next?.flat) return; // nothing goes into the scene, there is no shape to put in it
  if (!scene || !next || next === shown) return;
  shown = next;
  scene.hydrogens = false; // every new molecule starts without them, like the legend
  scene.setMolecule(next);
  paintHydrogens(false);
  if (!pauseReady) {
    pauseReady = true;
    showPause();
  }
}

/** The line under the field, and the fold that holds anything in it we are quoting.
 *
 *  One function sets both, so a quoted string can never outlive the sentence that introduced it:
 *  every other caller passes no second argument and therefore closes the fold, which is what an
 *  error after a successful lookup needs.
 */
function lookupStatus(text, quoted = "") {
  const status = document.getElementById("lookup-status");
  status.textContent = text ?? "";
  status.hidden = !text;
  const filed = document.getElementById("lookup-filed");
  document.getElementById("lookup-filed-name").textContent = quoted;
  filed.hidden = !quoted;
  filed.open = false;
}

function showToday() {
  renderMoleculeScreen(brief?.molecule ?? null, structure, cyp, model?.names, pdTable);
  putInScene(structure);
}

function showFound() {
  renderMoleculeScreen(found.mol, found.structure, cyp, model?.names, pdTable);
  if (found.structure) putInScene(found.structure);
  document.getElementById("lookup-back").hidden = false;
  document.getElementById("lookup-name").value = found.mol.name;
  // one place decides what the line under the field says once a molecule is up, so a note about
  // the search survives a cache hit and a return from Today the same way the molecule does
  lookupStatus(found.note?.text ?? null, found.note?.quoted ?? "");
}

/** Every drug the app holds a name for, lowercase to our own spelling.
 *
 *  The FDA tables and the body side, which is the Lab's own list and 381 names. Built on demand
 *  rather than kept, because both tables arrive asynchronously and a lookup can be the first
 *  thing a visit does. Deliberately not the EU table: that one is fetched only when a name
 *  cannot be placed, so reading it here would put a request on every ordinary visit.
 */
function heldNames() {
  const all = [...(cyp?.rows ?? []), ...(cyp?.transporters ?? [])].map((r) => r.drug)
    .concat(pdTable?.known ?? []);
  return new Map(all.map((d) => [d.toLowerCase(), d]));
}

/**
 * Is PubChem's parent compound itself a drug, rather than what is left when a counter ion is
 * taken off something else?
 *
 * **This is the question that separates lithium from sodium**, and nothing in a formula answers
 * it: lithium at +1 is the drug and sodium at +1 is the spectator, and the hydrogen count that
 * replaces either is just its charge. So the app stopped asking about the atom and asks about
 * the parent instead, which it can answer from what it already holds.
 *
 * Three lists, cheapest first: our own tables, then the US to INN map, then the EU moieties.
 * **The EU table is fetched only on this path**, which a name typed into the field reaches only
 * when folding would drop a metal, so an ordinary visit still never pays for it.
 *
 * Measured over 28 real salt names: 9 of the 17 that drew flat now fold, every hydrochloride is
 * unchanged, and the ones that stay flat are the ones where the metal is the drug (lithium
 * carbonate, sodium bicarbonate, lanthanum carbonate, ferrous fumarate) or where there is no
 * single molecule anyway. The two that failed, levothyroxine sodium and calcium folinate, failed
 * because PubChem files the parent as Thyroxine and Leucovorin, and both are now in `names.py`,
 * which is what that file is for: other names for drugs we hold.
 */
async function parentIsADrug(title) {
  if (!title) return "";
  const held = heldNames();
  // it answers with the name, not with a yes, because the caller needs both: whether to fold and
  // what to call the thing it folded to. A heading is a name of ours, and this is where we find it
  const ours = (n) => (n ? held.get(n.toLowerCase()) ?? model?.names?.[n.toLowerCase()] ?? "" : "");
  const direct = ours(title) || ours(foldSalts(title));
  if (direct) return direct;
  await loadEu();
  return euMatchFolded(title) ?? "";
}

// one PubChem lookup with its own progress line. Returns null if a newer search started while
// this one was in the air, and throws the way findCompound does.
async function fetchMolecule(query, id) {
  lookupStatus(`Looking up ${query}\u2026`);
  const { cid, props, substance, ourName } = await findCompound(query, { knownDrug: parentIsADrug });
  if (id !== lookupId) return null;
  const held = heldNames();
  const ours = Boolean(ourName) || Boolean(nameWeHold(query, props.Title, model?.names, held));
  // a folded parent is named by the gate that let it through, and the typed word named the salt
  const name = ourName || displayName(props.Title, model?.names, { typed: query, held });
  lookupStatus(`Finding a 3D shape for ${name}\u2026`);
  const shape = await structureFor(cid, name, {
    has3d: props.ConformerCount3D !== 0,
    onSlow: () => { if (id === lookupId) lookupStatus(`Calculating a 3D shape for ${name}. A big molecule can take a minute.`); },
  });
  if (id !== lookupId) return null;
  return { mol: moleculeCard(cid, props, name), structure: shape, title: props.Title,
           substance, ours };
}

async function showLookup(query, view) {
  if (view !== "molecule") {
    putInScene(structure); // Today always shows the molecule of the day
    return;
  }
  if (!query) {
    lookupId++;
    lookupStatus(null);
    document.getElementById("lookup-back").hidden = true;
    if (found) document.getElementById("lookup-name").value = "";
    found = null;
    showToday();
    return;
  }
  if (found?.query === query) {
    showFound();
    return;
  }
  const id = ++lookupId;
  try {
    const got = await fetchMolecule(query, id);
    if (!got) return;
    found = { query, ...got,
              note: renameNote({ typed: query, title: got.title, shown: got.mol.name,
                                 substance: got.substance, ours: got.ours }) };
    showFound();
  } catch (e) {
    if (id !== lookupId) return;
    console.warn("Lookup failed:", e);
    if (e.kind !== "unknown") {
      lookupStatus("PubChem could not be reached. Check the connection and try again.");
      return;
    }
    lookupStatus(`PubChem does not know "${query}". Try the generic name.`);
    // the same moment as the Lab's unresolved field: a drug we have simply never heard of. Here
    // the fold can do better than assert coverage, because it knows the spelling EMA uses
    await loadEu();
    if (id !== lookupId) return;
    const eu = euMatch(query);
    if (!eu) return;
    if (eu.toLowerCase() === query.trim().toLowerCase()) {
      lookupStatus(`"${query}" is authorised in the EU, but PubChem does not know that name.`);
      return;
    }
    // we know the word, so we look it up rather than asking him to type it. One extra call, on a
    // path that has already failed, and never a silent swap: the note says which name is on
    // screen and whose spelling it is, because a name changing under a search with no reason
    // given is the same bug as a salt quietly becoming its parent.
    try {
      const got = await fetchMolecule(eu, id);
      if (!got) return;
      found = { query, ...got,
                note: renameNote({ typed: query, searched: eu, title: got.title,
                                   shown: got.mol.name, substance: got.substance,
                                   ours: got.ours }) };
      showFound();
    } catch (again) {
      if (id !== lookupId) return;
      console.warn("EU spelling lookup failed:", again);
      lookupStatus(again.kind !== "unknown"
        ? "PubChem could not be reached. Check the connection and try again."
        : `"${query}" is authorised in the EU, spelled ${eu}, and PubChem does not know either `
          + "spelling.");
    }
  }
}

function setupLookup() {
  const input = document.getElementById("lookup-name");
  document.getElementById("lookup").addEventListener("submit", (e) => {
    e.preventDefault();
    const query = input.value.trim();
    if (!query) return;
    input.blur(); // the phone keyboard goes away, so the molecule can be seen
    const hash = `#molecule?q=${encodeURIComponent(query)}`;
    if (location.hash === hash) showView();
    else location.hash = hash;
  });
  document.getElementById("lookup-back").addEventListener("click", () => { location.hash = "molecule"; });
  // PubChem's own suggestions, a moment after typing stops
  let timer;
  input.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const list = await suggestions(input.value);
      document.getElementById("lookup-list").replaceChildren(...list.map((value) => Object.assign(document.createElement("option"), { value })));
    }, 250);
  });
}

async function startScene() {
  // the page must work without 3D too, so a failing scene only costs the molecule
  try {
    const { MoleculeScene } = await import("./scene/molecule.js");
    scene = new MoleculeScene(document.getElementById("scene"), { theme: currentTheme() });
    const view = location.hash.slice(1).split("?")[0];
    placeCanvas(VIEWS.includes(view) ? view : "today");
    setupHydrogens();
    putInScene(wanted);
  } catch (e) {
    console.warn("No 3D scene on this device:", e);
  }
}

async function load() {
  try {
    let molecule;
    [brief, molecule, cyp, model, pdTable] = await Promise.all([
      getJson("brief"),
      getJson("molecule").catch(() => null), // some days have no 3D structure
      getJson("cyp").catch(() => null),
      getJson("model").catch(() => null),
      getJson("pd").catch(() => null), // the pharmacodynamic side, the Lab copes without it
    ]);
    structure = molecule;
    wanted ??= molecule;
    renderToday(brief, molecule, cyp);
    // the Lab's way back to the molecule of the day, named so it is worth tapping
    const back = document.getElementById("lab-to-today");
    const today = brief?.molecule?.name;
    back.hidden = !today;
    if (today) back.textContent = `Back to today's molecule, ${today}`;
    renderMoleculeScreen(brief.molecule, molecule, cyp, model?.names, pdTable);
    if (cyp && model) {
      setupLab(cyp, model, pdTable);
      setupStory(cyp, model, brief);
      labReady = true;
      if (location.hash.startsWith("#lab")) {
        openFromHash(brief.pair);
      }
    } else {
      labUnavailable();
    }
    dataReady = true;
    const [view, rest] = location.hash.slice(1).split("?");
    // somebody can land on a group page from a link before any of this arrived, and showView
    // already drew the placeholder. Draw it again now that there is something to draw
    if (view === "groups") renderGroups(pdTable, new URLSearchParams(rest ?? "").get("e"));
    showLookup(view === "molecule" ? new URLSearchParams(rest ?? "").get("q") : null, view === "molecule" ? view : "today");
    startScene();
  } catch (e) {
    console.warn("Could not load the brief:", e);
    renderTodayError();
    renderMoleculeScreen(null, null, null);
    labUnavailable();
    startScene(null);
  }
  document.body.classList.add("ready");
}

setupLookup();
document.getElementById("theme").addEventListener("click", toggleTheme);
document.getElementById("retry").addEventListener("click", () => location.reload());
window.addEventListener("hashchange", showView);

paintTheme();
showView();
load();
