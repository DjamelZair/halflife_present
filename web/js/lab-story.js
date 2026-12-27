// the Lab: two drugs, three steps, one number. the sliders and charts are lab.js, folded away under "For the nerds".
// app.js hands over the data and says when the Lab is open, the 3D only runs while it is

import { buildStory, WEAK_LINE } from "./lab-story-model.js";

const STRUCTURES = "lab-structures";
// these are the only pair links that are on screen every single morning, so between them they have
// to reach every answer the Lab can give. A crawl on 27 December found the first three are all
// kinetic findings, which left the three silences and the body side reachable only by already
// knowing what to type. The last three are each here for a shape rather than for flavour:
// bisoprolol and diltiazem share no enzyme and both slow conduction, amiodarone and verapamil share
// two and act on them the same way, carbamazepine and warfarin meet only in FDA's weak category.
// test_every_answer_shape_is_reachable_without_typing_a_pair checks the coverage, not the list
const EXAMPLES = [["ceritinib", "rivaroxaban"], ["rifampicin", "midazolam"], ["probenecid", "methotrexate"],
                  ["bisoprolol", "diltiazem"], ["amiodarone", "verapamil"], ["carbamazepine", "warfarin"]];

const byId = (id) => document.getElementById(id);
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const stills = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

let cyp;
let model;
let brief;
let scene = null;
let scenePromise = null;
let story = null;
let step = 0;
let loadId = 0;
let active = false;
let opened = "";

const slug = (name) => name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const structure = (name) => fetch(`${STRUCTURES}/${slug(name)}.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
const theme = () => (document.documentElement.dataset.theme === "light" ? "light" : "dark");

function paintLabels(list, root = byId("stage-labels")) {
  const shown = new Set(list.map((l) => l.id));
  root.querySelectorAll("[data-label]").forEach((node) => {
    const place = list.find((l) => l.id === node.dataset.label);
    node.hidden = !shown.has(node.dataset.label);
    if (place) node.style.transform = `translate(calc(${place.at.x / 100} * var(--stage-w) - 50%), calc(${place.at.y / 100} * var(--stage-h) - 50%))`;
  });
}

function fillLabels(root) {
  const set = (id, text) => { root.querySelector(`[data-label="${id}"]`).textContent = text; };
  set("victim", cap(story.victim));
  set("perpetrator", cap(story.perpetrator));
  set("target", story.kind === "transporter" ? `${story.target}, ${story.organ} wall` : story.target);
  set("blood", "Blood");
  set("other", story.other ?? "");
}

function setNumber(root) {
  const big = root.querySelector(".story-big");
  const words = root.querySelector(".story-words");
  const label = root.querySelector(".story-label");
  if (story.number) {
    big.textContent = story.number.big;
    words.textContent = `${cap(story.victim)}, ${story.number.words}`;
    label.textContent = story.ratioLabel;
    label.hidden = false;
    big.hidden = false;
  } else {
    big.hidden = true;
    words.textContent = `${cap(story.victim)} can be ${story.up ? "higher" : "lower"}`;
    label.hidden = true;
  }
}

function showStep(next) {
  step = next;
  const s = story.steps[step];
  byId("step-title").textContent = `${step + 1}. ${s.title}`;
  byId("step-text").textContent = s.text;
  document.querySelectorAll(".story-progress li").forEach((li, i) => li.classList.toggle("done", i <= step));
  byId("back").disabled = step === 0;
  byId("next").textContent = step === 2 ? "Start again" : "Next";
  byId("result").hidden = step !== 2;
  const toggle = byId("toggle");
  toggle.hidden = step !== 1;
  toggle.textContent = `Take ${story.perpetrator} away`;
  toggle.setAttribute("aria-pressed", "false");
  scene?.setStep(step);
  byId("story-scene").setAttribute("aria-label", `${s.title}. ${s.text}`);
}

function go(delta) {
  if (!story) return;
  const next = step + delta;
  if (next < 0) return;
  showStep(next > 2 ? 0 : next);
}

function fillBelow() {
  byId("story-sentences").replaceChildren(...story.sentences.slice(0, 2).map((text) => Object.assign(document.createElement("li"), { textContent: text })));
  byId("story-notes").replaceChildren(...story.notes.map((text) => Object.assign(document.createElement("p"), { className: "note", textContent: text })));
  const chips = (drug) => [
    ...cyp.rows.filter((r) => r.drug === drug).map((r) => ({ text: `${cap(r.role)}, ${r.enzyme}`, weak: r.role.startsWith("weak") })),
    ...cyp.transporters.filter((r) => r.drug === drug).map((r) => ({ text: `${cap(r.role)}, ${r.transporter}`, weak: false })),
  ];
  let anyWeak = false;
  const relevant = [...story.sentences.join(" ").matchAll(/\b(CYP\w+|P-gp|BCRP|OATP\w+|OAT\d|OCT2|MATE[\w-]+)\b/g)].map((m) => m[1]);
  const fill = (titleId, listId, drug) => {
    byId(titleId).textContent = cap(drug);
    const all = chips(drug);
    const picked = all.filter((c) => relevant.some((r) => c.text.endsWith(`, ${r}`)));
    const shown = picked.length ? picked : all;
    anyWeak ||= shown.some((c) => c.weak);
    byId(listId).replaceChildren(...shown.map((c) => {
      const li = Object.assign(document.createElement("li"), { textContent: c.text });
      if (c.weak) li.className = "weak";
      return li;
    }));
  };
  fill("role-title-a", "role-list-a", story.victim);
  fill("role-title-b", "role-list-b", story.perpetrator);
  byId("story-source").href = cyp.url;
  // a weak role on screen with no finding behind it looks like a broken app, so say why
  byId("story-weak").textContent = WEAK_LINE;
  byId("story-weak").hidden = !anyWeak;
}

// reduced motion: no animation at all, the three steps one below the other
function showStills() {
  const list = byId("stills");
  const template = byId("still-template");
  list.replaceChildren();
  story.steps.forEach((s, i) => {
    const node = template.content.cloneNode(true);
    const url = scene.still(i);
    node.querySelector("img").src = url;
    node.querySelector("img").alt = `${s.title}. ${s.text}`;
    node.querySelector(".still-title").textContent = `${i + 1}. ${s.title}`;
    node.querySelector(".still-text").textContent = s.text;
    const labels = node.querySelector(".stage-labels");
    labels.replaceChildren(...byId("stage-labels").cloneNode(true).children);
    fillLabels(labels);
    paintLabels(scene.labels(), labels);
    const result = node.querySelector(".story-result");
    if (i === 2) setNumber(result);
    else result.remove();
    list.append(node);
  });
  list.hidden = false;
  byId("live").hidden = true;
}

async function getScene() {
  scenePromise ??= import("./scene/lab-story-scene.js").then(({ StoryScene }) => {
    scene = new StoryScene(byId("story-scene"), { theme: theme(), onLabels: (list) => paintLabels(list) });
    if (active && !stills()) scene.start();
    return scene;
  });
  return scenePromise;
}

// the words are on screen straight away, the 3D catches up. a device without WebGL still gets the whole story
async function loadScene(id) {
  const [victim, perpetrator] = await Promise.all([structure(story.victim), structure(story.perpetrator)]);
  if (id !== loadId) return;
  byId("no-structure").hidden = !!(victim && perpetrator);
  try {
    await getScene();
  } catch (e) {
    console.warn("No 3D for the Lab story on this device:", e);
    return;
  }
  if (id !== loadId) return;
  scene.setStory(story, victim, perpetrator);
  scene.setStep(step);  // the words went up before the 3D was there, so tell it which step we are on
  paintLabels(scene.labels());
  if (stills()) showStills();
}

/**
 * Build the story for a pair that lab.js already resolved. Returns false when the FDA tables link nothing,
 * and then lab.js shows the "they never meet" picture instead. The answer is immediate, the 3D follows.
 */
export function openStory(a, b) {
  if (!cyp) return false;
  const key = `${a}|${b}`;
  if (key !== opened) {
    opened = key;
    story = buildStory({ cyp, model, a, b, brief });
    loadId++;  // a scene still on its way belongs to an older pair now
    if (story) {
      fillLabels(byId("stage-labels"));
      setNumber(byId("result"));
      fillBelow();
      showStep(0);
      loadScene(loadId);
    }
  }
  byId("story").hidden = !story;
  byId("story-facts").hidden = !story;
  return !!story;
}

/** Nothing of an old pair stays on screen while a field is unresolved. */
export function clearStory() {
  opened = "";
  story = null;
  loadId++;
  byId("story").hidden = true;
  byId("story-facts").hidden = true;
}

export function setStoryActive(on) {
  active = on;
  if (!scene || stills()) return;
  if (on) scene.start();
  else scene.stop();
}

export function setStoryTheme(next) {
  if (!scene) return;
  scene.setTheme(next);
  if (story && stills()) showStills();
}

function setPair(a, b) {
  byId("lab-a").value = a;
  byId("lab-b").value = b;
  byId("lab-a").dispatchEvent(new Event("change"));
}

// after setupLab, so lab.js has its listeners first and the story has the last word
export function setupStory(cypData, modelData, briefData) {
  cyp = cypData;
  model = modelData;
  brief = briefData;
  byId("back").addEventListener("click", () => go(-1));
  byId("next").addEventListener("click", () => go(1));
  byId("toggle").addEventListener("click", (e) => {
    const away = e.target.getAttribute("aria-pressed") !== "true";
    e.target.setAttribute("aria-pressed", String(away));
    e.target.textContent = away ? `Bring ${story.perpetrator} back` : `Take ${story.perpetrator} away`;
    scene.setPerpetrator(!away);
  });
  // a swipe sideways changes the step, up and down still scrolls the page
  let start = null;
  const stage = byId("stage");
  stage.addEventListener("pointerdown", (e) => { if (!e.target.closest("button")) start = { x: e.clientX, y: e.clientY }; });
  stage.addEventListener("pointerup", (e) => {
    if (!start) return;
    const dx = e.clientX - start.x;
    if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(e.clientY - start.y)) go(dx < 0 ? 1 : -1);
    start = null;
  });
  stage.addEventListener("pointercancel", () => { start = null; });
  addEventListener("keydown", (e) => {
    if (!active || e.target.matches("input, textarea")) return;
    if (e.key === "ArrowRight") go(1);
    if (e.key === "ArrowLeft") go(-1);
  });
  byId("examples").replaceChildren(...EXAMPLES.map(([a, b]) => {
    const button = Object.assign(document.createElement("button"), { type: "button", className: "button-quiet", textContent: `${cap(a)} + ${b}` });
    button.addEventListener("click", () => setPair(a, b));
    return button;
  }));
  // the charts can't measure themselves while they are folded away, so they draw when it opens
  byId("nerds").addEventListener("toggle", () => {
    if (byId("nerds").open) byId("slider-fm").dispatchEvent(new Event("input"));
  });
}
