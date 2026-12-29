// the same facts on Today and on the Molecule screen: ATC, what it is used for, how it works.
// everything comes from brief.json with its source, a field that is not there simply does not show

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/**
 * The marker: who said it, short enough to sit beside the heading.
 *
 * The source strings are sentences, not tags, and the longest of them pushed the heading into two
 * lines and then sat on top of it. The publisher is the first word of every one of them, which is
 * a rule rather than a list of the twelve we hold, and the full string is still printed as the
 * citation in the body, so nothing is lost, only moved.
 *
 * One exception, and it is the evidence hierarchy's rule rather than a layout one: **nothing is
 * sourced to a web snippet without saying so**. A snippet shortened to "FDA" at a glance would
 * read as the label, which is two tiers above it, so those keep their whole string.
 */
// two lines of the peek at 390 px, which is the narrowest the app is built for. A fact shorter
// than this has nothing behind a fold, so it does not get one
const PEEK_HOLDS = 100;

export function shortSource(source = "") {
  if (/web search/i.test(source)) return source;
  return source.split(/[\s,]+/)[0] ?? source;
}

function sourceLink(source, url) {
  if (!url) return el("p", "note", source);
  const link = el("a", "fact-source", source);
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener";
  return link;
}

/**
 * One fact, as a disclosure.
 *
 * Two things are demoted here and they are the same mistake at two scales. **The fact itself**: on
 * Today the longest of these is an FDA label paragraph naming a dozen kinases, quoted whole because
 * a quote cannot be edited, and a wall of it under the third news card is not what the home screen
 * is for. So the heading and a couple of lines of the text show, and the rest is a tap away.
 * **Its source**: every fact carried a link on a line of its own, 44 px tall, and three of them
 * together were more visible than the three facts they belonged to. An explanation never outranks
 * the thing it explains, and a source is an explanation. So the header carries a quiet marker
 * naming who said it, which is the part you read at a glance, and the citation with its link sits
 * in the body with the full text, which is the part you follow.
 *
 * Open on the Molecule screen, because that is the screen Today's own button sends you to for the
 * full text, and a fold there would be a second tap for something already asked for.
 */
function fact(title, body, source, url, { open = false } = {}) {
  const head = [el("span", "fact-label", title)];
  const cite = source ? [sourceLink(source, url)] : [];
  // A fold whose content is already all on screen is a control that reveals nothing, so a fact
  // short enough to read in the space the peek has gets no control at all, and the difference in
  // how they look is what says which one opens. "Tubulin inhibitor" is the usual case: ChEMBL's
  // mechanisms are a few words, and it was being folded to show the same few words again.
  if (open || body.length <= PEEK_HOLDS) {
    // nothing is folded here, so the citation has nowhere to go but the header, and there it can
    // be the marker rather than sit under the fact repeating the same word on a line of its own
    const line = el("div", "fact-head");
    line.append(...head, ...cite);
    const plain = el("div", "fact fact-plain");
    plain.append(line, el("p", "fact-text", body));
    return plain;
  }
  const box = el("details", "fact disclose");
  const summary = el("summary");
  if (source) head.push(el("span", "fact-mark", shortSource(source)));
  summary.append(...head, el("p", "fact-peek", body));
  box.append(summary, el("p", "fact-text", body), ...cite);
  return box;
}

function hierarchy(entry) {
  const list = el("ol", "atc-levels");
  for (const level of entry.levels) {
    const row = el("li");
    row.append(el("b", "", level.code), level.name);
    list.append(row);
  }
  const last = el("li");
  if (entry.substance) {
    last.append(el("b", "", entry.code), entry.substance);
    list.append(last);
  }
  return list;
}

let nextId = 0;

function atcBlock(mol) {
  if (!mol.atc?.length) return null; // no code found says nothing about whether one exists, so the field stays out
  const box = el("div", "atc");
  const chips = el("div", "atc-chips");
  box.append(chips);
  for (const entry of mol.atc) {
    const button = el("button", "atc-chip", `ATC ${entry.code}`);
    const panel = hierarchy(entry);
    nextId += 1;
    panel.id = `atc-levels-${nextId}`;
    panel.hidden = true;
    button.type = "button";
    button.setAttribute("aria-expanded", "false");
    button.setAttribute("aria-controls", panel.id);
    button.addEventListener("click", () => {
      panel.hidden = !panel.hidden;
      button.setAttribute("aria-expanded", String(!panel.hidden));
    });
    chips.append(button);
    box.append(panel);
  }
  // WHO asks to be named wherever its index is used
  if (mol.atc_url) {
    const source = sourceLink(mol.atc_source, mol.atc_url);
    source.classList.add("atc-source");
    box.append(source);
  }
  return box;
}

export function renderDrugInfo(target, mol, { open = false } = {}) {
  const parts = [];
  const atc = atcBlock(mol);
  if (atc) parts.push(atc);
  if (mol.used_for?.text) {
    parts.push(fact("Used for", mol.used_for.text, mol.used_for.source, mol.used_for.url, { open }));
  }
  if (mol.mechanisms?.length) {
    parts.push(fact("How it works", mol.mechanisms.map((m) => m.text).join(". "),
                    mol.mechanisms[0].source, mol.mechanisms[0].url, { open }));
  }
  // Both screens carry a heading for this section and it names the drug, so a section of facts is
  // never a heap of chips under whatever happens to be above it. On Today it is drawn, because
  // there the thing above is the third news card. On the Molecule screen it stays in the
  // accessibility tree only, because the h1 naming the same drug is a few lines up, but it is
  // still filled in rather than left saying "About this molecule". Either way it has to survive
  // the redraw, so it is kept and refilled rather than replaced.
  const heading = target.querySelector(":scope > h2");
  if (heading) heading.textContent = mol.name ? `About ${mol.name}` : "About this molecule";
  target.replaceChildren(...(heading ? [heading] : []), ...parts);
  target.hidden = !parts.length;
  return parts.length;
}

// the reason this molecule is here today. a link when there is something to open
export function renderWhyToday(target, reason) {
  target.replaceChildren();
  if (!reason?.text) return;
  if (!reason.url) {
    target.textContent = reason.text;
    return;
  }
  const link = el("a", "", reason.text);
  link.href = reason.url;
  if (!reason.url.startsWith("#")) {
    link.target = "_blank";
    link.rel = "noopener";
  }
  target.append(link);
}
