/* The conduction system, drawn.

   No imaging atlas and no simulation mesh contains this. The sinus node is a centimetre or two of
   tissue that looks like the atrial muscle around it on any scan, so every conduction system you
   have ever seen in a textbook was drawn by a person onto real anatomy. Ours is too, and the app
   says so on screen rather than letting it pass for measurement.

   What is not guesswork is where it goes. The anchors come out of the mesh itself, from
   heart-landmarks.json: the sinus node sits high on the right atrium near the cava, the AV node in
   the triangle of Koch just above the septal edge of the tricuspid annulus, and the His bundle
   runs through the fibrous body between the tricuspid and the aortic annulus before it splits on
   the septum. So the path is fitted to this heart, not floated over it.

   Every piece is its own object with its own id, because a finding may only light what it touches.
   Lighting the whole tree at once would say something we do not mean. */

import * as THREE from "three";

const vec = (a) => new THREE.Vector3(a[0], a[1], a[2]);
const mix = (a, b, t) => a.clone().lerp(b, t);

/** Work out the path from the landmarks this heart actually has. */
export function conductionPath(marks) {
  const tricuspid = vec(marks["valve-tricuspid"]);
  const aortic = vec(marks["valve-aortic"]);
  const mitral = vec(marks["valve-mitral"]);
  const raTop = vec(marks["superior-right-atrium"]);
  const raMid = vec(marks["centroid-right-atrium"]);
  const lvApex = vec(marks["apex-left-ventricle"]);
  const rvApex = vec(marks["apex-right-ventricle"]);
  const lvMid = vec(marks["centroid-left-ventricle"]);
  const rvMid = vec(marks["centroid-right-ventricle"]);

  // the sinus node, high on the right atrium where the superior cava joins it, a little in front
  const sa = mix(raTop, raMid, 0.28).add(new THREE.Vector3(0, 0.02, 0.06));

  // the AV node, in the triangle of Koch: just above the tricuspid annulus and pushed towards the
  // septum, which is the direction of the mitral side
  const av = mix(tricuspid, mitral, 0.42).add(new THREE.Vector3(0, 0.1, -0.02));

  // the fibrous body between tricuspid and aortic annulus, where the His bundle penetrates
  const penetrating = mix(av, aortic, 0.45);

  // the septum is the wall between the two ventricles, so the crest sits between their centres
  const septumTop = mix(lvMid, rvMid, 0.5).setY(av.y - 0.18);
  const septumMid = mix(mix(lvMid, rvMid, 0.5), mix(lvApex, rvApex, 0.5), 0.45);
  const split = mix(penetrating, septumMid, 0.45);

  return { sa, av, penetrating, septumTop, septumMid, split, lvApex, rvApex, lvMid, rvMid, raMid, raTop };
}

/** Each run of the tree, named, so the front end can address one without touching the others. */
export function conductionParts(marks) {
  const p = conductionPath(marks);
  const toward = (from, to, t) => mix(from, to, t);

  return [
    {
      id: "internodal",
      label: "Internodal tracts",
      radius: 0.011,
      points: [p.sa, toward(p.sa, p.av, 0.35).add(new THREE.Vector3(0.02, -0.03, 0.03)),
               toward(p.sa, p.av, 0.72).add(new THREE.Vector3(0.01, -0.02, 0.01)), p.av],
    },
    {
      id: "his",
      label: "Bundle of His",
      radius: 0.016,
      points: [p.av, p.penetrating, toward(p.penetrating, p.septumTop, 0.6), p.septumTop, p.split],
    },
    {
      id: "bundle-left",
      label: "Left bundle branch",
      radius: 0.013,
      points: [p.split,
               mix(p.split, p.lvApex, 0.35).add(new THREE.Vector3(0.05, 0.01, -0.03)),
               mix(p.split, p.lvApex, 0.72).add(new THREE.Vector3(0.06, 0, -0.02)),
               mix(p.lvApex, p.lvMid, 0.18)],
    },
    {
      id: "bundle-right",
      label: "Right bundle branch",
      radius: 0.011,
      points: [p.split,
               mix(p.split, p.rvApex, 0.38).add(new THREE.Vector3(-0.04, 0.01, 0.05)),
               mix(p.split, p.rvApex, 0.74).add(new THREE.Vector3(-0.02, 0, 0.04)),
               mix(p.rvApex, p.rvMid, 0.2)],
    },
  ];
}

/** The Purkinje fans, short runs spreading off the end of each bundle branch over the endocardium. */
export function purkinjeParts(marks) {
  const p = conductionPath(marks);
  const fans = [];
  const spread = [
    ["left", mix(p.lvApex, p.lvMid, 0.18), p.lvApex, p.lvMid,
      [[0.07, 0.05, -0.08], [-0.02, 0.09, 0.07], [0.09, 0.12, 0.03], [0.01, 0.04, -0.1]]],
    ["right", mix(p.rvApex, p.rvMid, 0.2), p.rvApex, p.rvMid,
      [[-0.08, 0.06, 0.05], [0.03, 0.1, 0.07], [-0.05, 0.13, -0.02]]],
  ];
  for (const [side, root, apex, mid, offsets] of spread) {
    offsets.forEach((off, i) => {
      const tip = root.clone().add(new THREE.Vector3(...off));
      const bend = mix(root, tip, 0.55).add(new THREE.Vector3(0, -0.015, 0));
      fans.push({ id: `purkinje-${side}-${i}`, label: "Purkinje fibres", radius: 0.0055,
                  points: [root, bend, tip], purkinje: true });
    });
  }
  return fans;
}

/** Build the tubes. Returns a group plus a map from id to mesh, so one run can change alone. */
/* The wire is drawn once, at mount, so it cannot be made thicker per theme without rebuilding the
   geometry. It is thicker in both instead, and the reason is the light theme: inside the heart the
   muscle is drawn double sided with depth writing off, so the wire sits under three or four stacked
   layers of it. On a dark page the emissive pushes light back through that; on a pale page there is
   no emissive, so the only thing that survives is how many pixels the line covers.

   Three levers, all measured. Darkening --heart-wire: nothing, 1.34:1 either way, because most of
   what is on screen there is muscle and not wire. Thinning the veil from 0.26 to 0.17: it works and
   it dissolves the muscle, which is the anatomy. Drawing the wire over the muscle (depthTest off,
   into the transparent pass): worse, the lit nodes lose their halo and the internodal tract goes.
   Thickness is what is left, and it cannot be done per theme because the tubes are built once at
   mount, so both themes get it. Dark loses nothing and reads as one continuous system. */
const WIRE_SCALE = 1.5;

export function buildConduction(marks, material) {
  const group = new THREE.Group();
  const byId = new Map();
  const all = [...conductionParts(marks), ...purkinjeParts(marks)];
  for (const part of all) {
    const curve = new THREE.CatmullRomCurve3(part.points, false, "catmullrom", 0.4);
    const geometry = new THREE.TubeGeometry(
      curve, part.purkinje ? 14 : 48, part.radius * WIRE_SCALE, 10, false);
    const mesh = new THREE.Mesh(geometry, material.clone());
    mesh.name = part.id;
    mesh.userData.label = part.label;
    mesh.userData.curve = curve;
    group.add(mesh);
    byId.set(part.id, mesh);
  }
  return { group, byId, path: conductionPath(marks) };
}

/** A soft radial falloff, drawn once and shared. White, so the sprite's own colour tints it. */
let halo_texture = null;
function haloTexture() {
  if (halo_texture) return halo_texture;
  const size = 128;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext("2d");
  const gradient = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  gradient.addColorStop(0, "rgba(255,255,255,0.95)");
  gradient.addColorStop(0.18, "rgba(255,255,255,0.62)");
  gradient.addColorStop(0.5, "rgba(255,255,255,0.2)");
  gradient.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, size, size);
  halo_texture = new THREE.CanvasTexture(canvas);
  halo_texture.colorSpace = THREE.SRGBColorSpace;
  return halo_texture;
}

/** The two nodes as small beads. They are the only conduction pieces a finding ever lights. */
export function buildNodes(marks, material) {
  const p = conductionPath(marks);
  const group = new THREE.Group();
  const byId = new Map();
  for (const [id, label, at, r] of [["sa-node", "Sinoatrial node", p.sa, 0.062],
                                     ["av-node", "Atrioventricular node", p.av, 0.054]]) {
    const mesh = new THREE.Mesh(new THREE.SphereGeometry(r, 28, 20), material.clone());
    mesh.position.copy(at);
    mesh.name = id;
    mesh.userData.label = label;
    // a soft halo, the way an illustrator marks a structure too small to carry a colour on its
    // own. it only appears when a finding touches this node, so it never decorates anything.
    //
    // Two things it is deliberately not. Not additive: additive adds the halo to whatever is behind
    // it, and what is behind it is red muscle, so a cool blue halo came out pink and stopped
    // reading as the lit tone at all. And not a sphere: a flat sided sphere with one opacity reads
    // as an opaque disc stuck on the front of the organ. A sprite carrying a radial falloff is soft
    // at the edge, always faces the camera, and looks like a marked structure rather than a sticker.
    const halo = new THREE.Sprite(new THREE.SpriteMaterial({
      map: haloTexture(), transparent: true, opacity: 0, depthWrite: false,
      blending: THREE.NormalBlending,
    }));
    halo.name = `${id}-halo`;
    halo.userData.size = r * 11.0;
    halo.scale.setScalar(r * 11.0);
    mesh.add(halo);
    mesh.userData.halo = halo;
    group.add(mesh);
    byId.set(id, mesh);
  }
  return { group, byId };
}
