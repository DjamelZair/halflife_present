"""The QT warning on each drug's own US label: data/qt_labels.csv. I run this by hand.

    python scripts/update_qt_labels.py
    python scripts/update_qt_labels.py --only verapamil amiodarone citalopram

Why this file exists at all. Blocking hERG in a plate and prolonging QT in a person are not the same claim.
Verapamil blocks hERG on the bench and nobody manages verapamil as a QT drug, so a finding built on the
binding alone would be a false alarm and a pharmacist would catch it in a second. So a drug only joins the
QT group when a clinical source says so, and the clinical source is FDA's own label warning, quoted, with a
link, so he can read the sentence we leaned on and disagree with it.

The matcher is deliberately suspicious. A label saying a drug did not prolong QT also contains the letters
QT, so a negated sentence has to be thrown away or we would flag half the pharmacopoeia.
"""

import argparse
import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from halflife import config  # noqa: E402
from halflife.interactions import cyp  # noqa: E402
from halflife.names import normalise_query, strip_salt, to_inn  # noqa: E402

API = "https://api.fda.gov/drug/label.json"
DAILYMED = "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid="
# newer labels use the first two, older ones put the same warning under precautions. fluconazole is old format
SECTIONS = ("boxed_warning", "warnings_and_cautions", "warnings", "precautions", "general_precautions")

MENTIONS_QT = re.compile(r"\bQT[cC]?\b|torsade", re.I)
# the claim itself. "may prolong the QT interval", "QT prolongation has been reported", "torsades de pointes"
CLAIMS = re.compile(r"prolong|torsade", re.I)
# the same sentence turned on its head. these have to go or a label that clears a drug would convict it
DENIES = re.compile(r"\b(?:did|does|do|was|were|has|have|is|are)\s+not\b|\bno\s+(?:clinically\s+)?"
                    r"(?:significant|meaningful|relevant|apparent|effect|evidence|prolongation|change)\b"
                    r"|\bwithout\s+(?:any\s+)?(?:significant\s+)?(?:effect|prolongation)\b|\bunlikely\b", re.I)
# a label discussing someone else's QT risk, not its own
ABOUT_OTHERS = re.compile(r"\b(?:other|concomitant|coadministered|co-administered|another)\s+"
                          r"(?:drugs?|medicinal products?|agents?|medications?)\b", re.I)

# drugs a label is likely to mention when warning about somebody else's QT risk
QT_FAMOUS = {"quinidine", "pimozide", "cisapride", "sotalol", "amiodarone", "methadone", "erythromycin",
             "moxifloxacin", "haloperidol", "droperidol", "dofetilide", "procainamide", "terfenadine"}

# just the furniture at the front: a section number, or a shouted section name. FDA's own words stay,
# heading included, because "5.2 QT-Prolongation" tells him exactly where in the label this came from
LEADING_NUMBER = re.compile(r"^\s*\d+(?:\.\d+)?\s+")
LEADING_SHOUT = re.compile(r"^(?:[A-Z]{3,}\s+)+")

SENTENCE = re.compile(r"(?<=[.;])\s+")
single = (lambda generic: not re.search(r" and |,|/", (generic or "").lower()))


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE.split(re.sub(r"\s+", " ", text)) if s.strip()]


def qt_sentence(label: dict, drug: str, others: set[str]) -> str:
    """The sentence where this label warns about THIS drug's own QT effect, or an empty string.

    Most QT sentences in a label are about somebody else. Fluconazole's label says quinidine prolongs QT,
    and that is a fact about quinidine. So a sentence counts only when it names this drug and names no
    other, which also throws out the ones about a pair ("fluconazole with amiodarone may increase")."""
    mine = re.compile(r"\b" + re.escape(drug.split()[0]) + r"\b", re.I)
    best, best_score = "", 0
    for weight, section in enumerate(reversed(SECTIONS), 1):
        for sentence in sentences(" ".join(label.get(section) or [])):
            if not MENTIONS_QT.search(sentence) or not CLAIMS.search(sentence):
                continue
            if DENIES.search(sentence) or ABOUT_OTHERS.search(sentence):
                continue
            if len(sentence) > 400 or not mine.search(sentence):
                continue  # a run on paragraph proves nothing, and a sentence about another drug proves less
            if any(re.search(r"\b" + re.escape(o) + r"\b", sentence, re.I) for o in others):
                continue  # names a second drug, so it is about the pair and not about this one
            # a sentence that puts the claim right next to the letters QT beats one that drifts near it
            close = 2 if re.search(r"QT[cC]?[^.]{0,40}prolong|prolong[^.]{0,40}QT[cC]?|torsade", sentence, re.I) else 0
            score = weight + close + (1 if len(sentence) < 200 else 0)
            if score > best_score:
                best, best_score = sentence, score
    return LEADING_SHOUT.sub("", LEADING_NUMBER.sub("", best)).strip()


def label_for(drug: str) -> dict | None:
    wants = normalise_query(drug)
    query = "(" + " ".join(f'openfda.generic_name:"{n}"' for n in wants) + ")"
    try:
        response = requests.get(API, params={"search": query, "limit": 10}, timeout=config.HTTP_TIMEOUT,
                                headers=config.HTTP_HEADERS)
        if not response.ok:
            return None
        results = response.json().get("results", [])
    except requests.RequestException:
        return None
    for r in results:  # one ingredient only, another product's warning is not this drug's
        generic = (r.get("openfda", {}).get("generic_name") or [""])[0].lower()
        if single(generic) and any(n in generic for n in wants):
            return r
    return None


def discover(cap: int = 400) -> list[str]:
    """Generic names whose label mentions QT somewhere in a warning, asked of openFDA directly.

    The QT group is decided by the label, so its universe should come from labels too, not from a list I
    typed. Citalopram is the reason: its label caps the dose because of QT and no source annotates a
    cardiac target for it, so no amount of widening by target would ever reach it. This only decides who
    gets asked. The strict matcher below still decides who gets in."""
    found: set[str] = set()
    for field in ("boxed_warning", "warnings_and_cautions", "warnings", "precautions"):
        for skip in range(0, cap, 100):
            try:
                response = requests.get(API, timeout=config.HTTP_TIMEOUT, headers=config.HTTP_HEADERS,
                                        params={"search": f'{field}:"QT prolongation"', "limit": 100,
                                                "skip": skip})
                if not response.ok:
                    break
                results = response.json().get("results", [])
            except requests.RequestException:
                break
            for r in results:
                generic = (r.get("openfda", {}).get("generic_name") or [""])[0].lower()
                base = strip_salt(generic)
                if base and single(base):
                    found.add(base)
            if len(results) < 100:
                break
    return sorted(found)


def main(only: list[str] | None) -> None:
    today = date.today().isoformat()
    # the whole Lab, not just the FDA table: the drugs the pharmacodynamic side added need a label too,
    # or a QT pair like sotalol and citalopram would silently find nothing
    everyone = [d for d in cyp.all_drugs() if " and " not in d and d.lower() not in cyp.VAGUE]
    if config.PD_TARGET_TABLE.exists():
        extra = set(pd.read_csv(config.PD_TARGET_TABLE, keep_default_na=False)["drug"]) - set(everyone)
        everyone += sorted(extra)
    if not only:
        print("asking openFDA which labels mention QT at all", flush=True)
        asked = [to_inn(n).lower() for n in discover()]
        everyone += sorted(set(asked) - set(everyone))
        print(f"{len(everyone)} drugs to check\n", flush=True)
    drugs = only or everyone
    # every other drug we know the name of, so a sentence about one of them can be spotted and dropped
    others = {d for d in cyp.all_drugs() if " and " not in d and len(d) > 5} | QT_FAMOUS
    rows, checked = [], 0
    for n, drug in enumerate(drugs, 1):
        label = label_for(drug)
        if label:
            checked += 1
            quote = qt_sentence(label, drug, others - {drug})
            if quote:
                set_id = (label.get("openfda", {}).get("spl_set_id") or [label.get("set_id", "")])[0]
                rows.append({"drug": drug, "quote": quote,
                             "label": (label.get("openfda", {}).get("generic_name") or [drug])[0].lower(),
                             "url": DAILYMED + set_id if set_id else "https://open.fda.gov/apis/drug/label/",
                             "retrieved": today})
        if n % 25 == 0:
            print(f"{n} of {len(drugs)}", flush=True)
    table = pd.DataFrame(rows, columns=["drug", "quote", "label", "url", "retrieved"])
    # with --only, replace just those drugs. otherwise a quick check on one drug would throw the rest away
    if only and config.QT_LABEL_TABLE.exists():
        kept = pd.read_csv(config.QT_LABEL_TABLE, keep_default_na=False)
        table = pd.concat([kept[~kept["drug"].isin(only)], table])
    table.sort_values("drug").to_csv(config.QT_LABEL_TABLE, index=False)
    print(f"\n{len(rows)} of {checked} drugs with a single ingredient label warn about QT "
          f"({len(drugs) - checked} have no usable label)")
    for r in rows:
        print(f"\n  {r['drug']}\n    {r['quote'][:220]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args()
    main(args.only)
