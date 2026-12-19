// the Drug Interactions section of the US label, through openFDA. FDA's own words, quoted, never ours.
//
// this is kept apart from the FDA example table on purpose. The table is a short list of examples with a role
// per enzyme, the label is prose about one product and it is the US one, not the SmPC a Dutch pharmacist reads.

import { nameCandidates } from "./resolve.js";

const API = "https://api.fda.gov/drug/label.json";
const DAILYMED = "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=";
const MAX_CHARS = 420;

// the section opens with its own number and heading, and FDA sprinkles cross references like ( 7.2 , 7.3 )
const HEADING = /^\s*\d+(\.\d+)?\s+DRUG\s+INTERACTIONS\s*/i;
const CROSS_REFERENCE = /\(\s*\d+(\.\d+)?(\s*,\s*\d+(\.\d+)?)*\s*\)/g;

// a label for one ingredient only. an oxycodone and paracetamol label is not paracetamol's label
const single = (generic = "") => !/ and |,|\//.test(generic.toLowerCase());

export function tidy(text) {
  const clean = text.replace(HEADING, "").replace(CROSS_REFERENCE, " ").replace(/\s+/g, " ").trim();
  if (clean.length <= MAX_CHARS) return clean;
  // cut on a sentence end, never mid sentence, and say that there is more
  const cut = clean.slice(0, MAX_CHARS);
  const stop = Math.max(cut.lastIndexOf(". "), cut.lastIndexOf("; "));
  return `${(stop > 80 ? cut.slice(0, stop + 1) : cut).trim()} […]`;
}

/** The label's interactions section for a drug. Three answers, because they are not the same thing:
 *  the text, {reason: "combination"} when the only labels are combination products, or null for nothing
 *  at all. A drug that simply shows nothing looks like a bug, so the middle case gets said out loud. */
export async function labelInteractions(drug, names = {}) {
  // openFDA only knows US names, so paracetamol has to be asked for as acetaminophen
  const wants = nameCandidates(drug, names);
  const query = `(${wants.map((n) => `openfda.generic_name:"${n}"`).join(" ")}) AND _exists_:drug_interactions`;
  let data;
  try {
    const response = await fetch(`${API}?search=${encodeURIComponent(query)}&limit=10`);
    if (!response.ok) return null; // 404 is openFDA's way of saying nothing matched
    data = await response.json();
  } catch (e) {
    return null; // offline, or openFDA is having a day. the rest of the screen carries on
  }
  // only a label for this one drug. when every label openFDA has is a combination product, say nothing:
  // the interactions section of an oxycodone and paracetamol label is not paracetamol's
  const hit = (data?.results ?? []).find((r) => {
    const generic = (r.openfda?.generic_name?.[0] ?? "").toLowerCase();
    return single(generic) && wants.some((n) => generic.includes(n));
  });
  const text = hit?.drug_interactions?.join(" ");
  // openFDA had labels, every one of them a combination product. paracetamol is the case: hundreds of
  // labels, all of them with something else in the box
  if (!text) return (data?.results ?? []).length ? { reason: "combination" } : null;
  const setId = hit.openfda?.spl_set_id?.[0] ?? hit.set_id;
  return {
    text: tidy(text),
    generic: (hit.openfda?.generic_name?.[0] ?? drug).toLowerCase(),
    url: setId ? DAILYMED + setId : "https://open.fda.gov/apis/drug/label/",
    effective: hit.effective_time ? hit.effective_time.replace(/^(\d{4})(\d{2})(\d{2})$/, "$1-$2-$3") : "",
  };
}
