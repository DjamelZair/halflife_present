"""The pharmacodynamic side: two drugs acting on the same target, or on targets with the same organ effect.

This is a different kind of interaction from the PK one in cyp.py and model.py. There the question is whether
one drug changes how much of the other reaches the blood. Here both drugs reach the blood exactly as they
always did, and they add up in the organ instead. Nothing here is ever quantified, there is no ratio and no
model, because the size of an added effect depends on the patient and we have no data that would carry it.

Three tables, deliberately kept apart (decided 19 December 2026):

  data/pd_targets.csv    which targets a drug acts on, from an outside source, cached. Rebuilt by
                         scripts/update_pd_targets.py, never typed in by hand.
  data/target_aliases.csv  that source's own target id mapped onto our canonical target name. One row per
                         source, so swapping or adding a source is a few rows here and nothing else.
  data/target_effects.csv  our own small hand curated part: a canonical target, the direction of action the
                         claim is about, the organ effect it produces, and the source for that claim. Every
                         row has to be checkable, and every row names which of the source's actions put a
                         drug in its group and which ones it has seen and left out. See joining_actions.

The source is swappable on purpose. The Guide to Pharmacology is the one we want, but it closed behind a
login and an API key in 2026, so ChEMBL is behind it for now. A new source writes the same four columns into
pd_targets.csv and adds its alias rows, and nothing else in the app changes.

The QT group is a special case and does not work like the others. A target alone does not license it. See
QT_GROUP and qt_evidence below.
"""

from __future__ import annotations

import hashlib
from datetime import date

from pathlib import Path

import pandas as pd

from halflife import config
from halflife.names import to_inn

# an effect group where a shared target is not enough on its own, because the lab assay and the clinic
# disagree. Verapamil blocks hERG on the bench and is not a QT drug at the bedside, so a finding built on
# hERG binding alone would be a false alarm and a pharmacist would spot it at once. A drug only joins this
# group when a clinical source, the QT warning on its own label, says so too
QT_GROUP = "prolongs-qt"

# the group with a second way in, and the asymmetry with QT above is on purpose.
#
# QT is label REQUIRED: a target alone never puts a drug in it, because hERG binding is noisy evidence
# and verapamil is the standing proof. Conduction is target OR label, either one on its own, because
# the bench is not noisy here: L-type calcium blockade and beta-1 blockade at the sinus and AV node are
# textbook rather than contested, so the mechanism is already sufficient and the label is an extra route
# for drugs whose mechanism nobody annotated. Amiodarone is that case. ChEMBL gives it one mechanism,
# hERG, and nothing about the node, so the target route misses it entirely while its own label says
# "Pacerone causes symptomatic bradycardia or sinus arrest in 2% to 4% of patients".
#
# Do not harmonise these two gates. Making conduction label-required would throw away 39 drugs that
# belong in it on their mechanism; making QT target-or-label would let every hERG binder in. They differ
# because the evidence underneath them differs.
CONDUCTION_GROUP = "slows-conduction"


def _both(ours: Path, gtopdb: Path) -> pd.DataFrame:
    """One table out of our file and the Guide to Pharmacology's own, kept apart on disk.

    Their database is ODbL and their content CC BY-SA 4.0, and share alike only stays off the rest
    of this repo while every file derived from them is separable and labelled. So nothing of
    theirs is ever written into a file that also holds ChEMBL's rows, and the two are put together
    here, in memory, where no file is created. The `source_name` column still says which row came
    from where, which `contradictions` depends on and which is also the attribution.
    """
    tables = [pd.read_csv(f, keep_default_na=False) for f in (ours, gtopdb) if f.exists()]
    return pd.concat(tables, ignore_index=True) if len(tables) > 1 else tables[0]


def load_targets() -> pd.DataFrame:
    """Which targets each drug acts on, as the outside sources gave them."""
    return _both(config.PD_TARGET_TABLE, config.GTOPDB_TARGET_TABLE)


def load_aliases() -> pd.DataFrame:
    return _both(config.TARGET_ALIAS_TABLE, config.GTOPDB_ALIAS_TABLE)


def load_effects() -> pd.DataFrame:
    return pd.read_csv(config.TARGET_EFFECT_TABLE, keep_default_na=False)


def load_qt() -> pd.DataFrame:
    """The clinical half of the QT gate: the drug's own label warning, quoted."""
    return pd.read_csv(config.QT_LABEL_TABLE, keep_default_na=False)


def load_conduction() -> pd.DataFrame:
    """The second way into the conduction group: the drug's own label saying it slows the heart.

    Unlike the QT table this one is not a gate, it is an alternative. A drug already in the group on
    its mechanism stays there whether or not its label says so, and several do say so, which is the
    only cross check these two routes get on each other."""
    if not config.CONDUCTION_LABEL_TABLE.exists():
        return pd.DataFrame(columns=["drug", "quote", "label", "url", "retrieved"])
    return pd.read_csv(config.CONDUCTION_LABEL_TABLE, keep_default_na=False)


def load_tissue() -> pd.DataFrame:
    """Drugs a row's own evidence would never have covered, with the source saying so.

    The hand curated part of the tissue gate, and it is small on purpose. See TISSUE_GATE below for
    what question a row in here has to answer."""
    if not config.TISSUE_ACCESS_TABLE.exists():
        return pd.DataFrame(columns=["drug", "gate", "verdict", "claim", "source", "source_url"])
    return pd.read_csv(config.TISSUE_ACCESS_TABLE, keep_default_na=False)


def load_atc() -> dict[str, list[str]]:
    """Every ATC code we hold, by drug. WHO's own classification, used as a gate and never as words."""
    if not config.ATC_TABLE.exists():
        return {}
    table = pd.read_csv(config.ATC_TABLE, keep_default_na=False)
    return table.groupby("drug")["atc"].apply(list).to_dict()


# The third gate, and the one that took longest to see.
#
# TISSUE_GATE. Direction says which way a drug pushes. Tissue says where. A drug can be on the right
# target, pushing the right way, and not act on the tissue the row is about, because the same target
# sits in more than one place and the drug is selective for the other one, or because the drug never
# reaches the compartment at all.
#
# The test is not a curator's judgement, it is a question anybody can check:
#
#     would this drug have shown up in the study the row's claim rests on?
#
# The evidence a row rests on defines that row's own boundary. If the answer is no, the drug does not
# belong in the group the claim creates. Two worked examples, which are the two shapes it comes in:
#
#  * The L-type calcium row rests on a paper about calcium current in the sinus and AV node.
#    Amlodipine is a dihydropyridine, selective for vascular smooth muscle, and would not have been in
#    it. WHO already made this exact distinction, so we do not have to: C08D is the calcium blockers
#    with direct cardiac effects (verapamil C08DA, diltiazem C08DB) and C08C the ones with mainly
#    vascular effects (amlodipine C08CA). The gate is the code, not our opinion, and it catches
#    cinnarizine too, which is not a cardiovascular drug at all.
#  * All four brain rows rest on PET occupancy measured in a living human brain. Domperidone is the
#    drug that measurement would fail, which is the whole reason it is usable as a prokinetic. There
#    is no machine readable register of what crosses the blood brain barrier, and ATC cannot do it
#    (domperidone A03FA03 and metoclopramide A03FA01 are the same ATC group and opposite answers), so
#    this half is a sourced exclusion in data/tissue_access.csv. Weaker, and the group says so.
#
# Conservative where the data is: no ATC code means no claim, not a free pass, because being let in
# by default is how amlodipine got here. Not conservative on the brain rows, because the default
# there would empty them, and that is stated rather than hidden.
TISSUE_GATE = "tissue"


def tissue_verdict(drug: str, gate: str, atc: dict[str, list[str]], tissue: pd.DataFrame) -> str:
    """Empty when the drug passes this row's gate, otherwise which silence it has earned."""
    if not gate:
        return ""
    if gate.startswith("atc:"):
        want = gate.split(":", 1)[1]
        codes = atc.get(drug) or atc.get(to_inn(drug).lower()) or []
        if not codes:
            return "tissue-unknown"
        return "" if any(c.startswith(want) for c in codes) else "tissue-elsewhere"
    hit = tissue[(tissue["drug"] == drug) & (tissue["gate"] == gate)]
    if not len(hit):
        return ""
    return f"tissue-{hit.iloc[0]['verdict']}"


def load_conflicts() -> pd.DataFrame:
    """Where two curated sources point opposite ways, which source we kept and why.

    Ours, not either source's, so it lives in data/ rather than data/gtopdb/. One row per drug and
    canonical target, each with the paper the decision rests on, because this is the one place the
    app overrules a source and a decision with no reason beside it is the thing this project does
    not do. `contradictions` refuses to let the update finish while a clash has no row here.
    """
    return pd.read_csv(config.SOURCE_CONFLICT_TABLE, keep_default_na=False)


def canonical(targets: pd.DataFrame, aliases: pd.DataFrame) -> pd.DataFrame:
    """Adds our canonical target name. A target nobody has mapped keeps an empty one and makes no finding.

    Then drops the losing side of every clash we have already ruled on. **In the loader rather
    than in the file**, because the files are generated: deleting a row from one of them by hand
    would be undone by the next crawl and nobody would notice, which is a fix that rots. The
    decision sits in data/source_conflicts.csv with its paper, and the generated tables stay
    exactly as the sources gave them.
    """
    key = {(r.source_name, str(r.source_target_id)): r.target for r in aliases.itertuples()}
    out = targets.copy()
    out["target"] = [key.get((r.source_name, str(r.source_target_id)), "") for r in out.itertuples()]
    if not config.SOURCE_CONFLICT_TABLE.exists():
        return out
    ruled = {(r.drug.lower(), r.target, r.drop) for r in load_conflicts().itertuples()}
    keep = [(r.drug.lower(), r.target, r.source_name) not in ruled for r in out.itertuples()]
    return out[keep].reset_index(drop=True)


def acts_on(drug: str, rows: pd.DataFrame) -> pd.DataFrame:
    """The mapped targets of one drug. Empty when the source has never heard of it."""
    return rows[(rows["drug"] == to_inn(drug).lower()) & (rows["target"] != "")]


def listed(cell: str) -> set[str]:
    """One cell of target_effects.csv holding several actions, written a|b|c.

    An empty cell read without `keep_default_na=False` arrives as a float, and str() turns that
    into the word "nan", which is how "Seen and deliberately left out: `nan`" reached a page the
    app links to. A cell holding no actions holds no actions whichever way it was read.
    """
    if cell is None or cell != cell:  # NaN is the only value that is not equal to itself
        return set()
    return {part.strip() for part in str(cell).split("|") if part.strip()}


def joining_actions(effects: pd.DataFrame) -> dict[tuple[str, str], str]:
    """(target, action) to effect group, for the actions a row actually claims.

    The target alone is not the claim. A drug can act on one target in opposite directions, and ChEMBL
    says which: it files 12 inhibitors and 9 releasing agents on the dopamine transporter, and antagonists,
    partial agonists and plain agonists on the D2 receptor. For a while this function keyed on the target
    alone, so cabergoline, a dopamine agonist, sat in a group saying it blocks dopamine receptors, with the
    word agonist printed four lines below it on the same card. Dobutamine did the same in the heart group.
    Each effect row now names the actions that put a drug in its group, and anything else makes no finding."""
    return {(row.target, action): row.effect
            for row in effects.itertuples() for action in listed(row.actions)}


def undecided_actions(effects: pd.DataFrame, rows: pd.DataFrame) -> dict[str, set[str]]:
    """Per target, the actions the source uses that our effect row says nothing about.

    Empty is the only acceptable answer. Anything in here is a direction of action nobody has ruled on,
    and an unruled direction is how an agonist joins a group about blockade. The update script stops on
    this and a test refuses it, the same way an unknown FDA footnote stops the FDA rebuild."""
    out: dict[str, set[str]] = {}
    for row in effects.itertuples():
        decided = listed(row.actions) | listed(row.ignores)
        seen = set(rows[rows["target"] == row.target]["action"])
        if seen - decided:
            out[row.target] = seen - decided
    return out


def contradictions(rows: pd.DataFrame, effects: pd.DataFrame) -> dict[tuple[str, str], dict[str, set[str]]]:
    """Where two curated sources disagree about the direction of the same drug on the same target.

    Empty is the only acceptable answer, same as undecided_actions, and for a sharper reason.

    This exists because of dexamfetamine. ChEMBL files it as a releasing agent on the noradrenaline and
    dopamine transporters; the Guide to Pharmacology files the same drug on the same two transporters as
    an inhibitor, in human, flagged as a primary target. Our rows claim blockade, so one source keeps the
    drug out of the group and the other walks it straight in. Unioning two sources would have taken the
    more generous answer every time and silently published the claim our own notes say is wrong, because
    an amfetamine is a transporter substrate that reverses transport, not a reuptake blocker.

    So a disagreement is not a row to merge, it is a row to stop on. One source being coarser than another
    is ordinary and the action gate already handles it; two sources pointing opposite ways is a question
    about the pharmacology that no amount of code can settle, and it needs a person. The update script
    refuses to finish while any of these exist, the same way it refuses an action nobody has ruled on.

    A disagreement is specifically: for one drug and one canonical target, one source gives an action that
    joins a group and another gives an action that does not. Two sources both joining, or both not, agree
    for our purposes even when they use different words, because the claim we make is the same either way."""
    joins = joining_actions(effects)
    seen: dict[tuple[str, str], dict[str, set[str]]] = {}
    for row in rows.itertuples():
        if not row.target:
            continue
        seen.setdefault((row.drug, row.target), {}).setdefault(row.source_name, set()).add(row.action)
    out = {}
    for (drug, target), by_source in seen.items():
        if len(by_source) < 2:
            continue
        verdicts = {src: any(joins.get((target, a)) for a in actions) for src, actions in by_source.items()}
        if len(set(verdicts.values())) > 1:
            out[(drug, target)] = by_source
    return out


def groups_for(drug: str, rows: pd.DataFrame, effects: pd.DataFrame, qt: set[str],
               conduction: set[str] = frozenset(), atc: dict[str, list[str]] | None = None,
               tissue: pd.DataFrame | None = None) -> dict[str, list[dict]]:
    """The effect groups this drug belongs to, and which of its targets put it there.

    Every group but one works the same way: the drug acts on a target in a direction our table claims an
    effect for, so the drug is in that group. The QT group does not work that way, and this is the whole
    reason the gate exists. There the label leads. A drug is in the QT group when its own label warns about
    QT prolongation, full stop, and hERG is supporting detail we show when we have it. Blocking hERG never
    carries the claim on its own, which is why verapamil is not a QT drug here, and a drug whose label caps
    the dose precisely because of QT is not thrown out just because nobody annotated a channel for it."""
    joins = joining_actions(effects)
    gates = {r.target: getattr(r, "gate", "") for r in effects.itertuples()}
    # loaded rather than defaulted to empty. an empty ATC table makes every gated row read as
    # "no code, so no claim", which is the conservative answer for one drug and a silent wipe of the
    # whole group when it is the default. findings() hit exactly that and lost verapamil and diltiazem
    atc = load_atc() if atc is None else atc
    tissue = load_tissue() if tissue is None else tissue
    mine = acts_on(drug, rows)
    part = lambda row: {"target": row.target, "name": row.target_name, "action": row.action,
                        "source": row.source_name, "url": row.url}
    found: dict[str, list[dict]] = {}
    for row in mine.itertuples():
        effect = joins.get((row.target, row.action))
        if not effect or effect == QT_GROUP:
            continue  # a QT target alone never puts a drug in the group, only the label does
        if tissue_verdict(drug, gates.get(row.target, ""), atc, tissue):
            continue  # right target, right direction, wrong tissue. why travels with the row in table_json
        found.setdefault(effect, []).append(part(row))
    if to_inn(drug).lower() in qt:
        # the supporting hERG annotation, when there is one, and only where it points the same way as
        # the row. a drug the source files as something other than a channel blocker is not evidence here
        found[QT_GROUP] = [part(row) for row in mine.itertuples()
                           if joins.get((row.target, row.action)) == QT_GROUP]
    if to_inn(drug).lower() in conduction:
        # setdefault, not assignment: this route is an alternative and not a gate, so a drug already in
        # the group on its mechanism keeps the mechanism rows it got there with. Amiodarone arrives with
        # an empty list because nobody annotated it a node target, and that empty list is the honest
        # picture: the claim rests on the label, which the card shows
        found.setdefault(CONDUCTION_GROUP, [])
    return found


def table_json() -> dict:
    """Everything the app needs, with the pharmacology already decided here.

    The javascript only intersects two drugs' effect groups. It holds no target list, no gate and no
    opinion about what a target does, the same way the Lab's javascript holds no CYP pharmacology."""
    rows = canonical(load_targets(), load_aliases())
    effects, qt = load_effects(), load_qt()
    gate = set(qt["drug"])
    slowing = load_conduction()
    slows = set(slowing["drug"])
    # the QT group is decided by the label, so a drug with a label warning belongs in the app even when
    # nobody has annotated a target for it. citalopram is the case: its label caps the dose because of QT
    # and ChEMBL knows it only as a serotonin transporter inhibitor
    joins = joining_actions(effects)
    covered = set(effects["target"])
    atc, tissue = load_atc(), load_tissue()
    gates = {r.target: getattr(r, "gate", "") for r in effects.itertuples()}
    drugs, unclaimed = {}, {}
    for drug in sorted(set(rows["drug"]) | gate | slows):
        groups = groups_for(drug, rows, effects, gate, slows, atc, tissue)
        if groups:
            drugs[drug] = groups
        # it acts on a target we do have a row for, but no claim comes out of it. two ways that happens.
        # the direction is wrong: cabergoline is a D2 agonist and the D2 group holds blockade, so it has to
        # stay in the Lab and say so, because taking a false claim away must never take the drug away with
        # it. or the direction is right and the group needs more than a direction: the QT group is decided
        # by the label, so a hERG blocker with no QT warning matched a row and still joins nothing. that
        # second case fell between the two gates and vernakalant disappeared out of the Lab entirely,
        # neither in a group nor able to explain itself
        # which of the two it is travels with the row, because the javascript holds no pharmacology and
        # must not guess: the sentence for a wrong direction and the sentence for a refused group are
        # different sentences, and saying the source filed this as something else would be untrue of a
        # hERG blocker that the source filed as exactly that
        def pointless(row) -> str:
            effect = joins.get((row.target, row.action))
            if effect is None:
                return "direction"
            if effect == QT_GROUP and to_inn(drug).lower() not in gate:
                return "clinical"
            return tissue_verdict(drug, gates.get(row.target, ""), atc, tissue)
        # computed for every drug now, not only for drugs that joined nothing at all. That one word,
        # "continue", was the per pair version of these silences: a drug that joined one group and was
        # refused another had no way to say why it was refused, because the loop had already moved on.
        # Three things wanted the per drug version and it is one change: this gate, where dronedarone
        # keeps its HCN claim and loses its calcium one and has to say so; a group page, which is the
        # question "who is not in this group and why" asked of everybody; and a third drug on the Lab,
        # where the common case is that two of the three share a group and the third does not.
        # each reason carries the effect it was refused from, because "not in this group" is the thing
        # being explained and a reason with no group attached cannot be shown next to one
        # the ATC half carries the code with it, because "WHO files it somewhere else" is a claim the
        # reader should be able to check in one glance, and the code is the whole reason
        def codes_for(row) -> dict:
            gate = gates.get(row.target, "")
            if not gate.startswith("atc:"):
                return {}
            return {"wanted": gate.split(":", 1)[1],
                    "codes": [c for c in (atc.get(drug) or []) ]}
        why = [{"target": r.target, "name": r.target_name, "action": r.action, "url": r.url,
                "effect": joins.get((r.target, r.action)) or "", "why": pointless(r), **codes_for(r)}
               for r in acts_on(drug, rows).itertuples() if r.target in covered and pointless(r)]
        # a refused row for a group the drug is in anyway is not a silence, it is a route that did not
        # happen to be the one. Dronedarone is in slows-conduction through the funny current and is
        # refused the calcium route, and printing "not in this group" beside its own finding would be
        # both confusing and untrue. The claim is what the drug is in, not how many ways it got there
        why = [w for w in why if w["effect"] not in groups]
        # one refusal per target per reason, and the action is deliberately not in the key. Before
        # GtoPdb landed every drug had one row per target, so this could not happen and nothing was
        # looking; with a second source browse printed pindolol's chip twice under one rule and
        # counted it twice in "18 drugs we kept out", because ChEMBL and GtoPdb word the same
        # non-joining direction differently. A refusal says "this drug acts on this target in a way
        # that does not join", and no screen prints which word the source used, so two wordings of
        # one refusal are one refusal. The first row wins, which is ChEMBL wherever both hold it,
        # because the concatenation puts ours first
        seen, once = set(), []
        for w in why:
            key = (w["target"], w["why"], w["effect"])
            if key not in seen:
                seen.add(key)
                once.append(w)
        why = once
        if why:
            unclaimed[drug] = why
    return {
        "unclaimed": unclaimed,
        # every drug we hold a source row for, whatever that row turned out to be worth. the Lab joins
        # this against the FDA table, because a drug in neither list cannot be typed and so cannot be
        # asked about at all.
        #
        # I expected this to be the expensive term. The note said 175 other drugs sat in doxepin's
        # position and giving them all a reason would make the picker's "No FDA row" label a lie about
        # most of them. Counted: 176 drugs are silent here, and 175 of them have an FDA row, so they
        # already take the FDA branch of that label and never see the body one. Exactly one drug is in
        # the Lab by no route at all, and it is doxepin. The lie never had anywhere to happen.
        # the QT label is a source row too: foscarnet and moxifloxacin are in that group on their
        # label alone, with no target annotated anywhere, which is citalopram's case generalised
        "known": sorted(set(rows["drug"]) | gate | slows),
        "sources": sorted(set(rows["source_name"])),
        "retrieved": max(rows["retrieved"]) if len(rows) else "",
        "effects": {r.effect: {"says": r.says, "organ": r.organ} for r in effects.itertuples()},
        "targets": [{"target": r.target, "effect": r.effect, "claim": r.claim,
                     "source": r.source, "url": r.source_url} for r in effects.itertuples()],
        "drugs": drugs,
        # the clinical half of the QT gate travels with the data, so the app can show the sentence it rests on
        "qt": {r.drug: {"quote": r.quote, "label": r.label, "url": r.url} for r in qt.itertuples()},
        "qtEffect": QT_GROUP,
        # the label half of the conduction group, same shape as qt above and shown the same way: only
        # ever inside its own finding, never on a card about something else
        "conduction": {r.drug: {"quote": r.quote, "label": r.label, "url": r.url}
                       for r in slowing.itertuples()},
        "conductionEffect": CONDUCTION_GROUP,
        # the sourced half of the tissue gate, so a screen can quote why a drug was left out rather
        # than asserting it. the ATC half needs no table here: the reason is WHO's own code
        "tissue": {r.drug: {"gate": r.gate, "verdict": r.verdict, "claim": r.claim,
                            "source": r.source, "url": r.source_url}
                   for r in tissue.itertuples()},
    }


def findings(a: str, b: str) -> list[dict]:
    """The pharmacodynamic findings for a pair, newest data each call. One per shared effect group.

    Never a number. The two drugs push the same way on the same part of the body, that is the whole claim."""
    rows = canonical(load_targets(), load_aliases())
    effects = load_effects()
    qt, slows = set(load_qt()["drug"]), set(load_conduction()["drug"])
    atc, tissue = load_atc(), load_tissue()
    first = groups_for(a, rows, effects, qt, slows, atc, tissue)
    second = groups_for(b, rows, effects, qt, slows, atc, tissue)
    words = {r.effect: r for r in effects.drop_duplicates("effect").itertuples()}
    out = []
    for effect in sorted(set(first) & set(second)):
        out.append({"effect": effect, "says": words[effect].says, "organ": words[effect].organ,
                    "a": first[effect], "b": second[effect]})
    return out


def all_pairs() -> list[tuple[str, str]]:
    """Every pair of drugs that share an effect group.

    The body side's answer to cyp.all_pairs, and it has to be its own function rather than a filter
    over that one: most of these drugs have no FDA row at all, so they are not in the kinetic list to
    be filtered. That is the whole reason the interaction of the day could never land on one.

    Shuffled by a hash the same way, so neighbouring days get different drugs and different organs,
    and hashlib rather than hash() because that one changes every time python starts."""
    rows = canonical(load_targets(), load_aliases())
    effects, gate = load_effects(), set(load_qt()["drug"])
    groups: dict[str, set[str]] = {}
    for drug in sorted(set(rows["drug"]) | gate):
        for effect in groups_for(drug, rows, effects, gate):
            groups.setdefault(effect, set()).add(drug)
    pairs: set[tuple[str, str]] = set()
    for members in groups.values():
        ordered = sorted(members)
        for i, a in enumerate(ordered):
            for b in ordered[i + 1:]:
                pairs.add((a, b))
    return sorted(pairs, key=lambda ab: hashlib.sha256("|".join(ab).encode()).hexdigest())


def daily_pair(day: date) -> tuple[str, str] | None:
    """Same pair all day, a different one tomorrow, every pair once before any repeats."""
    pairs = all_pairs()
    return pairs[day.toordinal() % len(pairs)] if pairs else None
