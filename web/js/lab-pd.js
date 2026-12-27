// Draws the pharmacodynamic findings under the Lab's PK story.
//
// It is marked as a different kind of thing on purpose. A PK finding is a claim about a concentration and
// has a model behind it. This is a claim about two drugs pushing the same way in one organ, and it has no
// model behind it at all, so it never shows a number and says where every part of it came from.

import { pdFindings, pdKnows, pdUnclaimed, restsOn } from "./pd.js";
import { clearOrgans } from "./organ-card.js";
import { mountScene } from "./organ-views.js";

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
// "an agonist", "a partial agonist". one word of grammar so the sentence reads like a sentence
const aOrAn = (word) => `${"aeiou".includes(word[0]) ? "an" : "a"} ${word}`;

/** One drug's side of a finding: which of its targets put it in this group, and the QT quote if there is one. */
function side(part) {
  const box = el("div", "pd-side");
  /* The drug's name is the way to the drug's own page, which it was not.
     A body finding names two drugs and a pharmacist reading it wants to know what one of them is.
     Both names were plain text, so the only route to a molecule was the search on the Molecule
     screen, which means knowing to go there and typing a name you are already looking at. */
  const heading = el("h4");
  heading.append(Object.assign(document.createElement("a"), {
    className: "text-link", href: `#molecule?q=${encodeURIComponent(part.drug)}`,
    textContent: title(part.drug),
  }));
  box.append(heading);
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

/** The way out of a pair and into the whole group.
 *
 *  The reachability step, answered for the browse screen. This is the route that arrives by itself
 *  every morning: the push lands on a pair, an odd day's pair is a body pair, and a body pair draws
 *  this card. Without a link here, browse would be a screen reached by typing an address, which is
 *  the same failure as a page nothing links to. The count is read off the table rather than written
 *  down, so it cannot go stale. */
function wholeGroup(pd, item) {
  const held = Object.values(pd?.drugs ?? {}).filter((groups) => item.effect in groups).length;
  if (!held) return null;
  const line = el("p", "pd-whole");
  line.append(Object.assign(document.createElement("a"), {
    className: "text-link",
    href: `#groups?e=${encodeURIComponent(item.effect)}`,
    textContent: `All ${held} drugs we hold that ${item.says}`,
  }));
  return line;
}

function finding(pd, item, alone) {
  const card = el("li", "pd-finding");
  // with one finding the section heading above is already this sentence, and saying it twice in
  // two sizes is the same noise the chip was. With two, each card needs its own name again
  if (!alone) card.append(el("h3", null, `Both ${item.says}`));
  if (item.qt) {
    card.append(el("p", "pd-gate", "Blocking the channel in a dish is not the same as prolonging QT in a "
      + "person, so this group needs the drug's own label to say so as well. Both labels below do."));
  } else if (item.labelled && item.sides.some((s) => s.qt)) {
    /* The other gate, and it is the opposite shape, so it needs its own sentence rather than a
       reworded copy of the one above. QT will not take a drug without a label. This group will take
       a drug on its mechanism alone, and the label is a second door for drugs whose mechanism nobody
       wrote down. Amiodarone comes through that door: the only mechanism anyone files for it is hERG,
       which says nothing about the node, while its own label says it causes bradycardia. */
    card.append(el("p", "pd-gate", "A drug is in this group when it blocks one of these targets, or "
      + "when its own label says it slows the heart. Where a label is doing the work, it is quoted "
      + "below."));
  }

  /* The picture of this finding, inside this finding's own card.
   *
   * One scene per finding and never one for the pair, which is the whole reason it sits here rather
   * than at the top of the section. A pair can be in two groups at once, propafenone and sotalol are
   * in both of ours, and a single organ carrying two findings at the same time would be drawing a
   * combined claim we have no source for. Two findings means two cards means two drawings, each
   * saying only what the heading above it says.
   *
   * It goes straight under the heading because it is what the heading claims, and above the two
   * sides because those are the evidence for it. The mount is not awaited: the heart has a glTF to
   * fetch and the words must not wait on a picture. */
  const scene = el("div", "pd-scene");
  card.append(scene);
  mountScene(scene, item.effect, { says: `Both ${item.says}.` }).then((mounted) => {
    if (!mounted) return scene.remove();
    // the pair can change while the glTF is in flight, and then this card is already off the page.
    // without this the scene would keep a WebGL context and a frame for a card nobody can see
    if (!scene.isConnected) return mounted.stop();
    scene.append(mounted.legend());
  });

  const grid = el("div", "pd-grid");
  for (const part of item.sides) grid.append(side(part));
  card.append(grid);

  /* Worth a pharmacist's time and not worth the top of the card. It tells him not to expect a
     dose change, which is a real thing to know, but it says what this is not, and what this is
     belongs first. It used to be the lead sentence under the heading. */
  card.append(el("p", "pd-nochange",
    "Nothing about this changes how much of either drug is in the blood."));

  // after who these two are, the next question is who else, and it had no answer until now
  const whole = wholeGroup(pd, item);
  if (whole) card.append(whole);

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

/** Where a set of findings lands, in words. The table used to be the heart only and the lead said so in
 *  plain text, which went wrong the moment a brain row existed: "both raise the amount of serotonin in the
 *  synapse" sat under "the same part of the heart". The organ comes from the row now, and a pair can land
 *  in two organs at once. */
function whereItLands(found) {
  const organs = [...new Set(found.map((item) => item.organ).filter(Boolean))];
  if (!organs.length) return "the same part of the body";
  if (organs.length === 1) return `the same part of the ${organs[0]}`;
  return `the same parts of the ${organs.join(" and the ")}`;
}

/** What it means that we found nothing, said out loud.
 *
 *  Silence is the failure the clearance heading had, pointing the other way. An empty body section reads as
 *  "nothing to worry about" when all it means is that our effect table has no row for it. The table is tiny
 *  and hand written and it is bounded by mechanism, not by risk, so the absence of a finding is never
 *  evidence of anything and the page has to say that where he would otherwise read reassurance. */
function nothingFound(pd, a, b) {
  const count = Object.keys(pd?.effects ?? {}).length;
  const known = new Set(pd?.known ?? []);
  const missing = [a, b].filter((drug) => !pdKnows(pd, drug) && !known.has(drug?.toLowerCase()));
  if (missing.length) {
    return `Our body effects table has no rows at all for ${missing.join(" or ")}, so there is nothing here `
      + "to compare. That is a gap in our table, not a finding about the pair.";
  }
  /* A fourth silence, and it is not the one above. We do hold source rows for this drug, they are just
     all on targets our effect table says nothing about. Doxepin is the case: its only annotated
     mechanism is the histamine H1 receptor, and we have no row for H1 and are not going to write one.
     "No rows at all" would be untrue of a drug we looked up and found, and it would also hide where the
     gap actually is: not in what we know about the drug, in what we claim about its targets. */
  const unmapped = [a, b].filter((drug) => !pdKnows(pd, drug) && known.has(drug?.toLowerCase()));
  if (unmapped.length) {
    return `We do hold source rows for ${unmapped.join(" and ")}, but every one of them is on a target `
      + `our effect table says nothing about, so no claim comes out of it. That is the edge of our ${count} `
      + "effects rather than a finding about the pair.";
  }
  // the third kind of silence: we do cover the target and still nothing comes out of it. two shapes,
  // and they need different words. the drug acts on it the other way round, which is cabergoline, a D2
  // agonist where the group holds blockade. or the direction is right and the group asks for more than a
  // direction, which is vernakalant: it blocks hERG, and our QT group waits for the label to say so
  const sideways = [a, b].flatMap((drug) => pdUnclaimed(pd, drug).map((row) => ({ drug, ...row })));
  if (sideways.length) {
    const said = sideways
      .map((row) => `${title(row.drug)} acts on the ${row.target} as ${aOrAn(row.action)}.`)
      .join(" ");
    /* The fifth and sixth silences, and the gate they belong to is about where rather than which way.
       Every row in our table is a claim backed by one study, and that study is also the claim's own
       boundary: a drug that would never have appeared in it does not belong in the group it creates.
       The L-type calcium row rests on a paper about the sinus and AV node, so a dihydropyridine that
       works on vessels is out, and WHO already drew that line for us with C08C and C08D. The four
       brain rows rest on PET occupancy measured in a living brain, so domperidone is out, because
       hardly any of it ever gets there.
       Separately worded because "does not act on that tissue" understates debrisoquine, whose net
       effect in a person is the reverse of what the group claims. A pharmacist reading the tissue
       sentence about an adrenergic neurone blocker would think we had missed the point. */
    const tissue = sideways.filter((row) => row.why?.startsWith("tissue-"));
    if (tissue.length === sideways.length) {
      const opposite = tissue.filter((row) => row.why === "tissue-opposite");
      const elsewhere = tissue.filter((row) => row.why !== "tissue-opposite");
      const parts = [];
      for (const row of elsewhere) {
        const note = pd.tissue?.[row.drug];
        parts.push(`${title(row.drug)} does act on the ${row.target}, and in the direction our row `
          + `claims, but not in the tissue the claim is about. `
          + (note ? note.claim
             : `WHO files it as ${row.codes?.join(" and ") || "another class"}, not ${row.wanted}, `
               + "which is WHO's own class for the ones that act there, so our row's evidence would "
               + "never have covered it."));
      }
      for (const row of opposite) {
        const note = pd.tissue?.[row.drug];
        parts.push(`${title(row.drug)} is filed as acting on the ${row.target} in the direction our row `
          + `claims, but what it does in a person is the other way round. `
          + (note ? note.claim : ""));
      }
      return parts.join(" ") + " So there is no finding, and that is the boundary of the study this "
        + "claim rests on rather than a gap in the table.";
    }
    if (sideways.every((row) => row.why === "clinical")) {
      const who = [...new Set(sideways.map((row) => title(row.drug)))];
      const label = who.length === 1 ? `${who[0]} carries no such warning on its own label`
        : `${who.join(" and ")} carry no such warning on their own labels`;
      return `${said} Our table does hold an effect for that target, and the direction matches. But this `
        + "one group is decided by the drug's own FDA label rather than by the channel, because blocking a "
        + `channel in a dish and prolonging QT in a person are different claims. ${label}, so there is no `
        + "finding, and that is our evidence rule rather than a gap in the table.";
    }
    return `${said} Our table does cover that target, but the effect it claims is for blocking it, and the `
      + "source files this action as something else. So there is no finding here, and that is about the "
      + "direction of the action rather than a gap in the table.";
  }
  return `${title(a)} and ${b} are in none of the same effect groups in our table. The table is hand `
    + `written and holds ${count} effects, so what you are reading is a missing row rather than a claim `
    + "that these two do nothing to the body together.";
}

/** Shows the pharmacodynamic findings for a pair, or says plainly why there are none. Returns how many. */
export function showPd(pd, a, b) {
  const section = byId("pd");
  const list = byId("pd-list");
  const none = byId("pd-none");
  const found = a && b ? pdFindings(pd, a, b) : [];
  const alone = found.length === 1;
  list.replaceChildren(...found.map((item) => finding(pd, item, alone)));
  /* The heading is the claim.
   *
   * One finding and the heading is that finding, word for word, because there is nothing to
   * choose between. Two and it cannot be either of them without picking one, and it must not be
   * both joined up, which would be a combined claim we have no source for. So it says the one
   * true thing that covers both, names the organ and the count, and each card below carries its
   * own claim as its own heading.
   *
   * Only written when there is something to head. The section is hidden at zero anyway, but a
   * false sentence sitting in a hidden element waiting for somebody to unhide it is still false. */
  if (found.length) {
    byId("pd-title").textContent = alone
      ? `${title(a)} and ${b} both ${found[0].says}`
      : `${title(a)} and ${b} act on ${whereItLands(found)} in ${found.length} ways`;
  }
  section.hidden = found.length === 0;
  none.hidden = Boolean(found.length) || !a || !b;
  if (!none.hidden) {
    none.textContent = nothingFound(pd, a, b);
    /* The second way in, and the moment it is worth most. A silence about a pair is exactly when
       "what do you hold, then" is the next question, and until now it had no answer on screen.
       The offer is about our coverage and not about this pair, so it reads as a change of
       subject rather than as a softening of the silence. */
    none.append(" ", Object.assign(document.createElement("a"), {
      className: "text-link", href: "#groups",
      textContent: "See the effect groups we do hold",
    }));
  }
  return found.length;
}

export function clearPd() {
  byId("pd").hidden = true;
  byId("pd-none").hidden = true;
  // the scenes go first. replaceChildren would take them off the page and leave a WebGL context and
  // an animation frame running for a card nobody can see any more
  clearOrgans();
  byId("pd-list").replaceChildren();
}
