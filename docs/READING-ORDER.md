# Reading order, per screen

Written 27 December 2026, before any markup moved, because the order is the decision and the
markup is only how it gets carried out.

**The rule for every screen.** Four ranks, and nothing shares a rank with something of a
different kind:

| Rank | What it is | How it looks |
|---|---|---|
| 1 | **What was found** | The claim, in a heading. One per finding. |
| 2 | **Why we say it** | The evidence it rests on: the target, the label sentence, the table row. |
| 3 | **What bounds it** | Where the claim stops. Always present, never at body rank. |
| 4 | **Detail** | Everything a curious person digs for. Behind a disclosure that says what is in it. |

Ranks 3 and 4 are the ones the app currently prints as more paragraphs at rank 2, which is the
whole complaint. Rank 3 is never hidden outright, because a bound nobody reads is a bound we do
not really have: it stays visible as one sentence, and the long version goes to rank 4.

**Disclosure is one pattern, not two.** The Lab already has "For the nerds". Everything that
folds away uses that same control, with a label naming its contents. No second accordion style,
no "read more", no modal.

---

## Today

The calmest screen already, and the order is right. It changes least.

Now, in order: hero molecule, MOLECULE OF THE DAY + name, why it is here, Interaction of the day
box, Today + three cards, ATC chip, USED FOR, HOW IT WORKS, Full text and properties, the
curiosity line.

**Keep.** This paragraph used to call for one change and the change was not needed. Measured on
the live page on 27 December: the fact sources are already 12 px in `--text-secondary` against a
14 px white claim, which is rank 2 against rank 1, exactly as it should be. What made them look
heavy in a screenshot is the 44 px touch target every link carries, which is an accessibility
floor and not a rank. Read off a picture, corrected by a measurement. The one thing they were
missing is that nothing said they leave the app, and that is now the external-link mark.

| Rank | Today |
|---|---|
| 1 | The molecule, its name, and one line on why it is here |
| 1 | Interaction of the day: which kind, the pair, what they do |
| 1 | The three cards, each a claim with its lane |
| 2 | Each card's source line; each molecule fact's source mark |
| 3 | "For curiosity and learning, not for clinical decisions. Every item links to its source." |
| 4 | Full text and properties, which is the Molecule screen |

---

## Molecule

Now: search field, Back to today's molecule, name + formula, 3D structure, Show hydrogens, drag
hint, FDA interaction table + role chips, the weak-role sentence, See X in the Lab, Drug
interactions on the label + quote + provenance, Properties table, Atom colours, the curiosity line.

**Two problems.** `Atom colours` is a full section at rank 1 for a legend, and the label quote's
provenance ("Quoted from the US prescribing information ... version of 2024-02-02, through openFDA.
Not the European SmPC.") is three lines of rank 2 sitting at body weight.

| Rank | Molecule | Change |
|---|---|---|
| 1 | Name, formula, the structure | unchanged |
| 1 | FDA interaction table: the role chips | unchanged |
| 1 | Drug interactions on the label: the quote itself | unchanged |
| 2 | Which source each role came from; the label's own sentence | unchanged |
| 3 | The weak-role sentence; "not the European SmPC"; and the new boundary sentence (section 7 of the brief) | one line each, visible |
| 4 | Full provenance of the label quote, version and route; Properties table; **Atom colours** | **done**, 27 December. One `For the nerds`, the same control the Lab uses |
| 1 | See X in the Lab | **done**, 27 December. Above the weak sentence, which is rank 3 |

---

## Lab

The screen the complaint is about. Measured today at **3869 px tall** on a 390 px phone for
amiodarone + verapamil, which is about eleven screenfuls.

Now, in order: title, back link, the pair chips, the kind badge, the body claim, a paragraph, the
group sentence, an inset explaining group membership, the heart, the ECG and its caption, the four
conduction structures with lit/unlit explanations, each drug's label quote, a disclosure, a
provenance paragraph, a link to the target table, a bounded box, the PK heading, a paragraph, two
role-chip cards, a shared-role box, **four consecutive boundary paragraphs**, three suggested
pairs, the two drug fields, For the nerds, the curiosity line.

**The four consecutive boundary paragraphs are the single worst thing on the screen.** They are
rank 3 printed at rank 1's weight, they come after the finding has already been made, and there
are four of them in a row with no heading between them.

**Second problem: the two drug fields are at the very bottom**, under everything. They are the
control that changes the whole screen and they are eleven screenfuls from the top.

> **Closed 27 December 2026.** The first attempt was a sticky bar of two name chips at the top
> that focused the real fields, and it made the loop longer rather than shorter: tapping a chip
> ran `scrollIntoView` and `focus()` on an element 3,400 px below, so the reader was thrown to
> the bottom of the page with the answer they had just asked for entirely above them. A proxy for
> a control goes where the control is. So the fields moved instead, the bar is deleted, and there
> is one input per side again. Measured after: focusing a field from 2,766 px down moves the page
> by 0 px, and the Lab is 3,610 px rather than 3,840.

**Third: "For curiosity and learning" appears twice**, once in the bounded box and once at the end.

### The order it should read in

| Rank | Lab | Note |
|---|---|---|
| 1 | The pair, and the two fields that change it | **done**, 27 December. Sticky once a pair resolves, 77 px tall; 258 px and not sticky while unresolved |
| 1 | **What was found**, per finding, as a heading: "Both slow the heart's electrical conduction in the sinus and AV node" | the claim, nothing else |
| 1 | The organ drawing for that finding | it is the claim restated, so it belongs at rank 1 |
| 2 | **Why we say it**: each drug's route in, the target chip or the quoted label sentence | one block per drug, as now |
| 3 | **What bounds it**: one sentence. "No amount of effect is shown or implied." | visible, one line |
| 4 | What we claim the target does and who says so; the ChEMBL and label provenance; the link to the target table | the existing disclosure, kept |
| 1 | The PK answer, as a heading: "They meet, but in the same role" | unchanged |
| 2 | The role chips per drug, and the shared-role box | unchanged |
| 3 | **One** boundary sentence, the new one from section 7 | replaces the four paragraphs |
| 4 | The other three boundary paragraphs, folded, labelled "Where the FDA table stops" | the four become one plus a disclosure |
| 4 | For the nerds: the model, the sliders, the charts | unchanged |
| 3 | The curiosity line, once, at the end | the duplicate in the bounded box goes |
| 1 | Suggested pairs | stay, but below the fields they feed |

### The four answer shapes, same skeleton

Every shape fills the same four ranks, so the screen never changes character:

* **A PK finding.** 1 the ratio and who is victim. 2 the shared enzyme and each role. 3 the model
  is illustrative. 4 the numbers, the sliders.
* **A body finding.** As the table above.
* **No PK finding, the three silences** (apart, same-role, weak). 1 names which silence it is.
  2 shows both drugs with their gates. 3 is the boundary sentence. 4 is the FDA table's limits.
  A silence is a finding and gets rank 1, not an apology in small text.
* **Both at once** (propafenone + sotalol). Two rank 1 headings, each with its own 2, 3 and 4.
  Nothing is merged and no number is ever combined.

---

## about.html

Now: title, This morning's brief + three cards, What happens every morning + five steps, The look,
Still to come.

**Two things are untrue rather than untidy**, and they are copy fixes, not layout:

1. The heading says **"This morning's brief"** and its own subtitle says *"The real picks from the
   live run on Friday 30 October"*. The subtitle is honest and the heading contradicts it. It
   should read "A brief from a real run", with the date kept.
2. **"Interaction of the day: ... with sliders to play with"** has been wrong since the Lab became
   a three step story on 6 November. The sliders are under "For the nerds" now.

| Rank | about.html |
|---|---|
| 1 | What Halflife is, in one sentence |
| 1 | What happens every morning, the five steps |
| 2 | A brief from a real run, dated |
| 3 | What it is not: not clinical decision support, bounded by its sources |
| 4 | The look; Still to come |

---

## What this costs, and what it does not touch

* No claim changes. Nothing enters or leaves a group. This is rank and disclosure only.
* `docs/DESIGN.md`'s numbered list for Today is the source of truth and a test reads it. Moving the
  Lab's fields does not touch that list. If anything on Today moves, DESIGN.md changes in the same
  commit or the test fails, which is the point of it.
* The two duplicated curiosity lines become one, and the rule stays: it is on every screen, and
  most prominent on a body finding.


## The height, settled on 27 December 2026

3,610 px before, **2,659 px after**, which is 4.3 phone screens down to 3.1. The target was 2,600
and the four cuts came to within 59 px of it, so it stops here. Where it went:

| | before | after |
|---|---|---|
| The clearance silence, folded when the body side answered | 736 | 56 |
| The suggestion row, one scrolling line instead of five stacked buttons | 256 | 48 |
| The second curiosity line | 56 | 0 |
| The pair control | 77 | 76 |

**The next 800 px costs rank 1 or rank 2 and we are not paying it.** After these four the page is
2,659, and the only things left big enough to matter are the organ drawing at 475 px, which is
rank 1 because it is the claim restated as a picture, and the per drug evidence grid at 475,
which is rank 2 because it is the reason the claim holds. Halving the page means folding one of
them, which means hiding either the finding or its evidence behind a control, on a screen whose
whole argument is that a claim and its basis belong together. Measured, decided, closed. If this
comes up again the answer is the same and the reason is this paragraph.

Not measured: the page at any width above 390 px, where the suggestion row and the evidence grid
both lay out differently, and the three other answer shapes, which are shorter anyway (a pure
clearance silence is 1,177 px and a clearance finding 1,693).
