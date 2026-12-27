# Sources looked at and turned down

Written 27 December 2026. Every source here was checked live rather than taken from a
recommendation, because a source's reputation is not its licence and is not its schema. Each
entry says what it actually holds, what it costs, and the one reason it is not in the app.

The standing rule this file exists to serve: **everything in Halflife traces to a mechanism and a
paper**. A table that says Major without saying why replaces that with a judgement nobody can
check, and importing one would make us a worse G-Standaard instead of the thing we are.

## DDInter, and DDInter 2.0

* `http://ddinter.scbdd.com/download/`, paper in Nucleic Acids Research 2021, second version
  NAR 2025, 53(D1), D1356.
* **Real, open, and large**: 2,310 drugs and 302,516 DDI records in 2.0. No login. Eight CSVs by
  ATC first letter.
* **Licence: CC BY-NC-SA 4.0.** The terms page says "The DDInter data is made available under a
  Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International license", and adds that
  you may download content "for your own personal, non-commercial, informational or scholarly
  use". Non-commercial *and* share-alike, so it would need the same separate-files treatment the
  Guide to Pharmacology would have needed.
* **What a downloadable row actually holds, read off the file itself** and not off the paper:
  `DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level`. That is all five fields. `Level` is Minor,
  Moderate, Major or Unknown.
* **No mechanism. No citation. No management advice.** The download page does advertise
  "mechanism description, risk levels, management strategies, alternative medications", and the
  2.0 paper counts 8,398 mechanism descriptions, but those are on the website and not in the CSV.
  The downloadable row is a verdict and nothing else.
* Severity comes from a scale the explanation page attributes to DRUGDEX: Major is
  "life-threatening and/or require medical treatment or intervention", Moderate "may result in
  exacerbation of the disease", Minor "would limit the clinical effects". 2.0 says each entry was
  reviewed by at least two pharmacists with a third resolving disagreements.
* **Turned down, and the licence is not the reason.** A row that says Major with no mechanism and
  no paper is exactly the thing this project refuses: it cannot be checked, it cannot be argued
  with, and it would sit beside findings that can be. The evidence hierarchy has no tier for it.
  It is not tier 1, which is a regulator's own table; not tier 3, which is a curated mechanism;
  and not tier 5, which is a paper. It is a verdict, and nothing in the app is a verdict.
* **If it were ever reconsidered**, the only interesting part is the website's mechanism
  categories (Absorption, Distribution, Metabolism, Excretion, Synergy, Antagonism, Others and
  Unknown), which are a shape we could stand behind. They are not in the download, so taking them
  would mean scraping the site, which is the thing we already said no to for the commercial
  checker. So it stays no.

## RxNav's interaction API

* **Gone.** NLM discontinued the RxNav drug-drug interaction API and the Interactions tab on
  2 January 2024. Only the interaction features went; RxNorm name normalisation and the rest of
  RxNav are still running monthly, and we already use RxClass and RxNorm for ATC.
* It drew on the NLM's own high-priority EHR interaction list, CredibleMeds' torsades list and
  DrugBank's interaction set, so even while it lived it was a compiler of other people's
  verdicts, which is the same objection as DDInter plus a dead endpoint.

## DrugBank Open Data

* The free tier is two files: **DrugBank Vocabulary** (identifiers, names and synonyms) and
  **DrugBank Structures** (structures, names and synonyms). CC0, public domain, commercial use
  allowed.
* **No interactions.** Nothing in the Open Data tier carries them. The page's other datasets, the
  complete database and the external links included, are CC BY-NC.
* So Open Data is a name dictionary, and we already have one that is better suited:
  `halflife/names.py` plus `resolve.nameCandidates` plus EMA's Article 57 moieties. Nothing to
  take.
* Note for whoever looks next: on 27 December 2026 every academic DrugBank download reads
  "Temporarily unavailable", with a notice that distribution is being changed.

## The G-Standaard, for the about page

Three facts were to be confirmed before they go on a public page. Two are confirmed and **one is
not**, so the third must not be written down as fact.

* **Commercial licence: confirmed.** Z-Index's cost overview for 2026 lists G-Standaard flex at
  €5,232 excluding VAT, a one-off test file at €704, and the full G-Standaard download as "op
  aanvraag". The licence terms make the right of use conditional on "volledige en tijdige
  betaling", with subscriptions running per calendar year.
* **Not redistributable: confirmed.** The licence grants "een niet-overdraagbaar en
  niet-exclusief gebruiksrecht", supply to third parties "mag slechts geschieden aan
  Eindgebruikers", intellectual property and database rights "berusten bij Z-Index", and there is
  a €5,000 fine for making it available to unauthorised third parties. Z-Index's own homepage
  says it does not supply the G-Standaard to consultancies, patients or healthcare consumers.
* **"Z-Index under the KNMP": NOT confirmed.** No page on either site states an ownership or
  parent relationship. What they state is a division of labour: the KNMP's Geneesmiddel
  Informatie Centrum is responsible for the pharmaceutical and pharmacotherapeutic information
  and the medication monitoring in the G-Standaard, and Z-Index is responsible for prices,
  regulation and logistics and publishes it monthly. Z-Index describes itself as "een onpartijdige
  en dienende organisatie" and a Trusted Third Party, and its licence terms identify it only as
  "Z-Index B.V., gevestigd te 's-Gravenhage", KvK Haaglanden 27177027.
  **Settling it needs the KvK register or a KNMP annual report, not a website.** Until then the
  safe sentence on a public page is the division of labour, which is documented, rather than the
  ownership, which is not.
* What the G-Standaard holds on interactions: the Farmacotherapie page lists
  "Geneesmiddelinteracties" as a medisch-farmaceutische beslisregel category rather than classic
  medication monitoring, and says most kinds of medication monitoring also carry a concrete
  handling advice. Whether the interaction category carries a severity scale is **not** stated on
  the pages read, so do not claim one.
