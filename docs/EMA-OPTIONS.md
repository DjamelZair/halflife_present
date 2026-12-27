# Open-EMA and EMA, assessed and not built

Written 27 December 2026. Nothing here is wired into the app. Everything below was measured against
the live API today, not read off their documentation.

**One correction up front.** The Open-EMA MCP server is not in this session, whatever was added did
not arrive. Everything here came from the REST API with `curl` and the honest user agent, which is
the interface the pipeline would use anyway.

## What Open-EMA actually is, today

`https://api.open-ema.org`, OpenAPI at `/openapi.json`, version 0.0.0, no auth. Snapshot generated
**2026-12-27 13:54 UTC**, so it is live rather than a stale dump. Seventeen entities behind one
generic shape: `/v1/{entity}`, `/v1/{entity}/{id}`, `/v1/{entity}/_mapping`, plus
`/v1/documents/{id}/text`. Query with `q=` for full text and `query.<field>=` for a field. `limit`,
`size` and `per_page` are all rejected; paging is `nextPageToken`.

| collection | records | documents | with text |
|---|---:|---:|---:|
| authorised_products | 113,929 | 0 | 0 |
| medicines (EPAR) | 2,778 | 26,844 | 26,841 |
| news | 3,828 | 1,705 | 1,705 |
| psusas | 2,779 | 3,536 | 3,536 |
| referrals | 593 | 2,907 | 2,907 |
| **dhpcs** | **177** | **181** | **181** |
| **medicineShortages** | **87** | **20** | **20** |

**Licence, and it is easier than GtoPdb's.** Every response carries an `attribution` block: EMA as
the source, "reproduction authorised provided the source is acknowledged", and the Open-EMA
compilation under **CC BY 4.0**. CC BY is not share-alike, so unlike the Guide to Pharmacology this
would **not** need its files kept apart to stop a licence spreading. Attribution, not quarantine.
Their block also says in their own words that they are "not affiliated with or endorsed by the EMA
or the EU", which settles how we would have to name them: both, always.

---

## 1. The universe boundary, Article 57

**Feasible, and it does what you want.** `authorised_products` holds **113,929** records, which is
your figure exactly. One record per product name plus active substance plus marketing-authorisation
holder, carrying `countries`, `routes`, and `authorisation_type` separating centralised from
**nationally authorised** products, which is the part our two American sources cannot see at all.

**Two corrections to this file, written 27 December 2026 after building the thing it compares
against.** The entity is `authorised_products` with an underscore, not camelCase, which is how
this file first recorded it and is the kind of error that costs an hour to a reader who trusts a
document. And `pageSize` caps at **100**, while `facet` and `aggregate` are not parameters
Open-EMA knows, which together are what turned 113,929 records into 1,140 paged requests and
decided the whole question in favour of EMA's own spreadsheet.

The join key is `substance_keys`, which EMA's extract folds to the active moiety so salts collapse
onto their parent. Tested today, `query.substance_keys=`:

| drug | products | reading |
|---|---:|---|
| domperidone | 91 | authorised across the EEA, nationally |
| carvedilol | 140 | the drug CLAUDE.md names as a GtoPdb win |
| cinnarizine | 73 | the one the ATC gate catches for free |
| chlorpromazine | 24 | old, nationally authorised |
| **debrisoquine** | **0** | **not an EU medicine at all** |

That last row is the interesting one. Debrisoquine is in our tables as a probe drug and Open-EMA
says it is authorised nowhere in the EEA, which is a true and useful distinction we currently
cannot draw.

**What it would take.** Almost exactly the shape of `scripts/update_atc.py`: a hand-run script
walking our drug list, a new reference CSV keyed on our name with the substance key, product count,
whether any authorisation is centralised, and the extract date; then one field on the Lab's drug
record and one sentence. Perhaps a day. It needs no new runtime dependency because the table would
be committed, which also answers the third-party-in-the-nightly-path risk: nothing queries them at
3 a.m.

**What it must not become, and this is the part I will not decide.** "Authorised in Europe and our
clearance sources do not cover it" is a statement about a marketing authorisation. It is **not**
evidence that an interaction exists. Printed next to a silence it will be read as "so there might
be something here", which is a pharmacological claim we would not have made. The wording has to
carry that weight and the wording is yours.

**Two caveats EMA flags itself.** The public extract has no identifier and omits strength,
pharmaceutical form and authorisation number, so products differing only in those are merged and
counted in `source_row_count`. And it is a product list, not a substance list, so "91 products" is
not "91 countries": domperidone's first record is one product in Northern Ireland alone.

**It has no ATC field.** Worth stating plainly: even if the ATC hole had still been open, this
dataset could not have filled it.

---

## 2. DHPCs, and they are the best thing here

**177 records, 181 documents, 100% with text.** Fields: `name_of_medicine`, `active_substance`,
`dhpc_types`, `regulatory_outcome`, `atc_codes` (19 of 25 on the page I read), `therapeutic_areas`,
`dissemination_date`, the letter's `url`, and a link to the referral whose outcome it reports.

Recent ones, newest first: Respreeza 2026-11-04 (quality defect), Caelyx pegylated liposomal
2026-10-30 (quality defect), Ocrevus 2026-10-08 (adverse event), Jentadueto 2026-08-20, Litfulo
2026-08-10, desogestrel/etonogestrel 2026-08-06, Vyvgart 2026-07-23, Tavneos 2026-07-16 (Article 20
referral).

**Currency: about two a month.** Newest is eight weeks old, which is the dataset being faithful
rather than stale, because DHPCs genuinely are that rare.

**Could it feed a lane? Not its own one, and it should not have one.** Two a month would leave a
DHPC lane empty most mornings. But the app already has exactly the right pattern for a rare urgent
item: *"A Lareb signal not shown before always takes one of the two Clinic slots."* A DHPC is the
same kind of object, from the same kind of body, aimed at precisely this reader. It should
pre-empt a slot when it is new and be invisible otherwise.

**This is the recommendation of the three.** It is genuinely daily life for a hospital pharmacist,
it is in none of our sources, it is small, dated, named and linkable, and it needs no prose parsing
because the metadata already says what kind of letter it is.

**One filter required:** the entity carries `species` and `atcvet_codes`, so it includes veterinary
DHPCs. Human only.

---

## 3. Medicine shortages, and I would not take it

**87 records, only 20 with documents.** Fields are usable: `medicine_affected`,
`supply_shortage_status`, `is_ongoing`, `inn_common_names`, `availability_of_alternatives`,
`start_of_shortage_date`, `expected_resolution`.

Two things make it the weakest of the three.

**It is a register, not a feed.** EMA keeps resolved shortages in it, the oldest first published in
2013, so anything built on it has to filter `is_ongoing` or it will announce a shortage that ended
years ago. Ten of the 25 on the first page are ongoing.

**And 87 EU-level shortages is not a Dutch hospital pharmacist's shortage list.** This register
covers centrally authorised products. What he actually works from is national: Farmanco and the
Meldpunt geneesmiddelentekorten en -defecten. Showing him EMA's 87 while calling it shortages would
be the same shape of error as the FDA table reading as a complete interaction list, and we have
already paid for that once.

If the shortage idea is worth anything it is worth it from a Dutch source, which is a different
piece of work. `medicine_affected` is also often a brand (Emend, Brevibloc, Azactam), so the INN
rule would have to go through `inn_common_names`.

---

## 4. EPAR document text, since you asked me to say so if I looked

I looked only far enough to confirm your description: 2,778 EPAR medicines, 26,844 documents,
99.99% with extracted text, reachable at `/v1/documents/{id}/text` with `document_chunks` for
passage search. SmPC sections 4.5 and 5.2 are in there.

**And I agree with your reasoning, including the part that stops it.** The inversion failure that
killed the openFDA label route was about parsing prose. It was fluvoxamine's label saying
"bradycardia with the coadministration of fluvoxamine and diltiazem", a kinetic interaction read as
a pharmacodynamic one, which is the exact confusion this project exists to prevent. None of that is
about which regulator wrote the sentence. **It widens coverage and not reliability**, and the SmPC
adds a second source of phrasing variation across 24 official languages for the same class of bug.

Not worth it, and not close.

---

## 5. If any of it lands

* **Cache it.** The same shape as `outputs/who_atc.json`: ask once, keep the answer, refresh by
  hand. Nothing in the nightly path should depend on a third party being up at 19:17.
* **Never through MCP.** Your November decision stands and the server is not even here.
* **Name both.** Open-EMA is not EMA and says so itself. Any provenance line carries EMA as the
  source of the content and Open-EMA as the compiler, with their `_provenance` block as the record.
* **Fallbacks exist** if the mirror goes away: their bulk snapshots and a Hugging Face dataset, so
  the dependency is recoverable rather than fatal.
