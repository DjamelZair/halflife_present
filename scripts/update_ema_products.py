"""Rebuild data/eu_authorised.csv from EMA's own Article 57 product extract.

Run by hand, like the FDA table rebuild. `--dry-run` shows the diff first.

What this is for, and it is narrow. The app's clearance sources are American: FDA's interaction
tables and FDA labels. So the Lab has never heard of drugs that are ordinary in a Dutch hospital,
and it said "we do not know this drug", which reads as if the drug were obscure. This table lets
that one message say the true thing instead: the drug is authorised in the EU and our sources do
not reach it. That is a statement about our coverage.

**It is never evidence about an interaction.** It must not appear beside a pair result and must
not soften a silence. One place only, and `test_the_authorisation_fact_lives_in_exactly_one_place`
is what holds that.

**Absence is never a claim.** A name missing here means this extract did not yield it, not that
the drug is unauthorised. Phenprocoumon is spelled fenprocoumon by half of Europe and sodium
valproate hides behind its salt, so the list has holes by construction. A hole costs us the
better sentence and nothing else, which is the only direction this is allowed to fail in.

The source is EMA's own spreadsheet rather than a compiler of it: one request, the primary file,
no third-party licence to reason about. EMA's terms are reproduction with the source acknowledged.

**The file carries pharmacovigilance contact names, emails and phone numbers. We never read those
columns and never store them.** Only the active substance column is parsed.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import zipfile
from collections import Counter
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests

from halflife import config

URL = "https://www.ema.europa.eu/en/documents/other/article-57-product-data_en.xlsx"
OUT = Path(__file__).resolve().parents[1] / "data" / "eu_authorised.csv"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"

# the salt and hydrate words EMA writes after a moiety. Folding them off is what EMA's own
# substance key does, and without it verapamil is absent because the file says verapamil
# hydrochloride. Leading ones too: sodium valproate is the same substance as valproate.
SALTS = """hydrochloride chloride hydrobromide bromide hydroiodide iodide sulfate sulphate
bisulfate hemisulfate nitrate phosphate diphosphate acetate trifluoroacetate maleate fumarate
succinate tartrate bitartrate citrate malate mandelate lactate gluconate glucuronate besilate
besylate mesilate mesylate tosilate tosylate esilate esylate camsilate camsylate napadisilate
pamoate embonate oxalate benzoate salicylate stearate palmitate laurate valerate propionate
dipropionate butyrate caproate decanoate enantate enanthate undecylenate undecanoate hexanoate
octanoate sodium potassium calcium magnesium lithium zinc aluminium meglumine lysine arginine
trometamol tromethamine diolamine olamine ethanolamine benzathine procaine hippurate xinafoate
furoate aceponate acetonide pivalate nicotinate orotate aspartate glutamate adipate carbonate
bicarbonate borate silicate thiocyanate saccharinate""".split()
TRIM = ["anhydrous", "monohydrate", "dihydrate", "trihydrate", "tetrahydrate", "pentahydrate",
        "hemihydrate", "sesquihydrate", "hydrate", "hydrated", "micronised", "micronized",
        "monobasic", "dibasic", "racemic", "ph.eur", "eur", "ph", "usp", "bp"]
# the word that makes the rest of the string a preparation rather than a substance
NOT_A_SUBSTANCE = re.compile(
    r"\b(extract|extractum|tincture|pollen|leaf|leaves|root|flower|herb|bark|seed|fruit|oil|"
    r"water|solution|powder|juice|allergen|vaccine|venom|serum|globulin)\b")


def fold(name: str) -> str:
    """Strip salt and hydrate words from both ends, the way EMA's own substance key does."""
    words = [w for w in name.replace(".", " ").split() if w]
    while len(words) > 1 and (words[-1] in SALTS or words[-1] in TRIM):
        words.pop()
    while len(words) > 1 and words[0] in SALTS:
        words.pop(0)
    return " ".join(words)


def substances(cell: str):
    """One EMA active-substance cell, yielding the moiety names it holds.

    A comma separates a combination most of the time and qualifies a name the rest of it. Splitting
    anyway is safe here, because a fragment nobody would type costs nothing: the only question this
    table ever answers is whether a name somebody typed is an EU substance.
    """
    for bit in re.split(r",|\s/\s|\sand\s", cell.lower()):
        bit = bit.strip().strip(".")
        if not bit or "(" in bit or ")" in bit or any(c.isdigit() for c in bit):
            continue
        if NOT_A_SUBSTANCE.search(bit) or len(bit) > 42 or len(bit.split()) > 5:
            continue
        folded = fold(bit)
        if len(folded) >= 4 and not NOT_A_SUBSTANCE.search(folded):
            yield folded


def read_extract(blob: bytes) -> tuple[Counter, str, int]:
    """Column B of sheet 1, and nothing else. The other columns hold contact details."""
    book = zipfile.ZipFile(BytesIO(blob))
    shared: list[str] = []
    with book.open("xl/sharedStrings.xml") as handle:
        for _, node in ET.iterparse(handle, events=("end",)):
            if node.tag == NS + "si":
                shared.append("".join(t.text or "" for t in node.iter(NS + "t")))
                node.clear()
    found: Counter = Counter()
    revision, rows = "", 0
    with book.open("xl/worksheets/sheet1.xml") as handle:
        for _, node in ET.iterparse(handle, events=("end",)):
            if node.tag != NS + "row":
                continue
            cells = {}
            for cell in node.iter(NS + "c"):
                column = "".join(c for c in (cell.get("r") or "") if c.isalpha())
                if column not in ("A", "B"):
                    continue
                value = cell.find(NS + "v")
                cells[column] = "" if value is None else (
                    shared[int(value.text)] if cell.get("t") == "s" else (value.text or ""))
            node.clear()
            head = (cells.get("A") or "").strip()
            if head.startswith("EMA/") and "Rev." in head:
                revision = head
            body = (cells.get("B") or "").strip()
            if not body or body.lower() == "active substance":
                continue
            rows += 1
            for name in substances(body):
                found[name] += 1
    return found, revision, rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="show the diff and write nothing")
    args = ap.parse_args()

    print(f"fetching {URL}")
    answer = requests.get(URL, headers=config.HTTP_HEADERS, timeout=300)
    answer.raise_for_status()
    found, revision, rows = read_extract(answer.content)
    print(f"{rows} product rows, revision {revision or 'unknown'}, {len(found)} substances")

    # the same self check the FDA rebuild does: a parser that quietly lost most of its rows looks
    # exactly like a day EMA published less, so refuse rather than overwrite the table with it
    if rows < 100_000 or len(found) < 4_000:
        print("ERROR: that is far fewer rows or substances than this file has ever held, "
              "so the parser is more likely wrong than the file. Nothing written.")
        return 1

    was = set()
    if OUT.exists():
        was = {row["substance"] for row in csv.DictReader(OUT.open(encoding="utf-8"))}
    now = set(found)
    print(f"  new: {len(now - was)}  gone: {len(was - now)}  unchanged: {len(now & was)}")
    for name in sorted(was - now)[:20]:
        print(f"    gone: {name}")
    if args.dry_run:
        print("dry run, nothing written")
        return 0

    with OUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["substance", "products", "revision"])
        for name in sorted(found):
            writer.writerow([name, found[name], revision])
    print(f"wrote {OUT} with {len(found)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
