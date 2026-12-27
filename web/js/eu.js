/**
 * Is a typed name an EU authorised substance?
 *
 * EMA's Article 57 extract, folded to active moieties by scripts/update_ema_products.py. It is
 * loaded only when a name fails to resolve, which is rare, so the usual visit never pays for it.
 *
 * **This answers one question in one place**: when the Lab has never heard of a drug at all, it
 * can say the true thing (our clearance sources are American and do not reach this one) instead
 * of the thing that sounds like a verdict on the drug. It is a statement about our coverage.
 * It never appears beside a pair result and never softens a silence, because a marketing
 * authorisation is not evidence that an interaction exists.
 *
 * **Absence is never a claim.** A name missing from the set means this extract did not yield it,
 * not that the drug is unauthorised. The list has holes by construction, spellings and salts
 * among them, and a hole costs us the better sentence and nothing else.
 */
let loading = null;
let names = null;   // the EU spellings, as EMA writes them
let keyed = null;   // folded key -> the EU spelling it came from

/**
 * ph and f are the same letter across this border. The Netherlands writes fenprocoumon,
 * fenytoine and fenobarbital where English writes phen-, and he dispenses the first of those
 * daily. It is systematic, so it is folded rather than special cased, and folded on both sides
 * so it works whichever spelling is typed. Measured on the current extract: it makes **238** EU
 * substances reachable from their Dutch spelling, morfine, buprenorfine, methylfenidate,
 * cyclofosfamide and difenhydramine among them, and collides exactly two pairs, both of which
 * are the same substance twice (alpha and alfa tocopheryl, sulphate and sulfate). So it loses
 * nothing.
 *
 * It does not reach the other Dutch endings, -ine for -in, -zuur for acid, oo for o:
 * ciprofloxacine, mycofenolzuur, chloorfenamine and fenytoine are all still misses. That is a
 * second systematic difference and it is not this one.
 */
export function euKey(name) { return name.trim().toLowerCase().replace(/ph/g, "f"); }

/** The set, or null while it has never been asked for or the fetch failed. */
export function euNames() { return names; }

/** The EU spelling of a typed name, or null. Null is never a claim that it is unauthorised. */
export function euMatch(typed) {
  if (!keyed || !typed) return null;
  return keyed.get(euKey(typed)) ?? null;
}

/** Load it once, on the first name we cannot place. Resolves to the set, or null if it failed. */
export function loadEu() {
  if (names) return Promise.resolve(names);
  if (!loading) {
    loading = fetch("data/eu_authorised.json")
      .then((answer) => (answer.ok ? answer.json() : null))
      .then((list) => {
        if (!list) return null;
        names = new Set(list);
        keyed = new Map(list.map((n) => [euKey(n), n]));
        return names;
      })
      // a missing file must never break the field. the message just stays the plainer one
      .catch(() => null);
  }
  return loading;
}
