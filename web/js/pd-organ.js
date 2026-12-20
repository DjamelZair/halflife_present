/* The organ step of the pd story. Two views, because the two findings do not look alike.
   Conduction slowing is visible in the beat, so that one is a beating heart with the sinus
   and AV node marked. QT is not visible in the beat at all, so that one is a trace with the
   QT segment bracketed and stretching.

   Both are schematic and both stay quiet. We never quantify a pd effect, so there is no rate,
   no interval and no number anywhere in here, and no colour that reads as an alarm. The claim
   is only that both drugs push the same way. */

const REDUCE = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

// the story both views walk through, in seconds. same beats in both so they feel like one thing
const STAGE = { settle: 2.4, first: 3.3, second: 4.2, ramp: 5.8, hold: 9.6 };

const gauss = (t, mu, sigma) => Math.exp(-((t - mu) ** 2) / (2 * sigma * sigma));
const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
const easeInOut = (x) => (x < 0.5 ? 2 * x * x : 1 - (-2 * x + 2) ** 2 / 2);
// the slowing arrives over the ramp, not with a jump, so the eye can follow it
const ramp = (time) => easeInOut(clamp01((time - STAGE.second) / (STAGE.ramp - STAGE.second)));

function palette(el) {
  const style = getComputedStyle(el);
  const pick = (name) => style.getPropertyValue(name).trim();
  return {
    wall: pick("--organ-wall"),
    fill: pick("--organ-fill"),
    active: pick("--organ-active"),
    node: pick("--organ-node"),
    wave: pick("--organ-wave"),
    trace: pick("--organ-trace"),
    qt: pick("--organ-qt"),
    drug: [pick("--organ-drug-a"), pick("--organ-drug-b")],
    text: pick("--text-secondary"),
    font: pick("--font-body") || "sans-serif",
  };
}

/* One loop per view, and it only runs while the canvas is actually on screen, because a phone
   should not be drawing a heart that is scrolled away. */
function animator(canvas, draw, onTime) {
  const ctx = canvas.getContext("2d");
  let colours = palette(canvas);
  let frame = 0;
  let started = 0;
  let elapsed = 0;  // kept across a resize, so the phone's address bar sliding away does not
                    // throw the story back to the beginning halfway through
  let width = 0;
  let height = 0;

  function fit() {
    const dpr = Math.min(devicePixelRatio || 1, 2);  // 3x on a phone buys nothing here and costs fps
    const box = canvas.getBoundingClientRect();
    width = box.width;
    height = box.height;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function paint(time) {
    ctx.clearRect(0, 0, width, height);
    draw(ctx, { w: width, h: height, c: colours, time, still: REDUCE() });
    if (onTime) onTime(REDUCE() ? null : time);
  }

  function tick(now) {
    if (!started) started = now - elapsed * 1000;
    elapsed = ((now - started) / 1000) % STAGE.hold;
    paint(elapsed);
    frame = requestAnimationFrame(tick);
  }

  function stop() {
    if (frame) cancelAnimationFrame(frame);
    frame = 0;
  }

  function go() {
    stop();
    fit();
    if (REDUCE()) {
      paint(0);  // one still frame, and the still draws the comparison itself
      return;
    }
    started = 0;  // tick picks the story back up from where it was
    frame = requestAnimationFrame(tick);
  }

  const seen = new IntersectionObserver(([entry]) => (entry.isIntersecting ? go() : stop()), {
    threshold: 0.05,
  });
  seen.observe(canvas);

  const refit = () => {
    colours = palette(canvas);
    go();
  };
  addEventListener("resize", refit);
  // the theme toggle swaps every token, so the colours have to be read again
  const themed = new MutationObserver(refit);
  themed.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", refit);

  return {
    stop() {
      stop();
      seen.disconnect();
      themed.disconnect();
      removeEventListener("resize", refit);
    },
  };
}

/* ---------- the heart ---------- */

/* Schematic, four chambers, drawn in a 340 by 276 box and scaled to the canvas. The ventricles
   are paths rather than ellipses so they run down to a shared apex, otherwise four ovals just
   look like four ovals. */
const HEART = { box: [340, 276], sa: [90, 52], av: [173, 112] };

const ATRIA = [
  { at: [122, 74], r: [46, 31] },
  { at: [224, 72], r: [44, 29] },
];

function ventricleRight(ctx) {
  ctx.beginPath();
  ctx.moveTo(167, 118);
  ctx.lineTo(86, 118);
  ctx.bezierCurveTo(58, 156, 80, 212, 156, 240);
  ctx.bezierCurveTo(162, 206, 166, 166, 167, 118);
  ctx.closePath();
}

function ventricleLeft(ctx) {
  ctx.beginPath();
  ctx.moveTo(181, 118);
  ctx.lineTo(266, 118);
  ctx.bezierCurveTo(294, 158, 256, 218, 162, 243);
  ctx.bezierCurveTo(167, 204, 179, 162, 181, 118);
  ctx.closePath();
}

const VENTRICLES = [
  { path: ventricleRight, at: [120, 172] },
  { path: ventricleLeft, at: [216, 174] },
];

function atriumPath(ctx, spec) {
  ctx.beginPath();
  ctx.ellipse(spec.at[0], spec.at[1], spec.r[0], spec.r[1], 0, 0, Math.PI * 2);
}

// a chamber contracts about its own centre, so the squeeze is a transform and not new geometry
function withSqueeze(ctx, [cx, cy], squeeze, build) {
  ctx.save();
  ctx.translate(cx, cy);
  ctx.scale(1 - 0.05 * squeeze, 1 - 0.08 * squeeze);
  ctx.translate(-cx, -cy);
  build(ctx);
  ctx.restore();
}

function paintChamber(ctx, c, centre, squeeze, build) {
  withSqueeze(ctx, centre, squeeze, build);
  ctx.fillStyle = c.fill;
  ctx.fill();
  if (squeeze > 0) {
    ctx.save();
    ctx.globalAlpha = squeeze;
    ctx.fillStyle = c.active;
    ctx.fill();
    ctx.restore();
  }
  ctx.strokeStyle = c.wall;
  ctx.lineWidth = 2;
  ctx.stroke();
}

function heartFrame(slow) {
  // the two things the finding claims: the rate drops and the step from atrium to ventricle lags
  return { cycle: 0.82 + 0.50 * slow, avDelay: 0.09 + 0.14 * slow };
}

function drawHeartOnce(ctx, c, slow, beat, drugs, arrival) {
  const { avDelay } = heartFrame(slow);
  const atrialEnd = 0.16;
  const avEnd = atrialEnd + avDelay;
  const pulse = (from, to) => {
    const x = clamp01((beat - from) / (to - from));
    return x <= 0 || x >= 1 ? 0 : Math.sin(x * Math.PI);
  };
  const atrial = pulse(0.05, 0.30);
  const vent = pulse(avEnd + 0.02, avEnd + 0.42);
  const waveAtria = beat < atrialEnd ? beat / atrialEnd : 0;
  const waveVent = beat > avEnd && beat < avEnd + 0.14 ? (beat - avEnd) / 0.14 : 0;
  const waiting = beat > atrialEnd && beat < avEnd;

  // the bundle, so the ventricles are plainly reached through the AV node and not on their own
  ctx.beginPath();
  ctx.moveTo(HEART.av[0] - 1, HEART.av[1] + 4);
  ctx.lineTo(166, 226);
  ctx.strokeStyle = waveVent > 0 ? c.wave : c.wall;
  ctx.lineWidth = waveVent > 0 ? 3 : 2;
  ctx.stroke();

  for (const spec of ATRIA) paintChamber(ctx, c, spec.at, atrial, (x) => atriumPath(x, spec));
  for (const spec of VENTRICLES) paintChamber(ctx, c, spec.at, vent, spec.path);

  // the wavefront, clipped to whichever chambers it is actually crossing
  const sweep = (from, chambers, progress, reach) => {
    if (progress <= 0) return;
    ctx.save();
    ctx.beginPath();
    for (const spec of chambers) (spec.path ?? ((x) => atriumPath(x, spec)))(ctx);
    ctx.clip();
    ctx.beginPath();
    ctx.arc(from[0], from[1], 8 + progress * reach, 0, Math.PI * 2);
    ctx.strokeStyle = c.wave;
    ctx.lineWidth = 7;
    ctx.globalAlpha = 0.7 * (1 - progress);
    ctx.stroke();
    ctx.restore();
  };
  sweep(HEART.sa, ATRIA, waveAtria, 190);
  sweep(HEART.av, VENTRICLES, waveVent, 180);

  // the AV delay, a track that is longer when the step takes longer. it fills while the
  // ventricles wait and it never carries a number, because we do not quantify any of this
  const [tx0, tx1, ty] = [38, 196, 258];
  const span = (tx1 - tx0) * (avDelay / 0.23);
  ctx.fillStyle = c.text;
  ctx.font = `500 11px ${c.font}`;
  ctx.textAlign = "left";
  ctx.fillText("AV delay", tx0, ty - 7);
  ctx.strokeStyle = c.wall;
  ctx.lineWidth = 1.5;
  ctx.strokeRect(tx0, ty, span, 7);
  if (waiting) {
    ctx.fillStyle = c.wave;
    ctx.fillRect(tx0, ty, span * clamp01((beat - atrialEnd) / avDelay), 7);
  }

  // the two nodes, each ringed once by every drug that has arrived. both drugs ring both nodes,
  // because the claim our table carries is about the sinus and AV node together
  const nodes = [
    ["Sinus node", HEART.sa, "right", waveAtria > 0],
    ["AV node", HEART.av, "right", waiting || waveVent > 0],
  ];
  for (const [name, [nx, ny], align, firing] of nodes) {
    drugs.forEach((drug, i) => {
      const on = arrival(i);
      if (on <= 0) return;
      ctx.save();
      ctx.globalAlpha = on;
      ctx.beginPath();
      ctx.arc(nx, ny, 12 + i * 6, 0, Math.PI * 2);
      ctx.strokeStyle = c.drug[i];
      ctx.lineWidth = 2.5;
      ctx.stroke();
      ctx.restore();
    });
    ctx.beginPath();
    ctx.arc(nx, ny, firing ? 6.5 : 4.5, 0, Math.PI * 2);
    ctx.fillStyle = c.node;
    ctx.fill();
    ctx.fillStyle = c.text;
    ctx.font = `500 11px ${c.font}`;
    ctx.textAlign = align;
    ctx.fillText(name, nx - 25, name === "AV node" ? ny + 4 : ny - 12);
  }
}

function drawHeart(ctx, { w, h, c, time, still, drugs }) {
  const [bw, bh] = HEART.box;

  if (still) {
    // reduced motion gets both ends of the story, stacked, because one frozen heart cannot
    // show a rate at all. the AV delay track is the part that differs
    const rowH = h / 2;
    [0, 1].forEach((row) => {
      const s = Math.min(w / bw, (rowH - 20) / bh);
      ctx.save();
      ctx.translate((w - bw * s) / 2, row * rowH + 18);
      ctx.scale(s, s);
      const { avDelay } = heartFrame(row);
      drawHeartOnce(ctx, c, row, 0.16 + avDelay * 0.55, drugs, () => (row ? 1 : 0));
      ctx.restore();
      ctx.fillStyle = c.text;
      ctx.font = `600 11px ${c.font}`;
      ctx.textAlign = "left";
      ctx.fillText(row === 0 ? "Before" : "With both effects", 6, row * rowH + 14);
    });
    return;
  }

  const slow = ramp(time);
  const { cycle } = heartFrame(slow);
  const s = Math.min(w / bw, h / bh);
  ctx.save();
  ctx.translate((w - bw * s) / 2, (h - bh * s) / 2);
  ctx.scale(s, s);
  drawHeartOnce(ctx, c, slow, (time / cycle) % 1, drugs, (i) =>
    clamp01((time - (i === 0 ? STAGE.first : STAGE.second)) / 0.5));
  ctx.restore();
}

/* ---------- the ecg ---------- */

// one schematic beat. the T wave is the part that moves, because that is what stretches the QT
function beatShape(stretch) {
  const tPeak = 0.40 + 0.17 * stretch;
  const tWide = 0.055 + 0.016 * stretch;
  const at = (t) =>
    gauss(t, 0.14, 0.030) * 0.20 -
    gauss(t, 0.236, 0.009) * 0.10 +
    gauss(t, 0.256, 0.011) * 1.0 -
    gauss(t, 0.280, 0.011) * 0.22 +
    gauss(t, tPeak, tWide) * 0.30;
  return { at, qStart: 0.224, qtEnd: tPeak + 2.1 * tWide };
}

function drawTrace(ctx, c, x0, y0, w, h, stretch, label) {
  const { at, qStart, qtEnd } = beatShape(stretch);
  const beats = 2.4;
  const bw = w / beats;
  const base = y0 + h * 0.54;

  ctx.beginPath();
  for (let px = 0; px <= w; px += 1) {
    const y = base - at(((px / bw) % 1)) * h * 0.46;
    if (px === 0) ctx.moveTo(x0, y);
    else ctx.lineTo(x0 + px, y);
  }
  ctx.strokeStyle = c.trace;
  ctx.lineWidth = 2;
  ctx.lineJoin = "round";
  ctx.stroke();

  // the bracket under the first beat, the only thing on this view that changes
  const bx0 = x0 + qStart * bw;
  const bx1 = x0 + qtEnd * bw;
  const by = y0 + h * 0.84;
  // faint drops from the trace to the bracket, so it is obvious which bit of the beat is marked
  ctx.save();
  ctx.setLineDash([3, 4]);
  ctx.globalAlpha = 0.5;
  ctx.strokeStyle = c.qt;
  ctx.lineWidth = 1;
  for (const bx of [bx0, bx1]) {
    ctx.beginPath();
    ctx.moveTo(bx, base - at((bx - x0) / bw) * h * 0.46);
    ctx.lineTo(bx, by - 6);
    ctx.stroke();
  }
  ctx.restore();
  ctx.strokeStyle = c.qt;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(bx0, by - 6);
  ctx.lineTo(bx0, by);
  ctx.lineTo(bx1, by);
  ctx.lineTo(bx1, by - 6);
  ctx.stroke();
  ctx.fillStyle = c.qt;
  ctx.font = `600 11px ${c.font}`;
  ctx.textAlign = "center";
  ctx.fillText(label ?? "QT", (bx0 + bx1) / 2, by + 14);
  return [(bx0 + bx1) / 2, by + 14];
}

function drawEcg(ctx, { w, h, c, time, still, drugs }) {
  const pad = 14;
  if (still) {
    // two traces, because a single frozen one cannot show a stretch
    const rowH = (h - 16) / 2;
    [0, 1].forEach((row) => {
      drawTrace(ctx, c, pad, 8 + row * rowH, w - pad * 2, rowH - 10, row, "QT");
      ctx.fillStyle = c.text;
      ctx.font = `600 11px ${c.font}`;
      ctx.textAlign = "left";
      ctx.fillText(row === 0 ? "Before" : "With both effects", pad, 18 + row * rowH);
    });
    return;
  }

  const stretch = ramp(time);
  const [lx, ly] = drawTrace(ctx, c, pad, 4, w - pad * 2, h - 18, stretch);

  // a dot running along the trace, so the view has life without pretending the rate changed
  const { at } = beatShape(stretch);
  const span = w - pad * 2;
  const bw = span / 2.4;
  const px = ((time / 2.6) % 1) * span;
  const y = 4 + (h - 18) * 0.62 - at((px / bw) % 1) * (h - 18) * 0.46;
  ctx.beginPath();
  ctx.arc(pad + px, y, 3.5, 0, Math.PI * 2);
  ctx.fillStyle = c.trace;
  ctx.fill();

  // which drug has arrived, marked on the bracket in that drug's colour
  drugs.forEach((drug, i) => {
    const on = clamp01((time - (i === 0 ? STAGE.first : STAGE.second)) / 0.5);
    if (!on) return;
    ctx.save();
    ctx.globalAlpha = on;
    ctx.beginPath();
    ctx.arc(lx + 20 + i * 13, ly - 4, 4.5, 0, Math.PI * 2);
    ctx.fillStyle = c.drug[i];
    ctx.fill();
    ctx.restore();
  });
}

/* ---------- what the page calls ---------- */

export function mountOrgan(canvas, kind, drugs, onTime) {
  const draw = kind === "prolongs-qt" ? drawEcg : drawHeart;
  return animator(canvas, (ctx, state) => draw(ctx, { ...state, drugs }), onTime);
}

export { STAGE };
