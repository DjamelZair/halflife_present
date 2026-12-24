"""Where the two routes into the conduction group agree, and where they do not.

The conduction group has two doors, a mechanism row and the drug's own label, and they are the only
check either one gets. Three drugs came through both on 24 December 2026, which is a small validation
and worth keeping as a number rather than a note: a route that never contradicts the other is either
sound or redundant, and only the counts say which.

Four buckets, and the interesting one is the third:
  both      a mechanism row and a label sentence. The routes agree.
  target    a mechanism row, label asked and silent. Not a contradiction, labels are written per drug
            and a beta blocker's label may simply not use the word, but a rising count here means the
            label route is adding nothing the mechanism did not already have.
  label     a label sentence, no mechanism row. The reason this gate exists. Amiodarone is here.
  unasked   a mechanism row whose label openFDA has no readable single ingredient version of. Not a
            disagreement, just a drug the second route could not reach.

Offline: it reads outputs/conduction_crawl.json, which the update script writes, so it costs nothing
and can run after every rebuild. Re-run it after a new source lands, when the overlap should grow.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from halflife import config  # noqa: E402
from halflife.interactions import pd as pd_side  # noqa: E402


def buckets() -> dict[str, list[str]]:
    rows = pd_side.canonical(pd_side.load_targets(), pd_side.load_aliases())
    effects = pd_side.load_effects()
    labelled = set(pd_side.load_conduction()["drug"])
    # the mechanism route on its own, with neither label set handed in
    by_target = {d for d in set(rows["drug"])
                 if pd_side.CONDUCTION_GROUP in pd_side.groups_for(d, rows, effects, set())}
    crawl = json.loads(config.CONDUCTION_CRAWL.read_text(encoding="utf-8")) \
        if config.CONDUCTION_CRAWL.exists() else {}
    asked = set(crawl.get("silent", [])) | set(crawl.get("matched", [])) | set(crawl.get("excluded", []))
    return {
        "both": sorted(by_target & labelled),
        "target": sorted(d for d in by_target - labelled if d in asked),
        "label": sorted(labelled - by_target),
        "unasked": sorted(d for d in by_target - labelled if d not in asked),
        "excluded": sorted(crawl.get("excluded", [])),
    }


def main() -> None:
    out = buckets()
    if not config.CONDUCTION_CRAWL.exists():
        print("No crawl record yet, so silence cannot be told from an unreadable label.")
        print("Run: python scripts/update_conduction_labels.py\n")
    agree, contradict = len(out["both"]), len(out["target"])
    print(f"agreement  {agree:3}  both routes put the drug in the group")
    print(f"silence    {contradict:3}  mechanism says yes, label was asked and did not say so")
    print(f"label only {len(out['label']):3}  only the label puts it in, which is why this gate exists")
    print(f"unasked    {len(out['unasked']):3}  mechanism says yes, no readable label to ask")
    if agree + contradict:
        print(f"\nof the drugs where both routes could speak, {100 * agree // (agree + contradict)}% agree")
    for name in ("both", "label", "target", "excluded"):
        if out[name]:
            print(f"\n{name}:\n  " + ", ".join(out[name]))


if __name__ == "__main__":
    main()
