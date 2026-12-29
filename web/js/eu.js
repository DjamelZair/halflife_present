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
 * Three character folds, because Dutch and English spell the same substance differently in three
 * regular ways. None of them is a translation: each is a letter, folded on both sides, so it
 * works whichever spelling is typed.
 *
 * **ph for f.** The Netherlands writes fenprocoumon, fenobarbital and morfine, and the first is
 * the standard vitamin K antagonist there, dispensed daily. 238 EU substances are spelled with
 * ph and become reachable from their Dutch spelling.
 *
 * **The final e.** It falls on one side or the other and the direction is not predictable:
 * ciprofloxacine for ciprofloxacin and metformine for metformin, but also omeprazol for
 * omeprazole and prednisolon for prednisolone. Dropping it from both ends is direction free.
 * 1,543 of the 4,339 EU substances end in one.
 *
 * **oo for o.** Dutch doubles the vowel in chloor and broom: chlooramfenicol, broomhexine,
 * chloorfenamine. 51 EU substances start chlor or brom.
 *
 * Measured together on revision 92: the three fold 4,339 names onto 4,335 keys, so they collide
 * **four** pairs, and every one is a substance written twice (alpha and alfa tocopheryl, sulphate
 * and sulfate, albendazol and albendazole, leuprorelin and leuproreline). The last two are what
 * the final e added, and oo added none at all. Against a list of 102 Dutch spellings the two new
 * folds reach 33 that ph and f alone did not, omeprazol, pantoprazol, fluconazol, atorvastatine,
 * metformine, prednisolon, dexamethason, ciprofloxacine, amoxicilline and vancomycine among them.
 *
 * **What is deliberately not folded: -zuur for acid, and -aat for -ate.** Mycofenolzuur is
 * mycophenolic acid and clavulaanzuur is clavulanic acid, which is a word translated rather than
 * a letter changed, and that is a different kind of change. Those stay misses and are pinned as
 * misses in the test, so closing them is a decision rather than a drift.
 */
export function euKey(name) {
  return name.trim().toLowerCase()
    .replace(/ph/g, "f")
    .replace(/oo/g, "o")
    .replace(/e$/, "");
}

/**
 * The salt and hydrate words a substance name carries, stripped from both ends.
 *
 * **This list is a copy, and the copy is on purpose.** The same words are in
 * `scripts/update_ema_products.py`, which folds EMA's extract to moieties when the table is
 * built, and this one folds a name the browser is holding in its hand. Two copies with a test
 * comparing them is fine; two copies without one is how the atom fallback colours rotted, so
 * `test_the_salt_words_are_the_same_list_in_the_browser_as_in_the_pipeline` reads both files.
 *
 * It is used on the query side only. The EU table is already folded to moieties, so stripping a
 * salt word off something we are looking **up** widens the match, and stripping one off the
 * table would not: that asymmetry is why `euKey` is left exactly as it is and why no new
 * collision can come out of this.
 */
export const SALT_WORDS = new Set(`hydrochloride chloride hydrobromide bromide hydroiodide iodide sulfate sulphate bisulfate hemisulfate nitrate phosphate diphosphate acetate trifluoroacetate maleate fumarate succinate tartrate bitartrate citrate malate mandelate lactate gluconate glucuronate besilate besylate mesilate mesylate tosilate tosylate esilate esylate camsilate camsylate napadisilate pamoate embonate oxalate benzoate salicylate stearate palmitate laurate valerate propionate dipropionate butyrate caproate decanoate enantate enanthate undecylenate undecanoate hexanoate octanoate sodium potassium calcium magnesium lithium zinc aluminium meglumine lysine arginine trometamol tromethamine diolamine olamine ethanolamine benzathine procaine hippurate xinafoate furoate aceponate acetonide pivalate nicotinate orotate aspartate glutamate adipate carbonate bicarbonate borate silicate thiocyanate saccharinate`.split(/\s+/));

export const HYDRATE_WORDS = new Set(`anhydrous monohydrate dihydrate trihydrate tetrahydrate pentahydrate hemihydrate sesquihydrate hydrate hydrated micronised micronized monobasic dibasic racemic ph.eur eur ph usp bp`.split(/\s+/));

/** A name with its salt and hydrate words taken off both ends, the way the EMA script does it. */
export function foldSalts(name) {
  const words = (name ?? "").replace(/\./g, " ").toLowerCase().split(/\s+/).filter(Boolean);
  while (words.length > 1 && (SALT_WORDS.has(words.at(-1)) || HYDRATE_WORDS.has(words.at(-1)))) words.pop();
  while (words.length > 1 && SALT_WORDS.has(words[0])) words.shift();
  return words.join(" ");
}

/** The set, or null while it has never been asked for or the fetch failed. */
export function euNames() { return names; }

/** The EU spelling of a typed name, or null. Null is never a claim that it is unauthorised. */
export function euMatch(typed) {
  if (!keyed || !typed) return null;
  return keyed.get(euKey(typed)) ?? null;
}

/** The same question with the salt words taken off first, for a name we did not type ourselves. */
export function euMatchFolded(name) {
  return euMatch(name) ?? euMatch(foldSalts(name));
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
