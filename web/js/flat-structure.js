// The flat depiction, for a molecule we are not allowed to build in three dimensions.
//
// Nothing here places an atom. Every position is PubChem's own 2D layout, drawn as it was given,
// which is the whole point: when the source's bond list leaves a molecule in separate pieces,
// there is no measured structure that says where the pieces sit against each other, and anything
// we computed would be a shape of our own. A drawing is a claim exactly as a sentence is.
//
// Cisplatin is the case that wrote this file. PubChem files it as three heavy pieces, because it
// does not record the bonds from a metal to what is attached to it, and RDKit, asked to place
// pieces nothing connects, put both ammines on the same point 0.33 angstrom inside the platinum.
// We drew that for a day. The drug is square planar and what was on screen was not the drug.

import { colourFor, elementName } from "./atom-colours.js";

const PAD = 1.1;          // in atom-label widths, so a symbol at the edge is never clipped
const LABEL = 0.42;       // as a fraction of the mean bond length
const DOUBLE_GAP = 0.11;

/** What the screen says about why this one is flat. The facts come from the data, the words from
 *  here, so there is one copy of them and the pipeline carries none. */
export function flatReason(mol) {
  const pieces = mol.pieces ?? 2;
  const metals = mol.metals ?? [];
  // lower case: this is prose, and "leaves Platinum" reads like a surname. The legend and
  // the drawing still carry the element as it is written on its own
  const named = metals.map((el) => elementName(el).toLowerCase()).join(" and ");
  const why = metals.length
    ? `PubChem does not work out a 3D structure for a compound containing a metal, and it does `
      + `not record the bonds from the metal to what is attached to it. So its record of this one `
      + `leaves ${named} and its ligands as ${pieces} separate pieces.`
    : `PubChem's own record leaves this one in ${pieces} separate pieces, with no bonds between `
      + `them.`;
  return `${why} Nothing measured says where those pieces sit against each other, so any 3D `
    + `shape here would be one we made up. This is PubChem's own flat drawing instead, atom for `
    + `atom where PubChem put them.`;
}

function geometry(mol) {
  const heavy = mol.atoms.map((a, i) => ({ element: a[0], x: a[1], y: a[2], i }))
    .filter((a) => a.element !== "H");
  const keep = new Set(heavy.map((a) => a.i));
  const at = new Map(heavy.map((a, n) => [a.i, n]));
  const bonds = mol.bonds.filter(([i, j]) => keep.has(i) && keep.has(j))
    .map(([i, j, order]) => ({ a: at.get(i), b: at.get(j), order }));
  const lengths = bonds.map(({ a, b }) => Math.hypot(heavy[a].x - heavy[b].x, heavy[a].y - heavy[b].y));
  const unit = lengths.length ? lengths.reduce((x, y) => x + y, 0) / lengths.length : 1;
  return { heavy, bonds, unit };
}

/** An SVG of the molecule as the source drew it. Carbon is a vertex, as chemistry draws it;
 *  everything else is named, so no element is ever shown under another one's name. */
export function flatSvg(mol) {
  const { heavy, bonds, unit } = geometry(mol);
  const label = unit * LABEL;
  const pad = label * PAD;
  const xs = heavy.map((a) => a.x);
  const ys = heavy.map((a) => a.y);
  const minX = Math.min(...xs) - pad;
  const minY = Math.min(...ys) - pad;
  const width = Math.max(...xs) + pad - minX;
  const height = Math.max(...ys) + pad - minY;

  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `${minX} ${minY} ${width} ${height}`);
  svg.setAttribute("class", "flat-structure");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `${mol.name}, drawn flat`);
  // y grows upwards in a molfile and downwards in an SVG
  const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
  g.setAttribute("transform", `translate(0 ${2 * minY + height}) scale(1 -1)`);
  svg.append(g);

  const line = (x1, y1, x2, y2) => {
    const el = document.createElementNS("http://www.w3.org/2000/svg", "line");
    el.setAttribute("x1", x1); el.setAttribute("y1", y1);
    el.setAttribute("x2", x2); el.setAttribute("y2", y2);
    el.setAttribute("stroke-width", unit * 0.045);
    el.setAttribute("class", "flat-bond");
    g.append(el);
  };

  for (const { a, b, order } of bonds) {
    const [p, q] = [heavy[a], heavy[b]];
    const dx = q.x - p.x;
    const dy = q.y - p.y;
    const len = Math.hypot(dx, dy) || 1;
    // stop the bond short of a named atom, so the line never runs under its own label
    const trim = (atom) => (atom.element === "C" ? 0 : label * 0.62);
    const [ax, ay] = [p.x + (dx / len) * trim(p), p.y + (dy / len) * trim(p)];
    const [bx, by] = [q.x - (dx / len) * trim(q), q.y - (dy / len) * trim(q)];
    const offsets = order === 2 ? [-DOUBLE_GAP, DOUBLE_GAP]
      : order === 3 ? [-DOUBLE_GAP * 1.6, 0, DOUBLE_GAP * 1.6] : [0];
    for (const o of offsets) {
      const [ox, oy] = [(-dy / len) * unit * o, (dx / len) * unit * o];
      line(ax + ox, ay + oy, bx + ox, by + oy);
    }
  }

  for (const atom of heavy) {
    if (atom.element === "C") continue; // a vertex, the way a structural formula is drawn
    const disc = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    disc.setAttribute("cx", atom.x);
    disc.setAttribute("cy", atom.y);
    disc.setAttribute("r", label * 0.62);
    disc.setAttribute("class", "flat-disc");
    g.append(disc);
    const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
    text.setAttribute("x", atom.x);
    text.setAttribute("y", -atom.y); // the group is flipped, so the text flips back
    text.setAttribute("transform", "scale(1 -1)");
    text.setAttribute("font-size", label);
    text.setAttribute("text-anchor", "middle");
    text.setAttribute("dominant-baseline", "central");
    text.setAttribute("fill", colourFor(atom.element));
    text.textContent = atom.element;
    g.append(text);
  }
  return svg;
}
