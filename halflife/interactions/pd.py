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
  data/target_effects.csv  our own small hand curated part: a canonical target, the organ effect it produces,
                         and the source for that claim. The heart only. Every row has to be checkable.

The source is swappable on purpose. The Guide to Pharmacology is the one we want, but it closed behind a
login and an API key in 2026, so ChEMBL is behind it for now. A new source writes the same four columns into
pd_targets.csv and adds its alias rows, and nothing else in the app changes.

The QT group is a special case and does not work like the others. A target alone does not license it. See
QT_GROUP and qt_evidence below.
"""

from __future__ import annotations

import pandas as pd

from halflife import config
from halflife.names import to_inn

# an effect group where a shared target is not enough on its own, because the lab assay and the clinic
# disagree. Verapamil blocks hERG on the bench and is not a QT drug at the bedside, so a finding built on
# hERG binding alone would be a false alarm and a pharmacist would spot it at once. A drug only joins this
# group when a clinical source, the QT warning on its own label, says so too
QT_GROUP = "prolongs-qt"


def load_targets() -> pd.DataFrame:
    """Which targets each drug acts on, as the outside source gave them."""
    return pd.read_csv(config.PD_TARGET_TABLE, keep_default_na=False)


def load_aliases() -> pd.DataFrame:
    return pd.read_csv(config.TARGET_ALIAS_TABLE, keep_default_na=False)


def load_effects() -> pd.DataFrame:
    return pd.read_csv(config.TARGET_EFFECT_TABLE, keep_default_na=False)


def load_qt() -> pd.DataFrame:
    """The clinical half of the QT gate: the drug's own label warning, quoted."""
    return pd.read_csv(config.QT_LABEL_TABLE, keep_default_na=False)


def canonical(targets: pd.DataFrame, aliases: pd.DataFrame) -> pd.DataFrame:
    """Adds our canonical target name. A target nobody has mapped keeps an empty one and makes no finding."""
    key = {(r.source_name, str(r.source_target_id)): r.target for r in aliases.itertuples()}
    out = targets.copy()
    out["target"] = [key.get((r.source_name, str(r.source_target_id)), "") for r in out.itertuples()]
    return out


def acts_on(drug: str, rows: pd.DataFrame) -> pd.DataFrame:
    """The mapped targets of one drug. Empty when the source has never heard of it."""
    return rows[(rows["drug"] == to_inn(drug).lower()) & (rows["target"] != "")]


def groups_for(drug: str, rows: pd.DataFrame, effects: pd.DataFrame, qt: set[str]) -> dict[str, list[dict]]:
    """The effect groups this drug belongs to, and which of its targets put it there.

    Every group but one works the same way: the drug acts on a target, our table says what that target does,
    so the drug is in that group. The QT group does not work that way, and this is the whole reason the
    gate exists. There the label leads. A drug is in the QT group when its own label warns about QT
    prolongation, full stop, and hERG is supporting detail we show when we have it. Blocking hERG never
    carries the claim on its own, which is why verapamil is not a QT drug here, and a drug whose label caps
    the dose precisely because of QT is not thrown out just because nobody annotated a channel for it."""
    effect_of = {r.target: r.effect for r in effects.itertuples()}
    mine = acts_on(drug, rows)
    found: dict[str, list[dict]] = {}
    for row in mine.itertuples():
        effect = effect_of.get(row.target)
        if not effect or effect == QT_GROUP:
            continue  # a QT target alone never puts a drug in the group, only the label does
        found.setdefault(effect, []).append(
            {"target": row.target, "name": row.target_name, "action": row.action,
             "source": row.source_name, "url": row.url})
    if to_inn(drug).lower() in qt:
        qt_targets = [r.target for r in effects.itertuples() if r.effect == QT_GROUP]
        found[QT_GROUP] = [{"target": row.target, "name": row.target_name, "action": row.action,
                            "source": row.source_name, "url": row.url}
                           for row in mine.itertuples() if row.target in qt_targets]
    return found


def table_json() -> dict:
    """Everything the app needs, with the pharmacology already decided here.

    The javascript only intersects two drugs' effect groups. It holds no target list, no gate and no
    opinion about what a target does, the same way the Lab's javascript holds no CYP pharmacology."""
    rows = canonical(load_targets(), load_aliases())
    effects, qt = load_effects(), load_qt()
    gate = set(qt["drug"])
    # the QT group is decided by the label, so a drug with a label warning belongs in the app even when
    # nobody has annotated a target for it. citalopram is the case: its label caps the dose because of QT
    # and ChEMBL knows it only as a serotonin transporter inhibitor
    drugs = {}
    for drug in sorted(set(rows["drug"]) | gate):
        groups = groups_for(drug, rows, effects, gate)
        if groups:
            drugs[drug] = groups
    return {
        "sources": sorted(set(rows["source_name"])),
        "retrieved": max(rows["retrieved"]) if len(rows) else "",
        "effects": {r.effect: {"says": r.says, "organ": r.organ} for r in effects.itertuples()},
        "targets": [{"target": r.target, "effect": r.effect, "claim": r.claim,
                     "source": r.source, "url": r.source_url} for r in effects.itertuples()],
        "drugs": drugs,
        # the clinical half of the QT gate travels with the data, so the app can show the sentence it rests on
        "qt": {r.drug: {"quote": r.quote, "label": r.label, "url": r.url} for r in qt.itertuples()},
        "qtEffect": QT_GROUP,
    }


def findings(a: str, b: str) -> list[dict]:
    """The pharmacodynamic findings for a pair, newest data each call. One per shared effect group.

    Never a number. The two drugs push the same way on the same part of the body, that is the whole claim."""
    rows = canonical(load_targets(), load_aliases())
    effects = load_effects()
    qt = set(load_qt()["drug"])
    first, second = groups_for(a, rows, effects, qt), groups_for(b, rows, effects, qt)
    words = {r.effect: r for r in effects.drop_duplicates("effect").itertuples()}
    out = []
    for effect in sorted(set(first) & set(second)):
        out.append({"effect": effect, "says": words[effect].says, "organ": words[effect].organ,
                    "a": first[effect], "b": second[effect]})
    return out
