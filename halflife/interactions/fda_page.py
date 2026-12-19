"""Reads the FDA page on drugs that interact with CYP enzymes and transporters, both the enzyme and the
transporter columns.

The cells are written by hand and it shows: "P-gp ; OCT2", "BCRP and P-gp transporters", "OATP1B1 13" where 13 is a
footnote, "3A; 2C9 moderate inhibitor", "2C8 and 3A moderately sensitive substrate". Everything odd I found on the
live page has a test.

The role of a row never comes from the words in the cell, it comes from the column it sits in. The column headers
are FDA's own categories, the cell wording wanders ("moderate sensitive", "moderately sensitive", "moderate").
The cell only says which enzymes and which footnotes.
"""

import html
import re

PAGE = ("https://www.fda.gov/drugs/drug-interactions-labeling/"
        "healthcare-professionals-fdas-examples-drugs-interact-cyp-enzymes-and-transporter-systems")
# every transporter on the page. a name that is not here stops the update, so nothing can drop out silently
TRANSPORTERS = ("P-gp", "BCRP", "OATP1B1", "OATP1B3", "OAT1", "OAT3", "OCT2", "MATE1", "MATE2-K")
GROUPS = {"OATP1B": ("OATP1B1", "OATP1B3")}  # the page sometimes names the family
# facts FDA only gives in a footnote, the table cell is empty. the text has to still be there, or the update stops
FOOTNOTE_FACTS = [
    {"footnote": "Those pro-drugs are substrates of P-gp", "role": "substrate", "transporters": ("P-gp",),
     "drugs": ("adefovir dipivoxil", "oseltamivir", "tenofovir alafenamide", "tenofovir disoproxil")},
    {"footnote": "also substrates of OATP1B transporter", "role": "substrate", "transporters": GROUPS["OATP1B"],
     "drugs": ("selexipag",)},
]


# every enzyme on the page. an enzyme that is not here stops the update, same rule as the transporters
ENZYMES = ("1A2", "2B6", "2C8", "2C9", "2C19", "2D6", "3A")
# the enzyme columns, header to role. the header is the category, so "3A moderate substrate" still lands in
# moderate sensitive substrate, which is the column FDA put it in
CYP_COLUMNS = {
    "CYP Strg INH": "strong inhibitor",
    "CYP Mod INH": "moderate inhibitor",
    "CYP WK INH": "weak inhibitor",
    "CYP Strg IND": "strong inducer",
    "CYP Mod IND": "moderate inducer",
    "CYP WK IND": "weak inducer",
    "CYP SENS SUB": "sensitive substrate",
    "CYP Mod SENS SUB": "moderate sensitive substrate",
}
ROLE_WORDS = re.compile(r"\b(?:strong|strg|moderate|moderately|weak|wk|sensitive|sens|inhibitors?|inducers?"
                        r"|substrates?|and)\b", re.I)


def _text(cell: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", cell))).strip().replace("’", "'")


def _rows(table: str) -> list[list[str]]:
    return [[_text(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S)]
            for tr in re.findall(r"<tr.*?</tr>", table, re.S)]


def _main_table(page: str) -> str:
    """The big drug table. The others on the page only explain what strong, moderate and weak mean."""
    tables = re.findall(r"<table.*?</table>", page, re.S)
    if not tables:
        raise ValueError("no tables on the FDA page, layout changed?")
    return tables[0]


def current_as_of(page: str) -> str:
    """The date FDA itself gives the page, as yyyy-mm-dd."""
    match = re.search(r"Content current as of.*?<time[^>]*datetime=\"(\d{4}-\d{2}-\d{2})", page, re.S)
    if not match:
        raise ValueError("no date on the FDA page, layout changed?")
    return match.group(1)


def footnotes(page: str) -> dict[str, str]:
    start = page.find(">Footnotes<")
    end = page.find("Content current as of", start)
    if start < 0 or end < 0:
        return {}
    text = _text(page[start:end]).removeprefix("> Footnotes").removeprefix(">Footnotes").replace("Footnotes", "", 1).strip(" >")
    parts = re.split(r"(?:^|\s)(\d{1,2})\s+(?=[A-Z])", text)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}


def parse_cell(cell: str) -> tuple[list[str], list[str]]:
    """The transporters a cell names and the footnote numbers on them. "OATP1B1 13 ; OATP1B3 13 inhibitor"."""
    notes = re.findall(r"(?<=[\w-])\s+(\d{1,2})(?=\s*(?:;|$|\s(?:inhibitor|substrate)))", cell)
    text = re.sub(r"\b(?:inhibitors?|substrates?|transporters?)\b", " ", cell)
    names = []
    for token in re.split(r";| and ", text):
        token = re.sub(r"\s+\d{1,2}\s*$", "", token.strip())
        if token:
            names.extend(GROUPS.get(token, (token,)))
    unknown = [n for n in names if n not in TRANSPORTERS]
    if unknown:
        raise ValueError(f"new transporter on the FDA page: {unknown} in {cell!r}")
    return names, notes


def parse_enzyme_cell(cell: str, role: str) -> list[tuple[str, list[str]]]:
    """The enzymes a cell names, each with its own footnote numbers. "1A2 20 ; 3A moderate inhibitor"."""
    kind = role.split()[-1]  # inhibitor, inducer or substrate
    if kind not in cell.lower():
        # the columns moved, or FDA started writing something else in them
        raise ValueError(f"an enzyme cell in the {role} column does not say {kind}: {cell!r}")
    found: list[tuple[str, list[str]]] = []
    for token in ROLE_WORDS.sub(" ", cell).replace(";", " ").replace(",", " ").split():
        token = re.sub(r"^CYP", "", token, flags=re.I)  # FDA writes "3A" nearly always and "CYP3A" once
        if token.isdigit():
            # a footnote belongs to the enzyme in front of it, "1A2 20 ; 3A" is only the 1A2 that has the note
            if found:
                found[-1][1].append(token)
            continue
        if len(token) == 1 and token.isalpha():
            continue  # a stray marker with no footnote behind it, cenobamate has a "b"
        if token not in ENZYMES:
            raise ValueError(f"new enzyme on the FDA page: {token!r} in {cell!r}")
        found.append((f"CYP{token}", []))
    return found


def parse_cyps(page: str) -> list[dict]:
    """One row per drug, enzyme and role, from the enzyme columns."""
    rows = _rows(_main_table(page))
    header = rows[0]
    missing = [h for h in CYP_COLUMNS if h not in header]
    if missing:
        raise ValueError(f"the enzyme columns moved on the FDA page: {missing} not in {header}")
    notes = footnotes(page)
    out = []
    for row in rows[1:]:
        name, name_notes = parse_drug_name(row[0])
        for head, role in CYP_COLUMNS.items():
            column = header.index(head)
            if len(row) <= column or not row[column]:
                continue
            for enzyme, cell_notes in parse_enzyme_cell(row[column], role):
                note = " ".join(notes[n] for n in dict.fromkeys(cell_notes + name_notes) if n in notes)
                out.append({"fda_name": name, "enzyme": enzyme, "role": role, "note": note})
    return out


def cells_per_role(page: str) -> dict[str, int]:
    """How many drugs FDA's own enzyme columns hold, counted without the cell parser.

    An independent count, so a row the parser silently drops shows up as a mismatch.
    """
    rows = _rows(_main_table(page))
    header = rows[0]
    return {role: sum(1 for row in rows[1:] if len(row) > header.index(head) and row[header.index(head)].strip())
            for head, role in CYP_COLUMNS.items()}


# a hand copied list breaks off mid alphabet. a real list of this many drugs almost always reaches the
# back of the alphabet, so anything ending before this letter is worth a look
MIN_LIST = 6
LAST_LETTER = "r"


def truncation_suspects(rows: list[dict], column: str) -> list[str]:
    """Lists that end suspiciously early in the alphabet. A rough check, it only ever reports."""
    lists: dict[tuple[str, str], list[str]] = {}
    for row in rows:
        lists.setdefault((row[column], row["role"]), []).append(row["fda_name"].lower())
    return [f"{key[0]} {key[1]}: {len(names)} drugs, ends at {max(names)}"
            for key, names in sorted(lists.items())
            if len(names) >= MIN_LIST and max(names)[0] < LAST_LETTER]


# FDA capitalises a lot of names simply because they open the cell, so the table is lowercase. These few carry a
# capital that means something: a stereo descriptor, the letter of a penicillin, a proper noun
KEEP_CASE = re.compile(r"^[rs]-|^penicillin g$|^st\. john")


def parse_drug_name(cell: str) -> tuple[str, list[str]]:
    """"rolapitant 17" becomes rolapitant and footnote 17."""
    match = re.match(r"^(.*?[^\d\s,])((?:\s+\d{1,2},?)*)$", cell.strip())
    name = match.group(1)
    return (name if KEEP_CASE.search(name.lower()) else name.lower()), re.findall(r"\d{1,2}", match.group(2))


def parse_transporters(page: str) -> list[dict]:
    """One row per drug, transporter and role."""
    rows = _rows(_main_table(page))
    header = rows[0]
    try:
        columns = {"inhibitor": header.index("TRNSP INH"), "substrate": header.index("TRNSP SUB")}
    except ValueError as e:
        raise ValueError(f"the transporter columns moved on the FDA page: {header}") from e
    notes = footnotes(page)
    out = []
    for row in rows[1:]:
        name, name_notes = parse_drug_name(row[0])
        for role, column in columns.items():
            if len(row) <= column or not row[column]:
                continue
            transporters, cell_notes = parse_cell(row[column])
            note = " ".join(notes[n] for n in dict.fromkeys(cell_notes + name_notes) if n in notes)
            out.extend({"fda_name": name, "transporter": t, "role": role, "note": note} for t in transporters)
    for fact in FOOTNOTE_FACTS:
        text = next((t for t in notes.values() if fact["footnote"] in t), None)
        if text is None:
            raise ValueError(f"an FDA footnote changed, it no longer says: {fact['footnote']}")
        out.extend({"fda_name": drug, "transporter": t, "role": fact["role"], "note": text}
                   for drug in fact["drugs"] for t in fact["transporters"])
    return out
