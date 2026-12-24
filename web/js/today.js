// the Today screen, filled from brief.json. only textContent, so nothing from a feed can become markup

import { renderDrugInfo, renderWhyToday } from "./drug-info.js";

const TOPIC_TAGS = { Interaction: "tag-interaction", TDM: "tag-tdm", Biologics: "tag-biologics" };
const LANE_TAGS = { discovery: ["Discovery", "tag-discovery"], toxicology: ["Toxicology", "tag-toxicology"] };

const byId = (id) => document.getElementById(id);
const capitalise = (s) => s.charAt(0).toUpperCase() + s.slice(1);

function parseDay(iso) {
  // midnight local time, new Date("2026-11-02") would be UTC and can land on the wrong day
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

function renderDate(iso) {
  const day = parseDay(iso);
  const label = day.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }).replace(",", "");
  // the evening run publishes tomorrow's brief, so only an older one gets the "From"
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const pill = byId("date");
  pill.textContent = day < today ? `From ${label}` : label;
  pill.dateTime = iso;
  pill.hidden = false;
}

function chip(text, label) {
  const li = document.createElement("li");
  if (label) {
    const b = document.createElement("b");
    b.textContent = label;
    li.append(b);
  }
  li.append(text);
  return li;
}

function rolesOf(cyp, drug) {
  if (!cyp) return [];
  const rows = [...cyp.rows, ...cyp.transporters.map((r) => ({ drug: r.drug, enzyme: r.transporter, role: r.role }))];
  return rows.filter((r) => r.drug.toLowerCase() === drug.toLowerCase());
}

function renderMolecule(mol, structure) {
  const name = byId("molecule-name");
  const line = byId("molecule-line");
  const info = byId("drug-info-today");
  if (!mol) {
    name.textContent = "No molecule today";
    info.hidden = true;
    line.textContent = "It will be back with the next brief.";
    byId("scene").setAttribute("aria-label", "No molecule today");
    return;
  }
  name.textContent = capitalise(mol.name);
  byId("scene").setAttribute("aria-label", structure
    ? `3D model of ${mol.name}. Drag sideways to turn it.`
    : `No 3D structure of ${mol.name} today.`);
  renderWhyToday(line, mol.reason);
  byId("drug-info-more").hidden = !renderDrugInfo(info, mol, { clamp: true });
}

function tagFor(card) {
  if (LANE_TAGS[card.lane]) return LANE_TAGS[card.lane];
  return [card.topic || "Clinic", TOPIC_TAGS[card.topic] || "tag-other"];
}

function renderCards(brief) {
  const template = byId("card-template");
  const list = byId("cards");
  list.replaceChildren(...brief.cards.map((card, i) => {
    const node = template.content.cloneNode(true);
    const [tagText, tagClass] = tagFor(card);
    const tag = node.querySelector(".tag");
    tag.textContent = tagText;
    tag.classList.add(tagClass);
    node.querySelector(".card").href = card.url;
    node.querySelector(".card-number").textContent = String(i + 1).padStart(2, "0");
    node.querySelector(".card-title").textContent = card.headline || card.title.replace(/\.$/, "");
    // the headline only cuts words, the full title stays for screen readers and is on the source
    node.querySelector(".card").setAttribute("aria-label", `${tagText}. ${card.title}. ${card.source}`);
    node.querySelector(".card-meta").textContent = card.source;
    return node;
  }));

  const total = Object.values(brief.status?.counts ?? {}).reduce((sum, n) => sum + n, 0);
  const picks = brief.cards.length === 1 ? "1 pick" : `${brief.cards.length} picks`;
  byId("picks-count").textContent = total ? `${picks} from ${total} new items` : picks;

  if (!brief.cards.length) {
    byId("picks-count").textContent = "";
    showStatus("Nothing new made the cut this morning. The next brief arrives tomorrow.");
  }
}

function renderPair(pair, cyp) {
  if (!pair) return;
  const body = pair.kind === "body";
  byId("interaction").hidden = false;
  byId("pair-name").textContent = `${capitalise(pair.a)} and ${pair.b}`;

  /* The box says which kind of interaction this is, because from today it can be either.
     The two are different claims and the app has said so everywhere else since the body side
     existed. Here it was the one place that did not, because here it could only ever be one of
     them. A body morning that looks like a clearance morning teaches the opposite of the
     distinction the rest of the app is built on. */
  byId("pair-kind").textContent = body ? "Interaction of the day, what they do to the body"
    : "Interaction of the day, how they are cleared";
  byId("pair-says").textContent = body ? (pair.sentences?.[0] ?? "") : "";
  byId("pair-says").hidden = !body || !pair.sentences?.length;

  // the enzyme or transporter in the first sentence, the roles come from the FDA table only. on a
  // body morning there is no enzyme to find and the sentence is about an organ, so no chips rather
  // than chips scraped out of a sentence that is not about a role
  const enzyme = body ? null : pair.sentences?.[0]?.match(/ of ([\w-]+)[, ]/)?.[1];
  const chips = enzyme ? [pair.a, pair.b].flatMap((drug) => {
    const role = rolesOf(cyp, drug).find((r) => r.enzyme === enzyme);
    return role ? [chip(`${capitalise(role.role)} of ${role.enzyme}`, drug)] : [];
  }) : [];
  byId("pair-chips").replaceChildren(...chips);
  byId("pair-chips").hidden = !chips.length;

  const link = document.createElement("a");
  link.target = "_blank";
  link.rel = "noopener";
  if (body) {
    // our own table, not FDA's. naming the wrong source is worse than naming none
    link.href = "https://github.com/DjamelZair/halflife_present/blob/main/docs/PD_TARGETS.md";
    link.textContent = "Our target to effect table, with its sources";
    byId("pair-source").replaceChildren(link);
  } else if (cyp) {
    link.href = cyp.url;
    link.textContent = "FDA table of enzyme and transporter interactions";
    byId("pair-source").replaceChildren(link);
  }
  byId("pair-link").href = `#lab?a=${encodeURIComponent(pair.a)}&b=${encodeURIComponent(pair.b)}`;
}

function showStatus(message) {
  const status = byId("status");
  status.textContent = message;
  status.hidden = false;
}

export function renderToday(brief, structure, cyp) {
  renderDate(brief.date);
  renderMolecule(brief.molecule, structure);
  renderCards(brief);
  renderPair(brief.pair, cyp);
}

export function renderTodayError() {
  byId("molecule-name").textContent = "Halflife";
  byId("molecule-line").textContent = "A morning dose of pharmacology";
  document.querySelector(".hero .eyebrow").hidden = true;
  byId("drug-info-today").hidden = true;
  document.querySelector(".picks").hidden = true;
  showStatus("This morning's brief did not load. Check your connection and try again.");
  byId("retry").hidden = false;
}
