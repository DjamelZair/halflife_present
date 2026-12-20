// Draws the pharmacodynamic findings under the Lab's PK story.
//
// It is marked as a different kind of thing on purpose. A PK finding is a claim about a concentration and
// has a model behind it. This is a claim about two drugs pushing the same way in one organ, and it has no
// model behind it at all, so it never shows a number and says where every part of it came from.

import { pdFindings, restsOn } from "./pd.js";

const byId = (id) => document.getElementById(id);
const el = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
};
const link = (href, text) =>
  Object.assign(document.createElement("a"), { className: "text-link", href, target: "_blank",
                                               rel: "noopener", textContent: text });
const title = (name) => name.charAt(0).toUpperCase() + name.slice(1);

/** One drug's side of a finding: which of its targets put it in this group, and the QT quote if there is one. */
function side(part) {
  const box = el("div", "pd-side");
  box.append(el("h4", null, title(part.drug)));
  const list = el("ul", "chips pd-targets");
  for (const target of part.targets ?? []) {
    const item = el("li");
    item.append(link(target.url, `${target.name || target.target}, ${target.action}`));
    item.append(el("span", "pd-src", ` ${target.source}`));
    list.append(item);
  }
  if (list.childElementCount) box.append(list);
  if (part.qt) {
    // the clinical half of the gate. he reads FDA's own sentence and can disagree with it
    const quote = el("blockquote", "pd-quote");
    quote.append(el("p", null, part.qt.quote));
    box.append(quote);
    const where = el("p", "pd-src");
    where.append(document.createTextNode(`US label for ${part.qt.label}. `));
    where.append(link(part.qt.url, "Read the label"));
    box.append(where);
  }
  if (!list.childElementCount && !part.qt) {
    box.append(el("p", "pd-src", "No target named by the source."));
  }
  return box;
}

function finding(item) {
  const card = el("li", "pd-finding");
  card.append(el("h3", null, `Both ${item.says}`));
  if (item.qt) {
    card.append(el("p", "pd-gate", "Blocking the channel in a dish is not the same as prolonging QT in a "
      + "person, so this group needs the drug's own label to say so as well. Both labels below do."));
  }
  const grid = el("div", "pd-grid");
  for (const part of item.sides) grid.append(side(part));
  card.append(grid);

  // our own part of the reasoning, the bit a pharmacist should be able to argue with
  const basis = el("details", "pd-basis");
  basis.append(el("summary", null, "What we claim the target does, and who says so"));
  const rows = el("ul", "pd-basis-list");
  for (const row of item.basis) {
    const entry = el("li");
    entry.append(el("strong", null, row.target));
    entry.append(document.createTextNode(` ${row.claim} `));
    entry.append(link(row.url, row.source));
    rows.append(entry);
  }
  basis.append(rows);
  card.append(basis);

  const rests = restsOn(item);
  if (rests) card.append(el("p", "pd-src pd-rests", rests));
  return card;
}

/** Shows the pharmacodynamic findings for a pair, or hides the section. Returns how many there were. */
export function showPd(pd, a, b) {
  const section = byId("pd");
  const list = byId("pd-list");
  const found = a && b ? pdFindings(pd, a, b) : [];
  list.replaceChildren(...found.map(finding));
  byId("pd-lead").textContent = found.length === 1
    ? `${title(a)} and ${b} both act on the same part of the heart. Nothing about this changes how much of `
      + `either drug is in the blood, which is why the model above has nothing to say about it.`
    : `${title(a)} and ${b} act on the same parts of the heart in ${found.length} ways. None of this changes `
      + `how much of either drug is in the blood.`;
  section.hidden = found.length === 0;
  return found.length;
}

export function clearPd() {
  byId("pd").hidden = true;
  byId("pd-list").replaceChildren();
}
