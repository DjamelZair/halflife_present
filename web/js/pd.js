// The pharmacodynamic side: two drugs pushing the same way on the same part of the body.
//
// This holds no pharmacology of its own. Which targets a drug acts on, what a target does to an organ and
// whether a drug is allowed into the QT group are all decided in python and arrive in data/pd.json. All
// this file does is intersect two drugs' effect groups and hand the words to the view.
//
// Nothing here is ever a number. A PK interaction has a ratio because there is a model behind it. An added
// effect in an organ has no model we could stand behind, so it never gets one.

/** The findings for a pair. One per effect group both drugs are in, empty when they share none. */
export function pdFindings(pd, a, b) {
  if (!pd?.drugs) return [];
  const first = pd.drugs[a?.toLowerCase()] ?? {};
  const second = pd.drugs[b?.toLowerCase()] ?? {};
  return Object.keys(first)
    .filter((effect) => second[effect])
    .sort()
    .map((effect) => {
      const used = new Set([...first[effect], ...second[effect]].map((t) => t.target));
      /* The QT label belongs to the QT finding and to no other.
         It was attached to every side of every finding, so a pair in the serotonin group where one
         drug happens to carry a QT warning printed that warning inside the serotonin card, under a
         heading about serotonin and above a drawing of a synapse. Nothing said it was a separate
         matter, so the card read as though QT were part of this finding. restsOn already knew
         better and never listed the label as a source unless the finding was the QT one, and two
         halves of the same card disagreeing is how this was found: the card was showing evidence
         that its own sources line refused to claim. */
      /* Conduction has a label half too now, and it obeys the same rule for the same reason: the
         table it comes from is picked by the effect, so a card can only ever show the label that
         belongs to it. The two gates are not the same shape underneath, though. QT requires the
         label and conduction merely accepts it, which is why a conduction side can carry a quote,
         a target row, or both, while a QT side without a quote cannot exist. */
      const qtFinding = effect === pd.qtEffect;
      const labels = qtFinding ? pd.qt : effect === pd.conductionEffect ? pd.conduction : null;
      const labelFor = (drug) => labels?.[drug?.toLowerCase()] ?? null;
      return {
        effect,
        says: pd.effects[effect]?.says ?? "",
        organ: pd.effects[effect]?.organ ?? "",
        // only the rows of our own target table this finding actually leans on. showing the whole group
        // would pad it with targets neither drug touches, and then he has to pick out which ones count
        basis: (pd.targets ?? []).filter((t) => t.effect === effect && used.has(t.target)),
        qt: qtFinding,
        labelled: Boolean(labels),
        sides: [
          { drug: a, targets: first[effect], qt: labelFor(a) },
          { drug: b, targets: second[effect], qt: labelFor(b) },
        ],
      };
    });
}

const has = (bag, drug) => Boolean(bag && drug && Object.prototype.hasOwnProperty.call(bag, drug.toLowerCase()));

/** Does this drug appear in the pharmacodynamic data at all? "No targets" and "not in the table" differ. */
export function pdKnows(pd, drug) {
  return has(pd?.drugs, drug) || has(pd?.unclaimed, drug);
}

/** The targets we cover that this drug acts on in a direction no row claims an effect for.
 *
 *  A third kind of silence, and it deserves its own words. Cabergoline is a D2 agonist and the D2 group
 *  holds blockade, so there is no finding, and that is a statement about direction rather than a gap in
 *  the table. Saying "no rows at all" there would be untrue: the row exists and it points the other way. */
export function pdUnclaimed(pd, drug) {
  return has(pd?.unclaimed, drug) ? pd.unclaimed[drug.toLowerCase()] : [];
}

/** One line naming every source a finding rests on, so he never has to guess where a claim came from. */
export function restsOn(finding) {
  const targets = [...new Set(finding.sides.flatMap((s) => (s.targets ?? []).map((t) => t.source)))];
  const parts = [];
  if (targets.length) parts.push(`${targets.join(" and ")} for which target each drug acts on`);
  if (finding.basis.length) {
    parts.push(`the papers in our target table for what that target does to the ${finding.organ || "body"}`);
  }
  if (finding.labelled) {
    const named = finding.sides.filter((s) => s.qt).map((s) => s.drug);
    const many = named.length > 1;
    const what = finding.qt ? "the QT warning itself"
      : `saying so in ${many ? "their" : "its"} own words`;
    if (named.length) {
      parts.push(`the FDA ${many ? "labels" : "label"} of ${named.join(" and ")} for ${what}`);
    }
  }
  return parts.length ? `This rests on ${parts.join(", ")}.` : "";
}
