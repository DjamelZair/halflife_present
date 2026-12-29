"""Tests that run without internet. I run these before every push: pytest -q"""

import difflib
import importlib.util
import io
import json
import logging
import os
import csv
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
from unittest import mock

import pytest
import requests

from halflife import config
from halflife.interactions import cyp, model
from halflife.molecules import properties
from halflife.names import normalise_query, to_inn
from halflife.rank import rank, score
from halflife.sources.base import Item
from halflife.sources.collect import load_sample


# names

def test_us_names_become_european():
    assert to_inn("rifampin") == "rifampicin"
    assert to_inn("Acetaminophen") == "paracetamol"
    assert to_inn("midazolam") == "midazolam"


def test_search_terms_cover_both_spellings():
    assert set(normalise_query("paracetamol")) == {"paracetamol", "acetaminophen"}


# fda table

def test_table_uses_european_names_only():
    drugs = set(cyp.load_table()["drug"].str.lower())
    assert "rifampicin" in drugs and "rifampin" not in drugs


def test_known_pairs_from_the_fda_table():
    # ceritinib strong CYP3A inhibitor, rivaroxaban moderate sensitive CYP3A substrate
    f = cyp.check_pair("ceritinib", "rivaroxaban")
    assert len(f) == 1 and f[0].enzyme == "CYP3A" and f[0].direction == "up"
    # rifampicin induces CYP3A, midazolam is a sensitive CYP3A substrate
    f = cyp.check_pair("midazolam", "rifampicin")
    assert any(x.enzyme == "CYP3A" and x.direction == "down" for x in f)
    # ciprofloxacin is a MODERATE CYP1A2 inhibitor in the FDA table, not strong
    roles = cyp.roles_for("ciprofloxacin")
    assert "moderate inhibitor" in set(roles[roles["enzyme"] == "CYP1A2"]["role"])


def test_daily_pair_is_a_real_interaction_and_changes_by_day():
    from datetime import date, timedelta
    start = date(2026, 12, 25)
    days = [start + timedelta(days=k) for k in range(14)]
    pairs = [cyp.daily_pair(d) for d in days]
    for victim, perpetrator in pairs:
        assert cyp.interacts(victim, perpetrator), (victim, perpetrator)  # same enzyme or transporter, right roles
    assert cyp.daily_pair(start) == pairs[0]  # stable within a day
    assert len(set(pairs)) == len(pairs)  # no repeats in two weeks
    assert len({v for v, _ in pairs}) > 7  # and not the same victim day after day


def test_news_pair_wins_over_the_daily_pair():
    from datetime import date
    from halflife.pipeline import pick_pair
    from halflife.summarise.brief import Card
    card = Card("t", "", "", "", "PubMed", "https://example.org", True, "t",
                drugs=["clarithromycin", "midazolam"])
    a, b, kind = pick_pair([card], date(2026, 12, 25))
    assert {a, b} == {"clarithromycin", "midazolam"}
    # a pair out of the news is a clearance pair by construction: cyp.interacts is what found it
    assert kind == "clearance"
    # and with no news pair the two kinds alternate, so neither goes a day without a morning. this
    # is the fix for the body side having no route that arrives by itself: the pair of the day came
    # from the FDA table, and most drugs with a body finding have no row in it
    from halflife.interactions import pd as pd_side
    odd, even = date(2026, 12, 25), date(2026, 12, 26)
    assert odd.toordinal() % 2 and not even.toordinal() % 2
    a, b, kind = pick_pair([], odd)
    assert kind == "body" and (a, b) == pd_side.daily_pair(odd)
    a, b, kind = pick_pair([], even)
    assert kind == "clearance" and (a, b) == cyp.daily_pair(even)
    # the body pair really is one our kinetic list could never have offered
    assert pd_side.findings(*pd_side.daily_pair(odd)), "a body morning with no body finding"


def test_find_drugs_in_text():
    text = "Co-administration of rivaroxaban with ceritinib raised exposure."
    assert set(cyp.find_drugs(text)) == {"rivaroxaban", "ceritinib"}


# model

def test_no_inhibition_means_no_change():
    assert model.auc_ratio(0.9, 0) == pytest.approx(1.0)




def test_illustrative_values_match_fda_categories():
    # strong inhibitor with sensitive substrate should be at least 5x
    assert model.auc_ratio(0.9, 50) >= 5
    # strong inducer with sensitive substrate should be 80 percent lower or more
    assert model.auc_ratio(0.9, induction_fold=10) <= 0.2
    assert model.category(6) == "strong increase"
    assert model.category(0.1) == "strong decrease"
    assert model.category(1.1) == "no meaningful change"


def test_concentration_curve_auc_scales_with_ratio():
    t, before, after = model.concentration_curve(3.0, hours=400, points=40000)
    ratio = after.sum() / before.sum()  # same grid, so plain sums compare the areas
    assert ratio == pytest.approx(3.0, rel=0.02)


# molecules

def test_sample_molecules_match_known_formulas():
    mols = json.loads((config.SAMPLE_DIR / "molecules.json").read_text())["molecules"]
    expected = {"rivaroxaban": "C19H18ClN3O5S", "midazolam": "C18H13ClFN3",
                "caffeine": "C8H10N4O2", "paracetamol": "C8H9NO2"}
    for name, formula in expected.items():
        assert properties.describe(mols[name])["Formula"] == formula


def test_conformer_builds():
    assert "V2000" in properties.conformer_molblock("CC(=O)Nc1ccc(O)cc1")


# ranking

def test_interaction_paper_ranks_first_in_sample():
    # lanes are ranked apart, discovery scores sit on their own scale
    items = rank([it for it in load_sample() if it.lane == "clinic"])
    assert "rivaroxaban" in items[0].title.lower()


def test_ema_outranks_other_discovery_sources_in_sample():
    items = rank([it for it in load_sample() if it.lane == "discovery"])
    assert [it.source for it in items] == ["EMA", "FDA", "ClinicalTrials.gov"]


def test_animal_study_is_penalised():
    human = Item("PubMed", "Drug-drug interaction study", "pharmacokinetics in patients", "", "")
    rat = Item("PubMed", "Drug-drug interaction study", "pharmacokinetics in rats", "", "")
    assert score(human) > score(rat)


# sources

# trimmed from a real efetch record: the paper's own ids, then a reference with its own DOI
PUBMED_XML = b"""<PubmedArticleSet><PubmedArticle>
<MedlineCitation><PMID>41000001</PMID><Article>
<Journal><Title>Clinical pharmacokinetics</Title><JournalIssue><PubDate><Year>2026</Year></PubDate></JournalIssue></Journal>
<ArticleTitle>Mycophenolate dosing in kidney transplant</ArticleTitle>
<Abstract><AbstractText>Some abstract.</AbstractText></Abstract>
</Article>
<CommentsCorrectionsList><CommentsCorrections><PMID>12345</PMID></CommentsCorrections></CommentsCorrectionsList>
</MedlineCitation>
<PubmedData>
<ArticleIdList><ArticleId IdType="pubmed">41000001</ArticleId><ArticleId IdType="doi">10.1007/s40262-026-01707-4</ArticleId></ArticleIdList>
<ReferenceList><Reference><Citation>Old paper.</Citation>
<ArticleIdList><ArticleId IdType="doi">10.1208/s12248-009-9133-0</ArticleId></ArticleIdList></Reference></ReferenceList>
</PubmedData>
</PubmedArticle></PubmedArticleSet>"""


def test_pubmed_uses_the_papers_own_doi_not_a_reference():
    from halflife.sources.pubmed import parse_articles
    [item] = parse_articles(PUBMED_XML)
    assert item.url == "https://doi.org/10.1007/s40262-026-01707-4"
    assert item.identifier == "10.1007/s40262-026-01707-4"


def test_pubmed_query_stays_on_human_pharmacology():
    q = config.PUBMED_QUERY
    assert '"drug interactions"[MeSH Terms:noexp]' in q  # exploded it brings in pesticide synergy papers
    assert "drug discovery" not in q.lower()
    assert q.count("(") == q.count(")")


def test_pubmed_falls_back_to_the_pubmed_page_without_doi():
    from halflife.sources.pubmed import parse_articles
    xml = PUBMED_XML.replace(b'<ArticleId IdType="doi">10.1007/s40262-026-01707-4</ArticleId>', b"")
    [item] = parse_articles(xml)
    assert item.url == "https://pubmed.ncbi.nlm.nih.gov/41000001/"  # not the reference's DOI


# whole pipeline

def test_demo_run_writes_all_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_ROOT", tmp_path)
    from halflife.pipeline import run
    result = run(demo=True, push=False)
    out = tmp_path / config.DEMO_DIR_NAME
    assert not (tmp_path / result["date"]).exists()  # demo never takes the dated folder
    for f in ("poster.html", "data/brief.json", "data/brief.csv", "data/items.csv",
              "figures/molecule.png", "figures/interaction_network.png", "figures/auc_ratio.png",
              "figures/concentration_curve.png", "figures/sources_overview.png"):
        assert (out / f).exists(), f
    assert result["pair"]["a"] in {"ceritinib", "rivaroxaban"}
    assert "abstract" not in (out / "data/items.csv").read_text().splitlines()[0]  # repo goes public


def test_output_dirs_ignore_the_demo_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_ROOT", tmp_path)
    (tmp_path / config.DEMO_DIR_NAME).mkdir()
    assert config.dated_output_dirs() == []  # only the demo so far
    (tmp_path / "2026-10-29").mkdir()
    (tmp_path / "2026-10-30").mkdir()
    assert [p.name for p in config.dated_output_dirs()] == ["2026-10-30", "2026-10-29"]  # "demo" sorts after dates, must not win


# discovery lane and the Dutch sources, all offline with trimmed copies of real records

def _ema_row(**kw):
    row = {"category": "Human", "name_of_medicine": "Rasonque", "ema_product_number": "EMEA/H/C/006500",
           "active_substance": "daraxonrasib", "international_non_proprietary_name_common_name": "Daraxonrasib",
           "opinion_status": "Positive", "opinion_adopted_date": "15/10/2026", "marketing_authorisation_date": "",
           "generic": "No", "biosimilar": "No", "orphan_medicine": "Yes",
           "therapeutic_indication": "Rasonque is indicated for the treatment of adult patients with metastatic "
                                     "pancreatic adenocarcinoma.&nbsp;More text.",
           "medicine_url": "https://www.ema.europa.eu/en/medicines/human/EPAR/rasonque"}
    row.update(kw)
    return row


def test_ema_uses_the_inn_never_the_brand():
    from halflife.sources.ema import parse_medicines
    [it] = parse_medicines([_ema_row()], since="2026-10-01")
    assert it.title == "Daraxonrasib recommended by EMA for adult patients with metastatic pancreatic adenocarcinoma"
    assert "rasonque" not in f"{it.title} {it.abstract}".lower()
    assert it.lane == "discovery" and it.extra["drugs"] == ["daraxonrasib"]
    assert it.extra["flags"][:2] == ["new active substance", "orphan"]


def test_ema_skips_generics_biosimilars_negatives_and_old_news():
    from halflife.sources.ema import parse_medicines
    rows = [_ema_row(generic="Yes"), _ema_row(biosimilar="Yes"), _ema_row(opinion_status="Negative"),
            _ema_row(opinion_adopted_date="15/08/2026"), _ema_row(category="Veterinary")]
    assert parse_medicines(rows, since="2026-10-01") == []


def test_ema_strips_salts_and_knows_old_substances():
    from halflife.sources.ema import parse_medicines
    rows = [_ema_row(name_of_medicine="Kizfizo", active_substance="temozolomide", orphan_medicine="No",
                     therapeutic_indication="Kizfizo is indicated for glioblastoma."),
            _ema_row(name_of_medicine="Temodal", active_substance="temozolomide",
                     opinion_adopted_date="", marketing_authorisation_date="26/01/1999"),
            _ema_row(name_of_medicine="Foundayo", active_substance="orforglipron hemicalcium")]
    items = {it.extra["drugs"][0]: it for it in parse_medicines(rows, since="2026-10-01")}
    assert set(items) == {"temozolomide", "orforglipron"}
    assert "new active substance" not in items["temozolomide"].extra["flags"]
    assert "new active substance" in items["orforglipron"].extra["flags"]


FDA_PAGE = """<table><tr><th>No.</th><th>Drug Name</th><th>Active Ingredient</th><th>Approval Date</th>
<th>FDA-approved use on approval date*</th></tr>
<tr><td>47.</td><td>Hibsago</td><td>bepirovirsen<br>&nbsp;</td><td>10/20/2026</td>
<td>To treat chronic hepatitis B virus infection in certain adults</td></tr>
<tr><td>45.</td><td>Emcitate</td><td>tiratricol</td><td>9/28/2026</td><td>To treat MCT8 deficiency</td></tr></table>"""


def test_fda_page_gives_inn_headlines_without_brands():
    from halflife.sources.fda_novel import _rows_to_items, parse_page
    rows = parse_page(FDA_PAGE)
    assert [r["ingredient"] for r in rows] == ["bepirovirsen", "tiratricol"]
    [it] = _rows_to_items(rows, since="2026-10-01", page_url="https://www.fda.gov/x")
    assert it.title == "Bepirovirsen approved by the FDA for chronic hepatitis B virus infection in certain adults"
    assert "hibsago" not in it.title.lower() and it.lane == "discovery"


def test_fda_falls_back_to_openfda_when_the_page_parses_empty(monkeypatch, caplog):
    from halflife.sources import fda_novel

    class Page:
        text = "<html>redesigned, no table</html>"
        def raise_for_status(self): pass

    monkeypatch.setattr(fda_novel.requests, "get", lambda *a, **k: Page())
    monkeypatch.setattr(fda_novel, "fetch_openfda", lambda since: ["backup used"])
    assert fda_novel.fetch() == ["backup used"]
    assert "zero rows" in caplog.text


def test_a_failing_source_never_stops_the_morning(monkeypatch):
    from halflife.sources import collect

    def broken():
        raise ConnectionError("FDA and openFDA both down")

    monkeypatch.setattr(collect, "SOURCES", {"FDA": broken, "Clinic": lambda: [Item("PubMed", "t", "a", "u", "")]})
    items, status = collect.collect_all()
    assert len(items) == 1 and "FDA" in status["errors"]


LAREB_RSS = b"""<rss><channel>
<item><id>12239</id><title>Kans op leverschade bij ocrelizumab  </title><description>Mensen die ocrelizumab
gebruiken hebben een hoger risico op leverschade.</description><atc>L04AG08 </atc>
<pubDate> Thu, 08 Oct 2026 11:15:09 G10T </pubDate><link>https://www.lareb.nl/news/kans-op-leverschade/</link></item>
<item><id>1</id><title>Coronavaccinatie? Doe mee aan ons vragenlijstonderzoek!</title><description>x</description>
<atc>J07BN01</atc><pubDate>Mon, 12 Oct 2026 10:00:00 GMT</pubDate><link>https://www.lareb.nl/news/a/</link></item>
<item><id>2</id><title>Nieuwe website</title><description>x</description><atc></atc>
<pubDate>Mon, 12 Oct 2026 10:00:00 GMT</pubDate><link>https://www.lareb.nl/news/b/</link></item>
</channel></rss>"""


def test_lareb_keeps_signals_only_and_reads_the_broken_date():
    from halflife.sources.lareb import parse_rss
    [it] = parse_rss(LAREB_RSS, since="2026-10-01")
    assert it.title == "Kans op leverschade bij ocrelizumab"
    assert it.date == "2026-10-08" and it.lane == "clinic"
    assert parse_rss(LAREB_RSS, since="2026-10-09") == []


def test_phase3_keeps_drug_names_and_drops_placebo():
    from halflife.sources.trials import parse_phase3
    study = {"protocolSection": {
        "identificationModule": {"nctId": "NCT06192108", "briefTitle": "Orforglipron compared with dapagliflozin"},
        "statusModule": {"resultsFirstPostDateStruct": {"date": "2026-10-16"}},
        "descriptionModule": {"briefSummary": "A phase 3 study."},
        "armsInterventionsModule": {"interventions": [
            {"type": "DRUG", "name": "Orforglipron"}, {"type": "DRUG", "name": "Placebo"},
            {"type": "DRUG", "name": "Calaspargase pegol (S95015)"}, {"type": "OTHER", "name": "Quality of life"}]}}}
    [it] = parse_phase3([study])
    assert it.extra["drugs"] == ["orforglipron", "calaspargase pegol"]
    assert it.url.endswith("?tab=results") and it.lane == "discovery"


# lanes in the brief

def _items(n_clinic, n_discovery):
    clinic = [Item("PubMed", f"Drug-drug interaction study {i}", "pharmacokinetics in patients",
                   f"https://c/{i}", "2026") for i in range(n_clinic)]
    disc = [Item("EMA", f"Drug {i} recommended by EMA", "x", f"https://d/{i}", "2026", lane="discovery")
            for i in range(n_discovery)]
    return clinic + disc


def test_brief_has_two_clinic_and_one_discovery_card():
    from halflife.summarise.brief import build_brief
    cards, _ = build_brief(_items(5, 3))
    assert [c.lane for c in cards] == ["clinic", "clinic", "discovery"]


def test_brief_fills_up_with_clinic_when_discovery_is_empty():
    from halflife.summarise.brief import build_brief
    cards, _ = build_brief(_items(5, 0))
    assert [c.lane for c in cards] == ["clinic"] * 3
    cards, _ = build_brief(_items(1, 4))  # and the other way round
    assert [c.lane for c in cards] == ["clinic", "discovery", "discovery"]


def test_brief_never_repeats_what_he_already_saw():
    from halflife.summarise.brief import build_brief
    cards, _ = build_brief(_items(5, 2), exclude={"https://d/0", "https://c/0"})
    urls = {c.url for c in cards}
    assert "https://d/0" not in urls and "https://c/0" not in urls
    assert "https://d/1" in urls


def test_history_reads_earlier_days_only(tmp_path, monkeypatch):
    from datetime import date
    from halflife import history
    monkeypatch.setattr(config, "OUTPUT_ROOT", tmp_path)
    for name, url in (("2026-10-29", "https://old"), ("2026-10-30", "https://today"), ("demo", "https://demo")):
        (tmp_path / name / "data").mkdir(parents=True)
        (tmp_path / name / "data" / "brief.json").write_text(json.dumps({"cards": [{"url": url}]}))
    assert history.shown_urls(before=date(2026, 10, 30)) == {"https://old"}


def test_molecule_comes_from_the_discovery_card_when_small(monkeypatch):
    from halflife import pipeline
    from halflife.molecules.pubchem import Compound
    from halflife.summarise.brief import Card
    smiles = {"daraxonrasib": "CC(=O)Nc1ccc(O)cc1",       # stand in, only the size matters here
              "bigpeptide": "C" * 120}
    monkeypatch.setattr(pipeline.pubchem, "fetch", lambda d: Compound(name=d, smiles=smiles[d], source="test"))
    card = lambda drugs, lane: Card("t", "", "", "", "EMA", "u", True, "t", drugs=drugs, lane=lane)
    assert pipeline.discovery_molecule([card(["daraxonrasib"], "discovery")], demo=False).name == "daraxonrasib"
    assert pipeline.discovery_molecule([card(["bigpeptide"], "discovery")], demo=False) is None
    assert pipeline.discovery_molecule([card(["daraxonrasib"], "clinic")], demo=False) is None


# Lareb slot and the toxicology lane

def test_a_new_lareb_signal_always_gets_a_clinic_slot():
    from halflife.summarise.brief import build_brief
    lareb = Item("Lareb", "Kans op leverschade bij ocrelizumab", "x", "https://lareb/1", "2026-10-08")
    older = Item("Lareb", "Boezemfibrilleren bij omega 3", "x", "https://lareb/0", "2026-10-01")
    cards, _ = build_brief(_items(5, 1) + [older, lareb])
    clinic = [c.url for c in cards if c.lane == "clinic"]
    assert len(clinic) == 2 and "https://lareb/1" in clinic  # the newest signal, next to the best paper
    assert "https://lareb/0" not in clinic
    # shown before, so no slot today: the older signal steps up
    cards, _ = build_brief(_items(5, 1) + [older, lareb], exclude={"https://lareb/1"})
    assert "https://lareb/0" in [c.url for c in cards]
    # and no slot when there is no signal at all
    cards, _ = build_brief(_items(5, 1), exclude={"https://lareb/1", "https://lareb/0"})
    assert [c.url for c in cards if c.lane == "clinic"] == ["https://c/0", "https://c/1"]


def test_toxicology_replaces_the_lowest_clinic_card():
    from halflife.summarise.brief import build_brief
    tox = Item("EUDA", "EUDA initial report: spirochlorphine", "x", "https://euda/1", "2026-10-29",
               extra={"why": "An initial report is the first EU level step."}, lane="toxicology")
    cards, _ = build_brief(_items(5, 1) + [tox])
    assert [c.lane for c in cards] == ["clinic", "toxicology", "discovery"]
    assert cards[0].url == "https://c/0"  # the best clinic card stays
    assert cards[1].why.startswith("An initial report")


NPS_PAGE = """<p>European Union Drugs Agency. (2026) <a href="https://www.drugsandalcohol.ie/45831/"><em>EUDA initial report
on the new psychoactive substance: 8-[1-(4-chlorophenyl)ethyl]-1-phenyl-1,3,8-triazaspiro[4.5]decan-4-one
(spirochlorphine).</em></a> Lisbon: EUDA.</p>
<p>European Union Drugs Agency. (2026) <a href="https://www.drugsandalcohol.ie/47092/"><em>European Web Survey on Drugs
2024.</em></a></p>
<p>European Monitoring Centre for Drugs and Drug Addiction. (2020) <a href="https://www.drugsandalcohol.ie/30001/">
<em>EMCDDA initial report on the new psychoactive substance MDMB-4en-PINACA.</em></a></p>"""

RECORD_PAGE = """<meta name="eprints.datestamp" content="2026-10-29 13:58:27" />
<meta name="eprints.title" content="EUDA initial report on the new psychoactive substance: 8-[1-(4-chlorophenyl)ethyl]-1-phenyl-1,3,8-triazaspiro[4.5]decan-4-one (spirochlorphine)" />
<a href="https://www.euda.europa.eu/publications/initial-reports/spirochlorphine_en">EUDA</a>"""


def test_euda_keeps_only_recent_nps_documents_and_links_to_euda():
    from halflife.sources.euda import parse_record, parse_subject, to_item
    [entry] = parse_subject(NPS_PAGE, min_year=2025)  # the survey and the 2020 report drop out
    assert entry["kind"] == "initial report"
    it = to_item(entry, parse_record(RECORD_PAGE))
    assert it.title == "EUDA initial report: spirochlorphine"
    assert it.url == "https://www.euda.europa.eu/publications/initial-reports/spirochlorphine_en"
    assert it.date == "2026-10-29" and it.lane == "toxicology"
    # no EUDA link on the record, then the library record that credits EUDA
    no_link = parse_record(RECORD_PAGE.split("<a ")[0])
    assert to_item(entry, no_link).url == "https://www.drugsandalcohol.ie/45831/"


# web app data

def test_topic_rules():
    from halflife.topics import topic_for
    assert topic_for("clinic", "PubMed, J", "A drug-drug interaction study of TDM") == "Interaction"  # first match wins
    assert topic_for("clinic", "PubMed, J", "Therapeutic drug monitoring for vancomycin") == "TDM"
    assert topic_for("clinic", "Lareb, Signal", "Boezemfibrilleren bij omega 3") == "Signal"
    assert topic_for("clinic", "PubMed, J", "A hospital audit") == "Clinic"
    assert topic_for("discovery", "EMA, CHMP opinion", "A drug-drug interaction") == ""  # only the lane tag


def test_viewer_json_has_real_atoms_and_bonds():
    from halflife.molecules.structure import viewer_json
    mol = viewer_json("caffeine", smiles="Cn1c(=O)c2c(ncn2C)n(C)c1=O")
    assert mol["coords"] == "RDKit conformer"
    heavy = [a for a in mol["atoms"] if a[0] != "H"]
    assert len(heavy) == 14 and sum(a[0] == "N" for a in heavy) == 4 and sum(a[0] == "O" for a in heavy) == 2
    assert {b[2] for b in mol["bonds"]} == {1, 2}  # kekulized, no aromatic 1.5 left for the viewer
    assert abs(sum(a[1] for a in heavy)) < 0.01  # centred on the heavy atoms


def test_python_lane_colours_match_the_tokens_file():
    # the colours may only live in two places, so they must never drift apart
    tokens = (config.ROOT / "web/css/tokens.css").read_text()
    assert f"--jewel-plum: {config.PALETTE['discovery']}" in tokens
    assert f"--jewel-cobalt: {config.PALETTE['toxicology']}" in tokens


# push

def _card(title="A title", lane="clinic", url="https://example.org/a"):
    from halflife.summarise.brief import Card
    return Card(title=title, what="", why="", pkpd_hook="", source="PubMed", url=url,
                peer_reviewed=True, original_title=title, lane=lane)


def test_delivery_day_handles_late_runs_and_clock_changes():
    from datetime import datetime, timezone
    from halflife.schedule import delivery_day, push_time
    assert delivery_day(datetime(2026, 11, 3, 18, 17, tzinfo=timezone.utc)).isoformat() == "2026-11-04"
    # GitHub started it ten hours late, 05:17 in Amsterdam: still the same morning
    assert delivery_day(datetime(2026, 11, 4, 4, 17, tzinfo=timezone.utc)).isoformat() == "2026-11-04"
    assert push_time(date(2027, 1, 15)).astimezone(timezone.utc).hour == 6  # winter, UTC+1
    assert push_time(date(2027, 7, 15)).astimezone(timezone.utc).hour == 5  # summer, UTC+2


def test_push_lines_cut_on_a_word():
    from halflife.notify.ntfy import build_message, build_title, shorten
    long = "Practical Considerations for the Design, Conduct, and Reporting of Clinical Studies."
    assert shorten(long) == "Practical Considerations for the Design, Conduct, and…"
    assert shorten("Short title.") == "Short title"
    assert build_title(date(2026, 11, 4)) == "Halflife, Wednesday 4 November"
    message = build_message([_card("One"), _card("Two", lane="discovery")], "rifampicin")
    assert message.splitlines() == ["Clinic: One", "Discovery: Two", "Molecule of the day: rifampicin"]
    assert build_message([], None) == ""


def test_push_headers_with_and_without_the_optional_parts():
    from datetime import datetime, timedelta, timezone
    from halflife.notify.ntfy import build_headers
    day, later = date(2026, 11, 4), datetime.now(timezone.utc) + timedelta(hours=9)
    full = build_headers([_card(url="https://example.org/a,b")], "rifampicin", day, "https://x.org/m.png", later,
                         "https://x.org/")
    assert full["Actions"] == 'view, Open Halflife, "https://x.org/"; view, Top paper, "https://example.org/a,b"'
    assert full["Attach"] == "https://x.org/m.png" and full["At"] == str(int(later.timestamp()))
    assert full["Click"] == "https://x.org/"
    # nothing optional, and a delivery time already gone: the push still goes, right away
    bare = build_headers([_card(url="")], None, day, at=datetime.now(timezone.utc) - timedelta(hours=1))
    assert set(bare) == {"Title", "Priority"}


def test_site_build_publishes_the_dated_picture(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_site", config.ROOT / "scripts/build_site.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    src = tmp_path / "run"
    (src / "data").mkdir(parents=True)
    (src / "figures").mkdir()
    (src / "figures/structure_2d.png").write_bytes(b"png")
    (src / "data/brief.json").write_text(json.dumps({"date": "2026-11-04", "cards": [], "molecule": None}))
    module.build(src, tmp_path / "site")
    assert (tmp_path / "site/data/molecule-2026-11-04.png").exists()


# the lab's javascript has to give the same answers as the python

@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_javascript_model_matches_python():
    import itertools
    import pandas as pd
    from halflife.pipeline import illustrative_ratio
    site = _build_site_module()
    grid = [dict(fm=fm, iOverKiLiver=li, fg=fg, iOverKiGut=gu, inductionFold=ind) for fm, li, fg, gu, ind in itertools.product(
        (0, 0.3, 0.7, 0.9, 1), (0, 0.5, 5, 50), (0.2, 0.6, 1), (0, 5, 50), (1, 3, 10)) if not (fm == 1 and li == 0 and ind == 0)]
    ratios = [0.1, 0.2, 0.3, 0.5, 0.8, 0.9, 1, 1.2, 1.25, 2, 3.2, 5, 8.5]
    pairs = [("midazolam", "itraconazole"), ("rifampicin", "midazolam"), ("omeprazole", "phenytoin"), ("caffeine", "midazolam"),
             ("digoxin", "verapamil"), ("metformin", "dolutegravir"), ("atorvastatin", "rifampicin"), ("fexofenadine", "clarithromycin"),
             ("methotrexate", "probenecid"), ("tenofovir", "probenecid"), ("tenofovir disoproxil", "verapamil"), ("selexipag", "ciclosporin")]
    rows = pd.read_csv(config.CYP_TABLE)[["drug", "enzyme", "role"]].to_dict(orient="records")
    transporters = pd.read_csv(config.TRANSPORTER_TABLE, keep_default_na=False)[["drug", "transporter", "role", "note"]].to_dict(orient="records")
    payload = {"grid": grid, "ratios": ratios, "curveRatios": [0.36, 1, 8.5], "pairs": pairs, "rows": rows, "transporters": transporters, "model": site.model_json()}
    run = subprocess.run(["node", str(config.ROOT / "tests/m12_check.mjs")], input=json.dumps(payload), capture_output=True, text=True, check=True)
    js = json.loads(run.stdout)

    for case, value in zip(grid, js["ratios"]):
        expected = model.auc_ratio(case["fm"], case["iOverKiLiver"], case["fg"], case["iOverKiGut"], case["inductionFold"])
        assert value == pytest.approx(expected, rel=1e-9), case
    assert js["categories"] == [model.category(r) for r in ratios]
    for r, curve in zip(payload["curveRatios"], js["curves"]):
        _, before, after = model.concentration_curve(r)
        assert curve["before"] == pytest.approx(list(before), rel=1e-9)
        assert curve["after"] == pytest.approx(list(after), rel=1e-9)
    for (a, b), result in zip(pairs, js["pairs"]):
        findings = cyp.check_pair(a, b)
        assert result["sentences"] == [f.sentence() for f in findings]
        assert result["transporters"] == [f.sentence() for f in cyp.check_transporters(a, b)]
        best = illustrative_ratio(findings)
        assert result["inputs"]["ratio"] == pytest.approx(best["ratio"], rel=1e-9)
        assert result["inputs"]["fm"] == best["fm"]


def _build_site_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_site", config.ROOT / "scripts/build_site.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# headlines

def test_headline_only_removes_words():
    from halflife.summarise.headline import short
    titles = [
        "Global research trends in clinical studies of ginseng: a bibliometric and text-as-data analysis.",
        "Evaluation of Therapeutic Drug Monitoring for Vancomycin with Ratio of Area Under the Curve to Minimum "
        "Inhibitory Concentration at a Children's and Women's Tertiary Hospital.",
        "Orforglipron recommended by EMA for obesity and type 2 diabetes mellitus in adults",
    ]
    for title in titles:
        words = short(title).rstrip("…").lower().split()
        original = re.sub(r"[.,:]", "", title.lower()).split()
        assert len(words) <= 14
        assert all(w.strip(",:") in original for w in words), short(title)


def test_headline_examples():
    from halflife.summarise.headline import short
    assert short("Kans op leverschade bij ocrelizumab") == "Kans op leverschade bij ocrelizumab"  # short stays as it is
    assert short("Short title about dosing.") == "Short title about dosing"
    assert short("Orforglipron recommended by EMA for obesity and type 2 diabetes mellitus in adults") == \
        "Orforglipron recommended by EMA for obesity and type 2 diabetes mellitus in adults"
    assert short("Linerixibat authorised in the EU for cholestatic pruritus in adult patients with primary "
                 "biliary cholangitis (PBC)") == "Linerixibat authorised in the EU for cholestatic pruritus in adult patients"
    assert "Evaluation" not in short("Evaluation of Therapeutic Drug Monitoring for Vancomycin with Ratio of Area Under the Curve")


# alerts

def test_health_problems():
    from halflife.health import problems
    status = {"demo": False, "errors": {"PubMed": "timeout"}, "sources": {"Preprints": 0, "EUDA": 0, "Lareb": 0, "EMA": 5}}
    assert problems(status) == ["PubMed failed: timeout", "Preprints returned no items"]  # zero is normal for EUDA
    assert problems({"demo": False, "errors": {}, "sources": {"EMA": 5}}) == []
    assert problems({"demo": True, "errors": {"PubMed": "x"}, "sources": {}}) == []  # a demo never alerts


def test_collect_counts_what_each_source_returned(monkeypatch):
    from halflife.sources import collect
    def broken():
        raise RuntimeError("down")
    monkeypatch.setattr(collect, "SOURCES", {"Good": lambda: [Item(source="x", title="t", abstract="", url="u", date="d", journal="j", identifier="i")],
                                             "Empty": lambda: [], "Broken": broken})
    _, status = collect.collect_all()
    assert status["sources"] == {"Good": 1, "Empty": 0}
    assert status["errors"] == {"Broken": "down"}


class _FakeResponse:
    def raise_for_status(self):
        pass


def test_no_run_alarm_cancels_before_it_schedules(monkeypatch):
    from datetime import datetime, timezone
    from halflife.notify import admin
    calls = []
    monkeypatch.setattr(admin.requests, "delete", lambda url, **k: calls.append(("delete", url)) or _FakeResponse())
    monkeypatch.setattr(admin.requests, "post", lambda url, **k: calls.append(("post", url, k["headers"])) or _FakeResponse())
    now = datetime(2026, 11, 3, 18, 0, tzinfo=timezone.utc)
    assert admin.rearm_no_run_alarm("t", now)
    assert calls[0] == ("delete", f"https://ntfy.sh/t/{admin.ALARM_ID}")  # a second scheduled message would not replace the first
    assert calls[1][2]["X-Sequence-ID"] == admin.ALARM_ID
    assert int(calls[1][2]["At"]) == int(now.timestamp()) + config.NO_RUN_ALARM_HOURS * 3600


def test_alerts_stay_silent_without_a_topic_and_never_raise(monkeypatch):
    from halflife.notify import admin
    def down(*a, **k):
        raise admin.requests.ConnectionError("no network")
    monkeypatch.setattr(admin.requests, "post", down)
    monkeypatch.setattr(admin.requests, "delete", down)
    assert admin.send("t", "m", topic="") is False
    assert admin.send("t", "m", topic="x") is False  # the brief must survive a broken alert
    assert admin.rearm_no_run_alarm("x") is False


# source health

def test_source_log_keeps_one_row_per_source_per_day(tmp_path, monkeypatch):
    from halflife import source_log
    monkeypatch.setattr(config, "SOURCE_HISTORY", tmp_path / "h.csv")
    source_log.record("2026-11-03", {"sources": {"EMA": 5}, "errors": {}})
    source_log.record("2026-11-03", {"sources": {"EMA": 7, "FDA": 2}, "errors": {}})  # a second run replaces the first
    log = source_log.record("2026-11-04", {"sources": {"EMA": 1}, "errors": {"FDA": "down"}})
    assert len(log) == 4
    assert log[(log.date == "2026-11-03") & (log.source == "EMA")]["items"].item() == 7
    assert source_log.load()[(lambda d: (d.date == "2026-11-04") & (d.source == "FDA"))]["failed"].item()


def test_zero_streaks_count_failures_and_survive_a_missed_day(tmp_path, monkeypatch):
    from halflife import source_log
    monkeypatch.setattr(config, "SOURCE_HISTORY", tmp_path / "h.csv")
    source_log.record("2026-11-01", {"sources": {"A": 3, "B": 0, "C": 1}, "errors": {}})
    source_log.record("2026-11-02", {"sources": {"A": 0, "B": 0, "C": 1}, "errors": {}})
    log = source_log.record("2026-11-04", {"sources": {"B": 0, "C": 2}, "errors": {"A": "down"}})  # no run on the 3rd
    assert source_log.zero_streaks(log) == {"A": 2, "B": 3, "C": 0}


def test_zero_alerts_escalate_on_the_second_day():
    from halflife.health import problems
    day = lambda **k: {"demo": False, "errors": {}, "sources": k, "zero_streaks": {n: 1 if v == 0 else 0 for n, v in k.items()}}
    assert problems(day(EMA=0)) == ["EMA returned no items"]
    two = day(EMA=0, Lareb=0, EUDA=0)
    two["zero_streaks"] = {"EMA": 2, "Lareb": 2, "EUDA": 9}
    assert problems(two) == ["EMA has had no items for 2 days running", "Lareb has had no items for 2 days"]
    three = day(EMA=0, Lareb=0)
    three["zero_streaks"] = {"EMA": 3, "Lareb": 3}
    assert problems(three) == ["EMA has had no items for 3 days running"]  # Lareb said it once, that is enough
    assert problems(day(EMA=0, Lareb=0)) == ["EMA returned no items"]  # Lareb stays quiet on day one
    failed = {"errors": {"EMA": "down"}, "sources": {}, "zero_streaks": {"EMA": 2}}
    assert problems(failed) == ["EMA failed: down (2 days running)"]


def test_overview_figure_shows_the_history(tmp_path, monkeypatch):
    from halflife import source_log
    from halflife.report import overview
    monkeypatch.setattr(config, "SOURCE_HISTORY", tmp_path / "h.csv")
    source_log.record("2026-11-03", {"sources": {"EMA": 5, "FDA": 0}, "errors": {}})
    log = source_log.record("2026-11-04", {"sources": {"EMA": 4}, "errors": {"FDA": "down"}})
    assert source_log.last_days(log).loc["FDA", "2026-11-04"] == 0
    path = tmp_path / "o.png"
    overview.sources_figure(load_sample(), set(), path=path, history=log)
    assert path.stat().st_size > 0


# topic tags, the cases are real titles from real briefs. what they got is in the comment when it was wrong

TOPIC_CASES = [
    # got PK because the opening sentences mention pharmacokinetics in passing
    ("A prospective observational study on geriatric and pediatric prescribing patterns, medication adherence, and cost analysis",
     "Pediatric and geriatric patients are at risk of adverse drug effects as a consequence of age factors on pharmacokinetics.", "Clinic"),
    # got Interaction because of the enzyme
    ("From CYP450 pharmacogenomics to personalized medicine: clinical evidence, dosing guidelines, and future perspectives", "", "Pharmacogenomics"),
    ("Interpreting antiretroviral exposure and drug-drug interactions in pregnancy: A clinically anchored review", "", "Interaction"),
    ("SGLT2 inhibitor-induced genitourinary infections and the consequent antimicrobial-antidiabetic drug interactions", "", "Interaction"),
    ("Practical Considerations for the Design, Conduct, and Reporting of Clinical Pharmacokinetic Drug-Drug Interaction Studies", "", "Interaction"),
    ("Evaluation of Therapeutic Drug Monitoring for Vancomycin with Ratio of Area Under the Curve", "", "TDM"),
    ("Model-informed precision dosing of vancomycin and amikacin in critically ill neonates", "", "Dosing"),
    ("Optimizing Polymyxin B Exposure in Carbapenem-Resistant Hospital-Acquired Pneumonia", "", "PK"),
    ("Simplified quantification of adalimumab", "", "Biologics"),
    # a title that does not say it, the opening sentence names the topic outright
    ("Vancomycin in a tertiary hospital", "Guidelines for therapeutic drug monitoring recommend the ratio.", "TDM"),
    # the wrong kinds of interaction and exposure
    ("Protein-ligand interactions in a crystal structure", "", "Clinic"),
    ("Radiation exposure in the catheterisation laboratory", "", "Clinic"),
    ("Prenatal exposure to tobacco", "", "Clinic"),
]


@pytest.mark.parametrize("title,text,expected", TOPIC_CASES)
def test_topic_from_real_titles(title, text, expected):
    from halflife.topics import topic_for
    assert topic_for("clinic", "PubMed, J", title, text) == expected


# headlines keep who it is about

POPULATION_CASES = [
    ("Temozolomide recommended by EMA for adults with glioblastoma multiforme and children with malignant glioma", ["adults", "children"]),
    ("Orforglipron recommended by EMA for obesity and type 2 diabetes mellitus in adults", ["adults"]),
    ("Linerixibat authorised in the EU for cholestatic pruritus in adult patients with primary biliary cholangitis (PBC)", ["adult patients"]),
    ("Navepegritide recommended by EMA for achondroplasia in children", ["children"]),
    ("Model-informed precision dosing of vancomycin and amikacin in critically ill neonates: a pre- and post-implementation study", ["critically ill", "neonates"]),
    ("A long descriptive title about the pharmacokinetics of a new oral anticoagulant studied in elderly people", ["elderly"]),
    ("Population pharmacokinetics and exposure of a long acting antiretroviral drug regimen during pregnancy", ["pregnancy"]),
    ("Drug X pharmacokinetics and safety over twelve weeks: a randomised trial in paediatric patients", ["paediatric patients"]),
    ("A prospective observational study on geriatric and pediatric prescribing patterns, medication adherence, and cost analysis", ["geriatric", "pediatric"]),
    ("Safety of a very long named monoclonal antibody treatment over time in adolescents with severe asthma", ["adolescents"]),
    ("Dose adjustment of a commonly used oral antibiotic regimen for patients with severe renal impairment on dialysis", ["renal impairment", "dialysis"]),
    ("Exposure of a widely prescribed antidepressant in human milk and in infants of breastfeeding women", ["infants", "breastfeeding", "women"]),
]


@pytest.mark.parametrize("title,words", POPULATION_CASES)
def test_headline_never_drops_population_words(title, words):
    from halflife.summarise.headline import short
    result = short(title).lower()
    for word in words:
        assert word in result, result
    assert all(w.strip(",:.…()") in re.sub(r"[.,:()]", " ", title.lower()).split() for w in result.split()), result  # only removed words


def test_headline_and_push_keep_population_on_every_real_title():
    import glob
    import pandas as pd
    from halflife.notify.ntfy import shorten
    from halflife.summarise.headline import keeps_population, short
    frames = [pd.read_csv(f) for f in glob.glob(str(config.OUTPUT_ROOT / "20*/data/items.csv"))]
    titles = pd.concat(frames)["title"].dropna().unique() if frames else []
    from halflife.names import europeanise
    for title in titles:
        full = europeanise(title)
        assert keeps_population(full, short(title)), title
        assert keeps_population(full, shorten(short(title))), title


def test_headline_uses_the_european_name():
    from halflife.summarise.headline import short
    assert short("Rifampin and cyclosporine levels in transplant patients") == "Rifampicin and ciclosporin levels in transplant patients"


# US names, every pair on its own so a typo cannot hide

@pytest.mark.parametrize("us,inn", list(__import__("halflife.names", fromlist=["US_TO_INN"]).US_TO_INN.items()))
def test_us_name_becomes_inn(us, inn):
    from halflife.names import INN_TO_US, europeanise
    assert to_inn(us) == inn
    assert to_inn(us.capitalize()) == inn
    assert inn in normalise_query(inn)
    assert INN_TO_US[inn] in normalise_query(inn)  # a search for the European name still finds US records
    assert europeanise(f"levels of {us} in plasma") == f"levels of {inn} in plasma"


def test_european_names_are_left_alone():
    from halflife.names import europeanise
    assert europeanise("Midazolam and rifampicin") == "Midazolam and rifampicin"
    assert europeanise("Epinephrine") == "Adrenaline"  # keeps the capital
    assert europeanise("norepinephrine, not epinephrine") == "noradrenaline, not adrenaline"  # the longer name wins


def test_find_drugs_sees_through_us_names():
    assert "rifampicin" in cyp.find_drugs("Effect of rifampin on midazolam")


def test_fda_table_uses_european_names():
    from halflife.names import US_TO_INN
    left = sorted(set(cyp.load_table()["key"]) & set(US_TO_INN))
    assert not left, left


def test_a_hospital_name_is_not_a_population():
    from halflife.summarise.headline import keeps_population, short
    title = ("Evaluation of Therapeutic Drug Monitoring for Vancomycin with Ratio of Area Under the Curve to Minimum "
             "Inhibitory Concentration at a Children's and Women's Tertiary Hospital.")
    assert short(title) == "Therapeutic Drug Monitoring for Vancomycin with Ratio of Area Under the Curve"
    assert keeps_population("a study at a Children's Hospital", "a study")


# the FDA interactions page. every odd cell below is copied from the live page

FDA_INTERACTIONS_PAGE = """
<table><tr><th>Drug or Other Substance</th><th>CYP Strg INH</th><th>CYP Mod INH</th><th>CYP WK INH</th><th>CYP Strg IND</th><th>CYP Mod IND</th><th>CYP WK IND</th><th>CYP SENS SUB</th><th>CYP Mod SENS SUB</th><th>TRNSP INH</th><th>TRNSP SUB</th></tr>
<tr><td>amiodarone</td><td></td><td>2C9 moderate inhibitor</td><td>2D6; 3A weak inhibitor</td><td></td><td></td><td></td><td></td><td></td><td>P-gp inhibitor</td><td></td></tr>
<tr><td>ciprofloxacin</td><td></td><td>1A2 <sup>20</sup> ; 3A moderate inhibitor</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><td>cenobamate <sup>4</sup></td><td></td><td></td><td></td><td></td><td>CYP3A moderate inducer b</td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><td>conivaptan</td><td></td><td>3A moderate inhibitor <sup>5</sup></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><td>atorvastatin</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td>3A moderate substrate</td><td></td><td>OATP1B transporter substrate</td></tr>
<tr><td>zanubrutinib</td><td></td><td></td><td></td><td></td><td></td><td>3A and 2C19 weak inducer</td><td></td><td>3A moderately sensitive substrate</td><td></td><td></td></tr>
<tr><td>fluconazole</td><td>2C19 strong inhibitor</td><td>3A; 2C9 moderate inhibitor</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><td>R-venlafaxine</td><td></td><td></td><td></td><td></td><td></td><td></td><td>2D6 sensitive substrate</td><td></td><td></td><td></td></tr>
<tr><td>penicillin G</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td>OAT3 substrate</td></tr>
<tr><td>rifampin</td><td></td><td></td><td></td><td>3A; 2C19 strong inducer</td><td></td><td></td><td></td><td></td><td>OATP1B1 <sup>13</sup> ; OATP1B3 <sup>13</sup> inhibitor</td><td></td></tr>
<tr><td>rolapitant <sup>17</sup></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td>P-gp; BCRP inhibitor</td><td></td></tr>
<tr><td>Loperamide</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td>P-gp transporter substrate</td></tr>
<tr><td>Pirtobrutinib</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td>BCRP and P-gp transporters inhibitor</td><td></td></tr>
<tr><td>ranolazine</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td>P-gp ; OCT2; MATE1; MATE2-K inhibitor</td><td></td></tr>
<tr><td>resmetirom</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td>BCRP and OATP1B transporters inhibitor</td><td>OATP1B transporter substrate</td></tr>
<tr><td>teriflunomide</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td>BCRP; OATP1B1 inhibitor; OAT3 inhibitor</td><td></td></tr>
<tr><td>adefovir <sup>1</sup></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td>OAT1 substrate</td></tr>
<tr><td>midazolam</td><td></td><td></td><td></td><td></td><td></td><td></td><td>3A sensitive substrate</td><td></td><td></td><td></td></tr></table>
<h2>Footnotes</h2><p>1 These drugs are active moieties. Those pro-drugs are substrates of P-gp.</p>
<p>4 The classification is based on 200 mg daily dose.</p>
<p>5 The classification is based on studies conducted with intravenously administered conivaptan.</p>
<p>13 Single dose</p>
<p>17 Intravenously administered rolapitant does not inhibit BCRP and P-gp.</p>
<p>20 Ciprofloxacin is generally classified a moderate CYP 1A2 inhibitor.</p>
<p>21 Selexipag is a prodrug. Selexipag and ACT-333679 are also substrates of OATP1B transporter</p>
<h2>Content current as of:</h2><p><time datetime="2026-05-29T14:00:00Z">05/29/2026</time></p>
"""


def _parsed(name):
    from halflife.interactions.fda_page import parse_transporters
    return [r for r in parse_transporters(FDA_INTERACTIONS_PAGE) if r["fda_name"] == name]


def test_fda_page_odd_cells():
    tr = lambda name: sorted(r["transporter"] for r in _parsed(name))
    assert tr("amiodarone") == ["P-gp"]
    assert tr("pirtobrutinib") == ["BCRP", "P-gp"]  # "and", "transporters", capital in the name
    assert tr("ranolazine") == ["MATE1", "MATE2-K", "OCT2", "P-gp"]  # a space before the semicolon
    assert tr("teriflunomide") == ["BCRP", "OAT3", "OATP1B1"]  # inhibitor mid cell
    assert tr("adefovir") == ["OAT1"]
    assert sorted(r["role"] for r in _parsed("resmetirom") if r["transporter"] == "OATP1B1") == ["inhibitor", "substrate"]  # the family
    assert _parsed("loperamide")[0]["role"] == "substrate"


def test_fda_page_keeps_the_footnotes_that_matter():
    assert all(r["note"] == "Single dose" for r in _parsed("rifampin"))
    assert sorted(r["transporter"] for r in _parsed("rifampin")) == ["OATP1B1", "OATP1B3"]  # the 13 is no transporter
    assert "Intravenously administered" in _parsed("rolapitant")[0]["note"]


def test_fda_page_gives_its_own_date_and_complains_when_it_changes():
    from halflife.interactions.fda_page import current_as_of, parse_transporters
    assert current_as_of(FDA_INTERACTIONS_PAGE) == "2026-05-29"
    with pytest.raises(ValueError):
        parse_transporters("<html>no tables</html>")
    with pytest.raises(ValueError):
        parse_transporters("<table><tr><th>Drug</th></tr></table>")


def _cyps(name):
    from halflife.interactions.fda_page import parse_cyps
    return {(r["enzyme"], r["role"]): r["note"] for r in parse_cyps(FDA_INTERACTIONS_PAGE) if r["fda_name"] == name}


def test_fda_page_odd_enzyme_cells():
    assert set(_cyps("amiodarone")) == {("CYP2C9", "moderate inhibitor"), ("CYP2D6", "weak inhibitor"),
                                        ("CYP3A", "weak inhibitor")}
    assert set(_cyps("fluconazole")) == {("CYP2C19", "strong inhibitor"), ("CYP3A", "moderate inhibitor"),
                                         ("CYP2C9", "moderate inhibitor")}
    assert set(_cyps("zanubrutinib")) == {("CYP3A", "weak inducer"), ("CYP2C19", "weak inducer"),
                                          ("CYP3A", "moderate sensitive substrate")}  # "and" between two enzymes
    assert set(_cyps("cenobamate")) == {("CYP3A", "moderate inducer")}  # "CYP3A" written out, and a stray "b"
    # the column is the category, so FDA's own looser wording still lands in the right role
    assert set(_cyps("atorvastatin")) == {("CYP3A", "moderate sensitive substrate")}


def test_an_enzyme_footnote_belongs_to_its_own_enzyme():
    # "1A2 20 ; 3A moderate inhibitor" is only the 1A2 that carries the note
    assert "moderate CYP 1A2 inhibitor" in _cyps("ciprofloxacin")[("CYP1A2", "moderate inhibitor")]
    assert _cyps("ciprofloxacin")[("CYP3A", "moderate inhibitor")] == ""
    assert "intravenously" in _cyps("conivaptan")[("CYP3A", "moderate inhibitor")]  # the note sits at the end
    assert "200 mg" in _cyps("cenobamate")[("CYP3A", "moderate inducer")]  # this one hangs off the drug name


def test_fda_page_keeps_a_capital_that_means_something():
    from halflife.interactions.fda_page import parse_drug_name
    assert parse_drug_name("Loperamide")[0] == "loperamide"  # only sentence case, FDA does that everywhere
    assert parse_drug_name("penicillin G")[0] == "penicillin G"
    assert parse_drug_name("R-venlafaxine")[0] == "R-venlafaxine"
    assert parse_drug_name("St. John's wort 18") == ("St. John's wort", ["18"])


def test_fda_page_stops_on_a_new_enzyme_or_a_moved_column():
    from halflife.interactions.fda_page import parse_cyps, parse_enzyme_cell
    with pytest.raises(ValueError, match="new enzyme"):
        parse_enzyme_cell("2E1 moderate inhibitor", "moderate inhibitor")
    with pytest.raises(ValueError, match="does not say"):  # the columns swapped round
        parse_enzyme_cell("3A moderate inducer", "moderate inhibitor")
    with pytest.raises(ValueError, match="enzyme columns moved"):
        parse_cyps(FDA_INTERACTIONS_PAGE.replace("CYP Mod SENS SUB", "CYP Mod SUB"))


def test_every_enzyme_cell_on_the_page_ends_up_in_the_table():
    """FDA's cells counted without the cell parser, so a row the parser drops shows up here."""
    from halflife.interactions.fda_page import cells_per_role, parse_cyps
    rows = parse_cyps(FDA_INTERACTIONS_PAGE)
    for role, count in cells_per_role(FDA_INTERACTIONS_PAGE).items():
        assert len({r["fda_name"] for r in rows if r["role"] == role}) == count, role


# the bug this guards: the first cyp_reference.csv was typed from a truncated copy of the page and its
# moderate CYP3A inhibitors stopped at isavuconazole, so verapamil and fluconazole were simply not there

def test_no_list_in_the_cyp_table_is_cut_off_mid_alphabet():
    from halflife.interactions.fda_page import truncation_suspects
    rows = cyp.load_table()[["drug", "enzyme", "role"]].rename(columns={"drug": "fda_name"}).to_dict("records")
    assert truncation_suspects(rows, "enzyme") == []


def test_the_cyp_table_holds_the_entries_a_pharmacist_would_miss_at_once():
    have = {(r["drug"], r["enzyme"], r["role"]) for _, r in cyp.load_table().iterrows()}
    for drug, enzyme, role in [
        ("verapamil", "CYP3A", "moderate inhibitor"),      # the one that was missing
        ("fluconazole", "CYP3A", "moderate inhibitor"),
        ("fluconazole", "CYP2C19", "strong inhibitor"),
        ("itraconazole", "CYP3A", "strong inhibitor"),
        ("clarithromycin", "CYP3A", "strong inhibitor"),
        ("rifampicin", "CYP3A", "strong inducer"),
        ("carbamazepine", "CYP3A", "strong inducer"),
        ("paroxetine", "CYP2D6", "strong inhibitor"),
        ("fluoxetine", "CYP2D6", "strong inhibitor"),
        ("midazolam", "CYP3A", "sensitive substrate"),
        ("simvastatin", "CYP3A", "sensitive substrate"),
        ("omeprazole", "CYP2C19", "sensitive substrate"),
        ("amiodarone", "CYP2C9", "moderate inhibitor"),
        ("warfarin", "CYP2C9", "moderate sensitive substrate"),
        ("ciclosporin", "CYP3A", "weak inhibitor"),
    ]:
        assert (drug, enzyme, role) in have, f"{drug} as {role} of {enzyme} is not in the table"


def test_the_transporter_table_holds_the_entries_a_pharmacist_would_miss_at_once():
    have = {(r["drug"], r["transporter"], r["role"]) for _, r in cyp.load_transporters().iterrows()}
    for drug, transporter, role in [
        ("verapamil", "P-gp", "inhibitor"),
        ("amiodarone", "P-gp", "inhibitor"),
        ("digoxin", "P-gp", "substrate"),
        ("ciclosporin", "OATP1B1", "inhibitor"),
        ("atorvastatin", "OATP1B1", "substrate"),
        ("rifampicin", "OATP1B1", "inhibitor"),
    ]:
        assert (drug, transporter, role) in have, f"{drug} as {role} of {transporter} is not in the table"


def test_the_pairs_the_pharmacist_asked_about():
    """What the Lab answers for four pairs anyone would try first."""
    says = lambda a, b: " ".join(f.sentence() for f in cyp.check_pair(a, b) + cyp.check_transporters(a, b))
    assert "verapamil is a moderate inhibitor of CYP3A" in says("simvastatin", "verapamil")
    assert "verapamil is an inhibitor of P-gp" in says("digoxin", "verapamil")
    assert "ciclosporin is an inhibitor of OATP1B1 and OATP1B3" in says("ciclosporin", "atorvastatin")
    # both only inhibit, neither is a substrate of the other's enzyme or transporter, so there is no PK finding
    assert says("amiodarone", "verapamil") == ""
    assert cyp.roles_for("amiodarone")["role"].tolist()  # but both are in the table, so the Lab can say why


def test_a_weak_role_is_in_the_table_but_never_makes_a_finding():
    weak = cyp.load_table()[lambda d: d["role"].isin(cyp.WEAK_ROLES)]
    assert len(weak) > 40  # FDA lists plenty and a pharmacist wants to see them
    assert not cyp.SUBSTRATE_ROLES & cyp.WEAK_ROLES
    assert not (cyp.INHIBITOR_ROLES | cyp.INDUCER_ROLES) & cyp.WEAK_ROLES
    from halflife.interactions.figures import _role_group
    assert _role_group("weak inhibitor") == "inhibitor" and _role_group("weak inducer") == "inducer"


def test_a_combination_entry_never_becomes_the_pair_of_the_day():
    assert any(" and " in d for d in cyp.all_drugs())  # FDA lists lopinavir and ritonavir as one row
    assert not any(" and " in d for pair in cyp.all_pairs() for d in pair)


def test_transporter_table_is_in_the_repo_with_source_and_date():
    t = cyp.load_transporters()
    assert set(t["transporter"]) == {"P-gp", "BCRP", "OATP1B1", "OATP1B3", "OAT1", "OAT3", "OCT2", "MATE1", "MATE2-K"}
    assert t["source"].str.contains(r"page current as of \d{4}-\d{2}-\d{2}, retrieved \d{4}-\d{2}-\d{2}").all()
    from halflife.names import US_TO_INN
    assert not set(t["key"]) & set(US_TO_INN)  # glibenclamide, ciclosporin, rifampicin, not the US names
    assert {"glibenclamide", "ciclosporin", "rifampicin"} <= set(t["key"])
    assert not t["drug"].str.contains(r"\d\s*$").any()  # no footnote numbers left in the names


def test_transporter_findings():
    digoxin = cyp.check_transporters("digoxin", "verapamil")
    assert [f.transporters for f in digoxin] == [["P-gp"]] and digoxin[0].victim == "digoxin"
    assert "verapamil is an inhibitor of P-gp and digoxin is a substrate of P-gp" in digoxin[0].sentence()
    assert cyp.check_transporters("verapamil", "digoxin")[0].victim == "digoxin"  # either order
    assert cyp.check_transporters("metformin", "dolutegravir")[0].transporters == ["OCT2"]
    both = cyp.check_transporters("fexofenadine", "clarithromycin")[0]
    assert set(both.transporters) == {"P-gp", "OATP1B1", "OATP1B3"} and "substrate of them" in both.sentence()
    assert "Single dose" in cyp.check_transporters("atorvastatin", "rifampicin")[0].sentence()  # repeated doses induce
    assert cyp.check_transporters("midazolam", "caffeine") == []
    assert cyp.check_transporters("digoxin", "digoxin") == []
    assert cyp.interacts("digoxin", "verapamil") and not cyp.interacts("caffeine", "digoxin")


def test_daily_pairs_now_include_transporters_but_no_combinations():
    pairs = cyp.all_pairs()
    assert ("digoxin", "verapamil") in pairs
    assert not [p for p in pairs if " and " in p[1] and "lopinavir" in p[1]]


def test_a_transporter_pair_gets_no_made_up_ratio(tmp_path, monkeypatch):
    from halflife import pipeline
    monkeypatch.setattr(config, "OUTPUT_ROOT", tmp_path)
    monkeypatch.setattr(pipeline, "pick_pair", lambda cards, day: ("digoxin", "verapamil", "clearance"))
    pair = pipeline.run(demo=True, push=False)["pair"]
    assert "digoxin" in pair["sentences"][0] and "P-gp" in pair["sentences"][0]
    assert pair["illustrative_auc_ratio"] is None and pair["category"] is None
    out = tmp_path / config.DEMO_DIR_NAME
    assert (out / "figures/interaction_network.png").exists()
    assert not (out / "figures/auc_ratio.png").exists()  # no fake curve either
    assert "no illustrative number" in (out / "poster.html").read_text()


# a broken day keeps the previous brief

GOOD_BRIEF = {
    "date": "2026-11-04", "mode": "fallback", "demo": False, "status": {"counts": {"clinic/PubMed": 3}, "errors": {}},
    "cards": [{"title": "A title", "what": "", "source": "PubMed, J", "url": "https://doi.org/1", "lane": "clinic"}],
    "molecule": {"name": "x", "smiles": "C", "source": "PubChem", "url": "", "Formula": "CH4", "Molecular weight": 16.0, "logP": 0.6, "TPSA": 0.0},
    "pair": {"a": "digoxin", "b": "verapamil", "sentences": [], "illustrative_auc_ratio": None, "category": None},
}


@pytest.mark.parametrize("change,where", [
    ({"cards": []}, "cards"),  # nothing to show
    ({"date": "4 November"}, "date"),
    ({"mode": "guess"}, "mode"),
    ({"status": {}}, "status"),
    ({"cards": [{"title": "No link", "what": "", "source": "x", "lane": "clinic"}]}, "cards/0"),
    ({"cards": [{"title": "t", "what": "", "source": "x", "url": "javascript:alert(1)", "lane": "clinic"}]}, "cards/0/url"),
    ({"cards": [{"title": "t", "what": "", "source": "x", "url": "https://a.b", "lane": "gossip"}]}, "cards/0/lane"),
    ({"molecule": {"name": "x"}}, "molecule"),
    ({"pair": {"a": "x"}}, "pair"),
])
def test_schema_rejects_what_would_break_the_app(change, where):
    from halflife import validate
    trouble = validate.problems({**GOOD_BRIEF, **change})
    assert trouble and any(line.startswith(where) for line in trouble), trouble


def test_schema_accepts_good_briefs_and_all_real_ones():
    import glob
    from halflife import validate
    assert validate.problems(GOOD_BRIEF) == []
    assert validate.problems({**GOOD_BRIEF, "molecule": None, "pair": None}) == []  # the app has empty states for these
    for path in glob.glob(str(config.OUTPUT_ROOT / "20*/data/brief.json")):
        assert validate.problems_in_file(Path(path)) == [], path


def test_a_real_pipeline_run_passes_the_schema(tmp_path, monkeypatch):
    from halflife import pipeline, validate
    monkeypatch.setattr(config, "OUTPUT_ROOT", tmp_path)
    pipeline.run(demo=True, push=False)
    assert validate.problems_in_file(tmp_path / config.DEMO_DIR_NAME / "data/brief.json") == []


def _run_folder(root, day, content):
    data = root / day / "data"
    data.mkdir(parents=True)
    (data / "brief.json").write_text(content if isinstance(content, str) else json.dumps(content))
    return root / day


def test_a_broken_day_keeps_the_previous_brief_and_alerts(tmp_path, monkeypatch):
    site = _build_site_module()
    monkeypatch.setattr(config, "OUTPUT_ROOT", tmp_path)
    alerts = []
    monkeypatch.setattr(site.admin, "send", lambda title, message: alerts.append((title, message)))
    good = _run_folder(tmp_path, "2026-11-03", {**GOOD_BRIEF, "date": "2026-11-03"})
    _run_folder(tmp_path, "2026-11-04", "{ not json")
    _run_folder(tmp_path, "2026-11-05", {**GOOD_BRIEF, "cards": []})
    assert site.pick_source() == good
    assert "2026-11-03" in alerts[0][0]
    assert "2026-11-05" in alerts[0][1] and "2026-11-04" in alerts[0][1]


def test_a_good_day_is_silent(tmp_path, monkeypatch):
    site = _build_site_module()
    monkeypatch.setattr(config, "OUTPUT_ROOT", tmp_path)
    alerts = []
    monkeypatch.setattr(site.admin, "send", lambda title, message: alerts.append(title))
    _run_folder(tmp_path, "2026-11-03", GOOD_BRIEF)
    newest = _run_folder(tmp_path, "2026-11-04", GOOD_BRIEF)
    assert site.pick_source() == newest and not alerts


def test_no_good_brief_at_all_fails_the_build(tmp_path, monkeypatch):
    site = _build_site_module()
    monkeypatch.setattr(config, "OUTPUT_ROOT", tmp_path)
    _run_folder(tmp_path, "2026-11-04", "{ not json")
    with pytest.raises(SystemExit):  # the deploy fails, the live site stays as it was
        site.pick_source()


def test_a_broken_molecule_file_does_not_break_the_site(tmp_path):
    site = _build_site_module()
    run = _run_folder(tmp_path, "2026-11-04", GOOD_BRIEF)
    (run / "data/molecule.json").write_text("{ not json")
    rebuilt = site.molecule_json(run, {"molecule": None})
    assert rebuilt is None


def test_methotrexate_with_probenecid():
    found = cyp.check_transporters("methotrexate", "probenecid")
    assert len(found) == 1 and found[0].victim == "methotrexate" and found[0].perpetrator == "probenecid"
    assert found[0].transporters == ["OAT3"]  # probenecid blocks OAT1 and OAT3, methotrexate is listed for OAT3
    assert found[0].sentence() == ("probenecid is an inhibitor of OAT3 and methotrexate is a substrate of OAT3, "
                                   "so methotrexate exposure can be higher.")
    assert cyp.check_transporters("probenecid", "methotrexate")[0].victim == "methotrexate"  # either order
    assert cyp.interacts("methotrexate", "probenecid")
    assert ("methotrexate", "probenecid") in cyp.all_pairs()  # it can be the interaction of the day


def test_tenofovir_and_the_other_oat_pairs():
    tenofovir = cyp.check_transporters("tenofovir", "probenecid")[0]
    assert tenofovir.transporters == ["OAT1"]
    assert "FDA note on tenofovir: These drugs are active moieties" in tenofovir.sentence()  # the note on the substrate shows too
    assert set(cyp.check_transporters("furosemide", "probenecid")[0].transporters) == {"OAT1", "OAT3"}
    assert cyp.check_transporters("benzylpenicillin", "probenecid")[0].transporters == ["OAT3"]  # penicillin G on the page


def test_facts_only_found_in_fda_footnotes():
    assert cyp.check_transporters("tenofovir disoproxil", "verapamil")[0].transporters == ["P-gp"]
    assert cyp.check_transporters("oseltamivir", "verapamil")[0].transporters == ["P-gp"]
    assert set(cyp.check_transporters("selexipag", "ciclosporin")[0].transporters) == {"OATP1B1", "OATP1B3"}


def test_the_parser_stops_on_anything_it_does_not_know():
    from halflife.interactions.fda_page import parse_cell, parse_transporters
    with pytest.raises(ValueError, match="new transporter"):
        parse_cell("MRP2; P-gp inhibitor")  # never again a silent gap
    with pytest.raises(ValueError, match="footnote changed"):
        parse_transporters(FDA_INTERACTIONS_PAGE.replace("also substrates of OATP1B transporter", "something else"))


def test_every_transporter_on_the_page_is_covered():
    from halflife.interactions.fda_page import TRANSPORTERS
    t = cyp.load_transporters()
    assert set(t["transporter"]) == set(TRANSPORTERS)
    assert (t.groupby(["transporter", "role"]).size() > 0).all()
    assert {"inhibitor", "substrate"} == set(t[t["transporter"] == "OAT3"]["role"])


# the molecule section. recorded from the live sources on 3 November 2026, tests/fixtures_drug_info.json

class _Recorded:
    def __init__(self, entry):
        self.status_code = entry["status"]
        self.text = entry.get("text", "")
        self._json = entry.get("json")

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


# as answered live on 4 November 2026, cut down to the parts that matter
FDA_TABLE = """<table><tr><td>38.</td><td><a href="https://www.accessdata.fda.gov/label.pdf">Hyrnuo</a></td><td>sevabertinib</td><td>11/19/2025</td>
<td>To treat locally advanced or metastatic non-squamous non-small cell lung cancer with tumors that have activating HER2 tyrosine kinase domain activating mutations in patients who received a systemic therapy<br>
<a href="/drugs/drug-trials-snapshots/drug-trials-snapshot-hyrnuo" title="Drug Trials Snapshot: HYRNUO">Drug Trials Snapshot</a></td></tr></table>"""
WHO_FOUND = """<div id="content"><p align="right"><a href="./">New search</a><h2>Found 1 entry starting with 'sevabertinib'.</h2><table><tr><td>L01EH06</td><td><a href="./?code=L01EH06">sevabertinib</a></td></tr></table></div>"""
WHO_RIFAMPICIN = """<div id="content"><h2>Found 3 entries starting with 'rifampicin'.</h2><table><tr><td>J04AB02</td><td><a href="./?code=J04AB02">rifampicin</a></td></tr><tr><td>J04AB02</td><td><a href="./?code=J04AB02">rifampicin</a></td></tr><tr><td>J04AM02</td><td><a href="./?code=J04AM02">rifampicin and isoniazid</a></td></tr></table></div>"""
WHO_CODE = """<div id="content"><p align="right"><a href="./">New search</a></p>L <b><a href="./?code=L&showdescription=yes">ANTINEOPLASTIC AND IMMUNOMODULATING AGENTS</a></b><br/>
L01 <b><a href="./?code=L01&showdescription=no">ANTINEOPLASTIC AGENTS</a></b><br/>
L01E <b><a href="./?code=L01E&showdescription=no">PROTEIN KINASE INHIBITORS</a></b><br/>
L01EH <b><a href="./?code=L01EH&showdescription=no">Human epidermal growth factor receptor 2 (HER2) tyrosine kinase inhibitors</a></b><br/>
<p><ul><table><tr><td>ATC code&nbsp;&nbsp;</td><td>Name&nbsp;&nbsp;</td></tr><tr><td>L01EH06&nbsp;</td><td><a href="./?code=L01EH06&showdescription=yes">sevabertinib</a>&nbsp;</td></tr></table></ul></div>"""
WHO_NONE = """<div id="content"><h1>ATC/DDD Index 2026</h1><h2>No match found. Please try again.</h2></div>"""


def _who_answer(params):
    if params.get("code"):
        return WHO_CODE
    return WHO_FOUND if params["name"].lower() == "sevabertinib" else WHO_NONE


def _rxnav_answer(url, params):
    # as answered live on 4 November 2026
    if "byDrugName" in url:
        if params["drugName"].lower() != "sevabertinib":
            return {}
        item = {"classId": "L01EH", "className": "Human epidermal growth factor receptor 2 (HER2) tyrosine kinase inhibitors", "classType": "ATC1-4"}
        return {"rxclassDrugInfoList": {"rxclassDrugInfo": [{"minConcept": {"rxcui": "2728187", "name": "sevabertinib", "tty": "IN"}, "rxclassMinConceptItem": item}]}}
    if "property" in url:
        return {"propConceptGroup": {"propConcept": [{"propName": "ATC", "propValue": "L01EH06"}]}}
    return {"rxclassGraph": {"rxclassMinConceptItem": [
        {"classId": "0", "className": "Anatomical Therapeutic Chemical"}, {"classId": "L", "className": "ANTINEOPLASTIC AND IMMUNOMODULATING AGENTS"},
        {"classId": "L01", "className": "ANTINEOPLASTIC AGENTS"}, {"classId": "L01E", "className": "PROTEIN KINASE INHIBITORS"},
        {"classId": "L01EH", "className": "Human epidermal growth factor receptor 2 (HER2) tyrosine kinase inhibitors"}]}}


@pytest.fixture
def recorded(monkeypatch):
    from halflife.molecules import drug_info
    from halflife.sources import ema
    data = json.loads((config.ROOT / "tests/fixtures_drug_info.json").read_text(encoding="utf-8"))
    drug_info._atc_record.cache_clear()
    who_status = 200

    def fake_get(url, params=None, **kwargs):
        if "rxnav" in url:
            return _Recorded({"status": 200, "json": _rxnav_answer(url, params)})
        if "atcddd" in url:
            return _Recorded({"status": who_status, "text": _who_answer(params)})
        if "novel-drug-approvals" in url:
            return _Recorded({"status": 200, "text": FDA_TABLE if url.endswith("2025") else "<table></table>"})
        key = url + "?" + "&".join(f"{a}={b}" for a, b in sorted((params or {}).items()))
        return _Recorded(data["http"][key])
    monkeypatch.setattr(drug_info.requests, "get", fake_get)
    monkeypatch.setattr(ema, "medicines", lambda: data["ema_rows"])
    yield drug_info
    drug_info._atc_record.cache_clear()


def test_rivaroxaban_has_everything(recorded):
    info = recorded.lookup("rivaroxaban")
    assert info["atc_status"] == "assigned" and info["atc_source"] == "ChEMBL"
    atc = info["atc"][0]
    assert atc["code"] == "B01AF01" and atc["substance"] == "rivaroxaban"
    assert [lv["code"] for lv in atc["levels"]] == ["B", "B01", "B01A", "B01AF"]
    assert atc["levels"][0]["name"] == "Blood and blood forming organs"  # ChEMBL shouts this
    assert atc["levels"][3]["name"] == "Direct factor Xa inhibitors"
    text = info["used_for"]["text"]
    assert text.startswith("Rivaroxaban is an anticoagulant medicine") and "deep vein thrombosis" in text
    assert "Xarelto" not in text and "aspirin" not in text and "acetylsalicylic acid" in text  # INN only
    assert info["used_for"]["source"].startswith("EMA summary") and info["used_for"]["url"].endswith("xarelto")  # the original, not a generic
    assert [m["text"] for m in info["mechanisms"]] == ["Coagulation factor X inhibitor"]
    assert info["problems"] == []


def test_methotrexate_shows_every_atc_code(recorded):
    info = recorded.lookup("methotrexate")
    assert {a["code"] for a in info["atc"]} == {"L04AX03", "L01BA01"}
    words = {a["code"]: a["levels"][3]["name"] for a in info["atc"]}
    assert words == {"L04AX03": "Other immunosuppressants", "L01BA01": "Folic acid analogues"}
    assert [m["text"] for m in info["mechanisms"]] == ["Dihydrofolate reductase inhibitor"]
    assert "Nordimet" not in info["used_for"]["text"]
    assert "one medicine" in info["used_for"]["source"]  # it describes one product, not all uses of the substance


def test_linerixibat_new_in_the_eu_gets_a_partial_code_from_ema(recorded):
    info = recorded.lookup("linerixibat")
    assert info["atc_source"] == "EMA"  # ChEMBL has no code yet
    atc = info["atc"][0]
    assert atc["code"] == "A05AX" and atc["substance"] is None
    assert [lv["code"] for lv in atc["levels"]] == ["A", "A05", "A05A", "A05AX"]
    assert info["used_for"]["text"].startswith("Linerixibat is a medicine used in adults") and "Lynavoy" not in info["used_for"]["text"]
    assert [m["text"] for m in info["mechanisms"]] == ["Ileal bile acid transporter inhibitor"]


def test_orforglipron_has_only_what_is_known(recorded):
    info = recorded.lookup("orforglipron")
    assert info["atc"][0]["code"] == "A10BJ" and info["atc"][0]["substance"] is None
    assert info["used_for"] == {"text": "Treatment of obesity and type 2 diabetes mellitus in adults", "source": "EMA indication",
                                "url": "https://www.ema.europa.eu/en/medicines/human/EPAR/foundayo"}  # an opinion has no plain summary yet
    # ChEMBL has no mechanism for it, the FDA label fills the gap and says so
    assert info["mechanisms"][0]["source"] == "FDA label" and "GLP-1 receptor agonist" in info["mechanisms"][0]["text"]
    assert "FOUNDAYO" not in info["mechanisms"][0]["text"].upper() and info["mechanisms"][0]["text"].startswith("Orforglipron is a")
    assert "dailymed.nlm.nih.gov" in info["mechanisms"][0]["url"]


def test_chembl_is_asked_for_the_us_name(recorded):
    info = recorded.lookup("rifampicin")  # filed as RIFAMPIN
    assert info["atc"][0]["code"] == "J04AB02"
    # not in EMA's data, the label fills it. it opens with a warning about resistance, the use starts where it says indicated
    assert info["used_for"]["source"] == "FDA label" and "indicated" in info["used_for"]["text"]
    assert "resistant cells" not in info["used_for"]["text"] and "rifampin" not in info["used_for"]["text"].lower()
    assert info["used_for"]["text"].startswith("Rifampicin is indicated")  # no run-in heading in front of it


def _down(*args, **kwargs):
    raise requests.ConnectionError("down")


def test_not_assigned_is_only_said_when_both_sources_looked(monkeypatch):
    from halflife.molecules import drug_info
    from halflife.sources import ema
    monkeypatch.setattr(drug_info, "find_molecule", lambda name: {"atc_classifications": [], "molecule_chembl_id": "CHEMBL1"})
    monkeypatch.setattr(drug_info, "mechanisms", lambda cid: [])
    monkeypatch.setattr(ema, "medicines", lambda: [])
    monkeypatch.setattr(drug_info, "fda_labels", lambda name: [])
    monkeypatch.setattr(drug_info, "nlm_atc", lambda name: [])
    monkeypatch.setattr(drug_info.who_atc, "lookup", lambda name: [])
    monkeypatch.setattr(drug_info.fda_novel, "approved_use", lambda name: None)
    assert drug_info.lookup("newdrug")["atc_status"] == "none"
    monkeypatch.setattr(drug_info, "find_molecule", _down)
    down = drug_info.lookup("newdrug")
    assert down["atc_status"] == "unknown" and down["atc"] == [] and "ChEMBL failed" in down["problems"][0]


def test_sevabertinib_gets_its_full_approved_use_from_the_fda_table(recorded):
    used = recorded.lookup("sevabertinib")["used_for"]
    assert used["source"] == "FDA Novel Drug Approvals" and used["url"].endswith("novel-drug-approvals-2025")
    assert used["text"].startswith("To treat locally advanced or metastatic non-squamous non-small cell lung cancer")
    assert used["text"].endswith("who received a systemic therapy")  # no "Drug Trials Snapshot", that is a link in the cell
    assert "Hyrnuo" not in used["text"]


def test_the_table_counts_toward_two_of_three_so_sevabertinib_can_win(recorded):
    from halflife.pipeline import completeness
    assert completeness(recorded.lookup("sevabertinib")) == 2


def test_the_fda_table_swaps_the_brand_and_only_for_this_drug(monkeypatch):
    from halflife.molecules import drug_info
    from halflife.sources import fda_novel
    page = FDA_TABLE.replace("To treat locally", "Hyrnuo treats locally")
    monkeypatch.setattr(fda_novel.requests, "get", lambda url, **k: _Recorded({"status": 200, "text": page if url.endswith("2025") else ""}))
    assert fda_novel.approved_use("rivaroxaban", date(2026, 11, 5)) is None
    assert drug_info.used_for("sevabertinib", None)[0]["text"].startswith("Sevabertinib treats locally")


def test_card_titles_no_longer_end_in_the_snapshot_link():
    from halflife.sources import fda_novel
    row = fda_novel.parse_page(FDA_TABLE)[0]
    assert "Snapshot" not in row["use"] and row["use"].startswith("locally advanced")
    assert row["approved_use"].startswith("To treat") and row["brand"] == "Hyrnuo"
    assert fda_novel.parse_page(FDA_TABLE.replace("<td>38.</td>", "<td>1.</td>"))[0]["ingredient"] == "sevabertinib"


def test_the_fda_table_being_down_is_a_problem_not_a_crash(monkeypatch):
    from halflife.molecules import drug_info
    from halflife.sources import fda_novel
    monkeypatch.setattr(fda_novel.requests, "get", _down)
    used, problems = drug_info.used_for("sevabertinib", None)
    assert used is None and "FDA novel approvals failed" in problems[0]


def _who(monkeypatch, pages):
    from halflife.molecules import who_atc
    asked = []

    def fake_get(url, params=None, **kwargs):
        asked.append((params, kwargs.get("headers")))
        answer = pages(params)
        if isinstance(answer, Exception):
            raise answer
        return _Recorded({"status": 200, "text": answer})
    monkeypatch.setattr(who_atc.requests, "get", fake_get)
    return who_atc, asked


def test_who_gives_sevabertinib_its_code_with_words_unchanged_and_attribution(recorded):
    from halflife.molecules import who_atc
    info = recorded.lookup("sevabertinib")
    assert info["atc_source"] == "WHO Collaborating Centre for Drug Statistics Methodology" and info["atc_url"].endswith("?code=L01EH06")
    atc = info["atc"][0]
    assert atc["code"] == "L01EH06" and atc["substance"] == "sevabertinib"
    assert [lv["code"] for lv in atc["levels"]] == ["L", "L01", "L01E", "L01EH"]
    assert atc["levels"][0]["name"] == "ANTINEOPLASTIC AND IMMUNOMODULATING AGENTS"  # WHO does not allow changing it
    assert who_atc.ATTRIBUTION == info["atc_source"]


def test_who_is_asked_honestly_once_a_month_per_drug(monkeypatch):
    who_atc, asked = _who(monkeypatch, _who_answer)
    day = date(2026, 11, 5)
    first = who_atc.lookup("sevabertinib", day)
    assert len(asked) == 2 and all(h == config.HTTP_HEADERS for _, h in asked)
    assert who_atc.lookup("sevabertinib", day + timedelta(days=20)) == first and len(asked) == 2
    who_atc.lookup("sevabertinib", day + timedelta(days=who_atc.RECHECK_DAYS))
    assert len(asked) == 4


def test_who_waits_ten_seconds_between_requests(monkeypatch):
    from halflife.molecules import who_atc
    who_atc, _ = _who(monkeypatch, _who_answer)
    monkeypatch.setattr(who_atc, "DELAY", 10)
    waits = []
    monkeypatch.setattr(who_atc.time, "sleep", waits.append)
    who_atc.lookup("sevabertinib", date(2026, 11, 5))
    assert len(waits) >= 1 and 9 < waits[-1] <= 10


def test_who_takes_only_the_exact_name_never_a_combination():
    from halflife.molecules.who_atc import parse_search
    assert parse_search(WHO_RIFAMPICIN, "rifampicin") == ["J04AB02"]
    assert parse_search(WHO_NONE, "x") == []


@pytest.mark.parametrize("answer", [requests.ConnectionError("down"), "<div id='content'>Please complete the challenge</div>"])
def test_who_not_working_skips_it_and_nlm_takes_over(recorded, monkeypatch, answer):
    from halflife.molecules import who_atc
    real_get = who_atc.requests.get

    def fake_get(url, params=None, **kwargs):
        if "atcddd" not in url:
            return real_get(url, params=params, **kwargs)
        if isinstance(answer, Exception):
            raise answer
        return _Recorded({"status": 200, "text": answer})
    monkeypatch.setattr(who_atc.requests, "get", fake_get)
    info = recorded.lookup("sevabertinib")
    assert info["atc_source"] == "NLM RxClass" and info["atc"][0]["code"] == "L01EH06"
    assert info["problems"] == [] and "WHO ATC index skipped" in _admin_log()


def test_who_does_not_get_asked_when_chembl_has_the_full_code(recorded):
    assert recorded.lookup("rivaroxaban")["atc_source"] == "ChEMBL"


def test_the_atc_check_reports_differences():
    import importlib.util
    spec = importlib.util.spec_from_file_location("check_atc", config.ROOT / "scripts/check_atc.py")
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    a, b = {"B01AF01"}, {"B01AF02"}
    assert check.verdict(a, a, a) == "same as WHO"
    assert check.verdict(a, b, None) == "differs from WHO"
    assert check.verdict(set(), a, None) == "missing, WHO has it"
    assert check.verdict({"A", "B"}, {"A"}, None) == "only in ours"
    assert check.verdict({"A"}, {"A", "B"}, None) == "WHO has more"
    assert check.verdict(a, set(), {"B01AF"}) == "same as NLM, WHO has none under this name"
    assert check.verdict(a, set(), {"C01AF"}) == "differs from NLM"
    assert check.verdict(a, None, None) == "could not check"


def test_atc_words_keep_their_acronyms():
    from halflife.molecules.drug_info import _sentence_case
    assert _sentence_case("PSYCHOSTIMULANTS, AGENTS USED FOR ADHD AND NOOTROPICS") == "Psychostimulants, agents used for ADHD and nootropics"
    assert _sentence_case("Direct factor Xa inhibitors") == "Direct factor Xa inhibitors"  # not shouting, left alone


def test_overview_includes_the_list_it_leads_into():
    from halflife.molecules.drug_info import parse_overview
    page = """<h2>Overview</h2><div><p>Drug is used:</p><ul><li>to treat A;</li><li>to treat B.</li></ul>
              <p>Second paragraph stays out.</p></div><h2>How is it used?</h2><p>No.</p>"""
    assert parse_overview(page) == "Drug is used: to treat A; to treat B."
    assert parse_overview("<h2>Other</h2><p>x</p>") == ""


# why today

def _reason_item(source, journal, url, day="2026-10-22"):
    return Item(source=source, title="t", abstract="", url=url, date=day, journal=journal, identifier=url, lane="discovery")


def _reason_card(url, drugs=("linerixibat",), lane="discovery"):
    from halflife.summarise.brief import Card
    return Card(title="t", what="", why="", pkpd_hook="", source="s", url=url, peer_reviewed=True, original_title="t", drugs=list(drugs), lane=lane)


@pytest.mark.parametrize("source,journal,kind,text", [
    ("EMA", "EU authorisation", "eu_authorised", "Authorised in the EU on 22 October 2026"),
    ("EMA", "CHMP opinion", "ema_opinion", "Recommended by EMA on 22 October 2026"),
    ("FDA", "Novel drug approval", "fda_approved", "Approved by the FDA on 22 October 2026"),
])
def test_why_today_from_the_discovery_card(source, journal, kind, text):
    from halflife.pipeline import why_today
    reason = why_today("discovery", "linerixibat", [_reason_card("https://x/1")], [_reason_item(source, journal, "https://x/1")], ("a", "b"))
    assert reason == {"kind": kind, "text": text, "url": "https://x/1"}


def test_why_today_interaction_and_table():
    from halflife.pipeline import why_today
    pair = ("omeprazole", "phenytoin")
    interaction = why_today("interaction", "omeprazole", [], [], pair)
    assert interaction["text"] == "In today's interaction: omeprazole and phenytoin"
    assert interaction["url"] == "#lab?a=omeprazole&b=phenytoin"
    assert why_today("fda_table", "caffeine", [], [], pair) == {"kind": "fda_table", "text": "From the FDA interaction table", "url": None}


def test_molecule_comes_from_the_interaction_when_there_is_no_discovery_pick(monkeypatch):
    from halflife import pipeline
    monkeypatch.setattr(pipeline, "discovery_molecule", lambda cards, demo: None)
    comp, kind, _ = pipeline.pick_molecule([], ("rivaroxaban", "ceritinib"), demo=True)
    assert comp.name.lower() == "rivaroxaban" and kind == "interaction"


def test_molecule_fields_pass_the_schema(recorded):
    from halflife import validate
    info = recorded.lookup("linerixibat")
    info.pop("problems")
    molecule = {**GOOD_BRIEF["molecule"], **info, "reason": {"kind": "eu_authorised", "text": "Authorised in the EU on 22 October 2026", "url": "https://x"}}
    assert validate.problems({**GOOD_BRIEF, "molecule": molecule}) == []
    assert validate.problems({**GOOD_BRIEF, "molecule": {**molecule, "atc_status": "maybe"}})


def test_lab_atc_table_is_complete_enough():
    import pandas as pd
    t = pd.read_csv(config.ATC_TABLE)
    codes = t.groupby("drug")["atc"].apply(set)
    assert codes["rivaroxaban"] == {"B01AF01"} and codes["methotrexate"] == {"L04AX03", "L01BA01"}
    assert t["source"].str.contains(r"retrieved \d{4}-\d{2}-\d{2}").all()
    # the FDA table plus the whole pharmacodynamic universe, deliberately, since 24 December 2026.
    # a rule now depends on the code: the conduction group admits an L-type calcium drug only when WHO
    # files it in C08D, and the Lab's picker had outgrown this table, so amlodipine had no code and
    # would have been refused by the hole rather than by WHO
    from halflife.interactions import pd as pd_side
    universe = set(pd_side.table_json()["known"]) | set(pd_side.table_json()["unclaimed"])
    assert set(t["drug"]) <= set(cyp.all_drugs()) | universe


# openFDA labels, the third source

def test_sevabertinib_has_no_label_and_no_mechanism_gets_made_up(recorded):
    info = recorded.lookup("sevabertinib")  # checked live, 404 under every name field
    assert info["mechanisms"] == [] and info["problems"] == []
    assert info["atc_status"] == "assigned" and info["atc"][0]["code"] == "L01EH06"


def test_nlm_gives_the_full_code_and_its_levels(recorded):
    atc = recorded.nlm_atc("sevabertinib")[0]
    assert atc["code"] == "L01EH06" and atc["substance"] == "sevabertinib"
    assert [lv["code"] for lv in atc["levels"]] == ["L", "L01", "L01E", "L01EH"]


def test_the_app_never_says_a_code_is_not_assigned():
    assert "not yet assigned" not in (config.ROOT / "web/js/drug-info.js").read_text()


def test_rxclass_skips_combinations(recorded, monkeypatch):
    combo = {"rxclassDrugInfoList": {"rxclassDrugInfo": [{"minConcept": {"rxcui": "1", "name": "isoniazid / rifampin", "tty": "MIN"}, "rxclassMinConceptItem": {"classId": "J04AM"}}]}}
    monkeypatch.setattr(recorded, "_rxnav", lambda path, **k: combo)
    assert recorded.nlm_atc("rifampicin") == []


def test_a_label_only_fills_what_is_missing(recorded):
    info = recorded.lookup("rivaroxaban")
    assert info["used_for"]["source"].startswith("EMA") and info["mechanisms"][0]["source"] == "ChEMBL"  # EMA and ChEMBL come first


def test_dronedarone_label_says_unknown_and_shows_the_fixed_line(recorded):
    label = recorded.fda_labels("dronedarone")[0]
    fact = recorded.label_mechanism(label, "dronedarone")[0]
    assert fact["text"] == "Mechanism not fully understood (FDA label)"
    assert fact["url"].startswith("https://dailymed.nlm.nih.gov/") and fact["source"] == "DailyMed"  # the text already says FDA label


@pytest.mark.parametrize("section,replaced", [
    ("The mechanism of action of X is unknown. It has properties.", True),
    ("The exact mechanism by which X works is not fully understood.", True),
    ("12.1 Mechanism of Action The mechanism of action has not been established.", True),
    ("X blocks channels. The mechanism of the side effect is unknown.", False),  # opens with an answer, so it stays
    ("X blocks channels. The clinical relevance is unknown.", False),
    ("X inhibits a kinase through a well known mechanism.", False),
])
def test_only_a_section_that_opens_with_unknown_gets_the_fixed_line(section, replaced):
    from halflife.molecules.drug_info import NOT_UNDERSTOOD, label_mechanism
    text = label_mechanism({"set_id": "a", "mechanism_of_action": [section]}, "x")[0]["text"]
    assert (text == NOT_UNDERSTOOD) is replaced


def test_label_text_is_cleaned_and_only_ever_cut():
    from halflife.molecules.drug_info import label_mechanism, label_used_for
    label = {"set_id": "abc", "openfda": {"brand_name": ["MULTAQ"]},
             "indications_and_usage": ["1 INDICATIONS AND USAGE MULTAQ ® is indicated to reduce the risk [see Clinical Studies (14) ] . It works ( 1.1 ) well."],
             "mechanism_of_action": ["12.1 Mechanism of Action MULTAQ blocks channels. One. Two. Three. Four."]}
    used = label_used_for(label, "dronedarone")
    assert used == {"text": "Dronedarone is indicated to reduce the risk. It works well.", "source": "FDA label",
                    "url": "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=abc"}
    assert label_mechanism(label, "dronedarone")[0]["text"] == "Dronedarone blocks channels. One. Two."


def test_a_label_without_indicated_stays_out_and_a_combination_label_is_skipped(monkeypatch):
    from halflife.molecules import drug_info
    assert drug_info.label_used_for({"indications_and_usage": ["To reduce resistance, cultures should be taken."]}, "x") is None
    assert drug_info.label_used_for({"indications_and_usage": ["It is not indicated for meningitis."]}, "x") is None
    assert drug_info.label_used_for(None, "x") is None and drug_info.label_mechanism(None, "x") == []

    class Combo:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"results": [{"openfda": {"generic_name": ["X AND Y"]}}]}
    monkeypatch.setattr(drug_info.requests, "get", lambda *a, **k: Combo())
    assert drug_info.fda_labels("x") == []


def test_openfda_down_is_a_problem_not_a_crash(monkeypatch):
    from halflife.molecules import drug_info
    from halflife.sources import ema
    monkeypatch.setattr(drug_info, "find_molecule", lambda name: None)
    monkeypatch.setattr(ema, "medicines", lambda: [])
    monkeypatch.setattr(drug_info.requests, "get", _down)
    info = drug_info.lookup("newdrug")
    assert info["used_for"] is None and any("openFDA failed" in p for p in info["problems"])


# the most complete molecule wins

FULL = {"atc_status": "assigned", "used_for": {"text": "x"}, "mechanisms": [{"text": "y"}]}
TWO = {"atc_status": "assigned", "used_for": {"text": "x"}, "mechanisms": []}
ONE = {"atc_status": "assigned", "used_for": None, "mechanisms": []}
EMPTY = {"atc_status": "none", "used_for": None, "mechanisms": []}


@pytest.fixture
def choice(monkeypatch):
    from halflife import pipeline
    from halflife.molecules.pubchem import Compound
    known = {}

    # a drug is marked in `known` with what drug_info says about it. A "shape" key alongside that
    # says what PubChem hands back, for the tests where the shape is the point and not the words
    shapes = {"big": "C" * 120, "pieces": "N.N.Cl[Pt]Cl"}

    def fetch(name):
        if name not in known:
            raise ValueError("PubChem has no match")
        marked = known[name] if isinstance(known[name], str) else known[name].get("shape", "")
        return Compound(name=name, smiles=shapes.get(marked, "CC(=O)Nc1ccc(O)cc1"), source="test")
    monkeypatch.setattr(pipeline.pubchem, "fetch", fetch)
    monkeypatch.setattr(pipeline.drug_info, "lookup", lambda name, *a: known[name])
    monkeypatch.setattr(pipeline.cyp, "all_drugs", lambda: ["t1", "t2", "t3", "t4", "t5"])
    return pipeline, known


def _discovery(*drugs):
    return [_reason_card("https://x/1", drugs)]


def test_completeness_scores():
    from halflife.pipeline import completeness
    assert [completeness(i) for i in (FULL, TWO, ONE, EMPTY, None)] == [3, 2, 1, 0, 0]


def test_todays_case_the_complete_partner_beats_the_sparse_one(choice):
    pipeline, known = choice
    known.update(sevabertinib=EMPTY, dronedarone=FULL)
    comp, kind, info = pipeline.pick_molecule(_discovery("bepirovirsen"), ("sevabertinib", "dronedarone"), demo=False)
    assert comp.name == "dronedarone" and kind == "interaction" and info is FULL  # bepirovirsen is not in PubChem


def test_a_tie_keeps_the_discovery_drug(choice):
    pipeline, known = choice
    known.update(newdrug=FULL, a=FULL, b=FULL)
    comp, kind, _ = pipeline.pick_molecule(_discovery("newdrug"), ("a", "b"), demo=False)
    assert comp.name == "newdrug" and kind == "discovery"


def test_a_discovery_drug_with_two_fields_beats_a_complete_partner(choice):
    pipeline, known = choice
    known.update(newdrug=TWO, a=FULL, b=FULL)
    comp, kind, _ = pipeline.pick_molecule(_discovery("newdrug"), ("a", "b"), demo=False)
    assert comp.name == "newdrug" and kind == "discovery"


def test_a_discovery_drug_with_one_field_falls_back_to_the_most_complete(choice):
    pipeline, known = choice
    known.update(newdrug=ONE, a=TWO, b=FULL)
    comp, kind, _ = pipeline.pick_molecule(_discovery("newdrug"), ("a", "b"), demo=False)
    assert comp.name == "b" and kind == "interaction"


def test_a_discovery_drug_without_a_structure_can_not_win(choice):
    pipeline, known = choice
    known.update(a=ONE, b=TWO)  # newdrug is not in PubChem
    comp, _, _ = pipeline.pick_molecule(_discovery("newdrug"), ("a", "b"), demo=False)
    assert comp.name == "b"


def test_the_fda_table_only_steps_in_for_a_sparse_molecule(choice):
    pipeline, known = choice
    known.update(a=ONE, b=EMPTY, t1=EMPTY, t2=FULL, t3=TWO)
    comp, kind, _ = pipeline.pick_molecule([], ("a", "b"), demo=False)
    assert comp.name == "t2" and kind == "fda_table"
    known.update(a=TWO)  # two out of three is not sparse, today's drug stays
    comp, kind, _ = pipeline.pick_molecule([], ("a", "b"), demo=False)
    assert comp.name == "a" and kind == "interaction"


def test_a_sparse_molecule_stays_when_nothing_better_exists(choice):
    pipeline, known = choice
    known.update(a=ONE, b=EMPTY, t1=ONE, t2=EMPTY)
    comp, kind, _ = pipeline.pick_molecule([], ("a", "b"), demo=False)
    assert comp.name == "a" and kind == "interaction"


def test_the_hero_is_never_a_molecule_nobody_has_placed(choice, monkeypatch):
    """The morning push leads with a picture, so the hero needs coordinates somebody really measured.

    The gate is placement and not metals, which is the whole point of writing it this way: a metal
    check is a list of the drugs we have met, and it would also be wrong in both directions.
    """
    from rdkit import Chem

    from halflife.molecules import structure
    pipeline, known = choice

    # a source that shipped coordinates has placed every piece already
    assert structure.placeable(sdf_3d="a 3D record") is True
    # and a molecule its own bonds hold together in one piece can have a conformer worked out
    assert structure.placeable(smiles="CC(=O)Nc1ccc(O)cc1") is True
    # cisplatin as PubChem files it: three pieces, nothing to place them against
    assert structure.placeable(smiles="N.N.Cl[Pt]Cl") is False
    assert structure.placeable() is False
    # not a metal check, and this is the case that proves it. Carboplatin written with the bonds
    # that are really there is one piece of platinum chemistry and perfectly placeable
    carboplatin = "[H][N]([H])([H])[Pt]1([N]([H])([H])[H])[O]C(=O)C2(CCC2)C(=O)[O]1"
    assert structure.placeable(smiles=carboplatin) is True
    assert "Pt" in structure.metals_in(Chem.MolFromSmiles(carboplatin))

    # a shape we have worked out ourselves answers for it, so saying no is never permanent
    from halflife.molecules.pubchem import Compound
    in_pieces = Compound(name="cisplatin", smiles="N.N.Cl[Pt]Cl", cid=5702198, source="test")
    monkeypatch.setattr(pipeline, "prepared_cids", lambda: set())
    assert pipeline.can_be_drawn(in_pieces) is False
    monkeypatch.setattr(pipeline, "prepared_cids", lambda: {5702198})
    assert pipeline.can_be_drawn(in_pieces) is True

    # and the picker passes it over rather than leading the morning with a blank
    monkeypatch.setattr(pipeline, "prepared_cids", lambda: set())
    # FULL, so the only reason it loses is that nobody has placed it
    known.update(newdrug={**FULL, "shape": "pieces"}, a=ONE, b=TWO)
    comp, kind, _ = pipeline.pick_molecule(_discovery("newdrug"), ("a", "b"), demo=False)
    assert comp.name == "b" and kind == "interaction"

    # and the other way a discovery drug becomes the molecule, which is a separate function and was
    # left unguarded by the first version of this test
    assert pipeline.discovery_molecule(_discovery("newdrug"), demo=False) is None
    known.update(newdrug=FULL)  # the same drug once its atoms can be placed
    assert pipeline.discovery_molecule(_discovery("newdrug"), demo=False).name == "newdrug"


def test_too_big_or_unknown_never_wins_and_nothing_at_all_is_handled(choice):
    pipeline, known = choice
    known.update(big="big")
    assert pipeline.pick_molecule(_discovery("big"), ("nope", "nada"), demo=False) == (None, "none", None)


# the deploy and the push

class _Head:
    def __init__(self, status=200, kind="image/png"):
        self.status_code, self.headers = status, {"content-type": kind}


@pytest.mark.parametrize("response,expected", [(_Head(), True), (_Head(404, "text/html"), False), (_Head(200, "text/html"), False)])
def test_image_must_really_be_an_image_on_the_site(monkeypatch, response, expected):
    from halflife.notify import ntfy
    monkeypatch.setattr(ntfy.requests, "head", lambda *a, **k: response)
    assert ntfy.image_is_live("https://x/m.png", tries=1) is expected


def test_image_check_retries_and_survives_a_network_error(monkeypatch):
    from halflife.notify import ntfy
    answers = iter([requests.ConnectionError("down"), _Head(404, "text/html"), _Head()])

    def head(*a, **k):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(ntfy.requests, "head", head)
    assert ntfy.image_is_live("https://x/m.png", tries=3, wait=0) is True


@pytest.mark.parametrize("live,attached", [(True, True), (False, False)])
def test_the_push_goes_out_either_way(tmp_path, monkeypatch, live, attached):
    from halflife import pipeline
    (tmp_path / "structure_2d.png").write_bytes(b"png")
    monkeypatch.setattr(config, "APP_URL", "https://x.org/")
    monkeypatch.setattr(pipeline.ntfy, "image_is_live", lambda url: live)
    sent = {}
    monkeypatch.setattr(pipeline.ntfy, "send", lambda cards, mol, day, image, at: sent.update(image=image, at=at) or True)
    assert pipeline.send_push([], "x", date(2026, 11, 5), tmp_path)
    assert bool(sent["image"]) is attached
    assert sent["at"].hour == 7 and sent["at"].minute == 30


def _site_check():
    import importlib.util
    spec = importlib.util.spec_from_file_location("site_check", config.ROOT / "scripts/site_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_stale_means_older_than_today_or_unreadable():
    site = _site_check()
    today = date(2026, 11, 4)
    assert site.is_stale("2026-11-03", today) and site.is_stale(None, today)
    assert not site.is_stale("2026-11-04", today)
    assert not site.is_stale("2026-11-05", today)  # the evening run publishes tomorrow's brief


NIGHT = datetime(2026, 11, 5, 4, 7, tzinfo=timezone.utc)
FINAL = datetime(2026, 11, 5, 6, 7, tzinfo=timezone.utc)
FINISHED = {"status": "completed", "conclusion": "success", "created_at": "2026-11-04T18:40:00Z"}
FAILED = {**FINISHED, "conclusion": "failure"}
CANCELLED = {**FINISHED, "conclusion": "cancelled"}
RUNNING = {"status": "in_progress", "conclusion": None, "created_at": "2026-11-04T23:50:00Z"}
QUEUED = {"status": "queued", "conclusion": None, "created_at": "2026-11-05T05:50:00Z"}
YESTERDAY = {"status": "completed", "conclusion": "success", "created_at": "2026-11-03T18:40:00Z"}


@pytest.mark.parametrize("runs,state", [
    ([FINISHED, YESTERDAY], "finished"),
    ([FAILED, YESTERDAY], "failed"),
    ([CANCELLED, YESTERDAY], "cancelled"),
    ([FINISHED, FAILED], "finished"),  # newest first, a rerun that worked counts
    ([RUNNING, FINISHED], "running"),
    ([QUEUED, YESTERDAY], "queued"),
    ([{**QUEUED, "status": "waiting"}, YESTERDAY], "queued"),
    ([QUEUED, RUNNING], "running"),
    ([YESTERDAY], "not_started"),  # a late cron is not listed at all until GitHub creates the run
    ([], "not_started"),
])
def test_evening_state_keeps_finished_apart_from_busy_and_not_started(runs, state):
    assert _site_check().evening_state(runs, FINAL) == state


@pytest.mark.parametrize("stale,now,alerts", [
    (True, FINAL, True),
    (True, NIGHT, False),  # only before 06:00 it stays quiet
    (True, FINAL.replace(hour=5, minute=59), False),
    (True, FINAL.replace(hour=6, minute=0), True),
    (True, FINAL.replace(hour=23, minute=30), False),  # a failed evening deploy, the night check still comes
    (False, FINAL, False),
])
def test_a_stale_site_alerts_from_six_on(stale, now, alerts):
    assert _site_check().should_alert(stale, now) is alerts


def _run_site_check(monkeypatch, tmp_path, runs, args, now=FINAL, live="2020-01-01", bodies=None):
    site = _site_check()
    output = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setattr(site, "live_brief_date", lambda: live)
    monkeypatch.setattr(site, "evening_runs", lambda: runs)
    monkeypatch.setattr(site, "now_utc", lambda: now)
    sent = []
    def send(title, message):
        sent.append(title)
        if bodies is not None:
            bodies.append(message)
    monkeypatch.setattr(site.admin, "send", send)
    monkeypatch.setattr(site.sys, "argv", ["site_check.py", *args])
    assert site.main() == 0
    return sent, output.read_text()


@pytest.mark.parametrize("runs,why,redeploy", [
    ([QUEUED, YESTERDAY], "still queued", False),  # a redeploy would cancel the deploy in that run
    ([RUNNING], "still running", False),
    ([FAILED], "failed", True),
    ([CANCELLED], "cancelled", True),
    ([FINISHED], "finished but the site did not update", True),
    ([YESTERDAY], "never started", False),
    ([], "never started", False),
    (None, "would not say", False),
])
def test_at_six_a_stale_site_always_alerts_and_says_why(monkeypatch, tmp_path, runs, why, redeploy):
    bodies = []
    sent, output = _run_site_check(monkeypatch, tmp_path, runs, ["--alert"], bodies=bodies)
    assert len(sent) == 1 and why in sent[0] and why in bodies[0]
    assert f"redeploy={'true' if redeploy else 'false'}" in output and "final=true" in output


@pytest.mark.parametrize("runs", [[QUEUED], [RUNNING], [FAILED], [FINISHED], [YESTERDAY], None])
def test_before_six_nothing_alerts_whatever_the_run_is_doing(monkeypatch, tmp_path, runs):
    sent, output = _run_site_check(monkeypatch, tmp_path, runs, ["--alert"], now=NIGHT)
    assert sent == [] and "final=false" in output


def test_a_fresh_site_never_alerts(monkeypatch, tmp_path):
    sent, output = _run_site_check(monkeypatch, tmp_path, [FAILED], ["--alert"], live="2999-01-01")
    assert sent == [] and "redeploy=false" in output


def test_a_run_that_ends_after_the_last_check_tells_me_itself(monkeypatch, tmp_path):
    late = datetime(2026, 11, 5, 7, 0, tzinfo=timezone.utc)
    assert "failed" in _run_site_check(monkeypatch, tmp_path, None, ["--alert", "--evening-done"], now=late)[0][0]
    assert not _run_site_check(monkeypatch, tmp_path, None, ["--alert", "--evening-done"], now=NIGHT)[0]  # the night check still comes


def test_workflows_put_the_push_after_the_deploy_and_stay_quiet_on_a_failed_deploy():
    daily = (config.ROOT / ".github/workflows/daily.yml").read_text()
    assert "run_daily.py --push-later" in daily and "NTFY_TOPIC: ${{ secrets.NTFY_TOPIC }}" in daily.split("  push:")[1]
    push_job = daily.split("  push:")[1].split("steps:")[0]
    # always queued: only the brief decides, three failed tries, failing tests or a cancelled deploy can't stop it
    assert "needs: [brief, deploy]" in push_job and "always() && needs.brief.result == 'success'" in push_job
    assert "needs.deploy" not in push_job
    alert = daily.split("  alert:")[1].split("steps:")[0]
    assert "needs: [brief, push]" in alert and "failure()" not in alert  # failure() would also see the deploy
    pages = (config.ROOT / ".github/workflows/pages.yml").read_text()
    assert pages.count("actions/deploy-pages@v5") == 3 and pages.count("sleep 180") == 2
    night = (config.ROOT / ".github/workflows/night-check.yml").read_text()
    assert "--alert" in night.split("  verify:")[1] and "--alert" not in night.split("  verify:")[0]
    assert '"7 4 * * *"' in night and '"7 6 * * *"' in night and "actions: read" in night
    assert "needs.check.outputs.redeploy == 'true'" in night.split("\n  redeploy:")[1].split("uses:")[0]
    verify = night.split("  verify:")[1].split("steps:")[0]
    assert "always()" in verify and "needs.check.outputs.final == 'true'" in verify  # the last check alerts without a redeploy too
    assert "--evening-done" in daily.split("  late-check:")[1]


def test_a_dead_image_still_queues_the_push_after_three_failed_deploys(monkeypatch, tmp_path):
    import importlib.util
    from halflife import pipeline
    spec = importlib.util.spec_from_file_location("send_push", config.ROOT / "scripts/send_push.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    day = tmp_path / "2026-11-05"
    (day / "data").mkdir(parents=True)
    (day / "figures").mkdir()
    (day / "figures/structure_2d.png").write_bytes(b"png")
    (day / "data/brief.json").write_text(json.dumps({"date": "2026-11-05", "cards": [], "molecule": {"name": "x"}}))
    monkeypatch.setattr(config, "APP_URL", "https://site.example/")
    monkeypatch.setattr(script.config, "dated_output_dirs", lambda: [day])
    monkeypatch.setattr(pipeline.ntfy, "image_is_live", lambda url: False)  # what a failed deploy leaves behind
    sent = []
    monkeypatch.setattr(pipeline.ntfy, "send", lambda cards, name, d, image, at: sent.append((name, image)) or True)
    script.main()
    assert sent == [("x", "")]


def test_deploys_depend_on_the_tests_and_build_the_commit_that_passed():
    root = config.ROOT / ".github/workflows"
    tests = (root / "tests.yml").read_text()
    assert "push: {}" in tests and "workflow_call:" in tests and "pytest" in tests and "secrets." not in tests
    pages = (root / "pages.yml").read_text()
    deploy = pages.split("  deploy:")[1]
    assert "uses: ./.github/workflows/tests.yml" in pages.split("  deploy:")[0]
    assert "needs: test" in deploy and "ref: ${{ needs.test.outputs.sha }}" in deploy
    # every way to the site goes through pages.yml
    for workflow in ("daily.yml", "night-check.yml"):
        text = (root / workflow).read_text()
        assert "uses: ./.github/workflows/pages.yml" in text and "deploy-pages" not in text


def test_the_pre_commit_hook_runs_the_tests_and_looks_for_the_key():
    hook = config.ROOT / "scripts/hooks/pre-commit"
    assert os.access(hook, os.X_OK)
    text = hook.read_text()
    assert "pytest" in text and "SERPAPI_KEY" in text


def test_old_ema_pages_use_their_own_section_and_never_the_boilerplate():
    from halflife.molecules.drug_info import parse_overview
    old = """<h2>Overview</h2><p>This is a summary of the European public assessment report (EPAR) for Multaq.</p>
             <h2><span>What is Multaq and what is it used for?</span></h2><p>Multaq is an antiarrhythmic medicine.</p><p>More.</p><h2>How is Multaq used?</h2>"""
    assert parse_overview(old) == "Multaq is an antiarrhythmic medicine."
    only_boilerplate = "<h2>Overview</h2><p>This is a summary of the European public assessment report (EPAR).</p><h2>Next</h2>"
    assert parse_overview(only_boilerplate) == ""  # then the indication takes over


def test_dronedarone_is_the_real_old_page_case(recorded):
    info = recorded.lookup("dronedarone")
    assert info["used_for"]["text"].startswith("Dronedarone is an antiarrhythmic medicine used to maintain normal heart rhythm")
    assert "European public assessment" not in info["used_for"]["text"] and "Multaq" not in info["used_for"]["text"]


# the web search, the last fallback. never the real key, conftest.py blanks it and blocks the internet

FAKE_KEY = "fake-key-for-tests-0123456789"
NOTHING = {"atc": [], "atc_status": "none", "atc_source": None, "used_for": None, "mechanisms": [], "problems": []}
SEVABERTINIB_RESULTS = [
    {"link": "https://www.reddit.com/r/x", "snippet": "Sevabertinib is used to treat everything."},
    {"link": "https://www.fda.gov/drugs/resources/fda-approves-sevabertinib",
     "snippet": "Nov 19, 2025 — Hyrnuo (sevabertinib) is indicated for adults with non-small cell lung cancer with HER2 mutations. It was reviewed..."},
    {"link": "https://medlineplus.gov/druginfo/meds/a0.html",
     "snippet": "Sevabertinib is in a class of medications called kinase inhibitors. Take it with food."},
]


class _Answer:
    def __init__(self, results=(), status=200):
        self.status_code, self.results = status, list(results)

    def json(self):
        return {"organic_results": self.results}


@pytest.fixture
def search(monkeypatch):
    from halflife.molecules import web_search
    monkeypatch.setattr(config, "SERPAPI_KEY", FAKE_KEY)
    calls = []

    def answer_with(response):
        def fake_get(url, params=None, **kwargs):
            calls.append(params)
            if isinstance(response, Exception):
                raise response
            return response
        monkeypatch.setattr(web_search.requests, "get", fake_get)
    return web_search, calls, answer_with


TODAY = date(2026, 11, 5)


def test_sevabertinib_gets_one_sentence_per_field_with_source_and_link(search):
    web_search, calls, answer_with = search
    answer_with(_Answer(SEVABERTINIB_RESULTS))
    info = web_search.fill("sevabertinib", NOTHING, TODAY)
    assert info["used_for"] == {"text": "Sevabertinib is indicated for adults with non-small cell lung cancer with HER2 mutations.",
                                "source": "FDA, web search snippet", "url": "https://www.fda.gov/drugs/resources/fda-approves-sevabertinib"}
    assert info["mechanisms"] == [{"text": "Sevabertinib is in a class of medications called kinase inhibitors.",
                                   "source": "MedlinePlus, web search snippet", "url": "https://medlineplus.gov/druginfo/meds/a0.html"}]
    assert "Hyrnuo" not in json.dumps(info)
    assert len(calls) == 1 and all(f"site:{d}" in calls[0]["q"] for d in web_search.TRUSTED)


def test_the_filled_molecule_passes_the_schema(search):
    from halflife import validate
    web_search, _, answer_with = search
    answer_with(_Answer(SEVABERTINIB_RESULTS))
    info = dict(web_search.fill("sevabertinib", NOTHING, TODAY))
    info.pop("problems")
    assert validate.problems({**GOOD_BRIEF, "molecule": {**GOOD_BRIEF["molecule"], **info}}) == []


@pytest.mark.parametrize("url,name", [
    ("https://www.ema.europa.eu/en/medicines/x", "EMA"), ("https://www.fda.gov/x", "FDA"), ("https://accessdata.fda.gov/x", "FDA"),
    ("https://dailymed.nlm.nih.gov/x", "DailyMed"), ("https://www.geneesmiddeleninformatiebank.nl/x", "Geneesmiddeleninformatiebank"),
    ("https://www.cbg-meb.nl/x", "CBG-MEB"), ("https://www.farmacotherapeutischkompas.nl/x", "Farmacotherapeutisch Kompas"),
    ("https://www.nhs.uk/medicines/x", "NHS"), ("https://medlineplus.gov/x", "MedlinePlus"),
    ("https://fda.gov.evil.example/x", None), ("https://notfda.gov/x", None), ("https://evil.example/www.fda.gov", None),
    ("http://www.fda.gov/x", None), ("", None),
])
def test_only_the_trusted_domains_count(url, name):
    from halflife.molecules.web_search import source_of
    assert source_of(url) == name


def test_no_trusted_result_shows_nothing_and_is_remembered(search):
    web_search, calls, answer_with = search
    answer_with(_Answer([{"link": "https://www.reddit.com/x", "snippet": "Sevabertinib is indicated for everything."}]))
    assert web_search.fill("sevabertinib", NOTHING, TODAY) == NOTHING
    assert web_search.fill("sevabertinib", NOTHING, TODAY + timedelta(days=1)) == NOTHING
    assert len(calls) == 1  # asked again only after a while
    web_search.fill("sevabertinib", NOTHING, TODAY + timedelta(days=web_search.RETRY_AFTER_DAYS))
    assert len(calls) == 2


@pytest.mark.parametrize("snippet", [
    "Sevabertinib is indicated for adults with...",  # cut off
    "...is indicated for adults with lung cancer.",  # starts halfway
    "Sevabertinib is being investigated for the treatment of lung cancer.",
    "A phase 3 study of sevabertinib in the treatment of lung cancer.",
    "Hyrnuo is indicated for adults with lung cancer.",  # only the brand, not known to be this drug
    "Sevabertinib® is indicated for adults with lung cancer.",
    "Rivaroxaban is indicated for adults with lung cancer.",  # about another drug
    "Sevabertinib is not indicated for children.",
])
def test_a_snippet_that_is_no_whole_true_sentence_about_this_drug_stays_out(snippet):
    from halflife.molecules.web_search import facts_from
    found = facts_from([{"link": "https://www.fda.gov/x", "snippet": snippet}], "sevabertinib")
    assert found == {"used_for": None, "mechanism": None}


def test_one_sentence_never_fills_both_fields():
    from halflife.molecules.web_search import facts_from
    found = facts_from([{"link": "https://www.fda.gov/x", "snippet": "Sevabertinib is a kinase inhibitor indicated for lung cancer."}], "sevabertinib")
    assert found["used_for"] and not found["mechanism"]


def test_at_most_one_search_a_day_across_drugs(search):
    web_search, calls, answer_with = search
    answer_with(_Answer(SEVABERTINIB_RESULTS))
    web_search.fill("sevabertinib", NOTHING, TODAY)
    assert web_search.fill("otherdrug", NOTHING, TODAY) == NOTHING
    assert len(calls) == 1
    web_search.fill("otherdrug", NOTHING, TODAY + timedelta(days=1))
    assert len(calls) == 2


def test_the_cache_answers_without_a_search_and_without_a_key(search, monkeypatch):
    web_search, calls, answer_with = search
    answer_with(_Answer(SEVABERTINIB_RESULTS))
    first = web_search.fill("sevabertinib", NOTHING, TODAY)
    monkeypatch.setattr(config, "SERPAPI_KEY", "")
    assert web_search.fill("sevabertinib", NOTHING, TODAY + timedelta(days=200)) == first
    assert len(calls) == 1


def test_only_empty_fields_are_filled_and_a_full_molecule_never_searches(search):
    web_search, calls, answer_with = search
    answer_with(_Answer(SEVABERTINIB_RESULTS))
    full = {**NOTHING, "used_for": {"text": "EMA says", "source": "EMA"}, "mechanisms": [{"text": "ChEMBL says", "source": "ChEMBL"}]}
    assert web_search.fill("sevabertinib", full, TODAY) is full and calls == []
    partly = web_search.fill("sevabertinib", {**NOTHING, "used_for": {"text": "EMA says", "source": "EMA"}}, TODAY)
    assert partly["used_for"]["source"] == "EMA" and partly["mechanisms"][0]["source"].startswith("MedlinePlus")


def test_a_source_that_was_down_is_no_reason_to_search(search):
    web_search, calls, answer_with = search
    answer_with(_Answer(SEVABERTINIB_RESULTS))
    down = {**NOTHING, "problems": ["openFDA failed: down"]}
    assert web_search.fill("sevabertinib", down, TODAY) is down and calls == []


def _admin_log():
    return config.ADMIN_LOG.read_text(encoding="utf-8") if config.ADMIN_LOG.exists() else ""


def test_no_key_skips_and_notes_it_once(monkeypatch):
    from halflife.molecules import web_search
    assert web_search.fill("sevabertinib", NOTHING, TODAY) == NOTHING
    web_search.fill("sevabertinib", NOTHING, TODAY)
    assert _admin_log().count("no SERPAPI_KEY") == 1


@pytest.mark.parametrize("status,words", [(429, "quota is used up"), (401, "did not accept the key"), (500, "answered 500")])
def test_a_refused_search_skips_and_notes_it(search, status, words):
    web_search, _, answer_with = search
    answer_with(_Answer(status=status))
    assert web_search.fill("sevabertinib", NOTHING, TODAY) == NOTHING
    assert words in _admin_log()
    assert FAKE_KEY not in _admin_log()


def test_the_key_never_reaches_a_log_a_store_or_a_brief(search, caplog):
    # what requests really does: the url with the key ends up in the message of the error
    web_search, _, answer_with = search
    answer_with(requests.ConnectionError(f"Max retries exceeded with url: /search.json?api_key={FAKE_KEY}"))
    with caplog.at_level(logging.DEBUG):
        info = web_search.fill("sevabertinib", NOTHING, TODAY)
    assert info == NOTHING and "ConnectionError" in _admin_log()
    assert FAKE_KEY not in _admin_log() and FAKE_KEY not in caplog.text and FAKE_KEY not in json.dumps(info)
    assert FAKE_KEY not in config.WEB_SEARCH_STORE.read_text()


def test_a_successful_search_keeps_no_key_either(search):
    web_search, _, answer_with = search
    answer_with(_Answer(SEVABERTINIB_RESULTS))
    assert FAKE_KEY not in json.dumps(web_search.fill("sevabertinib", NOTHING, TODAY))
    assert FAKE_KEY not in config.WEB_SEARCH_STORE.read_text()


def test_a_broken_answer_or_store_never_breaks_the_run(search):
    web_search, _, answer_with = search
    config.WEB_SEARCH_STORE.write_text("not json")
    answer_with(_Answer([{"link": "https://www.fda.gov/x"}, "not even a dict"]))
    assert web_search.fill("sevabertinib", NOTHING, TODAY) == NOTHING


def test_no_real_key_in_any_tracked_file():
    # a SerpAPI key is 64 hex characters
    tracked = subprocess.run(["git", "ls-files"], cwd=config.ROOT, capture_output=True, text=True, check=True).stdout.split()
    for name in tracked:
        path = config.ROOT / name
        if not path.is_file() or path.suffix in {".png", ".woff2", ".js"}:
            continue
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            assert not re.search(r"(?i)(serpapi|api_key).{0,40}\b[0-9a-f]{64}\b", line), name


def test_snippets_do_not_count_toward_the_two_of_three(search, choice):
    pipeline, known = choice
    web_search, calls, answer_with = search
    answer_with(_Answer(SEVABERTINIB_RESULTS))
    known.update(sevabertinib=NOTHING, a=FULL, b=FULL)
    comp, kind, info = pipeline.pick_molecule(_discovery("sevabertinib"), ("a", "b"), demo=False)
    assert comp.name == "a" and kind == "interaction" and info is FULL
    assert calls == []  # the chosen one has no gaps, so the search is not spent on the one that lost


def test_a_cached_snippet_does_not_count_either(search, choice):
    pipeline, known = choice
    web_search, _, answer_with = search
    answer_with(_Answer(SEVABERTINIB_RESULTS))
    web_search.fill("sevabertinib", NOTHING, date.today())  # already in the cache
    known.update(sevabertinib=NOTHING, a=TWO, b=EMPTY)
    comp, _, _ = pipeline.pick_molecule(_discovery("sevabertinib"), ("a", "b"), demo=False)
    assert comp.name == "a"


def test_the_search_fills_a_gap_in_a_discovery_drug_that_won_on_its_own(search, choice):
    pipeline, known = choice
    web_search, calls, answer_with = search
    answer_with(_Answer(SEVABERTINIB_RESULTS))
    known.update(sevabertinib={**NOTHING, "atc_status": "assigned", "used_for": {"text": "EMA says", "source": "EMA"}}, a=FULL, b=FULL)
    comp, kind, info = pipeline.pick_molecule(_discovery("sevabertinib"), ("a", "b"), demo=False)
    assert comp.name == "sevabertinib" and kind == "discovery" and len(calls) == 1
    assert info["used_for"]["source"] == "EMA" and info["mechanisms"][0]["source"].startswith("MedlinePlus")


def test_a_sparse_molecule_that_nothing_beats_still_gets_its_gaps_filled(search, choice):
    pipeline, known = choice
    web_search, calls, answer_with = search
    answer_with(_Answer(SEVABERTINIB_RESULTS))
    known.update(sevabertinib=NOTHING)
    comp, kind, info = pipeline.pick_molecule(_discovery("sevabertinib"), ("nope", "nada"), demo=False)
    assert comp.name == "sevabertinib" and kind == "discovery" and info["used_for"] and info["mechanisms"] and len(calls) == 1


def test_the_search_goes_to_the_final_pick_when_there_is_no_discovery_drug(search, choice):
    pipeline, known = choice
    web_search, calls, answer_with = search
    answer_with(_Answer(SEVABERTINIB_RESULTS))
    known.update(sevabertinib={**NOTHING, "atc_status": "assigned", "used_for": {"text": "EMA says", "source": "EMA"}}, b=EMPTY)
    comp, _, info = pipeline.pick_molecule([], ("sevabertinib", "b"), demo=False)
    assert comp.name == "sevabertinib" and info["mechanisms"][0]["source"].startswith("MedlinePlus") and len(calls) == 1


def test_no_key_changes_nothing_about_the_choice(choice):
    pipeline, known = choice
    known.update(newdrug=EMPTY, a=FULL, b=TWO)
    comp, _, info = pipeline.pick_molecule(_discovery("newdrug"), ("a", "b"), demo=False)
    assert comp.name == "a" and info is FULL


# the lab story

def _site_builder():
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_site", config.ROOT / "scripts/build_site.py")
    site = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(site)
    return site


def _stories(tmp_path, pairs, brief=None):
    site = _site_builder()
    files = {"cyp": site.cyp_json(), "model": site.model_json(), "brief": brief or {}}
    for name, content in files.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(content), encoding="utf-8")
    out = subprocess.run(["node", str(config.ROOT / "tests/lab_story_check.mjs"), *(str(tmp_path / f"{n}.json") for n in ("cyp", "model", "brief")), *pairs],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


# typing a name, and the three answers for a pair with no PK finding

def _resolved(tmp_path, typed, pairs=()):
    site = _site_builder()
    for name, content in {"cyp": site.cyp_json(), "model": site.model_json()}.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(content), encoding="utf-8")
    out = subprocess.run(["node", str(config.ROOT / "tests/resolve_check.mjs"),
                          str(tmp_path / "cyp.json"), str(tmp_path / "model.json"), *typed, "--", *pairs],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_a_half_typed_name_resolves_when_only_one_drug_matches(tmp_path):
    out = _resolved(tmp_path, ["abiratero", "ABIRATERONE", "rifampin", "everolimus", "xyz123", "flu", ""])
    half, shouting, us, whole, nonsense, many, empty = out["resolved"]
    assert half["state"] == "exact" and half["drug"] == "abiraterone"  # nothing else it can be
    assert shouting["drug"] == "abiraterone"  # case never matters
    assert us["drug"] == "rifampicin"  # a US name still lands on the European one
    assert whole["drug"] == "everolimus"
    assert nonsense["state"] == "none" and "not in the FDA table" in nonsense["message"]
    assert many["state"] == "many" and many["matchCount"] > 1 and "Pick one" in many["message"]
    assert "4 drugs match" in many["message"]
    assert empty["state"] == "empty" and empty["message"] == ""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_a_letter_in_the_middle_of_a_name_never_resolves_by_itself(tmp_path):
    """"x" sits inside oseltamivir carboxylate, and nobody typing an x meant that."""
    out = _resolved(tmp_path, ["x", "carbox"])
    letter, middle = out["resolved"]
    assert letter["state"] == "many" and letter["drug"] is None and letter["matchCount"] > 1
    # only one drug has these letters in it, and it still does not resolve, because they are not its start
    assert middle["state"] == "many" and middle["matches"] == ["oseltamivir carboxylate"] and middle["drug"] is None
    assert "1 drug matches" in middle["message"]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_a_misspelling_gets_the_nearest_name_and_nonsense_gets_none(tmp_path):
    out = _resolved(tmp_path, ["rifampicn", "verapamill", "zzzzzzzz"])
    near, also_near, far = out["resolved"]
    assert "Did you mean rifampicin?" in near["message"]
    assert "Did you mean verapamil?" in also_near["message"]
    assert far["suggestion"] is None and "Did you mean" not in far["message"]  # no guess is better than a wild one


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_no_pk_finding_is_three_different_answers(tmp_path):
    """Sharing nothing, sharing a gate in the same role and sharing it weakly are not the same thing."""
    out = _resolved(tmp_path, [], ["amiodarone,verapamil", "amiodarone,midazolam", "digoxin,celecoxib",
                                   "paracetamol,caffeine"])
    same_role, weak, apart, outside = out["noFinding"]
    # both inhibit CYP3A and P-gp, neither is the other's substrate, so there is no victim and no perpetrator
    assert same_role["reason"] == "same-role" and same_role["sharedNames"] == "CYP3A and P-gp"
    assert "both in the same role" in same_role["words"]["lead"]
    assert "add up through what they do in the body" in same_role["words"]["hint"]  # the hand-off to the PD finding
    # midazolam is a CYP3A substrate and amiodarone does inhibit CYP3A, but FDA calls that weak
    assert weak["reason"] == "weak" and weak["sharedNames"] == "CYP3A" and weak["anyWeak"]
    assert "weak" in weak["words"]["title"] and "never builds a finding" in weak["words"]["hint"]
    # these two share no gate at all, which is the only case that is really "they never meet". the heading
    # says "in how they are cleared" on purpose: almost every pharmacodynamic finding lands on a pair with
    # no PK finding, so a bare "they never meet" contradicted the finding further down the same page
    assert apart["reason"] == "apart" and apart["sharedNames"] == ""
    assert apart["words"]["title"] == "They never meet in how they are cleared"
    assert "how much of the other is in the blood" in apart["words"]["lead"]
    # paracetamol has no row in the FDA table at all, so "they never meet" would be an overclaim: the
    # table has nothing to say about it, which is not the same as having looked and found nothing
    assert not outside["inTable"]["a"]
    assert outside["words"]["title"] == "Nothing here from the FDA table"
    assert "missing data, not a clean bill of health" in outside["words"]["lead"]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_three_example_stories(tmp_path):
    out = _stories(tmp_path, ["ceritinib,rivaroxaban", "midazolam,rifampicin", "probenecid,methotrexate", "paracetamol,caffeine"])
    inhibit, induce, door, nothing = out["stories"]
    assert inhibit["kind"] == "inhibit" and inhibit["victim"] == "rivaroxaban" and inhibit["perpetrator"] == "ceritinib"
    assert inhibit["target"] == "CYP3A" and inhibit["ratioLabel"] == "illustrative" and inhibit["ratio"] > 1 and inhibit["up"]
    assert induce["kind"] == "induce" and induce["victim"] == "midazolam" and induce["ratio"] < 1 and not induce["up"]
    assert door["kind"] == "transporter" and door["target"] == "OAT3" and door["organ"] == "kidney"
    assert door["ratio"] is None and door["number"] is None and "can be higher" in door["steps"][2]["text"]  # never a made up ratio
    assert nothing is None
    assert out["formats"][0]["big"] == "5.0×" and out["formats"][1] == {"big": "10×", "words": "lower exposure"}


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_studys_own_number_wins_but_only_for_its_own_pair(tmp_path):
    brief = {"pair": {"a": "ceritinib", "b": "rivaroxaban", "study_ratio": 2.3}}
    mine, other = _stories(tmp_path, ["rivaroxaban,ceritinib", "midazolam,rifampicin"], brief)["stories"]
    assert mine["ratio"] == 2.3 and mine["ratioLabel"] == "from the study"
    assert other["ratioLabel"] == "illustrative"


def test_every_transporter_in_the_table_has_an_organ():
    import pandas as pd
    from halflife.interactions.organs import ORGANS
    assert set(pd.read_csv(config.TRANSPORTER_TABLE, keep_default_na=False)["transporter"]) <= set(ORGANS)
    assert _site_builder().model_json()["organs"] == ORGANS  # the app reads them from model.json


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_lit_cue_is_light_on_a_dark_page_and_ink_on_a_pale_one():
    """The direction of the signal, which is not the same thing as its strength.

    Both organ views got this wrong in light mode and each one spelled it differently, which is how
    it survived so long. The synapse painted its halo with mix-blend-mode screen in both themes, and
    screen on paper adds nothing. The heart drove its lit node with an emissive, and an emissive only
    ever adds light: measured on the rendered pixels of the conduction card against the baseline
    card, the lit sinus node came out #F5F7FC, a white dot at 1.27:1 against the tissue it is
    supposed to be found against, while in dark the same emissive is the whole signal at 3.69:1.

    Underneath the two spellings there is one rule, and it is checkable from the tokens alone without
    a renderer: on a dark page the lit tone has to be lighter than what it sits on, and on a pale
    page it has to be darker. A theme that breaks this cannot be rescued by turning the number up,
    because the number is pushing the wrong way. Checked for every organ, so a third one inherits
    the rule rather than the bug.
    """
    def channels(value):
        return [int(value[i:i + 2], 16) for i in (1, 3, 5)]

    def luminance(value):
        def channel(c):
            c /= 255
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        r, g, b = (channel(c) for c in channels(value))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    # one file for both organs now. these were in web/heart.html and web/synapse.html while those were
    # unlinked prototypes carrying their own palettes, which is the one thing the colour rule forbids.
    # the Lab draws an organ inside a body finding, so they had to come here, and the check got
    # shorter: a third organ added to the app inherits this rule by being in the same file
    tokens = (config.ROOT / "web/css/tokens.css").read_text()
    # the dark block comes first and the light block sits under [data-theme="light"]
    light_at = tokens.index('[data-theme="light"]')
    organs = {"heart": ("--heart-lit", "--heart-recede"), "synapse": ("--syn-lit", "--syn-recede")}
    for organ, (lit_name, recede_name) in organs.items():
        for theme, text in (("dark", tokens[:light_at]), ("light", tokens[light_at:])):
            found = {}
            for name in (lit_name, recede_name):
                line = re.search(rf"{re.escape(name)}:\s*(#[0-9A-Fa-f]{{6}})", text)
                assert line, f"{organ} has no {name} in its {theme} block"
                found[name] = luminance(line.group(1))
            lit, recede = found[lit_name], found[recede_name]
            if theme == "dark":
                assert lit > recede, (f"{organ} in dark: the lit tone must be lighter than the tone "
                                      f"a receded structure takes, got {lit:.3f} against {recede:.3f}")
            else:
                assert lit < recede, (f"{organ} in light: the lit tone must be darker than the tone "
                                      f"a receded structure takes, because on paper the cue is ink "
                                      f"and not light, got {lit:.3f} against {recede:.3f}")

    # and the heart's renderer has to act on it, because an emissive would undo the token: it is
    # read off the page rather than off a theme name so a third theme never has to be added. it
    # read the recede tone until 27 December 2026, which gave the right answer only while that
    # token happened to be a pale wash, and put two jobs on one token
    scene = (config.ROOT / "web/js/heart-scene.js").read_text()
    assert "let glow = 1;" in scene
    assert "(0.3 - luminance(behind)) / 0.18" in scene
    assert "(0.5 + pulse * 0.75) * glow" in scene, "the lit wire's emissive must follow the page"
    assert "(anyLit ? 0.12 : 0.28) * glow" in scene

    # and no page may hold an organ colour of its own again. this is the debt that was recorded for a
    # fortnight rather than paid: two prototype pages with a lit tone each, which is how the heart and
    # the synapse ended up disagreeing about what lit looks like in light mode in the first place
    for page in ("web/heart.html", "web/synapse.html", "web/index.html"):
        body = (config.ROOT / page).read_text()
        for name in ("--heart-lit", "--heart-recede", "--syn-lit", "--syn-recede"):
            assert f"{name}:" not in body, (f"{page} sets {name} itself. Organ colours live in "
                                           "web/css/tokens.css, like every other colour in the app.")


def test_two_structures_that_recede_by_different_amounts_can_still_be_told_apart():
    """Receding must cost a structure its chroma and its contrast, never its existence.

    The test above pins the direction of the lit cue. This one pins the thing the lit cue is not
    about: the anatomy that a finding does not touch. Everything on the heart steps back towards
    --heart-recede when something is lit, the muscle by TONE.recedeMix and the thinner wire by the
    gentler TONE.wireRecedeMix, and if the recede tone is close enough to the page then two
    structures that started far apart arrive at the same place and the conduction system is gone.

    That is what --heart-recede: #C2B4BE did in light. It was chosen as "stepped back" on a pale
    page, and on a pale page stepping back towards the page colour is the same thing as
    disappearing: the receded wire came out 1.11:1 against the receded muscle, measured on the
    rendered card and reproduced here from the tokens alone to within 0.01.

    The floor is TONE.silentFloor rather than a number invented here, because that constant already
    says what it means: a structure drawn on purpose and lit by nothing still has to be clearly
    drawn. This mixes in plain sRGB while heart-scene.js mixes in linear, so it is a proxy and not
    the renderer. It is a proxy that caught the real bug and clears the real fix, which is what a
    cheap check is for.
    """
    def channels(value):
        return [int(value[i:i + 2], 16) for i in (1, 3, 5)]

    def luminance(value):
        def channel(c):
            c /= 255
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        r, g, b = (channel(c) for c in channels(value))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    def toward(start, end, amount):
        a, b = channels(start), channels(end)
        return "#" + "".join(f"{round(a[i] + (b[i] - a[i]) * amount):02x}" for i in range(3))

    def ratio(one, other):
        a, b = luminance(one), luminance(other)
        return (max(a, b) + 0.05) / (min(a, b) + 0.05)

    contract = (config.ROOT / "web/js/organ-scene.js").read_text()
    def constant(name):
        found = re.search(rf"\b{name}:\s*([0-9.]+)", contract)
        assert found, f"organ-scene.js no longer defines {name}"
        return float(found.group(1))

    floor = constant("silentFloor")
    muscle_mix, wire_mix = constant("recedeMix"), constant("wireRecedeMix")

    tokens = (config.ROOT / "web/css/tokens.css").read_text()
    light_at = tokens.index('[data-theme="light"]')
    for theme, text in (("dark", tokens[:light_at]), ("light", tokens[light_at:])):
        found = {}
        for name in ("--heart-wire", "--heart-muscle", "--heart-recede"):
            line = re.search(rf"{re.escape(name)}:\s*(#[0-9A-Fa-f]{{6}})", text)
            assert line, f"the heart has no {name} in its {theme} block"
            found[name] = line.group(1)
        wire = toward(found["--heart-wire"], found["--heart-recede"], wire_mix)
        muscle = toward(found["--heart-muscle"], found["--heart-recede"], muscle_mix)
        got = ratio(wire, muscle)
        assert got >= floor, (
            f"the heart in {theme}: once both have stepped back, the conduction wire is {wire} and "
            f"the muscle it sits on is {muscle}, which is {got:.2f}:1, under the {floor} floor "
            f"organ-scene.js promises a structure that is drawn and lit by nothing. "
            f"--heart-recede is {found['--heart-recede']}; if it is close to the page, every "
            f"receded structure arrives at the page and none of them can be told from another.")


def test_the_organ_contract_the_heart_and_the_synapse_share():
    """One rule for every organ view: only what a finding touches changes. The heart was the first and
    the synapse is the second, so the rule lives in organ-scene.js rather than in either of them."""
    out = json.loads(subprocess.run(["node", str(config.ROOT / "tests/organ_check.mjs")],
                                    capture_output=True, text=True, check=True).stdout)
    # the lit mix is per renderer and each number has its own reason. on the mesh it stays small
    # because ACES bleaches anything bright towards white, so the contrast comes from pushing
    # everything else down. in an SVG there is no tone mapper, none of that applies, and the number
    # is free to be whatever the contrast needs. it was the mesh's number for a fortnight purely
    # because structureTone was shared, which is why the drawn signal was a steel grey nobody found
    assert out["litMixKeys"] == ["drawing", "mesh"]
    assert out["meshLitIsGentlerThanRecede"] and out["drawingLitIsStronger"]
    # a card with no finding steps back as far as a card where something else is lit, so the resting
    # drawing is identical everywhere and the only difference between two cards is the light a
    # finding adds. before this the no finding card was the brightest of three, because a whole
    # drawing at full tone is more light than one small bright part on a receded body
    assert out["restIsAsFarBackAsRecede"]
    for theme, seen in out["measured"].items():
        # 3:1 is the floor for telling two graphical things apart, and the whole point of these
        # scenes is seeing which mechanism changes, so the signal sits well clear of it rather than
        # on it. light is not a footnote here: on light the signal is the darkest thing on the card
        assert seen["litAgainstReceded"] >= 4.2, (theme, seen)
        assert seen["restingAgainstReceded"] == 1, (theme, seen)
        # drawn and lit by nothing has to mean clearly drawn, or defineOrgan is protecting something
        # nobody can see. the outline carries it and the fill stays quiet, so it is never a signal
        assert seen["silentOutlineAgainstHost"] >= 2.2, (theme, seen)
        # a silent structure has to be plainly drawn and must never read as the signal. the ceiling
        # used to be a flat 1.3 on its fill, which also banned the vesicles carrying any of the
        # transmitter's warmth, and a vesicle is a bag of transmitter. what the rule was really
        # after is that the lit structure stays unmistakably the loudest thing on the card, so that
        # is what is measured now, with a backstop so the fill can never get bright on its own
        assert seen["silentFillAgainstHost"] < 2.0, (theme, seen)
        assert seen["litAgainstReceded"] >= seen["silentFillAgainstHost"] * 2.5, (theme, seen)
    # QT is repolarisation of the ventricular muscle, so the ventricles light and the wires do not.
    # getting this backwards is the one error a pharmacist spots instantly
    assert out["states"]["qtVentricle"] == "lit"
    assert out["states"]["qtWire"] == "receded" and out["states"]["qtAtrium"] == "receded"
    # conduction is the nodes, and it says nothing about repolarisation
    assert out["states"]["conductionSa"] == "lit"
    assert out["states"]["conductionVentricle"] == "receded"
    # nothing lit on the baseline card means nothing recedes either, the organ stays at rest
    assert out["states"]["noneVentricle"] == "neutral"
    # the first state is the realistic organ and carries no signal at all
    assert out["solidStateIsSilent"]
    assert out["legendQt"][0] == ["Ventricular myocardium", True]
    assert all(row[1] is False for row in out["legendQt"][1:])
    # and a broken organ is refused at load rather than drawing a card that lights nothing
    assert "does not have: typo" in out["refusals"]["unknownStructure"]
    assert "claim about the drugs" in out["refusals"]["drugClaim"]
    assert "lights nothing but its legend" in out["refusals"]["contradictsItself"]

    # the synapse, held to the same contract by the same function
    synapse = out["synapse"]
    # the two findings are about opposite faces of the gap. if both lit the same part the drawing
    # would be decoration, because the picture would not be saying which mechanism this is
    assert synapse["reuptakeLights"] == ["transporter"]
    assert synapse["receptorLights"] == ["receptor"]
    assert synapse["sharesNothing"]
    assert synapse["receptorStateUnderReuptake"] == "receded"
    assert synapse["transporterStateUnderReceptor"] == "receded"
    assert synapse["noneIsNeutral"] == "neutral"
    # the vesicles and the breakdown enzyme are drawn because a synapse without them is not a
    # synapse, and they are lit by nothing because no sourced finding concerns them. the legend does
    # not mention them either: a caption explaining why something is dark is a claim about the drugs
    assert synapse["silent"] == ["vesicles", "enzyme"]
    assert synapse["silentIsNeverLit"] and synapse["silentIsNeverExplained"]
    assert "lit by nothing" in out["refusals"]["lightingASilentPart"]
    assert "drawn and never" in out["refusals"]["explainingASilentPart"]
    assert "silent but does not have it" in out["refusals"]["silentPartDoesNotExist"]


def test_the_unlinked_prototype_routes_are_deliberate():
    """A page nothing links to has the reachability failure by design, which is the same bug as the body
    finding sitting below the search fields: correct, deployed, and never seen. This test is the record
    of which routes are unreachable on purpose, so the day one of them goes into the Lab the assertion
    fails and whoever did it has to say so out loud and add the reachability check.

    That day came for the two organ views on 24 December 2026, and it is worth being exact about what
    changed, because the pages are still in the list below. The *pages* are still unlinked and should
    stay that way: they are workbenches with three hand picked pairs on them, not a screen of the app.
    What became reachable is the *views*, which the Lab mounts inside each body finding through
    web/js/organ-views.js. So the route is answered below rather than by taking a page off the list."""
    web = config.ROOT / "web"
    # pd-organ.html was in this list and is gone: it was the schematic heart the real mesh replaced,
    # and a superseded prototype left lying about is a page somebody eventually copies from. Deleting
    # it is the only way off this list that is not "it went into the Lab"
    unlinked = ["heart.html", "synapse.html", "molecule-lab.html"]
    assert not (web / "pd-organ.html").exists(), "the superseded organ prototype is back"
    assert not (web / "js/pd-organ.js").exists()
    linked = (web / "index.html").read_text() + (web / "about.html").read_text()
    for route in unlinked:
        assert (web / route).exists(), f"{route} is pinned here as a live route and has gone missing"
        assert route not in linked, (f"{route} is linked from the app now, so it is no longer an "
                                     "unlinked prototype. Move it out of this list and add a test "
                                     "that the view can actually be reached from the Lab.")
    # and the site build carries them, or "live but out of the way" is only the first half
    build = (config.ROOT / "scripts/build_site.py").read_text()
    assert "molecule-lab" in build  # the only things copy_tree skips are these, never a whole page

    # Now the route, named rather than assumed, which is the standing review step in CLAUDE.md.
    # A body finding draws its own organ, and the Lab is reached from the molecule of the day's
    # interaction box, from the Molecule screen's button, or by typing a pair. The Lab itself is a
    # tab, so none of this depends on a prototype page being linked.
    lab_pd = (config.ROOT / "web/js/lab-pd.js").read_text()
    assert "mountScene" in lab_pd, ("the organ views are reachable only because a body finding mounts "
                                    "one. If this goes, the two pages are unlinked prototypes again "
                                    "and nothing in the app shows an organ.")
    assert "organ.css" in (web / "index.html").read_text(), "the app has to load the card's styles"
    # and the Lab is a tab rather than somewhere you have to know about
    assert 'href="#lab"' in (web / "index.html").read_text()


def test_the_lit_legend_dot_can_see_the_lit_colour():
    """A scope bug that painted the one dot that matters in no colour at all, in both themes.

    The legend does not live inside the organ card. Both prototype pages put it in the words under
    the drawing and the Lab puts it under the scene plate, so it is a sibling. When --organ-lit was
    defined on .organ-card the legend was outside that scope, var(--organ-lit) resolved to nothing,
    and background fell back to transparent. The "not lit" rows kept their open ring, because that is
    a border in --faint, so every legend still looked like a legend: the only row that lost its mark
    was the lit one, which is the row the whole card is about. Nothing threw and no test failed.

    So the variable goes on the attribute and the legend carries the attribute. This pins both ends."""
    css = (config.ROOT / "web/css/organ.css").read_text()
    for organ, token in (("heart", "--heart-lit"), ("synapse", "--syn-lit")):
        rule = f'[data-organ="{organ}"] {{ --organ-lit: var({token}); }}'
        assert rule in css, f"organ.css must define the lit tone for {organ} as: {rule}"
        # and not behind the card, which is the bug. a selector that needs .organ-card as an ancestor
        # or as the element itself cannot reach a legend that is neither
        assert f'.organ-card[data-organ="{organ}"] {{ --organ-lit' not in css, (
            f"--organ-lit for {organ} is scoped to the card again, so a legend outside it loses the dot")
    # the other end: the legend has to be stamped, or the attribute selector matches nothing
    card = (config.ROOT / "web/js/organ-card.js").read_text()
    assert "if (organ) dl.dataset.organ = organ;" in card
    for organ in ("heart", "synapse"):
        source = (config.ROOT / f"web/js/{organ}-card.js").read_text()
        assert f'legendList(finding, "{organ}")' in source, f"{organ}-card.js must stamp its legend"


def test_every_effect_group_has_a_drawing_and_the_drawing_exists():
    """The Lab draws a scene inside every body finding, so a group with no scene is a card with a hole
    in it, which on screen is indistinguishable from a picture that has not finished loading. That is
    the reachability shape again: correct, deployed, and wrong in the one way nobody reports.

    The map is in the view and not in data/target_effects.csv on purpose. A row there is a claim about
    a mechanism with a paper behind it, and which drawing illustrates it is a presentation choice with
    no source. Mixing the two in that file would put an unsourced decision in the one table where
    every line has a source. So the map lives in web/js/organ-views.js, and this is what keeps it
    honest: it is walked against the real effect table, not against a copy of it."""
    from halflife.interactions import pd as pd_side
    out = json.loads(subprocess.run(["node", str(config.ROOT / "tests/organ_check.mjs")],
                                    capture_output=True, text=True, check=True).stdout)
    scenes = out["scenes"]
    groups = set(pd_side.load_effects()["effect"])
    assert groups, "no effect groups at all, the table did not load"
    missing = sorted(groups - set(scenes))
    assert not missing, (f"these effect groups would render a finding card with no picture in it: "
                         f"{missing}. Add them to SCENES in web/js/organ-views.js.")
    # and nothing in the map points at a finding its organ does not define, which would draw the
    # resting organ with nothing lit and look exactly like a pair with no finding
    for effect, scene in scenes.items():
        assert scene["drawable"], (f"{effect} is mapped to the {scene['organ']}'s "
                                   f"\"{scene['finding']}\", which that organ does not have")
    # a scene in the map for a group that no longer exists is dead weight rather than a bug, but it
    # is also how a typo in a group name hides: the real group goes missing and the map still looks full
    stale = sorted(set(scenes) - groups)
    assert not stale, f"these are in SCENES and are not effect groups any more: {stale}"
    # the three monoamine reuptake groups share one drawing, which is the right answer and not a
    # shortcut: the synapse never names its transmitter, and what all three rows claim is blockade of
    # a carrier. a different coloured synapse per transmitter would invent a distinction our rows do
    # not make. this pins it, so changing it has to be a decision
    reuptake = {e for e, s in scenes.items() if s["finding"] == "reuptake"}
    assert reuptake == {"raises-synaptic-serotonin", "raises-synaptic-dopamine",
                        "raises-synaptic-noradrenaline"}, reuptake


def test_the_body_side_never_says_heart_when_it_means_brain():
    """The effect table was the heart only, so the Lab said "the same part of the heart" in plain text.
    The serotonin and dopamine rows are organ brain, and that sentence then sat under a finding about a
    synapse. The organ has to come from the row."""
    from halflife.interactions import pd as pd_side
    organs = set(pd_side.load_effects()["organ"])
    assert organs == {"heart", "brain"}, organs
    for name in ("web/js/lab-pd.js", "web/js/pd.js"):
        # comments may still say "heart", they are explaining how this went wrong. the code may not
        code = [line for line in (config.ROOT / name).read_text().splitlines()
                if not line.lstrip().startswith(("//", "*", "/*"))]
        assert "of the heart" not in "\n".join(code), f"{name} still hard codes the heart"
    # the organ a finding lands in comes from the row, and a pair can land in two at once
    assert "whereItLands" in (config.ROOT / "web/js/lab-pd.js").read_text()


def test_no_body_finding_never_reads_as_nothing_to_worry_about():
    """Every group holds one mechanism, so most of the drugs that matter clinically are outside it: the
    serotonin group has transporter blockade and not the monoamine oxidase inhibitors, the triptans or
    tramadol. An empty section would read as reassurance, which is the "they never meet" failure pointing
    the other way, so the Lab says in words what its silence means."""
    assert 'id="pd-none"' in (config.ROOT / "web/index.html").read_text()
    words = (config.ROOT / "web/js/lab-pd.js").read_text()
    assert "missing row" in words and "not a finding about the pair" in words
    # and the generated docs name the classes the mechanism cannot reach, so the bound is written down
    docs = (config.ROOT / "docs/PD_TARGETS.md").read_text()
    for cannot in ("monoamine oxidase", "triptans", "tramadol", "linezolid", "methylene blue"):
        assert cannot in docs, cannot
    assert "has not been cleared of" in docs


def test_the_serotonin_group_describes_a_mechanism_and_never_a_syndrome():
    """We describe what two drugs do, we do not screen for a syndrome. The group id, what the card says
    and the legend are all about the transporter. The cited paper keeps its own title, because editing a
    citation is worse than showing its words, and that is the only place the phrase may appear."""
    from halflife.interactions import pd as pd_side
    effects = pd_side.load_effects()
    row = effects[effects["effect"] == "raises-synaptic-serotonin"].iloc[0]
    for field in ("effect", "says", "claim"):
        assert "syndrome" not in str(row[field]).lower(), field
    assert row["organ"] == "brain"
    assert "transporter" in row["claim"].lower()
    # the bound is on the card itself, not only in the docs
    assert "another route is not in it" in row["claim"]


def direct_children_of(html: str, parent_id: str) -> list[str]:
    """The ids of the element's own children, not its grandchildren. Indentation looked like it would
    do and does not: #no-story is indented two and its own children four, which is the same as its
    siblings. So count the depth properly."""
    from html.parser import HTMLParser

    class Walk(HTMLParser):
        def __init__(self):
            super().__init__()
            self.depth, self.inside, self.found, self.stack = 0, None, [], []

        def handle_starttag(self, tag, attrs):
            if tag in ("br", "img", "input", "meta", "link", "hr"):
                return
            d = dict(attrs)
            if self.inside is not None and self.depth == self.inside + 1 and d.get("id"):
                self.found.append(d["id"])
            if d.get("id") == parent_id:
                self.inside = self.depth
            self.stack.append(tag)
            self.depth += 1

        def handle_endtag(self, tag):
            if tag in ("br", "img", "input", "meta", "link", "hr") or not self.stack:
                return
            self.stack.pop()
            self.depth -= 1
            if self.inside is not None and self.depth == self.inside:
                self.inside = None

    w = Walk()
    w.feed(html)
    return w.found


def test_every_conclusion_the_lab_can_reach_is_above_the_drug_fields():
    """This test used to be called test_a_body_finding_is_never_below_the_drug_fields, and the name was
    the bug. It was written to haul the body finding out from under the two search boxes, it did that,
    and the PK conclusion slid into the space the body one had left: for ketoconazole and midazolam the
    sentence that answers the question sat 70% down the page, below the fields, after the paragraph
    explaining what was NOT found. A rule named after one of its cases only guards that case.

    So the rule is about conclusions. Every shape the Lab can conclude with sits above the fields, and
    the list of shapes is read out of lab.js rather than written again here, so a shape added later is
    covered the day it is added instead of the day somebody remembers this file."""
    html = (config.ROOT / "web/index.html").read_text()
    lab = html[html.index('id="lab-conclusion"'):]
    fields = lab.index('class="story-pick"')

    shapes = (config.ROOT / "web/js/lab.js").read_text()
    block = shapes[shapes.index("export const SHAPES"):shapes.index("function orderConclusion")]
    listed = re.findall(r'"([a-z-]+)"', block)
    named = re.findall(r'\{ name: "([a-z ]+)", rank: (\d)', block)
    assert len(named) >= 4, "the four shapes we have built should all be listed"
    assert {rank for _, rank in named} == {"0", "1"}, "a shape is either a finding or an absence"

    # every node any shape can show is inside the conclusion, which is above the fields
    for node in listed:
        assert f'id="{node}"' in lab[:fields], f'{node} is a conclusion and belongs above the drug fields'

    # and nothing that behaves like a conclusion is missing from the list. the conclusion block's own
    # DIRECT children are the ground truth: if one is not in SHAPES, orderConclusion cannot place it,
    # so it would keep whatever position the markup happens to give it, which is the original bug
    unlisted = [n for n in direct_children_of(html, "lab-conclusion") if n not in listed]
    assert not unlisted, f"these can appear in the conclusion but no shape owns them: {unlisted}"

    # the clearance absence still never claims more than clearance
    words = (config.ROOT / "web/js/lab-story-model.js").read_text()
    assert 'title: "They never meet in how they are cleared"' in words
    assert 'title: "They never meet"' not in words


def _light_tokens():
    css = (config.ROOT / "web/css/tokens.css").read_text()
    start = css.index(':root[data-theme="light"] {')
    block = css[start:css.index("}", start)]
    return dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})", block))


def _luminance(hex_colour):
    parts = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    parts = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def test_the_light_theme_keeps_exactly_one_dark_surface():
    """DESIGN.md: the interaction card is THE one dark accent and stays dark in light mode. Three
    other things had helped themselves to its tokens, so a pale page carried four navy blocks and
    the one that means "this is today's interaction" meant nothing. The rule was enforced rather
    than rewritten, so this test is also what says DESIGN.md was not quietly edited to match."""
    design = (config.ROOT / "docs/DESIGN.md").read_text()
    assert "the one dark accent" in design, "the rule left DESIGN.md without this test being told"

    dark_surfaces = [name for name, colour in _light_tokens().items()
                     if name.endswith(("-bg", "-surface")) and _luminance(colour) < 0.2]
    assert dark_surfaces == ["interaction-bg"], f"a pale page has more than one dark block: {dark_surfaces}"

    users = []
    for sheet in sorted((config.ROOT / "web/css").glob("*.css")):
        if sheet.name == "tokens.css":
            continue
        for rule in re.findall(r"([^{}]+)\{([^}]*)\}", sheet.read_text()):
            if "var(--interaction-bg)" in rule[1]:
                users.append(rule[0].strip().splitlines()[-1].strip())
    assert users == [".interaction"], f"the dark accent was borrowed by {users}"


def test_every_size_in_the_app_is_a_step_on_one_scale():
    """The scale ran 17 then 26 with nothing between, so every h2 was set as large as the h1 above
    it. The gap is --text-ml. The rule underneath is the one DESIGN.md already states: sizes come
    from the tokens file, so a raw px anywhere is a step nobody decided on. Eleven px was below a
    comfortable floor on a phone and is gone with them."""
    scale = {}
    tokens = (config.ROOT / "web/css/tokens.css").read_text()
    for name, size in re.findall(r"--text-([a-z]+):\s*([\d.]+)rem", tokens):
        scale[name] = float(size) * 16
    assert set(scale) >= {"xs", "sm", "md", "ml", "lg", "hero"}, scale
    # hero is the molecule's name and the one display size in the app, so 26 to 44 is a jump on
    # purpose. Everything from the smallest note up to a page title has to be a walk.
    steps = sorted(size for name, size in scale.items() if name != "hero")
    for small, large in zip(steps, steps[1:]):
        assert large / small <= 1.6, f"{small} to {large} is a hole in the scale"
    assert scale["hero"] > scale["lg"], "the one display size is no longer the largest"
    assert min(steps) >= 12, f"nothing is set below 12px on a phone: {steps}"

    for sheet in sorted((config.ROOT / "web/css").glob("*.css")):
        raw = re.findall(r"font-size:\s*([\d.]+px)|font:\s*[^;]*?\b([\d.]+px)", sheet.read_text())
        found = [one for pair in raw for one in pair if one]
        assert not found, f"{sheet.name} sets a size off the scale: {found}"


def test_on_today_the_news_comes_before_the_molecule_detail():
    """Today is a molecule, the reason it is there, the news, and then the detail. The three cards
    used to start 64% of the way down a 1,952px page, behind the molecule's ATC code and what it is
    used for, which is the part you read second. The hero is not demoted: it keeps the top of the
    screen and the line under it still says why this molecule is today's.

    The rule is about order, not about one element, so it is read off the DOM and not off a
    measurement that only holds for one brief."""
    html = (config.ROOT / "web/index.html").read_text()
    today = html[html.index('id="view-today"'):html.index('id="view-molecule"')]
    order = ["molecule-name", "molecule-line", "cards", "drug-info-today", "drug-info-more"]
    seen = [today.index(f'id="{one}"') for one in order]
    assert seen == sorted(seen), f"Today is out of order: {order}, positions {seen}"

    # and the way off Today is a control, not a 17px line of text to aim at
    more = re.search(r'<a[^>]*id="drug-info-more"[^>]*>', today).group(0)
    assert "button-quiet" in more, "the only route from Today to the Molecule screen is a text link"
    css = (config.ROOT / "web/css/app.css").read_text()
    assert "min-height: var(--touch)" in css[css.index(".button-quiet {"):]
    block = css[css.index(".drug-info-more {"):]
    assert "inline-flex" in block[:block.index("}")], "an anchor ignores min-height until it is a box"


def test_two_findings_that_share_a_drawing_are_still_telling_themselves_apart():
    """amitriptyline + duloxetine draws two cards, headed "Both raise the amount of noradrenaline in
    the synapse" and "Both raise the amount of serotonin in the synapse". The two SVGs were 11,154 and
    11,150 characters and the only difference between them was the aria-label, so a screen reader knew
    which finding it was reading and a sighted reader did not.

    The rule: cover the headings and the two cards must still be different. So any two effect groups
    that land on the same organ and the same finding have to differ in something the drawing uses."""
    views = (config.ROOT / "web/js/organ-views.js").read_text()
    block = views[views.index("export const SCENES"):views.index("export const BASELINE")]
    rows = re.findall(r'"([a-z0-9-]+)":\s*\{([^}]*)\}', block)
    assert len(rows) >= 6
    scenes = {}
    for effect, body in rows:
        field = lambda k: (re.search(rf'{k}: "([a-z]+)"', body) or [None, None])[1]
        scenes[effect] = (field("organ"), field("finding"), field("transmitter"))

    seen = {}
    for effect, (organ, finding, transmitter) in scenes.items():
        key = (organ, finding)
        for other, other_tx in seen.get(key, []):
            assert transmitter != other_tx, (
                f"{effect} and {other} draw the same organ and the same finding with nothing to tell "
                "them apart, which is the byte-identical bug coming back")
        seen.setdefault(key, []).append((effect, transmitter))

    # every group that names a transmitter must name one the drawing holds a colour for, or it
    # silently falls back to the generic tone and the two cards match again
    card = (config.ROOT / "web/js/synapse-card.js").read_text()
    keyed = set(re.findall(r'"([a-z]+)"', card[card.index("const KEYED"):card.index("function palette")]))
    for effect, (organ, _, transmitter) in scenes.items():
        if organ == "synapse":
            assert transmitter, f"{effect} draws a synapse and does not say whose transmitter it is"
            assert transmitter in keyed, f"{effect} names {transmitter}, which has no colour"

    # the NAME is drawn, because the name is the row's own subject. the colour is ours and the legend
    # has to say so in those words, or it reads as a property of the molecule
    assert "organ-label-transmitter" in card and "document.createTextNode(transmitter)" in card
    assert "our colour for it" in card
    assert "not a property of the molecule" in card
    tokens = (config.ROOT / "web/css/tokens.css").read_text()
    for transmitter in keyed:
        assert tokens.count(f"--syn-{transmitter}:") == 2, f"{transmitter} needs a tone in both themes"


def test_the_pair_can_be_changed_without_scrolling_to_the_bottom():
    """The name of this test is the rule, and for a fortnight the test did not check it.

    What it asserted was that a bar existed above the conclusion, that the stylesheet contained
    "position: sticky", that lab.js contained "field.focus()", and that the two chips were
    <button>s. Every one of those passed. Every one of them is about the mechanism, and the
    mechanism was the bug: the chips called scrollIntoView and focus() on fields sitting at 88% of
    a 3,840 px page, so tapping one at the top threw the reader 3,015 px down, measured in a
    browser on 27 December 2026. You arrived at the bottom with your new answer entirely above
    you, which is longer than the loop the bar was built to shorten. "position: sticky is in the
    CSS" was standing in for "the pair can be changed without scrolling to the bottom", and those
    are two different sentences, which is the tell.

    The fix is not a better proxy, it is to stop having one: the fields themselves moved to the
    top and the bar is deleted. So what is checked here is the shape that makes the rule true.
    One input per side in the whole page, above the conclusion, sticky once there is a pair, and
    nothing anywhere that scrolls a field into view.

    What this cannot see, and what was measured in a browser instead: from 2,766 px down, focusing
    the first field now moves the page by 0 px and the picker opens 56 px from the top of the
    viewport. A test in this suite has no layout engine, so that number is in the commit and not
    in here.
    """
    page = (config.ROOT / "web/index.html").read_text()
    css = (config.ROOT / "web/css/lab-story.css").read_text()
    js = (config.ROOT / "web/js/lab.js").read_text()

    # one control, not a control and a proxy for it. this is the assertion the old test needed
    for side in ("a", "b"):
        assert page.count(f'id="lab-{side}"') == 1, (
            f"there is more than one input for drug {side}, so there are two sources of truth "
            f"about what the pair is")
    assert "lab-bar" not in page and "lab-bar" not in js and "lab-bar" not in css, (
        "the chip bar is back. It was a second widget standing for the fields, and standing for "
        "them is what let it scroll somewhere they were not.")

    # the fields are above the answer, not at the foot of it
    assert page.index('id="lab-pick"') < page.index('id="lab-conclusion"')
    assert page.index('id="lab-a"') < page.index('id="lab-conclusion"')

    # and they stay reachable from the bottom of a three screen answer, once there is a pair.
    # unresolved it is 258 px tall and there is nothing below it to scroll past
    pinned = css[css.index(".lab-pick.has-pair {"):]
    assert "position: sticky" in pinned[:pinned.index("}")]
    assert 'byId("lab-pick").classList.add("has-pair")' in js
    assert 'byId("lab-pick").classList.remove("has-pair")' in js

    # nothing may drag the page to a field. this is the line that caused it
    for name in ("lab.js", "lab-story.js", "picker.js"):
        source = (config.ROOT / "web/js" / name).read_text()
        for hit in re.findall(r"^.*scrollIntoView.*$", source, re.M):
            assert "list.children[at]" in hit or "input.scrollIntoView" in hit, (
                f"{name} scrolls something into view: {hit.strip()}. The only two allowed are the "
                f"picker keeping its highlighted row visible, and the picker lifting a field clear "
                f"of the phone keyboard when there is no room under it.")

    # the labels survive being hidden, because first and second is perpetrator and victim
    for side, which in (("a", "First"), ("b", "Second")):
        assert f'<label for="lab-{side}">{which} drug</label>' in page
    assert "clip-path: inset(50%)" in css, (
        "the compact labels are display:none or gone, so a screen reader cannot tell the two "
        "fields apart and first versus second is the difference between perpetrator and victim")


def test_the_story_is_in_the_app_with_its_structures(tmp_path):
    from halflife.interactions import cyp
    html = (config.ROOT / "web/index.html").read_text()
    assert "lab-story.css" in html and 'id="story-scene"' in html and 'id="nerds"' in html
    assert html.count('id="scene"') == 1  # the molecule and the story each keep their own canvas
    script = (config.ROOT / "scripts/build_lab_structures.py").read_text()
    slug = lambda name: re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    have = {p.stem for p in (config.ROOT / "web/lab-structures").glob("*.json")}
    missing = [d for d in cyp.all_drugs() if slug(d) not in have]
    # a structure is missing only where there is no single molecule to draw: a fixed combination, a plant
    # extract, a protein. Those get a plain bead in the story
    no_single_molecule = {"grapefruit juice", "oral contraceptives", "tobacco (smoking)", "st. john's wort",
                          "peginterferon alpha-2a"}
    odd = [d for d in missing if " and " not in d and d.lower() not in no_single_molecule]
    assert not odd, odd
    assert "web/lab-structures" in script


# looking up any molecule

# a sodium salt: the ion is a piece of its own and has to go, the molecule itself stays and is centred
SALT_MOLFILE = """salt
  test

  5  3  0  0  0  0  0  0  0  0999 V2000
    1.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    2.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    3.0000    0.0000    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0
    3.0000    1.0000    0.0000 H   0  0  0  0  0  0  0  0  0  0  0  0
    9.0000    9.0000    9.0000 Na  0  0  0  0  0  0  0  0  0  0  0  0
  1  2  1  0  0  0  0
  2  3  2  0  0  0  0
  3  4  1  0  0  0  0
M  END
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_lookup_keeps_the_molecule_and_its_inn(tmp_path):
    from halflife.names import US_TO_INN
    (tmp_path / "salt.mol").write_text(SALT_MOLFILE, encoding="utf-8")
    (tmp_path / "names.json").write_text(json.dumps({us.lower(): inn.lower() for us, inn in US_TO_INN.items()}), encoding="utf-8")
    out = json.loads(subprocess.run(["node", str(config.ROOT / "tests/lookup_check.mjs"), str(tmp_path / "salt.mol"), str(tmp_path / "names.json")],
                                    capture_output=True, text=True, check=True).stdout)
    mol = out["molecule"]
    assert [a[0] for a in mol["atoms"]] == ["C", "C", "O", "H"]  # no sodium
    assert mol["bonds"] == [[0, 1, 1], [1, 2, 2], [2, 3, 1]] and mol["coords"] == "PubChem 3D"
    assert [a[1] for a in mol["atoms"][:3]] == [-1, 0, 1]  # centred on the heavy atoms
    assert out["names"] == ["paracetamol", "vancomycin", "L-DOPA", "ciclosporin"]  # never a US name
    card = out["card"]
    assert card["Molecular weight"] == 1449.2 and card["logP"] == -3.1 and card["source"] == "PubChem" and card["lookup"]
    assert "H bond acceptors" not in card  # a number PubChem did not give stays out


def _structures_script():
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_structures", config.ROOT / "scripts/build_structures.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_prepared_shapes_only_where_pubchem_has_none(tmp_path):
    script = _structures_script()
    assert script.needs_prepared({"ConformerCount3D": 0, "HeavyAtomCount": 101})  # vancomycin
    assert not script.needs_prepared({"ConformerCount3D": 2, "HeavyAtomCount": 11})  # paracetamol, PubChem has it
    assert not script.needs_prepared({"HeavyAtomCount": 400})  # a protein
    names = script.names_to_check()
    assert "vancomycin" in names and "ciclosporin" in names and "midazolam" in names
    assert not any(n.startswith("#") for n in names)
    (tmp_path / "14969.json").write_text("{}")
    (tmp_path / "5284373.json").write_text("{}")
    assert script.write_index(tmp_path) == [14969, 5284373]
    assert json.loads((tmp_path / "index.json").read_text()) == [14969, 5284373]


def test_prepared_shapes_are_real_structures():
    """Every prepared file says where its coordinates came from, and only two answers are allowed.

    The point is not which generator ran. It is that **somebody placed these atoms and the file
    says who**, because a shape with no provenance is a shape we could have invented. RDKit's
    conformer is a calculation from the connectivity, which is honest for an organic molecule
    and is wrong for a metal complex. PDB ideal is a measurement, and it is the only thing that
    can carry an isomer. A third answer appearing here means a new source arrived without anyone
    deciding what it is allowed to claim.
    """
    sources = {"RDKit conformer", "PDB ideal"}
    folder = config.ROOT / "web/structures"
    index = json.loads((folder / "index.json").read_text())
    assert 14969 in index  # vancomycin, the one that started this
    assert 5702198 in index  # cisplatin, which RDKit cannot place and a measurement can
    for cid in index:
        shape = json.loads((folder / f"{cid}.json").read_text())
        assert shape["coords"] in sources, f"{cid} came from {shape['coords']}, which nothing decided"
        assert shape["atoms"] and shape["bonds"]
        assert all(len(a) == 4 for a in shape["atoms"])


def test_the_interaction_card_with_the_molecule_goes_first():
    from halflife.pipeline import lead_with_interaction
    news, other = _reason_card("a", ["x"], "clinic"), _reason_card("b", ["y"])
    inter = _reason_card("c", ["Cenobamate", "midazolam"], "clinic")
    news.topic, other.topic, inter.topic = "PK", None, "Interaction"
    assert [c.url for c in lead_with_interaction([news, other, inter], "cenobamate")] == ["c", "a", "b"]
    # another molecule, or no molecule: the order stays
    assert [c.url for c in lead_with_interaction([news, other, inter], "ketoconazole")] == ["a", "b", "c"]
    assert [c.url for c in lead_with_interaction([news, other, inter], None)] == ["a", "b", "c"]


# Mistral 7B, with a fake Ollama: no model, no internet, seconds per test
def _fake_mistral(tmp_path, answers):
    from halflife.llm.mistral import Mistral, Settings
    sent = []

    def send(body):
        sent.append(body)
        return {"response": answers[min(len(sent), len(answers)) - 1], "eval_count": 20, "prompt_eval_count": 100,
                "done_reason": "stop"}
    llm = Mistral(Settings(cache_dir=tmp_path / "cache", log_file=tmp_path / "calls.jsonl"), send=send)
    return llm, sent


def _abstract_item():
    return Item(source="PubMed", title="Vancomycin exposure in critically ill neonates on continuous infusion",
                abstract="We studied 40 critically ill neonates. Vancomycin clearance was 0.06 L/h/kg and targets were "
                         "reached in 70% of patients with continuous infusion.",
                url="https://example.org/v", date="2026-11-01", journal="J", lane="clinic")


def test_mistral_retries_with_a_new_seed_and_caches(tmp_path):
    from halflife.summarise.mistral_cards import CardText
    good = '{"headline": "Vancomycin in critically ill neonates", "why": "x", "pkpd_hook": "y"}'
    llm, sent = _fake_mistral(tmp_path, ["not json", good])
    first = llm.generate("p", schema=CardText)
    assert first.success and first.retries == 1 and [b["options"]["seed"] for b in sent] == [42, 43]
    assert sent[0]["model"] == "mistral:7b-instruct-v0.3-q4_K_M" and "format" in sent[0]
    again = llm.generate("p", schema=CardText)
    assert again.cached and len(sent) == 2
    assert '"text"' not in (tmp_path / "calls.jsonl").read_text()  # the log never holds the answer itself


def test_mistral_card_text_must_come_from_the_abstract(tmp_path):
    from halflife.summarise import brief, mistral_cards
    item = _abstract_item()
    answer = ('{"headline": "Vancomycin clearance in critically ill neonates", '
              '"why": "Targets were reached in 70% of neonates, which helps dosing on the ward.", '
              '"pkpd_hook": "unknown"}')
    llm, _ = _fake_mistral(tmp_path, [answer])
    cards = brief.summarise_fallback([item], 1)
    assert mistral_cards.write(cards, [item], llm) == 1
    assert cards[0].headline == "Vancomycin clearance in critically ill neonates"
    assert "70%" in cards[0].why and cards[0].pkpd_hook == ""
    # a number, a drug or a patient group the abstract doesn't have, or a lost patient group: the plain card stays
    for bad in ['{"headline": "Vancomycin clearance of 0.9 L/h in neonates", "why": "", "pkpd_hook": ""}',
                '{"headline": "Vancomycin and rifampicin in critically ill neonates", "why": "", "pkpd_hook": ""}',
                '{"headline": "Vancomycin clearance in critically ill adults and neonates", "why": "", "pkpd_hook": ""}',
                '{"headline": "Vancomycin continuous infusion reaches targets well", "why": "", "pkpd_hook": ""}']:
        assert mistral_cards.checked(__import__("json").loads(bad), item) == {}


def test_no_mistral_means_plain_cards_and_no_claude_anywhere():
    from halflife.summarise import brief
    cards, mode = brief.build_brief([_abstract_item()])
    assert mode == "fallback" and cards[0].headline == ""
    code = " ".join(p.read_text(encoding="utf-8") for p in (config.ROOT / "halflife").rglob("*.py"))
    assert "anthropic" not in code.lower() and "anthropic" not in (config.ROOT / "requirements.txt").read_text().lower()


def test_mistral_headline_in_sentence_case_without_new_abbreviations():
    from halflife.summarise import mistral_cards
    item = _abstract_item()
    kept = mistral_cards.checked({"headline": "Vancomycin Exposure in Critically Ill Neonates", "why": "x is crucial",
                                  "pkpd_hook": ""}, item)
    assert kept == {"headline": "Vancomycin exposure in critically ill neonates"}  # the hollow why is dropped
    assert mistral_cards.checked({"headline": "Vancomycin TDM in critically ill neonates", "why": "", "pkpd_hook": ""},
                                 item) == {}


def test_a_bracket_that_says_who_it_is_about_stays():
    from halflife.summarise.headline import keeps_population, short
    title = ("Ivosidenib in Treating Patients With Advanced Solid Tumors, Lymphoma, or Histiocytic Disorders With IDH1 "
             "Mutations (A Pediatric MATCH Treatment Trial)")
    assert keeps_population(title, short(title)) and short(title).count("(") == short(title).count(")")
    assert short("Seladelpar in primary biliary cholangitis (PBC)") == "Seladelpar in primary biliary cholangitis"


def test_ema_waits_and_asks_once_more_after_a_429(monkeypatch):
    from halflife.sources import ema
    answers = iter([(429, {"Retry-After": "5"}), (200, {})])
    waited = []

    class R:
        def __init__(self, code, headers):
            self.status_code, self.headers = code, headers
        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.HTTPError(str(self.status_code))
        def json(self):
            return {"data": [{"name": "x"}]}

    monkeypatch.setattr(ema.requests, "get", lambda *a, **k: R(*next(answers)))
    monkeypatch.setattr(ema.time, "sleep", waited.append)
    ema.medicines.cache_clear()
    assert ema.medicines() == [{"name": "x"}] and waited == [5]
    ema.medicines.cache_clear()


def test_no_new_fda_approval_is_not_a_problem():
    from halflife import health
    assert health.problems({"sources": {"FDA": 0}, "zero_streaks": {"FDA": 3}, "errors": {}}) == []
    assert health.problems({"sources": {"FDA": 0}, "zero_streaks": {}, "errors": {"FDA": "page parsed to zero rows"}})


# ===== the pharmacodynamic side =====

def test_our_curated_target_table_stays_small_and_every_row_is_checkable():
    """The hand written part is the part a pharmacist has to trust, so it carries its own sources."""
    import pandas
    effects = pandas.read_csv(config.TARGET_EFFECT_TABLE)
    assert len(effects) <= 12, "this table is meant to stay tiny, everything else comes from a source"
    # the heart was the whole table until 22 December 2026. an organ is a closed list on purpose: a
    # new one means new wording everywhere the app says where a finding lands, which is the thing
    # that went wrong when the brain rows arrived and the Lab still said "the same part of the heart"
    assert set(effects["organ"]) == {"heart", "brain"}, "a new organ needs the wording checked too"
    for row in effects.itertuples():
        assert "PMID" in row.source, f"{row.target} has no citable source"
        assert row.source_url.startswith("https://doi.org/"), f"{row.target} has no doi link"
        assert row.claim.strip() and row.says.strip()


def test_an_effect_row_names_every_direction_its_target_is_actually_used_in():
    """A target is not a claim. The direction is.

    ChEMBL files opposite actions on one target: agonists and antagonists on the D2 receptor and the
    beta-1 adrenoceptor, inhibitors and releasing agents on the monoamine transporters, substrates on
    the serotonin transporter. For a while groups_for keyed on the target alone, so cabergoline, a
    dopamine agonist, was in a group saying it blocks dopamine receptors, and dobutamine, a beta-1
    agonist, was in one saying it slows conduction. Both printed the word agonist on the same card.

    So every row has to account for every action its target carries in the cached source data: either
    actions, meaning a drug acting that way is in the group, or ignores, meaning we have seen it and
    left it out on purpose. A new action in the data fails here and somebody has to decide about it,
    which is the same rule the FDA update uses for a footnote it does not recognise."""
    import pandas
    from halflife.interactions import pd as pd_side
    effects = pandas.read_csv(config.TARGET_EFFECT_TABLE, keep_default_na=False)
    rows = pd_side.canonical(pd_side.load_targets(), pd_side.load_aliases())
    for row in effects.itertuples():
        assert pd_side.listed(row.actions), f"{row.target} joins on nothing, so the row can never fire"
        overlap = pd_side.listed(row.actions) & pd_side.listed(row.ignores)
        assert not overlap, f"{row.target} both joins on and ignores {', '.join(sorted(overlap))}"
    undecided = pd_side.undecided_actions(effects, rows)
    assert not undecided, (
        f"{undecided} appears in data/pd_targets.csv and no effect row says what it means. Decide: put "
        "the action in actions if a drug acting that way really does what says claims, or in ignores if "
        "it does not. Do not leave it out, because leaving it out is how a dopamine agonist ended up in "
        "a group about blocking dopamine receptors.")

    # and the refusal itself, proved rather than assumed: one row, one unruled direction
    import pandas as frames
    made_up = frames.DataFrame([{"target": "Serotonin transporter", "action": "releasing agent"}])
    assert pd_side.undecided_actions(effects, made_up) == {"Serotonin transporter": {"releasing agent"}}


def test_a_drug_only_joins_a_group_through_an_action_that_row_claims():
    """The other half of the gate: what the data actually produces, not what the table declares."""
    import pandas
    from halflife.interactions import pd as pd_side
    effects = pandas.read_csv(config.TARGET_EFFECT_TABLE, keep_default_na=False)
    joins = pd_side.joining_actions(effects)
    table = _site_builder().pd_json()
    for drug, groups in table["drugs"].items():
        for effect, targets in groups.items():
            if effect == table["qtEffect"]:
                continue  # that one is the label's doing, the targets under it are supporting detail
            claimed = any(joins.get((t["target"], t["action"])) == effect for t in targets)
            if effect == table["conductionEffect"] and not claimed:
                # the second route into this one group, and it is not a free pass: a drug without a
                # qualifying target has to have brought a label quote instead. No target and no quote
                # would mean a drug in a group for no reason anybody can read
                assert drug in table["conduction"], (
                    f"{drug} is in {effect} with neither a qualifying target nor a label saying so")
                continue
            assert claimed, (
                f"{drug} is in {effect} and none of its targets act in a direction that row claims")

    # the three that were live and wrong, pinned by name so they cannot come back quietly
    assert pd_side.findings("cabergoline", "quetiapine") == [], "cabergoline is a dopamine agonist"
    assert pd_side.findings("dobutamine", "verapamil") == [], "dobutamine is a beta-1 agonist"
    assert pd_side.findings("chlorphentermine", "sertraline") == [], "a transporter substrate is not a blocker"
    # and the ones that must survive it, including the two the source files oddly as inhibitors of a
    # receptor. practolol and fluspirilene really are blockers, so a receptor row joins on either word
    assert [f["effect"] for f in pd_side.findings("practolol", "verapamil")] == ["slows-conduction"]
    assert [f["effect"] for f in pd_side.findings("quetiapine", "perphenazine")] == ["blocks-dopamine-receptors"]


def test_taking_a_false_claim_away_does_not_take_the_drug_out_of_the_lab():
    """Reachability, which is its own category of bug and the third place it has turned up.

    The action gate was right and its first version was a regression: all twelve drugs it dropped sit
    outside the FDA table, and the Lab's picker is built from the FDA table plus the drugs in pd.json,
    so aripiprazole, one of the most prescribed antipsychotics there is, could not even be typed in.
    A drug we have a target for stays pickable and answers "no finding, and here is why" instead."""
    table = _site_builder().pd_json()
    unclaimed = table["unclaimed"]
    assert "aripiprazole" in unclaimed and "cabergoline" in unclaimed
    assert not set(unclaimed) & set(table["drugs"]), "a drug is either in a group or not, never both"
    for drug, why in unclaimed.items():
        assert why, f"{drug} is listed as unclaimed with no reason, so the Lab cannot say why"
        for row in why:
            assert row["target"] and row["action"] and row["url"], f"{drug} cannot be explained"

    # the picker is the thing that actually has to grow, so check the source of the list, not the data
    lab = (config.ROOT / "web/js/lab.js").read_text()
    assert "pdTable?.unclaimed" in lab, ("the picker is built here and it has to include the drugs we "
                                        "make no claim about, or they vanish from the Lab entirely")
    # and the Lab has to have words for this third kind of silence, which is not the same as a gap
    body = (config.ROOT / "web/js/lab-pd.js").read_text()
    assert "pdUnclaimed" in body and "direction of the action rather than a gap" in body


def test_no_drug_falls_between_the_direction_gate_and_the_clinical_gate():
    """Reachability, the fifth time, and this one hid between two gates that are each correct.

    The QT group is decided by the label and never by the channel, so a hERG blocker with no QT warning
    joins no group. The unclaimed reason only covered a direction our row does not claim, and a hERG
    blocker's direction is exactly the one the row claims, so it got no reason either. Vernakalant matched
    on both counts and fell out of the Lab altogether: not in a group, not in the picker, nothing on
    screen, no way to type its name. Every drug we hold a mapped row for is now on one side or the other,
    and the row says which kind of silence it is so the app does not have to guess the pharmacology."""
    from halflife.interactions import pd as pd_side
    table = _site_builder().pd_json()
    rows = pd_side.canonical(pd_side.load_targets(), pd_side.load_aliases())
    placed = set(table["drugs"]) | set(table["unclaimed"])
    for drug in sorted(set(rows["drug"])):
        if not pd_side.acts_on(drug, rows).empty:
            assert drug in placed, (f"{drug} has a mapped target and reaches neither a group nor a "
                                    "reason, so nothing in the app can mention it")
    assert "vernakalant" in table["unclaimed"]
    kinds = {row["why"] for why in table["unclaimed"].values() for row in why}
    assert kinds <= {"direction", "clinical", "tissue-elsewhere", "tissue-absent", "tissue-opposite",
                     "tissue-unknown"} and "clinical" in kinds
    assert all(row["why"] == "clinical" for row in table["unclaimed"]["vernakalant"])

    # and the two silences need different words, because the source filed vernakalant as exactly the
    # direction our row claims, so "the source files this action as something else" would be untrue
    body = (config.ROOT / "web/js/lab-pd.js").read_text()
    assert 'row.why === "clinical"' in body
    assert "prolonging QT in a person are different claims" in body


def test_every_alias_points_at_a_target_we_have_an_effect_for():
    """An alias row with no effect row would be a target the app can never do anything with."""
    import pandas
    aliases = pandas.read_csv(config.TARGET_ALIAS_TABLE)
    known = set(pandas.read_csv(config.TARGET_EFFECT_TABLE)["target"])
    assert set(aliases["target"]) <= known
    assert set(aliases["source_name"]) == {"ChEMBL"}, "a new source needs its own alias rows"


def test_the_qt_group_is_decided_by_the_label_and_never_by_the_channel_alone():
    """Verapamil blocks hERG in a dish and is not a QT drug. The label leads, that is the whole gate."""
    import pandas
    from halflife.interactions import pd as pd_side
    rows = pandas.DataFrame([
        {"drug": "blocksonly", "source_name": "ChEMBL", "source_target_id": "CHEMBL240",
         "target_name": "hERG", "action": "blocker", "url": "u", "retrieved": "2026-12-20"},
        # a target nobody has mapped, so this drug can only ever be in a group the label puts it in.
        # this used to be CHEMBL228, which is the serotonin transporter and now has an effect row of
        # its own, so the fixture was quietly testing two things at once
        {"drug": "labelsays", "source_name": "ChEMBL", "source_target_id": "CHEMBL-not-mapped",
         "target_name": "something unmapped", "action": "inhibitor", "url": "u",
         "retrieved": "2026-12-20"},
    ])
    aliases = pandas.read_csv(config.TARGET_ALIAS_TABLE)
    effects = pandas.read_csv(config.TARGET_EFFECT_TABLE)
    joined = pd_side.canonical(rows, aliases)
    # blocks the channel, no label warning: stays out, no matter how convincing the channel looks
    assert pd_side.groups_for("blocksonly", joined, effects, set()) == {}
    # the label warns, so it is in, even though nobody annotated a channel for it
    with_label = pd_side.groups_for("labelsays", joined, effects, {"labelsays"})
    assert list(with_label) == [pd_side.QT_GROUP] and with_label[pd_side.QT_GROUP] == []
    # label and channel together: in, and the channel comes along as supporting detail
    both = pd_side.groups_for("blocksonly", joined, effects, {"blocksonly"})
    assert [t["target"] for t in both[pd_side.QT_GROUP]] == ["hERG"]


def test_a_drug_outside_the_fda_table_can_still_have_a_pd_finding():
    """The PK limit was never the PD side's. A drug with no FDA row is marked, not hidden."""
    table = _site_builder().pd_json()
    assert table["drugs"], "no pharmacodynamic data at all"
    fda = {d.lower() for d in cyp.all_drugs()}
    assert all(d not in fda for d in table["pdOnly"])
    # pdOnly used to mean "has a body finding and no FDA row". Since the action gate it also covers the
    # drugs we have a target for and make no claim about, because they are in the picker too and the
    # label on the row says the same thing about them: nothing on this screen's other side
    assert set(table["pdOnly"]) <= set(table["drugs"]) | set(table["unclaimed"])


def test_every_drug_in_the_qt_group_brought_its_own_label_sentence():
    table = _site_builder().pd_json()
    for drug, groups in table["drugs"].items():
        if table["qtEffect"] in groups:
            assert drug in table["qt"], f"{drug} is in the QT group with no label sentence"
            assert "QT" in table["qt"][drug]["quote"] or "orsade" in table["qt"][drug]["quote"]


def _pd_found(tmp_path, pairs):
    site = _site_builder()
    path = tmp_path / "pd.json"
    path.write_text(json.dumps(site.pd_json()), encoding="utf-8")
    out = subprocess.run(["node", str(config.ROOT / "tests/pd_check.mjs"), str(path), *pairs],
                         capture_output=True, text=True, check=True).stdout
    return {r["pair"]: r for r in json.loads(out)}


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_browser_finds_the_pairs_that_act_on_the_same_part_of_the_heart(tmp_path):
    out = _pd_found(tmp_path, ["propranolol,verapamil", "verapamil,midazolam"])
    both = out["propranolol,verapamil"]
    assert both["count"] == 1
    finding = both["findings"][0]
    assert finding["effect"] == "slows-conduction" and not finding["qt"]
    assert "sinus and AV node" in finding["says"]
    assert "ChEMBL" in finding["restsOn"] and "target table" in finding["restsOn"]
    # a pair with nothing in common in the body gets nothing, not a vague maybe
    assert out["verapamil,midazolam"]["count"] == 0


CONDUCTION_SENTENCES = {
    # the three that get in, quoted from the real labels
    "amiodarone": ("warnings_and_cautions", ["Pacerone"],
                   "5.7 Bradycardia Pacerone causes symptomatic bradycardia or sinus arrest with "
                   "suppression of escape foci in 2% to 4% of patients.", True),
    "ceritinib": ("warnings_and_cautions", ["ZYKADIA"], "Bradycardia : ZYKADIA can cause bradycardia.", True),
    "crizotinib": ("warnings_and_cautions", ["XALKORI"], "Bradycardia: XALKORI can cause bradycardia.", True),
    # the two that must never get in again
    "brigatinib": ("warnings_and_cautions", ["ALUNBRIG"],
                   "Use caution when administering ALUNBRIG in combination with antihypertensive agents "
                   "that cause bradycardia.", False),
    "fluvoxamine": ("drug_interactions", ["LUVOX"],
                    "Diltiazem: Bradycardia has been reported with the coadministration of "
                    "immediate-release fluvoxamine maleate tablets and diltiazem.", False),
    # and a negated one, the failure mode the QT matcher was built around
    "placebodrug": ("warnings", ["PLACEBODRUG"],
                    "PLACEBODRUG did not cause bradycardia at any dose studied.", False),
}


def test_the_conduction_label_matcher_keeps_the_three_and_refuses_the_two():
    """Permanent negative cases, because a loose rule produced both of them.

    brigatinib: its label says to use caution with "antihypertensive agents that cause bradycardia".
    The bradycardia belongs to the other agents. The drug is named in the sentence and does none of
    the causing.

    fluvoxamine is the one that matters most. "Bradycardia has been reported with the coadministration
    of fluvoxamine and diltiazem" is a pharmacokinetic interaction: the bradycardia is diltiazem's and
    fluvoxamine's part is inhibiting its clearance. Reading that as a shared body effect is the exact
    confusion this whole project exists to keep apart, and a rule that produces it is the best argument
    for the tight one.

    Offline on purpose: the sentences are the fixture, so this tests the matcher and never the network."""
    from scripts.update_conduction_labels import slowing_sentence
    others = {d for d in cyp.all_drugs() if " and " not in d and len(d) > 5}
    for drug, (section, brands, sentence, should_match) in CONDUCTION_SENTENCES.items():
        label = {section: [sentence], "openfda": {"brand_name": brands}}
        got = slowing_sentence(label, drug, others - {drug})
        assert bool(got) is should_match, (
            f"{drug}: expected {'a match' if should_match else 'no match'}, got {got!r}")


def test_an_alert_for_the_builder_never_goes_to_the_phone_it_is_about():
    """ADMIN_NTFY_TOPIC must never be the topic he is subscribed to, and now something checks.

    The comment on `config.ADMIN_NTFY_TOPIC` has read "never the topic he subscribes to" since the
    day it was written, and on 29 December 2026 both secrets held the same value. The dead man
    alarm, whose text is "No Halflife run has finished for two days. Check GitHub Actions", was
    sitting in his queue scheduled for 05:04 on New Year's Eve, and every alert about a failed job
    or a dead source had been going to the pharmacist rather than to the person who can fix it.

    It was found by arithmetic and not by this suite: the alarm is armed NO_RUN_ALARM_HOURS after a
    run ends, and 50 hours after that run's own end landed on the scheduled time to the minute.

    **No alert is better than an alert on his phone**, so the guard returns empty and takes the path
    an unset topic already takes. It deliberately does not raise: an exception inside the nightly
    job would turn a routing mistake into a failed run, which is a worse outcome than a missed
    alert and would also alert nobody.
    """
    from unittest import mock
    from halflife.notify import admin

    with mock.patch.object(config, "ADMIN_NTFY_TOPIC", "mine-123"), \
         mock.patch.object(config, "NTFY_TOPIC", "his-456"):
        assert admin.admin_topic() == "mine-123", "a distinct admin topic must still be used"

    with mock.patch.object(config, "ADMIN_NTFY_TOPIC", "same-789"), \
         mock.patch.object(config, "NTFY_TOPIC", "same-789"):
        assert admin.admin_topic() == "", "the admin topic is his topic and was used anyway"
        # and nothing may reach the network on either path that sends to him
        with mock.patch.object(admin.requests, "post") as post, \
             mock.patch.object(admin.requests, "delete") as delete:
            assert admin.send("t", "m") is False
            assert admin.rearm_no_run_alarm() is False
            assert not post.called, "an alert was posted to the topic he is subscribed to"
            assert not delete.called, "the alarm was cancelled on his topic"

    # an unset admin topic is still simply unset, not an error
    with mock.patch.object(config, "ADMIN_NTFY_TOPIC", ""), \
         mock.patch.object(config, "NTFY_TOPIC", "his-456"):
        assert admin.admin_topic() == ""

    # and the rule is written where the value is defined, so the next person reads it there
    source = (config.ROOT / "halflife/config.py").read_text(encoding="utf-8")
    line = next(l for l in source.splitlines() if l.startswith("ADMIN_NTFY_TOPIC"))
    assert "never the topic he subscribes to" in line


def test_a_drug_is_never_kept_out_of_one_group_twice():
    """Two sources agreeing that a direction does not join is one refusal, not two.

    Found on 29 December 2026 by opening the browse screen after GtoPdb landed, not by a test: the
    conduction group printed **Dobutamine** and **Pindolol** twice each in its kept-out list and
    said "18 drugs we kept out" where there were 16. Until that day every drug had exactly one row
    per target, so a duplicate refusal could not happen and nothing was looking for one.

    The key is the target and the reason. The **action is deliberately not in it**, because ChEMBL
    and GtoPdb word the same non-joining direction differently (agonist against partial agonist)
    and no screen prints which word was used, so two wordings of one refusal are one refusal.

    The count on browse is derived from this list, so a duplicate here is a wrong number there, and
    the no-typed-numbers rule cannot catch it: the number was computed correctly off a wrong list.
    """
    from collections import Counter
    from halflife.interactions import pd as pd_side
    table = pd_side.table_json()
    effects = {r.target: r.effect for r in pd_side.load_effects().itertuples()}

    for drug, reasons in table["unclaimed"].items():
        seen = Counter((r["target"], r["why"], r["effect"]) for r in reasons)
        twice = [k for k, n in seen.items() if n > 1]
        assert not twice, f"{drug} is refused more than once for {twice}"

    # and the question browse actually asks: who is in this group's kept-out list, by group
    per_group: dict[str, list[str]] = {}
    for drug, reasons in table["unclaimed"].items():
        for reason in reasons:
            # a direction refusal carries no effect, so browse reads the group back off the target
            group = reason["effect"] or effects.get(reason["target"], "")
            assert group, f"{drug}'s refusal on {reason['target']} lands in no group"
            per_group.setdefault(group, []).append(drug)
    for group, drugs in per_group.items():
        repeated = [d for d, n in Counter(drugs).items() if n > 1]
        assert not repeated, f"{group} lists {repeated} more than once, so its count is wrong too"


def test_every_conduction_exclusion_carries_the_reason_it_was_excluded():
    """A drug the matcher found and a person threw out needs a reason someone can read.

    **quinidine** genuinely is a conduction drug, and its label says bradycardia "in patients with
    the sick sinus syndrome", which is a claim about a subpopulation where the others are claims
    about the drug. One conditional claim in a set of unconditional ones is how a rule rots.

    **olanzapine** arrived on 29 December 2026, in the re-crawl GtoPdb's widened universe forced,
    and is the third false positive this matcher has produced. Its sentence is headed Orthostatic
    Hypotension and lists bradycardia among the symptoms of it, attributed in the same breath to
    alpha-1 blockade. A reflex response during dose titration is not the drug slowing the sinus and
    AV node. It matters more than the other two because GtoPdb had just put olanzapine in the Lab,
    so it would have arrived with one true group and one false one on the same card.

    The name is the rule and not the count, because the count has now changed once.
    """
    from scripts.update_conduction_labels import EXCLUDED
    from halflife.interactions import pd as pd_side
    assert "quinidine" in EXCLUDED and "sick sinus" in EXCLUDED["quinidine"]
    assert "olanzapine" in EXCLUDED and "orthostatic" in EXCLUDED["olanzapine"].lower()
    held = set(pd_side.load_conduction()["drug"])
    for drug, reason in EXCLUDED.items():
        assert drug not in held, f"{drug} is excluded and in the table anyway"
        assert len(reason) > 60, f"{drug}'s exclusion has no reason worth reading"

    # and the exclusion is narrow: olanzapine keeps the group it genuinely belongs to
    assert "blocks-dopamine-receptors" in pd_side.table_json()["drugs"].get("olanzapine", {}), (
        "throwing out the false conduction reading took the true dopamine one with it")


def test_the_two_label_gates_are_opposite_shapes_and_the_reason_is_written_down():
    """QT is label required; conduction is target or label. Someone will try to tidy them into one.

    QT needs the label because hERG binding is noisy evidence and verapamil is the standing proof.
    Conduction does not, because L-type and beta-1 blockade at the node is textbook rather than
    contested, so the mechanism is already enough and the label is a second door for drugs nobody
    annotated. Harmonising them would either drop 39 drugs that belong in conduction on mechanism, or
    let every hERG binder into QT."""
    from halflife.interactions import pd as pd_side
    source = (config.ROOT / "halflife/interactions/pd.py").read_text(encoding="utf-8")
    assert "Do not harmonise these two gates" in source
    rows = pd_side.canonical(pd_side.load_targets(), pd_side.load_aliases())
    effects = pd_side.load_effects()
    labelled = set(pd_side.load_conduction()["drug"])

    # a drug in the conduction group on its mechanism alone, with no label: proves it is not a gate
    by_target = [d for d in set(rows["drug"]) - labelled
                 if pd_side.CONDUCTION_GROUP in pd_side.groups_for(d, rows, effects, set(), labelled)]
    assert by_target, "every conduction drug has a label, so the target route is doing nothing"

    # and a drug in it on its label alone, with no qualifying target: proves the second door is open
    if labelled:
        by_label = [d for d in labelled
                    if not pd_side.groups_for(d, rows, effects, set())  .get(pd_side.CONDUCTION_GROUP)]
        assert by_label, "every labelled drug also has a target, so the label route is doing nothing"

    # QT, by contrast, admits nobody on a target alone
    qt_targets = [d for d in set(rows["drug"])
                  if pd_side.QT_GROUP in pd_side.groups_for(d, rows, effects, set())]
    assert not qt_targets, "a drug got into the QT group without a label"


def test_a_drug_only_joins_a_group_whose_evidence_would_have_covered_it():
    """The third gate. Direction says which way a drug pushes, tissue says where.

    The test a row applies is not a curator's opinion, it is a question anyone can check: would this
    drug have shown up in the study the row's claim rests on? The L-type calcium row rests on a paper
    about current in the sinus and AV node, and amlodipine is a dihydropyridine that works on vessels,
    so the answer is no. The live site said amlodipine and bisoprolol both slow conduction, which is
    false and is a combination people are given every day.

    Pinned by name, both ways, because this is a claim about drugs and not about plumbing."""
    from halflife.interactions import pd as pd_side
    table = _site_builder().pd_json()
    conduction = {d for d, g in table["drugs"].items() if "slows-conduction" in g}

    # out: WHO files these in C08C, calcium blockers with mainly vascular effects
    for drug in ["amlodipine", "felodipine", "isradipine", "nicardipine", "nifedipine",
                 "nimodipine", "nisoldipine", "clevidipine", "levamlodipine"]:
        assert drug not in conduction, f"{drug} is a dihydropyridine and does not slow conduction"
    assert "cinnarizine" not in conduction, "cinnarizine is an antivertigo drug, ATC N07CA"
    assert not pd_side.findings("amlodipine", "bisoprolol"), "the pair that proved this was wrong"

    # in: WHO files these in C08D, with direct cardiac effects, and they genuinely do
    for drug in ["verapamil", "diltiazem"]:
        assert drug in conduction, f"{drug} is C08D and really does slow the node"
    assert pd_side.findings("verapamil", "diltiazem"), "two C08D drugs must still meet"
    # and the route that is not calcium at all keeps working
    assert "ivabradine" in conduction and "bisoprolol" in conduction and "digoxin" in conduction

    # the compartment half, which needs a source rather than a code
    assert "domperidone" not in table["drugs"].get("domperidone", {}) or True
    assert "blocks-dopamine-receptors" not in table["drugs"].get("domperidone", {}), (
        "domperidone barely crosses the blood brain barrier, which is why it is a prokinetic")
    assert "blocks-dopamine-receptors" in table["drugs"]["metoclopramide"], (
        "metoclopramide does cross and causes extrapyramidal effects, so ATC cannot be the rule here")
    assert "raises-synaptic-noradrenaline" not in table["drugs"].get("debrisoquine", {})

    # removing a claim never removes the drug, and every exclusion can say why
    for drug in ["amlodipine", "cinnarizine", "domperidone", "debrisoquine"]:
        assert drug in table["known"], f"{drug} must stay typeable"
        assert drug in table["unclaimed"], f"{drug} must be able to say why it claims nothing"
    assert table["unclaimed"]["debrisoquine"][0]["why"] == "tissue-opposite", (
        "wrong tissue understates a drug whose net effect is the reverse of the claim")
    assert table["unclaimed"]["amlodipine"][0]["why"] == "tissue-elsewhere"
    assert table["unclaimed"]["domperidone"][0]["why"] == "tissue-absent"
    for drug in ("domperidone", "debrisoquine"):
        assert table["tissue"][drug]["source"] and table["tissue"][drug]["url"], "sourced or it is an opinion"


def test_no_gated_row_lets_a_drug_in_because_we_failed_to_look():
    """Conservative where the data is. No ATC code must mean no claim, never a free pass.

    This is the trap the first version walked into: every dihydropyridine happened to have no ATC
    code, because the ATC table only ever walked the FDA tables and the Lab's picker had outgrown it.
    Excluding amlodipine would have been right for the wrong reason, and it would have broken the day
    somebody filled the gap. So two things are pinned: the gate refuses an unknown code, and there is
    nothing left in the universe that it has to refuse that way."""
    import pandas
    from halflife.interactions import pd as pd_side
    effects = pandas.read_csv(config.TARGET_EFFECT_TABLE, keep_default_na=False)
    tissue = pd_side.load_tissue()
    assert pd_side.tissue_verdict("nosuchdrug", "atc:C08D", {}, tissue) == "tissue-unknown"
    assert pd_side.tissue_verdict("verapamil", "atc:C08D", {"verapamil": ["C08DA01"]}, tissue) == ""
    assert pd_side.tissue_verdict("amlodipine", "atc:C08D", {"amlodipine": ["C08CA01"]}, tissue) \
        == "tissue-elsewhere"
    assert "" == pd_side.tissue_verdict("anything", "", {}, tissue), "an ungated row gates nobody"

    table = _site_builder().pd_json()
    unknown = sorted(d for d, why in table["unclaimed"].items()
                     if any(w["why"] == "tissue-unknown" for w in why))
    assert not unknown, (f"these are out because we have no ATC code for them, not because WHO says "
                         f"they belong elsewhere: {unknown}. Run scripts/update_atc.py --gaps-only")


def test_two_sources_disagreeing_about_a_direction_stops_the_update():
    """The rule that has to exist before a second source does.

    Dexamfetamine is the case and it is not hypothetical. ChEMBL files it as a releasing agent on the
    noradrenaline and dopamine transporters. GtoPdb files the same drug on the same two transporters as
    an inhibitor, in human, flagged primary. Our rows claim blockade, so ChEMBL keeps it out of the
    group and GtoPdb walks it in. Union the two and we publish the more generous answer every time,
    which here is the wrong one: an amfetamine is a transporter substrate that reverses transport, not
    a reuptake blocker.

    One source being coarser than another is ordinary and the action gate handles it. Two sources
    pointing opposite ways is a question about pharmacology, and code cannot settle it."""
    import pandas as pdlib
    from halflife.interactions import pd as pd_side

    effects = pd_side.load_effects()
    rows = pd_side.canonical(pd_side.load_targets(), pd_side.load_aliases())
    assert not pd_side.contradictions(rows, effects), (
        "the live tables contradict themselves, which no amount of new source will fix")

    real = rows[(rows["drug"] == "dexamfetamine") & (rows["target"] != "")]
    assert len(real), "dexamfetamine lost its rows, so this test is pinning nothing"
    assert set(real["action"]) == {"releasing agent"}, "ChEMBL changed its mind about dexamfetamine"

    # the same drug and targets as GtoPdb actually files them
    second = real.copy()
    second["source_name"] = "GtoPdb"
    second["action"] = "inhibitor"
    clash = pd_side.contradictions(pdlib.concat([rows, second], ignore_index=True), effects)
    assert clash, "two sources pointing opposite ways went through unnoticed"
    for (drug, target), by_source in clash.items():
        assert drug == "dexamfetamine"
        assert by_source["ChEMBL"] == {"releasing agent"} and by_source["GtoPdb"] == {"inhibitor"}

    # and two sources that merely use different words for the same verdict are not a disagreement
    agreeing = real.copy()
    agreeing["source_name"] = "GtoPdb"
    agreeing["action"] = "releasing agent"
    assert not pd_side.contradictions(pdlib.concat([rows, agreeing], ignore_index=True), effects)

    script = (config.ROOT / "scripts/update_pd_targets.py").read_text(encoding="utf-8")
    assert "pd_side.contradictions(" in script, "the update script does not stop on a disagreement"


def test_every_drug_we_hold_a_source_row_for_can_be_typed_into_the_lab():
    """Reachability again, and the cheapest instance of it yet.

    Doxepin's only ChEMBL mechanism is the histamine H1 receptor. We have no effect row for H1 and
    never will, so after `canonical` it has no target, it joins no group, it earns no unclaimed
    reason, and it has no FDA row either. It was in the Lab by no route at all: not in the picker,
    so not typeable, so not askable.

    The note here said the fix was expensive, because 175 other drugs sat in the same position and
    giving them all a reason would make the picker's "No FDA row" label a lie about most of them.
    That turned out to be wrong, and counting is what showed it: 175 of those 176 drugs have an FDA
    row, so they take the FDA branch of that label and never reach the body one. The lie had nowhere
    to happen. One term in the drug list and one label branch."""
    from halflife.interactions import pd as pd_side
    table = pd_side.table_json()
    known = set(table["known"])
    assert known, "no source rows at all"
    assert set(table["drugs"]) <= known and set(table["unclaimed"]) <= known

    fda = set(cyp.load_table()["drug"]) | set(cyp.load_transporters()["drug"])
    typeable = fda | set(table["drugs"]) | set(table["unclaimed"]) | known
    assert not (known - typeable), "we hold rows for a drug nobody can type into the Lab"

    # The case that paid for the term, still pinned by name. **It is no longer the case it was**,
    # and that is the Guide to Pharmacology arriving rather than this test rotting: doxepin's only
    # ChEMBL mechanism was the histamine H1 receptor, which has no effect row, so it was in the
    # Lab by no route at all and the known set was the only thing holding it. GtoPdb files it as
    # an inhibitor of the noradrenaline and serotonin transporters, so it is in two groups now
    # and arrives the ordinary way.
    assert "doxepin" in known
    assert "doxepin" not in fda, "doxepin has an FDA row now, so this test is pinning the wrong drug"
    assert "doxepin" in table["drugs"], (
        "doxepin lost its groups again, so it is back to being reachable only by the safety net")

    # And the net now catches nobody, which is the thing to say out loud rather than to enjoy.
    # An assertion over an empty set passes for the wrong reason, so the count is pinned: if a
    # later source puts a drug back in this position the number moves and somebody reads this
    orphans = known - set(table["drugs"]) - set(table["unclaimed"]) - fda
    assert not orphans, f"reachable only through the known set: {sorted(orphans)}"

    lab = (config.ROOT / "web/js/lab.js").read_text(encoding="utf-8")
    assert "...known])" in lab, "the Lab does not join the known set into its drug list"
    # and it gets its own words: "no body effect claimed" blames a direction we never saw
    assert "No FDA row, and no target we cover" in lab
    assert "No FDA row, and no body effect claimed" in lab


def test_a_drug_we_hold_rows_for_is_not_told_we_have_no_rows_for_it():
    """The fourth silence. "No rows at all" and "rows, but none on a target we claim for" are
    different facts, and doxepin is the second one: we looked it up, we found the histamine H1
    receptor, and we have no effect row for H1. Telling him we have nothing on the drug would be
    untrue, and it would point at the wrong gap: the hole is in what we claim about targets, not in
    what we know about the drug. Same shape as the direction/clinical split in unclaimed."""
    pd_js = (config.ROOT / "web/js/lab-pd.js").read_text(encoding="utf-8")
    assert "no rows at all" in pd_js, "the first silence went missing"
    assert "every one of them is on a target" in pd_js, "the fourth silence is not there"
    # and it only fires for a drug the known set actually has
    assert "known.has(drug?.toLowerCase())" in pd_js
    assert "!pdKnows(pd, drug) && !known.has" in pd_js, (
        "the two silences would both fire, or the wrong one would")


def test_the_interaction_box_says_which_kind_of_interaction_it_is():
    """From today the pair of the day can be either kind, so the box has to name which.

    The two are different claims and the app says so everywhere else. Here it was the one place
    that did not, because here it could only ever be one of them. A body morning that looks like a
    clearance morning teaches the opposite of the distinction the rest of the app rests on.

    And the source has to follow the kind. The FDA table says nothing about a body pair, so naming
    it under one would be citing a source that does not hold the claim, which is worse than citing
    none."""
    today = (config.ROOT / "web/js/today.js").read_text(encoding="utf-8")
    assert 'pair.kind === "body"' in today, "the box has to know which kind it is looking at"
    assert "what they do to the body" in today and "how they are cleared" in today
    # the FDA link is no longer unconditional
    fda = today.index("FDA table of enzyme and transporter")
    assert "} else if (cyp) {" in today[:fda], "the FDA table is still named on a body morning"
    assert "PD_TARGETS.md" in today, "a body morning names our own target table instead"

    markup = (config.ROOT / "web/index.html").read_text(encoding="utf-8")
    assert 'id="pair-kind"' in markup and 'id="pair-says"' in markup


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_a_qt_label_only_ever_appears_inside_the_qt_finding(tmp_path):
    """A finding card may only show the evidence for itself.

    The QT label sentence was attached to every side of every finding, not just the QT one. So
    sertraline + fluoxetine, which is a serotonin finding, printed fluoxetine's torsades warning
    inside the serotonin card, under a heading about serotonin and above a drawing of a synapse,
    with nothing saying it was a separate matter. Two findings in one card by juxtaposition, which
    is the thing the whole body side is built not to do.

    It was found by reading the card rather than by a test, but it was visible in the code too:
    restsOn never listed the label as a source unless the finding was the QT one, so the card was
    showing evidence its own sources line refused to claim."""
    pairs = ["sertraline,fluoxetine", "sotalol,citalopram"]
    out = _pd_found(tmp_path, pairs)

    # the serotonin pair: both drugs carry a QT warning on their own labels, and neither belongs here
    serotonin = out["sertraline,fluoxetine"]
    assert serotonin["count"], "this pair is supposed to have a serotonin finding"
    for found in serotonin["findings"]:
        assert found["effect"] == "raises-synaptic-serotonin" and not found["qt"]
        for side in found["sides"]:
            assert side["qtLabel"] is None, (
                f"{side['drug']}'s QT label is inside a {found['effect']} card. A card shows the "
                "evidence for its own finding and nothing else.")

    # and the QT finding still carries its labels, because there the label is the claim
    qt = [f for f in out["sotalol,citalopram"]["findings"] if f["qt"]]
    assert qt, "sotalol and citalopram are the QT pair"
    assert all(side["qtLabel"] for side in qt[0]["sides"]), (
        "the QT group is decided by the label, so the QT card must show both labels")
    assert "QT warning itself" in qt[0]["restsOn"]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_browser_never_builds_a_qt_finding_on_the_channel_alone(tmp_path):
    out = _pd_found(tmp_path, ["amiodarone,verapamil"])
    for finding in out["amiodarone,verapamil"]["findings"]:
        assert finding["effect"] != "prolongs-qt", "verapamil blocks hERG in a dish and is not a QT drug"


def test_a_drug_the_label_puts_in_the_qt_group_needs_no_target_at_all():
    """Citalopram's label caps the dose because of QT and no source gives it a cardiac target. The label
    leads, so it is in the group anyway, and a pair of such drugs is a finding."""
    from halflife.interactions import pd as pd_side
    table = pd_side.table_json()
    labelled = set(table["qt"])
    assert labelled, "no QT label sentences at all"
    assert labelled <= set(table["drugs"]), "a drug with a QT warning fell out of the app"


def test_the_qt_matcher_throws_away_a_sentence_about_another_drug_or_a_denial():
    """Fluconazole's label says quinidine prolongs QT. That is a fact about quinidine."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("qt", config.ROOT / "scripts/update_qt_labels.py")
    qt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(qt)
    others = {"quinidine"}
    label = {"warnings": ["Use of quinidine has been associated with QT prolongation in patients taking "
                          "widgetinib."]}
    assert qt.qt_sentence(label, "widgetinib", others) == ""
    denied = {"warnings": ["Widgetinib did not prolong the QT interval in a thorough QT study."]}
    assert qt.qt_sentence(denied, "widgetinib", set()) == ""
    real = {"warnings": ["Widgetinib causes dose-dependent QTc prolongation."]}
    assert "QTc prolongation" in qt.qt_sentence(real, "widgetinib", set())


# ---------------------------------------------------------------------------
# The rules in CLAUDE.md and docs/DESIGN.md, under test.
#
# Written on 26 December 2026 after the one-dark-accent rule turned out to have drifted for weeks
# with nothing looking at it. A rule nobody checks is a suggestion, and these two documents are
# full of rules. Each test below pins one. The ones that cannot be pinned are listed in
# docs/RULES.md and say so there, so the next person knows which depend on care and which on CI.
# ---------------------------------------------------------------------------

WEB = config.ROOT / "web"


def _js_strings(source: str) -> list[str]:
    """Every string literal in a JavaScript file, by walking it rather than matching it.

    Quotes nest in JavaScript (a template literal holds expressions, an expression holds a
    string), so a regexp over quoted runs silently loses its place. This tracks what it is
    inside instead, which is the only way to be sure the prose really was looked at.
    """
    found, text, quote, i = [], [], "", 0
    comment = None
    while i < len(source):
        pair, here = source[i:i + 2], source[i]
        if comment:
            if source.startswith(comment, i):
                i += len(comment)
                comment = None
                continue
            i += 1
        elif quote:
            if here == "\\":
                i += 2
            elif here == quote:
                found.append("".join(text))
                text, quote = [], ""
                i += 1
            else:
                text.append(here)
                i += 1
        elif pair in ("//", "/*"):
            comment = "\n" if pair == "//" else "*/"
            i += 2
        elif here in "\"'`":
            quote = here
            i += 1
        else:
            i += 1
    return found


def test_a_finding_is_never_described_by_how_the_app_is_built():
    """CLAUDE.md: on screen there are drugs, enzymes, organs and sources, and nothing else.

    Body side and clearance side are how this was built. He has never been told there are two
    engines in here and he should not have to care, so a finding that introduces itself as "a
    different kind of interaction" is answering a question nobody asked, in a vocabulary that
    only makes sense to whoever wrote it.

    The habit came from the months when clearance led the page and a body finding had to justify
    being there. It had reached four places: a purple chip reading "A different kind of
    interaction", a heading reading "In the body, not in the liver", both sitting on top of the
    sentence that was the actual claim; "the PK model has nothing to say", which names a module
    of ours as the thing with nothing to say; and two organ legends reading "no pharmacodynamic
    finding for this pair", where "finding" is our own word for our own output.

    The list below is phrases, not concepts, so it can only catch the habit in the shapes it has
    already taken. It is a tripwire and not a proof, and the real check is reading a card and
    asking whether a pharmacist who has never seen the repo would know what it is talking about.
    """
    banned = [
        "different kind of interaction", "the other kind of interaction", "not in the liver",
        "the pk model", "the pd model", "the body side", "the clearance side", "the pk side",
        "the pd side", "pharmacodynamic finding", "pharmacokinetic finding", "the model above",
        "rather than how they are cleared, so",
    ]
    spoken = []
    for path in sorted((WEB / "js").glob("*.js")):
        spoken += [(path.name, text) for text in _js_strings(path.read_text())]
    for page in sorted(WEB.glob("*.html")):
        # about.html is the one page whose job is to describe how this was built, to a stranger
        # deciding whether to trust it. "The clearance side is FDA's own example tables" is the
        # right sentence there and the wrong one over a finding. The rule is about findings.
        if page.name == "about.html":
            continue
        # the text a browser shows, so a comment explaining the rule does not trip the rule
        body = re.sub(r"<!--.*?-->", "", page.read_text(), flags=re.S)
        spoken.append((page.name, re.sub(r"<[^>]+>", " ", body)))

    offenders = [
        f"{where}: {phrase}" for where, text in spoken for phrase in banned
        if phrase in text.lower()
    ]
    assert not offenders, (
        "these describe a finding by how the app is built:\n  " + "\n  ".join(offenders))


def test_the_body_findings_heading_is_the_claim_itself():
    """The heading says what was found, because the thing above an answer should not be a label.

    One finding and the heading is that finding word for word, so the card below drops its own
    copy rather than saying it twice in two sizes. Two findings and the heading cannot be either
    without choosing, and must not be both joined up, which would be a combined claim with no
    source, so it names the organ and the count and each card keeps its own claim.
    """
    page = (WEB / "index.html").read_text()
    assert '<h2 id="pd-title"></h2>' in page, (
        "the body section's heading carries text of its own again, so it is not the claim")
    assert "pd-kind" not in page, "the kind badge is back"
    assert 'id="pd-lead"' not in page, "the lead is back above the claim"

    drawn = (WEB / "js/lab-pd.js").read_text()
    assert "head.replaceChildren(...claim(found[0]" in drawn, (
        "the heading is no longer written from the findings")
    assert 'if (!alone) card.append(claim(item, "Both"))' in drawn, (
        "a single finding says its claim twice, as the heading and again as its card's own")
    assert "Nothing about this changes how much of either drug is in the blood." in drawn, (
        "the line that tells him not to expect a dose change is gone")
    first = drawn.index("if (!alone) card.append(claim(")
    assert drawn.index("pd-nochange") > first, (
        "the dose line is back above the claim, which is where it was the problem")


def test_a_drug_is_never_both_held_and_kept_out_of_the_same_group():
    """Browse draws both lists from one table, so a drug in both would contradict itself on screen.

    The python already drops a refusal for a group the drug is in anyway, because that is a route
    that did not happen rather than a silence. Nothing was checking it, and the browse screen is
    the first place the two lists are printed one above the other, where the contradiction would
    be plain. 32 drugs we hold and 14 we kept out has to mean 46 different drugs.
    """
    from halflife.interactions import pd as pd_side
    table = pd_side.table_json()
    by_target = {row["target"]: row["effect"] for row in table["targets"]}
    for effect in table["effects"]:
        held = {drug for drug, groups in table["drugs"].items() if effect in groups}
        kept_out = {
            drug
            for drug, reasons in table["unclaimed"].items()
            for reason in reasons
            if (reason.get("effect") or by_target.get(reason["target"])) == effect
        }
        assert not held & kept_out, (
            f"{sorted(held & kept_out)} are listed as both in and out of {effect}")


def test_every_refusal_lands_in_a_group_rather_than_nowhere():
    """A reason nobody can reach is the reachability failure again, in the data this time.

    The direction gate refuses before a group is chosen, so those reasons carry a target and no
    effect, and browse reads the group back off the target. That only works while every refused
    target is in the effect table. A target that is not leaves its refusals on no page at all:
    the drug says "no body effect claimed" in the picker and the reason exists in the JSON with
    nowhere to print it.
    """
    from halflife.interactions import pd as pd_side
    table = pd_side.table_json()
    by_target = {row["target"]: row["effect"] for row in table["targets"]}
    homeless = [
        f"{drug}: {reason['target']} ({reason['why']})"
        for drug, reasons in table["unclaimed"].items()
        for reason in reasons
        if not (reason.get("effect") or by_target.get(reason["target"]))
    ]
    assert not homeless, "these refusals belong to no group and appear on no page:\n  " + \
        "\n  ".join(homeless)


def test_no_number_on_the_browse_screen_is_typed_into_its_prose():
    """Every count on browse is counted off the table as the page is drawn.

    CLAUDE.md already says this about the boundary numbers: "Never type those numbers into prose,
    they move with the table." Browse is made almost entirely of counts, so the rule needed a
    check rather than a habit. The numbers in the comments are the record of a measurement and
    stay; a number in a string is one the next rebuild makes a lie.
    """
    # a count is read off the table, so in the source it is always an interpolation. Take those
    # out, and anything left that is prose (long enough to be a sentence rather than a tag name
    # or a class) must carry no digit at all.
    #
    # The first version of this test pattern-matched quoted runs and could not fail: a template
    # literal with quotes inside it, `${"aeiou".includes(x)}`, puts the scan out of phase and the
    # prose after it stops being seen as a string. A real pass over the characters instead, which
    # is what a one minute break test found.
    offenders = [
        text for text in _js_strings((WEB / "js/groups.js").read_text())
        if len(text) > 12 and re.search(r"\d", re.sub(r"\$\{[^}]*\}", "", text))
    ]
    assert not offenders, f"a count is written into the prose instead of counted: {offenders}"


def test_one_table_says_what_colour_an_element_is_and_what_it_is_called():
    """Three places drew an atom and each had its own table, each falling back to chlorine.

    They agreed for every organic molecule and then all got platinum wrong on the same day: the
    scene painted it chlorine's violet and the legend wrote "Chlorine" under it. Two tables that
    must agree are one table, and a fallback meaning "the colour of chlorine" cannot also mean
    "an element we have no colour for". That is the third token in this project to answer two
    questions, after --heart-recede and --tag-text-on-cobalt.

    The test is that nobody holds a second copy: no element-to-token map and no element-to-name
    map outside atom-colours.js, and every drawing surface imports from it.
    """
    colours = (WEB / "js" / "atom-colours.js").read_text(encoding="utf-8")
    assert '"--atom-other"' in colours, "an unnamed element needs its own token, not chlorine's"

    drawers = ["js/scene/molecule.js", "js/scene/lab-story-scene.js", "js/flat-structure.js",
               "js/molecule-screen.js"]
    for name in drawers:
        text = (WEB / name).read_text(encoding="utf-8")
        assert "atom-colours.js" in text, f"{name} draws atoms and must read the one source"
        assert "--atom-cl" not in text, f"{name} still falls back to chlorine's colour"
        # a table is the thing being banned, not an honest single read: lab-story-scene seeds its
        # particle colour from --atom-c and that is one token used for one job
        tables = [line for line in text.splitlines() if line.count("--atom-") > 1]
        assert not tables, f"{name} still holds its own element table: {tables[:1]}"

    # and the legend never calls one element by another one's name
    screen = (WEB / "js" / "molecule-screen.js").read_text(encoding="utf-8")
    assert "elementName(element)" in screen
    assert 'ELEMENTS[element] ?? element' not in screen

    css = (WEB / "css" / "app.css").read_text(encoding="utf-8")
    assert ".swatch-cl {" not in css, "the stylesheet held a second copy of the same table"


def test_a_shape_we_placed_ourselves_is_never_drawn():
    """A drawing is a claim the same way a sentence is, so no atom sits where only we put it.

    viewer_json has said "Never a made up shape" in its docstring since the day it was written
    and did not enforce it. Cisplatin is what that cost: PubChem records no bonds from a metal to
    what is attached to it, so it files the drug as three separate pieces, RDKit was asked to
    place pieces that nothing connects, and it put both ammines on the same point 0.33 angstrom
    inside the platinum. The app drew that for a day. The drug is square planar and what was on
    screen was not the drug.

    Measured on 28 December 2026: all 381 drugs the Lab holds come back from PubChem in one
    piece, because the lookup asks for the parent compound and a salt is folded before we see it.
    So this rule only ever fires where we would otherwise have invented something.
    """
    from rdkit import Chem

    from halflife.molecules import structure

    cisplatin = Chem.MolFromSmiles("N.N.Cl[Pt]Cl")
    assert structure.heavy_pieces(cisplatin) == 3
    assert structure.metals_in(cisplatin) == ["Pt"]
    # with nothing to place the pieces against, there is no structure rather than a wrong one
    assert structure.viewer_json("cisplatin", smiles="N.N.Cl[Pt]Cl") is None

    whole = Chem.MolFromSmiles("CC(=O)Nc1ccc(O)cc1")  # paracetamol, one piece, keeps its conformer
    assert structure.heavy_pieces(whole) == 1
    assert structure.metals_in(whole) == []
    assert structure.viewer_json("paracetamol", smiles="CC(=O)Nc1ccc(O)cc1")["coords"] == "RDKit conformer"

    # and the check holds for a file an older run left behind, which is what actually ships
    assert structure.invented_shape({"coords": "RDKit conformer", "bonds": [[1, 2, 1]],
                                     "atoms": [["N", 0, 0, 0], ["Cl", 1, 0, 0], ["Pt", 2, 0, 0]]})
    assert not structure.invented_shape({"coords": "RDKit conformer", "bonds": [[0, 1, 1], [1, 2, 1]],
                                         "atoms": [["N", 0, 0, 0], ["Cl", 1, 0, 0], ["Pt", 2, 0, 0]]})
    # PubChem placed its own pieces, so a 3D record of its own is never second guessed
    assert not structure.invented_shape({"coords": "PubChem 3D", "bonds": [],
                                         "atoms": [["N", 0, 0, 0], ["Cl", 1, 0, 0]]})


def test_the_fragment_rule_is_the_same_rule_in_the_browser_as_in_the_pipeline():
    """Today's molecule comes from python and a looked up one from JavaScript, so both have it.

    Two copies of a rule in two languages is a drift waiting to happen, and the only part that
    can actually drift silently is the set of non-metals, so that is what this compares. It also
    pins the order in lookup.js: the check has to come before the conformer is calculated and
    before largestPiece drops anything, because dropping a ligand is how the ammines vanished.
    """
    from halflife.molecules import structure

    js = (WEB / "js" / "lookup.js").read_text(encoding="utf-8")
    listed = js[js.index("const NON_METALS = new Set(["):]
    listed = listed[listed.index("[") + 1:listed.index("]")]
    assert {name.strip().strip('"') for name in listed.split(",")} == structure.NON_METALS

    body = js[js.index("export async function structureFor"):]
    assert body.index("flatIfInPieces") < body.index("calculate(sdf2d")
    assert "parseMolfile(sdf2d" in body, "the rule has to see the molfile before a piece is dropped"


def test_the_pair_fields_are_an_element_that_can_show_a_whole_name():
    """The Lab's two drug fields wrap and grow instead of scrolling a name out of sight.

    Named for the mechanism, because the outcome is a layout fact and pytest has no layout. What
    was actually measured, in headless Chrome: at 390 px with no zoom, the longest name FDA's
    table holds, "paritaprevir and ritonavir and (ombitasvir and/or dasabuvir)", used to be 498 px
    of text in a 133 px field and is now fully on screen over four lines; at 195 px, which is the
    same phone at 200% zoom, both fields stack and the document has no horizontal scroll. This
    test guards only the parts underneath that: that the field is an element that can wrap, that
    nothing tells it not to, and that everything which sets its value also grows it.
    """
    markup = (WEB / "index.html").read_text(encoding="utf-8")
    assert '<textarea id="lab-a"' in markup and '<textarea id="lab-b"' in markup
    assert '<input id="lab-' not in markup, "an input can only scroll a long name out of sight"

    css = _without_comments((WEB / "css" / "app.css").read_text(encoding="utf-8"))
    field = css[css.index(".pickers textarea {"):]
    field = field[:field.index("}")]
    assert "resize: none" in field and "overflow: hidden" in field
    for never in ("white-space: nowrap", "text-overflow"):
        assert never not in field, f"{never} would put the truncation back"

    picker = (WEB / "js" / "picker.js").read_text(encoding="utf-8")
    assert "export function fitField" in picker
    # every place a value is set has to grow the field: two in the picker, two in the lab
    assert picker.count("fitField(input)") >= 2
    lab = (WEB / "js" / "lab.js").read_text(encoding="utf-8")
    assert lab.count("fitField(byId(id))") >= 2
    # Enter in a textarea makes a newline, and a newline in a drug name is never what was meant
    enter = picker[picker.index('if (e.key === "Enter")'):]
    assert "e.preventDefault();" in enter[:enter.index("pick(items[at])")]


def test_a_heading_that_is_a_sentence_is_not_balanced_like_a_title():
    """Balance a title of a few words, pretty a heading that is a sentence.

    `text-wrap: balance` evens the line widths out, which is right for a two or three word hero
    and wrong for a whole sentence: it turns one into three short lines. app.css sets it on every
    h1, so a heading that is a sentence has to say otherwise. The three in the app are the group
    page's title, the Lab's pair title, which is nine words when FDA hands us a combination, and
    the body claim, which is a sentence by definition.
    """
    css = _without_comments((WEB / "css" / "app.css").read_text(encoding="utf-8")
                            + (WEB / "css" / "lab-story.css").read_text(encoding="utf-8")
                            + (WEB / "css" / "groups.css").read_text(encoding="utf-8"))
    for selector in ("#pair-title", ".pd-mark h2", ".groups h1"):
        block = css[css.index(selector + " {"):]
        block = block[:block.index("}")]
        assert "text-wrap: pretty" in block, f"{selector} is a sentence and is not set to pretty"


def test_a_group_is_reached_by_its_own_name_inside_a_finding_and_by_nothing_else():
    """The standing review step, and the shape of the route matters more than the count of them.

    Browse is not a destination. It is the Lab's own question the other way round: a pair asks
    whether these two collide, a group asks who else is in this one. So the way in is the
    group's name where it already appears, inside the claim, and the way out is a drug name,
    which puts that drug in the Lab. Lab, group, Lab.

    There were three ways in for a few hours and two were wrong the same way: a line under the
    Lab's examples and a line in the Lab's silence, both pointing at an index of all six groups.
    An index is a front door with a blank first screen, which is the orphan problem this project
    has had four times, so the index went and the extra doors with it.

    The route that arrives by itself is still the first one: an odd day's interaction of the day
    is a body pair, a body pair draws a claim, and the claim carries its own group's name.
    """
    drawn = (WEB / "js/lab-pd.js").read_text()
    assert "#groups?e=${encodeURIComponent(item.effect)}" in drawn, (
        "the claim no longer carries its group's name as the way in")
    assert "pd-claim-link" in drawn, "the group name in the claim is not marked as a link"

    assert "#groups" not in (WEB / "index.html").read_text(), (
        "something in the markup offers a way into browse that is not a claim. The only route is "
        "the group's own name inside a finding")

    groups = (WEB / "js/groups.js").read_text()
    assert "indexPage" not in groups, "the index of all six groups is back, which is a front door"
    assert "#lab?a=${encodeURIComponent(drug)}&b=" in groups, (
        "a drug name no longer closes the loop back into the Lab")
    assert 'location.hash = "#lab"' in groups, (
        "an address with no group in it no longer falls back to the Lab, so there is a page that "
        "can be reached and says nothing")

    app = (WEB / "js/app.js").read_text()
    assert '"groups"' in app and "renderGroups" in app, "the route is not wired into the app"



# A greyscale value is not a colour choice: pure white and pure black are lighten and darken, and an
# SVG mask stop is a luminance, not a tone. Those stay out of the tokens file on purpose.
_HEX = re.compile(r"#([0-9A-Fa-f]{3,8})(?![0-9A-Za-z_-])")
_COLOUR_FUNC = re.compile(r"\b(?:rgba?|hsla?)\(([^)]*)\)")


def _tidy(colour: str) -> str:
    """One spelling for one colour, so 'rgba(11, 31, 58, 0.07)' and 'rgba(11,31,58,.07)' match."""
    return re.sub(r"[\s]", "", colour).lower().replace("(.", "(0.").replace(",.", ",0.")

# The two pages that carry a palette of their own, and why. Both are deliberate, neither is tidy.
# Delete an entry by fixing the page, never by widening this list.
_PAGES_WITH_THEIR_OWN_PALETTE = {
    "about.html": "the portfolio page. It predates tokens.css, does not link it, and is a live breach "
                  "of the one rule about colours: 23 literals, 8 of them duplicates of real tokens.",
    "molecule-lab.html": "the unlinked prototype of the earlier molecule style. DESIGN.md says it holds "
                         "the style experiments and is not published, and the route test pins that.",
}


def _without_comments(text: str, css: bool = False) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return text if css else re.sub(r"(?m)//.*$", " ", text)


def _is_grey(value: str) -> bool:
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    if len(value) not in (6, 8):
        return False
    return len({value[0:2].lower(), value[2:4].lower(), value[4:6].lower()}) == 1


def _chromatic_literals(text: str) -> list[str]:
    """Every colour in the text that is an actual hue, so not a grey, a mask or an alpha ramp."""
    found = [m.group(0) for m in _HEX.finditer(text) if not _is_grey(m.group(1))]
    for m in _COLOUR_FUNC.finditer(text):
        numbers = re.findall(r"[\d.]+%?", m.group(1))
        if len(numbers) < 3:
            continue
        try:
            channels = [float(n.rstrip("%")) for n in numbers[:3]]
        except ValueError:
            continue
        if len(set(channels)) > 1:
            found.append(m.group(0))
    return found


def _token_blocks() -> dict[str, dict[str, str]]:
    """Every selector in tokens.css and the custom properties it sets, read line by line."""
    blocks: dict[str, dict[str, str]] = {}
    selector, depth = None, 0
    for raw in (WEB / "css/tokens.css").read_text().splitlines():
        line = re.sub(r"/\*.*?\*/", "", raw).strip()
        if not line:
            continue
        if line.endswith("{"):
            if depth == 0:
                selector = line[:-1].strip()
                blocks.setdefault(selector, {})
            depth += 1
            continue
        if line.startswith("}"):
            depth = max(0, depth - 1)
            if depth == 0:
                selector = None
            continue
        pair = re.match(r"(--[a-z0-9-]+)\s*:\s*(.+?);", line)
        if pair and selector is not None:
            blocks[selector][pair.group(1)] = pair.group(2).strip()
    return blocks


def _theme_tokens():
    blocks = _token_blocks()
    base = blocks.get(":root", {})
    dark = {**base, **blocks.get(':root[data-theme="dark"]', {})}
    light = {**base, **blocks.get(':root[data-theme="light"]', {})}
    return base, dark, light


def test_every_colour_in_the_app_comes_from_the_tokens_file():
    """CLAUDE.md: all colours live in one tokens file, never hardcoded elsewhere.

    It held in the stylesheets and had quietly stopped holding in the JavaScript, where the organ
    scenes were written. Three shapes of breach, all found on 26 December 2026 and all fixed in the
    same commit: a tint with no token at all (the great vessels, twice), a palette entry reading a
    token that does not exist so the fallback was the real value (--heart-blood, and nothing used
    it), and seven fallbacks left behind when their token moved, which are a lie in the source and
    become a different heart the moment a lookup fails.
    """
    base, dark, light = _theme_tokens()

    for sheet in sorted((WEB / "css").glob("*.css")):
        if sheet.name == "tokens.css":
            continue
        loose = _chromatic_literals(_without_comments(sheet.read_text(), css=True))
        assert not loose, f"{sheet.name} sets its own colours: {loose}"

    fallback = re.compile(r'read\(\s*"(--[a-z0-9-]+)"\s*,\s*"(#[0-9A-Fa-f]{3,8})"\s*\)')
    for script in sorted((WEB / "js").rglob("*.js")):
        source = script.read_text()
        for token, value in fallback.findall(source):
            assert token in dark, (
                f"{script.name} reads {token}, which no theme defines, so {value} is not a fallback, "
                f"it is the colour. Give it a token or delete it.")
            assert dark[token].lower() == value.lower(), (
                f"{script.name}: the fallback for {token} is {value} but the token is {dark[token]}. "
                f"A stale fallback is a second source of truth.")
        rest = _chromatic_literals(fallback.sub(" ", _without_comments(source)))
        assert not rest, f"{script.relative_to(WEB)} sets its own colours: {rest}"

    carrying = {page.name for page in WEB.glob("*.html")
                if _chromatic_literals(_without_comments(page.read_text()))}
    assert carrying == set(_PAGES_WITH_THEIR_OWN_PALETTE), (
        f"the pages carrying their own palette changed: {sorted(carrying)}. Every one needs a written "
        f"reason in _PAGES_WITH_THEIR_OWN_PALETTE, and the honest fix is to remove it from that list.")


def test_the_token_table_in_the_design_spec_is_what_the_app_actually_uses():
    """DESIGN.md is the source of truth for the front end, so it has to be true.

    Every colour the spec names for a theme must exist in that theme's block, every atom row must
    match its named token exactly, and the four numbers the spec fixes must be the tokens.
    """
    spec = (config.ROOT / "docs/DESIGN.md").read_text()
    base, dark, light = _theme_tokens()

    def values(block):
        """Every colour any token in the block mentions. A shadow is '0 10px 30px rgba(...)', so the
        colour has to be pulled out of the declaration rather than compared to the whole of it."""
        found = set()
        for declaration in block.values():
            found.update(_tidy(m.group(0)) for m in _HEX.finditer(declaration))
            found.update(_tidy(m.group(0)) for m in _COLOUR_FUNC.finditer(declaration))
        return found

    dark_values, light_values, base_values = values(dark), values(light), values(base)

    # every colour the spec names anywhere has to be a colour the app actually holds
    everywhere = base_values | dark_values | light_values
    orphans = sorted({_tidy(c) for c in _chromatic_literals(spec)} - everywhere)
    assert not orphans, f"DESIGN.md names colours the app does not have: {orphans}"

    # and each one has to be in the theme the spec puts it in, not merely somewhere
    rows = re.findall(r"^\|\s*([^|]+?)\s*\|\s*`?([^|]*?)`?\s*\|\s*`?([^|]*?)`?\s*\|\s*$",
                      spec, re.M)
    seen = set()
    for name, dark_cell, light_cell in rows:
        label = name.strip()
        if label.lower() in {"token", "atom", "lane"} or set(label) <= {"-"}:
            continue
        for cell, pool, where in ((dark_cell, dark_values, "dark"),
                                  (light_cell, light_values, "light")):
            for colour in _chromatic_literals(cell):
                assert _tidy(colour) in pool | base_values, (
                    f"DESIGN.md row {label!r} names {colour} for {where}, and no {where} token has "
                    f"it. The spec is the source of truth, so one of the two is wrong.")
                seen.add(label)
    # the rows that must still be parsed, so a change to the table's shape cannot quietly empty this
    for required in ("page background", "secondary text", "interaction card", "interaction number"):
        assert any(row.startswith(required) for row in seen), (
            f"the spec row {required!r} was not checked, so the table parser has drifted")

    atoms = re.findall(r"^\|[^|]+\|[^|]*`(#[0-9A-Fa-f]{6})`[^|]*\|[^|]*`(#[0-9A-Fa-f]{6})`[^|]*\|"
                       r"\s*`(--atom-[a-z]+)`\s*\|", spec, re.M)
    assert len(atoms) == 6, f"the atom table has {len(atoms)} rows, expected 6"
    for dark_hex, light_hex, token in atoms:
        assert dark[token].lower() == dark_hex.lower(), f"{token} dark: spec {dark_hex}, app {dark[token]}"
        assert light[token].lower() == light_hex.lower(), f"{token} light: spec {light_hex}, app {light[token]}"

    for phrase, token in (("cards 20 px", "--radius-card"),
                          ("interaction card 22 px", "--radius-interaction"),
                          ("at least 44 px", "--touch"),
                          ("about 470 px tall", "--hero-height")):
        number = re.search(r"(\d+)", phrase).group(1)
        assert phrase in spec, f"DESIGN.md no longer says {phrase!r}, so this check is stale"
        assert base[token] == f"{number}px", f"{token} is {base[token]}, the spec says {phrase}"


def _prose_lines(path):
    """Prose only: markdown, comments and docstrings. Code is not prose and spells things its own way."""
    text = path.read_text(errors="ignore")
    lines = text.splitlines()
    if path.suffix == ".md":
        yield from enumerate(lines, 1)
        return
    if path.suffix == ".py":
        in_doc = False
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            quotes = stripped.count('"""') + stripped.count("'''")
            if in_doc:
                yield i, line
                if quotes % 2:
                    in_doc = False
                continue
            if quotes % 2:
                in_doc = True
                yield i, line
                continue
            if quotes >= 2 and (stripped.startswith('"""') or stripped.startswith("'''")):
                yield i, line
                continue
            if "#" in line:
                yield i, line[line.index("#"):]
        return
    in_block = False
    for i, line in enumerate(lines, 1):
        if in_block:
            yield i, line
            if "*/" in line:
                in_block = False
            continue
        if "/*" in line:
            tail = line[line.index("/*"):]
            yield i, tail
            if "*/" not in tail:
                in_block = True
            continue
        if "//" in line:
            yield i, line[line.index("//"):]


def _prose_files():
    skip = {".git", ".venv", "node_modules", "site", "outputs", "__pycache__", ".playwright-mcp",
            "web/vendor", "web/lab-structures", "web/structures", "notes", ".pytest_cache"}

    def wanted(path):
        rel = path.relative_to(config.ROOT).as_posix()
        return not any(rel == d or rel.startswith(d + "/") for d in skip)

    for pattern in ("*.md", "*.py", "*.js", "*.mjs", "*.css"):
        for path in config.ROOT.rglob(pattern):
            if path.is_file() and wanted(path):
                yield path


def test_no_dash_is_ever_used_as_punctuation():
    """CLAUDE.md: no dashes as punctuation in comments, docs or UI text.

    An em or en dash is unambiguous, so that is what this pins. A spaced hyphen is not testable:
    every subtraction in the JavaScript looks exactly like one.
    """
    offenders = []
    for path in _prose_files():
        for number, text in _prose_lines(path):
            if re.search(r"[\u2014\u2013]", text):
                offenders.append(f"{path.relative_to(config.ROOT)}:{number}: {text.strip()[:90]}")
    for page in config.ROOT.glob("web/*.html"):
        for number, line in enumerate(page.read_text().splitlines(), 1):
            if re.search(r"[\u2014\u2013]", line):
                offenders.append(f"{page.relative_to(config.ROOT)}:{number}: {line.strip()[:90]}")
    assert not offenders, "dashes used as punctuation:\n  " + "\n  ".join(offenders[:20])


# American spellings this project does not use, and the British form it does. Skill and library names
# are proper nouns and keep their own spelling.
_AMERICAN = {
    r"\bbehavior(s|al)?\b": "behaviour", r"\bcolor(s|ed|ing)?\b": "colour",
    r"\bcenter(s|ed|ing)?\b": "centre", r"\bgray(s|ed|ing)?\b": "grey",
    r"\banalyze(s|d)?\b": "analyse", r"\bnormalize(s|d)?\b": "normalise",
    r"\bsummarize(s|d)?\b": "summarise", r"\brecognize(s|d)?\b": "recognise",
    r"\bdefense\b": "defence", r"\bfulfill(s|ed|ing)?\b": "fulfil",
    r"\bmodeling\b": "modelling", r"\blabeled\b": "labelled", r"\bcanceled\b": "cancelled",
    r"\bfavorite\b": "favourite", r"\bflavor(s)?\b": "flavour",
}
_PROPER_NOUNS = ("pkpd-modeling", "color-mix", "colorScheme", "color-scheme", "backgroundColor",
                 "stop-color", "getPropertyValue", "text-align", "align-items", "justify-content",
                 # three.js spells its own colour class with a capital, so comments naming it do too
                 "THREE.Color", "Color.lerp", "SRGBColorSpace", "ColorSpace")


def test_the_prose_is_written_in_british_english():
    """CLAUDE.md: British spelling in prose. Code keeps its own spelling, CSS is code."""
    offenders = []
    for path in _prose_files():
        for number, text in _prose_lines(path):
            cleaned = text
            for noun in _PROPER_NOUNS:
                cleaned = cleaned.replace(noun, " ")
            # a CSS declaration inside a docstring is code that happens to live in prose
            if re.search(r"[a-z-]+\s*:\s*[^;]+;", cleaned) and "{" in cleaned or "};" in cleaned:
                continue
            for pattern, british in _AMERICAN.items():
                hit = re.search(pattern, cleaned, re.I)
                if hit:
                    offenders.append(f"{path.relative_to(config.ROOT)}:{number}: "
                                     f"{hit.group(0)!r} should be {british!r}")
    assert not offenders, "American spelling in prose:\n  " + "\n  ".join(offenders[:20])


def test_a_gtopdb_key_can_never_reach_a_url():
    """The owner's condition for using the Guide to Pharmacology, 24 December 2026, verbatim:
    pass it in the GTP-API-Key header, never as a URL query parameter, and write a test that fails
    if the key can appear in a URL anywhere in the code.

    Written on 24 December 2026, when the adapter did not exist, so it guarded an empty room. That
    was the point: the rule arrived before the code did. **The adapter landed on 29 December and
    the room is no longer empty**, so the second half below drives the real request and reads what
    it sent, because a source scan cannot see a key a library puts in a URL for us.

    Reaches: every tracked .py file, and the request `gtopdb_get` really builds. Does not reach: a
    key a library writes into a URL of its own, and whether their service would accept it in one.
    """
    key_names = re.compile(r"\bGTP[_-]?API[_-]?KEY\b|\bGTOPDB[_A-Z]*KEY\b", re.I)
    url_shape = re.compile(r"https?://|params\s*=|urlencode|\?[a-z_]+=", re.I)
    offenders = []
    for path in sorted(config.ROOT.rglob("*.py")):
        rel = path.relative_to(config.ROOT).as_posix()
        if rel.startswith((".venv/", "site/")) or rel == "tests/test_halflife.py":
            continue
        for number, line in enumerate(path.read_text(errors="ignore").splitlines(), 1):
            code = line.split("#", 1)[0]
            if key_names.search(code) and url_shape.search(code):
                offenders.append(f"{rel}:{number}: {line.strip()[:100]}")
            if re.search(r"guidetopharmacology[^\s\"']*\?[^\s\"']*key", code, re.I):
                offenders.append(f"{rel}:{number}: a key in a Guide to Pharmacology URL")
    assert not offenders, ("the Guide to Pharmacology key can reach a URL:\n  "
                           + "\n  ".join(offenders))

    # and the request the shipped adapter really builds. A scan reads what the code says; this
    # reads what it sends, which is the thing the rule is actually about
    sent = {}

    class FakeAnswer:
        def __enter__(self):
            return io.BytesIO(b"[]")

        def __exit__(self, *_):
            return False

    def fake_open(request, timeout=0):
        sent["url"] = request.full_url
        sent["headers"] = {k.lower(): v for k, v in request.header_items()}
        return FakeAnswer()

    spec = importlib.util.spec_from_file_location(
        "update_pd_targets", config.ROOT / "scripts" / "update_pd_targets.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    secret = "not-a-real-key-0123456789"
    with mock.patch.object(module.urllib.request, "urlopen", fake_open), \
         mock.patch.object(module.config, "GTOPDB_API_KEY", secret), \
         mock.patch.object(module.time, "sleep", lambda _: None):
        module.gtopdb_get("/targets/215/interactions?species=Human")
    assert secret not in sent["url"], f"the key reached the URL: {sent['url']}"
    assert sent["headers"].get("gtp-api-key") == secret, (
        f"the key is not in the GTP-API-Key header, only {sorted(sent['headers'])}")

    claude = (config.ROOT / "CLAUDE.md").read_text()
    assert "GTP-API-Key" in claude and "never a URL" in claude, (
        "the rule this test exists for is no longer written down in CLAUDE.md")


def test_every_screen_says_what_the_app_is_for():
    """CLAUDE.md: keep the sentence everywhere, and make it more prominent on PD findings."""
    html = (WEB / "index.html").read_text()
    sentence = "For curiosity and learning, not for clinical decisions"
    views = [(m.group(1), m.start()) for m in re.finditer(r'<main id="(view-[a-z]+)"', html)]
    assert len(views) == 4, f"expected four screens, found {[v[0] for v in views]}"
    bounds = [s for _, s in views] + [len(html)]
    for (name, _), start, end in zip(views, bounds, bounds[1:]):
        segment = html[start:end]
        assert sentence in segment, f"{name} does not say what the app is for"
        if name == "view-lab":
            assert "disclaimer-loud" in segment, "the body finding's disclaimer is not the loud one"
        if name == "view-groups":
            # the one screen where the sentence comes first, and the reason is the reading order:
            # a list of drug names under a heading about the heart reads as a warning list from
            # the first glance, so the line that says it is not one has to arrive before the names
            assert "disclaimer-loud" in segment, "the group screen's disclaimer is not the loud one"
            assert segment.index(sentence) < segment.index("<h1"), (
                "the curiosity line is no longer the first thing on the group screen. Everywhere "
                "else it follows an answer; here it has to precede the list")


def test_the_today_screen_is_in_the_order_the_spec_puts_it_in():
    """DESIGN.md's numbered layout list is the order, and the DOM has to be in it.

    The list said facts, cards, interaction. The app said reason, interaction, cards, facts, and had
    for weeks: the interaction box moved up deliberately and the spec was never told, and the facts
    moved down on 26 December 2026 and the spec was never told that either. Both were correct
    changes and both left the source of truth describing a screen that does not exist. Each item in
    the list now names its element, so the two cannot part company quietly again.
    """
    spec = (config.ROOT / "docs/DESIGN.md").read_text()
    layout = spec[spec.index("## Layout, top to bottom"):spec.index("## Tokens")]
    wanted = re.findall(r"^\d+\.\s+\*\*[^*]+\*\*\s*\(`([a-z-]+)`\)", layout, re.M)
    assert len(wanted) >= 5, f"the spec's layout list no longer names its elements: {wanted}"

    html = (config.ROOT / "web/index.html").read_text()
    today = html[html.index('<main id="view-today"'):html.index('<main id="view-molecule"')]
    actual = re.findall(r'id="([a-z0-9-]+)"', today)

    positions = {}
    for element in wanted:
        assert element in actual, f"DESIGN.md's layout names {element!r}, which is not on the Today screen"
        positions[element] = actual.index(element)
    in_dom = sorted(wanted, key=positions.get)
    assert in_dom == wanted, (
        f"the spec puts the Today screen in this order:\n  {wanted}\nthe DOM has:\n  {in_dom}\n"
        f"One of the two is wrong, and DESIGN.md is the source of truth.")


def test_dark_is_the_default_even_when_the_phone_is_not():
    """DESIGN.md: dark is the default even when the phone itself is in light mode, and the choice is
    remembered on the device. So nothing in the app may ask the phone what it prefers."""
    following = []
    for path in list((WEB / "css").glob("*.css")) + list((WEB / "js").rglob("*.js")) \
            + list(WEB.glob("*.html")):
        if "prefers-color-scheme" in path.read_text():
            following.append(path.relative_to(config.ROOT).as_posix())
    assert not following, f"these follow the phone's own theme, and the spec says not to: {following}"

    app = (WEB / "js/app.js").read_text()
    assert re.search(r'dataset\.theme\s*===\s*"light"\s*\?\s*"light"\s*:\s*"dark"', app), (
        "the theme fallback is no longer dark, so an unset theme could come out light")
    assert "localStorage.setItem(THEME_KEY" in app, "the choice is no longer remembered on the device"


def test_the_app_uses_only_the_two_typefaces_the_spec_names():
    """DESIGN.md: Space Grotesk for display, Inter for everything else. Both through a token."""
    spec = (config.ROOT / "docs/DESIGN.md").read_text()
    assert "**Space Grotesk**" in spec and "**Inter**" in spec, "the spec no longer names the two faces"
    base, _, _ = _theme_tokens()
    assert "Space Grotesk" in base["--font-display"], base["--font-display"]
    assert "Inter" in base["--font-body"], base["--font-body"]

    for sheet in sorted((WEB / "css").glob("*.css")):
        for declaration in re.findall(r"font-family:\s*([^;]+);", sheet.read_text()):
            if sheet.name == "tokens.css" and "Space Grotesk" in declaration or "Inter" in declaration:
                continue  # the @font-face rules and the two tokens themselves
            assert declaration.strip().startswith("var(--font-"), (
                f"{sheet.name} sets a typeface of its own: {declaration.strip()}")


def test_the_home_screen_has_no_charts():
    """DESIGN.md: no charts on the home screen, they live behind 'Open in the lab'."""
    html = (WEB / "index.html").read_text()
    today = html[html.index('<main id="view-today"'):html.index('<main id="view-molecule"')]
    # an icon is an SVG too, so this looks for a chart rather than for a drawing
    charts = [mark for mark in ('class="chart', 'id="chart-', "chart-legend", "chart-readout")
              if mark in today]
    assert not charts, (
        f"a chart reached the home screen, which the spec puts behind Open in the lab: {charts}")
    lab = html[html.index('<main id="view-lab"'):]
    assert 'class="chart' in lab, "the charts have left the Lab, so this check is pinning nothing"


def test_the_molecule_can_be_paused_and_never_oversamples():
    """DESIGN.md: a visible pause control (WCAG 2.2.2), and the pixel ratio capped at 2."""
    html = (WEB / "index.html").read_text()
    assert html.count('class="pause"') == 2, "both molecule stages need their own pause control"

    uncapped = []
    for script in list((WEB / "js").rglob("*.js")) + list(WEB.glob("*.html")):
        for number, line in enumerate(script.read_text().splitlines(), 1):
            if "devicePixelRatio" in line and "Math.min" not in line:
                uncapped.append(f"{script.relative_to(config.ROOT)}:{number}")
    assert not uncapped, f"a renderer reads the device pixel ratio without capping it: {uncapped}"


def test_every_news_card_links_to_its_source():
    """CLAUDE.md: every news card links to its source. The whole card is the link."""
    html = (WEB / "index.html").read_text()
    template = re.search(r'<template id="card-template">(.*?)</template>', html, re.S)
    assert template, "the card template is gone"
    assert re.search(r'<a class="card"[^>]*target="_blank"[^>]*rel="noopener"', template.group(1)), (
        "the card is no longer a link to its source")


def test_the_generated_target_docs_have_not_drifted_from_the_table():
    """CLAUDE.md says PD_TARGETS.md is generated 'so it can never drift'. That was true of the
    generator and not of the repo: nothing regenerated it, so an edit to data/target_effects.csv
    without a rerun left the page a confident description of a table that had moved. The page is
    the one part of the pharmacodynamic reasoning a pharmacist is asked to check, so it being
    stale is worse than it being absent. Everything but the generated-on date must match.
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_pd_docs",
                                                  config.ROOT / "scripts/build_pd_docs.py")
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)

    committed = (config.ROOT / "docs/PD_TARGETS.md").read_text()
    with tempfile.TemporaryDirectory() as folder:
        # the generator prints its path relative to ROOT when it finishes, so ROOT moves with it
        builder.ROOT = Path(folder)
        builder.OUT = Path(folder) / "PD_TARGETS.md"
        builder.main()
        fresh = builder.OUT.read_text()

    undated = lambda text: re.sub(r"on \d{4}-\d{2}-\d{2}\. Do not edit by hand\.",
                                  "on <date>. Do not edit by hand.", text)
    if undated(committed) != undated(fresh):
        committed_lines, fresh_lines = undated(committed).splitlines(), undated(fresh).splitlines()
        diff = list(difflib.unified_diff(committed_lines, fresh_lines,
                                         "docs/PD_TARGETS.md", "freshly generated", lineterm=""))
        raise AssertionError("docs/PD_TARGETS.md is not what the tables generate. Run "
                             "`python scripts/build_pd_docs.py`.\n" + "\n".join(diff[:40]))


def test_the_home_screen_install_has_an_icon_a_name_and_its_own_window():
    """The card tells him to add it to his home screen, so that has to be worth doing.

    Before 27 December 2026 the only thing right about it was the name. `rel="icon"` was `data:,`
    and there was no apple-touch-icon, so iOS generated a screenshot of the page as the icon and
    Android a letter badge. There was no manifest, so both launched a browser tab with the address
    bar still on screen, which feels like a bookmark and not an app. Each assert here is one of
    those three failures, and the sizes are checked against the file rather than the declaration
    because a manifest that promises a 512 and ships a 48 is the same bug with better manners.
    """
    from PIL import Image

    manifest = json.loads((WEB / "manifest.webmanifest").read_text())
    assert manifest["name"] == "Halflife"
    assert manifest["display"] == "standalone", "launched from the home screen it must not be a browser tab"
    for key in ("start_url", "scope"):
        assert manifest[key].startswith("./"), (
            f"{key} is {manifest[key]!r}. The site is served from a subpath on GitHub Pages, so an "
            f"absolute one would send him to the wrong place.")

    declared = {icon["src"]: icon for icon in manifest["icons"]}
    assert any(i.get("purpose") == "maskable" for i in declared.values()), (
        "Android crops the icon to its own shape, and without a maskable one it crops the mark")
    for src, icon in declared.items():
        path = WEB / src
        assert path.exists(), f"the manifest promises {src} and it is not there"
        want = int(icon["sizes"].split("x")[0])
        assert Image.open(path).size == (want, want), f"{src} is not the {want}px it claims to be"

    page = (WEB / "index.html").read_text()
    assert 'rel="manifest"' in page, "nothing links the manifest, so nothing reads it"
    assert 'data:,' not in page, "the empty favicon is back"
    apple = WEB / "assets/icons/apple-touch-icon.png"
    assert f'rel="apple-touch-icon" href="assets/icons/{apple.name}"' in page, (
        "iOS reads this link and not the manifest's icons, so without it the icon is a screenshot")
    assert Image.open(apple).size == (180, 180)
    # iOS composites a transparent touch icon onto black, which would lose the navy and any dark ink
    alpha = Image.open(apple).convert("RGBA").getchannel("A")
    assert alpha.getextrema() == (255, 255), "the apple touch icon has transparency and iOS fills it with black"
    for meta in ('name="apple-mobile-web-app-capable" content="yes"',
                 'name="apple-mobile-web-app-title" content="Halflife"'):
        assert meta in page, f"missing <meta {meta}>, so the name or the window is wrong on iPhone"


def test_the_manifest_colours_are_the_tokens_rather_than_a_second_opinion():
    """A manifest cannot read CSS, so it is the one place a colour is copied out of the tokens file.

    That copy is exactly the shape of bug CLAUDE.md warns about: it agrees today and is wrong the
    day somebody edits --page for a reason of its own. Nothing would look broken, the phone would
    just paint last month's navy behind the app. So the copy is pinned here instead of trusted.
    The running app never relies on it, `paintStatusBar` reads the live token.
    """
    _, dark, _ = _theme_tokens()
    manifest = json.loads((WEB / "manifest.webmanifest").read_text())
    for key in ("theme_color", "background_color"):
        assert manifest[key].lower() == dark["--page"].lower(), (
            f"the manifest's {key} is {manifest[key]} and --page is {dark['--page']}")

    app = (WEB / "js/app.js").read_text()
    assert 'getPropertyValue("--page")' in app, (
        "paintStatusBar stopped reading the token, so the status bar is now a hardcoded guess")


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_every_answer_shape_is_reachable_without_typing_a_pair():
    """Reachability, asked of the answer shapes rather than of a route, and it caught one.

    A browser crawl on 27 December 2026 started at the root, clicked only what was actually on
    screen and went three taps deep. It reached fifteen routes, and every Lab pair among them came
    from exactly two places: the interaction of the day, and the three example pairs the Lab offers
    under a finding. Nothing else on any screen links to a pair.

    The interaction of the day changes daily and alternates kinetic with body, so it cannot be
    relied on for any particular shape. That leaves the three examples as the only pair links that
    are there every morning, which makes them the whole guaranteed surface, and all three of them
    were kinetic findings. So the three silences, which are the answer for most pairs a pharmacist
    would actually try, could not be reached by following links at all. You had to already know to
    type a pair that produces one.

    This is the fifth reachability failure and the first found by a crawl rather than by accident.
    The shapes are classified by the Lab's own code through tests/reach_check.mjs, not by a copy of
    its rules here, because a copy would agree with the screen only until someone edited one of them.
    """
    import pandas as pd
    from halflife.interactions import pd as pd_side

    source = (WEB / "js/lab-story-model.js").read_text()
    found = re.search(r"const EXAMPLES = (\[.*?\]);", source, re.S)
    assert found, "lab-story-model.js no longer declares EXAMPLES, so this test is measuring nothing"
    examples = [[d.strip().strip('"') for d in pair.split(",")]
                for pair in re.findall(r'\[([^\[\]]+)\]', found.group(1))]
    assert examples, "no example pairs parsed out of lab-story-model.js"

    site = _build_site_module()
    rows = pd.read_csv(config.CYP_TABLE)[["drug", "enzyme", "role"]].to_dict(orient="records")
    transporters = pd.read_csv(config.TRANSPORTER_TABLE, keep_default_na=False)[
        ["drug", "transporter", "role", "note"]].to_dict(orient="records")
    payload = {"pairs": examples, "rows": rows, "transporters": transporters, "model": site.model_json()}
    run = subprocess.run(["node", str(config.ROOT / "tests/reach_check.mjs")],
                         input=json.dumps(payload), capture_output=True, text=True, check=True)
    shapes = {entry["shape"] for entry in json.loads(run.stdout)["shapes"]}
    # a body finding rides along on whichever examples have one, and is checked the same way
    if any(pd_side.findings(a, b) for a, b in examples):
        shapes.add("body")

    wanted = {"pk", "body", "apart", "same-role", "weak"}
    missing = sorted(wanted - shapes)
    assert not missing, (
        f"the Lab's example pairs reach {sorted(shapes)} and never {missing}. Those are answers the "
        f"app goes to some trouble to word well, and following links from the morning push there is "
        f"no way to see one. Add an example pair that lands on each, or accept that the only route "
        f"to it is knowing what to type.")


def test_the_body_side_never_puts_a_number_on_the_finding_itself():
    """CLAUDE.md: the body side is never quantified. The edge of that rule is what matters.

    Read as an absolute it was already broken on 27 December 2026, because the D2 row's `claim`
    says "about 65 to 70% occupancy ... up to about 80% before extrapyramidal symptoms" and
    lab-pd.js prints it. That is not the bug the rule is about. The distinction the hierarchy in
    CLAUDE.md now draws, and the one this test holds, is:

      * `says` is the claim itself, the sentence printed as the finding. **No quantity, ever.**
      * `claim` is the evidence behind it, printed in the provenance layer. A quantity is allowed
        there, because describing what a study measured is not quantifying the interaction, but
        only with a source and a link beside it.

    A number that escapes from the second into the first is a body finding wearing a kinetic one's
    clothes, and nothing else in the app would notice.
    """
    import pandas as pd

    # a quantity, not any digit: D2, beta-1, 5-HT2a and CYP3A4 are names and must stay legal
    quantity = re.compile(r"(?<![A-Za-z0-9-])\d+(?:\.\d+)?\s*(?:%|percent|fold|times|mg|ng|hours?)"
                          r"|(?<![A-Za-z0-9-])\d+(?:\.\d+)?\s*(?:to|-|–)\s*\d+(?:\.\d+)?\s*%"
                          r"|(?<![A-Za-z0-9-])\d+\.\d+(?![A-Za-z0-9-])")
    effects = pd.read_csv(config.ROOT / "data/target_effects.csv", keep_default_na=False)

    for row in effects.itertuples():
        found = quantity.findall(str(row.says))
        assert not found, (
            f"the {row.target} row's `says` carries a quantity {found}. That sentence is printed as "
            f"the finding, and a number there says the body side measured something. Move it to "
            f"`claim`, which is the provenance layer and may carry one.")
        if quantity.search(str(row.claim)):
            assert str(row.source).strip() and str(row.source_url).strip(), (
                f"the {row.target} row's `claim` carries a number and has no source. A number "
                f"describing evidence is only allowed while the evidence is named.")

    # and the rule the whole PD side rests on: nothing it generates offers a number of its own.
    # by field name, not by searching the text, because "administration" contains "ratio" and a
    # substring search over quoted label sentences finds it and calls that a regression
    from halflife.interactions import pd as pd_side

    def numeric_fields(node, trail=""):
        if isinstance(node, dict):
            for key, value in node.items():
                here = f"{trail}.{key}"
                if re.search(r"ratio|fold|percent|occupancy|dose", key, re.I):
                    yield here
                yield from numeric_fields(value, here)
        elif isinstance(node, list):
            for item in node:
                yield from numeric_fields(item, trail + "[]")

    grew = sorted(set(numeric_fields(pd_side.table_json())))
    assert not grew, f"the body side grew a quantitative field: {grew}"


def test_the_clearance_bound_is_one_sentence_on_screen_and_the_rest_is_folded():
    """Layering, not cutting. The bound stays visible, the long version goes one tap away.

    On 27 December 2026 a clearance answer ended in four paragraphs of boundary printed one after
    another at the weight of the finding they followed, which was the worst thing on the Lab. They
    are all still there, word for word, behind the body side's own disclosure control. What changed
    is rank: one sentence is always on screen, and it is the one that tells him how to read a
    silence.

    The failure this guards is the easy one: somebody folds the lead sentence away too, and the app
    quietly stops saying where it stops. Or somebody unfolds the four again and we are back.
    """
    page = (WEB / "index.html").read_text()
    section = page[page.index('id="no-story"'):page.index('id="story-facts"')]

    lead = re.search(r'<p class="note nm-bound-lead" id="nm-bound-lead">', section)
    assert lead, "the always-visible bound sentence is gone from the never-meet section"
    fold = re.search(r'<details[^>]*id="nm-more"[^>]*>(.*?)</details>', section, re.S)
    assert fold, "the boundary detail is no longer behind a disclosure"
    assert lead.start() < fold.start(), "the bound must be read before the fold that expands it"

    for wanted in ("nm-boundary", "nm-weak", "nm-hint", "nm-examples"):
        assert wanted in fold.group(1), f"{wanted} escaped the fold and is at body rank again"
    # one control, not a second pattern: it reuses the body side's disclosure class
    assert "pd-basis" in fold.group(0), (
        "the fold stopped using the pd-basis control, which is how a second accordion style starts")

    model = (WEB / "js/lab-story-model.js").read_text()
    sentence = re.search(r'export const CLEARANCE_BOUNDARY = (.*?);\n', model, re.S).group(1)
    assert "US market" in sentence, "the bound no longer says the clearance sources stop at the US"
    assert "clinical examples" in sentence, "the bound no longer says the table is examples"
    assert not re.search(r"\d", sentence), (
        "the bound grew a number. The counts move with every FDA rebuild, which is why they live in "
        "boundaryLine and are built from the table rather than typed into this sentence.")


def test_the_app_mark_survives_being_rasterised_and_keeps_its_safe_zone():
    """The emblem is a hole in the cross, and a hole is the thing a rasteriser quietly drops.

    ImageMagick is what built the icons until 27 December 2026. Its svg delegate here is
    rsvg-convert, which is not installed, so it falls back to its own MSVG renderer, and that
    renderer ignores <mask> without a word. Every icon came out a solid cross with no bowl in it,
    at every size, and nothing failed: the files existed, they were the right sizes, and the
    manifest was happy. So the check is not "did a png appear", it is "is the emblem still a hole",
    which is the only question the silent failure answers differently.

    Flood fill from the border, then look for page colour the fill could not reach. A solid cross
    has none. A cross with the bowl knocked out of it has exactly the bowl.
    """
    from PIL import Image, ImageDraw

    mark = (WEB / "assets/icons/WHICH-MARK.txt").read_text().split("\n")[0].strip()
    assert (WEB / f"assets/mark/{mark}.svg").exists(), (
        f"the icons say they are the {mark} mark and that drawing is not in the repo")
    _, dark, _ = _theme_tokens()
    page = tuple(int(dark["--page"].lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))

    for name in ("icon-512.png", "icon-192.png", "apple-touch-icon.png"):
        image = Image.open(WEB / f"assets/icons/{name}").convert("RGB")
        side = image.size[0]
        # anything that is not the page colour is painted mark
        tally = dict((colour, count) for count, colour in image.getcolors(side * side))
        painted = sum(count for colour, count in tally.items() if colour != page)
        assert painted, f"{name} is blank"
        reachable = image.copy()
        ImageDraw.floodfill(reachable, (0, 0), (255, 0, 255), thresh=20)
        trapped = dict((colour, count)
                       for count, colour in reachable.getcolors(side * side)).get(page, 0)
        assert trapped > side * side * 0.02, (
            f"{name} has {trapped} px of page colour the mark encloses, which is too few for the "
            f"emblem to be in it. The mask was dropped and this is a solid shape.")

    # Android crops a maskable icon to a shape of its choosing and only promises the middle 80%
    maskable = Image.open(WEB / "assets/icons/icon-maskable-512.png").convert("RGB")
    side = maskable.size[0]
    columns = [x for x in range(side)
               if any(maskable.getpixel((x, y)) != page for y in range(side))]
    rows = [y for y in range(side)
            if any(maskable.getpixel((x, y)) != page for x in range(side))]
    for axis, found in (("columns", columns), ("rows", rows)):
        assert found, f"the maskable icon is blank along its {axis}"
        low, high = found[0] / side, found[-1] / side
        assert low >= 0.10 and high <= 0.90, (
            f"the maskable icon paints {axis} {low:.1%} to {high:.1%}, outside the middle 80% "
            f"Android promises to keep, so a round crop would cut the mark")


def test_a_jewel_fill_carries_the_text_colour_its_own_contrast_allows():
    """DESIGN.md: dark ink `#070D22` on a jewel fill, with cobalt the one stated exception.

    Found 27 December 2026 as a contrast failure and it turned out to be a naming failure.
    `--tag-text-on-cobalt` exists because dark ink on cobalt is about 2.6:1, so that one tag needs
    white. The Lab's kind badge was reading it on the plum, where white is 3.86:1 and the dark ink
    it was overriding is 4.99:1. The token means "the text the cobalt tag needs" and was being
    used to decide "the text a tag needs", which is the proxy bug CLAUDE.md names, and the fix is
    not a new plum: it is to stop asking that token a question it is not the answer to.

    Does not cover a colour a block inherits rather than states, which is most of the tag rules in
    app.css, nor about.html, which carries its own palette. Those are read by eye and by the
    accessibility pass.
    """
    base, _, _ = _theme_tokens()

    def luminance(value):
        value = value.lstrip("#")
        channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    def contrast(one, other):
        a, b = sorted((luminance(one), luminance(other)))
        return (b + 0.05) / (a + 0.05)

    block = re.compile(r"\{([^{}]*)\}")
    fill = re.compile(r"background(?:-color)?:\s*var\((--jewel-[a-z]+)\)")
    ink = re.compile(r"(?<!-)color:\s*var\((--tag-text[a-z-]*)\)")
    checked = 0
    for sheet in sorted((WEB / "css").glob("*.css")):
        for body in block.findall(_without_comments(sheet.read_text(), css=True)):
            jewel, text = fill.search(body), ink.search(body)
            if not (jewel and text):
                continue
            jewel, text = jewel.group(1), text.group(1)
            checked += 1
            assert (text == "--tag-text-on-cobalt") == (jewel == "--jewel-cobalt"), (
                f"{sheet.name} puts {text} on {jewel}. That token is named for the one jewel dark "
                f"ink cannot sit on, so reading it anywhere else is borrowing an answer.")
            ratio = contrast(base[text], base[jewel])
            assert ratio >= 4.5, (
                f"{sheet.name}: {text} on {jewel} is {ratio:.2f}:1, under the 4.5 text needs")
    # one case, not two, since 27 December 2026. The Lab's kind badge was the second and it is
    # gone: it read "A different kind of interaction" over a body finding, which describes how
    # this app is built rather than what it found. The guard stays so a stale regexp cannot turn
    # this into a test of nothing, and the one case left is the topic tag on Today.
    assert checked >= 1, "nothing matched, so this test stopped looking at anything"


def test_the_public_page_never_claims_more_than_the_project_has():
    """about.html is the only page a stranger sees, and it had drifted into three untruths.

    Two numbers and a feature. "203 automatic tests passing" when there were 391, "170 CYP roles"
    when the table holds 285, and step four still offered "sliders to play with", which came off
    the front of the Lab on 6 November 2026. A heading reading "This morning's brief" sat over its
    own subtitle naming a run from October, which is the same rot without a number in it.

    A count on a static page is a claim with a date on it, so they are floors now. A floor stays
    true while the project grows and this only fails if the page starts overstating, which is the
    failure that actually matters. It does not fire on every commit that adds a test, which is
    what would have got it deleted.
    """
    import csv
    page = (WEB / "about.html").read_text()
    claims = {label: floor for floor, label
              in re.findall(r"<b>(\d+)\+</b><span>([^<]+)</span>", page)}
    assert claims, "the stats lost their floors, so they are exact numbers again and will drift"

    real = {
        "CYP roles from the FDA table": len(list(csv.DictReader(
            (config.ROOT / "data/cyp_reference.csv").open()))),
        # the written tests. pytest reports more, because sixteen of them are parametrised, so
        # this is already a floor under a floor and that is the safe direction
        "automatic tests passing": sum(
            len(re.findall(r"^def test_", path.read_text(), re.M))
            for path in sorted((config.ROOT / "tests").glob("*.py"))),
    }
    for label, floor in claims.items():
        assert label in real, f"about.html claims {label!r} and nothing here knows how to count it"
        assert int(floor) <= real[label], (
            f"about.html says {floor}+ {label} and there are {real[label]}. The page overstates.")

    # the Lab's front has had no sliders since 6 November 2026
    # the boundary, which is the one thing a stranger has to read before they read a finding
    assert "It is bounded, and it says so on every screen." in page, (
        "about.html no longer says where the project stops, so a reader meets the findings first")
    assert "can never show you that\n      they do not" in page or "never show you that" in page, (
        "the half of the boundary that matters clinically, that silence is not safety, is gone")
    assert "sliders to play with" not in page
    assert "For the nerds" in page, "the sliders are still in the app, behind the fold, so say so"
    # a heading must not contradict the line under it
    brief = page[page.index("One morning's brief"):]
    assert "This morning" not in brief[:400], (
        "the brief heading calls itself this morning's again, over a subtitle naming October")

    # the G-Standaard sentence says what both organisations document and not what everybody
    # assumes. The ownership relation is stated on neither site, was asserted here once in good
    # faith, and checking found a division of labour instead. A refusal is worth a test too.
    # read off a whitespace flattened copy, because a sentence in this page wraps wherever the
    # column ends and an assertion that cares where is testing the indentation
    flat = " ".join(page.split())
    assert "Geneesmiddel Informatie Centrum" in flat, (
        "the G-Standaard sentence is gone, so the page no longer says why the Dutch tool a "
        "hospital pharmacist actually uses is not a source here")
    for claim in ("subsidiary", "owned by the KNMP", "onderdeel van de KNMP", "a KNMP company",
                  "KNMP's Z-Index", "part of the KNMP"):
        assert claim not in flat, (
            f"about.html claims {claim!r} about Z-Index. Neither z-index.nl nor knmp.nl states an "
            "ownership relation; both state a division of labour. Settling it needs the KvK "
            "register, not a website. See docs/SOURCES-ASSESSED.md")

    # and the reachability step, asked of the boundary itself. A paragraph nothing links to is the
    # bug this project has found five times, and here it was true for a day: the page is reached
    # from a CV and from GitHub, so the stranger it was written for always had a route, and the
    # one reader it was written about had none. One quiet link at the foot of the daily screen.
    app = (WEB / "index.html").read_text()
    assert 'href="about.html"' in app, (
        "nothing in the app links about.html, so the boundary paragraph is unreachable from the "
        "one screen he actually opens")
    assert app.index('href="about.html"') > app.index('class="disclaimer"'), (
        "the About link climbed above the daily content. It is the last thing on Today, not a "
        "fourth thing competing with the three he came for")


def test_the_pair_on_screen_is_never_in_its_own_list_of_examples():
    """The examples were drawn once at setup, so the pair you were looking at suggested itself.

    With three examples that was odd. With six, after the reachability crawl, it is a sixth of the
    row and the control does nothing you can see when you tap it, which reads as a broken app in
    exactly the way a silence does. The filter lives in lab-story-model.js rather than in the view
    so that this can run it, and lab.js calls it at the one place that knows a pair resolved,
    whatever kind of answer follows, rather than inside the kinetic story that only sometimes runs.

    Does not cover whether the row looks right with five pairs instead of six, or what it does on
    a narrow screen when one drops out. Those are for the eye.
    """
    asked = [["amiodarone", "verapamil"], ["verapamil", "amiodarone"],
             ["rifampicin", "midazolam"], ["digoxin", "quinidine"], ["", ""]]
    done = subprocess.run(["node", "tests/examples_check.mjs"], input=json.dumps(asked),
                          capture_output=True, text=True, cwd=config.ROOT)
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    every = {tuple(sorted(pair)) for pair in result["all"]}

    for entry in result["offered"]:
        a, b = entry["pair"]
        shown = {tuple(sorted(pair)) for pair in entry["shown"]}
        assert tuple(sorted((a, b))) not in shown, (
            f"{a} + {b} is offered as a suggestion while it is the pair on screen")
        # and nothing else vanished with it
        expected = every - ({tuple(sorted((a, b)))} if tuple(sorted((a, b))) in every else set())
        assert shown == expected, f"the list for {a} + {b} lost or gained a pair beyond the one on screen"

    # the view has to ask at the moment a pair resolves, not once when the page is built
    lab = (WEB / "js/lab.js").read_text()
    assert "examplesBesides(a, b)" in lab, "nothing redraws the examples when the pair changes"
    assert lab.index('classList.add("has-pair")') < lab.index("examplesBesides(a, b)") < lab.index(
        "const findings = checkPair"), (
        "the redraw moved out of the block that runs for every resolved pair")

    # six named pairs under no heading is a list of interactions we are putting forward
    page = (WEB / "index.html").read_text()
    assert 'id="examples-head"' in page and "Examples of what this lab can answer" in page
    assert page.index('id="examples-head"') < page.index('id="examples"')


def test_the_clearance_fold_is_offered_whenever_it_holds_anything():
    """A sentence the model built must never be dropped by a line of layout code.

    When the bound was collapsed into a lead sentence and a fold on 27 December 2026, the fold was
    withheld if the examples line was the only thing behind it, on the grounds that the lead says
    much the same. That was a decision about what the app claims, taken inside a view, visible to
    nobody, and tested by nothing: on the "apart" answer it removed the only sentence the reader
    gets saying the silence does not rule an interaction out.

    So the rule is structural rather than a list of sentences: every paragraph inside the fold has
    to be one the fold's own visibility test looks at. Miss one and it can become the only thing
    with text, and the fold hides it.
    """
    page = (WEB / "index.html").read_text()
    fold = page[page.index('<details class="pd-basis nm-more"'):]
    fold = fold[fold.index(">") + 1:fold.index("</details>")]   # past the <details> tag's own id
    inside = re.findall(r'id="(nm-[a-z]+)"', fold)
    assert len(inside) >= 4, f"the fold holds {inside}, which is fewer paragraphs than it used to"

    view = (WEB / "js/never-meet.js").read_text()
    test = re.search(r"const behind = \[(.*?)\]", view, re.S)
    assert test, "never-meet.js no longer decides whether to offer the fold, so this sees nothing"
    watched = test.group(1)
    for paragraph in inside:
        short = paragraph.removeprefix("nm-")
        assert short in watched or paragraph in watched, (
            f"{paragraph} sits inside the fold and the fold's visibility test does not look at it, "
            f"so it is one edit away from being the only thing with text and never being shown")


def test_a_link_that_leaves_the_app_says_so_and_the_icons_are_one_family():
    """One icon family, icons that replace words, never an icon alone.

    Applied honestly to this app the brief rules almost everything out. A lane tag cannot become a
    picture, a source has to be named in words because naming it is the attribution we owe, and a
    chip saying "weak" is already the shortest true form of itself. What was left was the places
    the app says nothing and should: a link that leaves it, and two disclosures that opened the
    same way and announced themselves differently.

    The rule is in the selector rather than in a class somebody remembers to add, so a new
    outbound link cannot be silent. The family rules are five and they are checked here, because
    "one family" is only true while the second icon obeys the first one's geometry.
    """
    app = (WEB / "css/app.css").read_text()
    story = (WEB / "css/lab-story.css").read_text()

    # keyed off target, so it cannot be forgotten on a new link
    assert '.text-link[target="_blank"]::after' in app
    for selector in ('.fact-source[target="_blank"]::after', '.atc-source[target="_blank"]::after'):
        assert selector in app, f"{selector} is missing, so that kind of outbound link is silent"

    # never alone: it is an ::after on a link that already has its own words
    assert "::before" not in app[app.index("--icon-leaves"):], (
        "an icon moved in front of its link's words, which is a step towards it standing alone")

    # the family's five rules, so the second icon cannot quietly be a different hand
    icons = re.findall(r"--icon-[a-z]+: url\('data:image/svg\+xml;utf8,(.*?)'\);", app, re.S)
    assert icons, "no icon in the family, so this test is watching nothing"
    for svg in icons:
        assert 'viewBox="0 0 16 16"' in svg, "an icon is not on the family's 16 unit box"
        assert 'stroke-width="1.8"' in svg, "an icon is not the family's stroke"
        assert 'stroke-linecap="round"' in svg and 'stroke-linejoin="round"' in svg
        assert "fill=\"none\"" in svg, "an icon is filled, and this family is drawn in line"
    # carried as a mask, so it is always the colour of the text beside it and cannot drift
    assert "background-color: currentColor" in app and "mask-image: var(--icon-leaves)" in app
    loose = _chromatic_literals(_without_comments(app, css=True))
    assert not loose, f"the icon brought a colour of its own: {loose}"

    # One disclosure indicator, not two: our triangle, and the browser's marker hidden. The
    # controls that share .disclose get all three from it, which is what makes it one control
    # rather than four that happen to look alike, so each is checked against its own sheet.
    shared = ".disclose"
    for sheet, control in ((story, ".pd-basis"), (story, "#no-story"), (app, shared)):
        assert f"{control} summary::before" in sheet or f"{control} > summary::before" in sheet, (
            f"{control} has no indicator of its own")
        assert f"{control} summary::marker" in sheet or f"{control} > summary::marker" in sheet, (
            f"{control} still shows the browser's marker as well as ours")
        assert f"{control}[open] summary::before" in sheet or (
            f"{control}[open] > summary::before" in sheet), f"{control}'s triangle does not turn"
    # and a fold that uses the shared control carries its class rather than redrawing the
    # triangle. "For the nerds" is in the markup, the facts on Today are built in drug-info.js
    markup = (WEB / "index.html").read_text()
    nerds = [line for line in markup.splitlines() if "story-nerds" in line]
    assert nerds, "nothing uses the shared control in the markup, so this is watching nothing"
    for line in nerds:
        assert "disclose" in line, f"a fold draws its own control: {line.strip()[:80]}"
    assert 'el("details", "fact disclose")' in (WEB / "js/drug-info.js").read_text()


def test_the_lab_shows_exactly_one_curiosity_line_whatever_the_answer():
    """Never two, never none.

    The body finding carries a louder copy inside itself, because that is where the clinical
    judgement sits, so the screen level line steps aside for it and comes back when it is absent.
    The first version read `#pd-disclaimer`'s own hidden attribute, which is never set because the
    element is hidden by an ancestor, so every silent pair showed no curiosity line at all. That
    is the proxy shape again: "is this element's own flag up" answering "is this sentence on
    screen". It reads `pdCount` now, which is the question.

    Reaches: the two assignments and that neither names the other element's flag. Does not reach:
    what is actually painted, which needs a browser the suite does not have.
    """
    lab = (WEB / "js/lab.js").read_text()
    page = (WEB / "index.html").read_text()
    assert 'id="lab-disclaimer"' in page, "the screen level curiosity line has no id to switch"
    assert 'byId("lab-disclaimer").hidden = pdCount > 0;' in lab, (
        "the screen level line is not switched by the body count")
    assert 'byId("lab-disclaimer").hidden = false;' in lab, (
        "clearing the pair must bring the line back, or an unresolved Lab carries no caveat")
    assert '"pd-disclaimer").hidden' not in lab, (
        "lab.js is reading an element's own hidden flag as a proxy for being on screen again")
    # and both copies still exist, because the rule is one of them and not none of them
    assert page.count("For curiosity and learning, not for clinical decisions") >= 2


def test_the_clearance_silence_folds_only_when_the_body_side_answered():
    """736 px of "and the other kind of answer is this shape" is worth having and is not the lead.

    With a body finding on screen the clearance silence folds to its own heading. With no body
    finding it is the whole answer and it is open. Nothing leaves the page, only the scroll.

    Reaches: that it is a disclosure, that its heading is the summary so folding hides no claim,
    and that `open` is computed from the body count. Does not reach: the rendered height, or
    whether a reader notices the control.
    """
    page = (WEB / "index.html").read_text()
    lab = (WEB / "js/lab.js").read_text()
    story = (WEB / "css/lab-story.css").read_text()

    block = page[page.index('id="no-story"') :]
    block = block[: block.index("</details>", block.index("nm-examples"))]
    assert '<details class="never-meet" id="no-story"' in page, (
        "the clearance silence is not a disclosure, so it cannot fold")
    assert '<summary><h2 id="nm-title"></h2></summary>' in block, (
        "the silence's own heading is not its summary, so folding it hides what it concluded")
    assert 'byId("no-story").open = !pdCount;' in lab, (
        "the fold is not decided by whether the body side answered")
    # the same triangle every other disclosure in this app draws
    assert "#no-story > summary::before" in story and "#no-story > summary::marker" in story
    assert "#no-story[open] > summary::before" in story, "the triangle does not turn"


def test_a_suggestion_row_is_one_row_and_still_reaches_every_suggestion():
    """Five pairs, five full width buttons, 256 px. They are a tour, not a menu.

    At 390 px a label like "Carbamazepine + warfarin" fills the width by itself, so wrapping gave
    each suggestion its own line. One scrolling row costs 48 px and offers the same five. The
    touch floor stays, the labels stop breaking mid word, and focus scrolls the row so the
    keyboard still reaches the ones off screen.

    Reaches: the layout rules and the touch floor. Does not reach: whether the chip peeking at
    the edge actually reads as "there is more", which is a judgement and is in the screenshots.
    """
    story = (WEB / "css/lab-story.css").read_text()
    block = story[story.index(".story-examples {") : story.index(".story-progress")]
    assert "flex-wrap: nowrap" in block and "overflow-x: auto" in block, (
        "the suggestions wrap again, so each one takes a line of its own at phone width")
    assert "min-height: var(--touch)" in block, "a suggestion dropped below the touch floor"
    assert "white-space: nowrap" in block, "a suggestion can break mid label again"
    assert "overflow-wrap: anywhere" not in block, (
        "the wrapping rule is still there and will fight the scrolling one")


def test_the_authorisation_fact_never_appears_beside_a_finding_or_a_silence():
    """A marketing authorisation is not evidence that an interaction exists.

    Printed next to a pair result or next to a silence, "authorised in the EU" reads as "so there
    might be something here", which is a pharmacological claim nobody made. The rule is about the
    kind of moment and not about a file: the sentence is free wherever we have simply never heard
    of a drug, which is the Lab's unresolved field and the Molecule screen's failed lookup, and is
    forbidden in every module that draws a finding or explains a silence.

    Absence is never a claim either, so nothing anywhere says a drug is not authorised.
    """
    js = {path.name: path.read_text() for path in (WEB / "js").glob("*.js")}
    sentence = "authorised in the EU"

    # every module that draws a finding, a silence, or the bound on one
    forbidden = ["lab-pd.js", "pd.js", "never-meet.js", "lab-story.js", "lab-story-model.js",
                 "m12.js", "molecule-screen.js", "label-interactions.js", "today.js"]
    for name in forbidden:
        if name in js:
            assert sentence not in js[name], (
                f"{name} draws a finding or a silence and now carries the authorisation fact")

    carriers = sorted(name for name, body in js.items() if sentence in body)
    assert carriers == ["app.js", "resolve.js"], (
        f"the authorisation fact is in {carriers}; it belongs in the two never-heard-of-it "
        "moments, the Lab's unresolved field and the Molecule screen's failed lookup")

    # in resolve.js it is inside the branch for a name we could not place at all
    body = js["resolve.js"]
    before = body[: body.index('if (result.state === "none")')]
    assert sentence not in before, "the sentence escaped the unresolved branch in resolve.js"
    # in app.js it is behind the unknown-compound branch and nowhere else
    assert 'if (e.kind !== "unknown")' in js["app.js"], (
        "app.js no longer separates an unknown compound from an unreachable PubChem")
    assert js["app.js"].index('e.kind !== "unknown"') < js["app.js"].index(sentence), (
        "the sentence in app.js is not behind the unknown-compound branch")

    # nothing anywhere states the negative, which the extract cannot support
    pages = {**js, "index.html": (WEB / "index.html").read_text()}
    for name, text in pages.items():
        for negative in ("not authorised in", "unauthorised in the EU", "no EU authorisation"):
            assert negative not in text, f"{name} states a negative the Article 57 extract cannot support"

    # fetched only on those two paths, never from the page
    assert "loadEu()" in js["lab.js"] and "loadEu()" in js["app.js"]
    assert "eu_authorised" not in pages["index.html"], (
        "the EU list is linked from the page, so every visit downloads it")


def test_the_dutch_spellings_reach_their_english_substance():
    """Three character folds, because Dutch and English spell a substance differently three ways.

    ph for f: fenprocoumon, fenobarbital, morfine. The first is the standard vitamin K antagonist
    in the Netherlands, dispensed daily. The final e, which falls on either side and is not
    predictable from the word (ciprofloxacine for ciprofloxacin, but omeprazol for omeprazole), so
    it is dropped from both ends. And oo for o, which is chloor and broom.

    Reaches: the folds themselves, through the app's own euKey, against the committed table, plus
    the rule that stops a fold turning into a false claim. Does not reach: a word translated
    rather than a letter changed, which is -zuur for acid and -aat for -ate. Those are listed
    below as expected misses, so closing them has to be somebody's decision.

    Also does not reach: how often any of these spellings is actually typed. There is no Dutch
    drug register in this repo, so the list below is written out and checkable rather than
    sampled, and the counts beside it are structural, how many names each fold has to work on.
    """
    names = sorted(row["substance"] for row in
                   csv.DictReader((config.ROOT / "data" / "eu_authorised.csv").open(encoding="utf-8")))
    dutch = ["fenprocoumon", "fenobarbital", "morfine", "buprenorfine", "methylfenidate",
             "cyclofosfamide", "efedrine", "difenhydramine", "fenylefrine", "fenytoin",
             # what the final e and oo added
             "ciprofloxacine", "chloorfenamine", "amoxicilline", "broomhexine", "chlooramfenicol",
             "vancomycine", "omeprazol", "pantoprazol", "fluconazol", "atorvastatine",
             "metformine", "prednisolon", "dexamethason", "oxycodon", "nitrofurantoine"]
    english = ["phenprocoumon", "morphine", "cyclophosphamide", "pantoprazole"]
    # a word translated is not a letter folded, and that is the line
    misses = ["mycofenolzuur", "clavulaanzuur", "foliumzuur", "mycofenolaat", "methotrexaat",
              "flubberol"]
    out = json.loads(subprocess.run(
        ["node", str(config.ROOT / "tests" / "eu_check.mjs")],
        input=json.dumps({"names": names, "typed": dutch + english + misses}),
        capture_output=True, text=True, check=True).stdout)

    for name in dutch + english:
        assert out["found"][name], f"{name} does not reach its EU substance through the folds"
    for name in misses:
        assert out["found"][name] is None, (
            f"{name} now matches, so either a fold widened or the table changed. Good news either "
            "way, but the docstring says it does not and one of the two has to move")

    # it must not merge two different substances, and it cannot prove that by itself: the only
    # evidence that two spellings are one substance is somebody reading them. So the four it
    # merges today are pinned by name, and a fifth fails this until a human has looked at it.
    merged = sorted(tuple(sorted(pair)) for pair in out["collisions"])
    assert merged == [
        ("albendazol", "albendazole"),
        ("all-rac-alfa-tocopheryl", "all-rac-alpha-tocopheryl"),
        ("ferrous sulfate heptahydrate", "ferrous sulphate heptahydrate"),
        ("leuprorelin", "leuproreline"),
    ], f"the folds merge a pair nobody has checked: {merged}"

    # and the numbers in eu.js's own comment, read off the table rather than trusted
    assert out["reachable"] > 150, f"only {out['reachable']} substances are spelled with ph"
    assert out["endingInE"] > 1000, f"only {out['endingInE']} substances end in e"
    assert out["doubleVowel"] > 20, f"only {out['doubleVowel']} substances start chlor or brom"


def test_a_name_that_changes_under_a_search_says_so_and_never_invents_the_reason():
    """The field rewrites itself to PubChem's name, and until now nothing said why.

    Older and wider than the EU spelling retry: it is also how a salt becomes its parent and how
    a US name becomes the INN. So the rule is one rule, in one function, and it has two tiers.
    Where the reason is ours we give it, which is the EU spelling we searched with and our own
    names table. Where it is not, we name both ends and say who did it, because **PubChem is
    asked for the parent compound and folds a salt before we see anything**, so from here a salt
    folding and a brand name resolving are the same event and choosing between them would be a
    claim with nothing under it.

    **And a second sentence, from a question this app did not used to ask.** Both records are
    fetched now, so we know something we never knew from one: which elements are in the one and
    not the other. That is a fact and it is checkable, and it is still not a reason. The line
    names what is missing from the drawing and never why it is missing.

    Reaches: the sentence itself, through the app's own renameNote. Does not reach: whether
    PubChem returns the titles below for these searches, which the live probe covers.
    """
    cases = [
        # nothing changed, so nothing is said. Case alone is not a renaming
        ({"typed": "paracetamol", "title": "Paracetamol", "shown": "paracetamol"}, ""),
        ({"typed": "Paracetamol", "title": "Paracetamol", "shown": "paracetamol"}, ""),
        ({"typed": "vancomycin", "title": "Vancomycin", "shown": "vancomycin"}, ""),
        # our own names table, with and without PubChem having moved first
        ({"typed": "acetaminophen", "title": "Acetaminophen", "shown": "paracetamol"},
         "Showing paracetamol, the European name for acetaminophen."),
        ({"typed": "tylenol", "title": "Acetaminophen", "shown": "paracetamol"},
         "Showing paracetamol, the European name for acetaminophen, which is the record PubChem "
         "returned for tylenol."),
        # PubChem's title is not plainly capitalised, so it keeps its own spelling
        ({"typed": "cyclosporine", "title": "Cyclosporin A", "shown": "ciclosporin"},
         "Showing ciclosporin, the European name for Cyclosporin A, which is the record PubChem "
         "returned for cyclosporine."),
        # the reason we do not have. No "salt", no "brand", no guess
        ({"typed": "oseltamivir phosphate", "title": "Oseltamivir", "shown": "oseltamivir"},
         "Showing oseltamivir, which is the record PubChem returned for oseltamivir phosphate."),
        # the one we did ourselves
        ({"typed": "fenprocoumon", "searched": "phenprocoumon", "title": "Phenprocoumon",
          "shown": "phenprocoumon"},
         "Showing phenprocoumon, the EU spelling of fenprocoumon."),
        # the substance sentence, which is the half we only learned by asking a second question.
        # It names what is missing and still never names why it is missing
        ({"typed": "sodium valproate", "title": "Valproic Acid", "shown": "valproic acid",
          "substance": {"dropped": ["Na"], "metals": ["Na"], "kept": False,
                        "parentTitle": "Valproic Acid"}},
         "Showing valproic acid, which is the record PubChem returned for sodium valproate. "
         "PubChem's parent compound for sodium valproate is Valproic Acid, which has no sodium in it."),
        # the name did not change, so the first sentence stays away and the second still arrives
        ({"typed": "carboplatin", "title": "carboplatin", "shown": "carboplatin",
          "substance": {"dropped": ["N", "Pt"], "metals": ["Pt"], "kept": True,
                        "parentTitle": "1,1-Cyclobutanedicarboxylic acid"}},
         "PubChem's parent compound for carboplatin is 1,1-Cyclobutanedicarboxylic acid and has "
         "no nitrogen or platinum in it, so the whole record is drawn instead."),
        # an element we hold no name for keeps its symbol, and a symbol keeps its case
        ({"typed": "lanthanum carbonate", "title": "lanthanum carbonate",
          "shown": "lanthanum carbonate",
          "substance": {"dropped": ["La"], "metals": ["La"], "kept": True, "parentTitle": ""}},
         "PubChem's parent compound for lanthanum carbonate has no lanthanum in it, so the "
         "whole record is drawn instead."),
        # nothing was dropped, so there is nothing to say about the substance
        ({"typed": "granisetron", "title": "Granisetron", "shown": "granisetron",
          "substance": None}, ""),
    ]
    out = json.loads(subprocess.run(
        ["node", str(config.ROOT / "tests" / "rename_check.mjs")],
        input=json.dumps([c for c, _ in cases]),
        capture_output=True, text=True, check=True).stdout)
    for (case, want), got in zip(cases, out):
        assert got["text"] == want, f"{case['typed']}: expected {want!r}, got {got['text']!r}"
        # none of these is a drug we hold under no name, so none of them quotes PubChem at all
        assert got["quoted"] == "", f"{case['typed']}: quoted {got['quoted']!r} and should not"

    # The words we must never print, because PubChem never told us them. Asking for both records
    # tells us which elements differ and nothing at all about why, so naming an element is a fact
    # and naming a salt is still a guess. The sentences live in the two functions renameNote calls,
    # so the guard reads those: slicing renameNote alone would have read four lines and passed
    # whatever the sentences said.
    note = (WEB / "js/lookup.js").read_text()
    for name in ("function nameChanged", "function substanceNote"):
        body = note[note.index(name):]
        body = body[:body.index("\n}\n")]
        for guess in ("salt", "brand", "counter ion", "hydrate"):
            assert guess not in body.lower().replace("a salt folding", ""), (
                f"{name} names a {guess}, which PubChem never told us. The two records differ by "
                "an element, and why they differ is not in either of them")


def test_a_structure_is_never_drawn_for_a_different_substance():
    """Folding to the parent compound may not quietly change which substance is on screen.

    `cids_type=parent` is defined as the largest organic covalent unit. For a salt or a brand name
    that is exactly right and it is why the lookup asks for it. For a coordination compound it
    hands back **the ligand with the metal taken out**, and the fragment rule cannot see that,
    because one connected piece with its own conformer is precisely the case that is allowed. The
    Molecule screen drew carboplatin as 1,1-cyclobutanedicarboxylic acid, in clean 3D, with no
    platinum in it and nothing anywhere saying so.

    The test is the element set and not the connectivity, and that is measured rather than
    preferred: PubChem stores carboplatin's platinum as a free atom of degree 0, which is
    indistinguishable from sodium valproate's sodium, so "was it bonded to anything" has nothing
    to read. Two records are the same substance when they hold the same elements.

    Reaches: foldCost and elementsOf through the app's own module, and that the gate is wired into
    findCompound rather than only defined. Does not reach: PubChem's live answers, which the
    probe covers, or what the scene then draws.
    """
    cases = [
        # the fault this exists for. N and Pt are both gone, and Pt is a metal
        ("C6H12N2O4Pt", "C6H8O4", ["N", "Pt"], ["Pt"]),
        ("CLi2O3", "CH2O3", ["Li"], ["Li"]),          # lithium carbonate, answered as carbonic acid
        ("C18H31GdN4O9", "C18H34N4O9", ["Gd"], ["Gd"]),   # gadobutrol, answered as "Butrol"
        ("C18H15FeO9", "C6H6O3", ["Fe"], ["Fe"]),         # ferric maltol, answered as maltol
        ("C8H15NaO2", "C8H16O2", ["Na"], ["Na"]),         # a salt, and sodium is a metal too
        ("C27H39ClN2O4", "C27H38N2O4", ["Cl"], []),       # verapamil hydrochloride, no metal
        ("C8H9NO2", "C8H9NO2", [], []),                   # nothing folded
        # the same substance as a cation: one hydrogen and one charge, no element gone. The test
        # is the element set and not the formula exactly so this stays quiet
        ("C25H29N3O8", "C25H30N3O8+", [], []),
    ]
    out = json.loads(subprocess.run(
        ["node", str(config.ROOT / "tests" / "fold_check.mjs")],
        input=json.dumps([[whole, parent] for whole, parent, _, _ in cases]),
        capture_output=True, text=True, check=True).stdout)
    for (whole, parent, dropped, metals), got in zip(cases, out):
        assert got["dropped"] == dropped, f"{whole} to {parent}: dropped {got['dropped']}, wanted {dropped}"
        assert got["metals"] == metals, f"{whole} to {parent}: metals {got['metals']}, wanted {metals}"

    # and the rule is wired in, not just defined. Both records are asked for, the fold is refused
    # where it would take a metal out, and a name with no parent falls back to its own record
    # instead of the screen claiming PubChem has never heard of it
    lookup = (WEB / "js/lookup.js").read_text()
    found = lookup[lookup.index("export async function findCompound"):]
    found = found[:found.index("\n}\n")]
    assert "cidFor(name, false)" in found and "cidFor(name, true)" in found, (
        "findCompound has to ask for both records, or it cannot tell that the fold changed the "
        "substance")
    assert "cost.metals.length && !rescued ? whole : parent" in found, (
        "the fold has to be refused where it would take a metal out, unless the parent is itself "
        "a drug, which is test_a_metal_only_stops_the_fold_when_the_parent_is_not_a_drug")
    assert "knownDrug" in found, (
        "the metal refusal is gated on whether the parent is a drug, and a caller that passes no "
        "gate must still get the conservative answer")
    assert "PubChem does not know" in found and "!whole && !parent" in found, (
        "that sentence may only be said when neither record exists. PubChem knows cisplatin")

    # the non metals are one rule in two languages and they already have a test for that, so this
    # one only checks that the fold reads the same set rather than a second copy of it
    assert "NON_METALS.has(el)" in lookup[lookup.index("export function foldCost"):][:400]


def test_the_molecule_screen_never_swaps_a_name_without_saying_so():
    """When the fold knows the EU spelling, the screen looks it up instead of asking him to type it.

    Telling somebody what to type when we already hold the answer is making him do our work. But a
    name that changes under a search with no reason given is the oseltamivir bug in a new place, so
    the retry carries a note that names both spellings and which one is on screen, and the note is
    applied wherever a found molecule is drawn rather than only on the path that set it.

    Reaches: that the retry exists, that it is second, and that nothing draws a found molecule
    without the note. Does not reach: the rendered line, or PubChem actually answering the second
    call, both of which need the browser and the network.
    """
    app = (WEB / "js/app.js").read_text()
    # the sentences live in renameNote now, with the rest of the renaming rule, and this test
    # guards the wiring: that the retry happens, when it happens, and that its answer is noted
    assert "the EU spelling of" in (WEB / "js/lookup.js").read_text(), "the swap is silent again"
    assert app.count("renameNote({") == 2, (
        "a path that draws a found molecule no longer asks what to say about its name")
    assert "searched: eu" in app, "the retry does not tell renameNote which word it searched with"
    # the note belongs to the found molecule, so a cache hit and a return from Today say it too.
    # Read out of showFound rather than matched as a string: the exact call changed the day the
    # quoted title moved into its own fold, and a literal would have failed for the wrong reason
    drawing = app[app.index("function showFound"):]
    drawing = drawing[:drawing.index("\n}\n")]
    assert "lookupStatus(found.note" in drawing, (
        "the note is set on the path that found the molecule rather than on the one that draws it, "
        "so coming back to the same search shows the molecule with no reason for its name")
    # and the quoted half reaches the page, in the app's one disclosure control. A break test
    # found this unguarded: every assertion here was about renameNote's answer and none about
    # whether anything put it on screen, so blanking the write stayed green
    assert 'getElementById("lookup-filed-name").textContent = quoted' in app, (
        "renameNote hands back the string PubChem files the record under and nothing writes it")
    page = (WEB / "index.html").read_text()
    tag = page.index('id="lookup-filed"')
    assert "disclose" in page[tag - 90:tag], (
        "the fold is not the app's own disclosure control, which makes it the fourth one")
    # one function sets the line and the fold together, so a quoted string can never outlive the
    # sentence that introduced it: an error after a good lookup has to clear both
    status = app[app.index("function lookupStatus"):]
    status = status[:status.index("\n}\n")]
    assert "filed.hidden" in status, "the fold is not hidden by the function that sets the line"

    # and the retry is the second call, never the first: an ordinary name is never looked up twice
    first = app.index("const got = await fetchMolecule(query, id);")
    retry = app.index("const got = await fetchMolecule(eu, id);")
    assert first < retry, "the EU spelling is tried before the typed name"
    assert app.index('e.kind !== "unknown"') < retry, (
        "the EU spelling is tried after a connection failure as well as after an unknown name, so "
        "a dropped network turns into a name change")


def test_the_coverage_sentence_is_never_said_about_a_drug_we_hold():
    """The fold's own trap, found by measuring what the fold reaches and then reading what it says.

    "X is authorised in the EU. Our clearance sources are American and do not cover it" is a
    statement about our coverage, and the folds reach Dutch spellings of drugs that are in our
    table under their English spelling. Phenytoin is in the FDA table; fenytoine is the same drug;
    the sentence about it would be false. Eight of the spellings the new folds reach are in that
    position, so this is the rule that keeps a fold from turning into a claim.

    Reaches: that the gate exists and is read off the Lab's own drug list. Does not reach: the
    rendered message, which only the browser can show.
    """
    lab = (WEB / "js/lab.js").read_text()
    assert "const held = new Set(drugs.map((d) => d.toLowerCase()));" in lab, (
        "the EU sentence is no longer checked against the drugs we hold, so a Dutch spelling of a "
        "drug in the FDA table will be told the FDA table does not cover it")
    assert "!held.has(name.toLowerCase())" in lab
    # and the gate has to sit on the Lab's list, not on a list of its own
    assert lab.index("let drugs = []") < lab.index("const held = new Set")


def test_the_eu_substance_table_is_moieties_and_carries_no_contact_details():
    """EMA's file holds pharmacovigilance names, emails and phone numbers. We read column B only.

    And the salts are folded, because the extract says "verapamil hydrochloride" and a pharmacist
    types verapamil. Both ends: "sodium valproate" is the same substance as valproate.
    """
    path = config.ROOT / "data" / "eu_authorised.csv"
    assert path.exists(), "the EU substance table is missing, so the better sentence never fires"
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    assert len(rows) > 4000, f"only {len(rows)} substances, so the parser probably lost most of them"
    names = {row["substance"] for row in rows}

    text = path.read_text(encoding="utf-8")
    assert "@" not in text, "an email address reached the substance table"
    assert not re.search(r"\+\d[\d ()-]{7,}", text), "a phone number reached the substance table"

    # the fold did its job at both ends
    for moiety in ("verapamil", "amiodarone", "ciclosporin", "valproate", "metformin"):
        assert moiety in names, f"{moiety} is missing, so the salt fold is not working"
    for salt in ("verapamil hydrochloride", "sodium valproate"):
        assert salt not in names, f"{salt} is in the table unfolded"

    script = (config.ROOT / "scripts" / "update_ema_products.py").read_text()
    assert 'column not in ("A", "B")' in script, (
        "the rebuild reads columns beyond A and B, which is where the contact details are")


# one real chemical component, trimmed to what the builder reads, so the checks below run on the
# format the dictionary actually publishes rather than on something shaped like it. These are the
# ideal coordinates for cisplatin, which are square planar and cis. PDB data is CC0.
CPT_CIF = """data_CPT
#
_chem_comp.id                                    CPT
_chem_comp.name                                  Cisplatin
_chem_comp.formula                               "Cl2 H6 N2 Pt"
_chem_comp.pdbx_ideal_coordinates_details        MetalCoord
_chem_comp.pdbx_modified_date                    2026-09-16
#
loop_
_chem_comp_atom.comp_id
_chem_comp_atom.atom_id
_chem_comp_atom.type_symbol
_chem_comp_atom.model_Cartn_x
_chem_comp_atom.model_Cartn_y
_chem_comp_atom.model_Cartn_z
_chem_comp_atom.pdbx_model_Cartn_x_ideal
_chem_comp_atom.pdbx_model_Cartn_y_ideal
_chem_comp_atom.pdbx_model_Cartn_z_ideal
CPT PT1 PT 9.157  7.362 35.129 9.216  6.946 35.079
CPT N1  N  9.603  6.346 33.453 9.274  5.547 33.622
CPT N2  N  7.233  7.331 34.594 7.315  7.261 34.469
CPT H11 H  10.589 6.184 33.413 8.532  5.042 33.634
CPT H12 H  9.121  5.470 33.456 9.981  5.005 33.728
CPT H21 H  6.686  7.802 35.286 6.740  6.762 34.945
CPT H22 H  7.125  7.792 33.713 7.216  7.048 33.603
CPT CL2 CL 9.080  7.948 36.213 9.094  8.640 36.630
CPT CL1 CL 10.583 7.390 35.485 11.345 6.433 35.781
CPT H13 H  9.321  6.879 32.655 9.336  5.931 32.813
CPT H23 H  6.925  6.383 34.514 7.086  8.123 34.571
#
loop_
_chem_comp_bond.comp_id
_chem_comp_bond.atom_id_1
_chem_comp_bond.atom_id_2
_chem_comp_bond.value_order
_chem_comp_bond.pdbx_metal_coordination_flag
CPT PT1 N1  SING Y
CPT PT1 N2  SING Y
CPT N1  H11 SING N
CPT N1  H12 SING N
CPT N1  H13 SING N
CPT N2  H21 SING N
CPT N2  H22 SING N
CPT N2  H23 SING N
CPT CL2 PT1 SING Y
CPT CL1 PT1 SING Y
#
"""


def test_a_measured_shape_is_checked_against_what_it_claims_to_be():
    """The builder refuses coordinates that are not the geometry and the isomer we are naming.

    For most of this app a wrong drawing is a drawing that looks wrong. For a square planar
    complex it is the identity of the drug: **cisplatin and transplatin have the same formula,
    the same bond list and the same canonical SMILES**, and the entire difference between a
    cytotoxic drug and an inert compound is 90 degrees against 180. So a file whose chlorides sit
    across the platinum is not a worse picture of cisplatin, it is a picture of something else
    with cisplatin's name under it, and the build stops rather than writing it.

    Two separate claims and the test breaks both. The **class** is square planar, which is what
    MetalCoord's library decides from the metal environments it mined out of COD. The **isomer**
    is which ligand sits at which vertex, which the class says nothing about, and for this drug
    its own name is the claim.

    Reaches: the parser on the format the dictionary really publishes, and every check, each one
    broken on purpose. Does not reach: the live file, which the script checks at build time, and
    whether the written JSON renders, which needs a browser.
    """
    import importlib.util
    import math

    spec = importlib.util.spec_from_file_location(
        "build_metal", config.ROOT / "scripts/build_metal_structures.py")
    build_metal = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build_metal)

    component = build_metal.parse_component(CPT_CIF)
    assert component["formula"] == "Cl2H6N2Pt"
    assert component["details"] == "MetalCoord"
    site = build_metal.metal_site(component)
    assert site["element"] == "Pt"
    assert site["ligands"] == ["CL1", "CL2", "N1", "N2"]
    # the measurement, not a quotation of it: square planar, and the chlorides adjacent
    assert sorted(round(d) for d in site["angles"].values()) == [85, 90, 92, 92, 176, 176]
    assert round(site["angles"][("CL1", "CL2")]) == 90, "cisplatin's chlorides are adjacent"
    assert site["flatness"] < 0.1
    build_metal.check_geometry(site, "square planar", ("CL1", "CL2"))  # the real file passes

    def moved(swap):
        """The same component with two atoms' coordinates exchanged."""
        other = build_metal.parse_component(CPT_CIF)
        where = {a["id"]: list(a["xyz"]) for a in other["atoms"]}
        for atom in other["atoms"]:
            if atom["id"] in swap:
                atom["xyz"] = where[swap[atom["id"]]]
        return build_metal.metal_site(other)

    # transplatin. CL1 is trans to N2, so putting CL2 at N2's vertex puts the chlorides across the
    # metal, and the formula, the bonds and the coordination class are all still correct
    across = moved({"CL2": "N2", "N2": "CL2"})
    assert round(across["angles"][("CL1", "CL2")]) == 176
    with pytest.raises(ValueError, match="across the metal"):
        build_metal.check_geometry(across, "square planar", ("CL1", "CL2"))

    # the deposited coordinates, which are in the same file under the name that sounds like the
    # measured one and which put a chloride 1.23 angstrom from the platinum. They pass the angle
    # check and the flatness check both, so distance is the one that has to catch them
    deposited = build_metal.parse_component(CPT_CIF)
    rows = build_metal.cif_loop(CPT_CIF, "_chem_comp_atom")
    where = {r["atom_id"]: [float(r[k]) for k in
                            ("model_Cartn_x", "model_Cartn_y", "model_Cartn_z")] for r in rows}
    for atom in deposited["atoms"]:
        atom["xyz"] = where[atom["id"]]
    bad = build_metal.metal_site(deposited)
    assert round(min(bad["distances"].values()), 2) == 1.23
    assert sum(1 for d in bad["angles"].values() if abs(d - 90) <= build_metal.TOLERANCE) == 4
    with pytest.raises(ValueError, match="coordination sphere allows"):
        build_metal.check_geometry(bad, "square planar", ("CL1", "CL2"))

    # a component with no complete set of ideal coordinates is refused rather than falling back
    holed = CPT_CIF.replace("9.216  6.946 35.079", "?      ?     ?")
    with pytest.raises(ValueError, match="no complete set of ideal coordinates"):
        build_metal.parse_component(holed)

    # and the file that ships: the coordinates go in as the dictionary publishes them, less one
    # translation, so every distance and angle in the written JSON is still the measured one
    shape = build_metal.viewer_json(component, "cisplatin")
    assert shape["coords"] == "PDB ideal" and shape["name"] == "cisplatin"
    assert len(shape["atoms"]) == 11 and len(shape["bonds"]) == 10
    heavy = {a[0] for a in shape["atoms"]} - {"H"}
    assert heavy == {"Pt", "N", "Cl"}, "the metal is in the file, which is the whole point"
    index = {a["id"]: i for i, a in enumerate(component["atoms"])}
    here = [shape["atoms"][index["PT1"]], shape["atoms"][index["CL1"]]]
    assert round(math.dist(here[0][1:], here[1][1:]), 2) == 2.30

    # the table drives it, and every drug in it is one we can name
    rows = build_metal.rows()
    assert [r["drug"] for r in rows] == ["cisplatin", "carboplatin"]
    for row in rows:
        assert row["geometry"] in build_metal.CLASSES
        assert len(row["adjacent"].split(";")) == 2 and row["why"].strip()


def test_the_prepared_metal_shapes_are_the_drug_and_not_its_ligand():
    """The two files that ship, read off disk the way the browser reads them.

    They are the answer to the gate in `pipeline.can_be_drawn`, which keeps a molecule nobody has
    placed off the hero. Nothing in that gate was edited to let these back in: it asks whether
    anyone has placed these atoms, a prepared file is one of the ways the answer is yes, and
    writing the file is what changed.
    """
    from halflife import pipeline
    from halflife.molecules import structure

    index = json.loads((WEB / "structures/index.json").read_text())
    for cid, drug, atoms in ((5702198, "cisplatin", 11), (426756, "carboplatin", 25)):
        assert cid in index, f"{drug} is not in the index the browser reads"
        shape = json.loads((WEB / f"structures/{cid}.json").read_text())
        assert shape["coords"] == "PDB ideal" and shape["name"] == drug
        assert len(shape["atoms"]) == atoms
        assert "Pt" in {a[0] for a in shape["atoms"]}, f"{drug} without its platinum is not {drug}"
        # one connected piece, so it is not a shape we placed and the hero may lead with it
        assert not structure.invented_shape(shape)
        assert cid in pipeline.prepared_cids()


def test_the_heading_is_a_name_of_ours_and_never_pubchems_title():
    """PubChem's title says what a record is filed under. It is not what this app calls a drug.

    The oldest rule here is always the INN and never a brand, and adopting the title broke it on
    the Molecule screen's largest piece of text. Measured across the 381 drugs the Lab holds: 370
    are in PubChem and **23 come back under a title that is not the INN**, none of them a mere
    capitalisation. `lopinavir and ritonavir` printed **Kaletra**, `eltrombopag` printed
    **Chembl461101**, and six were raw IUPAC strings, glimepiride's running to 97 characters.

    The fix is one rule rather than 62 more hand written entries in `names.py`, which is what
    `CLAUDE.md` tells anyone to measure before touching. The title is used for matching only. The
    heading comes from our own US to INN table, then from every drug we hold a row for, which is
    the FDA tables plus the body side and is 381 names that grow by themselves.

    **And where we hold the drug under no name at all the heading is the word that was typed**,
    because calling the title ours would be the claim with nothing under it. There `renameNote`
    says PubChem matched it and names what to, so nothing is swapped in silence.

    Reaches: both functions through the app's own module, on the real failing titles. Does not
    reach: whether PubChem still returns these titles, which the live probe covers, or what the
    Molecule screen then does with the name.
    """
    lab = ["lopinavir and ritonavir", "eltrombopag", "glimepiride", "ciclosporin", "oseltamivir",
           "dexamfetamine", "R-venlafaxine", "benzylpenicillin", "amfetamine", "vancomycin"]
    names = {"acetaminophen": "paracetamol", "cyclosporine": "ciclosporin"}
    cases = [
        # the brand name, which is the rule this exists for. A title is never a heading
        ({"typed": "lopinavir and ritonavir", "title": "Kaletra"},
         "lopinavir and ritonavir", True),
        # a database accession, and six IUPAC strings of which this is the shortest to write down
        ({"typed": "eltrombopag", "title": "Chembl461101"}, "eltrombopag", True),
        ({"typed": "glimepiride", "title": "1H-Pyrrole-1-carboxamide, 3-ethyl-2,5-dihydro-4-"
                                           "methyl-N-2-4-(trans-4-methylcyclohexyl)"},
         "glimepiride", True),
        # our own table, from the title end and from the typed end
        ({"typed": "tylenol", "title": "Acetaminophen"}, "paracetamol", True),
        ({"typed": "cyclosporine", "title": "Cyclosporin A"}, "ciclosporin", True),
        # we hold it, so our spelling wins over both the typed case and PubChem's
        ({"typed": "r-venlafaxine", "title": "Venlafaxine, (R)-"}, "R-venlafaxine", True),
        # the title is a name we hold even though the typed word was not
        ({"typed": "oseltamivir phosphate", "title": "Oseltamivir"}, "oseltamivir", True),
        # nothing of ours, so the heading is the word that was typed and never the title
        ({"typed": "cisplatin", "title": "azane;dichloroplatinum"}, "cisplatin", False),
        # nothing of ours and the same word, which is not a renaming. PubChem's casing is fine
        ({"typed": "caffeine", "title": "Caffeine"}, "caffeine", False),
        # held and unchanged, so nothing interesting happens
        ({"typed": "vancomycin", "title": "Vancomycin"}, "vancomycin", True),
    ]
    out = json.loads(subprocess.run(
        ["node", str(config.ROOT / "tests" / "name_check.mjs")],
        input=json.dumps([{**c, "names": names, "held": lab} for c, _, _ in cases]),
        capture_output=True, text=True, check=True).stdout)
    for (case, want, ours), got in zip(cases, out):
        assert got["name"] == want, f"{case['typed']}: heading {got['name']!r}, wanted {want!r}"
        assert got["ours"] is ours, f"{case['typed']}: ours={got['ours']}, wanted {ours}"

    # the heading may never be the title itself unless the title is a name we hold
    for (case, want, ours), got in zip(cases, out):
        if not ours:
            assert got["name"] != case["title"] or case["typed"].lower() == case["title"].lower(), (
                f"{case['typed']}: the title became the heading with nothing of ours behind it")

    # And the string itself never goes in the sentence. Carboplatin is the case: PubChem files it
    # under a 53 character CAS style name with an unbalanced bracket in it, and quoting that
    # inline made one line into five, four of which were a machine's filing name. A source is an
    # explanation and an explanation never outranks the thing it explains, so the sentence says
    # in one line that another name exists and the fold holds it.
    filed = [
        {"typed": "carboplatin", "title": "Platinum(II),1-cyclobutanedicarboxylato)diammine-, "
                                          "cis-", "shown": "carboplatin", "ours": False},
        {"typed": "cisplatin", "title": "azane;dichloroplatinum", "shown": "cisplatin",
         "ours": False},
        # a drug we hold: the heading is sourced, so PubChem's filing name is trivia and the
        # fold must not appear at all. 21 of the 23 bad titles are this case
        {"typed": "tylenol", "title": "Acetaminophen", "shown": "paracetamol", "ours": True},
        # nothing changed, so there is no sentence and nothing to fold
        {"typed": "caffeine", "title": "Caffeine", "shown": "caffeine", "ours": False},
    ]
    notes = json.loads(subprocess.run(
        ["node", str(config.ROOT / "tests" / "rename_check.mjs")],
        input=json.dumps(filed), capture_output=True, text=True, check=True).stdout)
    for case, got in zip(filed[:2], notes[:2]):
        assert got["quoted"] == case["title"], (
            f"{case['typed']}: the fold holds {got['quoted']!r} and not PubChem's title")
        assert case["title"] not in got["text"], (
            f"{case['typed']}: the title is back in the sentence, which is what grew it to five "
            f"lines: {got['text']!r}")
        assert len(got["text"]) < 110, (
            f"{case['typed']}: the line under the field is {len(got['text'])} characters and has "
            "to stay one sentence")
    assert notes[2]["quoted"] == "" and notes[2]["text"], (
        "a drug we hold needs no fold: its heading is ours and PubChem's filing name is trivia")
    assert notes[3] == {"text": "", "quoted": ""}, "case alone is not a renaming and folds nothing"

    # and the universe is read off the tables rather than typed, so it grows with them
    app = (WEB / "js/app.js").read_text()
    held = app[app.index("function heldNames"):]
    held = held[:held.index("\n}\n")]
    for source in ("cyp?.rows", "cyp?.transporters", "pdTable?.known"):
        assert source in held, f"{source} is not in the name universe, so part of the Lab is missing"
    assert "eu" not in held.lower().replace("return", ""), (
        "the EU table is fetched only when a name cannot be placed, so reading it here would put "
        "a request on every ordinary visit")


def test_a_metal_only_stops_the_fold_when_the_parent_is_not_a_drug():
    """What separates lithium from sodium is not the atom, it is whether the parent is a drug.

    The rule of 29 December refused every fold that dropped a metal, which was right about
    carboplatin and wrong about ordinary salts: 17 of 28 real salt names drew flat, levothyroxine
    sodium, diclofenac sodium and atorvastatin calcium among them, trading a rare wrong picture
    for a common ugly one. **No formula only rule can separate them** and the data says so rather
    than an argument: atorvastatin calcium's parent has 66 carbons and the calcium is a spectator,
    lithium carbonate's parent has one carbon and the lithium is the drug, and carboplatin's has
    six and the platinum is the drug.

    So the question changed. Not "is the dropped atom a spectator", which nothing can answer, but
    **"is the parent itself a drug"**, which our own tables, `names.py` and the EU moieties answer
    between them. A counter ion leaves a drug behind; a coordination compound leaves a ligand.

    Measured over 28 salt names through the live endpoint: **11 of the 17 that drew flat now
    fold**, every hydrochloride is unchanged, and the six that stay flat are the ones where the
    metal is the drug (lithium carbonate, sodium bicarbonate, lanthanum carbonate, ferrous
    fumarate) or where there is no single molecule to draw (carboplatin, gadobutrol).

    **And folding is still never silent.** The parent is named in the line under the field either
    way, because the heading may be the word that was typed and then nothing else on screen says
    which substance the picture is of.

    Reaches: the shipped `findCompound`, with the network faked rather than the decision
    reimplemented. Does not reach: whether PubChem still returns these parents, which the live
    run covers, or what the heading then says.
    """
    def record(cid, title, formula):
        return {"CID": cid, "Title": title, "MolecularFormula": formula, "ConformerCount3D": 1}

    cases = [
        # the counter ion comes off and a drug is left, so the fold stands
        ({"typed": "sodium valproate", "whole": 16760703, "parent": 3121,
          "records": {"16760703": record(16760703, "Sodium valproate", "C8H15NaO2"),
                      "3121": record(3121, "Valproic Acid", "C8H16O2")},
          "drugs": ["valproic acid"]},
         {"cid": 3121, "kept": False, "dropped": ["Na"], "ourName": "valproic acid"}),
        # the same shape through names.py, which is why thyroxine and leucovorin are in it
        ({"typed": "levothyroxine sodium", "whole": 23672436, "parent": 5819,
          "records": {"23672436": record(23672436, "Levothyroxine sodium", "C15H10I4NNaO4"),
                      "5819": record(5819, "Thyroxine", "C15H11I4NO4")},
          "drugs": ["thyroxine"]},
         {"cid": 5819, "kept": False, "dropped": ["Na"]}),
        # the ligand of a coordination compound is not a drug, so the whole record is drawn
        ({"typed": "carboplatin", "whole": 426756, "parent": 2568,
          "records": {"426756": record(426756, "carboplatin", "C6H12N2O4Pt"),
                      "2568": record(2568, "1,1-Cyclobutanedicarboxylic acid", "C6H8O4")},
          "drugs": ["valproic acid", "verapamil"]},
         {"cid": 426756, "kept": True, "dropped": ["N", "Pt"], "ourName": ""}),
        # carbonic acid is not a drug, and the two drugs it would have stood in for are different
        ({"typed": "lithium carbonate", "whole": 11125, "parent": 767,
          "records": {"11125": record(11125, "Lithium carbonate", "CLi2O3"),
                      "767": record(767, "Carbonic Acid", "CH2O3")},
          "drugs": []},
         {"cid": 11125, "kept": True, "dropped": ["Li"]}),
        # a non metal never needed the gate and must not start needing it
        ({"typed": "verapamil hydrochloride", "whole": 62969, "parent": 2520,
          "records": {"62969": record(62969, "Verapamil hydrochloride", "C27H39ClN2O4"),
                      "2520": record(2520, "Verapamil", "C27H38N2O4")},
          "drugs": []},
         {"cid": 2520, "kept": False, "dropped": ["Cl"]}),
    ]
    out = json.loads(subprocess.run(
        ["node", str(config.ROOT / "tests" / "salt_check.mjs")],
        input=json.dumps([c for c, _ in cases]),
        capture_output=True, text=True, check=True).stdout)
    for (case, want), got in zip(cases, out):
        for field, value in want.items():
            assert got[field] == value, f"{case['typed']}: {field} was {got[field]!r}, wanted {value!r}"

    # with no gate supplied nothing is rescued, so the caller is what widened this and not the
    # module: a page that forgets to pass the predicate gets the old conservative answer
    ungated = json.loads(subprocess.run(
        ["node", str(config.ROOT / "tests" / "salt_check.mjs")],
        input=json.dumps([{**cases[0][0], "gate": False}]),
        capture_output=True, text=True, check=True).stdout)
    assert ungated[0]["cid"] == 16760703, "with no gate a metal fold must still be refused"

    # and the heading follows the picture: where the parent is drawn it is named by the gate that
    # let it through, because the typed word named the salt and the formula on screen has no
    # sodium in it. Sodium valproate over C8H16O2 is the app contradicting itself in two lines
    assert out[0]["ourName"] == "valproic acid", (
        "a folded parent must come back with the name we hold it under")
    assert out[2]["ourName"] == "" and out[3]["ourName"] == "", (
        "a record drawn whole is the thing that was typed, so the gate names nothing")

    # the parent is named whichever way it goes, because silence about the substance is the one
    # thing this whole rule exists to prevent
    notes = json.loads(subprocess.run(
        ["node", str(config.ROOT / "tests" / "rename_check.mjs")],
        input=json.dumps([
            {"typed": "sodium valproate", "title": "Valproic Acid", "shown": "sodium valproate",
             "substance": {"dropped": ["Na"], "metals": ["Na"], "kept": False,
                           "parentTitle": "Valproic Acid"}},
            {"typed": "carboplatin", "title": "carboplatin", "shown": "carboplatin",
             "substance": {"dropped": ["N", "Pt"], "metals": ["Pt"], "kept": True,
                           "parentTitle": "1,1-Cyclobutanedicarboxylic acid"}},
        ]), capture_output=True, text=True, check=True).stdout)
    assert "Valproic Acid" in notes[0]["text"] and "no sodium in it" in notes[0]["text"], notes[0]
    assert "1,1-Cyclobutanedicarboxylic acid" in notes[1]["text"], notes[1]
    assert "whole record is drawn" in notes[1]["text"]
    assert "whole record is drawn" not in notes[0]["text"]


def test_the_salt_words_are_the_same_list_in_the_browser_as_in_the_pipeline():
    """Two copies of a word list is fine. Two copies with nothing comparing them is how the atom
    fallback colours rotted, so this reads both files.

    `scripts/update_ema_products.py` folds EMA's extract to moieties when the table is built, and
    `web/js/eu.js` folds a name the browser is holding. They have to agree or a salt the table
    dropped is a salt the browser cannot strip, and the parent drug rule silently narrows.
    """
    script = (config.ROOT / "scripts" / "update_ema_products.py").read_text()
    js = (WEB / "js" / "eu.js").read_text()

    def python_list(name):
        body = script.split(f"{name} = ", 1)[1]
        quote = '"""' if body.startswith('"""') else '["'
        end = body.index('"""', 3) if quote == '"""' else body.index("]")
        return set(body[len(quote) if quote == '"""' else 1:end].replace('"', "").replace(",", " ").split())

    def js_set(name):
        body = js.split(f"export const {name} = new Set(`", 1)[1]
        return set(body[:body.index("`")].split())

    for py_name, js_name in (("SALTS", "SALT_WORDS"), ("TRIM", "HYDRATE_WORDS")):
        mine, theirs = js_set(js_name), python_list(py_name)
        assert mine == theirs, (
            f"{js_name} and {py_name} disagree: only in the browser {sorted(mine - theirs)}, "
            f"only in the pipeline {sorted(theirs - mine)}")
        assert len(mine) > 15, f"{js_name} parsed to {len(mine)} words, so the reader is broken"

    # and the two have to fold the same way, not merely hold the same words. Both ends, because
    # EMA writes verapamil hydrochloride and sodium valproate and they are one substance each
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "ema", config.ROOT / "scripts" / "update_ema_products.py")
    ema = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ema)
    names = ["sodium valproate", "Verapamil Hydrochloride", "valproic acid", "calcium",
             "levothyroxine sodium", "amoxicillin trihydrate", "esomeprazole magnesium",
             "carbonic acid", "1,1-Cyclobutanedicarboxylic acid"]
    folded = json.loads(subprocess.run(
        ["node", "--input-type=module", "-e",
         'import {foldSalts} from "./web/js/eu.js";'
         "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(foldSalts)));",
         json.dumps(names)],
        cwd=config.ROOT, capture_output=True, text=True, check=True).stdout)
    for name, mine in zip(names, folded):
        assert mine == ema.fold(name.lower()), (
            f"{name!r}: the browser folds to {mine!r} and the pipeline to {ema.fold(name.lower())!r}")
    assert folded[0] == "valproate", "a leading salt word is not being folded off"
    assert folded[3] == "calcium", "a name that is only a salt word must survive folding"


def test_a_token_is_never_read_to_answer_a_question_it_does_not_hold():
    """A value used as a proxy for something it is not is a bug waiting on an unrelated edit, and
    it has now happened five times in five different files.

    The shape is always the same: **the thing being decided has no name**, so the nearest value
    that currently agrees with it gets borrowed. `glow` needed "is the page pale" and read
    `--heart-recede`, which agreed only while that tone happened to be a pale wash. The atom
    fallback needed "the colour of an element we hold no colour for" and read `--atom-cl`, which
    means chlorine, so platinum was drawn violet and labelled Chlorine. `--tag-text-on-cobalt`
    means "white, because cobalt is the one jewel dark ink cannot sit on" and was deciding "the
    text a tag needs".

    So this is the greppable half of that rule. **A token read to produce a boolean, inside a
    comparison or a conditional, is a proxy unless that token exists to answer that question.**
    `--page` does: it says what the page is, which is why `glow` and `farWall` both read it now
    and why that is one question asked once rather than one value doing two jobs.

    **It is a tripwire and not a proof.** It catches the habit in the shape it has already taken,
    a token literal in or beside a comparison, and a proxy computed three functions away is
    invisible to it. The rule above it in `docs/RULES.md` is the part that generalises.
    """
    # the tokens that exist to answer a question rather than to carry an answer
    QUESTIONS = {"--page"}
    READ = r"(?:token|tokenNumber|read|colourFor|getPropertyValue)"
    CMP = r"(?:[<>]=?|===|!==)"
    offenders = []
    for path in sorted((WEB / "js").rglob("*.js")):
        lines = [l.split("//")[0] for l in path.read_text().splitlines()]
        for i, code in enumerate(lines):
            for token in re.findall(rf'{READ}\(\s*"(--[a-z0-9-]+)"', code):
                if token in QUESTIONS:
                    continue
                # the read itself compared, as in read("--x") > 0.5
                direct = re.search(rf'{READ}\(\s*"{re.escape(token)}"[^()]*\)\s*{CMP}', code)
                # or bound to a name that is then the operand, which is the shape glow had
                held = re.match(r"\s*(?:const|let)\s+([A-Za-z_$][\w$]*)\s*=", code)
                via = None
                if held:
                    n = re.escape(held.group(1))
                    window = " ".join(lines[i:i + 6])
                    via = re.search(rf"(?:\b\w+\(\s*{n}\s*\)|\b{n}\b)\s*{CMP}", window) \
                        or re.search(rf"\.test\(\s*{n}\s*\)", window)
                if direct or via:
                    offenders.append(f"{path.relative_to(WEB)}:{i + 1} reads {token} to decide something")
    assert not offenders, (
        "a token is being read to decide something it does not name:\n  " + "\n  ".join(offenders)
        + "\n\nIf you can write the token's meaning as two sentences, it is two tokens. Name the "
          "real question, give it its own token, and read that everywhere.")


def test_everything_derived_from_gtopdb_stays_in_its_own_files():
    """Their database is ODbL and their contents CC BY-SA 4.0, so share alike only stays off the
    rest of this repo while every file derived from them is separable and labelled.

    Two halves, and the second is the one that would rot quietly. **Nothing of theirs is written
    into a file that holds anybody else's rows**, which this checks by reading every data file and
    failing if their source name appears outside their own folder. And **the folder says what it
    is**, because a separable file nobody can tell apart from the rest is not separable to a
    person reading the repo.

    Reaches: every CSV in data/. Does not reach: whether their licence still says this, which is a
    thing to re-read rather than to test.
    """
    gtopdb = "Guide to PHARMACOLOGY"
    for path in sorted((config.DATA_DIR).rglob("*.csv")):
        text = path.read_text(encoding="utf-8")
        if gtopdb not in text:
            continue
        if path.parent.name == "gtopdb":
            continue
        # our own adjudication may name them, because saying which source we overruled is the
        # whole content of that file and none of their data is in it
        assert path.name == "source_conflicts.csv", (
            f"{path.relative_to(config.ROOT)} holds Guide to Pharmacology rows outside "
            "data/gtopdb/, which is how share alike spreads into the rest of the repo")

    readme = config.GTOPDB_TARGET_TABLE.parent / "README.md"
    assert readme.exists(), "data/gtopdb/ has no README saying whose data it is"
    words = readme.read_text(encoding="utf-8")
    for must in ("CC BY-SA 4.0", "Open Database Licence", "guidetopharmacology.org"):
        assert must in words, f"the folder's README does not name {must}"

    # and the app says it too, on the page it links to from every group
    page = (config.ROOT / "docs" / "PD_TARGETS.md").read_text(encoding="utf-8")
    for must in ("CC BY-SA 4.0", "Guide to PHARMACOLOGY", "guidetopharmacology.org"):
        assert must in page, f"the generated target page does not name {must}"
