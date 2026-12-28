"""Real 3D coordinates for the app: atoms and bonds as plain JSON, so the browser needs no SDF parser."""

import logging

from rdkit import Chem

from halflife.molecules.properties import conformer_molblock

log = logging.getLogger(__name__)

# everything else with an atomic number above hydrogen is a metal or metalloid. A set of the
# non-metals is a rule; a list of the metals we happen to have met is a list of special cases
NON_METALS = {"H", "He", "B", "C", "N", "O", "F", "Ne", "Si", "P", "S", "Cl", "Ar",
              "Ge", "As", "Se", "Br", "Kr", "Sb", "Te", "I", "Xe", "At", "Rn"}


def heavy_pieces(mol) -> int:
    """How many separate heavy pieces the source's own bond list leaves this molecule in."""
    pieces = Chem.GetMolFrags(mol, asMols=False, sanitizeFrags=False)
    return sum(1 for piece in pieces
               if any(mol.GetAtomWithIdx(i).GetAtomicNum() > 1 for i in piece))


def metals_in(mol) -> list[str]:
    return sorted({a.GetSymbol() for a in mol.GetAtoms()
                   if a.GetAtomicNum() > 1 and a.GetSymbol() not in NON_METALS})


def placeable(sdf_3d: str = "", smiles: str = "") -> bool:
    """Whether this molecule can be drawn in three dimensions without us placing any of it ourselves.

    The question the hero asks before it picks anything, and it is deliberately not "does it have a
    metal in it". A metal check is a list of the cases we have met; this is the rule underneath
    them. A source that ships 3D coordinates has already placed every piece, and a molecule its own
    bonds hold together in one piece can have a conformer worked out honestly. Anything else leaves
    us placing pieces that nothing connects, which is the one thing viewer_json refuses to do, so
    the answer is no and the molecule of the day goes to the next candidate.

    Saying no here is never permanent and never about a class of drug. The moment we hold real
    coordinates for one of these, from a crystal structure or any other source that measured it,
    the prepared file answers for it and it is eligible again, with no change to this rule.
    """
    if sdf_3d:
        return True
    if not smiles:
        return False
    whole = Chem.MolFromSmiles(smiles)
    return whole is not None and heavy_pieces(whole) == 1


def _as_json(mol, name: str, coords: str, flat: bool = False) -> dict:
    pos = mol.GetConformer().GetPositions()
    # centre on the heavy atoms, hydrogens are hidden by default
    heavy = [a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() > 1]
    centre = pos[heavy].mean(axis=0)
    out = {
        "name": name,
        "coords": coords,
        "atoms": [[a.GetSymbol(), *(round(float(v), 3) for v in pos[a.GetIdx()] - centre)] for a in mol.GetAtoms()],
        "bonds": [[b.GetBeginAtomIdx(), b.GetEndAtomIdx(), int(b.GetBondTypeAsDouble())] for b in mol.GetBonds()],
    }
    if flat:
        # the facts, not the words. The sentence the screen says is written once, in the browser,
        # so there is no second copy of it here to drift out of step
        out["flat"] = True
        out["pieces"] = heavy_pieces(mol)
        out["metals"] = metals_in(mol)
    return out


def invented_shape(saved: dict) -> bool:
    """True when a saved structure's pieces were placed by us rather than by its source.

    A conformer we computed for a molecule whose own bonds leave it in pieces is a shape nothing
    measured. This reads the saved JSON rather than a molfile, because that is what the site
    build is handed and what actually ships.
    """
    if saved.get("flat") or saved.get("coords") == "PubChem 3D":
        return False
    atoms = saved.get("atoms") or []
    bonds = saved.get("bonds") or []
    parent = list(range(len(atoms)))

    def top(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for bond in bonds:
        parent[top(bond[0])] = top(bond[1])
    roots = {top(i) for i, a in enumerate(atoms) if a[0] != "H"}
    return len(roots) > 1


def _read(molblock: str, name: str):
    mol = Chem.MolFromMolBlock(molblock, removeHs=False)
    if mol is None:
        raise ValueError(f"RDKit could not read the 3D structure of {name}")
    Chem.Kekulize(mol, clearAromaticFlags=True)  # real single and double bonds for the viewer
    return mol


def from_molblock(molblock: str, name: str, coords: str) -> dict:
    return _as_json(_read(molblock, name), name, coords)


def viewer_json(name: str, sdf: str = "", smiles: str = "", sdf_2d: str = "") -> dict | None:
    """PubChem coordinates when it has them, an RDKit conformer otherwise. Never a made up shape.

    That last sentence has been the rule here since this file was written and was not enforced.
    Cisplatin is what enforcing it costs and what not enforcing it looked like: PubChem files it
    as four separate pieces, because it does not record the bonds from a metal to what is
    attached to it, so RDKit was asked to place pieces that nothing connects. It put both ammines
    on the same point, 0.33 angstrom inside the platinum, and we drew that as the drug. A picture
    is a claim exactly as a sentence is, and placing atoms the source did not place is inventing
    one. So: we embed a conformer only for a molecule the source's own bonds hold together, and
    where they do not we show the flat depiction and say why.
    """
    try:
        if sdf:
            # PubChem measured or computed this one itself, so its pieces are where it put them
            return from_molblock(sdf, name, "PubChem 3D")
        if smiles:
            whole = Chem.MolFromSmiles(smiles)
            if whole is not None and heavy_pieces(whole) > 1:
                if not sdf_2d:
                    log.warning("No 3D structure for %s: %d separate pieces and no 2D record to fall "
                                "back on", name, heavy_pieces(whole))
                    return None
                return _as_json(_read(sdf_2d, name), name, "PubChem 2D", flat=True)
            return from_molblock(conformer_molblock(smiles), name, "RDKit conformer")
    except (ValueError, RuntimeError) as e:
        log.warning("No 3D structure for %s: %s", name, e)
    return None
