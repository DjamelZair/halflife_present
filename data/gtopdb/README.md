# Everything in this folder comes from the Guide to PHARMACOLOGY

Kept apart from the rest of `data/` on purpose, and not out of tidiness.

The IUPHAR/BPS Guide to PHARMACOLOGY's **database is licensed under the Open Database Licence
(ODbL)** and **its contents under Creative Commons Attribution-ShareAlike 4.0 (CC BY-SA 4.0)**.
Share alike only stays off the rest of this repository while every file derived from them is
separable and labelled, which is what their own policy asks for. So:

* nothing from them is ever written into a file that also holds ChEMBL's rows, or FDA's, or ours
* every row carries `source_name` = `Guide to PHARMACOLOGY`, which is the attribution as well as
  the thing `pd.contradictions` reads to tell two curated sources apart
* `halflife/interactions/pd.py` puts these files together with ours **in memory** when the app
  asks a question, and writes no combined file anywhere

## What is here

| File | What it holds |
|---|---|
| `gtopdb_target_aliases.csv` | Their numeric target id for each of our nine canonical targets, resolved **by UniProt accession** and never by name. Rebuilt with `python scripts/update_pd_targets.py --remap`. |
| `gtopdb_targets.csv` | Approved human primary interactions on those targets. Rebuilt with `python scripts/update_pd_targets.py --source gtopdb`. |

A subunit with no rows at all stays in the alias file deliberately. A target we asked about and
that answered nothing is a different thing from a target nobody ever asked about, and keeping it
means the next release of theirs is picked up without anyone having to remember.

## Attribution

Harding SD, Armstrong JF, Faccenda E, and others. The IUPHAR/BPS Guide to PHARMACOLOGY in 2026.
<https://www.guidetopharmacology.org/>

The app names them on screen wherever one of their rows is behind what it says.
