"""Writes docs/PD_TARGETS.md from the tables, so our own part of the reasoning can be checked.

    python scripts/build_pd_docs.py

Generated, never edited by hand, because a docs page that drifts from the table it describes is worse than
no docs page. Change data/target_effects.csv and run this again.
"""

import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from halflife import config  # noqa: E402
from halflife.interactions import pd as pd_side  # noqa: E402

OUT = ROOT / "docs/PD_TARGETS.md"

HEAD = """# The target to effect table

This is the hand curated part of the pharmacodynamic side, and it is deliberately tiny. Everything else
comes from an outside source: which targets a drug acts on, and whether its label warns about QT. This page
exists so a pharmacist can check the one part we wrote ourselves and tell us where it is wrong.

## Who says which drug acts on which target

Two curated sources, named on every row they are behind, and never merged into one another.

* **ChEMBL**, asked drug by drug for its curated mechanism of action.
* **The IUPHAR/BPS Guide to PHARMACOLOGY**, asked target by target for approved human interactions
  flagged as a ligand's primary target. Their database is licensed under the
  [Open Database Licence](https://opendatacommons.org/licenses/odbl/) and their contents under
  [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Everything derived from them is
  kept in its own files, in `data/gtopdb/`, and is never written into a file holding anybody else's
  rows, which is what keeps share alike off the rest of this project.
  <https://www.guidetopharmacology.org/>

**Neither may carry a number here.** A curated source says which target and which direction, and
nothing about how strongly: a drug binds plenty of things in a plate that it never touches at a
dose, and verapamil blocking hERG is the standing proof of what a binding figure would do to this
page. Where the two point opposite ways about the same drug and target, the update stops and a
person decides, with the paper written down in `data/source_conflicts.csv`.

**For curiosity and learning, not for clinical decisions.** Nothing here is quantified. The lab will say
that two drugs push the same way on the same part of the body. It will never say by how much, because we
have no model that could carry that claim.

Generated from `data/target_effects.csv` by `scripts/build_pd_docs.py` on {today}. Do not edit by hand.

## What a row claims

A row says: a drug acting on this target **in a stated direction** produces this effect in this organ. Two
drugs landing in the same effect group is what makes a finding.

The direction is part of the claim and not a detail. One target carries opposite actions: the source files
both antagonists and agonists on the D2 receptor and on the beta-1 adrenoceptor, and both reuptake
inhibitors and releasing agents on the monoamine transporters. A row that keyed on the target alone put
cabergoline, a dopamine agonist, in a group about blocking dopamine receptors, and dobutamine, a beta-1
agonist, in one about slowing conduction. So every row below names the actions that put a drug in its
group, and a drug acting on that target any other way produces no finding at all.

## Every group is bounded by a mechanism, not by a risk

This is the most important thing on the page and it is easy to miss. A group holds one mechanism. It does
not hold "the drugs that cause this problem", and the two are not the same set.

The serotonin group is the clearest case. It holds drugs that block the serotonin transporter, because
that is the mechanism the row describes and the one ChEMBL can tell us about. Plenty of drugs raise
serotonin by other routes and are in none of our tables: monoamine oxidase inhibitors, linezolid,
methylene blue, serotonin receptor agonists such as the triptans, opioids with serotonergic action such as
tramadol, lithium and St John's wort. **A pair that produces no finding here has not been cleared of
anything.** It means our table holds no row that covers it, and the Lab says so in those words rather than
going quiet.

The same holds in the other direction for QT, where the group is decided by the label instead of the
target, for exactly the opposite reason. See below.
"""

QT_NOTE = """
## Why QT is not like the others

Every other group works from the target: the drug acts on it, the table says what it does, so the drug is
in the group. QT does not work that way, and that is on purpose.

Blocking the hERG channel in a dish and prolonging QT in a person are different claims. Verapamil blocks
hERG on the bench and nobody manages verapamil as a QT drug. The review cited for the hERG row says so
itself: hERG assays throw false positives.

So in this lab **the label leads**. A drug is in the QT group when its own FDA label warns about QT
prolongation, and the quoted sentence is shown with the finding so it can be read and argued with. A hERG
annotation is supporting detail when we have it and never carries the claim on its own. A drug whose label
caps the dose because of QT belongs in the group whether or not anyone annotated a channel for it.

`data/qt_labels.csv` holds those sentences, one per drug, built by `scripts/update_qt_labels.py`.
"""

SOURCE_NOTE = """
## Where the rest comes from

Which targets a drug acts on is cached in `data/pd_targets.csv` and never typed in by hand. The source sits
behind one function in `scripts/update_pd_targets.py` so it can be swapped without touching this table or
the app. Only curated mechanism of action is used, never a binding assay, because a drug binds plenty of
things in a plate that it never touches at a normal dose.

Today that source is **ChEMBL**. The one we want is the IUPHAR/BPS Guide to Pharmacology, which closed
behind registration and an API key in 2026: the web service, the downloads and the ligand pages all
redirect to a login. When a key arrives, its rows go in the same file under its own source name, its target
ids get alias rows in `data/target_aliases.csv`, and nothing else changes. Its data is CC BY-SA 4.0, so it
stays in its own files, which is what keeps share alike off the rest of this repo.

The Lab's drug list is the FDA interaction table plus every approved medicine on one of the targets below.
A drug with no FDA row can only ever produce a finding on this page's side, and the Lab says so rather than
leaving a gap that looks like a bug.
"""


def main() -> None:
    # through pd.py's own loaders rather than read_csv here, which is how "Seen and deliberately
    # left out: `nan`" got into a public page: an empty cell came back as a float and str() made
    # it the word nan. The loaders also read the Guide to Pharmacology's alias file, which a
    # second read_csv here would have silently left out of the generated page
    effects = pd_side.load_effects()
    aliases = pd_side.load_aliases()
    lines = [HEAD.format(today=date.today().isoformat())]
    for effect, rows in effects.groupby("effect", sort=True):
        first = rows.iloc[0]
        gate = " **The label decides who is in this group, not the target.**" if effect == pd_side.QT_GROUP else ""
        says = first["says"]
        lines.append(f"\n## {says[0].upper() + says[1:]} ({first['organ']})\n")
        lines.append(f"Group id `{effect}`.{gate}\n")
        for row in rows.itertuples():
            lines.append(f"### {row.target}\n")
            lines.append(f"{row.claim}\n")
            # the direction, said out loud. a target is not a claim: the source files agonists and
            # antagonists on the same receptor, and only one of them does what this group says
            joins = ", ".join(f"`{a}`" for a in sorted(pd_side.listed(row.actions)))
            out = sorted(pd_side.listed(row.ignores))
            left = f" Seen and deliberately left out: {', '.join(f'`{a}`' for a in out)}." if out else ""
            lines.append(f"A drug is in this group when the source files its action on this target as "
                         f"{joins}.{left}\n")
            lines.append(f"Source: {row.source}. [{row.source_url}]({row.source_url})\n")
            seen = aliases[aliases["target"] == row.target]
            for alias in seen.itertuples():
                lines.append(f"Matched from {alias.source_name} as `{alias.source_target_id}`, "
                             f"\"{alias.source_target_name}\".\n")
    lines.append(QT_NOTE)
    lines.append(SOURCE_NOTE)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)}, {len(effects)} targets in "
          f"{effects['effect'].nunique()} effect groups")


if __name__ == "__main__":
    main()
