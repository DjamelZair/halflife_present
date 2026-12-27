// what the Lab shows when a pair has no PK finding. three different pictures, because they are three
// different answers: the two never touch the same gate, they touch it in the same role, or FDA calls the
// effect weak. lab-story-model.js works out which one, this only draws it

import { boundaryLine, buildNoFinding, noFindingWords, CLEARANCE_BOUNDARY, EXAMPLES_LINE, WEAK_LINE }
  from "./lab-story-model.js";

const byId = (id) => document.getElementById(id);
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

function chip(gate, isShared) {
  const li = document.createElement("li");
  li.textContent = `${gate.target}, ${gate.role}`;
  li.className = `nm-chip${isShared ? " shared" : ""}${gate.weak ? " weak" : ""}`;
  return li;
}

function sideGates(listId, noneId, gates, sharedNames, drug) {
  const list = byId(listId);
  const none = byId(noneId);
  list.replaceChildren(...gates.map((g) => chip(g, sharedNames.has(g.target))));
  list.hidden = !gates.length;
  none.hidden = gates.length > 0;
  // a drug can sit in one table and not the other, so say which it is rather than "no interactions"
  none.textContent = gates.length ? "" : `${cap(drug)} is not in the FDA table, so there is no data here for it.`;
}

export function showNoFinding({ cyp, model, a, b }) {
  const result = buildNoFinding({ cyp, model, a, b });
  const words = noFindingWords(result);
  const sharedNames = new Set(result.shared.map((s) => s.target));

  byId("nm-title").textContent = words.title;
  byId("nm-lead").textContent = words.lead;
  byId("nm-name-a").textContent = cap(a);
  byId("nm-name-b").textContent = cap(b);
  sideGates("nm-gates-a", "nm-none-a", result.gates.a, sharedNames, a);
  sideGates("nm-gates-b", "nm-none-b", result.gates.b, sharedNames, b);
  document.querySelector(".nm-grid").dataset.case = result.reason;

  const shared = byId("nm-shared");
  shared.hidden = !result.shared.length;
  if (result.shared.length) {
    byId("nm-shared-title").textContent = `Both touch ${result.sharedNames}`;
    byId("nm-shared-list").replaceChildren(...result.shared.map(({ target, a: ga, b: gb }) => {
      const li = document.createElement("li");
      const name = document.createElement("span");
      name.className = "nm-shared-target";
      name.textContent = target;
      const roles = document.createElement("span");
      roles.textContent = `${cap(a)} ${ga.map((g) => g.role).join(" and ")} · ${cap(b)} ${gb.map((g) => g.role).join(" and ")}`;
      li.append(name, roles);
      return li;
    }));
  }

  /* Why a commercial checker answers this pair and we do not. It goes on the same-role and weak
     answers, which are the two where the pair genuinely does share a gate and the lab still says
     nothing, and that is the combination that reads as a broken app. On the "apart" answer there is
     no shared gate to explain away, and the sentence would be noise. */
  const boundary = byId("nm-boundary");
  boundary.textContent = result.reason === "apart" ? "" : boundaryLine(cyp?.victimless);
  boundary.hidden = !boundary.textContent;

  // the weak line goes wherever a weak role is on screen, not only in the weak case: a chip saying
  // "weak inhibitor" next to no finding at all otherwise reads as a broken app
  const anyWeak = [...result.gates.a, ...result.gates.b].some((g) => g.weak);
  const weak = byId("nm-weak");
  weak.textContent = WEAK_LINE;
  weak.hidden = !anyWeak;

  const hint = byId("nm-hint");
  // in the weak case the weak line already says it, no need to say it twice
  hint.textContent = words.hint === WEAK_LINE ? "" : words.hint;
  hint.hidden = !hint.textContent;
  byId("nm-examples").textContent = EXAMPLES_LINE;

  // the one sentence that is always on screen, and the fold that holds the long version of each
  // bound.
  //
  // The fold used to be withheld when the examples line was the only thing behind it, on the
  // grounds that CLEARANCE_BOUNDARY above says much the same and the control should not open onto
  // a sentence he has already read. That was me deciding, in a line of layout code, that a
  // sentence the model built need not appear, and on the "apart" answer it is the only thing the
  // reader gets about why a silence is not a clean bill of health. A sentence that is too close to
  // another one is a writing problem and it gets solved in the words, never by quietly dropping
  // one of them where nobody can see the decision. So the fold is offered whenever it holds
  // anything, and nothing the model produces is left unrendered.
  byId("nm-bound-lead").textContent = CLEARANCE_BOUNDARY;
  const more = byId("nm-more");
  const behind = [boundary, weak, hint, byId("nm-examples")].some((p) => !p.hidden && p.textContent);
  more.hidden = !behind;
  if (!behind) more.open = false;
  return result;
}
