// what the story tells for a pair of drugs. no page code in here, tests/lab_story_check.mjs runs it.
// roles only from the FDA tables, the ratio from m12.js, nothing invented

import { aucRatio, checkPair, checkTransporters, sentence, transporterSentence } from "./m12.js";

const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const same = (x, y) => x.toLowerCase() === y.toLowerCase();

function ratioOf(finding, defaults) {
  return aucRatio({
    fm: defaults.fm[finding.victimRole] ?? 0.5,
    iOverKiLiver: defaults.iki[finding.perpetratorRole] ?? 0,
    inductionFold: defaults.induction[finding.perpetratorRole] ?? 1,
  });
}

// the study's own number wins, and only for the pair it belongs to
function studyRatio(brief, finding) {
  const pair = brief?.pair;
  if (typeof pair?.study_ratio !== "number") return null;
  const matches = [pair.a, pair.b].some((d) => same(d, finding.victim)) && [pair.a, pair.b].some((d) => same(d, finding.perpetrator));
  return matches ? pair.study_ratio : null;
}

export function formatNumber(ratio) {
  const fold = ratio >= 1 ? ratio : 1 / ratio;
  const text = fold >= 10 ? String(Math.round(fold)) : fold.toFixed(1);
  return { big: `${text}×`, words: ratio >= 1 ? "higher exposure" : "lower exposure" };
}

function list(names) {
  return names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}` : names[0];
}

function enzymeStory(findings, model, brief) {
  let finding = findings[0];
  for (const f of findings) {
    if (Math.abs(Math.log(ratioOf(f, model.defaults))) > Math.abs(Math.log(ratioOf(finding, model.defaults)))) finding = f;
  }
  const study = studyRatio(brief, finding);
  const ratio = study ?? ratioOf(finding, model.defaults);
  const inhibits = finding.direction === "up";
  const { victim, perpetrator, enzyme, perpetratorRole } = finding;
  const partly = perpetratorRole.startsWith("moderate") || perpetratorRole.startsWith("weak");
  return {
    kind: inhibits ? "inhibit" : "induce",
    victim, perpetrator, target: enzyme, ratio, ratioLabel: study === null ? "illustrative" : "from the study", up: ratio >= 1,
    steps: [
      { title: "Normal", text: `${enzyme} clears ${victim}. Molecules go in, small pieces come out.` },
      inhibits
        ? { title: `${cap(perpetrator)} arrives`, text: `${cap(perpetrator)} ${partly ? "partly blocks" : "blocks"} ${enzyme}. ${cap(victim)} piles up.` }
        : { title: `${cap(perpetrator)} arrives`, text: `${cap(perpetrator)} makes the body build more ${enzyme}. ${cap(victim)} clears faster.` },
      { title: "The result", text: `More ${victim} in the blood.`.replace("More", inhibits ? "More" : "Less") },
    ],
  };
}

function transporterStory(findings, model) {
  const finding = findings[0];
  const door = finding.transporters.find((t) => model.organs?.[t]) ?? finding.transporters[0];
  const place = model.organs?.[door] ?? { organ: "body", other: "Out" };
  const names = list(finding.transporters);
  const { victim, perpetrator } = finding;
  return {
    kind: "transporter",
    victim, perpetrator, target: door, targets: finding.transporters, organ: place.organ, other: place.other,
    ratio: null, ratioLabel: null, up: true,
    steps: [
      { title: "Normal", text: `${door} is a door in the ${place.organ} wall. ${cap(victim)} leaves the blood through it.` },
      { title: `${cap(perpetrator)} arrives`, text: `${cap(perpetrator)} closes the door${finding.transporters.length > 1 ? `s: ${names}` : ""}. ${cap(victim)} stays in the blood.` },
      { title: "The result", text: `${cap(victim)} in the blood can be higher.` },
    ],
  };
}

// every gate a drug touches, enzymes and transporters together, with the kind of role it plays there
export function gatesOf(cyp, drug, model) {
  const key = drug.toLowerCase();
  const kind = (role) => {
    if (model.roles.substrate.includes(role) || role === "substrate") return "substrate";
    return role.endsWith("inhibitor") ? "inhibitor" : "inducer";
  };
  return [
    ...cyp.rows.filter((r) => r.drug.toLowerCase() === key).map((r) => ({ target: r.enzyme, role: r.role, kind: kind(r.role), weak: r.role.startsWith("weak"), note: r.note ?? "" })),
    ...cyp.transporters.filter((r) => r.drug.toLowerCase() === key).map((r) => ({ target: r.transporter, role: r.role, kind: kind(r.role), weak: false, note: r.note ?? "" })),
  ];
}

/**
 * Why a pair has no PK finding. Three different answers and they are not the same thing:
 *   apart     the two never touch the same enzyme or transporter at all
 *   same-role they do share one, but both act on it the same way, so there is no victim and no perpetrator
 *   weak      one is a substrate and the other does act on it, but FDA calls that effect weak
 * Only called when checkPair and checkTransporters found nothing.
 */
export function buildNoFinding({ cyp, model, a, b }) {
  const gates = { a: gatesOf(cyp, a, model), b: gatesOf(cyp, b, model) };
  const inTable = { a: gates.a.length > 0, b: gates.b.length > 0 };
  const names = [...new Set(gates.a.map((g) => g.target))].filter((t) => gates.b.some((g) => g.target === t));
  const shared = names.map((target) => ({
    target,
    a: gates.a.filter((g) => g.target === target),
    b: gates.b.filter((g) => g.target === target),
  }));
  // a substrate on one side and something acting on it from the other, where FDA's own category is weak
  const weak = shared.filter(({ a: ga, b: gb }) => [[ga, gb], [gb, ga]].some(([victim, perp]) =>
    victim.some((g) => g.kind === "substrate") && perp.some((g) => g.kind !== "substrate" && g.weak)));
  const reason = !shared.length ? "apart" : weak.length ? "weak" : "same-role";
  const sorted = [...names].sort();
  return { reason, drugs: { a, b }, gates, shared, weak, inTable, sharedNames: sorted.length ? list(sorted) : "" };
}

/* Rank 3 on every clearance answer: one sentence, always on screen, saying where the
   tables under it stop.
   It is deliberately short and deliberately first, because the long version of the same thing used
   to be four paragraphs printed after the finding at the weight of the finding, and nobody reads a
   bound they have to wade to. Two facts and one instruction for reading a silence, nothing else.

   No number in it. The counts move with every FDA rebuild and they live in boundaryLine, which is
   built from the table at build time and now sits behind the disclosure where there is room. */
export const CLEARANCE_BOUNDARY = "These enzyme and transporter tables are built from the drugs "
  + "FDA uses as clinical examples, not from every drug a CYP clears, and both of them stop at the "
  + "US market. Nothing here is a clean bill of health.";

// these are the only pair links that are on screen every single morning, so between them they have
// to reach every answer the Lab can give. A crawl on 27 December found the first three are all
// kinetic findings, which left the three silences and the body side reachable only by already
// knowing what to type. The last three are each here for a shape rather than for flavour:
// bisoprolol and diltiazem share no enzyme and both slow conduction, amiodarone and verapamil share
// two and act on them the same way, carbamazepine and warfarin meet only in FDA's weak category.
// test_every_answer_shape_is_reachable_without_typing_a_pair checks the coverage, not the list
export const EXAMPLES = [["ceritinib", "rivaroxaban"], ["rifampicin", "midazolam"], ["probenecid", "methotrexate"],
                  ["bisoprolol", "diltiazem"], ["amiodarone", "verapamil"], ["carbamazepine", "warfarin"]];

/** The examples minus the pair already on screen, which used to be in its own list of suggestions. */
export function examplePairs(onA, onB) {
  const here = `${onA}|${onB}`;
  return EXAMPLES.filter(([a, b]) => `${a}|${b}` !== here && `${b}|${a}` !== here);
}

// the FDA tables are examples, never a full list. this line goes under every one of the three answers
export const EXAMPLES_LINE = "The FDA table holds examples, not every drug, so this does not rule out an interaction.";
// a weak role is in the table because a pharmacist wants to see it, but it never makes a finding here
export const WEAK_LINE = "A role marked weak is FDA's own lowest category. It stays in the table because it is "
  + "worth knowing, but the lab never builds a finding on it.";

/* Why this lab says nothing where a commercial checker says something, in its own words and on screen.
 *
 * FDA's table lists substrates in two strengths, sensitive and moderate sensitive, and has no plain
 * "substrate" category at all. So a drug can be metabolised by an enzyme we cover and still not be in
 * that column, and then it can never be the victim here however many inhibitors it meets. Amiodarone is
 * exactly that: CYP3A4 makes desethylamiodarone out of it, it is not a sensitive substrate, and the
 * model therefore has nobody to apply a ratio to.
 *
 * That is a boundary rather than a bug, but it is invisible from outside, and the first time he puts
 * this next to a checker that answers he will reasonably decide the app is broken. The numbers come
 * from the table at build time, because typed into this sentence they would be wrong the first time
 * the FDA rebuild adds a row. */
export function boundaryLine(victimless) {
  if (!victimless?.sharedPairs) return "";
  return `FDA's table only lists the substrates whose levels move a lot, its sensitive and moderate `
    + `sensitive ones. A drug can be broken down by an enzyme here and still not be in that column, and `
    + `then it can never be the victim: ${victimless.neverVictim} of the ${victimless.drugs} drugs in `
    + `the table are in that position, and ${victimless.noVictimPercent}% of the pairs that share an `
    + `enzyme have no victim for this reason. A commercial checker will often answer where this lab `
    + `does not, and that is this boundary rather than a disagreement about the drugs.`;
}

export function noFindingWords(result) {
  const { a, b } = result.drugs;
  // a drug the FDA table has never heard of. saying "they never meet" would be a claim we cannot make,
  // the table simply has no row for it. the Lab knows drugs from the pharmacodynamic side too now
  if (!result.inTable.a || !result.inTable.b) {
    const missing = !result.inTable.a && !result.inTable.b ? `Neither ${a} nor ${b} is`
      : `${cap(!result.inTable.a ? a : b)} is not`;
    return {
      title: "Nothing here from the FDA table",
      lead: `${missing} in FDA's example table, so this lab has nothing to say about how these two are `
        + "cleared. That is missing data, not a clean bill of health.",
      // no direction claimed: lab.js orders the two kinds by what was found, so "below" was only
      // true on the days nothing was found
      hint: "Anything they do to each other in the body rather than in the liver is on this page.",
    };
  }
  if (result.reason === "apart") {
    return {
      // "they never meet" on its own was a claim about the whole pair, and it is only ever a claim about
      // clearance. 98% of the pharmacodynamic findings sit on a page that led with it, so the heading said
      // the opposite of the finding further down. it is scoped to clearance now, in both the title and the
      // lead, and lab.js puts the pointer to the body side right under it
      title: "They never meet in how they are cleared",
      lead: `The FDA table gives ${a} and ${b} no enzyme or transporter in common, so there is no place where one `
        + "can change how much of the other is in the blood.",
      hint: "",
    };
  }
  if (result.reason === "weak") {
    const names = list(result.weak.map((s) => s.target).sort());
    return {
      title: "They meet, but only weakly",
      lead: `${cap(a)} and ${b} both act on ${names}, one as a substrate and the other on top of it, but FDA puts `
        + "that effect in its weak category.",
      hint: WEAK_LINE,
    };
  }
  return {
    title: "They meet, but in the same role",
    lead: `${cap(a)} and ${b} both act on ${result.sharedNames}, and both in the same role, so neither one is the `
      + "substrate the other works on. With no victim and no perpetrator there is no ratio to work out.",
    hint: "Two drugs can still add up through what they do in the body rather than how they are cleared.",
  };
}

// null when the FDA tables link nothing for this pair
export function buildStory({ cyp, model, a, b, brief }) {
  const findings = checkPair(cyp.rows, a, b, model.roles);
  const transporters = checkTransporters(cyp.transporters, a, b);
  if (!findings.length && !transporters.length) return null;
  const story = findings.length ? enzymeStory(findings, model, brief) : transporterStory(transporters, model);
  const short = (f) => transporterSentence({ ...f, note: "", victimNote: "" });
  story.sentences = [...findings.map(sentence), ...transporters.map(short)].map(cap);
  story.notes = transporters.flatMap((f) => [f.note && `FDA note on ${f.perpetrator}: ${f.note}`, f.victimNote && `FDA note on ${f.victim}: ${f.victimNote}`]).filter(Boolean);
  story.number = story.ratio === null ? null : formatNumber(story.ratio);
  return story;
}
