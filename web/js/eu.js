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
let names = null;

/** The set, or null while it has never been asked for or the fetch failed. */
export function euNames() { return names; }

/** Load it once, on the first name we cannot place. Resolves to the set, or null if it failed. */
export function loadEu() {
  if (names) return Promise.resolve(names);
  if (!loading) {
    loading = fetch("data/eu_authorised.json")
      .then((answer) => (answer.ok ? answer.json() : null))
      .then((list) => { names = list ? new Set(list) : null; return names; })
      // a missing file must never break the field. the message just stays the plainer one
      .catch(() => null);
  }
  return loading;
}
