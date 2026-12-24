"""ATC codes for every drug the Lab can offer, for its pickers: data/atc_reference.csv. I run this by hand now and then.

    python scripts/update_atc.py              # ask about every drug
    python scripts/update_atc.py --gaps-only  # keep what we have, only ask about drugs with no code yet

Same chain as the molecule screen: ChEMBL, then EMA, then the WHO index, then NLM. WHO wants ten seconds
between requests, so a full run takes a while and --gaps-only is the one I normally want after an FDA rebuild.
A drug none of the four know keeps no row at all. No code found, no field, the app never says a code does not exist.
"""

import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from halflife import config  # noqa: E402
from halflife.interactions import cyp  # noqa: E402
from halflife.interactions import pd as pd_side  # noqa: E402
from halflife.molecules import drug_info, who_atc  # noqa: E402
from halflife.sources import ema  # noqa: E402


def _try(ask, drug):
    """None means nobody could be asked, which is not the same as an empty answer."""
    try:
        return list(ask(drug))
    except Exception as e:
        print(f"  {drug}: {type(e).__name__} {e}", flush=True)
        return None


def codes_for(drug: str, medicines: list[dict]) -> tuple[list[str], str, str]:
    """The codes, where they came from, and a note when a source knew the drug but not a full code."""
    molecule = _try(lambda d: (drug_info.find_molecule(d) or {}).get("atc_classifications") or [], drug)
    if molecule:
        return molecule, "ChEMBL", ""
    found = _try(lambda d: drug_info.ema_atc_codes(drug_info.ema_row(d, medicines)), drug)
    if found:
        return found, "EMA", ""
    entries = who_atc.lookup(drug)  # never raises, None when WHO could not be asked
    if entries:
        return [e["code"] for e in entries], "WHO ATC index", ""
    nlm = _try(drug_info.nlm_atc, drug) or []
    full = [e["code"] for e in nlm if len(e["code"]) == 7]
    if full:
        return full, "NLM", ""
    # RxClass knows the level 4 class but RxNorm has no code for the substance. A class is not a substance
    # code, so it does not go in the table, but it is worth saying out loud
    return [], "", f"NLM only has the level 4 class {nlm[0]['code']}" if nlm else ""


def main(gaps_only: bool = False) -> None:
    medicines = ema.medicines()
    today = date.today().isoformat()
    have = {}
    if gaps_only and config.ATC_TABLE.exists():
        old = pd.read_csv(config.ATC_TABLE)
        have = {d: g for d, g in old.groupby("drug")}
    # the FDA tables plus the whole pharmacodynamic universe, which is the part that was missing.
    # this walked cyp.all_drugs() only, so the Lab's picker outgrew the ATC table without anything
    # noticing: 136 of 354 drugs had no code, and every L-type calcium drug with one was in the FDA
    # table while every one without was not. That matters now a rule depends on the code: amlodipine
    # would have been kept out of the conduction group by a hole rather than by WHO's own C08C/C08D
    # distinction, which is the right answer for the wrong reason and breaks the day the hole is filled
    universe = set(pd_side.table_json()["known"]) | set(pd_side.table_json()["unclaimed"])
    drugs = sorted({d for d in list(cyp.all_drugs()) + sorted(universe)
                    if " and " not in d and d.lower() not in cyp.VAGUE})
    rows, nothing, notes = [], [], []
    for n, drug in enumerate(drugs, 1):
        if drug in have:
            rows += have[drug].to_dict("records")
            continue
        codes, source, note = codes_for(drug, medicines)
        rows += [{"drug": drug, "atc": code, "source": f"{source} (retrieved {today})"} for code in codes]
        if not codes:
            nothing.append(drug)
        if note:
            notes.append(f"{drug}: {note}")
        if n % 20 == 0:
            print(f"{n} of {len(drugs)}", flush=True)
    pd.DataFrame(rows).sort_values(["drug", "atc"]).to_csv(config.ATC_TABLE, index=False)
    print(f"\n{len({r['drug'] for r in rows})} of {len(drugs)} drugs have an ATC code, {len(rows)} codes")
    if notes:
        print("\nA class but no substance code:\n  " + "\n  ".join(notes))
    if nothing:
        print(f"\nNo code from ChEMBL, EMA, WHO or NLM ({len(nothing)}), these keep no row:\n  " + "\n  ".join(nothing))


if __name__ == "__main__":
    main("--gaps-only" in sys.argv)
