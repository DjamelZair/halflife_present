"""Rebuilds data/cyp_reference.csv and data/transporter_reference.csv from the live FDA page. I run this by hand.

    python scripts/update_fda_tables.py            # writes both tables and shows what changed
    python scripts/update_fda_tables.py --dry-run  # only shows what would change

Both tables come from the same page and the same parser, so nothing is ever typed in by hand. The script checks
its own work: it counts the cells per column without the cell parser, and it flags any list that ends early in
the alphabet, which is what a truncated copy looks like.
"""

import argparse
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from halflife import config  # noqa: E402
from halflife.interactions import fda_page  # noqa: E402
from halflife.names import to_inn  # noqa: E402


def build(rows: list[dict], column: str, source: str) -> pd.DataFrame:
    table = pd.DataFrame(rows)
    table.insert(0, "drug", table["fda_name"].map(to_inn))
    table["source"] = source
    table = table[["drug", "fda_name", column, "role", "note", "source"]]
    return table.drop_duplicates().sort_values([column, "role", "drug"]).reset_index(drop=True)


def diff(old: pd.DataFrame | None, new: pd.DataFrame, column: str) -> None:
    """What this rebuild changes, per drug, so I can read it before it goes in."""
    if old is None:
        print("  no table yet, everything is new")
        return
    keys = ["drug", column, "role"]
    was, now = {tuple(r) for r in old[keys].values}, {tuple(r) for r in new[keys].values}
    added, gone = sorted(now - was), sorted(was - now)
    drugs_added = sorted(set(new["drug"]) - set(old["drug"]))
    drugs_gone = sorted(set(old["drug"]) - set(new["drug"]))
    print(f"  {len(added)} rows added, {len(gone)} rows removed")
    print(f"  {len(drugs_added)} drugs added: {', '.join(drugs_added) or 'none'}")
    print(f"  {len(drugs_gone)} drugs removed: {', '.join(drugs_gone) or 'none'}")
    kept = set(new["drug"]) & set(old["drug"])
    changed = [r for r in added if r[0] in kept]
    if changed:
        print(f"  roles added for drugs that were already in: {len(changed)}")
        for drug, what, role in changed:
            print(f"    {drug}: {what} {role}")
    if gone:
        print("  rows that are no longer on the page:")
        for drug, what, role in gone:
            print(f"    {drug}: {what} {role}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="show the diff and write nothing")
    args = parser.parse_args()

    r = requests.get(fda_page.PAGE, headers=config.HTTP_HEADERS, timeout=config.HTTP_TIMEOUT)
    r.raise_for_status()
    source = ("FDA, Examples of Drugs that Interact with CYP Enzymes and Transporter Systems "
              f"(page current as of {fda_page.current_as_of(r.text)}, retrieved {date.today().isoformat()})")
    print(source)

    jobs = [("enzyme", fda_page.parse_cyps(r.text), config.CYP_TABLE),
            ("transporter", fda_page.parse_transporters(r.text), config.TRANSPORTER_TABLE)]

    # the independent count: FDA's own cells against what the parser made of them
    counted = fda_page.cells_per_role(r.text)
    parsed = {role: len({row["fda_name"] for row in jobs[0][1] if row["role"] == role}) for role in counted}
    bad = {role: (counted[role], parsed[role]) for role in counted if counted[role] != parsed[role]}
    print(f"\ncell count check: {sum(counted.values())} non-empty enzyme cells on the page, "
          f"{sum(parsed.values())} drug and role pairs parsed")
    if bad:
        raise SystemExit(f"the parser lost rows: {bad}")

    for column, rows, path in jobs:
        table = build(rows, column, source)
        old = pd.read_csv(path, keep_default_na=False) if path.exists() else None
        print(f"\n{path.name}: {len(table)} rows, {table['drug'].nunique()} drugs")
        diff(old, table, column)
        suspects = fda_page.truncation_suspects(rows, column)
        print("  lists that end early in the alphabet, check these by hand:" if suspects
              else "  no list looks cut off")
        for line in suspects:
            print(f"    {line}")
        if not args.dry_run:
            table.to_csv(path, index=False)
    if args.dry_run:
        print("\ndry run, nothing written")


if __name__ == "__main__":
    main()
