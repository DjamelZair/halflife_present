/* Mounting an organ scene as a card, for the prototype pages and for the Lab.

   Each prototype page built its own card inline, which was fine while those pages were the only thing
   that showed an organ. The Lab now shows one inside every body finding, and a second copy of the ECG
   geometry or the label placement would be a second thing to keep true. So the card is a module and the
   pages import it, which also means what the Lab draws cannot drift from what the prototypes show.

   What lives here is the plumbing, not the drawing. The drawing stays in heart-scene.js and
   synapse-scene.js, and the two are deliberately unalike: one is a mesh from a CT scan and the other is
   authored line by line. organ-scene.js holds the part that really is shared, the tone rules, and it
   has no DOM in it on purpose so node can run it. This file is the opposite half: DOM only, no
   pharmacology, no geometry.

   Three things it owns, each because having two of them went wrong or would:
   * The legend rows. The heart page tested "is this lit" with its own regex over the caption text and
     the synapse page used legendFor from the contract. Both happened to agree, which is the worst
     case: two implementations of one rule, agreeing by luck.
   * One animation frame for every card on the page instead of one per card. The Lab can show two
     organs at once and Today already has the molecule turning.
   * One place a theme change reaches every mounted card, because a card that misses it is a card
     painted for the other theme. */

import { legendFor } from "./organ-scene.js";

export const el = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
};

export const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** The legend, as rows, from the one rule in organ-scene.js about what counts as lit.
 *
 *  It carries its own data-organ because it does not live inside the card: both prototype pages put
 *  it in the words below the drawing and the Lab puts it under the scene plate, so it is a sibling of
 *  the card rather than a child. Without the attribute the lit tone resolves to nothing and the one
 *  filled dot on the card, the one that says which row is the subject, is drawn in no colour at all. */
export function legendList(finding, organ) {
  const dl = el("dl", "organ-legend");
  if (organ) dl.dataset.organ = organ;
  for (const { name, says, lit } of legendFor(finding)) {
    const dt = el("dt");
    dt.append(el("span", `organ-dot ${lit ? "on" : "off"}`));
    dt.append(document.createTextNode(name));
    dl.append(dt, el("dd", null, says));
  }
  return dl;
}

/* Every card that is on the page now. A theme change has to reach all of them, and a card that is
   taken off the page has to leave, or the Lab leaks a scene on every pair the pharmacist types. */
const mounted = new Set();

export function keepCard(card) {
  mounted.add(card);
  return card;
}

/** Repaint every mounted card for the theme the page is in now. Called by the app's theme toggle. */
export function repaintOrgans() {
  for (const card of mounted) card.setTheme();
}

/** Take every card off the page and stop it. The Lab calls this before it draws a new pair. */
export function clearOrgans() {
  for (const card of mounted) card.stop();
  mounted.clear();
}

/* One frame for all of them. Each painter is called with the seconds since it joined, so a card that
   mounts late starts its own cycle at zero rather than halfway through somebody else's. */
const painters = new Map();
let frame = 0;

function tick(now) {
  frame = 0;
  for (const [paint, start] of painters) paint((now - start) / 1000);
  if (painters.size) frame = requestAnimationFrame(tick);
}

/** Paint this on every frame until the returned stop is called. */
export function paintEveryFrame(paint) {
  painters.set(paint, performance.now());
  if (!frame) frame = requestAnimationFrame(tick);
  return () => {
    painters.delete(paint);
    if (!painters.size && frame) {
      cancelAnimationFrame(frame);
      frame = 0;
    }
  };
}
