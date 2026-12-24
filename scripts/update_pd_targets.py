"""Which targets each drug in the FDA tables acts on: data/pd_targets.csv. I run this by hand.

    python scripts/update_pd_targets.py                  # ChEMBL, the source we can reach today
    python scripts/update_pd_targets.py --source gtopdb  # the Guide to Pharmacology, needs a key

The source sits behind one function so it can be swapped without touching anything else. Each source writes
the same five columns and labels every row with its own name, so a cache built from two sources stays
separable, which is also what the Guide to Pharmacology licence asks for.

Only curated mechanism of action goes in here, never a binding assay. A drug binds plenty of things in a
plate that it never touches at a normal dose, and verapamil on hERG is the example that would bite us.
"""

import argparse
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from halflife import config  # noqa: E402
from halflife.interactions import cyp  # noqa: E402
from halflife.interactions import pd as pd_side  # noqa: E402
from halflife.molecules import drug_info  # noqa: E402
from halflife.names import strip_salt, to_inn  # noqa: E402

CHEMBL_TARGET_PAGE = "https://www.ebi.ac.uk/chembl/explore/target/{id}"


def from_chembl(drug: str) -> list[dict]:
    """ChEMBL's curated mechanism of action, which is a claim about the drug, not about a plate."""
    molecule = drug_info.find_molecule(drug)
    if not molecule:
        return []
    rows = []
    for m in drug_info.chembl_mechanisms(molecule["molecule_chembl_id"]):
        target = m.get("target_chembl_id")
        if not target:
            continue  # ChEMBL knows the mechanism in words but not which protein, no use to us
        rows.append({"drug": drug, "source_name": "ChEMBL", "source_target_id": target,
                     "target_name": drug_info.target_name(target) or "",
                     "action": (m.get("action_type") or "").lower(),
                     "url": CHEMBL_TARGET_PAGE.format(id=target)})
    return rows


def from_gtopdb(drug: str) -> list[dict]:
    """The Guide to Pharmacology. Not written yet, and not guessed at either.

    Their REST API went behind registration and an API key in 2026 and every route, the web service, the
    downloads and the ligand pages themselves, now redirects to a login. I cannot reach it, so I cannot see
    what its JSON actually looks like, and writing a parser against field names I have imagined would put
    invented facts in the one place this project refuses to have them.

    What this needs when the key arrives, all of it from their own published documentation:
      * the key in a GTP-API-Key header, from the environment, never committed, never logged
      * {base}/ligands?name=<inn> to find the ligand id
      * {base}/ligands/{id}/interactions for its targets, with the interaction type as the action
      * at most about 60 requests a minute
      * rows written with source_name "Guide to PHARMACOLOGY", and its data kept in its own files, because
        the content is CC BY-SA 4.0 and share alike only stays off the rest of the repo while the sources
        are separable
      * alias rows in data/target_aliases.csv for its target ids, which is the only other change needed
    """
    raise SystemExit("The Guide to Pharmacology adapter is not written. See the docstring in this function, "
                     "and halflife/interactions/pd.py, for exactly what it needs.")


SOURCES = {"chembl": from_chembl, "gtopdb": from_gtopdb}

APPROVED = 4  # ChEMBL's max_phase for a medicine that actually reached the market


def ligands_from_chembl(target_id: str) -> list[str]:
    """Every approved medicine ChEMBL files a curated mechanism for against this target.

    This is the other direction, target to ligands, and it is what widens the Lab beyond the FDA table.
    The PD side never needed that limit, it only inherited it from the PK side. Approved only, because a
    phase 1 compound in the picker would be noise to a hospital pharmacist."""
    found = drug_info._chembl("mechanism", target_chembl_id=target_id, limit=1000)["mechanisms"]
    names = []
    for molecule_id in dict.fromkeys(m["molecule_chembl_id"] for m in found if m.get("molecule_chembl_id")):
        try:
            molecule = drug_info._chembl(f"molecule/{molecule_id}")
        except Exception:
            continue
        name, phase = molecule.get("pref_name"), molecule.get("max_phase")
        # ChEMBL writes max_phase as 4 or "4.0" depending on the endpoint, so compare as a number
        if name and phase is not None and float(phase) >= APPROVED:
            # ChEMBL files the salt, "sotalol hydrochloride", and that is the same drug
            names.append(to_inn(strip_salt(name.lower())).lower())
    return names


def pd_universe() -> tuple[list[str], set[str]]:
    """Who the Lab knows about: the FDA table, plus every approved drug on a target we have an effect for."""
    fda = [d for d in cyp.all_drugs() if " and " not in d and d.lower() not in cyp.VAGUE]
    extra: set[str] = set()
    for target in sorted(set(pd.read_csv(config.TARGET_ALIAS_TABLE)["source_target_id"])):
        names = ligands_from_chembl(target)
        print(f"  {target}: {len(names)} approved drugs", flush=True)
        extra |= set(names)
    extra -= set(fda)
    return fda + sorted(extra), extra


def main(source: str, only: list[str] | None) -> None:
    fetch = SOURCES[source]
    today = date.today().isoformat()
    if only:
        drugs, extra = only, set()
    else:
        print("working out who the Lab should know about")
        drugs, extra = pd_universe()
        print(f"{len(drugs)} drugs, {len(extra)} of them beyond the FDA table\n", flush=True)
    rows, failed = [], []
    for n, drug in enumerate(drugs, 1):
        try:
            rows += fetch(drug)
        except Exception as e:
            failed.append(f"{drug}: {type(e).__name__} {e}")
        if n % 25 == 0:
            print(f"{n} of {len(drugs)}", flush=True)
    table = pd.DataFrame(rows)
    if table.empty:
        raise SystemExit("no rows at all, something is wrong with the source")
    table["retrieved"] = today
    # a source only ever replaces its own rows, so a cache can hold two sources at once. with --only it
    # replaces just those drugs, otherwise a quick fix for one drug would throw the other two hundred away
    if config.PD_TARGET_TABLE.exists():
        kept = pd.read_csv(config.PD_TARGET_TABLE, keep_default_na=False)
        stale = kept["source_name"] == table["source_name"].iloc[0]
        if only:
            stale &= kept["drug"].isin(only)
        table = pd.concat([kept[~stale], table])
    columns = ["drug", "source_name", "source_target_id", "target_name", "action", "url", "retrieved"]
    table[columns].drop_duplicates().sort_values(["drug", "source_target_id"]).to_csv(
        config.PD_TARGET_TABLE, index=False)
    print(f"\n{table['drug'].nunique()} of {len(drugs)} drugs have at least one target, {len(table)} rows")
    if failed:
        print(f"\nCould not ask about {len(failed)}:\n  " + "\n  ".join(failed))

    # the source can start using an action nobody has ruled on, and an unruled action is how a dopamine
    # agonist joined a group about blocking dopamine receptors. the rows are written, the decision is not
    # mine to guess, so this stops here and says what has to be decided
    effects = pd_side.load_effects()
    mapped = pd_side.canonical(pd.read_csv(config.PD_TARGET_TABLE, keep_default_na=False), pd_side.load_aliases())
    undecided = pd_side.undecided_actions(effects, mapped)
    if undecided:
        lines = "\n  ".join(f"{target}: {', '.join(sorted(actions))}" for target, actions in undecided.items())
        raise SystemExit(
            f"\nThe rows are written, but {source} now uses actions no effect row rules on:\n  {lines}\n"
            "Add each one to actions or to ignores in data/target_effects.csv, then run the tests. Until "
            "then those drugs make no finding, which is the safe way round but is not a decision.")

    # and the harder one, which only exists once there is more than one source. two curated sources can
    # point opposite ways about the same drug on the same target, and then there is nothing to merge.
    # dexamfetamine is the case: ChEMBL calls it a releasing agent on NET and DAT, GtoPdb calls it an
    # inhibitor of both. Our rows claim blockade, so one source keeps it out and the other walks it in.
    # Taking either automatically is picking a winner by accident, so this stops too
    clashes = pd_side.contradictions(mapped, effects)
    if clashes:
        lines = "\n  ".join(
            f"{drug} on {target}: " + "; ".join(f"{src} says {', '.join(sorted(a))}"
                                                for src, a in sorted(by_source.items()))
            for (drug, target), by_source in sorted(clashes.items()))
        raise SystemExit(
            f"\nThe rows are written, but two sources disagree about the direction of {len(clashes)} "
            f"drug and target pairs:\n  {lines}\n"
            "One of them is wrong, or our row is. Decide it by hand, write the reason into "
            "data/target_effects.csv or drop the losing source's row, then run the tests. This is not a "
            "merge conflict with a safe side: whichever way it is left, we publish a claim about a drug.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="chembl", choices=sorted(SOURCES))
    parser.add_argument("--only", nargs="*", help="just these drugs, added to what is already cached")
    args = parser.parse_args()
    main(args.source, args.only)
