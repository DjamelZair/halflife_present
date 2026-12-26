/* Which drawing a body finding gets.
 *
 * An effect group is a claim about a mechanism. A scene is a picture of that mechanism. They are not
 * the same thing and they do not live in the same file: the groups are in data/target_effects.csv with
 * a paper behind every row, and a drawing is a presentation choice with no source and no pharmacology
 * in it. Putting a scene key in that table would mix the two, in the file where the discipline matters
 * most. So the mapping is here, in the view, and a test walks the real effect table against it.
 *
 * That test is the point of this file. A group with no scene does not break: it renders a card with a
 * hole where the picture goes, which looks exactly like a card whose picture has not loaded yet. That
 * is the reachability shape again, so it fails the suite instead.
 *
 * There is no three.js in here and nothing touches the DOM until mountScene is called, so node can
 * read the map. The card modules are imported inside the function for the same reason: heart-card.js
 * pulls in the renderer, and a static import of it would make this file unreadable outside a browser.
 */

/** Effect group to [organ, that organ's finding key]. */
export const SCENES = {
  "slows-conduction": { organ: "heart", finding: "conduction" },
  "prolongs-qt": { organ: "heart", finding: "qt" },
  /* The three monoamine reuptake groups share the mechanism, so they share the drawing, and for a
     while they shared it completely. That was wrong and the diff proved it: the serotonin card and
     the noradrenaline card were byte identical across all 11,154 characters except the aria-label.
     A screen reader knew which finding it was reading and a sighted reader did not, which is an
     odd way round to fail.

     The old reasoning here said naming the transmitter would invent a distinction our rows do not
     make. Half right. The transmitter's NAME is not an invention, it is the row: the serotonin row
     claims blockade of the serotonin transporter, and serotonin is the subject of the claim. So the
     name is in the drawing. The COLOUR is an invention, a key we chose so the two cards differ at a
     glance instead of only on reading, and the legend says that about itself in words. */
  "raises-synaptic-serotonin":
    { organ: "synapse", finding: "reuptake", transmitter: "serotonin" },
  "raises-synaptic-dopamine":
    { organ: "synapse", finding: "reuptake", transmitter: "dopamine" },
  "raises-synaptic-noradrenaline":
    { organ: "synapse", finding: "reuptake", transmitter: "noradrenaline" },
  "blocks-dopamine-receptors":
    { organ: "synapse", finding: "receptor", transmitter: "dopamine" },
};

/** The resting scene for an organ, for the card that has no finding to show. */
export const BASELINE = { heart: "none", synapse: "none" };

/** Put the scene for one effect group in host. Returns the card, or null if that group has no scene. */
export async function mountScene(host, effect, options = {}) {
  const scene = SCENES[effect];
  if (!scene) return null;
  if (scene.organ === "heart") {
    const { mountHeart } = await import("./heart-card.js");
    // open, not solid. the finding is about something inside the muscle, and a card that lands on an
    // organ hiding its own subject makes the reader do a step before there is anything to see
    return mountHeart(host, { finding: scene.finding, open: true, ...options });
  }
  const { mountSynapse } = await import("./synapse-card.js");
  return mountSynapse(host, { finding: scene.finding, transmitter: scene.transmitter, ...options });
}
