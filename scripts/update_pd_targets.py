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
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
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


GTOPDB_TARGET_PAGE = ("https://www.guidetopharmacology.org/GRAC/ObjectDisplayForward"
                      "?objectId={id}")
GTOPDB_SOURCE = "Guide to PHARMACOLOGY"
# (-)-sulpiride, (R)-fluoxetine and the like: one enantiomer of something we hold under its own
# name. A rule over the table rather than a list of the ones we have met
STEREO = re.compile(r"^\(\s*[-+±RSrs,\s]+\s*\)-")


def gtopdb_get(path: str):
    """One request to the Guide to Pharmacology, with the key in a header and never in the URL.

    The repo is public and the app is static, so the key only ever exists in this script's
    environment. A header rather than a query parameter is the whole reason an error from here can
    be logged normally: `requests` puts the URL in its exception text, which is what makes the
    search key next door unloggable. `test_the_gtopdb_key_can_never_reach_a_url` fails if any file
    in this repo puts it in one.
    """
    if not config.GTOPDB_API_KEY:
        raise SystemExit("No GTOPDB_API_KEY in the environment. It goes in .env, never in a file "
                         "that git tracks.")
    url = config.GTOPDB_SERVICES + path
    time.sleep(config.GTOPDB_SECONDS_BETWEEN)  # their limit is about 60 a minute
    request = urllib.request.Request(
        url, headers={**config.HTTP_HEADERS, "GTP-API-Key": config.GTOPDB_API_KEY})
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as e:
        # an accession they have never heard of is a 404 rather than an empty list, and that is an
        # answer rather than a failure. Anything else is a real problem and keeps its text
        if e.code == 404:
            return []
        raise


def plain(name: str) -> str:
    """Their target names carry HTML: K<SUB>v</SUB>11.1, &beta;<sub>1</sub>-adrenoceptor."""
    text = re.sub(r"<[^>]+>", "", name or "")
    return html.unescape(text).strip()


def gtopdb_targets() -> list[dict]:
    """Our nine canonical targets as Guide to Pharmacology target ids, read off their own alias file.

    **Mapped by accession and never by name**, which CLAUDE.md records as how a first crawl got
    this wrong. The ids themselves are resolved by `--remap` below and written into
    data/gtopdb/gtopdb_target_aliases.csv, so a crawl reads a file rather than asking twice.
    """
    rows = pd.read_csv(config.GTOPDB_ALIAS_TABLE, keep_default_na=False)
    return rows.to_dict("records")


def crawl_gtopdb() -> list[dict]:
    """Every approved human primary interaction on a target we hold an effect row for.

    **The target side, not the drug side, and that is the only reason this source is worth having.**
    Asked drug by drug it loses half the heart: a sample of 30 drugs that carry a body effect today
    keeps 15 and loses 11, verapamil and bisoprolol among them. Asked target by target it finds
    drugs that are in the Lab by no route at all, which is what it is for.

    Three filters, and each one is doing a job:
      * `species=Human`, because a rabbit L-type calcium row is not a claim about a person
      * `approved=true`, because a phase 1 compound in the picker is noise to a pharmacist
      * `primaryTarget=true`, because this endpoint is an interaction table and carries affinities.
        The flag is their own statement that the ligand is thought to **act** through this target,
        which is the line between a mechanism and a plate. **No affinity column is ever read**, by
        this function or any other: the evidence hierarchy says a curated source may say which
        target and which direction and may never carry a number, and verapamil on hERG is the
        standing proof of what a binding number would do here.
    """
    rows, dropped = [], []
    for alias in gtopdb_targets():
        found = gtopdb_get(f"/targets/{alias['source_target_id']}/interactions"
                           "?species=Human&approved=true&primaryTarget=true")
        print(f"  {alias['target']:<26} {plain(alias['source_target_name']):<22} "
              f"{len(found):>3} approved human primary", flush=True)
        for row in found:
            name = (row.get("ligandName") or "").strip()
            if not name:
                continue
            # a ligand filed under a stereochemical descriptor is a different substance from the
            # name we hold, and folding "(-)-sulpiride" onto sulpiride would claim one
            # enantiomer's action for the racemate. We hold no INN for it either, so it is
            # dropped rather than renamed, and the count is printed so a drop is never silent
            if STEREO.match(name):
                dropped.append(name)
                continue
            # their ligand names are often the salt and sometimes a US spelling, same as ChEMBL's
            drug = to_inn(strip_salt(name.lower())).lower()
            rows.append({
                "drug": drug, "source_name": GTOPDB_SOURCE,
                "source_target_id": str(alias["source_target_id"]),
                "target_name": plain(row.get("targetName")),
                # their own word for the direction, lowercased and never translated into ChEMBL's.
                # A mapping written here would be a decision hidden in code; left as it is, an
                # action nobody has ruled on stops the update and the decision goes in a data file
                "action": (row.get("type") or "").strip().lower(),
                "url": GTOPDB_TARGET_PAGE.format(id=alias["source_target_id"]),
            })
    if dropped:
        print(f"\n  dropped {len(dropped)} ligands filed under a stereochemical descriptor, "
              f"which is a substance we hold no name for: {', '.join(sorted(set(dropped)))}")
    return rows


def remap_gtopdb() -> None:
    """Rebuild the GtoPdb alias file from UniProt accessions, printing what each one reached.

    **ChEMBL's accession is the wrong key for a protein family and this found it.** Asking GtoPdb
    for `accession=CHEMBL2095186`, our Na/K-ATPase id, returns the alpha-3, alpha-4 and gamma
    subunits and **not alpha-1**, which is the one carrying digoxin, acetyldigitoxin, deslanoside
    and digitoxin. A crawl keyed on the ChEMBL id would have reported digoxin as absent from
    GtoPdb, which is a mapping failure wearing the clothes of a measurement.

    So the key is UniProt, one accession per real protein, listed here because that list is a
    decision about what each of our canonical targets means and belongs somewhere a person reads.
    Subunits with no rows at all stay in the file on purpose: a target we asked about and that
    answered nothing is a different thing from a target we never asked about, and keeping it means
    the next GtoPdb release is picked up without anyone remembering to add it.
    """
    members = {
        # the four Cav1.x alpha subunits are what "L-type" means
        "L-type calcium channel": ["Q13698", "Q13936", "Q01668", "O60840"],
        "Beta-1 adrenoceptor": ["P08588"],
        "HCN channel": ["O60741", "Q9UL51", "Q9P1Z3", "Q9Y3Q4"],
        # alpha-1 is the one digoxin is filed against, and the one the ChEMBL id missed
        "Na/K-ATPase": ["P05023", "P50993", "P13637"],
        "hERG": ["Q12809"],
        "Serotonin transporter": ["P31645"],
        "D2 dopamine receptor": ["P14416"],
        "Dopamine transporter": ["Q01959"],
        "Noradrenaline transporter": ["P23975"],
    }
    rows = []
    for target, accessions in members.items():
        for accession in accessions:
            for found in gtopdb_get(f"/targets?accession={accession}&database=UniProt"):
                rows.append({"source_name": GTOPDB_SOURCE,
                             "source_target_id": found["targetId"],
                             "target": target,
                             "source_target_name": plain(found.get("name")),
                             "uniprot": accession})
                print(f"  {target:<26} {accession}  ->  {found['targetId']} "
                      f"{plain(found.get('name'))}", flush=True)
    table = pd.DataFrame(rows).drop_duplicates(subset=["source_target_id"])
    config.GTOPDB_ALIAS_TABLE.parent.mkdir(parents=True, exist_ok=True)
    table.sort_values(["target", "source_target_id"]).to_csv(config.GTOPDB_ALIAS_TABLE, index=False)
    print(f"\n{len(table)} Guide to Pharmacology targets written to {config.GTOPDB_ALIAS_TABLE}")


SOURCES = {"chembl": from_chembl}          # asked drug by drug
TARGET_SOURCES = {"gtopdb": crawl_gtopdb}  # asked target by target, which is the point of it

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


COLUMNS = ["drug", "source_name", "source_target_id", "target_name", "action", "url", "retrieved"]


def write_rows(rows: list[dict], into: Path, only: list[str] | None) -> pd.DataFrame:
    """One source's rows into its own file, replacing only that source's own previous ones.

    A source never touches another source's rows, so a cache can hold two at once and stay
    separable, which the Guide to Pharmacology's licence asks for and which `contradictions`
    needs anyway: it compares what two sources said, and that only works while both are there.
    """
    table = pd.DataFrame(rows)
    if table.empty:
        raise SystemExit("no rows at all, something is wrong with the source")
    table["retrieved"] = date.today().isoformat()
    if into.exists():
        kept = pd.read_csv(into, keep_default_na=False)
        stale = kept["source_name"] == table["source_name"].iloc[0]
        if only:
            stale &= kept["drug"].isin(only)
        table = pd.concat([kept[~stale], table])
    table = table[COLUMNS].drop_duplicates().sort_values(["drug", "source_target_id"])
    into.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(into, index=False)
    return table


def main(source: str, only: list[str] | None) -> None:
    if source in TARGET_SOURCES:
        # the target side asks about targets, so --only and the drug universe mean nothing here
        if only:
            raise SystemExit(f"--only picks drugs, and {source} is crawled by target")
        print(f"crawling {source} by target")
        table = write_rows(TARGET_SOURCES[source](), config.GTOPDB_TARGET_TABLE, None)
        print(f"\n{table['drug'].nunique()} drugs, {len(table)} rows into "
              f"{config.GTOPDB_TARGET_TABLE}")
        check_the_gates(source)
        return

    fetch = SOURCES[source]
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
    table = write_rows(rows, config.PD_TARGET_TABLE, only)
    print(f"\n{table['drug'].nunique()} of {len(drugs)} drugs have at least one target, {len(table)} rows")
    if failed:
        print(f"\nCould not ask about {len(failed)}:\n  " + "\n  ".join(failed))

    check_the_gates(source)


def check_the_gates(source: str) -> None:
    """The two things that stop an update, run whichever way the source was crawled."""
    # the source can start using an action nobody has ruled on, and an unruled action is how a dopamine
    # agonist joined a group about blocking dopamine receptors. the rows are written, the decision is not
    # mine to guess, so this stops here and says what has to be decided
    effects = pd_side.load_effects()
    # both files, because the contradiction gate compares what two sources said about the
    # same drug and can only see a disagreement while both are in front of it
    mapped = pd_side.canonical(pd_side.load_targets(), pd_side.load_aliases())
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
    parser.add_argument("--source", default="chembl",
                        choices=sorted({**SOURCES, **TARGET_SOURCES}))
    parser.add_argument("--remap", action="store_true",
                        help="rebuild the Guide to Pharmacology target ids from UniProt")
    parser.add_argument("--only", nargs="*", help="just these drugs, added to what is already cached")
    args = parser.parse_args()
    if args.remap:
        remap_gtopdb()
    else:
        main(args.source, args.only)
