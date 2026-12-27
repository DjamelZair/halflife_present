// Browse the effect groups: the six lists, and one page per list.
//
// This screen asks the question the Lab cannot. The Lab asks "what do these two do", which needs a
// pair before it can answer anything. This asks "who else is in here", which is the same question
// the data already answers per drug and had no screen for.
//
// It holds no pharmacology of its own, exactly like pd.js. Every sentence below is either the
// group's own `says` line out of data/pd.json, a reason the python gate already recorded, or a
// statement about our coverage. **No count here is typed in**: the numbers are counted off the
// table as it is drawn, because a number typed into prose is a number that goes stale quietly.

const byId = (id) => document.getElementById(id);
const el = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
};
const out = (href, text) =>
  Object.assign(document.createElement("a"), { className: "text-link", href, target: "_blank",
                                               rel: "noopener", textContent: text });
const title = (name) => name.charAt(0).toUpperCase() + name.slice(1);
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
// "an antagonist", "a releasing agent". one word of grammar so the sentence reads like a sentence
const aOrAn = (word) => `${"aeiou".includes(word[0]) ? "an" : "a"} ${word}`;

/** Every drug in an effect group, with the targets that put it there. Empty array means no target,
 *  which for a label gated group is the ordinary case and not a gap. */
function members(pd, effect) {
  return Object.entries(pd.drugs ?? {})
    .filter(([, groups]) => effect in groups)
    .map(([drug, groups]) => ({ drug, targets: groups[effect] }))
    .sort((a, b) => a.drug.localeCompare(b.drug));
}

/** Every drug a gate refused this group, with the gate's own reason.
 *
 *  The direction gate refuses before a group is chosen, so those refusals carry a target and no
 *  effect. The target table is one row per target, checked by a test, so the group is read back
 *  off the target rather than guessed. */
function refused(pd, effect) {
  const effectOf = new Map((pd.targets ?? []).map((row) => [row.target, row.effect]));
  const found = [];
  for (const [drug, reasons] of Object.entries(pd.unclaimed ?? {})) {
    for (const reason of reasons) {
      if ((reason.effect || effectOf.get(reason.target)) === effect) found.push({ drug, ...reason });
    }
  }
  return found.sort((a, b) => a.drug.localeCompare(b.drug));
}

/** How a drug gets into this group, counted off the members rather than written down.
 *
 *  The two heart groups are opposite shapes on purpose and the wording has to keep them apart. QT
 *  is label required, so every member has a label and a target is supporting detail that never
 *  admitted anybody. Conduction takes either, so a target alone is enough and the label is a
 *  second door for drugs whose mechanism nobody wrote down. */
function howYouGetIn(pd, effect, list) {
  const withTarget = list.filter((m) => m.targets.length).length;
  const withoutTarget = list.length - withTarget;
  if (effect === pd.qtEffect) {
    return `Every drug here is in this group because its own FDA label warns about QT. Blocking the `
      + `channel in a dish is not the same as prolonging QT in a person, so a channel annotation `
      + `never admits anybody: ${plural(withTarget, "drug", "drugs")} here also block hERG, and that `
      + "is supporting detail.";
  }
  if (effect === pd.conductionEffect) {
    return `A drug is in this group when it blocks one of the targets below, or when its own label `
      + `says it slows the heart, either on its own. ${plural(withTarget, "drug is", "drugs are")} `
      + `here on the mechanism and ${plural(withoutTarget, "is", "are")} here on the label alone.`;
  }
  return "A drug is in this group when the source files it acting on one of the targets below, in "
    + "the direction the row claims. Nothing else puts a drug here.";
}

/* Why a gate said no, grouped by the gate rather than listed by the drug.
 *
 * The first version printed one paragraph per refused drug, and on the conduction group that was
 * six dihydropyridines saying the same sentence with a different ATC code under it, then four
 * beta-1 agonists saying another sentence four times. 2,800 px to say three things.
 *
 * Worse than long, it was misleading: it read as fourteen separate judgements when it is three
 * rules applied fourteen times, and this project's whole position is that a rule applied to the
 * table beats a hand made decision per drug. Saying the rule once and naming who it caught says
 * what actually happened.
 *
 * The two sourced tissue exclusions stay one per drug, because there the reason really is about
 * that drug and carries its own paper. */
const REASONS = ["direction", "tissue-elsewhere", "clinical", "tissue-opposite", "tissue-absent"];

function ruleFor(why, target, item) {
  if (why === "direction") {
    return `The source files these acting on ${target} the other way round. A direction is not a `
      + "detail: an agonist and an antagonist push opposite ways, so the same target is no reason "
      + "to make the same claim.";
  }
  if (why === "tissue-elsewhere") {
    return `These act on ${target} too, and WHO files each of them outside ${item.wanted}, which `
      + "is the class the paper behind this group is about. The study the claim rests on would "
      + "not have covered them, so the claim does not reach them.";
  }
  if (why === "clinical") {
    return `These act on ${target}, and this group is decided by the label rather than by the `
      + "target. Their own labels do not carry the warning.";
  }
  if (why === "tissue-opposite") {
    return `These act on ${target} in the direction this group claims, and in a person the net `
      + "effect is the reverse of it.";
  }
  return `These act on ${target} in the direction this group claims, but not in the tissue the `
    + "group is about.";
}

/** One rule, the drugs it caught, and the source row behind the target. */
function refusalRule(pd, why, target, items) {
  const box = el("div", "groups-rule");
  box.append(el("h3", null, ruleFor(why, target, items[0])));
  const names = el("ul", "groups-members");
  for (const item of items) {
    const row = el("li");
    row.append(Object.assign(document.createElement("a"), {
      className: "text-link", href: `#molecule?q=${encodeURIComponent(item.drug)}`,
      textContent: title(item.drug),
    }));
    // the code is the whole reason this drug is out, so it belongs beside the name and not in a
    // sentence somewhere above it
    const codes = (item.codes ?? []).join(", ");
    if (codes) row.append(el("span", "groups-aside", ` ${codes}`));
    names.append(row);
  }
  box.append(names);
  // the sourced exclusions carry their own paper, one per drug, because there the reason is
  // genuinely about the drug and not about a class
  for (const item of items) {
    const note = pd.tissue?.[item.drug];
    if (!note) continue;
    const para = el("p");
    para.append(el("strong", null, title(item.drug)));
    para.append(document.createTextNode(` ${note.claim} `));
    if (note.url) para.append(out(note.url, note.source || "The paper"));
    box.append(para);
  }
  const src = el("p", "pd-src");
  src.append(out(items[0].url, `${items[0].name || target}, at the source`));
  box.append(src);
  return box;
}

function memberList(list) {
  // not the chips class: a chip in this app is a role on a drug and means something. These are
  // names, and fifty one pills is a wall rather than a list
  const chips = el("ul", "groups-members");
  for (const item of list) {
    const row = el("li");
    row.append(Object.assign(document.createElement("a"), {
      className: "text-link", href: `#molecule?q=${encodeURIComponent(item.drug)}`,
      textContent: title(item.drug),
    }));
    chips.append(row);
  }
  return chips;
}

function section(heading, ...nodes) {
  const box = el("section", "groups-block");
  box.append(el("h2", null, heading));
  box.append(...nodes);
  return box;
}

/** One group, top to bottom. */
function groupPage(pd, effect) {
  const meta = pd.effects[effect];
  const list = members(pd, effect);
  const no = refused(pd, effect);
  const parts = [];

  byId("groups-title").textContent = `Drugs that ${meta.says}`;
  parts.push(el("p", "groups-lead", `The drugs we hold that ${meta.says}, and the ones a gate kept `
    + `out. ${howYouGetIn(pd, effect, list)}`));

  // our own claim first, because every name below is in the list on the strength of it
  const basis = (pd.targets ?? []).filter((row) => row.effect === effect);
  const rows = el("ul", "groups-basis");
  for (const row of basis) {
    const item = el("li");
    item.append(el("strong", null, row.target));
    item.append(document.createTextNode(` ${row.claim} `));
    item.append(out(row.url, row.source));
    rows.append(item);
  }
  parts.push(section("What we claim the target does, and who says so", rows));

  parts.push(section(`The ${plural(list.length, "drug", "drugs")} we hold`, memberList(list)));

  if (no.length) {
    const rules = [];
    for (const why of REASONS) {
      const mine = no.filter((item) => item.why === why);
      for (const target of [...new Set(mine.map((item) => item.target))]) {
        rules.push(refusalRule(pd, why, target, mine.filter((item) => item.target === target)));
      }
    }
    /* The half no other tool shows. A list of members is a list; a list of members with the
       near misses beside it is an argument, and the near misses are where our own mistakes
       live. Amlodipine is in here because it was in the group for weeks and should not have
       been. */
    parts.push(section(`${plural(no.length, "drug", "drugs")} we kept out, and why`, ...rules));
  }

  const stops = [];
  stops.push(el("p", null, "This group is bounded by a mechanism, not by a risk. It holds the drugs "
    + "that reach this effect by the route the paper above describes, and there are other routes to "
    + "the same effect that our tables cannot see. So a drug being absent from this list is never a "
    + "statement that the drug is safe, and the list is never a list of pairs to avoid."));
  stops.push(el("p", null, "Nor is it a ranking. Nothing here is ordered by how much, because no "
    + "amount is claimed anywhere in this app."));
  const link = el("p", "pd-src");
  link.append(out("https://github.com/DjamelZair/halflife_present/blob/main/docs/PD_TARGETS.md",
                  "Our whole target to effect table, with its sources"));
  stops.push(link);
  parts.push(section("Where this group stops", ...stops));

  const toLab = el("p");
  toLab.append(Object.assign(document.createElement("a"), {
    className: "button-quiet groups-to-lab", href: "#lab", textContent: "Try two of them in the Lab",
  }));
  parts.push(toLab);
  return parts;
}

/** The six, by the organ they act on. */
function indexPage(pd) {
  byId("groups-title").textContent = "Effect groups";
  const parts = [el("p", "groups-lead", "An effect group is a list of drugs that push the same way "
    + "on one part of the body. When two drugs are in the same group, the Lab says so. This is the "
    + "same question asked the other way round: who else is in here, and who did we keep out.")];

  const organs = [...new Set(Object.values(pd.effects).map((e) => e.organ))].sort();
  for (const organ of organs) {
    const cards = el("ul", "groups-index");
    for (const [effect, meta] of Object.entries(pd.effects).sort()) {
      if (meta.organ !== organ) continue;
      const item = el("li");
      const anchor = Object.assign(document.createElement("a"), {
        className: "groups-card", href: `#groups?e=${encodeURIComponent(effect)}`,
      });
      anchor.append(el("h3", null, `Drugs that ${meta.says}`));
      const held = members(pd, effect).length;
      const kept = refused(pd, effect).length;
      anchor.append(el("p", "groups-count",
        `${plural(held, "drug", "drugs")} held` + (kept ? `, ${kept} kept out` : "")));
      item.append(anchor);
      cards.append(item);
    }
    parts.push(section(`In the ${organ}`, cards));
  }
  return parts;
}

/**
 * Draw the browse screen, index or one group.
 *
 * An unknown effect in the address falls back to the index rather than to an empty page, because
 * the address is the only way in here that a person can mistype.
 */
export function renderGroups(pd, effect) {
  const body = byId("groups-body");
  if (!pd?.effects) {
    body.replaceChildren(el("p", "groups-lead", "The effect groups have not loaded yet."));
    return;
  }
  const one = effect && pd.effects[effect] ? effect : null;
  byId("groups-back").hidden = !one;
  body.replaceChildren(...(one ? groupPage(pd, one) : indexPage(pd)));
}
