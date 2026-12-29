# CLAUDE.md, handoff for Claude Code

## What this is
Halflife, a Christmas 2026 present for a hospital pharmacist in the Netherlands. He gets a push every
morning, opens a web app with three news cards, a 3D molecule and an interaction lab.
The person building it (the repo owner) wants the **easiest version** first.

## What the app rests on

Every claim on screen, and where it comes from. Written 27 December 2026, because it had to be
reconstructed from the commit history once and nobody should have to do that again. The next
section says what a *kind* of source is allowed to do; this one says which actual sources feed
which part of the app.

| What the screen says | What it rests on | File |
|---|---|---|
| **Clearance**, the PK side: who is a substrate, inhibitor or inducer, and the ICH M12 ratio | **FDA's own interaction tables** and **FDA's own labels** through openFDA. Both American, which is the geographic bound the whole app admits to | `data/cyp_reference.csv`, `data/transporter_reference.csv`, `scripts/update_fda_tables.py`, `web/js/label-interactions.js` |
| **Body effects**, the PD side: two drugs pushing the same way | **ChEMBL** mechanisms of action, mapped onto **our own hand-checked effect table with a published paper on every row**, through three gates: direction, tissue, and a label gate for QT and for conduction | `data/pd_targets.csv`, `data/target_aliases.csv`, `data/target_effects.csv`, `data/qt_labels.csv`, `data/conduction_labels.csv`, `data/tissue_access.csv` |
| **ATC codes**, used as a gate and never printed as an argument | **ChEMBL, then EMA, then the WHO index, then NLM** (RxClass for the class, RxNorm for the code), in that order | `data/atc_reference.csv`, `molecules/who_atc.py`, `scripts/update_atc.py` |
| **The molecule**: structure, properties, what it is used for, how it works | **PubChem** for the structure and properties, then **ChEMBL, EMA, FDA's novel approvals table and the openFDA label** for the words, with a **web search of trusted domains** as the last fallback for a gap | `molecules/drug_info.py`, `web/js/lookup.js`, `molecules/web_search.py` |
| **The three morning cards** | **PubMed, bioRxiv, medRxiv, ClinicalTrials.gov, Lareb** for Clinic, **EMA and FDA** for Discovery, **EUDA through the HRB library** for the toxicology lane | `sources/` |
| **"X is authorised in the EU"**, in the one place we have never heard of a drug | **EMA's Article 57 extract**, folded to active moieties. **Coverage only, never evidence**: it says something about us and nothing about the drug, and it never appears beside a finding or a silence | `data/eu_authorised.csv`, `web/js/eu.js` |
| **Body effects**, the second curated source beside ChEMBL | **The Guide to Pharmacology**, crawled by target, approved human primary interactions only, never a binding number. Additive and never a replacement. Named on every row it is behind | `data/gtopdb/`, `scripts/update_pd_targets.py --source gtopdb`, `data/source_conflicts.csv` |

Two things that are deliberately not in that table.

* **No paid API and no language model at runtime.** Mistral 7B words the cards when the nightly
  job can reach it and the plain rules do it when it cannot. Nothing in the browser calls a model.
* **No interaction compiler, ever.** DDInter, RxNav's interaction API and DrugBank's interaction
  set were each looked at and turned down, and the licence was never the reason: a row that says
  Major without saying why cannot be checked, which is the one thing everything else here can be.
  `docs/SOURCES-ASSESSED.md` has what each one actually holds.

## The evidence hierarchy

What a source is allowed to do, highest first. Written 27 December 2026, after checking it against
the code rather than tidying it up on paper. The three places the code does not follow a neat
reading are at the bottom, and they are deliberate.

1. **A regulator's own structured table.** FDA's drug interaction tables, in
   `data/cyp_reference.csv` and `data/transporter_reference.csv`. **This is the only tier that may
   carry a number.** Every quantitative thing in the app, which is the ICH M12 ratio and nothing
   else, rests on it. It is authoritative and it is narrow: clinical index drugs, not everything a
   CYP clears, which is why `cyp.victimless()` exists and why the boundary sentence does.
2. **A regulator's own prose, quoted.** The label, through openFDA. It may widen the **qualitative**
   answer and it may admit a drug to a clinical group. **It never quantifies.** It appears as a
   quote with the regulator named, brand name intact, because editing a quote is worse than showing
   a brand.
3. **A curated mechanism database.** ChEMBL, and the Guide to Pharmacology beside it. Mechanism of
   action only, **never a binding assay**, because a drug binds things in a plate it never touches
   at a dose. It says which target and which direction. It never carries a clinical claim alone and
   it never carries a number. Two of them disagreeing stops the update rather than unioning.
4. **A classification.** WHO's ATC. **Used as a gate and never as words on screen.** A code decides
   whether a drug is inside a row's evidence, and the app never prints the code as an argument.
5. **Primary literature.** The paper each row in `data/target_effects.csv` rests on. It admits
   nobody and refuses nobody by itself. **It defines what the row claims**, and therefore the
   boundary of the group the row creates, which is what the tissue gate enforces.
6. **A web snippet.** Trusted domains, one whole sentence, quoted with its source and link. It may
   only fill a gap in prose about a molecule **already chosen**, and `pipeline.completeness` is
   computed before `web_search.fill` runs, so it cannot reach any decision at all.

**Three places the code does not read as tidily as that, on purpose.**

* **Tier 2 does not uniformly outrank tier 3, and must not be made to.** The QT group is label
  required: a hERG annotation never admits anybody, because hERG assays throw false positives and
  verapamil is the standing proof. The conduction group is target **or** label, either alone,
  because blockade at the sinus and AV node is textbook rather than contested. Same two tiers,
  opposite wiring, per group. Harmonising either way breaks one of them: see
  `test_the_two_label_gates_are_opposite_shapes_and_the_reason_is_written_down`.
* **The tissue gate's default flips with the kind of evidence.** On the ATC gated row, no code means
  no claim, because being let in by default is how amlodipine got in. On the four brain rows, no
  exclusion row means the claim stands, because defaulting out would empty them. One gate, opposite
  defaults, and the weaker half says in words that it is weaker.
* **Tier 5 is the highest authority on meaning and has no vote on membership.** It is not above or
  below the others in the usual sense. The others decide who is in; the paper decides what being in
  says, and therefore who should never have been considered.

* **"Never a number on a PD finding" needed a sharper edge than it had, and the code already has
  it.** The D2 row's `claim` column reads "about 65 to 70% occupancy for the antipsychotic effect
  and up to about 80% before extrapyramidal symptoms", and `lab-pd.js` prints it. Read as an
  absolute, the rule says that is a breach. It is not, and the distinction is the one worth keeping:
  **no number may ever describe the interaction, and a number may describe the evidence**, inside
  the provenance layer, with its source beside it. The occupancy window is what PET measured in
  people; it says nothing about what two drugs do to each other. The `says` column, which is the
  sentence printed as the claim itself, carries no number anywhere and must not start.
  `test_the_body_side_never_puts_a_number_on_the_finding_itself`.

**The one rule that does not bend:** a tier may never borrow the powers of the one above it. No
number about an interaction comes from anywhere but tier 1. No clinical claim rests on tier 3
alone. Nothing on screen is sourced to tier 6 without saying so.

**And the rule about numbers, in the words it was finally settled in on 27 December 2026:**

> No number may describe the interaction. A number may describe the evidence, in the provenance
> layer, with its source.

That is the whole of it, and it is sharper than "never a number on a PD finding", which was the
earlier wording and which the D2 row already broke. An occupancy window measured by PET in people
describes the evidence and belongs with its paper. A percentage, a fold or a ratio attached to
what two drugs do to each other describes the interaction and there is no source for it, which is
why there is never a combined three way ratio and never a number on a body finding.

## Decisions already made
* English interface, but **always European generic names (INN)**: rifampicin, paracetamol, ciclosporin.
  Never US names, never brand names. `halflife/names.py` maps the known US names.
* **No Claude, no paid api at runtime** (decided 16 November 2026). `rank.py` picks the three cards by keywords, deterministic.
  Mistral 7B (`mistral:7b-instruct-v0.3-q4_K_M`, digest pinned in `halflife/llm/mistral.py`, through Ollama) then words each card:
  a shorter headline, a why line and a PK or PD hook, from that card's abstract only (`summarise/mistral_cards.py`, prompt in
  `prompts/card.txt`). Every answer is checked against the item's own text: a number, abbreviation, drug or patient group the source
  doesn't have, a lost patient group, or an empty phrase, and that field stays plain. No Ollama, wrong weights or too slow
  (`config.MISTRAL_BUDGET_SECONDS`): plain mode, the brief never waits on the model. The nightly job runs Ollama 0.11.4 on the runner,
  weights in the actions cache; `outputs/llm_calls.jsonl` logs hashes, timings and token counts, never text. Tests use a fake Ollama.
* Push via **ntfy** (no account, secret topic). No Telegram. Sent the evening before with the `At` header (`halflife/schedule.py`), because GitHub cron can start hours late.
* **An alert for the builder never goes to the phone it is about** (29 December 2026,
  `admin.admin_topic`). `config.ADMIN_NTFY_TOPIC`'s own comment has read "never the topic he
  subscribes to" since the day it was written, and nothing checked it. Both secrets held the same
  value, so **every admin alert had been going to the pharmacist**, and the dead man alarm, whose
  text is "No Halflife run has finished for two days. Check GitHub Actions", was sitting in his
  queue scheduled for 05:04 on New Year's Eve.
  **Found by arithmetic, not by the suite.** The alarm is armed `NO_RUN_ALARM_HOURS` after a run
  ends; the brief job ended 02:04 UTC and the queued alarm read 04:04 two days later, which is 50
  hours to the minute. Nothing else arms that message, and it was on his topic, so the two secrets
  are one secret.
  **No alert is better than an alert on his phone**, so the guard returns an empty topic and falls
  into the path an unset topic already takes: it logs an error and sends nothing. **It deliberately
  does not raise**, because an exception inside the nightly job would turn a routing mistake into a
  failed run, which is worse and would alert nobody either.
  **The cost is stated rather than hidden: while the two secrets are equal there are no admin
  alerts at all**, which is the trade, and it is the right one only because it is loud in the log
  and fixed by changing one secret.
  **One consequence to know about.** The guard also stops the alarm being *cancelled*, because
  cancelling is a write to his topic too. So an alarm already queued when the secrets were equal is
  orphaned and will fire unless it is deleted by hand.
  `test_an_alert_for_the_builder_never_goes_to_the_phone_it_is_about`, broken four ways.
* Alerts for the builder go to a separate ntfy topic, secret `ADMIN_NTFY_TOPIC`: a source error, zero items from a
  source that normally has some (`config.ZERO_IS_NORMAL`, `config.QUIET_SOURCES`), the same two days running, a failed job, and an alarm scheduled on ntfy two
  days ahead that every run cancels and sets again (`notify/admin.py`), so it fires when the runs stop for any reason.
* `outputs/source_history.csv` holds the items per source per day (`source_log.py`), the overview figure shows it.
* Topic tags go by the title, the opening sentences only count for terms that name a topic outright (`topics.py`).
  Headlines never drop population words, even when that makes them longer (`summarise/headline.py`).
* Both reference tables come from the one FDA page and the one parser, never typed in by hand (decided 19 December
  2026, after `data/cyp_reference.csv` turned out to be a truncated copy whose moderate CYP3A inhibitors stopped at
  isavuconazole, so verapamil and fluconazole were simply missing). `scripts/update_fda_tables.py` rebuilds
  `data/cyp_reference.csv` and `data/transporter_reference.csv` together, run by hand, `--dry-run` to see the diff
  first. The role of a row is the column it sits in, never the words in the cell, because FDA's wording wanders
  ("moderate sensitive", "moderately sensitive", "moderate"). The script checks itself: it counts FDA's non-empty
  cells without the cell parser and stops if the parser lost rows, and it flags any list ending early in the alphabet,
  which is what a truncated copy looks like. FDA's weak inhibitors and inducers are in the table because a pharmacist
  wants to see them, but a weak role never makes a finding (`cyp.WEAK_ROLES`). After a rebuild run
  `python scripts/build_lab_structures.py`, every drug needs its bead.
* Transporters (P-gp, BCRP, OATP1B1/1B3, OAT1/3, OCT2, MATE) come from that page too, all of them, in
  `data/transporter_reference.csv`. A transporter or enzyme name it does not know stops the update, and so does a changed footnote: a
  few facts are only in footnotes (selexipag, the pro-drugs of tenofovir, adefovir and oseltamivir). They count for the Lab and the interaction of the day. The static model covers enzymes,
  so a pair linked only by a transporter gets no ratio. FDA footnotes stay, like rifampicin as a single dose.
* The molecule section says why it is there (`molecule.reason` in brief.json): the Discovery card, today's interaction
  or the FDA table. `molecules/drug_info.py`: ATC from ChEMBL then EMA, "used for" from the Overview on EMA's page, then
  EMA's indication, then FDA's Novel Drug Approvals table (`fda_novel.approved_use`, full wording, three years back, counts as structured), then the openFDA label, mechanism from ChEMBL then the openFDA label. A label
  that opens with an unknown mechanism shows "Mechanism not fully understood (FDA label)". A Discovery drug with a structure and at
  least 2 of the 3 fields is the molecule. Otherwise the most complete of today's drugs, the FDA table only gets a look when that one is sparse.
  No text of our own, brand names swapped for the INN.
* **A name that changes under a search says so, and never invents the reason** (27 December
  2026, `renameNote` in `web/js/lookup.js`). The lookup field has always rewritten itself to
  PubChem's name, which is also how a salt becomes its parent and a US name becomes the INN, and
  nothing said why. A field that quietly rewrites itself is the oseltamivir bug wearing a
  friendly face. One rule in one function, two tiers. **Where the reason is ours we give it**:
  the EU spelling we searched with, and our own names table ("Showing paracetamol, the European
  name for acetaminophen, which is the record PubChem returned for tylenol"). **Where it is not,
  we name both ends and say who did it**, because the lookup asks PubChem for the parent compound
  with `cids_type=parent`, so a salt is folded before we ever see it: from here a salt folding and
  a brand name resolving are the same event, and choosing between them would be a claim of ours
  with nothing under it. It stays silent when only the case changed, because that is not a
  renaming. `test_a_name_that_changes_under_a_search_says_so_and_never_invents_the_reason`.
  **The gap it made visible is now closed, and the measurement is why** (29 December 2026, see
  the entry below on the heading). `cyclosporine` used to show **Cyclosporin A**. This note said
  to measure before adding an entry to `halflife/names.py`, because one mapping for one drug is
  the hand fixed special case this project does not do. The measurement found **23** drugs, not
  one, which killed the idea of an entry and produced a rule instead.
* **A metal only stops the fold when the parent is not a drug** (29 December 2026,
  `lookup.findCompound`'s `knownDrug` gate, `parentIsADrug` in `web/js/app.js`, `foldSalts` in
  `web/js/eu.js`). The rule written earlier the same day refused every fold that dropped a metal.
  That was right about carboplatin and wrong about ordinary salts, and the measurement that found
  it was asked for in this file: **17 of 28 real salt names drew flat**, levothyroxine sodium,
  diclofenac sodium, pantoprazole sodium, esomeprazole magnesium and atorvastatin calcium among
  them. That is a rare wrong picture traded for a common ugly one.
  **No formula only rule separates a drug metal from a spectator, and the data says so rather
  than an argument.** Atorvastatin calcium's parent has 66 carbons and the calcium is a
  spectator; lithium carbonate's parent has one carbon and the lithium is the drug; carboplatin's
  has six and the platinum is the drug. A counter ion list of Na, K, Ca and Mg would fix the
  common case and get sodium bicarbonate wrong, and it would be invented.
  **So the question changed rather than the answer.** Not "is the dropped atom a spectator",
  which nothing can answer, but **"is the parent itself a drug"**, which we can answer from what
  we already hold: our own tables, then `halflife/names.py`, then the 4,335 EU moieties. A
  counter ion leaves a drug behind and a coordination compound leaves a ligand. **The EU table is
  read only on this path**, which a typed name reaches only when a fold would drop a metal, so an
  ordinary visit still never fetches it.
  **Folding is still never silent.** The parent is named in the line under the field either way,
  because the heading may be the word that was typed and then nothing else on screen says which
  substance the picture is of.
  **Two entries went into `names.py`, and they are not the twenty-three this file refused.**
  `thyroxine` and `leucovorin` are the names PubChem files levothyroxine and folinic acid under,
  and that file exists for exactly that: other names for drugs we hold. The twenty-three were
  PubChem titles being adopted as our own, which is a different thing.
  **The salt word list is now in two languages on purpose**, `scripts/update_ema_products.py` and
  `web/js/eu.js`, because the table is folded at build time and a typed name is folded in the
  browser. Two copies with a test comparing them is fine; two copies without one is how the atom
  fallback colours rotted.
  `test_the_salt_words_are_the_same_list_in_the_browser_as_in_the_pipeline` compares the words
  **and the folding**, both ends.
  **Measured**, all 28 names through the shipped `findCompound` against live PubChem: **11 of the
  17 fold now**, every hydrochloride is unchanged, and the six that stay flat are the ones where
  the metal is the drug (lithium carbonate, sodium bicarbonate, lanthanum carbonate, ferrous
  fumarate) or where there is no single molecule to draw (carboplatin, gadobutrol). Six break
  tests, each red then green, including one proving that a caller which forgets the gate gets the
  old conservative answer.
  **Did not measure**: anything in the picker, which cannot reach this because the Lab's 381
  names are moieties and none loses an element to the fold; how the heading reads when the parent
  is in the EU list but not our tables, where it stays the typed word while the picture is the
  parent, which the note names but the heading does not; and a salt whose parent PubChem files
  under a third name we do not hold, which would draw flat and is the same shape as the two this
  closed.
  `test_a_metal_only_stops_the_fold_when_the_parent_is_not_a_drug`.

* **The heading is a name of ours, and PubChem's title is for matching only** (29 December 2026,
  `lookup.nameWeHold`, `lookup.displayName`, `heldNames` in `web/js/app.js`). A title says what a
  record is filed under. That is a different job from what this app calls a drug, and adopting it
  broke the oldest rule here on the Molecule screen's largest piece of text.
  **What was on screen.** `lopinavir and ritonavir` printed **Kaletra**, a brand name, as our own
  heading. `eltrombopag` printed **Chembl461101**. Six were raw IUPAC strings, glimepiride's
  running to 97 characters. `dexamfetamine` printed Dextroamphetamine, which is the US name the
  app exists to avoid.
  **Measured first, because this file said to.** 370 of the 381 drugs the Lab holds are in
  PubChem and **23 come back under a title that is not the INN**, none of them a mere
  capitalisation. That number is what settled it: 23 is too many for `names.py`, whose 62 hand
  written entries are the special case this project does not do, and it grows every time a table
  does.
  **So the rule, and it needs no new data.** Our own US to INN table first, because it is the one
  explicit mapping we hold. Then **every drug we have a row for**, which is the FDA tables plus
  the body side, 381 names already in the browser, keyed lowercase to our own spelling. That
  catches 21 of the 23 by itself and grows with the tables. The EU table is deliberately **not**
  in it: that one is fetched only when a name cannot be placed, and reading it here would put a
  request on every ordinary visit.
  **Where we hold the drug under no name at all, the heading is the word that was typed.** Not
  the title, because calling it ours would be the claim with nothing under it, and `renameNote`
  then says PubChem matched it and names what to, so nothing is swapped in silence. The one
  exception is a title that is the same word in another case, which is not a renaming.
  **Measured**: all 23 against live PubChem through the app's own code, every one now showing our
  name; `ciclosporin` among them, which closes the gap recorded above; and four break tests on
  the new test, each red then green. **Did not measure**: what the rest of the Molecule screen
  does with the name, which is `renderFdaRoles`, the Lab button and `structureFor`. The change
  should improve all three, because the name is now our table's own spelling rather than
  PubChem's, but that is reasoning and not a measurement.
  `test_the_heading_is_a_name_of_ours_and_never_pubchems_title`.

* **A quoted source string goes in the fold, never in the sentence** (29 December 2026,
  `renameNote` in `web/js/lookup.js`, `#lookup-filed` in `web/index.html`). The rule above says
  the heading is never PubChem's title, and that left the title to the line under the field. For
  carboplatin, which we hold under no name, that line read as five lines of which four were
  **"Platinum(II),1-cyclobutanedicarboxylato)diammine-, cis-"**, a 53 character CAS style string
  with an unbalanced bracket that PubChem itself put there.
  **This is the rule the facts already follow, arriving one screen late.** An explanation never
  outranks the thing it explains, and a source is an explanation. So `renameNote` answers with two
  things now, `text` and `quoted`, because they are two kinds of thing: our own prose about what
  happened, and a string of somebody else's the screen is repeating. The sentence says in one line
  that another name exists, and the string sits in the app's **one** disclosure control, which is
  `.disclose` and not a lighter thing invented here, because a lighter thing here would be the
  fourth visual language.
  `lookupStatus` sets the line and the fold together, so a quoted string can never outlive the
  sentence that introduced it, which is what an error after a good lookup needs.
  **It only ever appears for a drug we hold under no name at all**, so it is off for all 381 Lab
  drugs and for every search that resolves to one of our own names.
  **Measured**: carboplatin at 390 px in both themes, closed and open, and the fold's label at
  7.83:1 in dark and 6.59:1 in light against the chip it sits on. Four break tests, each red then
  green, and one of them found the wiring unguarded: every assertion was about what `renameNote`
  returned and none about whether anything put it on screen, so blanking the write stayed green.
  **Did not measure**: the line at 200% text zoom, and what the fold does for a title with no
  break opportunity at all, which `overflow-wrap: anywhere` should handle and which was read
  rather than rendered.

* **A drawing is a claim, so no atom sits where only we put it** (28 December 2026,
  `structure.viewer_json`, `structure.invented_shape`, `lookup.flatIfInPieces`,
  `web/js/flat-structure.js`). That file's docstring has read "Never a made up shape" since the
  day it was written and nothing enforced it. Cisplatin is what that cost. **PubChem does not
  record the bonds from a metal to what is attached to it**, so it files the drug as three
  separate pieces, RDKit was asked to embed pieces that nothing connects, and it put both
  ammines on the same point 0.33 angstrom inside the platinum. The site drew that for a day:
  Cl-Pt-Cl in a line with a nitrogen sunk into the metal and the other ammine missing. Cisplatin
  is square planar. **What was on screen was not the drug**, and a wrong structure is worse than
  no structure, in exactly the way a wrong sentence is worse than silence.
  **It is a rule and not a case.** A connected component check on the source's own bond list is
  cheap and catches the whole class: every platinum compound, lithium, iron, the gadolinium
  contrast agents, and anything large that falls apart for a reason of its own. Where the source
  leaves a molecule in pieces we draw **its own flat layout, atom for atom where it put them**,
  and say why in a sentence worth a pharmacist's time rather than an apology.
  **The same rule in both languages, because there are two paths to a molecule**: python for the
  one the nightly job picks, JavaScript for one typed into the lookup field, where the fault
  shows up differently. There `largestPiece` kept the biggest piece and silently dropped the two
  ammines, so the check has to run on the parse **before** anything is dropped and before a
  conformer is calculated. `test_the_fragment_rule_is_the_same_rule_in_the_browser_as_in_the_pipeline`
  compares the non metal sets across the two files, which is the only part that can drift
  quietly.
  **And the check has to hold for the file that ships, not only for a fresh build.**
  `build_site.molecule_json` hands back a cached `molecule.json` from the run that wrote it, and
  that branch handed cisplatin's invented conformer straight through after the rule existed. A
  check the cached path skips is not a check, so `invented_shape` reads the saved JSON too.
  **These drugs are not dropped from being molecule of the day.** Never showing cisplatin,
  carboplatin, oxaliplatin, lithium or an iron salt would be the omission failure in a new place:
  they are real, they are interesting, and saying why one is flat is more interesting than not
  showing it.
  **Measured**: all 381 drugs the Lab holds, asked of PubChem one at a time, **0 in more than one
  piece**, because the lookup asks for the parent compound and a salt is folded before we see it.
  So the rule costs nothing on the whole drug list and only ever fires where we would otherwise
  have made something up. Today and the Molecule screen rendered in both themes.
  **Did not measure**: the flat drawing for anything bigger than five heavy atoms, a molecule in
  pieces that is not a metal complex, the Lab's own structures in `web/lab-structures/`, and the
  lookup path end to end in the browser, which is the one I checked by reading rather than by
  running.
  **Reachability**: no new route is needed, because this *is* the daily route. It is the molecule
  on Today every morning, and the same JSON draws the Molecule screen.
* **For this class the coordinates are not the drawing, they are the identity of the drug**
  (28 December 2026, `structure.placeable`, `pipeline.can_be_drawn`). The honest reading of why
  cisplatin could not be drawn was that nobody had handed us coordinates, not that its shape was
  unknown: cisplatin is square planar and has been known to be for decades, so measured
  coordinates are not an invented fact and the rule above never forbade them. That reading is
  right, and checking it turned up something better than a fix. (The 1954 Porai-Koshits entry
  that COD returns first is the **trans** structure, so it is not the citation for this and
  nothing here cites a paper it has not read.)
  **RDKit does not refuse this molecule. It answers it wrongly.** Give it the bonds PubChem
  leaves out and `EmbedMolecule` returns 0, a success, with the four ligands at **99, 101, 103,
  107, 110 and 132 degrees**: a squashed tetrahedron. Square planar wants 90, 90, 90, 90, 180,
  180. Neither MMFF nor UFF has parameters for platinum (`MMFFHasAllMoleculeParams` is False,
  UFF types it `Pt+2` and gives up), so nothing afterwards corrects it. The knowledge in ETKDG is
  organic, a four coordinate centre it has never met defaults to carbon's shape, and what comes
  back is not cisplatin, not transplatin, and not any real compound. **A library returning a
  confident wrong answer is worse than the same library returning None**, which is what it does
  today, and it is why supplying the bonds is not the fix.
  **And the reason the shape has to come from a measurement rather than from the connectivity:
  cisplatin and transplatin are the same molecule to everything except coordinates.** Same
  formula, same bond list, and RDKit canonicalises ChEBI's cisplatin SMILES and a transplatin
  SMILES to the identical string, `[NH3]->[Pt](<-[NH3])([Cl])[Cl]`. One is a cytotoxic drug
  given to millions and the other is clinically inert. The whole difference is 90 against 180
  degrees, and it exists nowhere but in the coordinates. So for a square planar complex the
  geometry is not a rendering detail that a nicer conformer generator would eventually get
  right. It is the only thing that says which substance this is, and that is worth a
  pharmacist's attention.
  **The sources, checked live rather than taken on trust.** **COD** is what it was believed to
  be: open, alive, CC0 in its own words, 535,110 entries with one deposited three days before
  this was written. It is also the wrong shape for us, and the first query showed why. Its index
  is crystallographic, so a search is by formula, cell and space group, and **the top hit for
  cisplatin's formula is Porai-Koshits 1954 on trans-dichlorodiammineplatinum**. The one fact
  that distinguishes the drug from the inert isomer is not in the thing you search by, so every
  entry has to be identified by a human reading the paper, and COD has no idea what an INN is: a
  text search for gadoteridol, gadobutrol or gadoterate returns nothing at all. It is a
  verification source and a last resort, not something a script can walk.
  **The wwPDB chemical component dictionary is the right shape and the wrong coverage.** It is
  indexed by name, it marks the metal bonds explicitly
  (`pdbx_metal_coordination_flag`, which is exactly what PubChem omits), and it ships Cartesian
  coordinates per component with no symmetry expansion to do. `CPT` is cisplatin and its ideal
  coordinates measure Pt-N 2.02, Pt-Cl 2.30 angstrom, angles 85, 90, 92, 92, 176, 176, flat to
  0.11 angstrom, and **cis**. `QPT` is carboplatin, 88, 90, 91, 91, 177, 177. But take the
  `pdbx_model_Cartn_*_ideal` fields and not the plain `model_Cartn_*` ones, which come from a
  real deposition and put a chloride **1.23 angstrom** from the platinum. The field whose name
  sounds like the measured one is the broken one here. Coverage stops quickly: oxaliplatin is
  present only as `1PT`, the diaminocyclohexane fragment left on DNA after the oxalate has gone,
  which is the adduct and not the drug, and gadolinium is there only as the bare ion. **ChEBI**
  knows every one of them by name and carries the bonds in its SMILES, gadoteridol included, and
  carries no coordinates at all.
  **So there is no one source for the class, and the class is two classes.** Of the EU
  authorised list, the compounds with a definite molecular structure are about thirteen: three
  platinum drugs, nine gadolinium contrast agents and lithium. Those are a morning's work each
  if a source can be found per drug, and two of them are already sitting in the PDB. The rest of
  what a metal screen catches is not a coordinates problem at all: iron dextran, iron sucrose,
  the bismuth subsalts and sodium zirconium cyclosilicate are **polymers, colloids and framework
  solids with no single molecule to draw**, and for those the flat depiction is not a stopgap,
  it is the only true answer there will ever be. Which is why the flat depiction stays on the
  Molecule screen whatever else happens.
  **The stopgap, and it is written to undo itself.** `pipeline.can_be_drawn` keeps a molecule
  nobody has placed off the hero, because the morning push leads with a picture and the flat
  depiction is the Molecule screen's answer rather than Today's. It asks
  `structure.placeable`, which is "has anyone put these atoms somewhere", never "is there a
  metal in it": a metal check is a list of the drugs we have met, and it would be wrong in both
  directions, because carboplatin written with its real bonds is one connected piece of platinum
  chemistry and perfectly placeable. A prepared shape in `web/structures/` answers the question
  too, so the day we hold real coordinates for cisplatin it is molecule of the day again with
  nothing here edited. **The class is not excluded. The gap in our coordinates is.**
  `test_the_hero_is_never_a_molecule_nobody_has_placed`, broken at both call sites, and the
  first version of it only guarded one of them.
  **Measured**: RDKit's angles with the bonds supplied, and that no force field will fix them;
  COD live, its licence, and its answer for cisplatin's formula; the PDB ideal coordinates for
  cisplatin and carboplatin, bond lengths and angles computed rather than read off the page; the
  metal containing substances on the EU authorised list; the gate against cisplatin, paracetamol
  and vancomycin as the pipeline really fetches them; 416 tests.
  **Did not measure**: whether a prepared file built from PDB coordinates actually renders, since
  none has been built yet; how the nine gadolinium agents would be sourced, which is the open
  half of the plan; what the hero does on a day when every candidate is unplaceable, which the
  picker handles by returning nothing and which has not been seen; and anything about Today's
  own screen, which this change does not touch until the next nightly run.
* **The lookup never silently draws a structure for a different substance** (29 December 2026,
  `lookup.foldCost`, `lookup.findCompound`, `substanceNote` in `web/js/lookup.js`). This closes
  the gap recorded here on 28 December, and the rule needs no pharmacology at all.
  **What was wrong.** `findCompound` asked PubChem for `cids_type=parent`, which is defined as
  the largest **organic covalent** unit, so for a coordination compound it hands back the ligand
  with the metal taken out. The Molecule screen answered **carboplatin** with CID 2568,
  1,1-cyclobutanedicarboxylic acid, which has conformers of its own, so it drew a clean
  confident 3D molecule with no platinum in it and the fragment rule never fired, because one
  connected piece with 3D is exactly the case that is allowed. **lithium carbonate** and
  **lanthanum carbonate** both answered carbonic acid, the same wrong answer for two different
  drugs, **gadobutrol** answered "Butrol", and where there was no parent at all the screen said
  *"PubChem does not know cisplatin"*, which is false.
  **The rule, and it is tested on the formula and never on the connectivity.** Both records are
  asked for now. If folding changes the **element set**, something was dropped and the app says
  so, in the line that already announces a rename. If a dropped element is a **metal**, the
  parent is not drawn at all: the whole record is drawn flat with the usual explanation, because
  for those drugs the metal is the part worth seeing. The connectivity cannot answer this and
  that was measured rather than assumed: PubChem stores carboplatin's platinum as a **free atom
  of degree 0**, indistinguishable from sodium valproate's sodium.
  **The sentence names what is missing and never why.** "PubChem's parent compound for
  carboplatin is 1,1-Cyclobutanedicarboxylic acid and has no nitrogen or platinum in it, so the
  whole record is drawn instead." Which elements differ is a fact from two records; whether a
  salt folded or a brand resolved is still a guess, and the guard that keeps the words salt and
  brand out of these sentences now reads the two functions that hold them, because the refactor
  that split them left it slicing four lines of a wrapper and guarding nothing.
  **Measured, all 381 drugs the Lab holds, against live PubChem**: 364 fold to nothing at all, 2
  fold to the same element set (granisetron to its own IUPAC name, serdexmethylphenidate to its
  cation, which is why the test is the element set and not the formula), 4 have no parent record
  (three FDA combination entries and **oxaliplatin**, which is one of the four that used to say
  PubChem had never heard of them), and 11 are names PubChem knows under neither (grapefruit
  juice, St John's wort, oral contraceptives and the like, a separate and older gap).
  **Not one of the 381 loses an element to the fold**, so the rule costs the drug list nothing
  and only ever fires on a name typed into the Molecule field.
  **One consequence is not what I predicted and it is correct anyway.** Sodium is a metal under
  the app's own non metal set, so sodium valproate draws **flat, with its sodium**, rather than
  drawing valproic acid and noting the loss. There is no formula only rule that separates a drug
  metal from a spectator: the hydrogen count that replaces the metal is just its charge, and
  lithium at +1 is the drug while sodium at +1 is the spectator. Drawing a salt flat is true, and
  the alternative is the per drug list this project does not keep.
  **Known gap it makes visible, and the measurement CLAUDE.md asked for before anyone edits
  `halflife/names.py`**: 370 of the 381 are in PubChem and **23 come back under a title that is
  not the INN**, none of them a mere capitalisation. Six are raw IUPAC strings (glimepiride,
  clevidipine, eliglustat, belumosudil, fezolinetant, zongertinib), `eltrombopag` answers
  "Chembl461101", `lopinavir and ritonavir` answers **"Kaletra"**, which is a brand name on
  screen, and the familiar `ciclosporin` to "Cyclosporin A". This change made two of the 23 newly
  visible, because cisplatin and oxaliplatin now resolve where they used to fail. **62 hand
  written entries is not the answer to 23 drugs and growing**, so this stays a decision and not a
  fix.
* **For a square planar complex the coordinates are the identity of the drug, so they come from
  a measurement** (29 December 2026, `scripts/build_metal_structures.py`,
  `data/metal_structures.csv`, `web/structures/5702198.json` and `426756.json`). The entry above
  says RDKit answers this molecule wrongly rather than refusing it. This is the other half: the
  shapes now ship.
  **Why this class and no other.** Cisplatin and transplatin have the same formula, the same
  bond list and the **same canonical SMILES**, `[NH3]->[Pt](<-[NH3])([Cl])[Cl]`. One is given to
  millions and the other is clinically inert, and the whole difference is 90 degrees against
  180, which exists nowhere but in the coordinates. So a generated conformer here does not look
  wrong, it can **draw the inert isomer with the drug's name under it**, and nothing else in
  this app can be false in that particular way. A nicer conformer generator would not fix it,
  because the connectivity does not contain the answer.
  **The trap, written down because the next person will fall into it.** The chemical component
  dictionary ships two coordinate sets per component and **the one whose name sounds measured is
  the broken one here**. Take `pdbx_model_Cartn_*_ideal`. The plain `model_Cartn_*` fields come
  from a real deposition and for cisplatin they put a chloride **1.23 angstrom** from the
  platinum, which is not a bond any measurement produced; for carboplatin they are flagged
  incomplete and place 9 of 25 atoms, both Pt bound oxygens missing.
  **What "ideal" means here, checked rather than assumed.** Both files carry
  `_chem_comp.pdbx_ideal_coordinates_details  MetalCoord`, and MetalCoord's own paper (Babai and
  others, Acta Cryst D 2024, PMID 39625466) says in its abstract that **the Crystallography Open
  Database was mined to extract and organise metal environments**, with **6,328 platinum square
  planar environments** in its table. So the 90 degrees rests on thousands of observed sites in
  the database this project went looking at in the first place. It is **generated from observed
  metal environments**, which is what the app says, and not "a crystal structure", which the
  wwPDB page never claims either. PDB data is CC0, attribution encouraged, **no share alike**,
  so unlike GtoPdb nothing here spreads an obligation into the rest of the repo.
  **The script checks the file against what the row claims it is**, and refuses rather than
  writes. Two separate claims: the **class**, square planar, measured as four angles near 90,
  two near 180 and flat to under 0.3 angstrom; and the **isomer**, which the class says nothing
  about and which for this drug is its own name, so the row names the pair that must be
  adjacent. A formula check against PubChem's own record for the drug catches a component that
  is a fragment rather than the substance.
  **The distance check exists because break testing found the hole.** I measured angles and
  planarity and never measured what a bond is, which is a distance, and the deposited
  coordinates with their 1.23 angstrom chloride **passed both**: four angles within tolerance of
  90, two of 180, flat to 0.023 angstrom. One coordination sphere holds its donors at comparable
  distances, so the longest over the shortest is capped at 1.4; the remediated cisplatin set
  measures 1.14 across a nitrogen and a chloride, and the deposited one is refused at 1.63.
  **Measured**: CPT and QPT parsed and their geometry computed rather than read off a page,
  cisplatin 85/90/92/92/176/176 and 0.060 angstrom off plane, carboplatin 88/90/91/91/177/177
  and 0.046; the full cis and trans map, each chloride trans to a nitrogen, which is the
  definition of the isomer; the formula match against PubChem for both; five break tests, each
  one red then green (the real file, the deposited set, a built transplatin, RDKit's tetrahedron,
  one chloride lifted out of plane, a hole in the ideal set); and `pipeline.can_be_drawn` for
  cisplatin, now **True** with nothing in the gate edited, because the gate always asked whether
  anyone had placed the atoms.
  **Did not measure**: whether either file renders in the browser, at any size, in either theme,
  which is the obvious next thing and needs the nightly job or a typed lookup to land on one;
  the nine gadolinium agents, which have no source yet and are the open half of the plan;
  oxaliplatin, which the dictionary holds only as `1PT`, the fragment left on DNA after the
  oxalate has gone, so it is the adduct and not the drug and is deliberately absent; and whether
  a hero day that lands on one of these looks right, since none has happened.

* **One table says what colour an element is and what it is called, and he can change it**
  (28 December 2026, `web/js/atom-colours.js`). Three files drew an atom and each kept its own
  element table, each falling back to chlorine. They agreed for every organic molecule and then
  all got platinum wrong on the same day: the scene painted it **chlorine's violet** and the
  legend wrote **"Chlorine"** underneath it. Two tables that have to agree are one table, so the
  scene, the Lab's story scene, the flat drawing and the legend all read `colourFor` and
  `elementName` now, and an element we hold no colour for takes **`--atom-other`**, a warm
  neutral of its own, with the legend saying "no colour of its own" beside it.
  **The colours stay in `tokens.css`.** What the module holds is which token an element reads.
  **Two palettes, and the second one is quoted rather than designed.** Ours is the default,
  tuned per theme, and names the seven elements almost every drug is made of. **Jmol** is the
  element colours Jmol, PyMOL and most chemistry software draw with, so somebody who works with
  molecules already knows them by heart: 32 elements, the same in both themes because the
  standard is, in their own clearly marked block in `tokens.css`.
  **And every element is his to change**, because the legend is already a list of "this colour
  means this element", so the place to change one is the place it is explained: each swatch is
  the browser's own colour input under a 44 px target, which is the whole widget on a
  phone, and "Put the colours back" appears only once something has been changed. Kept in
  `localStorage`, nothing server side. It sits inside "For the nerds", whose summary already
  reads "properties, colours, provenance".
  **The swatch border is `--faint` and not `--chip-line`**: Jmol's hydrogen is pure white and
  its platinum is `#D0D0E0`, so on a pale page a `--chip-line` edge of about 1.2:1 leaves no
  swatch at all. The border only has to say "this is a swatch", which is the 3:1 job, and
  `--faint` is 3.39:1 in light and 4.18:1 in dark.
  **Measured**: the legend and the flat drawing follow a palette switch and a per element
  override, in both themes, with the choice surviving in `localStorage`; the Lab's story scene
  still draws alprazolam and primidone in the right colours after losing its own table; 415
  tests. **Did not measure, and this one matters**: the **3D canvas** after a colour change.
  `refreshColours` is `buildMolecule`, which is exactly what a theme change already calls, and
  the scene graph survives it intact, but the control experiment settled that the instrument
  cannot see it: **a theme toggle blanks the canvas under headless swiftshader too**, so a
  screenshot there cannot tell a working rebuild from a broken one. Also not measured: the Jmol
  palette's own contrast on a pale page, which is a quoted standard rather than our design and
  is not the default; and the particle seed in `lab-story-scene.js`, which reads `--atom-c` for
  one job and is the one honest single token read left.
* **Article 57, and the one sentence it is allowed to say** (27 December 2026,
  `scripts/update_ema_products.py`, `data/eu_authorised.csv`). Our clearance sources are
  American, so the Lab had never heard of drugs that are ordinary in a Dutch hospital and said
  "not in the FDA table", which reads as a verdict on the drug. EMA's own Article 57 extract,
  one spreadsheet, one request, 165,316 product rows folded to **4,339 active moieties**, lets
  that one message say the true thing instead: **"X is authorised in the EU. Our clearance
  sources are American and do not cover it."** That is a statement about our coverage.
  **It appears in exactly one place: where we have never heard of a drug at all.** Never beside
  a pair result, never beside a silence about a pair, never softening either, because a
  marketing authorisation is not evidence that an interaction exists and printed next to a
  silence it reads as "so there might be something here".
  `test_the_authorisation_fact_never_appears_beside_a_finding_or_a_silence`. **One kind of
  moment, not one file**: the Lab's unresolved field and the Molecule screen's failed lookup are
  the same moment and both have it. In the Lab it drops the "did you mean" guess, because
  offering fentanyl under fenprocoumon is worse than offering nothing. On the Molecule screen it
  can do better than assert coverage, because the fold below knows the spelling EMA uses, so it
  names the word to search for.
  **Absence is never a claim.** A name the extract did not yield is not a drug we say is
  unauthorised, and nothing anywhere states that negative. That is the only direction this is
  allowed to fail in.
  **Three character folds, not special cases, and a rule that stops a fold becoming a claim**
  (`euKey` in `web/js/eu.js`). Dutch and English spell the same substance differently in three
  regular ways, and each one is a letter rather than a word, folded on both sides so it works
  whichever spelling is typed. **ph for f**: fenprocoumon, fenobarbital, morfine, and the first
  is the standard vitamin K antagonist in the Netherlands, dispensed daily, so it was never an
  acceptable miss. **The final e**, dropped from both ends because the direction is not
  predictable from the word: ciprofloxacine for ciprofloxacin but omeprazol for omeprazole.
  **oo for o**, which is chloor and broom. Measured on revision 92: 238 substances are spelled
  with ph, 1,543 of the 4,339 end in e, 51 start chlor or brom, and the three folds together
  collide **four** pairs, every one a substance written twice (alpha and alfa tocopheryl,
  sulphate and sulfate, albendazol and albendazole, leuprorelin and leuproreline). oo added no
  collision at all. Against a list of 102 Dutch spellings the two later folds reach 33 that ph
  and f alone did not.
  **What is deliberately not folded is a word translated rather than a letter changed**: `-zuur`
  for acid and `-aat` for `-ate`, so mycofenolzuur, clavulaanzuur and methotrexaat stay misses
  and are pinned as misses in the test, which makes closing them a decision rather than a drift.
  **And the rule the widening needed, which is the more important half.** Reaching the EU table
  is not permission to say the sentence. The folds reach Dutch spellings of drugs that are in
  our own table under their English spelling, and "our clearance sources are American and do not
  cover it" is simply false about phenytoin, which is in `data/cyp_reference.csv`. So the
  sentence is gated on holding the drug under no spelling at all, read off the Lab's own list,
  and the eight that fail that gate keep the nearest-name offer instead, which is the better
  answer anyway because it points at a pair the app can work out. The measurement found how many
  names reached the table; what the app then *said* about them was one step to the side of it.
  `test_the_coverage_sentence_is_never_said_about_a_drug_we_hold`.
  Two spellings it rescues were being actively misled before: pantoprazol was offered
  "did you mean lansoprazole?" and esomeprazol "did you mean omeprazole?", both wrong, and the EU
  branch drops the guess.
  **And when the fold knows the EU spelling, the Molecule screen looks it up rather than saying
  what to type**, because telling somebody a word we already hold is making him do our work. One
  extra call, on a path that has already failed, and **never a silent swap**: the line under the
  field says "Showing phenprocoumon, the EU spelling of fenprocoumon", and it is applied where a
  found molecule is drawn rather than on the path that set it, so a cache hit says it too.
  `test_the_molecule_screen_never_swaps_a_name_without_saying_so`.
  Salts are folded at both ends, because the file says verapamil
  hydrochloride and sodium valproate. **The file carries pharmacovigilance names, emails and
  phone numbers and we read column B only**, which a test checks on the script and on the table.
  Loaded by the browser only when a typed name cannot be placed, so an ordinary visit never
  fetches it. Open-EMA was assessed first and turned down for this: 1,140 paged requests to a
  compiler against one request to the regulator, see `docs/EMA-OPTIONS.md`.
* The last fallback for those two fields is a web search (`molecules/web_search.py`, SerpAPI, secret `SERPAPI_KEY`): only when the
  other sources really looked and have nothing, only trusted domains, one whole sentence from the snippet with source and link, at most one
  search a day, cached per drug in `outputs/web_search.json`, a gap is asked again after 30 days. It only fills gaps in the molecule
  that has been chosen, the choice itself is on structured sources only, so snippets never count toward the 2 of 3. Free plan is 250 a month. No key or no quota: skipped, a line in `outputs/admin_log.csv`, no push.
  The key goes in the url and requests puts the url in its errors, so **never keep or log an error's text from that call**.
  ATC goes ChEMBL, EMA, the WHO index (`molecules/who_atc.py`, also when EMA's code stops above the substance: honest user agent, 10 seconds between requests, each drug at most monthly in `outputs/who_atc.json`, WHO's words unchanged, attribution with a link in the app), then NLM (RxClass for the class, RxNorm for the full code). `scripts/check_atc.py` compares the Lab's table with WHO and NLM and only reports. `atc_status` "none" only means these sources
  have nothing, they lag behind WHO, so the app never says a code is not assigned: no code found, no field. `data/atc_reference.csv` feeds the Lab pickers, refreshed by hand with `scripts/update_atc.py`, which walks the same four sources in the same order and takes `--gaps-only` to ask only about drugs with no code yet, the one I want after an FDA rebuild. NLM's level 4 class is not a substance code and never goes in the table, it only gets reported. WHO spells the interferons alfa where FDA writes alpha, so `names.normalise_query` offers both and `who_atc.codes_for` tries each in turn.
* The evening job: brief, deploy (`pages.yml`, 3 tries, 3 minutes apart), then the push, because the image must be on
  the site first (`ntfy.image_is_live`, without it the push goes out without the image). Only the brief decides on the push, a failed,
  cancelled or skipped deploy never stops it. A failed deploy alone does not alert: `night-check.yml` at about 04:00 and 06:00 UTC
  redeploys when the live brief is older than today and the evening run is over, never while that run is queued or running.
  From 06:00 UTC on a stale site always alerts and says why: run still queued, still running, failed, cancelled or never started. Before 06:00
  nothing alerts. A run that ends after the last check tells me itself.
* Tests guard the site: `tests.yml` on every push, and `pages.yml` runs it first and deploys exactly the commit that passed.
  `tests/conftest.py` blocks the internet and blanks the key for every test. Local hook: `git config core.hooksPath scripts/hooks`,
  it runs pytest and refuses a staged diff with the search key in it.
* On Today, under the molecule comes the reason it is there, then the Interaction of the day box, then the
  news cards, and the molecule's own facts last (moved below the cards on 26 December 2026: above them they
  pushed the first card to 64% of the page). Both screens show the whole molecule, never a crop. The order is
  the numbered list in `docs/DESIGN.md`, and a test reads that list and checks the DOM, so this sentence and
  that list cannot drift apart from the app again without something failing.
* **Moving the facts below the news left them with nothing saying they were the molecule's, and
  a source is an explanation** (29 December 2026, `web/js/drug-info.js`, `.disclose` and `.fact`
  in `web/css/app.css`). The move on 26 December did what it was for and created two faults.
  **They had no heading.** What landed under the third news card was an ATC chip floating alone,
  so the facts read as belonging to the news. They have a heading naming the drug now, **About
  docetaxel**, at the ordinary h2 size: the first version set it a step larger, which would have
  made the facts outrank the section heading above them, which is the thing being fixed rather
  than a new one.
  **"How it works" is an unedited FDA label paragraph and cannot be shortened**, because editing
  a quote is worse than showing a brand. So it is folded: the label, a quiet source marker, and
  two clamped lines of the text, with the rest a tap away. The whole thing is open on the
  Molecule screen, because Today's own button sends you there for exactly that.
  **One disclosure control in the app, not four that look alike.** It was a bare caret and a
  word, in three stylesheets. `.disclose` is the one control now: chip surface, chip edge, 44 px,
  one triangle, the browser's own marker hidden, and "For the nerds" on the Lab and the Molecule
  screen read it instead of drawing their own.
  **A fold whose content is already all on screen is a control that reveals nothing**, so a fact
  short enough to read in the peek gets no fold and no surface, and the difference in how they
  look is what says which one opens. ChEMBL's mechanisms are usually a few words: "Tubulin
  inhibitor" was being folded to show "Tubulin inhibitor".
  **The sources are demoted rather than removed, and the rule is the one we already have**: an
  explanation never outranks the thing it explains, and a source is an explanation. Every fact
  carried its own 44 px link row, and three of them together were more visible than the three
  facts. A folded fact carries a short marker in its header, which is the part read at a glance,
  and the full citation with its link sits in the body with the full text, which is the part
  followed. A plain fact has no body to put it in, so the citation **is** the marker, in the
  header, carrying the 44 px, and the row underneath is gone.
  **The full source string stays on the Molecule screen on purpose.** "EMA summary of one
  medicine with this substance" is not a source name, it is a bound on the claim, so it is not
  shortened where there is room for it. Only the at a glance marker is, and it is the first
  word.
  **Not a regression, and this was the question: the atom colour legend was not removed.** It is
  inside "For the nerds" on the Molecule screen, under its own heading, moved there on 27
  December in `1c422df`, whose summary line already reads "properties, colours, provenance". The
  per element colour pickers are the legend's swatches and went with it.
  **Measured**: Today at 390 px in both themes, closed and with both folds open, on a real brief
  (`outputs/2026-12-26`, docetaxel, whose "used for" is 1,455 characters from EMA and whose
  mechanism is three words from ChEMBL, so both shapes appear on one screen); the Molecule
  screen's open facts in both themes; the Lab's "For the nerds" after it lost its own triangle.
  **Did not measure**: anything above 390 px; the Browse screen, which this does not touch and
  which was opened anyway and is unchanged; a fact whose source has no link, which takes the
  `<p class="note">` branch and was only read; and `.pd-basis` and `#no-story`, which still draw
  their own control and are **left that way on purpose**: `#no-story` is a finding's own heading
  that happens to fold, and wrapping a headline in a control surface would make the answer look
  like a button.
* The Lab's two fields are owned by `web/js/lab.js`, the one place that decides whether there is a conclusion
  at all. Nothing downstream resolves a name of its own. `web/js/resolve.js`: exact wins, a single match on the
  **start** of a name resolves by itself ("abiratero" is abiraterone), several offer a list, none says so and
  offers the nearest name by edit distance. A match in the middle of a name never resolves by itself, "x" is in
  oseltamivir carboxylate. Every message sits under its own field, and while either field is unresolved no
  heading, story or conclusion is on screen. `web/js/picker.js` is our own dropdown instead of a datalist: rows a
  touch target tall with the ATC code, arrow keys and Enter, Escape closes, and it scrolls the field clear of the
  phone keyboard (visualViewport) before it opens.
* No PK finding is three different answers, not one (`buildNoFinding` in `lab-story-model.js`, drawn by
  `never-meet.js`): **apart**, they share no enzyme or transporter at all; **same-role**, they share one but both
  act on it the same way, so there is no victim and no perpetrator (amiodarone and verapamil both inhibit CYP3A
  and P-gp), and that one hints at the pharmacodynamic side; **weak**, one is a substrate and the other does act
  on it but FDA's own category is weak. Each shows both drugs with their own gates, shared ones marked on both
  sides, and the line that the FDA table holds examples.
* A weak role is in the table because a pharmacist wants to see it, and `WEAK_LINE` says so wherever one is on
  screen (the Lab's role chips, the "they never meet" view, the Molecule screen), so no finding never reads as a
  broken app.
* On the Molecule screen a looked-up drug shows its FDA table roles and a button into the Lab with it in place
  (`#lab?a=<drug>&b=`), or the honest "not in FDA's example table, so there is no data here", never "no
  interactions". Under that, FDA's own Drug Interactions section from the label through openFDA
  (`web/js/label-interactions.js`), quoted, trimmed on a sentence, with the US label named and a DailyMed link.
  Only a single ingredient label, never a combination product's. When every label openFDA has is a
  combination product, which is paracetamol's case, the screen says so, because a drug showing nothing at
  all looks like a broken app. FDA's own sentence stays as FDA wrote it, brand name and all: it is marked as
  a quote with the source named, and editing a quote is worse than showing a brand. The INN rule is about
  our own words. `resolve.nameCandidates`
  bridges the names: PubChem says "Cyclosporin A", the table says ciclosporin and openFDA says cyclosporine.
* The pharmacodynamic side (decided 20 December 2026, `halflife/interactions/pd.py`, `web/js/pd.js`): two
  drugs acting on the same target, or on different targets with the same organ effect. A different kind of
  interaction from the PK one and marked as one in the app, because nothing about it changes a
  concentration. **Never quantified**, no ratio and no model, the claim is only that both push the same way.
  Three tables kept apart on purpose: `data/pd_targets.csv` from an outside source and never typed by hand,
  `data/target_aliases.csv` mapping that source's target ids onto ours, and `data/target_effects.csv`, the
  small hand curated part, the heart and the brain, every row with its own PubMed source. `docs/PD_TARGETS.md`
  is generated from it by `scripts/build_pd_docs.py` so it can never drift, and the app links to it.
* **A target is not a claim. The direction is** (decided 22 December 2026, after the gate below was found
  missing). One target carries opposite actions: ChEMBL files agonists and antagonists on the D2 receptor
  and on the beta-1 adrenoceptor, inhibitors and releasing agents on the monoamine transporters, and
  substrates on the serotonin transporter. `groups_for` keyed on the target alone until this date, so the
  live site told a pharmacist that cabergoline, a dopamine agonist, blocks dopamine receptors, and that
  dobutamine, a beta-1 agonist, slows conduction, each with the word agonist printed on the same card.
  424 pair findings were wrong or smeared across 12 drugs. Now every row in `data/target_effects.csv`
  carries `actions`, the directions that put a drug in the group, and `ignores`, the ones we have seen and
  left out on purpose. A receptor joins on `antagonist|inhibitor`, because the source files a few plain
  blockers as inhibitors and an inhibitor of a receptor cannot be an agonist; a transporter joins on
  `inhibitor`; a channel on `blocker`. `pd.undecided_actions` refuses any action neither column names, a
  test asserts it is empty, and `scripts/update_pd_targets.py` stops on it after writing, the same way the
  FDA rebuild stops on a footnote it does not recognise. **Removing a claim must never remove the drug**:
  the twelve that lost a group are in `table_json()["unclaimed"]`, still in the picker, marked "no body
  effect claimed", and the Lab says in words that the silence is about direction and not a gap.
* **The PD source is not swappable, it is additive** (decided 24 December 2026, correcting the earlier
  line that said swappable and that GtoPdb was the one we wanted). `scripts/update_pd_targets.py` keeps
  each source behind one function. ChEMBL stays: curated mechanism of action only, never a binding assay,
  because a drug binds things in a plate it never touches at a dose. The Guide to Pharmacology joins it,
  key in hand since 24 December, **and must never replace it**, because measurement said so. Under a
  human-plus-primary-target filter, a sample of 30 drugs that carry a body effect today keeps 15, loses
  11 and finds 4 absent from GtoPdb entirely: verapamil, bisoprolol, penbutolol and ivabradine among the
  losses, whose only L-type calcium rows there are rabbit and rat. A swap would cost half the heart.
  What it adds is the reason to take it: a target-side crawl of our nine targets, `species=Human` and
  `approved=true`, through our own direction gate, puts **28 drugs that are in the Lab by no route today**
  into a group, three of them WHO essential medicines. Olanzapine and chlorpromazine into
  blocks-dopamine-receptors, carvedilol and labetalol into slows-conduction, doxepin into two. **Do not
  filter to Europe**: several are old nationally authorised drugs, carvedilol and chlorpromazine among
  them, and dropping them would be wrong. Approved somewhere is true, so keep them and say where the
  approval claim comes from. Its data is CC BY-SA 4.0 and their policy says share alike only reaches the
  GtoPdb portion while the sources stay in separate files, so it keeps its own files. Practical notes:
  map targets by accession (`/targets?accession=CHEMBL240&database=ChEMBL`), never by name, which is how
  a first crawl got this wrong; the bulk downloads all redirect to `/login.jsp` and the API key does not
  open them, so `/interactions?approved=true&primaryTarget=true` is the bulk tool; the limit is about 60
  requests a minute; and the key goes in the `GTP-API-Key` header, never a URL.
* **The Guide to Pharmacology is built, and the crawl is by target because the drug side is
  worthless** (29 December 2026, `crawl_gtopdb` and `remap_gtopdb` in
  `scripts/update_pd_targets.py`, `data/gtopdb/`, `pd._both`). Approved since before Christmas and
  unbuilt for five days, which made it the largest piece of content still owed.
  **114 rows, 91 drugs, over seven of our nine targets.** Three filters and each does a job:
  `species=Human`, because a rabbit L-type row is not a claim about a person; `approved=true`,
  because a phase 1 compound in the picker is noise; and `primaryTarget=true`, because that
  endpoint is an interaction table that carries affinities and the flag is **their own statement
  that the ligand acts through this target**, which is the line between a mechanism and a plate.
  **No affinity column is read anywhere**, which the evidence hierarchy requires and which
  verapamil on hERG is the standing proof of.
  **It added 18 drugs that were in the Lab by no route at all**, olanzapine, carvedilol,
  trifluoperazine, loxapine, flupentixol, promazine, amisulpride, perospirone, pipotiazine,
  dapoxetine, dosulepin, lofepramine, mazindol, nomifensine, sibutramine, bunolol, bupranolol and
  practolol; **and a group ChEMBL had not given to nine more**, doxepin, haloperidol, labetalol,
  asenapine, pimozide, clomipramine, desipramine, trimipramine and dexamfetamine. Body pairs went
  from 2,709 to **3,479**. **The recorded December estimate was 28 and the real number is 18**,
  and the earlier figure came from a sample rather than a crawl, so this one replaces it.
  **chlorpromazine does not arrive**, although it was named as one of the headline additions: they
  hold no approved human primary row for it on any of our targets. Neither does phenelzine, which
  is the trap recorded under the serotonin group and which has therefore not sprung.
  **Reachability**: nothing new was needed. Every one of the 27 is in `table_json()["drugs"]` and
  therefore in the picker, `pd.all_pairs` is derived from the groups so they enter the alternating
  interaction of the day by themselves, and the group pages list them. This is what it looks like
  when the universe widens rather than a view being added.
  **ChEMBL's accession is the wrong key for a protein family, and that nearly became a
  measurement.** Asking them for `accession=CHEMBL2095186`, our Na/K-ATPase id, returns the
  alpha-3, alpha-4 and gamma subunits and **not alpha-1**, which is the subunit carrying digoxin,
  digitoxin, deslanoside and acetyldigitoxin. A crawl keyed on the ChEMBL id would have reported
  digoxin as absent from GtoPdb, which is a mapping failure wearing a measurement's clothes. So
  `remap_gtopdb` resolves every target **by UniProt accession**, one per real protein, and writes
  `data/gtopdb/gtopdb_target_aliases.csv`. **A subunit with no rows stays in that file**: a target
  we asked about and that answered nothing is a different thing from one nobody asked about.
  **Both gates fired, which is the first time either has had a real second source to fire on.**
  The action gate stopped on two words nobody had ruled on, `channel blocker` on hERG and `gating
  inhibitor` on L-type calcium, and **their own words were kept rather than translated into
  ChEMBL's**, because a mapping written in the adapter is a decision hidden in code while one
  written in `data/target_effects.csv` is a decision a person can read. Both were decided and both
  are **provably zero claim**: `channel blocker` joins the hERG row, whose group is label required
  so it admits nobody, and the only two drugs are dofetilide and ibutilide, already in the QT group
  on their labels; `gating inhibitor` goes to `ignores` because a gating modifier is not a pore
  blocker, and its only drug is nitrendipine, which has no ATC code and which the tissue gate's
  conservative default refuses anyway.
  **Then the contradiction gate caught exactly the case it was written for, before it existed.**
  Dexamfetamine on the dopamine and noradrenaline transporters: ChEMBL files a releasing agent,
  GtoPdb an inhibitor, and our rows claim blockade, so one source keeps it out and the other walks
  it in. ChEMBL wins, and **the decision lives in `data/source_conflicts.csv` with its paper**
  rather than as a hand deletion from a generated file, which the next crawl would undo. It is
  applied in `pd.canonical`, so the generated tables stay exactly as the sources gave them.
  **The licence boundary is two files and a test.** Their database is ODbL and their contents CC
  BY-SA 4.0, and share alike only stays off this repo while everything derived from them is
  separable and labelled. So `data/gtopdb/` holds their rows and their alias map and nothing else
  ever holds either, `data/gtopdb/README.md` says whose data it is, `pd._both` puts the files
  together in memory and writes no combined file, and every row carries `source_name`, which is
  the attribution, the thing the Lab prints beside each target chip, and the thing
  `contradictions` reads. `data/source_conflicts.csv` names them and is **ours**, so it sits
  outside that folder: deciding which source to overrule is our editorial act and none of their
  data is in it. `test_everything_derived_from_gtopdb_stays_in_its_own_files`.
  **No Europe filter**, as decided: carvedilol and chlorpromazine are old nationally authorised
  drugs and dropping them would be wrong, so "approved" means approved somewhere and the row says
  who claims it.
  **One rule over the table rather than one special case.** Their ligand list holds
  `(-)-sulpiride`, one enantiomer of a drug we already hold under its own name. Folding it onto
  sulpiride would claim an enantiomer's action for the racemate and we hold no INN for it, so any
  name filed under a bracketed stereochemical descriptor is **dropped, and the count is printed**
  so the drop is never silent.
  **Measured**: the full crawl, live; the 18 and the nine, against the universe as it was before
  the crawl rather than after, which the first attempt got wrong because `load_targets` had
  already been widened; both gates red then satisfied; five break tests on the key and the licence,
  each red then green; `doxepin` reaching the Lab by a real route for the first time.
  **Did not measure**: anything their service would say about our nine targets in a month, since
  nothing re-runs this; whether their ligand names map cleanly to INN beyond the stereo rule, which
  was read rather than counted; and the labels of the new drugs, which is the next entry.
* **The agreement check between the two conduction routes, re-run after GtoPdb, and it is not the
  check it sounds like** (29 December 2026, `scripts/check_conduction_routes.py`,
  `scripts/update_conduction_labels.py`). The overlap was three drugs when the second door was
  built, which was too few to mean anything, so the standing plan was to re-run it once the
  universe widened.
  **First it had to be able to see the new drugs at all.** `update_conduction_labels.py` read
  `data/pd_targets.csv` directly, so the six drugs the target route had just gained had never had
  their labels asked for, and the first re-run came back at three again. That is the "cannot tell
  absence from not looking" fault in a new file: the number had not moved because nobody had
  looked. It reads `pd.load_targets()` now, which sees both sources, and the crawl went from 345
  drugs to **371**.
  **Measured: 4 agree, 17 disagree, 3 label only, 12 unaskable.** Of the 33 drugs the target route
  puts in the group after the tissue gate, four are confirmed by their own label (carvedilol,
  digoxin, landiolol, verapamil), seventeen have a readable US label that says nothing about
  conduction, and twelve have no single ingredient US label at all, which is our geographic bound
  showing up as a number: bunolol, bupranolol, celiprolol, oxprenolol, practolol, pronetalol,
  metipranolol and levobetaxolol are European. **Of the 21 where both routes could speak, 19%
  agree.**
  **And that figure is not a validity score, which is the thing worth writing down.** The two
  routes do not measure the same thing. The target route says a drug blocks beta-1 or L-type
  calcium at the node, which is textbook; the label route says FDA's US label happens to carry a
  bradycardia sentence in the sections we scan. A beta blocker whose label has no such sentence
  still slows conduction. So a low overlap is the expected answer, and the number that actually
  says what the second door is worth is the **three** drugs it admits on their label alone with no
  qualifying target annotated anywhere: amiodarone, ceritinib and crizotinib. Reading 19% as
  "the routes disagree 81% of the time" would be the same error as reading the old 100% as
  agreement.
  **Carvedilol arrived by both routes on the same day**, which is the only genuinely new
  cross check the widening produced, and it is a good one: GtoPdb put it in on beta-1 blockade and
  its own label says it caused bradycardia in 2, 9 and 6.5% of three trial populations.
  **The matcher produced its third false positive and it was the most dangerous one.**
  Olanzapine's label was matched on a sentence headed Orthostatic Hypotension that lists
  bradycardia among the symptoms of it and attributes them to alpha-1 blockade in the same breath.
  A reflex response during dose titration is not the drug slowing the sinus and AV node. It
  matters more than brigatinib and fluvoxamine did because **GtoPdb had just put olanzapine in the
  Lab**, so it would have arrived carrying one true group and one false one on the same card. It
  is in `EXCLUDED` with its reason and pinned by
  `test_every_conduction_exclusion_carries_the_reason_it_was_excluded`, which is renamed from
  `test_quinidine_is_...` because the count has now changed once and a test named for its cases
  only guards those cases. **Three exclusions is deliberately still a list and not a rule**: the
  three look nothing like one another and a regex covering all of them would be invented.
  **Did not measure**: the QT route the same way, which has its own label gate and was not
  re-crawled; whether the 17 silent labels say something in a section the matcher does not read;
  and the 12 European drugs against any European label source, since we have none.
* **A drug is never kept out of one group twice, and the screen found it rather than a test**
  (29 December 2026, `table_json` in `pd.py`). Browse's conduction page printed **Dobutamine**
  twice and **Pindolol** twice in its kept-out list and said **18 drugs we kept out** where there
  were 16. Until GtoPdb landed every drug had exactly one row per target, so a duplicate refusal
  could not happen, nothing was looking for one, and the second source created the bug in a
  function nobody edited.
  **The key is the target and the reason, and the action is deliberately not in it**, because the
  two sources word the same non-joining direction differently, agonist against partial agonist,
  and no screen prints which word was used. Two wordings of one refusal are one refusal.
  **The wrong number passed the rule that exists to catch wrong numbers.** "No count on the browse
  screen is typed into its prose" held perfectly: 18 was counted off the list as the page drew. The
  list was wrong, so the count was faithfully wrong, which is the proxy failure one layer up from
  where that rule looks.
  **Found by opening the screen**, which is the practice rule paying for itself in the same session
  it was written down in: 426 tests green, the data correct, the claim correct, and one drug name
  printed twice.
  `test_a_drug_is_never_kept_out_of_one_group_twice`, broken twice, each red then green.
  **Did not measure**: the other five group pages after the fix, of which two were rendered before
  it and had no duplicates to lose; and whether the Lab's own silence text ever showed the same
  drug twice, which it reads from the same list and therefore should have.
* **The QT group is decided by the label, never by the channel.** Blocking hERG in a dish and prolonging QT
  in a person are different claims, and the review we cite says hERG assays throw false positives.
  Verapamil blocks hERG and is not a QT drug. So a drug joins the QT group when its own FDA label warns
  about QT (`data/qt_labels.csv`, `scripts/update_qt_labels.py`, the sentence quoted and shown), and a hERG
  annotation is supporting detail that never carries the claim alone. The matcher throws away negated
  sentences and sentences about another drug, because fluconazole's label warns about quinidine.
  **The label sentence only ever appears inside the QT finding**, never on another card: it was
  on every side of every finding, so a serotonin pair whose drugs happen to carry a QT warning
  printed that warning under a serotonin heading, which is two findings in one card by
  juxtaposition. `test_a_qt_label_only_ever_appears_inside_the_qt_finding`.
* **Conduction has a label route too, and the asymmetry with QT is deliberate** (decided 24 December
  2026, `data/conduction_labels.csv`, `scripts/update_conduction_labels.py`). QT is **label required**:
  a target alone never admits a drug, because hERG binding is noisy and verapamil is the standing proof.
  Conduction is **target or label**, either on its own, because L-type and beta-1 blockade at the sinus
  and AV node is textbook rather than contested, so the mechanism already suffices and the label is a
  second door for drugs nobody annotated. **Do not harmonise them**: label-required conduction would drop
  39 drugs that belong on mechanism, and target-or-label QT would admit every hERG binder.
  `test_the_two_label_gates_are_opposite_shapes_and_the_reason_is_written_down`.
  The whole universe, 345 drugs, yields six: amiodarone, ceritinib and crizotinib are new, and digoxin,
  verapamil and landiolol were already in on mechanism, which is the only cross check the two routes get.
  The matcher is the QT one inverted in one place and tightened in two. Inverted: a sentence naming a
  second drug is kept rather than discarded, because these sentences are often about a pair. Tightened:
  the drug or **its brand** has to be the one causing it, since "Pacerone causes symptomatic bradycardia"
  never says amiodarone; and the quote is scored rather than first-matched, or amiodarone is attributed
  to a sentence about fentanyl. A loose rule produced two false positives, both pinned forever in
  `test_the_conduction_label_matcher_keeps_the_three_and_refuses_the_two`: brigatinib, whose label warns
  about "antihypertensive agents that cause bradycardia" where the bradycardia is theirs, and
  **fluvoxamine**, on "bradycardia with the coadministration of fluvoxamine and diltiazem", which is a
  pharmacokinetic interaction read as a pharmacodynamic one, the exact confusion this project exists to
  keep apart. **Known exclusion: quinidine.** It genuinely is a conduction drug, and its label conditions
  the claim on sick sinus syndrome, so it is a statement about a subpopulation where the other three are
  statements about the drug. One conditional claim in a set of unconditional ones is how a rule rots.
* **The third gate is tissue, and the rule is the evidence's own boundary** (decided 24 December 2026,
  `pd.tissue_verdict`, `gate` column in `data/target_effects.csv`, `data/tissue_access.csv`). Direction
  says which way a drug pushes. **Tissue says where.** A drug can be on the right target, pushing the
  right way, and not act on the tissue the row is about, because the same target sits in more than one
  place or because the drug never reaches the compartment. The test is not a curator's judgement, it is
  a question anyone can check and I can be held to: **would this drug have shown up in the study the
  row's claim rests on?** The evidence a row rests on defines that row's own boundary, and a drug that
  would not have appeared in it does not belong in the group the claim creates. It generalises to rows
  not yet written, which a hand kept exclusion list does not.
  It was found by the conduction route check, and it was live: the site told a pharmacist that
  **amlodipine and bisoprolol both slow conduction in the sinus and AV node**, which is false and is a
  combination people are given every day. 423 pair findings were wrong, 13% of the body side.
  Two shapes, and they need different evidence, which is a real asymmetry rather than an untidy one:
  * **ATC, for the calcium row.** It rests on a paper about current in the sinus and AV node, and WHO
    has already drawn the line: **C08D** is the calcium blockers with direct cardiac effects (verapamil
    C08DA, diltiazem C08DB), **C08C** the ones with mainly vascular effects (amlodipine C08CA). The gate
    is the code, never our opinion, and it catches cinnarizine for free, which is N07CA and not a
    cardiovascular drug at all. **Conservative: no code, no claim**, because being let in by default is
    how amlodipine got here.
  * **A sourced exclusion, for the four brain rows.** They rest on PET occupancy in a living human
    brain, and domperidone is the drug that measurement would fail, which is the whole reason it works
    as a prokinetic. No machine readable register of what crosses the barrier exists, and **ATC cannot
    do it**: domperidone A03FA03 and metoclopramide A03FA01 are the same ATC group and opposite answers.
    So it is `data/tissue_access.csv`, one row per drug with its own paper, default in, and the group
    says in words that it is bounded by what has been checked. Weaker, and said to be weaker.
  `verdict` is `absent` or `opposite`, and they are different silences on purpose: "does not act on
  that tissue" understates **debrisoquine**, an adrenergic neurone blocker whose net effect in a person
  is the reverse of what the group claims, and a pharmacist reading the tissue sentence about it would
  think we had missed the point.
  `test_a_drug_only_joins_a_group_whose_evidence_would_have_covered_it`,
  `test_no_gated_row_lets_a_drug_in_because_we_failed_to_look`.
* **The silences are per drug, not per pair** (24 December 2026). They used to be computed only for a
  drug that joined nothing at all, because the loop in `table_json` hit `continue` the moment a drug
  had one group. Dronedarone is the case that shows why that was wrong: it is in `slows-conduction`
  through the funny current and is refused the calcium route, and under the old shape it had no way to
  say so. Three things wanted the same change and it was done once: the tissue gate, a group page,
  which is "who is not in this group and why" asked of everybody, and a third drug on the Lab, where
  the common case is that two of three share a group and the third does not. Each reason carries the
  `effect` it was refused from, and a refusal for a group the drug is in anyway is dropped, because
  that is a route that did not happen rather than a silence.
* **`data/atc_reference.csv` covers the FDA tables plus the whole pharmacodynamic universe** (widened 24
  December 2026). It walked `cyp.all_drugs()` only, so the Lab's picker outgrew it without anything
  noticing: 136 of 354 drugs had no code, and **every** L-type calcium drug with one was in the FDA
  table while every one without was not. That was invisible until a rule depended on the code, and then
  it nearly shipped as a correct answer for the wrong reason: amlodipine would have been kept out by
  the hole rather than by WHO, which breaks silently the day the hole is filled. Run
  `scripts/update_atc.py --gaps-only` after an FDA rebuild **and after the PD universe widens**.
* **A measurement that cannot tell absence from not-looking will mislead, and mine did.**
  `update_conduction_labels.py` recorded its matches and nothing else, so a drug whose label was asked
  and said nothing looked exactly like a drug with no readable label. The route check read 100%
  agreement off that and I reported it. With the denominator recorded the real figure is **10%**, and
  the 90% is where the dihydropyridines were hiding. Whenever a check reports agreement, make it record
  who was asked, or it is reporting on its own blind spot.
* **Two curated sources contradicting each other stop the update** (`pd.contradictions`, 24 December
  2026), the way an unknown action already does. Dexamfetamine is why: ChEMBL files it a releasing agent
  on NET and DAT, GtoPdb an inhibitor of both, human and primary. Unioning takes the more generous answer
  every time, and here that is the wrong one. This had to be code before the second source existed.
* **The app says out loud where the FDA table stops**, because otherwise he compares us with a commercial
  checker and concludes the app is broken rather than bounded. FDA lists only sensitive and moderate
  sensitive substrates, there is no plain substrate category, so a drug metabolised by an enzyme we cover
  can never be a victim: amiodarone and CYP3A4 is exactly that. `cyp.victimless()` counts it every build,
  currently 59 of 166 drugs and 63% of enzyme-sharing pairs, and `boundaryLine` puts it under the
  same-role and weak answers in the Lab. Never type those numbers into prose, they move with the table.
* The Lab's drug list is the FDA table plus every approved drug on one of our targets: the PK limit was
  never the PD side's, it only inherited it. A drug with no FDA row is marked in the picker and says so on
  screen, so it is obvious why one kind of finding appears and the other cannot.
* Known gaps on the pharmacodynamic side, all open on 21 December 2026:
  * **A pair can be in two effect groups at once and the app only draws one view per finding.**
    `propafenone + sotalol` is the only pair in the current data with both (`prolongs-qt` and
    `slows-conduction`). `pd.findings` already returns both, so this is a view gap, not a data one. Three
    drugs at once will make it ordinary rather than rare, so solve them together.
  * **Three drugs at once.** An effect group is already "which drugs share this effect", so asking it of a
    list of three is the same question and should stay easy. The kinetics is the opposite: the ICH M12
    static model is perpetrator and victim, pairwise, and there is no sourceable three way ratio. With
    three drugs selected the body effects answer for all three and the ratio stays pairwise or says
    plainly that it does not apply. **Never a combined number.**
  * **Every effect group is bounded by a mechanism and not by a risk, so no finding never means no
    risk.** The serotonin group holds serotonin transporter blockade, because that is what the row
    describes and what ChEMBL can tell us. Most of the drugs that actually matter clinically here raise
    serotonin by routes we cannot reach and are in none of our tables: monoamine oxidase inhibitors,
    linezolid, methylene blue, serotonin receptor agonists such as the triptans, opioids with
    serotonergic action such as tramadol, lithium, St John's wort. **Phenelzine is the trap in this
    group**: a monoamine oxidase inhibitor appearing in the serotonin group must not read as the MAO
    gap closing. It would arrive by a different mechanism entirely, exactly as tapentadol does by the
    noradrenaline transporter.
    **Measured when GtoPdb landed on 29 December 2026: phenelzine did not arrive, and the trap has
    not sprung.** Their crawl is by target and monoamine oxidase is not one of ours, so it returned
    no row for it at all. Nothing that joined the serotonin group that day comes by a route this
    note names either: dapoxetine, dosulepin and lofepramine are all transporter drugs and all
    honest members. **The warning stands rather than being closed**, because the day an alias row
    for MAO is added the drug walks in and the group's list will look as if the gap went away. The group is therefore structurally
    incomplete, on purpose, and the app must never let its silence read as reassurance. `#pd-none` in
    the Lab says so in words whenever a pair produces nothing, and the generated `docs/PD_TARGETS.md`
    names the classes we cannot reach. **The group never says serotonin syndrome**, not in its id, its
    legend or its card: we describe a mechanism, we do not screen for a syndrome.
  * **The universe stops at the FDA tables plus the QT labels plus our PD targets.** Widening it is
    nearly free, because `pd_universe()` already derives from `data/target_aliases.csv`: adding the
    serotonin transporter and the D2 receptor on 22 December 2026 pulled in 51 approved drugs by
    itself, citalopram among them, with no new code, and the dopamine and noradrenaline transporters
    the same day pulled in 26 more, methylphenidate among them. Having a target in
    `data/pd_targets.csv` is still not the same as having an effect group, and that is the part worth
    remembering: the dopamine transporter sat in that file for bupropion, modafinil and armodafinil
    for weeks and made no finding at all, because nothing in `data/target_effects.csv` said what it
    does. The row is what turns a target into a claim.
  * **Releasing agents are in the Lab and make no finding, and that is the designed answer.** ChEMBL
    uses `RELEASING AGENT`, and after the monoamine reuptake rows landed on 22 December 2026 the
    drugs it uses it on came into the universe: amfetamine, dexamfetamine, phentermine,
    phenylpropanolamine, pseudoephedrine, benzphetamine and the rest. They are in the picker, marked
    "no body effect claimed", and the Lab says in words that the silence is about the direction of
    the action. `amfetamine + methylphenidate` is the pair to watch: a pharmacist expects those two
    to meet on dopamine and they produce nothing, because our row claims blockade and amfetamine
    releases. A releasing agent row would be a second claim about a different mechanism, and it needs
    its own source showing what releasing does in a person, not what it does to a transporter.
  * **Lisdexamfetamine turned out not to need the prodrug route to be reachable.** It was recorded
    here as having zero ChEMBL mechanisms, and the 22 December rebuild found two: releasing agent on
    both the noradrenaline and the dopamine transporter. So it is in the Lab, in `unclaimed`, saying
    why it makes no claim, like the other releasing agents. The prodrug route is still the right job
    for the cases the FDA footnotes cover, and it is still separate, but this drug is no longer the
    argument for it.
  * **Vernakalant fell between the direction gate and the clinical gate**, found and fixed 22
    December 2026. It blocks hERG, hERG is aliased, and `blocker` is exactly the direction the hERG
    row claims, so it matched. But the QT group is decided by the label, so `groups_for` refused it,
    and the `unclaimed` reason only fired when the direction did *not* match, so it got no reason
    either: not in a group, not in the picker, nothing on screen. `table_json` now tags each
    unclaimed row `direction` or `clinical` and the Lab has separate words for the two, because
    "the source files this action as something else" is untrue of a hERG blocker.
    `test_no_drug_falls_between_the_direction_gate_and_the_clinical_gate` walks every mapped drug.
  * **Doxepin, closed 24 December 2026, and the note here was wrong about the price.** Its only
    ChEMBL mechanism is the histamine H1 receptor, which has no alias row, so after `canonical` it
    has no target, joins no group, earns no `unclaimed` reason, and has no FDA row either. It was in
    the Lab by no route at all: not in the picker, so not typeable, so not askable. This note used to
    say the fix was expensive because 175 other drugs sat in the same position and giving them all a
    reason would make the picker's "No FDA row, and no body effect claimed" a lie about most of them.
    Counting killed that argument: 176 drugs are silent, and **175 of them have an FDA row**, so they
    take the FDA branch of that label and never reach the body one. The lie had nowhere to happen.
    Exactly one drug was invisible, and it was doxepin. The fix is the `known` set in `pd.json` as
    planned, every drug we hold a source row for, QT-label drugs included because foscarnet and
    moxifloxacin are in a group on their label alone. `test_every_drug_we_hold_a_source_row_for_can_be_typed_into_the_lab`.
    It also needed a **fourth silence**: "no rows at all" is untrue of a drug we looked up and found,
    and it points at the wrong gap, so a drug in `known` with no group is told that the rows exist and
    none of them is on a target we claim for. An alias row for H1 would still widen the universe by
    every approved antihistamine, all of them unclaimed, so measure that before adding one.
  * **ChEMBL and GtoPdb contradict each other on dexamfetamine's direction**, recorded 24 December
    2026. ChEMBL files it as a `RELEASING AGENT` on the noradrenaline and dopamine transporters, which
    our rows refuse because they claim blockade. GtoPdb files the same drug as `Inhibitor / Inhibition`
    on NET and DAT, human, flagged primary, which our rows would accept. Two curated sources, opposite
    directions, same drug and same targets. The pharmacology is on ChEMBL's side: amfetamines are
    transporter substrates that reverse transport, not reuptake blockers, so taking GtoPdb's word here
    would manufacture the exact claim the amfetamine note below says we must not make. This is what the
    action gate is for, and it is the first case of two sources disagreeing rather than one source
    being coarse. **A second source therefore cannot simply be unioned in.** Whichever source lands,
    a row where the two disagree has to stop the update the way an unknown action already does.
  * **The heart's light theme lost the signal because the signal pushed the wrong way**, found and
    fixed 22 December 2026. The gate it was holding up is now lifted. Measured by differencing the
    finding's card against the baseline card, which is a clean mask because nothing is lit on the
    baseline and `restMix` equals `recedeMix`, so the only pixels that move are the ones the finding
    lights. Report the distribution of that mask and not one average: a soft marker is a dense core
    inside a wide faint halo, and one tail over the whole mask is mostly halo and understates the
    core by about 1.2.
    The cause was not `TONE.litMix`, which is what the note here used to say. The muscle was always
    fine in light, because mixing rose towards a deep navy goes darker by itself and ACES has
    nothing to bleach: the light QT card measured 6.50:1 at the core with nothing changed. The cause
    was the **emissive**, which only ever adds light. On a dark page that is the whole signal; on a
    pale page it blew the lit sinus node to #F5F7FC, a white dot at 1.27:1 against the tissue it is
    meant to be found against. Three things fixed it, and only the first is code:
    `heart-scene.js` scales every emissive by a `glow` factor read off the luminance of the recede
    tone rather than off a theme name; `--heart-lit` in light became **#16388C**, which is the value
    the synapse already uses, because the two organs are the same cue in the same app and in dark
    they already shared #8FD3FF; and `--heart-inside-alpha` in light went 0.46 to **0.26**, because
    the conduction system sits inside the muscle and we look through it, so on a pale page that veil
    dilutes ink exactly as much as it lets added light through on a dark one, and it had been set
    higher in light for the opposite reason.
    Core of the cue, against the tissue around it: conduction 2.48 to **4.98** in light against 6.90
    in dark, QT **6.50** in light against 4.81 in dark. Light is now at or above dark at every share
    of the mask except the conduction core. `test_the_lit_cue_is_light_on_a_dark_page_and_ink_on_a_pale_one`
    pins the rule underneath all three, from the tokens alone and for every organ: **on a dark page
    the lit tone is lighter than the tone a receded structure takes, and on a pale page it is
    darker.** The synapse had the same bug spelled differently, as `mix-blend-mode: screen` in both
    themes, which adds nothing on paper.
  * **The light heart was a ghost because opening it was an x-ray and not a cutaway**, found and
    fixed 27 December 2026. This is the sequel to the note above, and it is the case where the
    measurement was right and the fault was one step to the side of it.
    First, what was not the fix: on 26 December the conduction wire was made 1.5 times thicker.
    That was real, measurable and worthless. At the size a phone shows the card you cannot tell it
    from the original, and it only reads at 3x. **Reverted.** More pixels of ink that was already
    too faint is not more signal, and a change you can only see at three times magnification is
    not a fix at the size people look at it.
    The cause, and it is one line of arithmetic. Opening the heart dropped every muscle mesh to
    `--heart-inside-alpha` with both faces drawn, which is an x-ray of the whole organ, and an
    x-ray only works on a dark page. **Compositing over black preserves saturation and compositing
    over white destroys it**: black adds nothing to any channel, so the ratio that makes a colour
    saturated survives, while white is added to all three and flattens it. Same token, same 26%,
    and the measured tissue saturation was 0.42 in dark and **0.096** in light. The closed heart,
    which is opaque and composites over nothing, was 0.61 and 0.55, so the muscle was never wrong.
    The translucency was, and only in light.
    The fix is to stop opening the whole organ. Each muscle mesh now also draws a back facing
    opaque **shell**, which exists only while the card is open, and the original mesh becomes front
    faces only. The far wall then carries the body, the shading and the hue, and the front wall is
    the thin window you look through, so `--heart-inside-alpha` means one thing instead of two. The
    wire is drawn with `depthTest` off, because each mesh is a closed volume and some of its far
    faces land in front of a conduction system that is genuinely inside the heart.
    Three tokens followed, and each is a correction of the same mistake at a smaller scale.
    `--heart-recede` in light was `#C2B4BE`, a pale wash: on a pale page **stepping back towards
    the page colour is the same thing as disappearing**, and the receded wire measured 1.11:1. It
    is `#7E6468` now, a mid tissue tone, because receding should cost a structure its chroma and
    its contrast, not its existence. `--heart-wire` is **the same value in both themes**, and that
    is the point rather than a shortcut: the wire is drawn on the muscle, and the muscle is deep
    wine whichever page is on, so what it has to be found against no longer changes with the theme.
    `--heart-lit` in light is `#0A1A4A` and **no longer equals the synapse's**, which it did on the
    grounds that the two organs are the same cue in the same app. They are, but they are no longer
    read against the same thing: the synapse's cue sits on the page and the heart's sits inside a
    dark body. In dark they still share `#8FD3FF`, where the backgrounds do agree.
    One more coupling came apart. `glow` read its "is this a dark page" answer off
    `--heart-recede`, which was right only while that token happened to be a pale wash, and the
    moment it became a mid tone the emissive came back on in light and blew the nodes out again.
    It reads `--page` now, which is the thing the question was always about.
    Measured on the rendered card, amiodarone and verapamil, conduction, 390 px wide, with its own
    green geometry mask built from the same build it measures:

    | | tissue saturation | conduction tube | lit node |
    |---|---|---|---|
    | dark, unchanged | 0.421 | 2.32:1 | 3.17:1 |
    | light, before | 0.096 | 1.11:1 | 1.75:1 |
    | light, after | 0.532 | 2.20:1 | 2.04:1 |

    **The far wall is a pale page's fix and dark does not get one.** It was given to both themes
    for a few hours on 27 December, and dark went from a deep wine organ with atmosphere to a
    brighter glossier cherry that had lost the Midnight lab mood. The number said so too: dark's
    tube was the only measurement that went down, 2.32 to 2.16. The fault was never in dark. The
    x ray only fails over white, so only the pale page needs a wall behind the cavity, and
    `farWall` now comes off the same `--page` probe as `glow`. **This is one question asked once
    and read twice, which is the opposite of the `--heart-recede` bug, where one value stood in
    for a question it was not about.** Dark is pixel identical to where it started, 0 of 59125,
    and so is light to the version that was signed off. The closed card is identical in both.
    **Did not measure**: the QT card like for like. Its lit cue in light measures 2.06:1 mean and
    3.28:1 at its core against the unlit tissue on the same card, but CLAUDE.md's 6.50:1 came from
    differencing against the resting card, which is a different instrument, so those two numbers
    must not be compared. Also unmeasured: the synapse, which shares `TONE` but not these tokens;
    the heart on the Molecule screen at its other size; and anything above 390 px wide.
    Two instrument notes, because both cost real time. A hue mask cannot find the wire: the gold is
    red dominated and `g - b` peaks at 9, so the wire has to be repainted `#00FF00` in a throwaway
    build to get its geometry. That build needs `NoToneMapping`, or ACES compresses a bright
    emissive green to `[184,185,154]`, a desaturated near white that reads as the gold it was
    meant to replace. And **eroding a wire mask to its core lands on the nodes**, which are the
    thickest part of it, so a "wire core" figure was quietly reporting the lit cue's contrast under
    the wire's name. The mask paints lit nodes blue and unlit tubes green for that reason.
  * **Paid, 24 December 2026: the `--heart-*` and `--syn-*` colours are in `web/css/tokens.css`.**
    They were in the two prototype pages, which broke the one rule about colours, and the plan was to
    move them once the look was signed off. The Lab forced it rather than the sign off: a body finding
    now draws an organ inside its own card, and an app screen cannot read a colour that only exists in
    an unlinked prototype. The surface set the two pages shared (`--panel`, `--tray`, `--line`,
    `--muted`, `--faint`) came with them, verbatim and new to the app. Both pages now link
    `tokens.css` and `organ.css` like the Lab does, so neither can drift from it. The dead `--organ-*`
    tokens went with `pd-organ.js`. `tests/organ_check.mjs` reads its palette out of `tokens.css` now,
    and the lit cue test refuses any page that sets an organ colour of its own again.
  * **Reachability**, found four times now. It has its own section below, read that one.
  * **Partial agonism at D2 is the next row to propose after the monoamine reuptake ones.** The action
    gate correctly threw aripiprazole, brexpiprazole and cariprazine out of the D2 blockade group,
    because a partial agonist is not an antagonist. Aripiprazole is one of the most prescribed
    antipsychotics there is, so leaving it silent indefinitely is the reachability failure in a new
    place. Its source has to show more than "aripiprazole is a partial agonist", which is a binding
    fact: it has to show what high D2 occupancy by a partial agonist does to dopamine signalling in a
    person, ideally PET occupancy in patients alongside the clinical effect, because the whole point of
    that class is that occupancy above 80% does not produce the extrapyramidal symptoms an antagonist
    would at the same number. Until that row exists these drugs sit in `unclaimed` and say so.
  * **Tapentadol arrives by the noradrenaline transporter and that must not read as if the serotonin
    gap closed.** It is an opioid with a monoamine action, and the serotonin note above names opioids
    with serotonergic action as a class we cannot reach. A NET row makes tapentadol reachable by a
    different mechanism entirely. The drug being in the Lab says nothing about the gap it was named in.
* **A finding is never described by how the app is built** (27 December 2026, and it is a rule
  rather than a fix because it will happen again). A body finding opened with a purple chip
  reading "A different kind of interaction" over a heading reading "In the body, not in the
  liver", with the actual claim, "Both slow the heart's electrical conduction in the sinus and
  AV node", directly underneath. So the card explained **what it is not**, above the line saying
  what it is. Different from what: he has never been told there are two engines in here and he
  should not have to care. It was a leftover from the months when clearance led the page and a
  body finding had to justify existing. **Findings lead now, so nothing apologises for being the
  answer.** The chip is gone, the claim is the heading, and "Nothing about this changes how much
  of either drug is in the blood" stays, because it tells a pharmacist not to expect a dose
  change, but as a supporting line inside the card rather than the first thing read.
  **Body side and clearance side are how this was built. On screen there are only drugs,
  enzymes, organs and sources.** The sweep of the other answer shapes found three more: "with no
  victim and no perpetrator **the PK model** has nothing to say", which names a module of ours as
  the thing with nothing to say and is now "there is no ratio to work out"; "**This side** is
  built from the drugs FDA uses as clinical examples", now "these enzyme and transporter tables
  are"; and two organ legends reading "**no pharmacodynamic finding** for this pair", where
  finding is our own word for our own output, now "nothing is claimed here for this pair".
  **The one exemption is `about.html`**, whose whole job is telling a stranger how this was built
  so they can decide whether to trust it. "The clearance side is FDA's own example tables" is the
  right sentence there and the wrong one over a finding.
  `test_a_finding_is_never_described_by_how_the_app_is_built` holds a list of phrases, so it
  catches the habit only in the shapes it has already taken: it is a tripwire, not a proof.
  **With one finding the heading is that finding word for word** and the card drops its own copy,
  because saying it twice in two sizes is the same noise the chip was. **With two it cannot be
  either without choosing, and must not be both joined up**, which would be a combined claim with
  no source, so it names the organ and the count and each card keeps its own claim.
  `test_the_body_findings_heading_is_the_claim_itself`.

* **Browse, the question the Lab cannot ask** (27 December 2026, `web/js/groups.js`,
  `web/css/groups.css`, routes `#groups` and `#groups?e=<effect>`). The Lab asks what two drugs
  do, which needs a pair before it answers anything. Browse asks **who else is in here**, which
  the data already answers per drug and which had no screen. One index of the groups by organ,
  one page per group: what we claim the target does and who says so, the drugs we hold, the
  drugs a gate kept out and why, and where the group stops.
  **No count anywhere in it is typed in.** Every number is counted off the table as the page is
  drawn, because a number in prose is a number that goes stale the next rebuild and nothing
  notices. `test_no_number_on_the_browse_screen_is_typed_into_its_prose`.
  **The curiosity line comes first here and nowhere else.** Everywhere else it follows an answer,
  because an answer is the thing being qualified. Here the page is a list of drug names under a
  heading about the heart, which reads as a warning list from the first glance, so the sentence
  that says it is not one has to arrive before the names do.
  **The refusals are grouped by the gate, not listed by the drug**, and that is the half of the
  screen no other tool has. The first version printed one paragraph per refused drug, which on
  the conduction group was six dihydropyridines saying the same sentence with a different ATC
  code and four beta-1 agonists saying another one four times: 4,197 px to say three things, and
  it read as fourteen separate judgements when it is three rules applied fourteen times. Saying
  the rule once and naming who it caught is both shorter (2,908 px) and truer, and it is the same
  position as everywhere else here, that a rule applied to the table beats a decision per drug.
  The two sourced tissue exclusions keep a paragraph each, because there the reason really is
  about that drug and carries its own paper.
  **No fourth tab, no index, one way in: the group's own name inside a claim** (decided 27
  December 2026, after it was built with three routes and an index of all six groups). Browse is
  not a destination. It is the Lab's own question the other way round: a pair asks whether these
  two collide, a group asks who else is in this one, and that is the same relationship three
  drugs at once has. So the route in is the effect group's name **wherever it already appears**,
  which is inside the claim: he reads "both slow the heart's electrical conduction in the sinus
  and AV node", taps the part of it that names the group, and sees who else is in there with the
  exclusions beside them. The way out is a drug name, which puts that drug in the Lab's first
  field. **Lab, group, Lab**, and a loop needs no front door.
  The index and the other two routes went together, because they were the same mistake: a tab
  would have given browse its own blank first screen and its own orphan problem, and an index
  reached from the Lab's examples and the Lab's silence is that screen without the tab. **This
  project has had four orphan pages already.** `#groups` with no group in it falls back to the
  Lab rather than to an empty page.
  `test_a_group_is_reached_by_its_own_name_inside_a_finding_and_by_nothing_else`.
  **Two data rules the screen needed and nothing was checking.** A drug may never be both held
  and kept out of the same group, which the python already enforced by dropping a refusal for a
  group the drug is in anyway, and which browse is the first place to print one above the other.
  And every refusal must land in a group: a direction refusal carries a target and no effect, so
  browse reads the group back off the target, and a refused target that is not in the effect
  table would leave its reasons on no page at all.
  **Measured**: page height and heading order at 390 px on three group pages, every tap target on
  them, both themes on the group page, the loop end to end in the browser (claim link to group,
  drug name to Lab, `#groups` with no group to Lab), and the three clearance silences and the
  Molecule screen after the architecture sweep changed strings in both. **Did not measure**: the
  other three group pages in light, anything above 390 px wide, the screen with a slow connection
  where `pd.json` has not arrived and the placeholder shows, and anything about the
  Molecule screen, which browse now links into once per drug name.
  **One thing the list found immediately**, which is the argument for writing it: the ATC code
  beside a kept-out drug was `--faint`, 4.18:1 in dark and 3.39:1 in light at 12 px, under a rule
  that wants 4.5. The code is the whole reason that drug is out, so it is `--text-secondary` now,
  8.92 and 7.13.
  **A drug name on this screen is a chip, in the app's own vocabulary** (27 December 2026). The
  first version drew them as plain links, and thirty underlined names in a loose grid read as raw
  hyperlinks pasted into the page when they are the main content of it. Everywhere else here a
  drug you can act on is a chip: the pair fields, the example pairs, the clearance roles. Two
  states, because the two lists are two sets: a drug we hold is a filled chip, a drug a gate kept
  out is **the same chip hollowed out**, dashed and unfilled, carrying its own ATC code. The edge
  of the hollow one is `--faint` rather than `--chip-line`, and that was measured rather than
  chosen: a filled chip has its fill to give it a shape and the border only refines it, but an
  unfilled chip **is** its border, and `--chip-line` composited onto the page is 1.35:1 in dark
  and about 1.2:1 in light, which is not an edge at all. `--faint` is 4.18:1 and 3.39:1. The light
  figure is under this project's 3.95 floor for a graphical distinction and over the 3:1 a
  control's boundary needs, and the judgement is that the boundary is all it carries: which set a
  drug is in is said by the heading above it and the rule beside it, not by a dash pattern.
  **Not measured, and worth knowing**: a filled chip's own fill is `#F3F6FB` on white, which is
  about 1.07:1. It reads as a shape on screen and it is the whole app's chip, not this screen's,
  so it is recorded here and not changed here.
  **The claim's underline is 1 px at a 6 px offset**, not 2 px. On a three line heading a 2 px
  accent rule is a lot of ink for a signal that only has to say "this part is a link", and the
  judgement is against the page rather than against the rule that links are underlined. Measured
  at 200% text zoom, which is where an inline link inside a heading usually breaks a layout: the
  heading goes 21 px to 42 px, the link wraps to six lines, it stays contiguous and the document
  has no horizontal overflow. **The pair fields clip their drug names at that zoom**, which is a
  component older than this change and is recorded here rather than fixed in it.

* **A model that predicts interactions: two refusals that stand, and one path being explored**
  (27 December 2026, after counting rather than arguing). The sketch this came from is deleted
  on purpose: this repo is for a pharmacist, not a place to think out loud about models.
  * **Pair prediction is refused permanently**, and the reason is arithmetic. A pair finding is
    `groups(a) ∩ groups(b) ≠ ∅`, so the 2,709 positive pairs carry nothing the 143 drug
    memberships do not. Training on pairs is **leakage by construction**, not leakage a split
    can fix, and a pair compounds two errors besides.
  * **A prediction with no visible method and no error rate is refused permanently.** That is the
    DDInter problem in our own voice: a verdict nobody can weigh.
  * **The honest unit is drug to group, and it is small.** 354 drugs by 6 groups is 2,124 cells,
    **174 positive**, smallest group **nine** members. And the feature that would predict best,
    ChEMBL's target and action, **is the label's own input**: `groups_for` is a function of it.
    What is left is structure, which makes it ordinary ligand based target prediction.
  * **Being explored, after browse: per drug role prediction from structure, never pairs.** Four
    conditions, and they are what make it interesting rather than only safe. It appears **only in
    a true gap**, never where we hold a sourced answer, never beside a finding, never softening a
    silence about a pair. It is **visibly a different kind of thing**, not the shape of a finding
    and not the same card, so a glance tells you which claims have a paper behind them. It
    **states its own error rate on screen beside the prediction**. And it carries **no severity,
    no advice and no suggestion about what to do**: a predicted role and nothing after it.
    The reasoning for the change: this is not a clinical tool, it says so on every screen, and a
    prediction that shows its own method is an argument rather than an assertion, which is what
    the app does everywhere else.
  * **The first step is a measurement, not a build.** What open model or dataset is actually
    usable, checking what DrugBank derivation means for a public repo before anything is
    downloaded, since TDC and DeepDDI are both DrugBank derived. How it performs on drugs it has
    not seen, **measured here and not quoted from a paper**, against the FDA table, which is a
    held out test set we did not build for this and is therefore the best kind. And **how often
    it is confidently wrong**, which is the number that decides whether this is interesting or
    embarrassing. If it comes back weak it is dropped and not raised again.
  * **Dropped: the fingerprint neighbour idea.** **Kept: the refusals worksheet**, as what it is,
    a way to find mistakes in our own table, because the 40 recorded refusals are where our
    errors live rather than the sources'. The GtoPdb crawl is already measured at 28 drugs that
    are in the Lab by no route and waits on GtoPdb itself. **GtoPdb landed on 29 December 2026** and the real figure was 18, so the worksheet is now the thing waiting rather than the source.
* Parked until after Christmas, do not lose it: retrieval evaluation. A grading page plus
  `scripts/eval_ranking.py` to score `rank.py` on precision@3 and nDCG@3 against graded judgements, source
  coverage against the complete FDA and EMA lists, and Mistral faithfulness from the guard pass rates in
  `outputs/llm_calls.jsonl`. The pipeline is not RAG: no embeddings, no vector store, no query time
  retrieval, so the usual RAG metrics do not apply as they stand.
* Hosting: GitHub Actions for the daily job. The app is a **static web app on GitHub Pages** (HTML, CSS,
  JavaScript with three.js), `web/index.html` at the main address, the portfolio page at `/about.html`, reading the
  JSON the pipeline writes. `scripts/build_site.py` checks `brief.json` against `data/brief.schema.json` first, a
  broken day keeps the previous brief and alerts me.
* **Two lanes** (decided 30 October 2026): Clinic (interactions, PK, TDM, dosing) gives 2 cards, Discovery
  (new approvals, first in class or first in human, phase 3 results) gives 1. A lane short on items hands its
  slots to the other. Every card has a `lane` field. An Interaction card that names the molecule of the day goes first (`pipeline.lead_with_interaction`). Nothing is shown twice: `history.py` reads earlier briefs.
  * Clinic sources: PubMed, bioRxiv, medRxiv, ClinicalTrials.gov, Lareb signals (RSS items with an ATC code,
    titles kept in Dutch). A Lareb signal not shown before always takes one of the two Clinic slots.
  * Discovery sources, in priority order: EMA (medicines JSON, positive opinions and EU authorisations, no
    generics, biosimilars or negative opinions), FDA novel approvals page with openFDA as backup when the page
    parses to zero rows, ClinicalTrials.gov phase 3 with recent results, PubMed first in human.
  * Molecule of the day comes from the discovery card when PubChem knows it and it has at most
    `MAX_HEAVY_ATOMS`, otherwise the old logic.
  * Toxicology lane (optional): a new EUDA initial report, risk assessment, control decision or alert on a new
    psychoactive substance replaces the lowest Clinic card that day. Read from the Irish HRB National Drugs
    Library (drugsandalcohol.ie NPS subject page plus record pages for the date added), never from
    euda.europa.eu, which sits behind a Cloudflare challenge. Links to the EUDA page when the record has one,
    otherwise to the library record. The "why" line is a fixed sentence about the EU process per kind.
  * CBG-MEB is not in yet: no machine readable feed found, the RSS link only exists in a JavaScript popup.
    Add it to Discovery below EMA once the owner pastes that link.
  * **Farmanco, not EMA, is the shortage list he would actually work from** (recorded 27 December
    2026, after Open-EMA's shortages were assessed and turned down). EMA's register is 87 records
    kept since 2013, central authorisations only, so it is a register rather than a feed and it is
    not the list on a Dutch hospital pharmacist's screen. Farmanco is the KNMP's Dutch shortage
    monitor and is the right source if a shortage lane is ever wanted. Nothing is built, no feed
    has been looked for, and this is here so the thought is not lost rather than as a plan.
  * Never work around a bot block. fda.gov only needs the honest `config.HTTP_HEADERS` user agent.
* Out of scope for now: notes helper, case of the week, Dutch translation, brand names.

## Design rules
* **The design is decided: read `docs/DESIGN.md` before touching any front end.** Direction "Midnight lab":
  dark mode (deep space navy) is the default, a white light mode via a toggle. Clean glass 3D molecule on a calm background
  as the hero, jewel topic tags, Space Grotesk plus Inter.
* All colours live in one tokens file for the web app (and `config.PALETTE` for the Python figures).
  Never hardcode colours elsewhere.
* The old Poppins, light navy poster style is replaced. `report/poster.py` and the matplotlib figures should
  follow the new tokens when they are next touched.
* Every run writes `outputs/YYYY-MM-DD/` with `figures/`, `data/` and `poster.html`. Never only CSVs,
  always figures too.
* Demo runs write `outputs/demo/` instead, which is in `.gitignore`. `config.dated_output_dirs()` skips it


## Which rules are checked

`docs/RULES.md` lists every rule in this file and in `docs/DESIGN.md`, each marked tested, open or
care, with the test named. Written on 26 December 2026, when the one dark accent rule turned out to
have drifted for weeks because nothing was looking. Add a rule there when you add one here, and if it
is cheap to check, add the test in the same commit. A test that cannot fail is a suggestion too, so
break the rule on purpose once and watch it go red before you trust it.

## The instrument is part of the code, and it has been the bug three times

A measurement is written by the same hands as the thing it measures, and it is not reviewed,
not tested and usually thrown away afterwards. So it is the least trustworthy code in the
repository and it keeps producing confident, wrong numbers that then get acted on.

* The conduction route check counted matches and never counted silences, and reported 100%
  agreement where the truth was 10%.
* A wire mask eroded to its core landed on the nodes, which are the thickest part of the wire, so
  a figure labelled "wire" was reporting the lit cue.
* The accessibility scanner read a translucent card background as if it were opaque and reported
  white text on white: 35 contrast failures, every one of them invented. Fixed, it then called a
  real improvement a regression, because the modern CSS srgb notation a browser hands back has
  channels running 0 to 1, not 0 to 255, and a naive number-grab reads white as near black.

**Composite the layers down to the page before measuring contrast, or you are measuring your own
code.** And more generally, before believing any measurement you wrote this afternoon: feed it a
case whose answer you already know and watch it get that one right. A ratio of exactly 1.00 for
text on its own background is not a finding, it is a bug, and so is any figure that is suspiciously
round, suspiciously extreme or suspiciously unanimous.

**And when instruments disagree, the outlier is the instrument far more often than it is the
finding** (29 December 2026, the rule in full is at the top of `docs/RULES.md`). Four more
instrument faults landed in one day and three of them were caught this way. A faked network test
driving the shipped code, a live run of the same code and the app's own console all said
levothyroxine sodium folded; one DOM reader said it had not, and that reader was sampling a twenty
second lookup at seven seconds. **The reflex to resist is re-running the dissenter**, because a
broken instrument is deterministic and says the same thing every time, which feels like
confirmation. The other two faults that day were the same shape one layer down: a measurement of
what GtoPdb adds, taken with a reader that had already been widened to include GtoPdb, so it
answered zero; and an agreement check whose baseline came from a file the crawl no longer wrote
to. **Both read the after state and called it the before state**, which is the control problem in
a measurement rather than in a screenshot.

## A value used as a proxy for something it is not is a bug waiting on an unrelated edit

That is the whole rule. It does not announce itself, because while the proxy and the real thing
agree, nothing is visibly wrong, and the bug is only created later by an edit that had no reason
to think about it.

The case that named it: `glow`, which decides whether the heart's emissive helps or bleaches, read
its answer off `--heart-recede`. That worked for weeks, because the light recede tone happened to
be a pale wash and "the recede tone is pale" happened to coincide with "the page is pale". Then
the recede tone had to become a mid tissue colour for a reason of its own, and the emissive
switched back on in light and blew the nodes out, in a commit that was about something else
entirely. The token was never asked the question it was answering.

The tell is that you can say what a value **means** and what it is being **used to decide**, and
they are two different sentences. When they are, name the real question and compute it once.
`farWall` and `glow` both come off `--page` now, and that is fine: that is one question asked
once and read twice, which is the opposite shape.

Two more of these are already recorded below. The conduction route check used "matches found" as
a proxy for "agreement", and a wire mask's eroded core as a proxy for the wire, when it was
actually the nodes.

**The third case, and it is in a different file again** (28 December 2026). The scene's and the
legend's fallback for an element they had no colour for was `--atom-cl`, which means "the colour
of chlorine" and was being used to decide "the colour of an element we have no colour for". Two
sentences, two tokens, and the second one did not exist, so cisplatin was drawn in chlorine's
violet with the word **Chlorine** printed under it. The fix is the same fix a third time: name
the real question, make it its own token, read it everywhere. Three of these now, in the heart's
tokens, in a tag's text colour and in a molecule's atoms, which is why this is a pattern and not
three bugs.

**And the tell, sharpened on 27 December 2026, because the rule was already written here and it
happened again anyway: if you can write the token's meaning as two sentences, it is two tokens.**
`--tag-text-on-cobalt` means "white, because cobalt is the one jewel dark ink cannot sit on at
2.6:1". It was being read on plum, where it was deciding "the text a tag needs". Two sentences,
two tokens, and the second one already existed: `--tag-text`. The cost was a badge at 3.86:1
under a rule that wants 4.5. `--heart-recede` was the same shape and the fix was the same shape:
name the real question, compute it once, read it everywhere. A token whose name contains the
word it is conditioned on is the easiest case to spot, and it is still the one that got through.

## When you fix by measuring, write down what you did not measure

Four times now a measurement has been right and the problem has moved to the thing beside it.

* The conduction route check counted matches and not silences, so it read 100% agreement where the
  truth was 10%, and the dihydropyridines were hiding in the part it never counted.
* The organ light theme measured **cue against tissue** and got it right, 2.48 to 4.98. Nobody measured
  **wire against tissue**, and in light the gold conduction system, which is the anatomy the whole
  finding is about, had gone.
* Then **wire against tissue** was measured, correctly, and answered with a thicker wire, because
  the measurement said the wire was faint and said nothing about why. Nobody measured **tissue
  against nothing**: the tissue had no density to sit the wire on, and the thickening was a day
  spent adding pixels of invisible ink. Measuring the two things a ratio is made of is not the same
  as measuring the ratio, and the denominator is the one that gets forgotten.
* `test_a_body_finding_is_never_below_the_drug_fields` measured the position of **body** findings and
  held. The PK conclusion slid into the spot the body one had left and sat below the fields for weeks.
* **410 tests green while a whole section of the browse screen was visibly wrong** (27 December
  2026). Deleting the dead styles for the index and the old entry points took `.groups-rule` and
  `.groups-aside` out with them, so every refusal rule rendered at display weight and **outranked
  the h2 it sits under**. Nothing in the suite looks at visual weight, so nothing could have gone
  red: the tests asked whether the rules were grouped, whether the counts were computed and
  whether the routes were right, and every one of those questions sat beside the one that
  mattered. **I found it by opening the screenshot**, which is the only thing that catches this
  class, and the fix is not another test.

The specific shape is worth naming, because it is a way of editing rather than a way of
measuring: **a slice-based edit removing a block it was not aimed at.** Cutting from one marker to
another takes everything in between, and what is in between is whatever was appended since. The
tell is a diff that is bigger than the change, and `git diff --stat` shows it in one line.
Nothing in a test suite that checks behaviour can see it, because the file still parses, the
selectors still exist and the page still renders.

**And the practice, which is the part that was missing** (28 December 2026). Every entry above
diagnoses the same failure and none of them said what to do about it, so it happened again: four
commits touching pages and tokens, every test green, and the two screens I had not edited went
unopened. Today's molecule was three faults at once, on the screen that arrives by itself every
morning, and I found it because he opened it. So:

**After anything that touches a scene, a token or a shared page, look at every screen, not only
the ones you edited.** Not a test, not a diff, the rendered screen, in both themes. It is five
minutes and it is the only thing that catches a visual fault, because nothing in a test suite
looks at what a page looks like.

The shape is always the same: one thing measured well, and the fault one step to the side of it, in
the place the measurement could not see. So, every time:

**A fix that rests on a measurement states, in the same commit, what the measurement did not cover.**
Not as an apology, as a list. Three lines is enough. "Measured X against Y. Did not measure: X against
Z, W against Y, anything on screen N." Writing the list is what finds the next bug, because the thing
you are about to leave out is usually already obvious once you have to name it.

A test gets the same treatment, and the name is part of it: a test named after one of its cases only
guards that case. Name it after the rule.

**And the name is a promise, not a label** (27 December 2026). A test named for an outcome must
assert the outcome. If the outcome is out of reach, name the test for the mechanism it actually
checks, so nobody is reassured by the title.
`test_the_pair_can_be_changed_without_scrolling_to_the_bottom` asserted that the stylesheet
contained `position: sticky` and that lab.js contained `field.focus()`. Five assertions, all
green, every one about the mechanism, and **the mechanism was the bug**: `field.focus()` on a
field near the end of a 3,840 px page is the call that scrolls you to the bottom. The title said
the outcome was guarded and nothing was looking at it. That is worse than a test named after one
of its cases, because a narrow name at least tells the truth about its own reach.

## Reachability, a standing review step

Four times now a finding has been correct, tested, deployed and invisible. This is its own category of
bug, it passes every correctness test, and it is not caught by writing more of them. So it is a question
to answer in words, in the change itself, every time:

**If this change adds, removes or alters a finding, say how someone reaches it.** Name the route from the
morning push. If there is no route, that is the bug, and it ships with the change or the change waits.

The four, so nobody has to rediscover the shape of it:
1. The body finding sat below the search fields, under a heading announcing the opposite. Correct and
   rendered for 98% of pairs, and nobody got to it. `test_a_body_finding_is_never_below_the_drug_fields`.
2. `web/heart.html`, `web/synapse.html` and `web/molecule-lab.html` are pages nothing links to,
   which is the same failure by design. `test_the_unlinked_prototype_routes_are_deliberate` pins which
   routes are deliberately unreachable, and every one belongs in that list until it enters the Lab, at
   which point the test is where that is said out loud. `web/pd-organ.html` was the fourth and is
   deleted: it was the schematic heart the real mesh replaced, and the only way off that list which is
   not "it went into the Lab" is to go.
3. The Molecule screen hides the way into the Lab unless the drug has an FDA row, so 106 of the 147
   drugs with a body finding offer no route at all. The button goes by either list.
4. The action gate dropped 12 drugs from `pd.json` and they fell straight out of the Lab's picker with
   it, aripiprazole among them. **Removing a claim must never remove the drug.**
   `test_taking_a_false_claim_away_does_not_take_the_drug_out_of_the_lab`.
5. The organ views went into the Lab on 24 December 2026 and the route was half built for a few
   hours. A body finding draws its own organ, and the Lab is reached from the Molecule screen, from
   the interaction box on Today, or by typing a pair. But the interaction of the day was picked by
   `cyp.daily_pair`, which only ever chooses a clearance pair, so the one route that arrives by
   itself every morning could never land on a body only pair, and a drawing of a synapse was
   something he had to go looking for. **Closed the same day**: `pipeline.pick_pair` alternates by
   day, odd ordinals drawing from `pd.all_pairs`, the brief carries `pair.kind` and the box on Today
   names which kind it is. A pair out of the news still wins and is still a clearance pair, because
   `cyp.interacts` is what finds it. First body morning: the brief dated 25 December 2026,
   desipramine and viloxazine, which lands on the phone on the morning of 26 December.
6. Not a failure, the step working. The conduction label gate on 24 December 2026 adds a finding to
   about 120 pairs, so the question gets asked before it lands. All six drugs are in the FDA table, so
   every one is already in the Lab's picker and typeable; `pd.all_pairs` is derived from the groups, so
   the new pairs enter the alternating interaction of the day by themselves on the next odd day; and
   amiodarone and verapamil, the pair that started this whole line of work, is reached from the Molecule
   screen's button as well, because both drugs have an FDA row. No new route was needed, which is what
   it looks like when the universe widens rather than a view being added.

## Code conventions
* Python, modular, one job per module.
* Comments read like the owner wrote them: short, first person, casual. No dashes as punctuation in
  comments, docs or UI text. British spelling in prose.
* No invented facts. Interaction roles only from `data/cyp_reference.csv` and `data/transporter_reference.csv` (both from the FDA page).
  Model values are illustrative and labelled as such. Every news card links to its source.

## Status
Built and tested (`pytest -q`, 306 tests, and `python run_daily.py --demo`):
config, sources, ranking, plain cards, PubChem module with offline fallback, RDKit properties,
FDA table lookups, ICH M12 static model (inhibition and induction), all figures, HTML poster,
ntfy notifier, GitHub workflows, the web app in `web/`.

**First live run on 30 October 2026** (`--no-push`): all four news sources and PubChem work
(PubMed 28, bioRxiv 7, medRxiv 2, ClinicalTrials.gov 20). One fix was needed: PubMed took the DOI
from the paper's reference list, so `parse_articles` now only reads `PubmedData/ArticleIdList`.
The ntfy push reached the topic on 30 October 2026, the phone check is the owner's. When no pair
comes from the news, `cyp.daily_pair` picks one from the FDA table by date.
Use a virtualenv in `.venv/`, it is ignored by git.

## Next steps, in order
1. Pipeline: done.
2. Push: done.
3. Design: done.
4. Public repo: done.
5. Push fix: done. The job runs at 18:17 UTC, the push is scheduled for 07:30 Europe/Amsterdam the next morning.
6. Today screen: built, look to be fine tuned later.
7. Molecule screen: built. One canvas moves between Today and Molecule.
8. Lab screen: built. `web/js/m12.js` is checked against the python by `tests/m12_check.mjs`, numbers come through `data/model.json`.
9. Shorter headlines: built in `summarise/headline.py`, plain rules. Mistral 7B writes them when it runs, the plain rules are the fallback.
10. Technical work, in this order: reliability, source health, content correctness, transporter data, clean-up.
    Later, parked on purpose: fine tuning the molecule look, restyling the poster and figures, a design review.
    In between, feedback from a pharmacist on the Lab: too kinetic, too many sliders. The Lab is now a visual story in three steps
    (`web/js/lab-story.js`, live since 6 November 2026), the old sliders and charts sit under "For the nerds". One structure per drug in
    `web/lab-structures/` (`python scripts/build_lab_structures.py` after the FDA tables change). The organ per transporter
    (`halflife/interactions/organs.py`, in model.json) is textbook, not from the FDA table, a pharmacist should check it.
    No `study_ratio` exists in brief.json yet, so until the pipeline gets one the number is always the illustrative one.
    Step three of that story is a blood vessel cut open with red cells, the drug's own molecules flow in it and their number is the level.
    The Molecule screen can look up any molecule (`web/js/lookup.js`): PubChem from the browser by name (salts become the parent, a brand or
    US name shows as the INN), properties from PubChem, shape from PubChem 3D, else `web/structures/<CID>.json` (RDKit, prepared by hand with
    `python scripts/build_structures.py` for every drug in the Lab's tables plus `data/big_molecules.txt`, only where PubChem has no 3D), else
    OpenChemLib in a web worker (`web/vendor/openchemlib/`, 9.25.0, loaded only then, vancomycin takes about 20 s on a laptop). The search lives in
    the address (`#molecule?q=`), Today always goes back to the molecule of the day.
11. A test week on my phone.
12. Christmas handover: his own ntfy topic, QR card.

## Helpful skills
From github.com/K-Dense-AI/claude-scientific-skills, only these were used as references:
`paper-lookup` (PubMed, bioRxiv, medRxiv), `database-lookup` (ClinicalTrials.gov, PubChem),
`rdkit`, `pkpd-modeling` (ICH M12 formula). No need to install the other 170.
