/* The heart view. Two states: the solid organ you see first, and the inside you get when you tap.

   The rule that shapes all of this: only what a finding touches changes, everything else stays
   neutral. So conduction slowing lights the two nodes and nothing else, and QT prolongation lights
   the ventricular muscle and leaves the wires alone, because QT is repolarisation of the
   ventricular myocardium and has nothing to do with the conduction system. Getting that backwards
   would be the kind of mistake a pharmacist spots in a second.

   Nothing here is quantified and nothing is coloured by severity. The lit tone is one tone, the
   same in every finding, so it says "this is involved" and never "this is bad". */

import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { buildConduction, buildNodes } from "./heart-conduction.js";
import { luminance, structureTone } from "./organ-scene.js";
import { MUSCLE, VESSELS, ATRIA, VENTRICLES, FINDINGS, HEART } from "./heart-findings.js";
export { MUSCLE, VESSELS, FINDINGS, HEART };

// Mix two colours the way the eye reads them, not the way the renderer stores them.
//
// three.js keeps colours in linear sRGB and Color.lerp mixes there, which is right for light and
// wrong for a tint. Muscle #6B1F33 is almost nothing in linear (0.14, 0.017, 0.033) and the lit
// tone #8FD3FF is huge (0.29, 0.64, 1.0), so a 26% linear mix lands on #767591: a grey lavender,
// about a 46% jump in sRGB. That is why the lit ventricles kept coming out white no matter how
// far I wound the number down, and why winding it down from 0.38 to 0.26 barely moved them. Mixed
// in sRGB the same 26% gives #744E68, which is still muscle with a cool cast.
const MIX_A = { r: 0, g: 0, b: 0 }, MIX_B = { r: 0, g: 0, b: 0 };
function mixSrgb(colour, towards, amount) {
  if (amount <= 0) return colour;
  colour.getRGB(MIX_A, THREE.SRGBColorSpace);
  towards.getRGB(MIX_B, THREE.SRGBColorSpace);
  return colour.setRGB(MIX_A.r + (MIX_B.r - MIX_A.r) * amount,
                       MIX_A.g + (MIX_B.g - MIX_A.g) * amount,
                       MIX_A.b + (MIX_B.b - MIX_A.b) * amount, THREE.SRGBColorSpace);
}

const TONE = (name, el) => getComputedStyle(el).getPropertyValue(name).trim();

let shared = null;
/** Load the glTF and the landmarks once, however many scenes there are on the page. */
export async function loadHeart(base = ".") {
  if (!shared) {
    shared = Promise.all([
      new GLTFLoader().loadAsync(`${base}/assets/heart.glb`),
      fetch(`${base}/assets/heart-landmarks.json`).then((r) => r.json()),
    ]).then(([gltf, marks]) => ({ gltf, marks }));
  }
  return shared;
}

/** Wrap a mesh so it scales about its own centre, which is what a chamber contracting looks like. */
function pivot(mesh) {
  mesh.geometry.computeBoundingSphere();
  const at = mesh.geometry.boundingSphere.center.clone();
  const group = new THREE.Group();
  group.position.copy(at);
  mesh.position.sub(at);
  group.add(mesh);
  return group;
}

export function createHeartScene(canvas, { gltf, marks }, options = {}) {
  const styleHost = options.styleHost ?? document.documentElement;
  const read = (name, fallback) => TONE(name, styleHost) || fallback;

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;

  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  // a real environment, not one rim light. transmission needs something to refract and muscle
  // needs something to pick up, so the studio is doing most of the work here. kept well under 1
  // because a room at full strength washes muscle out into bubblegum
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.05).texture;
  scene.environmentIntensity = 0.5;

  const camera = new THREE.PerspectiveCamera(31, 1, 0.05, 60);
  const root = new THREE.Group();
  scene.add(root);

  const palette = {
    muscle: new THREE.Color(read("--heart-muscle", "#6B1F33")),
    inner: new THREE.Color(read("--heart-inner", "#C0495F")),
    sheen: new THREE.Color(read("--heart-sheen", "#C98A99")),
    wire: new THREE.Color(read("--heart-wire", "#E9CB92")),
    lit: new THREE.Color(read("--heart-lit", "#8FD3FF")),
    // the great vessels, a touch cooler and darker than muscle
    vessel: new THREE.Color(read("--heart-vessel", "#4A4668")),
    // where unlit muscle goes once something else on the same heart IS lit. not a severity colour:
    // it is the same tone in every finding and it only ever means "not the subject of this one"
    recede: new THREE.Color(read("--heart-recede", "#24142A")),
  };

  const muscleMaterial = (name) => new THREE.MeshPhysicalMaterial({
    color: palette.muscle,
    roughness: 0.42,
    metalness: 0,
    // a wet sheen rather than a plastic shell: the clearcoat is only strong enough to put a damp
    // highlight on the top surfaces, and the sheen underneath it is what stops muscle reading as
    // moulded plastic. turn either of them up and it goes straight to bubblegum
    clearcoat: 0.18, clearcoatRoughness: 0.5,
    specularIntensity: 0.45,
    sheen: 0.3, sheenColor: palette.sheen, sheenRoughness: 0.75,
    // the cheapest honest subsurface three.js gives us: let a little light through and absorb it
    // on the way, so thin edges warm up and thick muscle stays dense
    transmission: 0.12, thickness: 0.45,
    attenuationColor: palette.inner, attenuationDistance: 0.32,
    emissive: palette.lit, emissiveIntensity: 0,
    transparent: true, opacity: 1,
    name,
  });

  const wireMaterial = new THREE.MeshPhysicalMaterial({
    color: palette.wire, roughness: 0.28, metalness: 0.15,
    emissive: palette.wire, emissiveIntensity: 0.25,
  });

  // the structures, each one addressable by name
  const parts = new Map();
  for (const child of gltf.scene.children.slice()) {
    if (!child.isMesh) continue;
    // the asset is quantised to int16, so each node carries the scale and translation that puts the
    // positions back. bake that into the geometry once here and nothing downstream has to care:
    // pivots, bounding spheres and the landmark file all stay in plain world units.
    child.updateWorldMatrix(true, false);
    const geometry = child.geometry.clone();
    // Expand to float32 BEFORE transforming. applyMatrix4 writes each transformed vertex back into
    // the same typed array, so on an int16 attribute every coordinate gets truncated to a whole
    // number and the entire mesh collapses into a 1 unit box. It fails silently, which is worse.
    for (const key of ["position", "normal"]) {
      const attribute = geometry.getAttribute(key);
      if (!attribute || attribute.array instanceof Float32Array) continue;
      const wide = new Float32Array(attribute.count * 3);
      for (let i = 0; i < attribute.count; i++) {
        wide[i * 3] = attribute.getX(i);
        wide[i * 3 + 1] = attribute.getY(i);
        wide[i * 3 + 2] = attribute.getZ(i);
      }
      geometry.setAttribute(key, new THREE.BufferAttribute(wide, 3));
    }
    geometry.applyMatrix4(child.matrixWorld);
    geometry.normalizeNormals();
    const mesh = new THREE.Mesh(geometry, muscleMaterial(child.name));
    mesh.name = child.name;
    const holder = pivot(mesh);
    holder.name = `${child.name}-pivot`;
    // The far wall of the cavity, the same geometry drawn back facing and opaque, and it only
    // exists while the heart is open.
    //
    // Opening used to turn the whole organ translucent, both walls at once, which is an x-ray and
    // not a cutaway. An x-ray only works on a dark page. Compositing a wine mesh at 26% over near
    // black keeps its hue, because black adds nothing to any channel and the ratio that makes a
    // colour saturated survives; the same mesh at 26% over white has 74% white mixed into every
    // pixel and goes grey. Measured: the same tokens gave tissue saturation 0.42 in dark and 0.096
    // in light, and the closed heart, which is opaque and composites over nothing, was 0.61 and
    // 0.55. So the muscle was never wrong. The translucency was, and only in light.
    //
    // Splitting the two walls gives the two jobs their own knob. The back wall is opaque, so it
    // carries the body, the shading and the hue, and the drug's tissue no longer sits on the page.
    // The front wall stays the thin window you look through, so the conduction system still reads.
    const shell = new THREE.Mesh(geometry, muscleMaterial(`${child.name}-shell`));
    shell.name = `${child.name}-shell`;
    shell.position.copy(mesh.position);
    shell.material.side = THREE.BackSide;
    shell.material.transparent = false;
    shell.material.transmission = 0;
    shell.renderOrder = -1;
    holder.add(shell);
    root.add(holder);
    parts.set(child.name, { mesh, shell, holder, base: 1 });
  }
  for (const name of VESSELS) {
    const part = parts.get(name);
    // the great vessels sit a touch cooler and darker than muscle so they read as a different
    // tissue without becoming a separate colour event on the plate
    if (part) part.mesh.material.color = palette.muscle.clone().lerp(palette.vessel, 0.3);
  }

  const conduction = buildConduction(marks, wireMaterial);
  const nodes = buildNodes(marks, wireMaterial);
  root.add(conduction.group, nodes.group);
  const wires = new Map([...conduction.byId, ...nodes.byId]);

  // three lights doing three jobs, which is the medical illustration setup: a warm key high and
  // to the front that models the form, a cold rim behind the far shoulder that cuts the silhouette
  // off the background, and a weak bounce from below so the underside of the ventricles does not
  // go to black. the environment sits under all of it and does the soft wrap.
  const lights = new THREE.Group();
  const key = new THREE.DirectionalLight(0xFFF1E4, 1.9); key.position.set(3.0, 3.6, 4.0);
  const rim = new THREE.DirectionalLight(0xA8C8FF, 2.4); rim.position.set(-3.8, 1.2, -3.4);
  const bounce = new THREE.PointLight(0xB07890, 2.4, 18); bounce.position.set(-1.2, -2.8, 2.2);
  lights.add(key, rim, bounce);
  scene.add(lights);

  let state = "solid";
  let finding = FINDINGS[options.finding ?? "none"];
  let blend = 0;             // 0 solid, 1 inside
  let insideAlpha = parseFloat(read("--heart-inside-alpha", "0.28")) || 0.28;
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  // How much of the signal is allowed to come from emissive. Emissive only ever adds light, and
  // adding light is a signal on a dark page and the opposite of one on a pale page. Measured on the
  // rendered pixels of the conduction card against the baseline card, which is a clean mask because
  // nothing is lit on the baseline and restMix equals recedeMix, so the only pixels that move are
  // the ones the finding lights. In dark the lit sinus node is the bright tenth of that cue at
  // 3.69:1 against the tissue round it. In light the same emissive blew it to #F5F7FC, a white dot
  // at 1.27:1, and the only part of the cue carrying any signal at all was the halo's ink behind it
  // at 2.19:1. So this is not a number to tune up or down. On a pale page the cue has to be ink and
  // has to go darker than what surrounds it, which is the same thing the synapse found when it chose
  // multiply over screen, in a renderer that spells it differently.
  // The muscle never had this problem: mixing rose towards a deep navy goes darker by itself, and
  // the light QT card measures 6.76:1 with nothing changed, so litMix.mesh is not what was blocking
  // light mode even though it looked like the obvious suspect.
  // Read off the recede tone instead of a theme name, so a third theme gets this right without
  // anybody having to remember it: full emissive below 0.12 luminance, none above 0.30.
  let glow = 1;
  let farWall = false;  // the opaque back wall of the cavity, see setTheme

  function setTheme() {
    palette.muscle.set(read("--heart-muscle", "#6B1F33"));
    palette.inner.set(read("--heart-inner", "#C0495F"));
    palette.sheen.set(read("--heart-sheen", "#C98A99"));
    palette.wire.set(read("--heart-wire", "#E9CB92"));
    palette.lit.set(read("--heart-lit", "#8FD3FF"));
    palette.vessel.set(read("--heart-vessel", "#4A4668"));
    renderer.toneMappingExposure = parseFloat(read("--heart-exposure", "1")) || 1;
    palette.recede.set(read("--heart-recede", "#24142A"));
    // whether an emissive helps or bleaches is a question about the page, so ask the page. this
    // read --heart-recede, which happened to give the right answer while the recede tone was a
    // pale wash, and it was really two jobs on one token: the moment the recede tone had to become
    // a mid tissue colour so a receded structure stayed visible, the glow came back on in light
    // and blew the nodes out again. --page is the thing the question was always about
    const behind = read("--page", "#070D22");
    const pale = /^#[0-9a-f]{6}$/i.test(behind) ? luminance(behind) > 0.5 : false;
    glow = /^#[0-9a-f]{6}$/i.test(behind)
      ? Math.max(0, Math.min(1, (0.3 - luminance(behind)) / 0.18))
      : 1;
    // the far wall and the emissive are the same question answered from opposite sides, which is
    // why they share one probe rather than each guessing. On a dark page added light is the whole
    // signal and the x ray works, because compositing over black keeps a colour's saturation. On a
    // pale page added light bleaches and the same x ray washes the organ out, so the cue has to be
    // ink and the cavity has to have a wall behind it.
    //
    // This is not the same shape as the --heart-recede bug above. There, one value was standing in
    // for a question it was not about. Here there is one question, asked once, and two things read
    // the answer. Dark never needed the wall: it was given one on 27 December because the fix was
    // applied to both themes when the fault was only ever in one, and it cost dark its mood and
    // 0.16 of the only number that went down.
    farWall = pale;
    insideAlpha = parseFloat(read("--heart-inside-alpha", "0.28")) || 0.28;
    for (const { mesh, shell } of parts.values()) {
      if (!VESSELS.includes(mesh.name)) mesh.material.color.copy(palette.muscle);
      mesh.material.sheenColor.copy(palette.sheen);
      mesh.material.attenuationColor.copy(palette.inner);
      mesh.material.emissive.copy(palette.lit);
      if (shell) {
        // the far wall is the same tissue, so it takes the same tones, the vessel tint included
        shell.material.color.copy(mesh.material.color);
        shell.material.sheenColor.copy(palette.sheen);
        shell.material.attenuationColor.copy(palette.inner);
        shell.material.emissive.copy(palette.lit);
      }
    }
    for (const mesh of wires.values()) {
      mesh.material.color.copy(palette.wire);
      mesh.material.emissive.copy(palette.wire);
    }
  }

  function frame(width, height) {
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
  }

  function look(distance = 5.2) {
    // right anterior oblique and a little above, which is the angle an atlas plate uses because
    // it shows the apex and the interventricular groove at the same time. straight on, the heart
    // reads as a lump
    // nearly side on to the long axis, which runs from the base down to the apex. this is the
    // angle that makes the cone of the left ventricle read, and the one every atlas plate uses
    camera.position.set(0.88 * distance, 0.15 * distance, 0.45 * distance);
    camera.lookAt(0, -0.02, 0);
  }
  look();

  /** t is seconds. Returns the phase of the beat and how strongly each part is contracting. */
  function beat(t) {
    const cycle = (t % finding.period) / finding.period;
    const squeeze = (start, span) => {
      const u = (cycle - start + 1) % 1;
      if (u > span) return 0;
      return Math.sin((u / span) * Math.PI) ** 2;
    };
    return {
      cycle,
      atrial: squeeze(0.0, 0.16),
      ventricular: squeeze(finding.avGap, 0.34),
      // repolarisation trails the squeeze and is the thing QT stretches
      repolarising: squeeze(finding.avGap + 0.1, finding.repolarise),
    };
  }

  function apply(t) {
    const b = beat(t);
    const litSet = new Set(finding.lit);

    for (const [name, part] of parts) {
      const contracting = ATRIA.includes(name) ? b.atrial
        : VENTRICLES.includes(name) ? b.ventricular : 0;
      const s = 1 - contracting * (ATRIA.includes(name) ? 0.045 : 0.055);
      part.holder.scale.setScalar(still ? 1 : s);

      const material = part.mesh.material;
      const inside = blend;
      // going inside is not the same effect as the solid organ. transmission is glass: it refracts
      // the opaque scene behind it and leaves transparent things, the wires included, out of the
      // capture entirely, which is why they vanished. so the solid state keeps a little
      // transmission for subsurface warmth, and the inside state drops it and uses plain alpha
      // with depth writing off, which lets the opaque wires through underneath.
      material.transmission = 0.12 * (1 - inside);
      material.thickness = 0.45;
      material.roughness = 0.42 - inside * 0.12;
      const tone = structureTone(finding, name, inside);
      // how transparent the muscle goes inside is a theme decision, not one number. 0.28 over a
      // dark panel reads as a solid you can see through; the same 0.28 over white just vanishes.
      //
      // The lit structure stays much more solid than the rest, and that is what stopped the QT card
      // reading as a white blob. The paleness was never the tint, it was the translucency: with
      // depth writing off and both sides drawn, every layer of ventricle wall piled its alpha onto
      // the one behind until the whole mass went milky, which is the same bleaching I avoided in the
      // emissive and then walked straight into here. So the lit structure is nearly opaque muscle
      // with a cool cast, and everything else is the glass you look through to find it.
      // Every piece of muscle keeps the same translucency, lit or not. I tried making the lit
      // structure more solid so it would stand out, and it did the opposite: an opaque surface is no
      // longer darkened by the dark panel behind it, so the lit ventricles got BRIGHTER and the card
      // went pale again from the other direction. The contrast comes from pushing the unlit
      // structures down, exactly as asked, and the lit one just keeps its own tone.
      material.opacity = 1 - inside * (1 - insideAlpha);
      material.depthWrite = inside < 0.5;
      // with a far wall, front faces only, so this mesh is purely the window and insideAlpha
      // means one thing instead of two. without one, both faces as before: on a dark page the
      // x ray is the effect, not the bug
      material.side = farWall ? THREE.FrontSide : (inside > 0.5 ? THREE.DoubleSide : THREE.FrontSide);
      if (part.shell) {
        part.shell.visible = farWall && inside > 0.06;
        part.shell.material.opacity = 1;
        part.shell.material.depthWrite = true;
        part.shell.material.roughness = material.roughness;
        part.shell.material.clearcoat = 0;
        part.shell.material.sheen = material.sheen;
      }
      material.clearcoat = 0.18 * (1 - inside);
      material.sheen = 0.3 * (1 - inside * 0.6);
      part.mesh.renderOrder = 2;

      // only what the finding touches lights up, and it pulses with repolarisation so the lit
      // thing is visibly doing something rather than just being painted a different colour
      // only what the finding touches lights up. outside, it is only a hint under the muscle, just
      // enough that there is visibly something to go and look at. inside, it is the subject.
      const involved = litSet.has(name);
      const pulse = still ? 0.55 : (VENTRICLES.includes(name) ? b.repolarising : b.atrial);
      // nothing is signalled at all in the solid state. it is the realistic organ and that is its
      // whole job. a hint of lit tone out here sounded good and was wrong: emissive is only small
      // relative to a bright base, and muscle in linear space is almost pure red with nearly no
      // green or blue, so even 0.08 of a pale blue roughly triples the green channel and the whole
      // organ goes pink. the signal belongs inside, where there is something to compare it against.
      const depth = inside;
      // the signal is carried mostly by hue, not by brightness. ACES compresses anything bright
      // towards white, so a strong emissive just bleaches the structure and the colour stops
      // meaning anything. tinting the base towards the lit tone keeps it readable and calm.
      //
      // Tinting the lit thing is not enough on its own. The ventricles fill most of the silhouette,
      // so when they are the lit structure the whole organ just reads as pale and there is nothing
      // to compare against. So when anything on this heart is lit, everything that is not lit is
      // pushed down in luminance as well. The eye then has a dark field and a light subject, and the
      // lit part can be pointed at without reading the legend first. On the no finding card nothing
      // is lit, so nothing recedes and the whole heart stays at its resting tone.
      // organ-scene.js owns these numbers now, so the synapse recedes by exactly the same amount and
      // the viewer only has to learn the language once. The lit mix is the smaller of the two on
      // purpose: the ventricles fill most of the silhouette, so pushing THEM harder just turned the
      // whole organ pale and it stopped reading as a heart. The contrast comes from pushing
      // everything else down instead, which leaves the lit tone a tone rather than a blown highlight.
      material.color.copy(palette.muscle);
      if (VESSELS.includes(name)) {
        // the great vessels are never a finding, and left at full strength they sit bright at the
        // top of the frame and pull the eye off the subject
        mixSrgb(material.color, palette.vessel, 0.3);
      }
      mixSrgb(material.color, palette.lit, tone.litMix);
      mixSrgb(material.color, palette.recede, tone.recedeMix);
      material.opacity *= 1 - tone.alphaMix;
      // gentle: ACES turns a strong emissive into white, which is the thing we are avoiding
      material.emissiveIntensity = involved ? (0.03 + pulse * 0.11) * depth * glow : 0;
    }

    const anyLit = litSet.size > 0;
    for (const [id, mesh] of wires) {
      const involved = litSet.has(id);
      const travel = id === "sa-node" ? b.atrial : id === "av-node" ? b.ventricular : 0;
      const pulse = still ? 0.6 : travel;
      // the same rule as the muscle: when something on this heart is lit, the wires that are not
      // lit step back, otherwise the two gold nodes and the gold His bundle all read alike and the
      // conduction card cannot be told from the baseline one at a glance
      // the wire recede comes from organ-scene.js too, at its own slightly gentler number: a wire is
      // thin, so the same push that reads as "stepped back" on a wall of muscle makes it disappear
      const wireTone = structureTone(finding, id, 1, { wire: true });
      mesh.material.color.copy(involved ? palette.lit : palette.wire);
      mesh.material.emissive.copy(involved ? palette.lit : palette.wire);
      if (wireTone.recedeMix) {
        mixSrgb(mesh.material.color, palette.recede, wireTone.recedeMix);
        mixSrgb(mesh.material.emissive, palette.recede, wireTone.recedeMix);
      }
      mesh.material.emissiveIntensity = involved
        ? (0.5 + pulse * 0.75) * glow
        : (anyLit ? 0.12 : 0.28) * glow;
      const halo = mesh.userData.halo;
      if (halo) {
        halo.material.color.copy(palette.lit);
        // higher than it was, because normal blending does not pile onto the muscle behind it the
        // way additive did, so the same numbers came out almost invisible
        halo.material.opacity = involved ? (0.6 + pulse * 0.32) * blend : 0;
        halo.scale.setScalar(halo.userData.size * (1 + pulse * 0.18));
      }
      // the wires stay opaque so they are drawn in the normal pass, before the see through muscle.
      // depth test off against the back wall: each muscle mesh is a closed volume, so some of its
      // far faces land in front of a wire that is genuinely inside the heart, and with the shell
      // opaque that hid the whole conduction system on the first try. the wire is always inside,
      // so painting it over the shell and letting the front window blend on top is the true order
      mesh.material.transparent = false;
      mesh.material.depthTest = !farWall;
      mesh.renderOrder = 0;
      mesh.visible = blend > 0.06;
    }
    return b;
  }

  let raf = 0;
  let started = 0;
  let onBeat = null;

  function tick(now) {
    if (!started) started = now;
    const t = (now - started) / 1000;
    const target = state === "inside" ? 1 : 0;
    blend += (target - blend) * 0.09;
    const b = apply(t);
    if (onBeat) onBeat(b, t);
    renderer.render(scene, camera);
    raf = requestAnimationFrame(tick);
  }

  return {
    renderer, scene, camera, parts, wires, root,
    frame, look, setTheme,
    get state() { return state; },
    setState(next) { state = next; if (still) { blend = next === "inside" ? 1 : 0; } },
    toggle() { state = state === "inside" ? "solid" : "inside"; if (still) blend = state === "inside" ? 1 : 0; },
    setFinding(id) { finding = FINDINGS[id] ?? FINDINGS.none; },
    get finding() { return finding; },
    onBeat(fn) { onBeat = fn; },
    start() { if (!raf) raf = requestAnimationFrame(tick); },
    stop() { cancelAnimationFrame(raf); raf = 0; },
    /* Give the WebGL context back.

       Needed because of the Lab rather than because of the prototype page: there a heart is built once
       and lives as long as the page does, but in the Lab a card is thrown away and rebuilt every time
       the pair changes. A browser keeps a small number of contexts, about sixteen, and silently drops
       the oldest when a new one asks, so without this the thing that eventually goes black is not this
       card. It is whichever canvas has been alive longest, which is the molecule on Today. */
    dispose() {
      cancelAnimationFrame(raf);
      raf = 0;
      renderer.dispose();
      renderer.forceContextLoss();
    },
    renderStill(t = 0.42) { apply(t); renderer.render(scene, camera); },
    get reducedMotion() { return still; },
  };
}
