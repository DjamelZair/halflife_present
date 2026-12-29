"""The bradycardia warning on each drug's own US label: data/conduction_labels.csv. I run this by hand.

    python scripts/update_conduction_labels.py
    python scripts/update_conduction_labels.py --only amiodarone ceritinib brigatinib

Why this exists, and why it is not the same gate as QT even though it reads like it.

The conduction group was decided by target alone: L-type calcium blockade, beta-1 blockade, HCN
blockade, Na/K-ATPase inhibition. That is a good rule and it misses amiodarone completely, because
ChEMBL gives amiodarone exactly one curated mechanism, hERG, and nothing about the sinus node. So
amiodarone and verapamil, which is the pair this whole body effects line of work started from,
returned nothing while every interaction checker in the world returns bradycardia for it.

The label knows. Amiodarone's own label says "Pacerone causes symptomatic bradycardia or sinus arrest
with suppression of escape foci in 2% to 4% of patients", which is a clinical statement from FDA, not
a binding assay. So conduction gains a second way in.

**The asymmetry with QT is deliberate and it must stay.** Write this down, because the two gates look
alike and somebody will eventually tidy them into one.

  * QT is **label required**. A target alone never puts a drug in it. The reason is that hERG binding
    is noisy evidence: plenty of drugs block hERG in a plate and nobody manages them as QT drugs, and
    verapamil is the standing example. The clinic has to confirm the bench.
  * Conduction is **target or label**, either one. The reason is that the bench is not noisy here.
    L-type calcium blockade and beta-1 blockade at the sinus and AV node are textbook, not contested,
    and a drug that does either slows conduction. So the target is already sufficient, and the label
    is an additional route for drugs whose mechanism nobody annotated.

Harmonising those two would either throw away 39 drugs that belong in conduction on their mechanism,
or let hERG binders into the QT group. They are different because the evidence underneath them is
different.

The matcher is the QT matcher's suspicion, inverted in one place and tightened in two.

  * Inverted: the QT matcher throws away a sentence naming a second drug, because a QT warning is a
    claim about one drug. Here the useful sentences are often about a pair. That turned out not to
    matter: requiring the drug to do the causing is strictly better, and it keeps the solo sentences.
  * Tightened, first: the drug has to be the one causing it. A loose rule let in brigatinib, whose
    label says to use caution with "antihypertensive agents that cause bradycardia", where the
    bradycardia belongs to the other agents entirely.
  * Tightened, second: no second drug named in the sentence. A loose rule let in fluvoxamine, on
    "bradycardia has been reported with the coadministration of fluvoxamine and diltiazem". The
    bradycardia there is diltiazem's, and fluvoxamine's part is inhibiting its clearance. That is a
    pharmacokinetic interaction being read as a pharmacodynamic one, which is the single confusion
    this whole project is built to keep apart. Both are pinned as negative tests.

Brand names matter. Labels talk about themselves by brand, and "Pacerone causes symptomatic
bradycardia" has no generic name in it at all, so openfda.brand_name is part of the self-name check.

Known exclusion, decided 24 December 2026: **quinidine stays out.** Its label says "in patients with
the sick sinus syndrome, quinidine has been associated with marked sinus node depression and
bradycardia". Quinidine genuinely is a conduction drug and the next person will wonder why it is
missing, so: that sentence makes a claim about a subpopulation, where the other three make a claim
about the drug. Letting one conditional claim into a set of unconditional ones is how a rule starts
to rot. If quinidine is to come in, it should come in by a target row or by a sentence that is not
conditioned on a disease.
"""

import argparse
import re
import sys
import json
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from halflife import config  # noqa: E402
from halflife.interactions import cyp  # noqa: E402
from halflife.interactions import pd as pd_side  # noqa: E402
from halflife.names import to_inn  # noqa: E402
from scripts.update_qt_labels import (  # noqa: E402
    DAILYMED, DENIES, LEADING_NUMBER, LEADING_SHOUT, label_for, sentences,
)

# the warning sections only. an adverse reaction listed in a table is not a warning, and the QT gate
# draws the same line
SECTIONS = ("boxed_warning", "warnings_and_cautions", "warnings", "precautions", "general_precautions",
            "drug_interactions")

SLOWING = (r"(?:bradycardi\w*|(?:AV|atrioventricular)\s+block|heart\s+block|sinus\s+arrest"
           r"|sinoatrial\s+block|sinus\s+node\s+depression)")
# the drug has to be the one doing it, not a bystander in the sentence
CAUSES = (r"(?:causes?|caused|causing|can\s+cause|may\s+cause|produces?|induces?|results?\s+in"
          r"|leads?\s+to|associated\s+with|potentiates?)")
MENTIONS = re.compile(SLOWING, re.I)

# a drug whose label says it, but on a condition. see the note at the top: these are listed here rather
# than silently dropped, so the reason survives the next person reading the data file
# Three shapes now, each with its own reason, and deliberately a list rather than a rule: the three
# look nothing like one another and a rule covering all of them would be invented rather than found.
# When a fourth arrives, read the three again before reaching for a regex.
EXCLUDED = {"quinidine": "the sentence is conditioned on sick sinus syndrome, so it is a claim about a "
                         "subpopulation rather than about the drug",
            "olanzapine": "the sentence is about orthostatic hypotension and names bradycardia as one "
                          "symptom of it, attributed in the same breath to alpha-1 blockade. A reflex "
                          "response during dose titration is not the drug slowing the sinus and AV node"}


def slowing_sentence(label: dict, drug: str, others: set[str]) -> str:
    """The sentence where this label says THIS drug slows conduction, or an empty string."""
    brands = [b for b in (label.get("openfda", {}).get("brand_name") or []) if len(b) > 3]
    # "Pacerone causes symptomatic bradycardia" never says amiodarone, so the brand counts as the name
    subject = [re.compile(rf"\b{re.escape(n.split()[0])}\b[^.]{{0,40}}\b{CAUSES}\b[^.]{{0,80}}{SLOWING}", re.I)
               for n in [drug, *brands]]
    best, best_score = "", 0
    for weight, section in enumerate(reversed(SECTIONS), 1):
        for sentence in sentences(" ".join(label.get(section) or [])):
            if len(sentence) > 400 or not MENTIONS.search(sentence) or DENIES.search(sentence):
                continue
            if any(re.search(r"\b" + re.escape(o) + r"\b", sentence, re.I) for o in others):
                continue  # names a second drug, so the slowing may well be the other one's
            if not any(pattern.search(sentence) for pattern in subject):
                continue  # the drug is in the sentence but is not the one doing it
            # score rather than take the first, or amiodarone gets attributed to a sentence about fentanyl
            close = 2 if re.search(rf"{SLOWING}", sentence[:90], re.I) else 0
            score = weight + close + (1 if len(sentence) < 200 else 0)
            if score > best_score:
                best, best_score = sentence, score
    return LEADING_SHOUT.sub("", LEADING_NUMBER.sub("", best)).strip()


def main(only: list[str] | None) -> None:
    today = date.today().isoformat()
    everyone = [d for d in cyp.all_drugs() if " and " not in d and d.lower() not in cyp.VAGUE]
    # through pd.py's loader, which reads the Guide to Pharmacology's file as well as ChEMBL's.
    # Reading one file here is how the first agreement check after GtoPdb landed came back at 3
    # again: the six drugs the target route had just gained never had their labels asked for
    extra = set(pd_side.load_targets()["drug"]) - set(everyone)
    everyone += sorted(extra)
    drugs = only or everyone
    others = {d for d in cyp.all_drugs() if " and " not in d and len(d) > 5}
    # which drugs were actually looked at matters as much as which ones matched. The target route and
    # the label route are the only check either one gets, and "they agree" is only a number if we know
    # the drugs where one route spoke and the other was asked and stayed silent. Without this list a
    # silent drug is indistinguishable from a drug openFDA has no single ingredient label for.
    rows, checked, skipped, silent, unreadable = [], 0, [], [], []
    for n, drug in enumerate(drugs, 1):
        label = label_for(drug)
        if not label:
            unreadable.append(to_inn(drug).lower())
        if label:
            checked += 1
            quote = slowing_sentence(label, drug, others - {drug})
            if quote and drug in EXCLUDED:
                skipped.append(drug)
            elif quote:
                set_id = (label.get("openfda", {}).get("spl_set_id") or [label.get("set_id", "")])[0]
                rows.append({"drug": to_inn(drug).lower(), "quote": quote,
                             "label": (label.get("openfda", {}).get("generic_name") or [drug])[0].lower(),
                             "url": DAILYMED + set_id if set_id else "https://open.fda.gov/apis/drug/label/",
                             "retrieved": today})
            else:
                silent.append(to_inn(drug).lower())
        if n % 25 == 0:
            print(f"{n} of {len(drugs)}", flush=True)
    table = pd.DataFrame(rows, columns=["drug", "quote", "label", "url", "retrieved"])
    if only and config.CONDUCTION_LABEL_TABLE.exists():
        kept = pd.read_csv(config.CONDUCTION_LABEL_TABLE, keep_default_na=False)
        table = pd.concat([kept[~kept["drug"].isin([to_inn(d).lower() for d in only])], table])
    table.sort_values("drug").to_csv(config.CONDUCTION_LABEL_TABLE, index=False)
    if not only:  # a partial run would write a partial denominator, which is worse than none
        config.CONDUCTION_CRAWL.parent.mkdir(parents=True, exist_ok=True)
        config.CONDUCTION_CRAWL.write_text(json.dumps(
            {"retrieved": today, "asked": len(drugs), "readable": checked,
             "matched": sorted(r["drug"] for r in rows), "excluded": sorted(skipped),
             "silent": sorted(silent), "unreadable": sorted(unreadable)}, indent=1), encoding="utf-8")
    print(f"\n{len(rows)} of {checked} drugs with a single ingredient label say they slow conduction")
    for r in rows:
        print(f"\n  {r['drug']}\n    {r['quote'][:220]}")
    if skipped:
        print("\nmatched but deliberately left out:")
        for d in skipped:
            print(f"  {d}: {EXCLUDED[d]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args()
    main(args.only)
