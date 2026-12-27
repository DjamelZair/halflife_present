# A model that predicts interactions: what it would take, and whether it would mean anything

Research note, written 27 December 2026. **Nothing here is built and nothing here is a plan to
build it.** It exists so the question has a written answer instead of being asked again.

## The hard rule, first, because it decides the shape of everything below

**A prediction never enters the app.** There is no source under it. We could not write who says
so, and "who says so" is the one thing this project does not break. A model output is not a tier
in the evidence hierarchy and there is no tier it could be added as: tier 1 is a regulator's own
table, tier 3 a curated mechanism, tier 5 a paper, and a prediction is none of those. It is a
guess with a number on it, and a number on a guess is worse than a guess, because the number
reads as evidence.

So the only use with a future is the one asked for: **finding candidates for curation**. Pairs or
drugs the model thinks belong in a group that are not in it, so a human can go and check whether
our table has a hole. That is a research tool. It writes to a worksheet, never to `data/`, and
certainly never to the app.

## What we actually hold, counted rather than estimated

| | count |
|---|---:|
| Curated effect rows, the whole theory of the body side | **9** |
| Effect groups they create | 6 |
| ChEMBL drug/target/action rows | 496, over 330 drugs |
| Target alias rows | 9 |
| Tissue access rows | **2** |
| QT label rows | 51 |
| Conduction label rows | 6 |
| Drugs in the Lab's universe | 354 |
| Drugs in at least one group | 143 |
| Drugs with an explicit refusal recorded | 37, carrying 40 refusals |
| Positive pair findings | 2,709, of 62,481 possible pairs, 4.3% |
| FDA interaction table rows | 285 CYP, 143 transporter, over 248 drugs |

Group sizes: prolongs-qt 51, slows-conduction 32, blocks-dopamine-receptors 30,
raises-synaptic-noradrenaline 28, raises-synaptic-serotonin 24, **raises-synaptic-dopamine 9**.

## The label, and the first reason this is smaller than it looks

The obvious label is "do these two drugs interact pharmacodynamically", and it is the wrong one,
for a reason that is arithmetic rather than opinion.

**A pair finding is a deterministic function of two drug memberships.** `pd.findings` is
`groups(a) ∩ groups(b) ≠ ∅`. The 2,709 positive pairs carry no information that is not already in
the 143 drug memberships. Train on pairs and the model's job is to memorise a lookup table it was
handed, and a held-out pair almost always shares a drug with a training pair, so the number that
comes back is a measurement of the join and not of the pharmacology. **That is leakage by
construction, not leakage you can split your way out of.**

So the only honest unit is **drug → group membership**. That is 354 drugs × 6 groups = 2,124
cells, of which **174 are positive**. One hundred and seventy-four. The smallest group has nine
members.

## The features, and the second reason this is smaller than it looks

| Candidate feature | Leaks? |
|---|---|
| ChEMBL target and action | **Total leakage.** `groups_for` *is* a function of target and action through `data/target_effects.csv`. A model given these reconstructs the rule exactly and has learned nothing |
| ATC code | **Leaks for one group.** The tissue gate on the calcium row is literally the ATC code, C08D in and C08C out. Elsewhere it leaks softly: ATC encodes the therapeutic class, and membership of these groups mostly follows the class |
| FDA table roles | Clean with respect to the body side, and close to uninformative for it: it is a clearance fact |
| QT label text | **Leakage for prolongs-qt**, which is defined by the label. Clean for the other five |
| Molecular structure, from PubChem | **Clean.** The one feature family that is not downstream of the label |

What survives is structure. So the task reduces to **predicting effect-group membership from
chemical structure**, which is ordinary ligand-based target prediction, and it is a field with
real tools in it (ChEMBL's own target prediction, SwissTargetPrediction, the message-passing
models) trained on orders of magnitude more data than this. Building our own, on 174 positives,
would be a worse version of something that already exists, and the output would not be *our*
evidence in any case.

## How it would have to be evaluated, if anyone did it anyway

The default evaluation would flatter it badly, so the floor is:

* **Scaffold split, never random.** Thirty dopamine-receptor blockers are a handful of chemical
  families. A random split puts a phenothiazine in train and its sibling in test and reports a
  high AUC for having recognised a phenothiazine. Murcko scaffold or Butina cluster split, and
  report the split, not just the score.
* **Leave-one-ATC-class-out as a second split**, because class is the thing a lazy model learns.
* **Precision-recall, not ROC.** Positives are 8% of cells, and ROC is generous at that rate.
* **Baseline to beat: "same ATC level 4 class as a known member of the group".** If a model does
  not beat that, it has learned the ATC tree, and we already have the ATC tree.
* **Report the interval, not the point.** With nine positives in the smallest group, a fold holds
  one or two, and an AUC from that has an interval wide enough to contain anything.
* **Record who was asked.** The route check already taught this once: a measure that counts hits
  and never counts the drugs it had nothing to say about reports on its own blind spot.

## The blunt answer

**No. The data is not big enough to mean anything as a predictor, and it will not become big
enough by curating faster.** One hundred and seventy-four positive cells over six labels, the
smallest with nine members, and the features that would predict well are the label's own inputs.
Any score produced would be a measurement of the curation rule, and reporting it as pharmacology
would be the proxy bug in a new place: the thing measured and the thing claimed written as two
different sentences.

This is not a criticism of the table. The table is small because every row has a paper under it,
which is the whole point of it, and a dataset whose rows each cost a literature read is not
raw material for supervised learning. **The project's value is in the gates, and the gates are
the least learnable part of it**: `data/tissue_access.csv` has two rows, and the rule it encodes
("would this drug have appeared in the study the claim rests on") is a question about study
design that no feature vector contains.

## The part that is worth doing, and it is not a model

The use actually wanted, finding holes in our table, has a better instrument already specified
and not built:

**The target-side crawl of the Guide to Pharmacology**, `species=Human`, `approved=true`, through
our own direction gate. It is already measured: it puts **28 drugs that are in the Lab by no
route today** into a group, three of them WHO essential medicines, olanzapine and chlorpromazine
into blocks-dopamine-receptors, carvedilol and labetalol into slows-conduction, doxepin into two.

That is a candidate finder with the property a model cannot have: **every candidate arrives with
a citation**. A human adjudicating it is checking a source, not a score. It is approved, it is
unbuilt, and it would find more holes next week than a model would find ever.

A second deterministic finder costs nothing and is in the same spirit: **the refusals we already
record**. Thirty-seven drugs carry 40 refusals, 27 on direction, 10 tissue-elsewhere, one
tissue-opposite, one tissue-absent and one clinical. Every one is a drug that nearly joined a
group, with the reason written down. Sorting those by how close they came is a hole list that
needs no model at all, and it is the list most likely to contain a mistake of ours rather than a
gap in the sources, because each one is a decision somebody made.

## If a model were still wanted, the one shape that adds something

There is exactly one gap the two finders above cannot fill: **a drug that no mechanism database
has annotated at all.** Doxepin was invisible for that reason and it took counting to find it.
For that case, and only that case, a structure-based neighbour search has something to say:

* Input: Morgan fingerprints from the structures we already hold.
* Method: nearest neighbours to a group's known members, Tanimoto, no training and no weights.
  A similarity search is not a model and does not pretend to be one, which is the point.
* Output: a worksheet, `outputs/curation-candidates.csv`, one row per drug and group, with the
  nearest member and the distance, and a column for the adjudication.
* Evaluation, the only honest one: **precision@10 by human adjudication, recorded**. How many of
  the top ten did a pharmacist confirm, and of the confirmed, how many led to a row with a paper
  under it. Keep every adjudication, including the rejections, or the next run cannot tell
  "found nothing" from "nobody looked".
* And the thing to write down before starting: a Tanimoto neighbour of a known QT drug is a
  reason to go and read, and **nothing else**. It is not weak evidence. It is not evidence. It is
  a reading list.

## What this note does not cover

* The clearance side. Predicting CYP substrate or inhibitor status from structure is a real and
  well-worked problem, and it is also the side where FDA's own table is the only thing allowed to
  carry a number, so a prediction has even less of a place there.
* Any pair-level model, dismissed above on the leakage argument, which should be re-read if the
  effect table ever stops being the only route into a group.
* Whether the 28 GtoPdb drugs would survive the tissue gate. They were counted before that gate
  existed and nobody has rerun them through it.
* Cost and runtime of anything here. Nothing was run.
