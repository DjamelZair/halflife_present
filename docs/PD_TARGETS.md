# The target to effect table

This is the hand curated part of the pharmacodynamic side, and it is deliberately tiny. Everything else
comes from an outside source: which targets a drug acts on, and whether its label warns about QT. This page
exists so a pharmacist can check the one part we wrote ourselves and tell us where it is wrong.

## Who says which drug acts on which target

Two curated sources, named on every row they are behind, and never merged into one another.

* **ChEMBL**, asked drug by drug for its curated mechanism of action.
* **The IUPHAR/BPS Guide to PHARMACOLOGY**, asked target by target for approved human interactions
  flagged as a ligand's primary target. Their database is licensed under the
  [Open Database Licence](https://opendatacommons.org/licenses/odbl/) and their contents under
  [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Everything derived from them is
  kept in its own files, in `data/gtopdb/`, and is never written into a file holding anybody else's
  rows, which is what keeps share alike off the rest of this project.
  <https://www.guidetopharmacology.org/>

**Neither may carry a number here.** A curated source says which target and which direction, and
nothing about how strongly: a drug binds plenty of things in a plate that it never touches at a
dose, and verapamil blocking hERG is the standing proof of what a binding figure would do to this
page. Where the two point opposite ways about the same drug and target, the update stops and a
person decides, with the paper written down in `data/source_conflicts.csv`.

**For curiosity and learning, not for clinical decisions.** Nothing here is quantified. The lab will say
that two drugs push the same way on the same part of the body. It will never say by how much, because we
have no model that could carry that claim.

Generated from `data/target_effects.csv` by `scripts/build_pd_docs.py` on 2026-12-29. Do not edit by hand.

## What a row claims

A row says: a drug acting on this target **in a stated direction** produces this effect in this organ. Two
drugs landing in the same effect group is what makes a finding.

The direction is part of the claim and not a detail. One target carries opposite actions: the source files
both antagonists and agonists on the D2 receptor and on the beta-1 adrenoceptor, and both reuptake
inhibitors and releasing agents on the monoamine transporters. A row that keyed on the target alone put
cabergoline, a dopamine agonist, in a group about blocking dopamine receptors, and dobutamine, a beta-1
agonist, in one about slowing conduction. So every row below names the actions that put a drug in its
group, and a drug acting on that target any other way produces no finding at all.

## Every group is bounded by a mechanism, not by a risk

This is the most important thing on the page and it is easy to miss. A group holds one mechanism. It does
not hold "the drugs that cause this problem", and the two are not the same set.

The serotonin group is the clearest case. It holds drugs that block the serotonin transporter, because
that is the mechanism the row describes and the one ChEMBL can tell us about. Plenty of drugs raise
serotonin by other routes and are in none of our tables: monoamine oxidase inhibitors, linezolid,
methylene blue, serotonin receptor agonists such as the triptans, opioids with serotonergic action such as
tramadol, lithium and St John's wort. **A pair that produces no finding here has not been cleared of
anything.** It means our table holds no row that covers it, and the Lab says so in those words rather than
going quiet.

The same holds in the other direction for QT, where the group is decided by the label instead of the
target, for exactly the opposite reason. See below.


## Block dopamine receptors on the receiving neuron (brain)

Group id `blocks-dopamine-receptors`.

### D2 dopamine receptor

PET measures how much of the D2 receptor a drug occupies in a living brain, so this blockade is watched in people rather than inferred from a plate. The reported window is about 65 to 70% occupancy for the antipsychotic effect and up to about 80% before extrapyramidal symptoms. The group holds D2 blockade only, so a drug that lowers dopamine signalling another way is not in it.

A drug is in this group when the source files its action on this target as `antagonist`, `inhibitor`. Seen and deliberately left out: `agonist`, `modulator`, `partial agonist`.

Source: Arakawa R, Takano A, Halldin C. PET technology for drug development in psychiatry. Neuropsychopharmacol Rep 2020;40:114-21. PMID 32463584. [https://doi.org/10.1002/npr2.12084](https://doi.org/10.1002/npr2.12084)

Matched from ChEMBL as `CHEMBL217`, "D(2) dopamine receptor".

Matched from Guide to PHARMACOLOGY as `215`, "D2 receptor".


## Prolong the QT interval (heart)

Group id `prolongs-qt`. **The label decides who is in this group, not the target.**

### hERG

Block of the hERG potassium channel is the usual mechanism of acquired long QT. The same review warns that hERG assays throw false positives, drugs that block the channel in a dish and are not arrhythmogenic in people, which is why this group also needs the drug's own label to say so.

A drug is in this group when the source files its action on this target as `blocker`, `channel blocker`.

Source: Witchel HJ. Drug-induced hERG block and long QT syndrome. Cardiovasc Ther 2011;29:251-9. PMID 20406244. [https://doi.org/10.1111/j.1755-5922.2010.00154.x](https://doi.org/10.1111/j.1755-5922.2010.00154.x)

Matched from ChEMBL as `CHEMBL240`, "Voltage-gated inwardly rectifying potassium channel KCNH2".

Matched from Guide to PHARMACOLOGY as `572`, "Kv11.1".


## Raise the amount of dopamine in the synapse (brain)

Group id `raises-synaptic-dopamine`.

### Dopamine transporter

Blocking the dopamine transporter stops dopamine being carried back into the neuron that released it, so more of it stays in the synapse. PET measures how much of the transporter an oral dose occupies in a living brain, so this blockade is watched in people rather than inferred from a plate. The group holds transporter blockade only: a drug that raises dopamine by releasing it from the neuron is not in it, and its absence here says nothing about it.

A drug is in this group when the source files its action on this target as `inhibitor`. Seen and deliberately left out: `releasing agent`, `substrate`.

Source: Spencer TJ, Biederman J, Ciccone PE, et al. PET study examining pharmacokinetics, detection and likeability, and dopamine transporter receptor occupancy of short- and long-acting oral methylphenidate. Am J Psychiatry 2006;163:387-95. PMID 16513858. [https://doi.org/10.1176/appi.ajp.163.3.387](https://doi.org/10.1176/appi.ajp.163.3.387)

Matched from ChEMBL as `CHEMBL238`, "Sodium-dependent dopamine transporter".

Matched from Guide to PHARMACOLOGY as `927`, "DAT".


## Raise the amount of noradrenaline in the synapse (brain)

Group id `raises-synaptic-noradrenaline`.

### Noradrenaline transporter

Blocking the noradrenaline transporter stops noradrenaline being carried back into the neuron that released it, so more of it stays in the synapse. PET has measured that occupancy in the brains of healthy people on an oral dose, which is where this rests rather than on a binding plate. Occupancy at an ordinary dose can be partial, so being in this group says which way a drug pushes and never how hard. The group holds transporter blockade only.

A drug is in this group when the source files its action on this target as `inhibitor`. Seen and deliberately left out: `releasing agent`, `substrate`.

Source: Nyberg S, Jucaite A, Takano A, et al. Norepinephrine transporter occupancy in the human brain after oral administration of quetiapine XR. Int J Neuropsychopharmacol 2013;16:2235-44. PMID 23809226. [https://doi.org/10.1017/S1461145713000680](https://doi.org/10.1017/S1461145713000680)

Matched from ChEMBL as `CHEMBL222`, "Sodium-dependent noradrenaline transporter".

Matched from Guide to PHARMACOLOGY as `926`, "NET".


## Raise the amount of serotonin in the synapse (brain)

Group id `raises-synaptic-serotonin`.

### Serotonin transporter

Blocking the serotonin transporter stops serotonin being carried back into the neuron that released it, so more of it stays in the synapse. This group is mechanistic and bounded by that mechanism: it holds transporter blockade and nothing else, so a drug that raises serotonin by another route is not in it and its absence here says nothing about it.

A drug is in this group when the source files its action on this target as `inhibitor`. Seen and deliberately left out: `substrate`.

Source: Mikkelsen N, Damkier P, Pedersen SA. Serotonin syndrome, a focused review. Basic Clin Pharmacol Toxicol 2023;133:124-9. PMID 37309284. [https://doi.org/10.1111/bcpt.13912](https://doi.org/10.1111/bcpt.13912)

Matched from ChEMBL as `CHEMBL228`, "Sodium-dependent serotonin transporter".

Matched from Guide to PHARMACOLOGY as `928`, "SERT".


## Slow the heart's electrical conduction in the sinus and AV node (heart)

Group id `slows-conduction`.

### L-type calcium channel

Blocking L-type calcium current in the sinus and AV node slows the pacemaker depolarisation and atrioventricular conduction.

A drug is in this group when the source files its action on this target as `blocker`. Seen and deliberately left out: `gating inhibitor`.

Source: Mesirca P, Torrente AG, Mangoni ME. Functional role of voltage gated Ca2+ channels in heart automaticity. Front Physiol 2015;6:19. PMID 25698974. [https://doi.org/10.3389/fphys.2015.00019](https://doi.org/10.3389/fphys.2015.00019)

Matched from ChEMBL as `CHEMBL2095229`, "Voltage-gated L-type calcium channel".

Matched from Guide to PHARMACOLOGY as `528`, "Cav1.1".

Matched from Guide to PHARMACOLOGY as `529`, "Cav1.2".

Matched from Guide to PHARMACOLOGY as `530`, "Cav1.3".

Matched from Guide to PHARMACOLOGY as `531`, "Cav1.4".

### Beta-1 adrenoceptor

Beta-1 blockade measurably prolongs the refractory period of the AV node in patients: esmolol lengthened both the slow and the fast pathway. The group holds beta-1 blockade only, so a beta-1 agonist, which pushes the other way, is not in it.

A drug is in this group when the source files its action on this target as `antagonist`, `inhibitor`. Seen and deliberately left out: `agonist`, `partial agonist`.

Source: Corino VDA, Sandberg F, Mainardi LT, Platonov PG, Sornmo L. Noninvasive assessment of atrioventricular nodal function: effect of rate-control drugs during atrial fibrillation. Ann Noninvasive Electrocardiol 2015;20:534-41. PMID 25545540. [https://doi.org/10.1111/anec.12253](https://doi.org/10.1111/anec.12253)

Matched from ChEMBL as `CHEMBL213`, "Beta-1 adrenergic receptor".

Matched from Guide to PHARMACOLOGY as `28`, "β1-adrenoceptor".

### HCN channel

The funny current sets the slope of diastolic depolarisation in the sinus node, so blocking it lowers the firing rate.

A drug is in this group when the source files its action on this target as `blocker`.

Source: DiFrancesco D. The role of the funny current in pacemaker activity. Circ Res 2010;106:434-46. PMID 20167941. [https://doi.org/10.1161/CIRCRESAHA.109.208041](https://doi.org/10.1161/CIRCRESAHA.109.208041)

Matched from ChEMBL as `CHEMBL1250417`, "Potassium/sodium hyperpolarization-activated cyclic nucleotide-gated channel 4".

Matched from Guide to PHARMACOLOGY as `400`, "HCN1".

Matched from Guide to PHARMACOLOGY as `401`, "HCN2".

Matched from Guide to PHARMACOLOGY as `402`, "HCN3".

Matched from Guide to PHARMACOLOGY as `403`, "HCN4".

### Na/K-ATPase

Rate slowing by digoxin is attributed to a vagotonic effect on the AV node rather than to a direct action in the node, so this one is indirect.

A drug is in this group when the source files its action on this target as `inhibitor`.

Source: Cheng JWM, Rybak I. Use of digoxin for heart failure and atrial fibrillation in elderly patients. Am J Geriatr Pharmacother 2010;8:419-27. PMID 21335295. [https://doi.org/10.1016/j.amjopharm.2010.10.001](https://doi.org/10.1016/j.amjopharm.2010.10.001)

Matched from ChEMBL as `CHEMBL2095186`, "Sodium/potassium-transporting ATPase".

Matched from Guide to PHARMACOLOGY as `833`, "sodium/potassium-transporting ATPase subunit α-1".

Matched from Guide to PHARMACOLOGY as `834`, "sodium/potassium-transporting ATPase subunit α-2".

Matched from Guide to PHARMACOLOGY as `835`, "sodium/potassium-transporting ATPase subunit α-3".


## Why QT is not like the others

Every other group works from the target: the drug acts on it, the table says what it does, so the drug is
in the group. QT does not work that way, and that is on purpose.

Blocking the hERG channel in a dish and prolonging QT in a person are different claims. Verapamil blocks
hERG on the bench and nobody manages verapamil as a QT drug. The review cited for the hERG row says so
itself: hERG assays throw false positives.

So in this lab **the label leads**. A drug is in the QT group when its own FDA label warns about QT
prolongation, and the quoted sentence is shown with the finding so it can be read and argued with. A hERG
annotation is supporting detail when we have it and never carries the claim on its own. A drug whose label
caps the dose because of QT belongs in the group whether or not anyone annotated a channel for it.

`data/qt_labels.csv` holds those sentences, one per drug, built by `scripts/update_qt_labels.py`.


## Where the rest comes from

Which targets a drug acts on is cached in `data/pd_targets.csv` and never typed in by hand. The source sits
behind one function in `scripts/update_pd_targets.py` so it can be swapped without touching this table or
the app. Only curated mechanism of action is used, never a binding assay, because a drug binds plenty of
things in a plate that it never touches at a normal dose.

Today that source is **ChEMBL**. The one we want is the IUPHAR/BPS Guide to Pharmacology, which closed
behind registration and an API key in 2026: the web service, the downloads and the ligand pages all
redirect to a login. When a key arrives, its rows go in the same file under its own source name, its target
ids get alias rows in `data/target_aliases.csv`, and nothing else changes. Its data is CC BY-SA 4.0, so it
stays in its own files, which is what keeps share alike off the rest of this repo.

The Lab's drug list is the FDA interaction table plus every approved medicine on one of the targets below.
A drug with no FDA row can only ever produce a finding on this page's side, and the Lab says so rather than
leaving a gap that looks like a bug.
