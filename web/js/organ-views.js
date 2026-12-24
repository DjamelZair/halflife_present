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
  /* All three monoamine reuptake groups get the same drawing, and that is the right answer rather
     than a shortcut. The synapse is drawn as a generic monoamine terminal and never names its
     transmitter, in the drawing or in the legend, because what the row claims is blockade of a
     carrier: the transmitter is not taken back in and stays in the gap. That shape is identical for
     serotonin, dopamine and noradrenaline, and the thing that differs between them is which drug and
     which target, which the card says in words right above the picture. A differently coloured
     synapse per transmitter would be inventing a visual distinction our rows do not make. */
  "raises-synaptic-serotonin": { organ: "synapse", finding: "reuptake" },
  "raises-synaptic-dopamine": { organ: "synapse", finding: "reuptake" },
  "raises-synaptic-noradrenaline": { organ: "synapse", finding: "reuptake" },
  "blocks-dopamine-receptors": { organ: "synapse", finding: "receptor" },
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
  return mountSynapse(host, { finding: scene.finding, ...options });
}
