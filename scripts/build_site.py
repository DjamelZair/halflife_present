"""Puts the web app together: web/ plus the data of the latest run, in site/ (ignored by git).

    python scripts/build_site.py          latest dated run
    python scripts/build_site.py --demo   outputs/demo, run `python run_daily.py --demo` first
"""

import argparse
import csv
import json
import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so this script finds the halflife package

from halflife import config, topics, validate  # noqa: E402
from halflife.notify import admin  # noqa: E402
from halflife.molecules import structure  # noqa: E402
from halflife.summarise import headline  # noqa: E402
from halflife.interactions import cyp, model, pd as pd_side  # noqa: E402
from halflife.interactions.organs import ORGANS  # noqa: E402
from halflife.names import US_TO_INN  # noqa: E402
from halflife.pipeline import FM_BY_ROLE, INDUCTION_BY_ROLE, IKI_BY_ROLE  # noqa: E402

FDA_TABLE_URL = ("https://www.fda.gov/drugs/drug-interactions-labeling/"
                 "healthcare-professionals-fdas-examples-drugs-interact-cyp-enzymes-and-transporter-systems")


def pick_source(demo: bool = False) -> Path:
    """The newest run with a brief fit to publish. A broken day keeps the previous brief and tells me about it."""
    if demo:
        return config.OUTPUT_ROOT / config.DEMO_DIR_NAME
    runs = config.dated_output_dirs()
    broken = []
    for run in runs:
        trouble = validate.problems_in_file(run / "data/brief.json")
        if not trouble:
            if broken:
                admin.send(f"Halflife: kept the brief of {run.name}", "\n".join(broken)[:900])
            return run
        broken.append(f"{run.name}: {trouble[0]}")
        print(f"Skipping {run.name}: {trouble}")
    # failing here leaves the live site as it is, and the failed job sends its own alert
    raise SystemExit(f"No brief fit to publish: {broken or 'no runs at all'}")


def brief_json(src: Path) -> dict:
    brief = json.loads((src / "data/brief.json").read_text(encoding="utf-8"))
    # runs from before these fields still get them
    for c in brief["cards"]:
        c["headline"] = c.get("headline") or headline.short(c["title"])
        c["topic"] = c.get("topic") or topics.topic_for(c["lane"], c["source"], c["title"], c["what"])
    return brief


def molecule_json(src: Path, brief: dict) -> dict | None:
    saved = src / "data/molecule.json"
    if saved.exists():
        try:
            structure_data = json.loads(saved.read_text(encoding="utf-8"))
            # the rule has to hold for the file that actually ships, not only for a fresh build.
            # A run from before it existed left cisplatin's conformer here, and this branch
            # handed it straight back: a check the cached path skips is not a check
            if structure.invented_shape(structure_data):
                print(f"Rebuilding {structure_data.get('name')}: its pieces were placed by us, not by the source")
            elif structure_data["atoms"] and "bonds" in structure_data:
                return structure_data
        except (ValueError, KeyError, TypeError) as e:
            print(f"Ignoring a broken molecule.json: {e}")  # the app copes without the 3D, and rdkit may rebuild it
    mol = brief.get("molecule")
    if not mol:
        return None
    sdf = src / "data/molecule_3d.sdf"
    flat = src / "data/molecule_2d.sdf"
    return structure.viewer_json(
        mol["name"],
        sdf.read_text(encoding="utf-8") if sdf.exists() else "",
        mol["smiles"],
        flat.read_text(encoding="utf-8") if flat.exists() else "",
    )


def cyp_json() -> dict:
    df = pd.read_csv(config.CYP_TABLE)
    transporters = pd.read_csv(config.TRANSPORTER_TABLE, keep_default_na=False)
    return {"source": df["source"].iloc[0], "url": FDA_TABLE_URL,
            "rows": df[["drug", "enzyme", "role"]].to_dict(orient="records"),
            "atc": pd.read_csv(config.ATC_TABLE).groupby("drug")["atc"].apply(list).to_dict(),
            "transporterSource": transporters["source"].iloc[0],
            "transporters": transporters[["drug", "transporter", "role", "note"]].to_dict(orient="records"),
            # counted every build, never typed: the Lab says out loud how much of this table can never
            # produce a ratio, so a pharmacist comparing us with a commercial checker reads a boundary
            # rather than a broken app
            "victimless": cyp.victimless()}


def eu_authorised() -> list:
    """EMA's Article 57 substances, for the one message that may mention an authorisation.

    Rebuilt by hand with scripts/update_ema_products.py. Missing file is not fatal: the Lab
    falls back to the plainer sentence, which is also true.
    """
    path = config.ROOT / "data" / "eu_authorised.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return sorted(row["substance"] for row in csv.DictReader(handle))


def pd_json() -> dict:
    """The pharmacodynamic side. Every decision is made in halflife/interactions/pd.py, this only adds
    which drugs the FDA table has never heard of, so the Lab can say why one kind of finding is missing."""
    table = pd_side.table_json()
    fda = {d.lower() for d in cyp.all_drugs()}
    # a drug with a target we cover but no claim for its direction is still in the Lab and still has no
    # FDA row, so it is marked the same way. it is pickable, it just answers differently
    known = set(table["drugs"]) | set(table["unclaimed"])
    table["pdOnly"] = sorted(d for d in known if d not in fda)
    return table


def model_json() -> dict:
    # every number the lab needs comes from the python, the javascript hardcodes no pharmacology
    return {
        "thresholds": {"up": model.UP, "down": model.DOWN},
        "defaults": {"fm": FM_BY_ROLE, "iki": IKI_BY_ROLE, "induction": INDUCTION_BY_ROLE},
        "roles": {"substrate": sorted(cyp.SUBSTRATE_ROLES), "inhibitor": sorted(cyp.INHIBITOR_ROLES),
                  "inducer": sorted(cyp.INDUCER_ROLES)},
        "names": {us.lower(): inn.lower() for us, inn in US_TO_INN.items()},
        "organs": ORGANS,  # where the Lab story draws a transporter's door
    }


def build(src: Path, site: Path) -> None:
    shutil.rmtree(site, ignore_errors=True)
    shutil.copytree(ROOT / "web", site, ignore=shutil.ignore_patterns("molecule-lab*", "lab-story-data"))  # only for trying on my phone
    (site / "data").mkdir()
    brief = brief_json(src)
    files = {"brief": brief, "cyp": cyp_json(), "model": model_json(), "pd": pd_json(),
             # names only, no counts: the sentence it feeds carries no number, and the file is
             # fetched by the browser only when a typed name cannot be placed
             "eu_authorised": eu_authorised()}
    molecule = molecule_json(src, brief)
    if molecule:
        files["molecule"] = molecule
    for name, content in files.items():
        (site / "data" / f"{name}.json").write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    picture = src / "figures/structure_2d.png"
    if picture.exists():  # the push attaches this one
        shutil.copy(picture, site / config.molecule_image_path(brief["date"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    source = pick_source(args.demo)
    build(source, ROOT / "site")
    print(f"Built site/ from {source.name}")
