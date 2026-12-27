// turning what someone typed into a drug in the FDA tables. no page code in here, tests/resolve_check.mjs runs it
//
// exact wins, one partial match resolves by itself, several ask which one, none says so honestly and offers
// the nearest name. "abiratero" is abiraterone, there is nothing else it can be

const clean = (text) => text.trim().toLowerCase().replace(/\s+/g, " ");

// how many single letter edits apart two words are, so "rifampin" can point at "rifampicin"
export function distance(a, b) {
  let row = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const next = [i];
    for (let j = 1; j <= b.length; j++) {
      next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    }
    row = next;
  }
  return row[b.length];
}

// only offer a name that is really close, otherwise "did you mean" is noise
const CLOSE_ENOUGH = (typed) => Math.max(2, Math.floor(typed.length / 3));

export function nearest(typed, drugs) {
  let best = null;
  let bestAt = Infinity;
  for (const drug of drugs) {
    const d = distance(typed, drug.toLowerCase());
    if (d < bestAt) { best = drug; bestAt = d; }
  }
  return bestAt <= CLOSE_ENOUGH(typed) ? best : null;
}

/**
 * What a typed name means.
 * state: empty, exact (drug is set), many (matches is set), none (suggestion may be set).
 */
export function resolveName(typed, drugs, names = {}) {
  const key = clean(typed ?? "");
  if (!key) return { state: "empty", typed: "", inn: "", drug: null, matches: [], suggestion: null };
  const inn = names[key] ?? key; // somebody may still type rifampin, the table says rifampicin
  // every state carries inn as well as typed, because a caller asking an outside list about
  // this name has to ask about the one we looked up, not the one that was keyed in
  const exact = drugs.find((d) => d.toLowerCase() === inn);
  if (exact) return { state: "exact", typed: key, inn, drug: exact, matches: [], suggestion: null };
  // only the start of a name resolves by itself. a letter in the middle is a coincidence, "x" is in
  // oseltamivir carboxylate and nobody typing it meant that
  const starts = drugs.filter((d) => d.toLowerCase().startsWith(inn));
  if (starts.length === 1) return { state: "exact", typed: key, inn, drug: starts[0], matches: [], suggestion: null };
  const matches = starts.length ? starts : drugs.filter((d) => d.toLowerCase().includes(inn));
  if (matches.length) return { state: "many", typed: key, inn, drug: null, matches, suggestion: null };
  return { state: "none", typed: key, inn, drug: null, matches: [], suggestion: nearest(inn, drugs) };
}

/**
 * What to say under the field, or an empty string when there is nothing to say.
 *
 * `inEu` is the one place the authorisation fact is allowed to appear: a name we have never heard
 * of, which EMA's Article 57 extract says is an EU substance. There the honest sentence is about
 * our own coverage rather than about the drug. It never reaches a pair result or a silence.
 */
export function resolveMessage(result, inEu = false) {
  if (result.state === "many") {
    const n = result.matches.length;
    const shown = result.matches.slice(0, 3).join(", ");
    const count = n > 1 ? `${n} drugs match` : "1 drug matches";
    return `${count} "${result.typed}": ${shown}${n > 3 ? " and more" : ""}. Pick one.`;
  }
  if (result.state === "none") {
    // the nearest name is a guess at a typo, and it is the wrong offer for a real drug we simply
    // do not hold: "did you mean fentanyl" under fenprocoumon is worse than saying nothing
    if (inEu) {
      return `"${result.typed}" is authorised in the EU. Our clearance sources are American `
        + "and do not cover it.";
    }
    return `"${result.typed}" is not in the FDA table.` + (result.suggestion ? ` Did you mean ${result.suggestion}?` : "");
  }
  return "";
}

/**
 * Every name one molecule can go by, best first, so a lookup is not lost on a spelling.
 * PubChem calls ciclosporin "Cyclosporin A", and openFDA only knows it as cyclosporine.
 */
export function nameCandidates(name, names = {}) {
  const key = clean(name);
  const out = [key];
  const first = key.split(" ")[0];
  if (first !== key) out.push(first);
  for (const start of [...out]) {
    const inn = names[start];
    if (inn) out.push(inn);
  }
  // and back the other way, every US name that points at the same INN
  for (const inn of [...out]) {
    for (const [us, to] of Object.entries(names)) if (to === inn && !out.includes(us)) out.push(us);
  }
  return [...new Set(out)].filter(Boolean);
}

/** The names the dropdown offers while someone types, best first. */
export function matchList(typed, drugs, limit = 40) {
  const key = clean(typed ?? "");
  if (!key) return drugs.slice(0, limit);
  const starts = drugs.filter((d) => d.toLowerCase().startsWith(key));
  const inside = drugs.filter((d) => !d.toLowerCase().startsWith(key) && d.toLowerCase().includes(key));
  return [...starts, ...inside].slice(0, limit);
}
