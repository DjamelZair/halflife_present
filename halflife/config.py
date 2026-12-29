"""Central settings for Halflife. Everything I might want to tweak lives here."""

import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# paths, kept relative to the repo root so it works locally and on GitHub Actions
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SAMPLE_DIR = DATA_DIR / "sample"
OUTPUT_ROOT = ROOT / "outputs"
SOURCE_HISTORY = OUTPUT_ROOT / "source_history.csv"  # items per source per day, kept in the repo
WEB_SEARCH_STORE = OUTPUT_ROOT / "web_search.json"  # the last search and what it found per drug, snippets only
WHO_ATC_STORE = OUTPUT_ROOT / "who_atc.json"  # what the WHO index said per drug, so it is asked at most once a month
ADMIN_LOG = OUTPUT_ROOT / "admin_log.csv"  # small things I want to be able to look up, without a push
CYP_TABLE = DATA_DIR / "cyp_reference.csv"
TRANSPORTER_TABLE = DATA_DIR / "transporter_reference.csv"
BRIEF_SCHEMA = DATA_DIR / "brief.schema.json"
ATC_TABLE = DATA_DIR / "atc_reference.csv"
# the pharmacodynamic side. Kept in three files on purpose, see halflife/interactions/pd.py
PD_TARGET_TABLE = DATA_DIR / "pd_targets.csv"        # from an outside source, cached, never typed by hand
TARGET_ALIAS_TABLE = DATA_DIR / "target_aliases.csv"  # that source's target ids mapped onto ours
TARGET_EFFECT_TABLE = DATA_DIR / "target_effects.csv"  # our own small curated part, a source per row
QT_LABEL_TABLE = DATA_DIR / "qt_labels.csv"          # the clinical half of the QT gate, quoted from labels
CONDUCTION_LABEL_TABLE = DATA_DIR / "conduction_labels.csv"  # the second way into the conduction group
CONDUCTION_CRAWL = OUTPUT_ROOT / "conduction_crawl.json"     # who was asked, so silence can be counted
TISSUE_ACCESS_TABLE = DATA_DIR / "tissue_access.csv"         # the hand curated half of the tissue gate
# The Guide to Pharmacology, in its own two files and nowhere else. Its database is ODbL and its
# contents are CC BY-SA 4.0, and share alike only stays off the rest of this repo while every file
# derived from it is separable and labelled. So it never shares a file with ChEMBL, and the two
# loaders in pd.py read both and keep the source_name column that says which row came from where
# ours and not either source's, so it sits outside the gtopdb folder: which curated source we
# kept where two pointed opposite ways, with the paper the decision rests on
SOURCE_CONFLICT_TABLE = DATA_DIR / "source_conflicts.csv"
GTOPDB_TARGET_TABLE = DATA_DIR / "gtopdb" / "gtopdb_targets.csv"
GTOPDB_ALIAS_TABLE = DATA_DIR / "gtopdb" / "gtopdb_target_aliases.csv"

# clean white look with dark navy as the main colour, he likes navy
# one place to change it, everything else reads from here
PALETTE = {
    "navy": "#0B1F3A",       # main colour, headings, substrates
    "steel": "#5B7FA6",      # secondary, inhibitors
    "mist": "#DCE6F2",       # soft fills, cards
    "background": "#F7F9FC", # page background, almost white
    "white": "#FFFFFF",
    "slate": "#475569",      # body text
    "line": "#E2E8F0",       # borders and grid lines
    "accent": "#E2574C",     # used sparingly, inducers and warnings
    # lane tags, from the jewel family in docs/DESIGN.md
    "discovery": "#B45CD6",  # plum
    "toxicology": "#3D5BD9", # cobalt
}
FONT = "Poppins"


# how many items end up in the daily brief: two clinic cards and one discovery card.
# no discovery item that day means three clinic cards, the morning never comes up empty.
# a new EUDA item on a new psychoactive substance replaces the lowest clinic card that day
BRIEF_SIZE = 3
LANE_CARDS = {"clinic": 2, "discovery": 1}
LOOKBACK_DAYS = 2
# regulators publish monthly (CHMP) or a few times a month (FDA), so discovery looks further back
# and the history check makes sure nothing shows up twice
DISCOVERY_LOOKBACK_DAYS = 30
LAREB_LOOKBACK_DAYS = 30  # a couple of signals a month, the history check stops repeats
TOXICOLOGY_LOOKBACK_DAYS = 7  # days since the library added the EUDA record
PHASE3_COMPLETED_WITHIN_DAYS = 730  # results get posted years late, I only want recent trials
# molecule of the day from the discovery card only when 3D and RDKit can cope, so no antibodies
MAX_HEAVY_ATOMS = 100
PUBMED_MAX_RESULTS = 60  # newest first, so with 30 the cap cut off papers before ranking saw them

# clinic lane: interactions, PK, TDM and dosing, tuned for a hospital pharmacist.
# MeSH terms are noexp on purpose: exploded "drug interactions" pulls in drug synergism, so pesticide papers
_TOPICS = (
    # interactions
    '"drug interactions"[MeSH Terms:noexp] OR "drug-drug interaction*"[Title/Abstract] '
    'OR "drug interaction*"[Title] OR "herb-drug interaction*"[Title/Abstract] '
    # pharmacokinetics and TDM
    'OR pharmacokinetic*[Title] OR "population pharmacokinetic*"[Title/Abstract] '
    'OR "physiologically based pharmacokinetic"[Title/Abstract] '
    'OR "therapeutic drug monitoring"[Title/Abstract] OR "model-informed precision dosing"[Title/Abstract] '
    # dosing in special populations, dosing phrases only so radiation dose stays out
    'OR ((dosing[Title] OR "dose adjustment*"[Title/Abstract] OR "dose individuali*"[Title/Abstract] '
    'OR "dose optimi*"[Title/Abstract] OR "dosing regimen*"[Title/Abstract]) '
    'AND (renal[Title/Abstract] OR kidney[Title/Abstract] OR hepatic[Title/Abstract] OR pregnan*[Title/Abstract] '
    'OR paediatric[Title/Abstract] OR pediatric[Title/Abstract] OR neonat*[Title/Abstract] OR elderly[Title/Abstract] '
    'OR "older adults"[Title/Abstract] OR obes*[Title/Abstract] OR "critically ill"[Title/Abstract] '
    'OR "intensive care"[Title/Abstract]))'
)
# fresh records have no MeSH yet, so "animals NOT humans" only drops the ones already indexed as animal only.
# the title list catches the unindexed ones
_NOT_HUMAN = (
    '(animals[MeSH Terms] NOT humans[MeSH Terms]) '
    'OR insect*[Title] OR pest*[Title] OR plant*[Title] OR veterinar*[Title] OR livestock[Title] '
    'OR cattle[Title] OR poultry[Title] OR horse*[Title] OR dogs[Title] OR canine[Title] OR cats[Title] '
    'OR feline[Title] OR goats[Title] OR sheep[Title] OR pigs[Title] OR swine[Title] OR rat[Title] OR rats[Title] '
    'OR mouse[Title] OR mice[Title] OR murine[Title] OR device*[Title] OR radiotherapy[Title]'
)
_NOT_PAPERS = 'comment[Publication Type] OR "published erratum"[Publication Type] OR "retraction of publication"[Publication Type]'
PUBMED_QUERY = f"({_TOPICS}) AND english[Language] NOT ({_NOT_HUMAN}) NOT ({_NOT_PAPERS})"

# discovery lane: first in human, first in class and approvals. Reviews out, those are not news
_DISCOVERY = (
    '"first-in-human"[Title/Abstract] OR "first in human"[Title/Abstract] OR "first-in-class"[Title/Abstract] '
    'OR "first in class"[Title/Abstract] OR "new molecular entit*"[Title/Abstract] '
    'OR "drug approval"[MeSH Terms:noexp] OR ((FDA[Title] OR EMA[Title] OR "European Medicines Agency"[Title]) '
    'AND approv*[Title] AND (drug*[Title] OR therap*[Title] OR medicine*[Title]))'
)
PUBMED_DISCOVERY_QUERY = (
    f"({_DISCOVERY}) AND english[Language] NOT ({_NOT_HUMAN}) "
    f'NOT ({_NOT_PAPERS} OR review[Publication Type] OR "systematic review"[Publication Type])'
)
TRIALS_QUERY = "drug interaction OR pharmacokinetics"

# api keys, only read from the environment, never hardcoded
NCBI_EMAIL = os.getenv("NCBI_EMAIL", "")
NCBI_API_KEY = os.getenv("NCBI_API_KEY", "")
# the Guide to Pharmacology. It goes in a GTP-API-Key header and never in a URL, so an error's
# text is safe to log, which is the whole reason for choosing the header over a query parameter.
# test_the_gtopdb_key_can_never_reach_a_url fails if any code puts it in one
GTOPDB_API_KEY = os.getenv("GTOPDB_API_KEY", "")
GTOPDB_SERVICES = "https://www.guidetopharmacology.org/services"
GTOPDB_SECONDS_BETWEEN = 1.1  # their limit is about 60 a minute
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "")  # optional, without it the web search is skipped

# the language model is Mistral 7B on our own machine through Ollama, no paid api and nothing from Claude.
# when Ollama isn't running the brief is made in plain mode, so the model is never a reason for a missing morning
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
MISTRAL_ON = os.getenv("HALFLIFE_MISTRAL", "1") != "0"
MISTRAL_BUDGET_SECONDS = 1200  # all cards together. past this the rest stays plain, the run must finish
MISTRAL_CACHE = ROOT / ".cache" / "mistral"
MISTRAL_LOG = OUTPUT_ROOT / "llm_calls.jsonl"  # no text in here, only hashes, timings and token counts

# ntfy topic name, pick something long and random since anyone who knows it can read it
NTFY_TOPIC = os.getenv("NTFY_TOPIC", "")
APP_URL = os.getenv("APP_URL", "")
ADMIN_NTFY_TOPIC = os.getenv("ADMIN_NTFY_TOPIC", "")  # my own alerts, never the topic he subscribes to
ACTIONS_URL = "https://github.com/DjamelZair/halflife_present/actions"
NO_RUN_ALARM_HOURS = 50  # two days and a bit, ntfy schedules up to 3 days ahead
# zero items is normal for these most days, and their parsers raise when the page breaks. no alert for zero at all.
# FDA approves about one new molecule a week, a broken page already counts as an error (fda_novel.fetch_page)
ZERO_IS_NORMAL = {"EUDA", "FDA"}
# Lareb can have a month without a signal. no alert on the first day, one notice on the second
QUIET_SOURCES = {"Lareb"}
# the job runs the evening before, the push is scheduled for this time
PUSH_TIMEZONE = "Europe/Amsterdam"
PUSH_HOUR = 7
PUSH_MINUTE = 30

HTTP_TIMEOUT = 30
# say who I am. fda.gov sends the default python-requests agent to an abuse page, an honest name is fine
HTTP_HEADERS = {"User-Agent": "halflife/0.1 (personal pharmacology news digest; "
                              "https://github.com/DjamelZair/halflife_present)"}


DEMO_DIR_NAME = "demo"  # demo runs go here, never in a dated folder, and git ignores it


def molecule_image_path(day: str) -> str:
    # dated, so a failed deploy gives a missing picture and never the molecule of another day
    return f"data/molecule-{day}.png"


def output_dir(day: date | None = None, demo: bool = False) -> Path:
    """Every run gets its own dated folder with figures and data split out."""
    day = day or date.today()
    out = OUTPUT_ROOT / (DEMO_DIR_NAME if demo else day.isoformat())
    (out / "figures").mkdir(parents=True, exist_ok=True)
    (out / "data").mkdir(parents=True, exist_ok=True)
    return out


def dated_output_dirs() -> list[Path]:
    """Every live run, newest first."""
    if not OUTPUT_ROOT.exists():
        return []
    return sorted((p for p in OUTPUT_ROOT.iterdir() if p.is_dir() and p.name != DEMO_DIR_NAME), reverse=True)
