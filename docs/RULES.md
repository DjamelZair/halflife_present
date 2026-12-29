# Which rules are checked, and which depend on care

Written on 26 December 2026. The one dark accent rule sat in `docs/DESIGN.md` for weeks while four
things quietly adopted its tokens, and nothing failed, because nothing was looking. A rule nobody
checks is a suggestion. So every rule in `CLAUDE.md` and `docs/DESIGN.md` is listed here with one of
three marks.

* **Tested.** A test fails if the rule is broken. The test is named.
* **Care.** No test, and the reason is given. These are the ones a reader has to hold in their head,
  and the list is deliberately short so that is possible.
* **Open.** Testable and not tested yet, with what it would take.

Two working rules, from the ones below:

* A test that cannot fail is also a suggestion. Every test added on 26 December 2026 was checked by
  breaking the rule on purpose and watching it go red, then restoring. Do that for the next one too.
* A rule that says "so it can never drift" is making a promise. Something has to keep it.
  `docs/PD_TARGETS.md` said exactly that and nothing regenerated it.

## Two rules that predict the next fault rather than describing the last

Added 29 December 2026. Everything below this section is a list of cases. These two are the
shapes those cases keep coming back in, so they are above the list and not in it.

### A name that describes an answer is reusable, and therefore misusable

Five times now a value has been read to decide something it does not name, in five different
files: `--heart-recede` deciding whether the page was pale, `--atom-cl` deciding the colour of an
element we hold no colour for, `--tag-text-on-cobalt` deciding the text a tag needs, and twice in
a measurement rather than the app.

**The generative cause is not bad naming. It is that the thing being decided has no name at all.**
When you need a fact the system does not hold, you reach for the nearest value that currently
agrees with it, and while it agrees nothing is visibly wrong. The bug is created later, by an edit
that had no reason to think about it. Every fix has been the same fix: *name the real question,
compute it once, read it everywhere*. `--page` exists now because "is the page pale" needed a
name; `glow` and `farWall` both read it, and that is one question asked once rather than one value
doing two jobs.

Naming matters, but downstream of that. **A name that describes an answer** (`--text-primary`,
`--heart-recede`, `--tag-text-on-cobalt`) is easy to point at a different question, because answers
are reusable. **A name that describes a question** is almost impossible to misuse. So when the tell
fires, the fix is not a better name for the value you borrowed, it is a name for the question you
were really asking.

**The tell, and it is greppable.** A token read to produce a boolean, inside a comparison or a
conditional, is a proxy unless that token exists to answer that question.
`test_a_token_is_never_read_to_answer_a_question_it_does_not_hold` checks it, allows `--page`
because that is what `--page` is for, and was verified by restoring the historical `glow` bug and
watching it go red. It is a tripwire, not a proof: a proxy computed three functions away is
invisible to it, which is why the paragraph above it is the part that generalises.

### A measurement goes through the app's own entry point

This one is the loudest, because it has caused three faults in two days and all three were
confident, specific and wrong.

* The `cids_type=parent` script asked PubChem the same question twice, because that parameter is
  silently ignored on the `/property/` endpoint and works only on `/cids/`, which is what
  `lookup.js` had always used. It reported that **nothing anywhere folds**, across 4,339 names.
* The screenshot driver set `document.documentElement.dataset.theme` directly. `paintTheme()` in
  `app.js` also calls `scene.setTheme`, `setStoryTheme` and `repaintOrgans`, so the CSS flipped and
  every canvas kept the other theme's paint. It reported the Molecule screen's heading at
  **1.20:1** in light. Switched the way the app switches it, the same heading measures **16.38:1**.
* The ImageMagick mask reported success while ignoring the mask.

All three reconstructed something the app already does correctly, and the reconstruction is where
the divergence hid. So:

> **A measurement drives the app's own code. Where it genuinely cannot, it is checked against a
> case whose answer you already know, before any of its numbers are believed.**

That second clause is not a formality: it is what caught two of the three. The parent script was
caught by feeding it carboplatin, whose answer was known from an hour earlier. A measurement whose
first run tells you something surprising about the whole dataset is far more likely to be broken
than to be a discovery.

**And a control run through the same faulty path is not a control.** The docetaxel screenshot
appeared to confirm the heading fault was pre-existing and app-wide. It was shot by the same broken
driver, so it confirmed that the instrument was consistent, and said nothing at all about the app.

Two corollaries worth keeping:

* **A break test that edits nothing passes.** Six of them did, because a shell helper never
  received its arguments. Every break test asserts its own pattern was found before it edits.
* **Reuse beats reimplementation in tests too.** `tests/salt_check.mjs` fakes the network and runs
  the shipped `findCompound`, rather than rebuilding the decision in the test, which is the same
  mistake one layer down.

### The outlier is the instrument far more often than it is the finding

> **A measurement that disagrees with every other reading of the same thing is the thing to
> doubt.**

The rule above says how to build an instrument. This one says what to do when you already have
several and they do not agree, which is the moment the first rule cannot help you, because by then
every one of them has been written and each looks reasonable.

It was earned the same day. `levothyroxine sodium` was read four ways: a faked-network test driving
the shipped `findCompound`, a live run of the real rule against PubChem, and the app's own console
tracing the decision in the browser, all three saying the name folded, against one DOM reader
saying it had not. I re-ran the DOM reader. It was sampling a page whose lookup takes about twenty
seconds, at seven, and then at twenty six against a render that had not finished, so it kept
reporting an intermediate state as the answer. The app had been right the whole time.

**A disagreement between instruments is itself a measurement, and it points at the odd one out.**
Three independent paths agreeing is strong; one path dissenting is a defect report about that path.
The reflex to resist is re-running the dissenter, because a broken instrument is usually
deterministic and will say the same thing every time, which feels like confirmation.

Two of the day's four instrument faults were the same underlying shape, **the instrument read
before the thing had finished happening**: this one, and the blank canvas screenshot taken before
the scene had painted. So when an instrument disagrees, ask what it could have caught the system
mid-way through, and settle it with the slowest and most independent reading available, which here
was a screenshot.

## What is broken right now

Four things, found by this sweep. Three are fixed in the same commit; one is not.

| What | State |
|---|---|
| `--heart-blood` was read by `heart-scene.js` and defined by nothing, so the literal `#5A2340` was the colour, not a fallback. Nothing used the entry at all. | Fixed, entry deleted |
| The great vessel tint `#4A4668` was a literal in two places, with no token | Fixed, now `--heart-vessel`, same value in both themes, verified pixel identical |
| Seven `read("--token", "#fallback")` fallbacks had been left behind when their token moved, so the source carried a second, wrong palette | Fixed, all 17 now agree with their token |
| `web/about.html` carries 23 colour literals and does not link `tokens.css` at all. A whole second copy of the palette, on a page that is published | **Open.** It is a visual job, not a mechanical one, and it is named in `_PAGES_WITH_THEIR_OWN_PALETTE` so the test nags |

Two documents were describing a screen that does not exist, and both are fixed:

* `DESIGN.md` listed the Today screen as facts, cards, interaction. The interaction box moved above
  the cards some time ago and the spec was never told. The molecule's facts moved below the cards on
  26 December 2026 and the spec was not told that either.
* The matching sentence in `CLAUDE.md` was wrong in one of those two places.

Both now describe the real order, each item names its element, and
`test_the_today_screen_is_in_the_order_the_spec_puts_it_in` reads the list and checks the DOM.

Three rules were checked and were **not** broken, which is worth recording so nobody checks twice:
British spelling in prose, no dashes as punctuation (zero em or en dashes in the whole repo), and
every colour `DESIGN.md` names existing in `tokens.css` exactly as the spec writes it.

## CLAUDE.md

### The evidence hierarchy

| Rule | Mark | Where |
|---|---|---|
| Only FDA's structured table may carry a number about an interaction | **Tested, new** | `test_the_body_side_never_puts_a_number_on_the_finding_itself` holds the body half. The kinetic half is tier 1 by construction, the model reads the two FDA CSVs and nothing else |
| A number may describe the evidence, never the interaction, and only with its source | **Tested, new** | `test_the_body_side_never_puts_a_number_on_the_finding_itself`: no quantity in `says`, a quantity in `claim` only with `source` and `source_url` |
| A curated database never carries a clinical claim alone | Tested | `test_the_two_label_gates_are_opposite_shapes_and_the_reason_is_written_down` for QT. Conduction is target **or** label on purpose, so there is nothing to test there, which is the point of the next row |
| Tier 2 does not uniformly outrank tier 3, and the two gates are opposite on purpose | Tested | `test_the_two_label_gates_are_opposite_shapes_and_the_reason_is_written_down` |
| The tissue gate defaults out on ATC and in on the brain rows | Tested | `test_no_gated_row_lets_a_drug_in_because_we_failed_to_look`, `test_a_drug_only_joins_a_group_whose_evidence_would_have_covered_it` |
| ATC is a gate and never words on screen | Care | `tissue_verdict` only ever reads a code, and nothing renders one as an argument. Nothing stops a future card printing one |
| A web snippet can never reach a decision | Care | True by order of operations: `pipeline.completeness` is computed before `web_search.fill` runs. Cheap to test and not tested, which is the honest mark |

### Names, sources and facts

| Rule | Mark | Where |
|---|---|---|
| European generic names (INN), never US, never brand, in our own words | Tested | `test_table_uses_european_names_only`, `test_us_name_becomes_inn`, `test_fda_table_uses_european_names`, `test_headline_uses_the_european_name`, `test_ema_uses_the_inn_never_the_brand` |
| Brand names stay inside a quoted FDA sentence and inside a citation | Tested | `test_the_fda_table_swaps_the_brand_and_only_for_this_drug`, `test_label_text_is_cleaned_and_only_ever_cut` |
| No invented facts: roles only from the two FDA CSVs | Tested | `test_known_pairs_from_the_fda_table`, `test_illustrative_values_match_fda_categories` |
| Model values are illustrative and labelled as such | Tested | `test_illustrative_values_match_fda_categories`, and the Lab section is `aria-label="Illustrative model"` |
| Every news card links to its source | **Tested, new** | `test_every_news_card_links_to_its_source` |
| Every number shown comes from a source one tap away | Care | True of the cards and the Lab by construction, but "one tap away" is a claim about a journey, not about a file. The nearest testable proxy is the card link above |
| Never a combined three way ratio | Open | Nothing can produce one today, because the model is pairwise. Needs a test the day three drugs land, and that is the right moment to write it |

### The pipeline

| Rule | Mark | Where |
|---|---|---|
| No Claude and no paid API at runtime | Tested | `test_no_mistral_means_plain_cards_and_no_claude_anywhere` |
| Mistral's answers are checked against the item's own text | Tested | `test_mistral_card_text_must_come_from_the_abstract`, `test_mistral_headline_in_sentence_case_without_new_abbreviations` |
| A retry uses a new seed, and answers are cached | Tested | `test_mistral_retries_with_a_new_seed_and_caches` |
| The Mistral weights are pinned by digest | Open | The gate is in `halflife/llm/mistral.py` and nothing asserts it refuses a mismatch. One short test, worth adding next time that file is touched |
| Push via ntfy the evening before, with the `At` header | Tested | `test_push_headers_with_and_without_the_optional_parts`, `test_delivery_day_handles_late_runs_and_clock_changes` |
| Admin alerts: source error, zero items, two days running, failed job, the standing alarm | Tested | `test_zero_alerts_escalate_on_the_second_day`, `test_a_good_day_is_silent`, `test_a_failing_source_never_stops_the_morning`, `test_no_run_alarm_cancels_before_it_schedules`, `test_zero_streaks_count_failures_and_survive_a_missed_day` |
| Evening job order: brief, deploy, then push | Tested | `test_workflows_put_the_push_after_the_deploy_and_stay_quiet_on_a_failed_deploy`, `test_a_dead_image_still_queues_the_push_after_three_failed_deploys` |
| night-check: nothing before 06:00, always says why after | Tested | `test_before_six_nothing_alerts_whatever_the_run_is_doing`, `test_at_six_a_stale_site_always_alerts_and_says_why`, `test_a_stale_site_alerts_from_six_on` |
| Deploy exactly the commit the tests passed | Tested | `test_deploys_depend_on_the_tests_and_build_the_commit_that_passed` |
| The pre-commit hook runs the tests and looks for the key | Tested | `test_the_pre_commit_hook_runs_the_tests_and_looks_for_the_key` |
| A broken day keeps the previous brief and alerts | Tested | `test_a_broken_day_keeps_the_previous_brief_and_alerts`, `test_no_good_brief_at_all_fails_the_build` |
| Two lanes, 2 Clinic and 1 Discovery, a short lane hands its slots over | Tested | `test_brief_has_two_clinic_and_one_discovery_card`, `test_brief_fills_up_with_clinic_when_discovery_is_empty` |
| Nothing is shown twice | Tested | `test_brief_never_repeats_what_he_already_saw` |
| A new Lareb signal always takes a Clinic slot | Tested | `test_a_new_lareb_signal_always_gets_a_clinic_slot` |
| Toxicology replaces the lowest Clinic card | Tested | `test_toxicology_replaces_the_lowest_clinic_card` |
| Headlines only remove words, and never a population word | Tested | `test_headline_only_removes_words`, `test_headline_never_drops_population_words`, `test_headline_and_push_keep_population_on_every_real_title` |
| Topic tags go by the title | Tested | `test_topic_rules`, `test_topic_from_real_titles` |
| Never work around a bot block, use the honest user agent | Care | `config.HTTP_HEADERS` is one constant and every source uses it, but "honest" is a judgement about a future change, not a property of the file |
| Every run writes figures, never only CSVs | Tested | `test_demo_run_writes_all_outputs`, `test_overview_figure_shows_the_history` |
| Demo runs write `outputs/demo/` and it is skipped | Tested | `test_output_dirs_ignore_the_demo_folder` |

### Secrets

| Rule | Mark | Where |
|---|---|---|
| The SerpAPI key never reaches a log, a store or a brief | Tested | `test_the_key_never_reaches_a_log_a_store_or_a_brief`, `test_a_successful_search_keeps_no_key_either` |
| No real key in any tracked file | Tested | `test_no_real_key_in_any_tracked_file`, and the pre-commit hook |
| Never keep or log an error's text from the SerpAPI call, because the key is in the URL | Tested | `test_a_refused_search_skips_and_notes_it` |
| The GtoPdb key goes in the `GTP-API-Key` header, never a URL | **Tested, new** | `test_a_gtopdb_key_can_never_reach_a_url`. The adapter is not written yet, so the guard is standing before the code arrives rather than after |
| GtoPdb data stays in its own files so share-alike does not spread | Open | Nothing to check until the first GtoPdb file exists. The test belongs in the same commit as that file |
| `.env` is gitignored, `notes/` is out of the repo | Care | `.env` is in `.gitignore`; `notes/` is only in `.git/info/exclude`, which is **local to this clone**. A fresh clone would not ignore it. Worth moving into `.gitignore` |

### The clearance side

| Rule | Mark | Where |
|---|---|---|
| Both reference tables come from one FDA page and one parser | Tested | `test_every_enzyme_cell_on_the_page_ends_up_in_the_table`, `test_every_transporter_on_the_page_is_covered` |
| The role is the column, never the words in the cell | Tested | `test_fda_page_odd_cells`, `test_fda_page_odd_enzyme_cells` |
| The parser stops on a new enzyme, a moved column or a changed footnote | Tested | `test_fda_page_stops_on_a_new_enzyme_or_a_moved_column`, `test_the_parser_stops_on_anything_it_does_not_know`, `test_fda_page_keeps_the_footnotes_that_matter` |
| No list is cut off mid alphabet | Tested | `test_no_list_in_the_cyp_table_is_cut_off_mid_alphabet` |
| A weak role is in the table and never makes a finding | Tested | `test_a_weak_role_is_in_the_table_but_never_makes_a_finding` |
| A transporter-only pair gets no ratio | Tested | `test_a_transporter_pair_gets_no_made_up_ratio` |
| Every transporter has an organ | Tested | `test_every_transporter_in_the_table_has_an_organ` |
| No PK finding is three different answers | Tested | `test_no_pk_finding_is_three_different_answers`, `test_the_three_example_stories` |
| The app says where the FDA table stops | Tested | `test_no_body_finding_never_reads_as_nothing_to_worry_about` and `cyp.victimless()` |
| The WEAK_LINE appears wherever a weak role is on screen | Open | It is imported by three views and nothing checks the fourth will. A test that walks the views importing a role chip would be cheap |

### The body side

| Rule | Mark | Where |
|---|---|---|
| Never quantified: no ratio and no number on a PD finding | Tested | `test_a_transporter_pair_gets_no_made_up_ratio`, and `pd.py` has no numeric output at all |
| A target is not a claim, the direction is | Tested | `test_a_drug_only_joins_a_group_through_an_action_that_row_claims`, `test_an_effect_row_names_every_direction_its_target_is_actually_used_in` |
| `undecided_actions` is empty and an unknown action stops the update | Tested | same pair above |
| Removing a claim never removes the drug | Tested | `test_taking_a_false_claim_away_does_not_take_the_drug_out_of_the_lab` |
| No drug falls between the direction gate and the clinical gate | Tested | `test_no_drug_falls_between_the_direction_gate_and_the_clinical_gate` |
| QT is decided by the label, never by the channel | Tested | `test_the_qt_group_is_decided_by_the_label_and_never_by_the_channel_alone`, `test_the_browser_never_builds_a_qt_finding_on_the_channel_alone` |
| A QT label sentence only ever appears inside the QT finding | Tested | `test_a_qt_label_only_ever_appears_inside_the_qt_finding` |
| The QT matcher drops a denial and a sentence about another drug | Tested | `test_the_qt_matcher_throws_away_a_sentence_about_another_drug_or_a_denial` |
| Conduction is target **or** label, and the asymmetry with QT is deliberate | Tested | `test_the_two_label_gates_are_opposite_shapes_and_the_reason_is_written_down` |
| The conduction matcher keeps the three and refuses the two | Tested | `test_the_conduction_label_matcher_keeps_the_three_and_refuses_the_two` |
| Quinidine is a deliberate exclusion with its reason written down | Tested | `test_quinidine_is_a_deliberate_exclusion_with_its_reason_written_down` |
| The third gate: a drug only joins a group whose evidence would have covered it | Tested | `test_a_drug_only_joins_a_group_whose_evidence_would_have_covered_it`, `test_no_gated_row_lets_a_drug_in_because_we_failed_to_look` |
| No gated row lets a drug in because we failed to look | Tested | same |
| The silences are per drug, not per pair | Tested | `test_dronedarone_is_the_real_old_page_case` |
| Two curated sources disagreeing stops the update | Tested | `test_two_sources_disagreeing_about_a_direction_stops_the_update` |
| Every drug we hold a source row for can be typed into the Lab | Tested | `test_every_drug_we_hold_a_source_row_for_can_be_typed_into_the_lab` |
| A drug outside the FDA table can still have a body finding | Tested | `test_a_drug_outside_the_fda_table_can_still_have_a_pd_finding` |
| The serotonin group describes a mechanism and never a syndrome | Tested | `test_the_serotonin_group_describes_a_mechanism_and_never_a_syndrome` |
| No finding never reads as reassurance | Tested | `test_no_body_finding_never_reads_as_nothing_to_worry_about` |
| `atc_reference.csv` covers the whole PD universe, not just the FDA tables | Tested | `test_lab_atc_table_is_complete_enough` |
| Every alias points at a target we have an effect for | Tested | `test_every_alias_points_at_a_target_we_have_an_effect_for` |
| The curated table stays small and every row is checkable | Tested | `test_our_curated_target_table_stays_small_and_every_row_is_checkable` |
| `docs/PD_TARGETS.md` is generated so it can never drift | **Tested, new** | `test_the_generated_target_docs_have_not_drifted_from_the_table`. It said "can never drift" and nothing regenerated it |
| The three PD tables are kept apart on purpose | Care | Three files exist and the generator reads all three. That they stay apart is a decision about the next change, not a property of today's files |
| GtoPdb is additive and must never replace ChEMBL | Care | Measured once, written down, and the adapter does not exist. The day it does, the test is "ChEMBL rows survive a GtoPdb import" |

### The app

| Rule | Mark | Where |
|---|---|---|
| The Lab's two fields are owned by `lab.js`, nothing downstream resolves a name | Tested | `tests/resolve_check.mjs`, `test_a_half_typed_name_resolves_when_only_one_drug_matches` |
| Resolve: exact wins, a start match resolves alone, a middle match never does | Tested | `test_a_half_typed_name_resolves_when_only_one_drug_matches`, `test_a_letter_in_the_middle_of_a_name_never_resolves_by_itself`, `test_a_misspelling_gets_the_nearest_name_and_nonsense_gets_none` |
| Every conclusion the Lab can reach is above the drug fields | Tested | `test_every_conclusion_the_lab_can_reach_is_above_the_drug_fields` |
| The pair can be changed without scrolling to the bottom | Tested | `test_the_pair_can_be_changed_without_scrolling_to_the_bottom` |
| On Today, the order is hero, reason, interaction, news, facts | **Tested, new** | `test_the_today_screen_is_in_the_order_the_spec_puts_it_in` |
| The disclaimer is on every screen and louder on a body finding | **Tested, new** | `test_every_screen_says_what_the_app_is_for` |
| Two findings that share a drawing still tell themselves apart | Tested | `test_two_findings_that_share_a_drawing_are_still_telling_themselves_apart` |
| Every effect group has a drawing and the drawing exists | Tested | `test_every_effect_group_has_a_drawing_and_the_drawing_exists` |
| The lit cue is light on a dark page and ink on a pale one | Tested | `test_the_lit_cue_is_light_on_a_dark_page_and_ink_on_a_pale_one` |
| Receding costs a structure its chroma and its contrast, never its existence | **Tested, new** | `test_two_structures_that_recede_by_different_amounts_can_still_be_told_apart`. A proxy: it mixes in sRGB where the renderer mixes in linear, and it reproduced the real 1.11:1 to within 0.01 |
| The far wall is a pale page's fix, and dark does not get one | Care | The shell in `heart-scene.js` is what makes the light tissue hold its hue, and nothing asserts it exists or that dark still goes without. Checking it properly needs a renderer and a screenshot: dark is pixel identical to before the shell, 0 of 59125, and that is the check, run by hand. The rule above is the cheap half |
| A value is never a proxy for a question it is not about | Care, and it has bitten three times | No test can see it: the proxy and the real thing agree until an unrelated edit separates them. The section in CLAUDE.md names the tell, which is that a value's meaning and the decision it drives are two different sentences |
| The glow probe asks the page, not an organ's own tone | **Tested, new** | Inside `test_the_lit_cue_is_light_on_a_dark_page_and_ink_on_a_pale_one`, which pins the formula; the probe is `--page` since 27 December 2026 |
| The light theme keeps exactly one dark surface | Tested | `test_the_light_theme_keeps_exactly_one_dark_surface` |
| Every size in the app is a step on one scale | Tested | `test_every_size_in_the_app_is_a_step_on_one_scale` |
| Only a single-ingredient label, never a combination | Tested | `test_a_label_without_indicated_stays_out_and_a_combination_label_is_skipped` |
| Picker rows are a touch target tall | Open | `--touch` exists and the lab bar uses it. Nothing checks the picker's own rows. One selector assertion |
| Reachability: every new finding has a named route | Care, and it is the important one | Four bugs of this shape so far, all correct, tested and invisible. It cannot be tested because the question is "can a person get here", which is about the product and not the DOM. The four known ones are pinned individually (`test_the_unlinked_prototype_routes_are_deliberate`, `test_taking_a_false_claim_away_does_not_take_the_drug_out_of_the_lab`, and the two Lab order tests), and the standing step in CLAUDE.md is the real defence |

### Conventions

| Rule | Mark | Where |
|---|---|---|
| All colours in `tokens.css`, or `config.PALETTE` for the figures | **Tested, new** | `test_every_colour_in_the_app_comes_from_the_tokens_file`, plus `test_python_lane_colours_match_the_tokens_file` |
| British spelling in prose | **Tested, new** | `test_the_prose_is_written_in_british_english`. Prose only: CSS and code keep their own spelling |
| No dashes as punctuation in comments, docs or UI text | **Tested, new** | `test_no_dash_is_ever_used_as_punctuation`. Em and en dashes only: a spaced hyphen cannot be told from a subtraction |
| Comments read like the owner wrote them: short, first person, casual | Care | There is no machine test for a voice. This is the clearest example of a rule that depends entirely on whoever is reading the diff |
| Python modular, one job per module | Care | A judgement about shape |
| Never commit with failing tests | Tested | The pre-commit hook, and `test_the_pre_commit_hook_runs_the_tests_and_looks_for_the_key` |
| When you fix by measuring, write down what you did not measure | Care | A habit, enforced in the commit message. A test on commit messages would be brittle and easy to satisfy emptily, which is worse than none |

## docs/DESIGN.md

| Rule | Mark | Where |
|---|---|---|
| The token table is what the app uses, in both themes | **Tested, new** | `test_the_token_table_in_the_design_spec_is_what_the_app_actually_uses` |
| The atom colours match their named tokens | **Tested, new** | same test, exact per token |
| Cards 20 px, interaction card 22 px, touch 44 px, hero 470 px | **Tested, new** | same test, against `--radius-card`, `--radius-interaction`, `--touch`, `--hero-height` |
| The interaction card is the one dark accent in light mode | Tested | `test_the_light_theme_keeps_exactly_one_dark_surface` |
| Dark is the default even when the phone is in light mode, and the choice is remembered | **Tested, new** | `test_dark_is_the_default_even_when_the_phone_is_not` |
| Space Grotesk and Inter, and nothing else | **Tested, new** | `test_the_app_uses_only_the_two_typefaces_the_spec_names` |
| No charts on the home screen | **Tested, new** | `test_the_home_screen_has_no_charts` |
| A visible pause control, and the pixel ratio capped at 2 | **Tested, new** | `test_the_molecule_can_be_paused_and_never_oversamples` |
| The layout order, top to bottom | **Tested, new** | `test_the_today_screen_is_in_the_order_the_spec_puts_it_in` |
| Atom positions from a real 3D structure, never generated or decorative | Tested | `test_prepared_shapes_are_real_structures`, `test_prepared_shapes_only_where_pubchem_has_none`, `test_viewer_json_has_real_atoms_and_bonds` |
| A looked-up molecule always says where its shape came from | Tested | `test_lookup_keeps_the_molecule_and_its_inn`, `tests/lookup_check.mjs` |
| New topic tags come from the jewel family | Open | The five jewels are tokens. Nothing stops a sixth being invented. A test that every topic colour used is a `--jewel-*` would be cheap |
| Toxicology cobalt carries white text, because dark on cobalt is about 2.6:1 | Tested | `test_python_lane_colours_match_the_tokens_file`, and `--tag-text-on-cobalt` |
| Every other jewel carries the dark tag text, and the cobalt token is read on cobalt only | **Tested, new** | `test_a_jewel_fill_carries_the_text_colour_its_own_contrast_allows`. Only sees a colour a rule states, not one it inherits |
| about.html never claims more than the project has | **Tested, new** | `test_the_public_page_never_claims_more_than_the_project_has`. The counts are floors, so growth never fires it |
| The pair on screen is never in its own list of examples, and the list says what it is | **Tested, new** | `test_the_pair_on_screen_is_never_in_its_own_list_of_examples`, `tests/examples_check.mjs` |
| Nothing the no-finding model builds is dropped by the view | **Tested, new** | `test_the_clearance_fold_is_offered_whenever_it_holds_anything` |
| The pair is changed from the top of the Lab, and there is one input per side | **Tested, new** | `test_the_pair_can_be_changed_without_scrolling_to_the_bottom`, rewritten. It checks the shape; the 0 px measurement is in the commit |
| Nothing scrolls a drug field into view | **Tested, new** | Same test. Two exceptions are named: the picker's highlighted row and the keyboard lift |
| One icon family: 16 unit box, 1.8 stroke, round caps and joins, drawn in line, carried as a mask | **Tested, new** | `test_a_link_that_leaves_the_app_says_so_and_the_icons_are_one_family` |
| A link that leaves the app says so, and an icon is never alone | **Tested, new** | Same test. The selector keys off `target`, so a new outbound link cannot be silent |
| One disclosure indicator, not two | **Tested, new** | Same test. `.pd-basis` and `.story-nerds` draw the same triangle and both hide the browser's marker |
| The authorisation fact never appears beside a finding or a silence | **Tested, new** | `test_the_authorisation_fact_never_appears_beside_a_finding_or_a_silence`. One kind of moment, not one file: it is free wherever we have simply never heard of a drug |
| Dutch f spellings reach their English substance | **Tested, new** | `test_the_dutch_f_spellings_reach_their_english_substance`, through the app's own `euKey` |
| Nothing ever says a drug is not authorised in the EU | **Tested, new** | Same test. The extract cannot support the negative |
| The EU table holds moieties and no contact details | **Tested, new** | `test_the_eu_substance_table_is_moieties_and_carries_no_contact_details` |
| Never ask an element about itself when the question is about the page | Care | A sibling of the token rule and it bit within the hour: `#pd-disclaimer.hidden` is never set, because an ancestor hides it, so reading it answered "is this element's own flag up" where the question was "is this sentence on screen". `offsetParent`, or better the value that decided the layout in the first place |
| A fold may widen what we can match and never what we may say | Tested | `test_the_coverage_sentence_is_never_said_about_a_drug_we_hold`. The name folds reach Dutch spellings of drugs the FDA table already holds, and the coverage sentence about those is false. Reaching a table is not permission to speak about it |
| A letter folded, never a word translated | Tested | `test_the_dutch_spellings_reach_their_english_substance`. ph/f, the final e and oo/o are spellings of one word; `-zuur` for acid is a translation. The misses are pinned so closing them is somebody's decision |
| A name never changes under a search without the screen saying so | Tested | `test_the_molecule_screen_never_swaps_a_name_without_saying_so`. The Molecule screen retries a failed lookup with the EU spelling, and the line under the field names both spellings. A quiet substitution is the oseltamivir bug in a new place |
| The boundary paragraph is reachable from the app | Tested | `test_the_public_page_never_claims_more_than_the_project_has`. about.html was reached from a CV and from GitHub, so the stranger had a route and the one reader it is about had none. One quiet link at the foot of Today |
| A finding is never described by how the app is built | Tested | `test_a_finding_is_never_described_by_how_the_app_is_built`. A list of phrases, so it catches the habit only in the shapes it has already taken |
| The body findings heading is the claim itself | Tested | `test_the_body_findings_heading_is_the_claim_itself` |
| A group is reached by its own name inside a finding and by nothing else | Tested | `test_a_group_is_reached_by_its_own_name_inside_a_finding_and_by_nothing_else`. No tab, no index, no second door: browse is a loop off the Lab |
| No count on the browse screen is typed into its prose | Tested | `test_no_number_on_the_browse_screen_is_typed_into_its_prose` |
| A drug is never both held and kept out of the same group | Tested | `test_a_drug_is_never_both_held_and_kept_out_of_the_same_group` |
| Every refusal lands in a group rather than nowhere | Tested | `test_every_refusal_lands_in_a_group_rather_than_nowhere` |
| The curiosity line comes first on the browse screen | Tested | `test_every_screen_says_what_the_app_is_for` |
| A contrast floor belongs to what an element has to carry, not to what kind of element it is | Care | The 3.95 floor was set for the lit cue on an organ, where the distinction **is** the whole message. A chip's border only has to say "this is a chip", because the heading above it and the rule beside it already say which set the drug is in, and 3:1 is the right bar for that. Applying the higher number everywhere makes the app louder for nothing, and no test can tell what an element is carrying |
| Balance a title of a few words, pretty a heading that is a sentence | **Tested, new** | `test_a_heading_that_is_a_sentence_is_not_balanced_like_a_title`. app.css balances every h1, so a sentence has to say otherwise. It checks the three we have, not that a new heading made the choice |
| A drug name is never cut off in the field it is typed into | **Tested, new** | `test_the_pair_fields_are_an_element_that_can_show_a_whole_name`. Named for the mechanism, because the outcome is a layout fact: the test checks the field is an element that can wrap, that nothing tells it not to, and that everything setting its value grows it. The outcome itself was measured in the browser |
| A drawing is a claim, so no atom sits where only we put it | **Tested, new** | `test_a_shape_we_placed_ourselves_is_never_drawn`. Where the source's own bonds leave a molecule in pieces there is no conformer, only its own flat layout and the reason. Covers the saved file a build hands back, not only a fresh build |
| The fragment rule is the same rule in the browser as in the pipeline | **Tested, new** | `test_the_fragment_rule_is_the_same_rule_in_the_browser_as_in_the_pipeline`. Two paths to a molecule, so two copies of the rule. The test compares the non metal sets and pins that the browser looks before `largestPiece` drops a piece |
| The hero is never a molecule nobody has placed, and the gate is placement, not metals | **Tested, new** | `test_the_hero_is_never_a_molecule_nobody_has_placed`. `structure.placeable` asks whether anyone put these atoms somewhere, so carboplatin with its real bonds passes and a prepared shape re-admits a drug with nothing edited. Broken at both ways in, and the first version guarded only one |
| A structure is never drawn for a different substance | **Tested, new** | `test_a_structure_is_never_drawn_for_a_different_substance`. Parent folding may not change the element set in silence, and where it would drop a metal the parent is not drawn at all. Tested on the formula because the connectivity cannot tell carboplatin's degree 0 platinum from sodium valproate's sodium. Four break tests |
| The heading is a name of ours and never PubChem's title | **Tested, new** | `test_the_heading_is_a_name_of_ours_and_never_pubchems_title`. 23 of 370 Lab drugs come back under a title that is not the INN, Kaletra and Chembl461101 among them. The title matches, our own tables name. Four break tests |
| A metal only stops the fold when the parent is not a drug | **Tested, new** | `test_a_metal_only_stops_the_fold_when_the_parent_is_not_a_drug`. The question is whether the parent is a drug, never whether the dropped atom is a spectator, which no formula can answer. 11 of the 17 salt names that drew flat now fold. Six break tests
| The salt words are one list in two languages | **Tested, new** | `test_the_salt_words_are_the_same_list_in_the_browser_as_in_the_pipeline`. Compares the words and the folding, both ends, against `scripts/update_ema_products.py`
| A token is never read to answer a question it does not hold | **Tested, new** | `test_a_token_is_never_read_to_answer_a_question_it_does_not_hold`. A tripwire, verified by restoring the historical `glow` bug. The rule it serves is at the top of this file
| An alert for the builder never goes to the phone it is about | **Tested, new** | `test_an_alert_for_the_builder_never_goes_to_the_phone_it_is_about`. The comment on `ADMIN_NTFY_TOPIC` said this from the start and nothing checked it; both secrets held one value and every alert went to him. No alert beats an alert on his phone, so the guard sends nothing and does not raise. Four break tests |
| A drug is never kept out of one group twice | **Tested, new** | `test_a_drug_is_never_kept_out_of_one_group_twice`. A second source made a duplicate refusal possible in a function nobody edited, and browse printed two chips and a count of 18 where there were 16. Found by opening the screen, not by the suite. Two break tests |
| The Guide to Pharmacology keeps its own files, so share alike stays off the rest of the repo | **Tested, new** | `test_everything_derived_from_gtopdb_stays_in_its_own_files`. Their database is ODbL and their contents CC BY-SA 4.0, so `data/gtopdb/` holds everything of theirs, the folder's README says whose it is, and the loaders put the files together in memory and write nothing combined. Two break tests |
| The Guide to Pharmacology key goes in a header and never in a URL | **Tested, widened** | `test_a_gtopdb_key_can_never_reach_a_url`. Written on 24 December against an empty room; the adapter landed on 29 December, so it now also drives the real request and reads what was sent. The live half caught a break the source scan missed |
| A quoted source string goes in the fold, never in the sentence | **Tested, new** | Inside `test_the_heading_is_a_name_of_ours_and_never_pubchems_title`. Carboplatin's PubChem title is 53 characters of CAS with an unbalanced bracket and made one line into five. An explanation never outranks the thing it explains, and a source is an explanation. Four break tests |
| Two curated sources pointing opposite ways is decided in data, with its paper | **Tested, new** | `data/source_conflicts.csv`, applied in `pd.canonical`. Deleting the losing row from a generated file by hand would be undone by the next crawl, which is a fix that rots |
| A measured shape is checked against the geometry and the isomer it claims to be | **Tested, new** | `test_a_measured_shape_is_checked_against_what_it_claims_to_be`. For a square planar complex the coordinates are the identity of the drug, so the build refuses a file that is the other isomer, the deposited set with its 1.23 angstrom chloride, or a generated tetrahedron. The distance check is there because the angles alone passed the broken file |
| Every prepared shape says where its coordinates came from | **Tested, widened** | `test_prepared_shapes_are_real_structures`. Two answers allowed, a calculation and a measurement, so a third source cannot arrive without somebody deciding what it may claim |
| A name that changes under a search says so, and the substance sentence names what is missing and never why | **Tested, widened** | `test_a_name_that_changes_under_a_search_says_so_and_never_invents_the_reason`. The guard against the words salt and brand now reads the two functions that hold the sentences: the refactor that split them left it slicing a four line wrapper and guarding nothing |
| One disclosure control, and a fold that reveals nothing is not a control | **Tested, new** | `test_a_link_that_leaves_the_app_says_so_and_the_icons_are_one_family` checks `.disclose` draws one triangle, hides the browser's marker and is the class the other folds carry. **Not tested**: that a short fact goes unfolded, which is a length threshold and was checked on the rendered screen |
| A source is an explanation, so it never outranks the fact | **Care** | No test. Every fact carried a 44 px citation row and three of them outweighed the three facts. The marker is in the header now and the citation is inside the fold. Nothing in the suite looks at visual weight, which is the class of fault that got 410 tests green over a visibly wrong screen |
| For a square planar complex the coordinates are the identity of the drug | Care | Cisplatin and transplatin share a formula, a bond list and a canonical SMILES, so no test on connectivity can tell them apart. It is here so nobody supplies the bonds and lets a conformer generator answer: RDKit returns a tetrahedron and calls it a success |
| The browser lookup deletes the metal, and it is pinned as a known gap | Open | `cids_type=parent` returns the ligand without its metal, so carboplatin draws as cyclobutanedicarboxylic acid and the fragment rule cannot see it. Untested because the fix is a decision, not a rule: the deciding fact is pharmacological and PubChem stores carboplatin's platinum as a free atom, exactly like a counter ion |
| After anything that touches a scene, a token or a shared page, look at every screen | Care | Nothing in a test suite looks at what a page looks like. 414 tests were green while today's molecule was chemically wrong, purple and overlapping its own heading. The rendered screen, both themes, every time |
| One table says what colour an element is and what it is called | **Tested, new** | `test_one_table_says_what_colour_an_element_is_and_what_it_is_called`. No drawer keeps its own element table and none falls back to chlorine's colour or chlorine's name. An element we have no colour for takes `--atom-other` |
| A contrast floor belongs to what an element has to carry, applied again | Care | The swatch border is `--faint` and not `--chip-line`, because Jmol's hydrogen is white and its platinum is near white. The border only says "this is a swatch", so 3:1 is the bar |
| If a token's meaning takes two sentences, it is two tokens | Care | It is a reading of a name, not a string a test can find. It has now been broken twice, `--heart-recede` and `--tag-text-on-cobalt`, and the second time the rule was already written down |
| A test named for an outcome asserts the outcome, or is renamed for its mechanism | Care | Nothing can check what a name promises. It is here so a reviewer asks it, and the case that earned it is in CLAUDE.md |
| No heading level is skipped on any screen | Care | It needs a rendered DOM, and the jump that was there, h1 to h3 on Molecule, only existed once JavaScript had drawn the facts. A static check would have missed it exactly as my scanner did |
| No number describes the interaction; a number may describe the evidence, with its source | Tested | `test_the_body_side_never_puts_a_number_on_the_finding_itself`. Covers `says` and the PD table, not prose written anywhere else |
| Composite translucent layers down to the page before measuring contrast | Care | It is a rule for whoever writes the next measurement, and no test can see an instrument that has not been written yet |
| The mark's emblem is a hole in the cross, and it survives rasterising | **Tested, new** | `test_the_app_mark_survives_being_rasterised_and_keeps_its_safe_zone` |
| Hydrogens hidden by default | Open | `app.js` sets `scene.hydrogens = false` for every new molecule. One assertion |
| A molecule over 7 angstrom radius is cropped on Today, never shrunk | Open | The logic is in the scene. Needs a unit on the framing function |
| Reduce motion starts paused and skips the entrance | Open | Honoured by `heart-scene.js`; the molecule scene's handling is not asserted anywhere |
| Sharp at the front, only the far side soft; lamps per atom; the studio | Care | These are look, not rules a machine can read. They are what the screenshots are for |
| The molecule must run smoothly on a phone, stepping quality down | Care | Measurable, but only on a real device, and the step ladder is already in the code |
