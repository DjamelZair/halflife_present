# The target to effect table

This is the hand curated part of the pharmacodynamic side, and it is deliberately tiny. Everything else
comes from an outside source: which targets a drug acts on, and whether its label warns about QT. This page
exists so a pharmacist can check the one part we wrote ourselves and tell us where it is wrong.

**For curiosity and learning, not for clinical decisions.** Nothing here is quantified. The lab will say
that two drugs push the same way on the same part of the heart. It will never say by how much, because we
have no model that could carry that claim.

Generated from `data/target_effects.csv` by `scripts/build_pd_docs.py` on 2026-12-20. Do not edit by hand.

## What a row claims

A row says: a drug acting on this target produces this effect in this organ. Two drugs landing in the same
effect group is what makes a finding. The heart only, for now.


## Prolong the QT interval (heart)

Group id `prolongs-qt`. **The label decides who is in this group, not the target.**

### hERG

Block of the hERG potassium channel is the usual mechanism of acquired long QT. The same review warns that hERG assays throw false positives, drugs that block the channel in a dish and are not arrhythmogenic in people, which is why this group also needs the drug's own label to say so.

Source: Witchel HJ. Drug-induced hERG block and long QT syndrome. Cardiovasc Ther 2011;29:251-9. PMID 20406244. [https://doi.org/10.1111/j.1755-5922.2010.00154.x](https://doi.org/10.1111/j.1755-5922.2010.00154.x)

Matched from ChEMBL as `CHEMBL240`, "Voltage-gated inwardly rectifying potassium channel KCNH2".


## Slow the heart's electrical conduction in the sinus and AV node (heart)

Group id `slows-conduction`.

### L-type calcium channel

Blocking L-type calcium current in the sinus and AV node slows the pacemaker depolarisation and atrioventricular conduction.

Source: Mesirca P, Torrente AG, Mangoni ME. Functional role of voltage gated Ca2+ channels in heart automaticity. Front Physiol 2015;6:19. PMID 25698974. [https://doi.org/10.3389/fphys.2015.00019](https://doi.org/10.3389/fphys.2015.00019)

Matched from ChEMBL as `CHEMBL2095229`, "Voltage-gated L-type calcium channel".

### Beta-1 adrenoceptor

Beta-1 blockade measurably prolongs the refractory period of the AV node in patients: esmolol lengthened both the slow and the fast pathway.

Source: Corino VDA, Sandberg F, Mainardi LT, Platonov PG, Sornmo L. Noninvasive assessment of atrioventricular nodal function: effect of rate-control drugs during atrial fibrillation. Ann Noninvasive Electrocardiol 2015;20:534-41. PMID 25545540. [https://doi.org/10.1111/anec.12253](https://doi.org/10.1111/anec.12253)

Matched from ChEMBL as `CHEMBL213`, "Beta-1 adrenergic receptor".

### HCN channel

The funny current sets the slope of diastolic depolarisation in the sinus node, so blocking it lowers the firing rate.

Source: DiFrancesco D. The role of the funny current in pacemaker activity. Circ Res 2010;106:434-46. PMID 20167941. [https://doi.org/10.1161/CIRCRESAHA.109.208041](https://doi.org/10.1161/CIRCRESAHA.109.208041)

Matched from ChEMBL as `CHEMBL1250417`, "Potassium/sodium hyperpolarization-activated cyclic nucleotide-gated channel 4".

### Na/K-ATPase

Rate slowing by digoxin is attributed to a vagotonic effect on the AV node rather than to a direct action in the node, so this one is indirect.

Source: Cheng JWM, Rybak I. Use of digoxin for heart failure and atrial fibrillation in elderly patients. Am J Geriatr Pharmacother 2010;8:419-27. PMID 21335295. [https://doi.org/10.1016/j.amjopharm.2010.10.001](https://doi.org/10.1016/j.amjopharm.2010.10.001)

Matched from ChEMBL as `CHEMBL2095186`, "Sodium/potassium-transporting ATPase".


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
