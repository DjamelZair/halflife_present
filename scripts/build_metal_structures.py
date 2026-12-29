"""Shapes for the coordination compounds, from coordinates somebody measured rather than ones we worked out.

Every other structure in this app comes from PubChem's own 3D record or from an RDKit conformer. Neither
can answer a platinum drug. PubChem does not record the bonds from a metal to what is attached to it, so it
files cisplatin in three pieces, and RDKit, handed those bonds, returns success with the four ligands at
99 to 132 degrees, which is a squashed tetrahedron and not any real compound. Nothing downstream fixes it
either: neither MMFF nor UFF has parameters for platinum.

And for this class the geometry is not a rendering detail. Cisplatin and transplatin have the same formula,
the same bond list and the same canonical SMILES. One is given to millions and the other is clinically
inert, and the whole difference is 90 degrees against 180. So a generated conformer here does not merely
look wrong, it can draw the inert isomer and put the drug's name underneath it. Nothing else in this app
can be false in that particular way, which is why these shapes come from a measurement or not at all.

Where they come from: the wwPDB chemical component dictionary, which is indexed by name, marks the metal
bonds that PubChem leaves out (pdbx_metal_coordination_flag) and ships coordinates per component. Take the
pdbx_model_Cartn_*_ideal fields and never the plain model_Cartn_* ones. The field whose name sounds like
the measured one is the broken one here: for cisplatin the deposited set puts a chloride 1.23 angstrom from
the platinum, and for carboplatin it places 9 of 25 atoms and leaves out both oxygens on the metal.

What "ideal" means here, because it is not the word it looks like. For an ordinary organic component the
dictionary's ideal coordinates are a generated conformer. For these the file says MetalCoord, which is the
wwPDB metalloprotein remediation, and MetalCoord's geometry classes were mined out of the Crystallography
Open Database: 6,328 platinum square planar environments for this one class. So the 90 degrees comes from
thousands of observed platinum sites rather than from a default meant for carbon, and the database it comes
from is the open one. That is the whole reason this file is allowed to exist.

PDB archive data is CC0 1.0, with attribution encouraged rather than required, and no share alike term, so
nothing here spreads an obligation to the rest of the repo the way GtoPdb's files would.

Run it by hand, like the other update scripts:

    .venv/bin/python scripts/build_metal_structures.py
    .venv/bin/python scripts/build_metal_structures.py --dry-run   # measure and check, write nothing
"""

import argparse
import csv
import itertools
import json
import logging
import math
import re
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from halflife import config  # noqa: E402

CCD = "https://files.rcsb.org/ligands/download"
PUG = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
TABLE = ROOT / "data" / "metal_structures.csv"
OUT = ROOT / "web" / "structures"

# what a coordination class has to look like, as angles across the metal. Checked rather than trusted:
# if wwPDB ever republishes one of these with a different geometry the build stops instead of shipping it
CLASSES = {"square planar": {"around": 4, "right": 4, "straight": 2}}
TOLERANCE = 12  # degrees. The remediated sets measure within 6 of the class, this leaves room and still
#                 refuses a tetrahedron, whose widest angle is 109 and which has no straight pair at all
FLATNESS = 0.3  # angstrom, how far the metal and its ligands may sit off their own best plane
SPREAD = 1.4    # the longest metal to ligand distance over the shortest. One coordination sphere holds
#                 its donors at comparable distances, and different donor elements only account for a
#                 little of it: the remediated cisplatin set measures 1.14 across a nitrogen and a
#                 chloride. This is here because the angles alone do not catch a broken model. Cisplatin's
#                 deposited coordinates put a chloride 1.23 angstrom from the platinum, which is not a
#                 bond any measurement produced, and they pass the angle and the flatness checks both

log = logging.getLogger("build_metal_structures")


def rows(table: Path = TABLE) -> list[dict]:
    with open(table, newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r.get("drug", "").strip()]


def cif_loop(text: str, prefix: str) -> list[dict]:
    """The rows of one cif loop_, keyed by its column names.

    Enough of the format for these files and no more: one row a line, values separated by spaces,
    quoted where they contain one. A component that needs more than that is not one we can read,
    and parse_component says so rather than guessing.
    """
    columns: list[str] = []
    out: list[dict] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(prefix + "."):
            columns.append(stripped.split(".", 1)[1].split()[0])
            continue
        if not columns:
            continue
        if stripped in ("#", "") or stripped.startswith("_") or stripped.startswith("loop_"):
            if out:
                break
            continue
        values, current, quote = [], "", ""
        for char in stripped:
            if quote:
                if char == quote:
                    values.append(current)
                    current, quote = "", ""
                else:
                    current += char
            elif char in "\"'" and not current:
                quote = char
            elif char.isspace():
                if current:
                    values.append(current)
                    current = ""
            else:
                current += char
        if current:
            values.append(current)
        if len(values) == len(columns):
            out.append(dict(zip(columns, values)))
    return out


def cif_value(text: str, key: str) -> str:
    for line in text.splitlines():
        if line.startswith(f"_chem_comp.{key}"):
            return line.split(None, 1)[1].strip().strip("\"'") if len(line.split(None, 1)) > 1 else ""
    return ""


def parse_component(text: str) -> dict:
    """One chemical component: its name, formula, atoms with the ideal coordinates, and its bonds.

    Only the ideal coordinates are read. The deposited ones are not read, not carried and not
    offered as a fallback, because for both of the components here they are wrong or incomplete,
    and a fallback to them would be the kind of quiet second answer this app keeps out.
    """
    atoms = cif_loop(text, "_chem_comp_atom")
    bonds = cif_loop(text, "_chem_comp_bond")
    if not atoms or not bonds:
        raise ValueError("no atom or bond loop in this component file")
    ideal = ("pdbx_model_Cartn_x_ideal", "pdbx_model_Cartn_y_ideal", "pdbx_model_Cartn_z_ideal")
    if any(a.get(k, "?") == "?" for a in atoms for k in ideal):
        raise ValueError("this component has no complete set of ideal coordinates")
    order = {"SING": 1, "DOUB": 2, "TRIP": 3}
    return {
        "id": cif_value(text, "id"),
        "name": cif_value(text, "name"),
        "formula": cif_value(text, "formula").replace(" ", ""),
        "details": cif_value(text, "pdbx_ideal_coordinates_details"),
        "modified": cif_value(text, "pdbx_modified_date"),
        "atoms": [{"id": a["atom_id"], "element": a["type_symbol"].capitalize(),
                   "xyz": [float(a[k]) for k in ideal]} for a in atoms],
        "bonds": [{"a": b["atom_id_1"], "b": b["atom_id_2"],
                   "order": order.get(b["value_order"], 1),
                   "metal": b.get("pdbx_metal_coordination_flag") == "Y"} for b in bonds],
    }


def angle_between(a: list[float], centre: list[float], b: list[float]) -> float:
    u = [a[i] - centre[i] for i in range(3)]
    v = [b[i] - centre[i] for i in range(3)]
    lengths = math.dist(a, centre) * math.dist(b, centre)
    cosine = sum(u[i] * v[i] for i in range(3)) / lengths
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def off_plane(points: list[list[float]]) -> float:
    """How far the furthest of these points sits off their own best fitting plane."""
    centre = [sum(p[i] for p in points) / len(points) for i in range(3)]
    cov = [[sum((p[i] - centre[i]) * (p[j] - centre[j]) for p in points) for j in range(3)]
           for i in range(3)]
    trace = sum(cov[i][i] for i in range(3))
    normal = [0.3, 0.7, 0.5]  # the plane's normal is the smallest eigenvector, by power iteration
    for _ in range(200):      # on trace*I minus the covariance, which swaps largest for smallest
        turned = [sum((trace * (i == j) - cov[i][j]) * normal[j] for j in range(3)) for i in range(3)]
        length = math.dist(turned, [0, 0, 0])
        normal = [x / length for x in turned]
    return max(abs(sum((p[i] - centre[i]) * normal[i] for i in range(3))) for p in points)


def metal_site(component: dict) -> dict:
    """The measurement: what is bonded to the metal, how far away, and at what angles.

    Read off the file's own metal coordination flags, which are the bonds PubChem does not record
    and the reason this source can answer the question at all.
    """
    pos = {a["id"]: a["xyz"] for a in component["atoms"]}
    element = {a["id"]: a["element"] for a in component["atoms"]}
    flagged = [(b["a"], b["b"]) for b in component["bonds"] if b["metal"]]
    if not flagged:
        raise ValueError("no metal coordination bonds flagged in this component")
    named = [atom for pair in flagged for atom in pair]
    centre = next(a for a in named if named.count(a) == len(flagged))
    ligands = sorted({a for pair in flagged for a in pair} - {centre})
    pairs = {(a, b): angle_between(pos[a], pos[centre], pos[b])
             for a, b in itertools.combinations(ligands, 2)}
    return {
        "metal": centre,
        "element": element[centre],
        "ligands": ligands,
        "distances": {a: math.dist(pos[centre], pos[a]) for a in ligands},
        "angles": pairs,
        "straight": sorted(pair for pair, deg in pairs.items() if deg > 180 - 3 * TOLERANCE),
        "flatness": off_plane([pos[centre]] + [pos[a] for a in ligands]),
    }


def check_geometry(site: dict, geometry: str, adjacent: tuple[str, str]) -> None:
    """Refuse a component whose coordinates are not the geometry and the isomer we are claiming.

    Two separate claims, and the second is the one that matters. The class says square planar, which
    is a statement about the metal's coordination and is what MetalCoord's library decides. Which
    ligand sits at which vertex is a different question, and for cisplatin it is the identity of the
    drug: the name is the claim that the two chlorides are adjacent. So the table names the pair the
    drug's own name asserts is cis, and if a future release of the dictionary ever flips it this
    build stops rather than drawing the inert isomer under the drug's name.
    """
    want = CLASSES.get(geometry)
    if want is None:
        raise ValueError(f"no definition of the {geometry} class here")
    if len(site["ligands"]) != want["around"]:
        raise ValueError(f"{geometry} wants {want['around']} ligands on the metal, "
                         f"this has {len(site['ligands'])}: {site['ligands']}")
    right = [deg for deg in site["angles"].values() if abs(deg - 90) <= TOLERANCE]
    straight = [deg for deg in site["angles"].values() if abs(deg - 180) <= TOLERANCE]
    if len(right) != want["right"] or len(straight) != want["straight"]:
        raise ValueError(f"not {geometry}: {len(right)} angles near 90 and {len(straight)} near 180, "
                         f"wanted {want['right']} and {want['straight']}. "
                         f"All of them: {[round(d) for d in sorted(site['angles'].values())]}")
    near, far = min(site["distances"].values()), max(site["distances"].values())
    if far / near > SPREAD:
        raise ValueError(f"the metal's bonds run from {near:.2f} to {far:.2f} angstrom, a spread of "
                         f"{far / near:.2f} against the {SPREAD} one coordination sphere allows. "
                         f"All of them: { {a: round(d, 2) for a, d in site['distances'].items()} }")
    if site["flatness"] > FLATNESS:
        raise ValueError(f"the metal and its ligands sit {site['flatness']:.2f} angstrom off their own "
                         f"best plane, more than the {FLATNESS} a flat geometry allows")
    key = tuple(sorted(adjacent))
    if key not in site["angles"]:
        raise ValueError(f"{adjacent} is not a pair of ligands on this metal: {site['ligands']}")
    if site["angles"][key] > 180 - 3 * TOLERANCE:
        raise ValueError(f"{adjacent[0]} and {adjacent[1]} are {site['angles'][key]:.0f} degrees apart, "
                         f"which puts them across the metal. The drug's own name says they are adjacent, "
                         f"so these coordinates are the other isomer and must not be drawn as this drug")


def viewer_json(component: dict, drug: str) -> dict:
    """The same shape as every other prepared structure, so the scene and the legend need nothing new.

    The coordinates go in exactly as the dictionary publishes them, less one translation that puts
    the heavy atoms' centre at the origin so the viewer has something to turn around. A translation
    moves every atom by the same vector, so no distance and no angle in here is ours.
    """
    index = {a["id"]: i for i, a in enumerate(component["atoms"])}
    heavy = [a["xyz"] for a in component["atoms"] if a["element"] != "H"]
    centre = [sum(p[i] for p in heavy) / len(heavy) for i in range(3)]
    return {
        "name": drug,
        "coords": "PDB ideal",
        "atoms": [[a["element"], *(round(a["xyz"][i] - centre[i], 3) for i in range(3))]
                  for a in component["atoms"]],
        "bonds": [[index[b["a"]], index[b["b"]], b["order"]] for b in component["bonds"]],
    }


def elements_of(formula: str) -> set[str]:
    return set(re.findall(r"[A-Z][a-z]?", formula or ""))


def counted(formula: str) -> dict[str, int]:
    """A molecular formula as element counts, so two records can be compared as substances."""
    return {el: int(n or 1) for el, n in re.findall(r"([A-Z][a-z]?)(\d*)", formula or "") if el}


def pubchem_record(drug: str, session: requests.Session) -> dict:
    """The CID and formula PubChem holds for this name, asked for without folding to a parent.

    cids_type=parent is what the rest of the app asks for and is exactly wrong here: it is defined
    as the largest organic covalent unit, so for a coordination compound it hands back the ligand
    with the metal taken out.
    """
    found = session.get(f"{PUG}/compound/name/{requests.utils.quote(drug)}/cids/JSON", timeout=30)
    found.raise_for_status()
    cid = next((c for c in found.json().get("IdentifierList", {}).get("CID", []) if c > 0), None)
    if cid is None:
        raise ValueError(f"PubChem has no record for {drug}")
    table = session.get(f"{PUG}/compound/cid/{cid}/property/Title,MolecularFormula/JSON", timeout=30)
    table.raise_for_status()
    props = table.json()["PropertyTable"]["Properties"][0]
    return {"cid": cid, "title": props.get("Title", ""), "formula": props.get("MolecularFormula", "")}


def build(dry_run: bool = False, out: Path = OUT, table: Path = TABLE) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update(config.HTTP_HEADERS)
    counts = {"written": 0, "checked": 0, "refused": 0}
    for row in rows(table):
        drug, component_id = row["drug"].strip().lower(), row["component"].strip().upper()
        try:
            text = session.get(f"{CCD}/{component_id}.cif", timeout=30).text
            component = parse_component(text)
            site = metal_site(component)
            adjacent = tuple(a.strip() for a in row["adjacent"].split(";"))
            check_geometry(site, row["geometry"].strip(), adjacent)
            record = pubchem_record(drug, session)
            # the same test the browser lookup now uses, for the same reason: two records are the
            # same substance when they are the same formula. If they are not, this component is not
            # this drug and writing it under that CID would put the wrong molecule on the screen
            if counted(record["formula"]) != counted(component["formula"]):
                raise ValueError(f"{component_id} is {component['formula']} and PubChem's record for "
                                 f"{drug} is {record['formula']}, so they are not the same substance")
        except (requests.RequestException, ValueError, KeyError, StopIteration) as e:
            log.warning("%s refused: %s", drug, e)
            counts["refused"] += 1
            continue
        counts["checked"] += 1
        log.info("%s: %s %s, %s %s, %s-%s %.2f A, angles %s, %.3f A off plane, CID %s",
                 drug, component_id, component["name"], row["geometry"], component["details"],
                 site["element"], site["ligands"][0], site["distances"][site["ligands"][0]],
                 [round(d) for d in sorted(site["angles"].values())], site["flatness"], record["cid"])
        if dry_run:
            continue
        (out / f"{record['cid']}.json").write_text(
            json.dumps(viewer_json(component, drug), separators=(",", ":")), encoding="utf-8")
        counts["written"] += 1
    if not dry_run:
        cids = sorted(int(p.stem) for p in out.glob("*.json") if p.stem.isdigit())
        (out / "index.json").write_text(json.dumps(cids), encoding="utf-8")
    return counts


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="measure and check, write nothing")
    print(build(dry_run=parser.parse_args().dry_run))
