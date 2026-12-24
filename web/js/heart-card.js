/* One heart, mounted as a card: the mesh, the schematic ECG under it, and the tap that opens it.

   The ECG used to live inline in heart.html. It is the part of this view with real geometry in it, so a
   second copy in the Lab would have been a second set of intervals to keep honest, and the two would
   have drifted the first time either was touched. */

import { loadHeart, createHeartScene, FINDINGS } from "./heart-scene.js";
import { el, keepCard, legendList } from "./organ-card.js";

export { FINDINGS as HEART_FINDINGS, loadHeart };

const RESTING = { period: 0.92, pr: 0.16, qt: 0.30 };
const WINDOW = 2.75;                         // seconds across the canvas, never labelled

/* The schematic ECG.

   This is drawn on a TIME axis, across a fixed window, with the P, QRS and T at absolute offsets
   inside each beat. That matters. The first version normalised one cycle to the full width and put
   the T wave at a fraction of the cycle, which makes a slower rate impossible to draw at all (the
   cycle is always the full width) and makes the QT band the same proportion whatever the finding is,
   so the QT card and the baseline card came out identical. On a time axis all three effects fall
   out of the geometry: a slower rate spaces the beats further apart, a longer PR moves the P wave
   away from the QRS, and a longer QT moves the T wave away from it.

   The resting trace is drawn as a ghost behind the finding's trace, because a stretched interval is
   only visible against the thing it was stretched from.

   There is deliberately no time axis drawn, no grid, and no interval in milliseconds. We do not
   measure any of this. The claim is only that the interval is longer, so a number would be invented. */
function shape(finding) {
  // the two intervals the findings act on, in seconds. illustrative shape, not a measurement.
  return {
    period: finding.period,
    pr: finding.id === "conduction" ? 0.27 : RESTING.pr,
    qt: RESTING.qt + (finding.repolarise - 0.30) * 0.64,
  };
}

/** height of the trace at time t seconds, for a beat shape s. */
function traceAt(t, s) {
  const inBeat = t % s.period;
  const bump = (c, w, h) => h * Math.exp(-(((inBeat - c) / w) ** 2));
  const qrs = 0.09 + s.pr;                   // the P wave sits one PR interval before the spike
  return bump(0.09, 0.028, 0.17)             // P
    + bump(qrs - 0.014, 0.007, -0.1)         // Q
    + bump(qrs, 0.009, 1.0)                  // R
    + bump(qrs + 0.018, 0.010, -0.22)        // S
    + bump(qrs + s.qt - 0.07, 0.048, 0.3);   // T, sitting one QT after the QRS
}

function attachEcg(canvas, scene, finding, root) {
  const ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height;
  const read = (n, f) => getComputedStyle(root).getPropertyValue(n).trim() || f;
  const s = shape(finding);

  function path(shapeOf, mid, amp) {
    ctx.beginPath();
    for (let i = 0; i <= 900; i++) {
      const x = i / 900;
      const y = mid - traceAt(x * WINDOW, shapeOf) * amp;
      i ? ctx.lineTo(x * W, y) : ctx.moveTo(x * W, y);
    }
  }

  /* The marked interval, as a caliper over the trace rather than a tinted block behind it.

     It was a translucent fill across the full height of the tray, which is the highlighter gesture: it
     says "look here" and nothing else, and because it sat under the trace it also washed the trace
     itself. What this card is actually claiming is that one interval is longer, and a span has two
     ends. A rule with a tick down at each end says where it starts and where it stops, which is the
     claim, and it leaves the trace alone. */
  function caliper(ctx2, x0, x1, label, colour, ghost) {
    const y = 16, drop = 9;
    ctx2.strokeStyle = colour;
    ctx2.lineWidth = 2;
    ctx2.lineCap = "round";
    ctx2.beginPath();
    ctx2.moveTo(x0, y); ctx2.lineTo(x1, y);
    ctx2.moveTo(x0, y); ctx2.lineTo(x0, y + drop);
    ctx2.moveTo(x1, y); ctx2.lineTo(x1, y + drop);
    ctx2.stroke();
    ctx2.fillStyle = ghost;
    ctx2.font = "500 11px Inter, sans-serif";
    ctx2.textAlign = "center";
    ctx2.fillText(label, (x0 + x1) / 2, y - 5);
    ctx2.textAlign = "left";
  }

  function draw(phase) {
    const line = read("--text", "#E8EFFF");
    const ghost = read("--faint", "#64759B");
    const lit = read("--heart-lit", "#8FD3FF");
    ctx.clearRect(0, 0, W, H);
    const mid = H * 0.66, amp = H * 0.38;

    // only the structure this finding is actually about gets a caliper: the no finding card gets none
    // at all, because nothing is lit and so nothing should be annotated. On the second beat, so it is
    // clear of the left edge where both traces still start together.
    let band = null;
    if (finding.trace !== "plain") {
      const beat = s.period;                 // the second beat starts here
      const qrs = beat + 0.09 + s.pr;
      band = finding.trace === "pr"
        ? [beat + 0.09 - 0.03, qrs - 0.014]                      // P onset to QRS onset
        : [qrs - 0.016, qrs + s.qt - 0.07 + 0.105];              // QRS onset to the end of the T
    }

    // The resting trace behind, so the stretch has something to be measured against by eye.
    //
    // It fades out across the window, and that is the whole point rather than decoration. Both
    // traces start together at the left edge, so at the first beat you are comparing like with
    // like: same start, and you can see the P sitting further from the spike, or the T sitting
    // further from it. Further right the resting trace has drifted out of phase, because it runs at
    // the resting rate and the finding's does not, and a comparison between two beats that no
    // longer line up is not a comparison at all. Drawing it at the finding's rate instead would fix
    // the drift by lying about the rate, so it fades instead: solid where the comparison is valid,
    // gone by the time it stops being valid.
    if (band) {
      ctx.strokeStyle = ghost; ctx.lineWidth = 1.5; ctx.lineJoin = "round";
      ctx.setLineDash([3, 3]);
      const steps = 90;
      for (let i = 0; i < steps; i++) {
        const t0 = i / steps, t1 = (i + 1) / steps;
        ctx.globalAlpha = 0.5 * Math.max(0, 1 - (t0 / 0.72) ** 1.6);
        if (ctx.globalAlpha <= 0.01) break;
        ctx.beginPath();
        for (let j = 0; j <= 12; j++) {
          const x = t0 + (t1 - t0) * (j / 12);
          const y = mid - traceAt(x * WINDOW, RESTING) * amp;
          j ? ctx.lineTo(x * W, y) : ctx.moveTo(x * W, y);
        }
        ctx.stroke();
      }
      ctx.setLineDash([]);
      ctx.globalAlpha = 1;
    }

    ctx.strokeStyle = line; ctx.lineWidth = 2.2; ctx.lineJoin = "round";
    path(s, mid, amp);
    ctx.stroke();

    if (band) {
      caliper(ctx, (band[0] / WINDOW) * W, (band[1] / WINDOW) * W,
              finding.trace === "pr" ? "PR" : "QT", lit, ghost);
    }

    if (!scene.reducedMotion) {
      const t = phase * s.period;
      ctx.fillStyle = lit;
      const y = mid - traceAt(t, s) * amp;
      ctx.beginPath(); ctx.arc((t / WINDOW) * W, y, 4, 0, Math.PI * 2); ctx.fill();
    }
  }

  draw(0.3);
  scene.onBeat((b) => draw(b.cycle));
  return draw;
}

/** Put a heart in host and return the card.
 *
 *  `open` decides which state it lands on. The prototype page lands on the exterior, because the point
 *  of that page is that you tap into it. Inside the Lab it lands open: the finding is about a structure
 *  that is inside the muscle, and a card that opens on an organ hiding its own subject makes the reader
 *  do a step before there is anything to see. The exterior stays one tap away. */
export async function mountHeart(host, { finding: key, open = false, says = "", base = "." }) {
  const finding = FINDINGS[key] ?? FINDINGS.none;
  const root = document.documentElement;
  const asset = await loadHeart(base);

  const box = el("div", "organ-card");
  box.dataset.organ = "heart";
  const stage = el("div", "organ-stage");
  const canvas = el("canvas", "organ-canvas");
  canvas.width = 760;
  canvas.height = 760;
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", says || "A heart, with its conduction system drawn rather than imaged.");
  const hint = el("button", "organ-hint", open ? "Tap to close" : "Tap to look inside");
  hint.type = "button";
  stage.append(canvas, hint);
  box.append(stage);

  const tray = el("div", "organ-tray");
  const ecg = el("canvas", "organ-trace");
  ecg.width = 760;
  ecg.height = 200;
  ecg.setAttribute("aria-hidden", "true");
  tray.append(ecg, el("p", "organ-tracenote", `${finding.ecg} Schematic, not a real ECG.`));
  box.append(tray);
  host.append(box);

  const scene = createHeartScene(canvas, asset, { finding: key, styleHost: root });
  scene.frame(760, 760);
  scene.setTheme();
  if (open) scene.setState("inside");
  const redrawEcg = attachEcg(ecg, scene, finding, root);
  scene.start();

  // the whole stage is the target, and the hint is a real button inside it so a keyboard gets there too
  const flip = () => {
    scene.toggle();
    hint.textContent = scene.state === "inside" ? "Tap to close" : "Tap to look inside";
  };
  stage.addEventListener("click", flip);
  hint.addEventListener("click", (e) => { e.stopPropagation(); flip(); });

  return keepCard({
    organ: "heart",
    finding,
    el: box,
    scene,
    legend: () => legendList(finding, "heart"),
    setTheme() {
      scene.setTheme();
      redrawEcg(0.3);
    },
    stop() {
      scene.stop();
      scene.dispose?.();
      box.remove();
    },
  });
}
