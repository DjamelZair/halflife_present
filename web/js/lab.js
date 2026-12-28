// the Lab screen: two drugs, what the FDA table says about them, and the ICH M12 sliders.
// this file owns the two fields, so there is one place that decides whether there is a conclusion at all

import { aucRatio, category, checkPair, checkTransporters, concentrationCurve, illustrativeInputs, sentence, transporterSentence } from "./m12.js";
import { drawCurveChart, drawFmChart } from "./charts.js";
import { createPicker, fitField } from "./picker.js";
import { euMatch, euNames, loadEu } from "./eu.js";
import { resolveMessage, resolveName } from "./resolve.js";
import { showNoFinding } from "./never-meet.js";
import { clearStory, examplesBesides, openStory } from "./lab-story.js";
import { clearPd, showPd } from "./lab-pd.js";

const byId = (id) => document.getElementById(id);
const capitalise = (s) => s.charAt(0).toUpperCase() + s.slice(1);

// the I/Ki sliders run on a square scale, the small values matter most and the top is 100
const toIki = (position) => (position * position) / 100;
const fromIki = (value) => Math.sqrt(value * 100);

const SLIDERS = {
  fm: { format: (v) => v.toFixed(2), read: (v) => v, write: (v) => v },
  ikiLiver: { format: (v) => v.toFixed(v < 10 ? 1 : 0), read: toIki, write: fromIki },
  fg: { format: (v) => v.toFixed(2), read: (v) => v, write: (v) => v },
  ikiGut: { format: (v) => v.toFixed(v < 10 ? 1 : 0), read: toIki, write: fromIki },
  induction: { format: (v) => v.toFixed(1), read: (v) => v, write: (v) => v },
};

let cyp = null;
let model = null;
let pdData = null;
let pdOnly = new Set();
let noClaim = new Set();  // a target we cover, acted on in a direction we claim nothing for
let names = {};
let drugs = [];
let known = new Set();

export function labDrugs() {
  return drugs;
}

/** What the two fields currently mean. Nothing downstream resolves a name of its own. */
export function readPair() {
  return {
    a: resolveName(byId("lab-a").value, drugs, names),
    b: resolveName(byId("lab-b").value, drugs, names),
  };
}

function values() {
  const out = {};
  for (const [id, s] of Object.entries(SLIDERS)) out[id] = s.read(Number(byId(`slider-${id}`).value));
  return out;
}

function setSlider(id, value) {
  byId(`slider-${id}`).value = SLIDERS[id].write(value);
}

function refreshModel() {
  const v = values();
  for (const [id, s] of Object.entries(SLIDERS)) byId(`value-${id}`).textContent = s.format(v[id]);
  const inputs = { iOverKiLiver: v.ikiLiver, fg: v.fg, iOverKiGut: v.ikiGut, inductionFold: v.induction };
  const ratioAt = (fm) => aucRatio({ fm, ...inputs });
  const ratio = ratioAt(v.fm);
  byId("lab-ratio").textContent = ratio.toFixed(2);
  byId("lab-category").textContent = capitalise(category(ratio, model.thresholds));
  drawFmChart(byId("chart-fm"), { ratioAt, fm: v.fm, ratio });
  drawCurveChart(byId("chart-curve"), concentrationCurve(ratio));
}

function resetSliders(findings) {
  const best = illustrativeInputs(findings, model.defaults);
  setSlider("fm", best.fm);
  setSlider("ikiLiver", best.iOverKi);
  setSlider("fg", 1);
  setSlider("ikiGut", 0);
  setSlider("induction", best.inductionFold);
  refreshModel();
}

function rolesOf(name) {
  return [
    ...cyp.rows.filter((r) => r.drug === name).map((r) => ({ text: `${capitalise(r.role)}, ${r.enzyme}`, weak: r.role.startsWith("weak") })),
    ...cyp.transporters.filter((r) => r.drug === name).map((r) => ({ text: `${capitalise(r.role)}, ${r.transporter}`, weak: false })),
  ];
}

function roleChips(name, target) {
  const rows = [
    ...(cyp.atc?.[name] ?? []).map((code) => ({ text: `ATC ${code}`, weak: false })),
    ...rolesOf(name),
  ];
  target.replaceChildren(...rows.map(({ text, weak }) => {
    const li = document.createElement("li");
    li.textContent = text;
    if (weak) li.className = "weak";
    return li;
  }));
}

/** Nothing downstream of the two fields stays on screen while a field is unresolved. */
function clearConclusion() {
  byId("lab-pick").classList.remove("has-pair");
  byId("lab-disclaimer").hidden = false;
  byId("lab-results").hidden = true;
  byId("lab-model").hidden = true;
  byId("no-story").hidden = true;
  byId("pair-title").textContent = "Lab";
  clearStory();
  clearPd();
}

// what "For the nerds" holds, said in the summary and again inside, so it is never an empty box
function describeNerds(state) {
  const sub = { none: "nothing to model for this pair", transporter: "no ratio for this pair", model: "sliders and charts" }[state];
  byId("nerds-sub").textContent = sub ? ` · ${sub}` : "";
  byId("nerds-about").hidden = state === "none";
  byId("nerds-transporter").hidden = state !== "transporter";
  const empty = byId("nerds-empty");
  const text = {
    none: "Pick two drugs that share an enzyme and the sliders and charts appear here.",
    transporter: "",
    model: "",
  }[state];
  empty.textContent = text;
  empty.hidden = !text;
}

/* What order the conclusion reads in.
 *
 * It used to be fixed by kind: the clearance answer first, always, then the body answer under it.
 * That is why "they never meet in how they are cleared" was the first thing on the page for a pair
 * whose whole answer was further down, and why there had to be a line under the heading pointing at
 * it. A pointer to the real answer is a sign the real answer is in the wrong place.
 *
 * So the rule is findings first and absences after, and it is a rule about CONCLUSIONS and not about
 * kinds. That distinction is the whole point, and it was learned the expensive way: the first version
 * of this was written to get the body finding out from under the drug fields, the test that guarded it
 * was called "a body finding is never below the drug fields", and the PK conclusion quietly moved into
 * the spot the body one had left. For a pair like ketoconazole and midazolam the sentence that answers
 * the question sat 70% down the page, below the fields, after the paragraph explaining what was not
 * found. A rule named after one of its cases only ever protects that case.
 *
 * So SHAPES is the list, every entry is the same kind of thing, and anything added later joins it
 * rather than being special cased somewhere else. A shape is a conclusion with a rank: 0 for a
 * finding, 1 for an absence. Nothing else sorts them.
 *
 * Appending a node that is already a child moves it, so this is a reorder and not a rebuild: no
 * scene is torn down and nothing reloads because the order changed. */
export const SHAPES = [
  // the sentence that answers it comes before the animation that explains it, the same way the body
  // finding leads with its heading and lead line before it draws anything
  { name: "pk finding", rank: 0, nodes: ["story-facts", "story"] },
  { name: "body finding", rank: 0, nodes: ["pd"] },
  { name: "pk absence", rank: 1, nodes: ["no-story"] },
  { name: "body absence", rank: 1, nodes: ["pd-none"] },
];

function orderConclusion(present) {
  const host = byId("lab-conclusion");
  const shown = SHAPES.filter((shape) => present[shape.name]);
  shown.sort((x, y) => x.rank - y.rank);
  for (const shape of shown) for (const id of shape.nodes) host.append(byId(id));
}

function update({ keepSliders = false } = {}) {
  const { a: ra, b: rb } = readPair();
  // the EU list is fetched only when a name fails to place, which is rare, so a normal visit
  // never pays for it. Until it lands the field says the plainer thing, which is also true
  const eu = euNames();
  // the sentence is about our coverage, so it may only be said when we really do not hold the
  // drug under any spelling. The folds reach Dutch spellings of drugs that are in our table under
  // their English one, and there "our clearance sources do not cover it" is plainly false:
  // phenytoin is in the FDA table and fenytoine is the same drug. Those keep the nearest-name
  // offer, which is the right answer and points at a pair the app can actually work out.
  const held = new Set(drugs.map((d) => d.toLowerCase()));
  const inEu = (r) => {
    if (!eu) return false;
    const name = euMatch(r.typed) || euMatch(r.inn);
    return Boolean(name) && !held.has(name.toLowerCase());
  };
  byId("lab-message-a").textContent = resolveMessage(ra, inEu(ra));
  byId("lab-message-b").textContent = resolveMessage(rb, inEu(rb));
  if (!eu && (ra.state === "none" || rb.state === "none")) loadEu().then((set) => { if (set) update({ keepSliders }); });
  const message = byId("lab-message");
  clearConclusion();

  const a = ra.drug;
  const b = rb.drug;
  if (!a || !b) {
    // a field that already explains itself gets no second message down here
    const unexplained = [ra, rb].every((r) => r.state === "empty");
    message.textContent = unexplained ? "Pick two drugs to see what the FDA table says about them."
      : [ra, rb].some((r) => r.state === "empty") ? "Pick the other drug too." : "";
    describeNerds("none");
    return;
  }
  if (a === b) {
    message.textContent = "Pick two different drugs.";
    describeNerds("none");
    return;
  }
  message.textContent = "";
  history.replaceState(null, "", `#lab?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);

  byId("pair-title").textContent = `${capitalise(a)} + ${b}`;
  // the pair control is compact once there is a pair, because then it is a subject line over an
  // answer rather than the thing you came to fill in. same two fields either way, restyled
  byId("lab-pick").classList.add("has-pair");
  // the suggestions are drawn here rather than once at setup, so the pair on screen is never in
  // its own list. this is the one place that knows a pair resolved, whatever kind of answer follows
  examplesBesides(a, b);
  byId("lab-name-a").textContent = capitalise(a);
  byId("lab-name-b").textContent = capitalise(b);
  roleChips(a, byId("lab-roles-a"));
  roleChips(b, byId("lab-roles-b"));
  byId("lab-results").hidden = false;

  const findings = checkPair(cyp.rows, a, b, model.roles);
  const transporterFindings = checkTransporters(cyp.transporters, a, b);
  const sentences = [...findings.map(sentence), ...transporterFindings.map(transporterSentence)];
  const list = byId("lab-findings");
  list.replaceChildren(...sentences.map((text) => Object.assign(document.createElement("li"), { textContent: capitalise(text) })));
  list.hidden = !sentences.length;

  // the other kind of interaction. it stands on its own, so it runs whatever the PK side concluded
  const pdCount = showPd(pdData, a, b);

  // exactly one of the two: the three step story, or the picture of why there is no finding
  const built = openStory(a, b);
  byId("no-story").hidden = built;
  // open when it is the only answer, folded when the body side already answered. the heading is
  // the summary either way, so the page still says what the clearance answer was
  byId("no-story").open = !pdCount;
  // one curiosity line per screen, and exactly one. The body finding carries a louder one of
  // its own, so the screen level line steps aside for it and comes back when it is not there.
  // Read off pdCount and not off #pd-disclaimer.hidden: that attribute is never set, the
  // element is hidden by an ancestor, so it answered "is this element's own flag up" where the
  // question was "is this sentence on screen". Two sentences, and the first silent pair proved
  // it by showing no curiosity line at all.
  byId("lab-disclaimer").hidden = pdCount > 0;
  orderConclusion({ "pk finding": built, "body finding": pdCount > 0, "pk absence": !built,
                    "body absence": !byId("pd-none").hidden });
  if (!built) {
    showNoFinding({ cyp, model, a, b });
    // the body finding now sits above this, because a finding leads and an absence explains itself
    // afterwards. the pointer stays: this heading is about clearance only, and without a line saying
    // where the other kind went it still reads like the whole answer
    if (pdCount) {
      byId("nm-hint").textContent = "They do meet in what they do to the body, which is the finding "
        + "above this one.";
      byId("nm-hint").hidden = false;
    }
    describeNerds("none");
    return;
  }
  describeNerds(findings.length ? "model" : "transporter");
  if (!findings.length) return;
  byId("lab-model").hidden = false;
  if (keepSliders) refreshModel();
  else resetSliders(findings);
}

export function refreshLab(options) {
  update(options);
}

function readHash() {
  const query = location.hash.split("?")[1];
  return query ? new URLSearchParams(query) : null;
}

// the lab link on Today carries the pair after the question mark
export function openFromHash(pair) {
  const params = readHash();
  // a parameter in the address wins even when it is empty on purpose, that is how the Molecule screen opens
  // the Lab with one drug in place and the other field waiting
  const pick = (key, fallback) => (params?.has(key) ? params.get(key) : byId(`lab-${key}`).value || fallback || "");
  const a = pick("a", pair?.a);
  const b = pick("b", pair?.b);
  byId("lab-a").value = a;
  byId("lab-b").value = b;
  // the fields wrap and grow, and a value set from the address or from a link has to say so too
  for (const id of ["lab-a", "lab-b"]) fitField(byId(id));
  update();
}

export function setupLab(cypData, modelData, pdTable = null) {
  cyp = cypData;
  model = modelData;
  pdData = pdTable;
  pdOnly = new Set(pdTable?.pdOnly ?? []);
  noClaim = new Set(Object.keys(pdTable?.unclaimed ?? {}));
  names = modelData.names;
  // the Lab knows the FDA table plus every drug the pharmacodynamic side has, which is a wider list. the
  // PK limit was never the PD side's, it only inherited it
  // including the drugs we have a target for but make no claim about the direction of. they answer
  // "no finding, and here is why" rather than nothing, and a drug you cannot type is a drug you cannot ask about
  // and every drug we hold a source row for, even when no row of ours claims anything about its
  // targets. Without this term doxepin is in the Lab by no route: its only mechanism is the histamine
  // H1 receptor, which we have no effect row for and never will, so it falls out of both lists above
  // and cannot be typed. A drug you cannot type is a drug you cannot ask about.
  known = new Set(pdTable?.known ?? []);
  drugs = [...new Set([...[...cyp.rows, ...cyp.transporters].map((r) => r.drug),
                       ...Object.keys(pdTable?.drugs ?? {}),
                       ...Object.keys(pdTable?.unclaimed ?? {}),
                       ...known])].sort((x, y) => x.localeCompare(y));
  byId("lab-source").href = cyp.url;
  byId("lab-source-date").textContent = cyp.transporterSource;
  for (const id of ["lab-a", "lab-b"]) {
    createPicker(byId(id), {
      drugs,
      // a drug with no FDA row can only ever give one kind of finding, so the picker says so up front
      // "body effects only" would be a promise we cannot keep for a drug we make no claim about
      // "no body effect claimed" is for a drug whose direction we have seen and refused. A drug that
      // arrives only by the known set is a different silence: we hold rows for it, and none of them is
      // on a target we have an effect row for. Saying it the first way would blame the direction.
      label: (name) => (noClaim.has(name) ? "No FDA row, and no body effect claimed"
        : pdOnly.has(name) ? "No FDA row, body effects only"
        : cyp.atc?.[name] ? `ATC ${cyp.atc[name].join(", ")}`
        : known.has(name) ? "No FDA row, and no target we cover" : ""),
      onPick: () => update(),
      onType: () => update(),
    });
    byId(id).addEventListener("change", () => update());
  }
  for (const id of Object.keys(SLIDERS)) byId(`slider-${id}`).addEventListener("input", refreshModel);
  byId("lab-reset").addEventListener("click", () => update());
  byId("lab-swap").addEventListener("click", () => {
    const a = byId("lab-a").value;
    byId("lab-a").value = byId("lab-b").value;
    byId("lab-b").value = a;
    for (const id of ["lab-a", "lab-b"]) fitField(byId(id));
    update({ keepSliders: true });
  });
}

export function labUnavailable() {
  byId("lab-message").textContent = "The FDA table did not load. Check your connection and try again.";
  for (const id of ["lab-a", "lab-b", "lab-swap"]) byId(id).disabled = true;
}
