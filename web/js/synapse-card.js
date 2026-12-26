/* One synapse, mounted as a card. The drawing is synapse-scene.js, this is the part that puts it on a
   page: the svg, the labels in HTML over it, the frame loop and the theme.

   The labels are HTML rather than text in the viewBox because text scaled by a viewBox is text at
   whatever size the card happens to be, and that came out at 8.6 px on a phone. They are positioned by
   the same viewBox numbers the drawing uses, so a label still points at its own part.

   The palette is read once and again on a theme change, not once per frame. The prototype page read
   every custom property out of getComputedStyle on every frame for every card, which is a style
   recalculation per card per frame, and the Lab can have two of these going at once on a phone. */

import { buildSynapse, paintSynapse, paintLeaders, labelInk, LABELS, LABEL_BOX, STILL_AT,
  FINDINGS } from "./synapse-scene.js";
import { el, keepCard, legendList, paintEveryFrame, still } from "./organ-card.js";

export { FINDINGS as SYNAPSE_FINDINGS };

/** The three we hold a row for. A transmitter we have no colour for falls back to the generic tone
 *  rather than picking one, because an unannounced colour is exactly the invention we are avoiding. */
const KEYED = new Set(["serotonin", "dopamine", "noradrenaline"]);

function palette(transmitter) {
  const read = getComputedStyle(document.documentElement);
  const of = (name) => read.getPropertyValue(name).trim();
  return {
    cell: of("--syn-cell"),
    lit: of("--syn-lit"),
    recede: of("--syn-recede"),
    transmitter: of(KEYED.has(transmitter) ? `--syn-${transmitter}` : "--syn-transmitter"),
    edge: of("--panel"),
    // for the structures that are drawn and never lit. never the lit tone: that is the one colour on
    // the card that means something, and an outline in it would say the vesicles were the subject
    ink: of("--muted"),
  };
}

/** Put a synapse in host and return the card. `says` goes to screen readers, which cannot see a drawing. */
export function mountSynapse(host, { finding: key, transmitter = "", says = "" }) {
  const finding = FINDINGS[key] ?? FINDINGS.none;
  const keyed = KEYED.has(transmitter);
  const frozen = still();

  // one box the card owns, so stop() takes the whole thing off the page and not just the drawing
  const box = el("div", "organ-card");
  box.dataset.organ = "synapse";
  const stage = el("div", "organ-stage");
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "organ-svg");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", says || "A synapse, drawn rather than imaged.");
  const layer = el("div", "organ-labels");
  stage.append(svg, layer);
  box.append(stage);
  box.append(el("p", "organ-drawn", `Drawn, not imaged. ${frozen ? "One frame, because you asked for less motion."
    : "It loops."} Shape only, never an amount.`));
  host.append(box);

  const parts = buildSynapse(svg);
  const marks = LABELS.map((label) => {
    const span = el("span", null, label.text);
    span.style.left = `${(label.x / LABEL_BOX.w) * 100}%`;
    span.style.top = `${(label.y / LABEL_BOX.h) * 100}%`;
    span.style.transform = label.anchor === "middle" ? "translate(-50%, -50%)"
      : label.anchor === "end" ? "translate(-100%, -50%)" : "translateY(-50%)";
    layer.append(span);
    return { span, over: label.over };
  });

  /* The transmitter's name, in the picture. This is the fix for the two cards that were byte
     identical bar their aria-label: the name is a fact out of the row, so it is drawn, and it is
     drawn in the cleft because that is where the molecules it names are. The swatch beside it ties
     the word to the dots; what the swatch MEANS is in the legend, not implied here. */
  if (transmitter) {
    const name = el("span", "organ-label-transmitter");
    if (keyed) name.append(el("span", "organ-swatch"));
    name.append(document.createTextNode(transmitter));
    name.style.left = `${(418 / LABEL_BOX.w) * 100}%`;
    name.style.top = `${(150 / LABEL_BOX.h) * 100}%`;
    name.style.transform = "translate(-100%, -50%)";
    layer.append(name);
    marks.push({ span: name, over: "cleft", swatch: keyed });
  }

  let colours = palette(transmitter);
  const paint = (seconds) => {
    paintSynapse(parts, finding, colours, seconds);
    paintLeaders(parts, finding, colours);
    for (const mark of marks) {
      mark.span.style.color = labelInk(finding, mark.over, colours);
      // the swatch is the transmitter's own colour, the word stays in the label ink that is
      // measured against whatever is behind it
      if (mark.swatch) mark.span.firstChild.style.background = colours.transmitter;
    }
  };

  // the still frame's moment is chosen in synapse-scene.js so the crowded cleft and the quiet one are
  // least alike, because a still that happens to catch an empty gap says nothing about the finding
  paint(frozen ? STILL_AT : 0);
  const halt = frozen ? () => {} : paintEveryFrame(paint);

  return keepCard({
    organ: "synapse",
    finding,
    el: box,
    legend: () => {
      const dl = legendList(finding, "synapse");
      if (keyed) {
        const dt = el("dt");
        const swatch = el("span", "organ-swatch legend-swatch");
        swatch.style.background = colours.transmitter;
        dt.append(swatch, document.createTextNode(`${transmitter}, our colour for it`));
        dl.append(dt, el("dd", null, "A key we chose so two findings with the same mechanism do not "
          + "draw the same picture. The three transmitters do not look like anything, and this "
          + "colour is not a property of the molecule."));
      }
      return dl;
    },
    setTheme() {
      colours = palette(transmitter);
      if (frozen) paint(STILL_AT);
    },
    stop() {
      halt();
      box.remove();
    },
  });
}
