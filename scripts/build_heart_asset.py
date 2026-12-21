"""Turn one heart from the Rodero cohort into a glTF the browser can load.

Why this source and not an imaging atlas. BodyParts3D looked right and is beautifully segmented, but
it has no ventricular muscle at all: its heart is blood cavities, valve leaflets, papillary muscles,
atrial walls and coronaries, and the ontology label "myocardium of left ventricle" resolves to two
papillary muscles. QT prolongation is repolarisation of the ventricular myocardium, so a view that
cannot light ventricular muscle is useless to us, and lighting a blood cast instead would be a lie a
pharmacist spots at once.

The electrophysiology people model muscle, because the wavefront has to travel through something.
Rodero's cohort is a tetrahedral volume mesh of a whole heart with every element tagged by region, so
left ventricular myocardium is tag 1 and right is tag 2, already separate and already registered.
I take the boundary surface of each tag: a triangular face shared by two tets of the same region is
inside it, a face belonging to one tet is on its skin. That gives a closed shell per structure.

Nothing here is invented. The only drawn part of the heart view is the conduction system, which lives
in the front end, because no imaging or simulation mesh contains it: the sinus node is not
distinguishable on a scan. The app says so on screen.

Source and licence, which have to travel with the asset:
  Rodero C, Strocchi M, Marciniak M, et al. Virtual cohort of adult healthy four-chamber heart meshes
  from CT images. Zenodo, 2021. doi:10.5281/zenodo.4590294. Licensed CC BY 4.0.
  Paper: Rodero et al. PLOS Comput Biol 2021. doi:10.1371/journal.pcbi.1008851

Run by hand after a fresh download, it is not part of the nightly job:
  python scripts/build_heart_asset.py --vtk 05.vtk --out web/assets/heart.glb
"""

from __future__ import annotations

import argparse
import itertools
import json
import struct
import sys
from pathlib import Path

import numpy as np

# the regions the front end addresses by name. a finding lights one of these and leaves the rest
# alone, which is the whole point of splitting them: QT is the ventricular muscle and must not be
# able to touch the atria or the wires. tags are Rodero's own, documented on the Zenodo record.
REGIONS: dict[int, str] = {
    1: "myocardium-left-ventricle",
    2: "myocardium-right-ventricle",
    3: "myocardium-left-atrium",
    4: "myocardium-right-atrium",
    5: "vessel-aorta",
    6: "vessel-pulmonary-artery",
}

# how coarse the vertex clustering may get, in millimetres, for every region at once. it used to be
# per region because a coarse grid welds the two sides of a thin wall (the right ventricle free wall
# is only a few mm) into a flat sheet. that is fixed properly now: the cluster key carries the
# vertex normal's direction, and the two sides of a wall face opposite ways, so they can never land
# in the same cluster however coarse the grid is. one grid for everything, and it can be coarse.
GRID_MM = 2.1

# how many direction buckets the cluster key uses. 6 is the dominant signed axis of the normal,
# which is all it takes to keep opposing wall faces apart.
NORMAL_BUCKETS = 6

# the four faces of a tetrahedron, wound so the normal points out of it
TET_FACES = ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3))

TARGET_HEIGHT = 2.0  # world units across the tallest axis, so camera work is in round numbers


def read_vtk(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """points, tetrahedra and the per cell region tag out of an ASCII VTK unstructured grid.

    I walk the header rather than assume offsets, because the cohort writes CELL_TYPES before CELLS
    and I would rather not depend on that staying true.
    """
    starts: dict[str, tuple[int, int]] = {}
    with open(path) as handle:
        for number, line in enumerate(handle, start=1):
            head = line.split()
            if not head:
                continue
            key = head[0]
            if key == "POINTS":
                starts["points"] = (number + 1, int(head[1]))
            elif key == "CELLS":
                starts["cells"] = (number + 1, int(head[1]))
            elif key == "SCALARS" and len(head) > 1 and head[1] == "ID":
                starts["tags"] = (number + 2, 0)   # the LOOKUP_TABLE line sits between
            if len(starts) == 3 and "cells" in starts:
                if number > max(s for s, _ in starts.values()):
                    break

    def block(first: int, count: int) -> str:
        with open(path) as handle:
            return "".join(itertools.islice(handle, first - 1, first - 1 + count))

    p_at, n_points = starts["points"]
    c_at, n_cells = starts["cells"]
    t_at, _ = starts["tags"]

    points = np.fromstring(block(p_at, n_points), dtype=np.float64, sep=" ").reshape(-1, 3)
    cells = np.fromstring(block(c_at, n_cells), dtype=np.int64, sep=" ").reshape(-1, 5)
    if not (cells[:, 0] == 4).all():
        raise ValueError("the mesh has cells that are not tetrahedra, this reader only does tets")
    tags = np.fromstring(block(t_at, n_cells), dtype=np.int64, sep=" ")
    if len(tags) != n_cells:
        raise ValueError(f"expected {n_cells} tags, read {len(tags)}")
    return points, cells[:, 1:], tags


def boundary_faces(tets: np.ndarray) -> np.ndarray:
    """the skin of a group of tets: every face that only one of them owns."""
    tri = np.concatenate([tets[:, list(f)] for f in TET_FACES])
    key = np.sort(tri, axis=1)
    _, first, counts = np.unique(key, axis=0, return_index=True, return_counts=True)
    return tri[first[counts == 1]]


def taubin(points: np.ndarray, faces: np.ndarray, passes: int = 12,
           lam: float = 0.52, mu: float = -0.54) -> np.ndarray:
    """Smooth away the staircase the CT slices leave behind, without shrinking the heart.

    The segmentation steps between slices, so the raw surface has fine concentric ridges that read
    as a rendering fault rather than as muscle. Plain Laplacian smoothing would flatten them and
    deflate the whole organ with them. Taubin alternates a positive pass with a slightly larger
    negative one, which takes out the high frequency ripple and puts the volume back, so the
    silhouette and the wall thickness survive. The anatomy stays the scan's, only the slice noise goes.
    """
    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    edges = np.concatenate([edges, edges[:, ::-1]])          # both ways, so the sum is symmetric
    degree = np.bincount(edges[:, 0], minlength=len(points)).reshape(-1, 1)
    degree[degree == 0] = 1

    out = points.copy()
    for step in range(passes):
        neighbours = np.zeros_like(out)
        np.add.at(neighbours, edges[:, 0], out[edges[:, 1]])
        out += (lam if step % 2 == 0 else mu) * (neighbours / degree - out)
    return out


def cluster(points: np.ndarray, faces: np.ndarray, grid: float) -> tuple[np.ndarray, np.ndarray]:
    """vertex clustering: snap vertices to a grid, merge each cell to its average, drop the slivers.

    Crude next to a quadric collapse but it has no failure mode I cannot see coming, and on a closed
    organic shell at this grid size it holds the silhouette. Averaging the members rather than
    picking one of them is what stops it looking faceted.

    The key is the grid cell plus the dominant signed axis of the vertex normal. That second part is
    what lets the grid be coarse: the inner and outer face of a thin wall sit in the same cell but
    point opposite ways, so they land in different clusters and the wall cannot be welded shut. It
    cannot open a crack either, because a triangle is only dropped when two of its corners merge, and
    keeping vertices apart never merges anything.
    """
    if grid <= 0:
        used, faces = np.unique(faces, return_inverse=True)
        return points[used], faces.reshape(-1, 3)

    normals = smooth_normals(points, faces)
    axis = np.abs(normals).argmax(axis=1)
    bucket = axis * 2 + (normals[np.arange(len(normals)), axis] < 0)
    cell = np.concatenate(
        [np.floor(points / grid).astype(np.int64), bucket.astype(np.int64).reshape(-1, 1)], axis=1)
    _, group, inverse = np.unique(cell, axis=0, return_index=True, return_inverse=True)
    n = group.shape[0]
    merged = np.zeros((n, 3), dtype=np.float64)
    np.add.at(merged, inverse, points)
    tally = np.bincount(inverse, minlength=n).reshape(-1, 1)
    merged /= tally

    moved = inverse[faces]
    keep = (moved[:, 0] != moved[:, 1]) & (moved[:, 1] != moved[:, 2]) & (moved[:, 0] != moved[:, 2])
    moved = moved[keep]
    moved = np.unique(np.sort(moved, axis=1), axis=0) if len(moved) else moved
    # sorting the corners loses the winding, so put it back from the original face order
    order = {}
    for face in faces[keep]:
        order[tuple(sorted(int(v) for v in inverse[face]))] = tuple(int(inverse[v]) for v in face)
    rebuilt = np.array([order[tuple(sorted(int(v) for v in f))] for f in moved], dtype=np.int64)

    used, rebuilt = np.unique(rebuilt, return_inverse=True)
    return merged[used], rebuilt.reshape(-1, 3)


def smooth_normals(points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """area weighted vertex normals, so a big triangle counts for more than a sliver."""
    a, b, c = points[faces[:, 0]], points[faces[:, 1]], points[faces[:, 2]]
    face_normal = np.cross(b - a, c - a)          # length is twice the area, which is the weight
    out = np.zeros_like(points)
    for corner in range(3):
        np.add.at(out, faces[:, corner], face_normal)

    # a vertex where the surface folds back on itself has incident faces pointing opposite ways, and
    # their sum cancels to nothing. about 0.6% of them do. a zero normal renders as a black speck, so
    # fall back to one incident face's own normal, which is at least a direction the surface has.
    stuck = np.linalg.norm(out, axis=1) < 1e-12
    if stuck.any():
        for corner in range(3):
            at = faces[:, corner]
            fix = stuck[at]
            out[at[fix]] = face_normal[fix]
        stuck = np.linalg.norm(out, axis=1) < 1e-12

    length = np.linalg.norm(out, axis=1, keepdims=True)
    length[length == 0] = 1.0
    return (out / length).astype(np.float32)


def write_glb(meshes: dict, out: Path, credit: str) -> None:
    """one buffer, one named node per region, so the front end can find a structure by name.

    Positions and normals are quantised to int16 (KHR_mesh_quantization), which halves the vertex
    payload. Positions carry a scale and translation on the node that puts them back; every region
    shares the SAME transform, so the structures stay registered to each other, which they must,
    because the whole view depends on the septum of one chamber sitting against the next. The front
    end bakes the node transform into the geometry when it loads, so nothing downstream has to know
    the asset is quantised.

    VEC3 of SHORT is 6 bytes, which is not 4 byte aligned, so each element is padded to 8 and the
    bufferView carries byteStride 8. That is what the extension asks for and what loaders expect.
    """
    blob = bytearray()
    views: list[dict] = []
    accessors: list[dict] = []

    # one quantisation frame for every region together
    low = np.min([p.min(axis=0) for p, _, _ in meshes.values()], axis=0)
    high = np.max([p.max(axis=0) for p, _, _ in meshes.values()], axis=0)
    mid = (low + high) / 2.0
    half = float(np.max(high - low)) / 2.0
    step = half / 32767.0

    def add(array: np.ndarray, target: int, stride: int | None = None) -> int:
        while len(blob) % 4:
            blob.append(0)
        start = len(blob)
        raw = np.ascontiguousarray(array).tobytes()
        blob.extend(raw)
        view = {"buffer": 0, "byteOffset": start, "byteLength": len(raw), "target": target}
        if stride:
            view["byteStride"] = stride
        views.append(view)
        return len(views) - 1

    def pad3(values: np.ndarray) -> np.ndarray:
        """VEC3 int16 padded out to 8 bytes an element, so the stride is 4 byte aligned."""
        out = np.zeros((len(values), 4), dtype=np.int16)
        out[:, :3] = values
        return out

    gltf_meshes: list[dict] = []
    nodes: list[dict] = []
    for name, (positions, normals, faces) in meshes.items():
        q = np.rint((positions - mid) / step).clip(-32767, 32767).astype(np.int16)
        pv = add(pad3(q), 34962, stride=8)
        accessors.append({"bufferView": pv, "componentType": 5122, "count": len(positions),
                          "type": "VEC3",
                          "min": [int(v) for v in q.min(axis=0)],
                          "max": [int(v) for v in q.max(axis=0)]})
        pa = len(accessors) - 1
        qn = np.rint(normals * 32767.0).clip(-32767, 32767).astype(np.int16)
        nv = add(pad3(qn), 34962, stride=8)
        accessors.append({"bufferView": nv, "componentType": 5122, "count": len(normals),
                          "type": "VEC3", "normalized": True})
        na = len(accessors) - 1
        # uint16 indices where the mesh is small enough, it halves the index buffer
        flat = faces.reshape(-1)
        small = len(positions) <= 65535
        iv = add(flat.astype(np.uint16 if small else np.uint32), 34963)
        accessors.append({"bufferView": iv, "componentType": 5123 if small else 5125,
                          "count": len(flat), "type": "SCALAR"})
        ia = len(accessors) - 1
        gltf_meshes.append({"name": name, "primitives": [
            {"attributes": {"POSITION": pa, "NORMAL": na}, "indices": ia}]})
        # the same dequantising transform on every region, so they stay registered to each other
        nodes.append({"name": name, "mesh": len(gltf_meshes) - 1,
                      "scale": [step, step, step],
                      "translation": [float(v) for v in mid]})

    while len(blob) % 4:
        blob.append(0)

    gltf = {"asset": {"version": "2.0", "generator": "halflife build_heart_asset.py",
                      "copyright": credit},
            "extensionsUsed": ["KHR_mesh_quantization"],
            "extensionsRequired": ["KHR_mesh_quantization"],
            "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}],
            "nodes": nodes, "meshes": gltf_meshes, "accessors": accessors,
            "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}

    payload = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(payload) % 4:
        payload += b" "

    out.parent.mkdir(parents=True, exist_ok=True)
    total = 12 + 8 + len(payload) + 8 + len(blob)
    with open(out, "wb") as handle:
        handle.write(struct.pack("<III", 0x46546C67, 2, total))
        handle.write(struct.pack("<II", len(payload), 0x4E4F534A))
        handle.write(payload)
        handle.write(struct.pack("<II", len(blob), 0x004E4942))
        handle.write(blob)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vtk", required=True, type=Path, help="one mesh from the Rodero cohort")
    parser.add_argument("--out", type=Path, default=Path("web/assets/heart.glb"))
    parser.add_argument("--full", action="store_true", help="skip clustering, keep every triangle")
    args = parser.parse_args()

    credit = ("Rodero C, Strocchi M, et al. Virtual cohort of adult healthy four-chamber heart "
              "meshes from CT images. Zenodo 2021, doi:10.5281/zenodo.4590294. CC BY 4.0")

    print(f"reading {args.vtk}")
    points, tets, tags = read_vtk(args.vtk)
    print(f"  {len(points)} points, {len(tets)} tets, tags {tags.min()}..{tags.max()}")

    # frame on everything we keep, so each part sits where it belongs relative to the others
    wanted = np.isin(tags, list(REGIONS))
    live = np.unique(tets[wanted])
    low, high = points[live].min(axis=0), points[live].max(axis=0)
    centre = (low + high) / 2.0
    scale = TARGET_HEIGHT / float((high - low).max())
    print(f"  span {(high - low).round(1)} mm, scale {scale:.5f}")

    # Smooth and shade the regions as ONE surface, then split them afterwards.
    #
    # They have to be split, because a finding lights one structure and must not be able to touch
    # another. But they must not be smoothed apart. The regions genuinely abut in this mesh: LV and
    # RV tets share 5344 faces, which is the interventricular septum, one real muscular wall, and in
    # the raw mesh the vertices on it are coordinate identical. Smoothing each region on its own
    # moved each copy about 0.6 mm off that shared wall and computed its normals from its own faces
    # only, so the normals at the seam fanned away from each other. The result was a hard dark gash
    # down the front of the heart where the interventricular groove should be a shallow diagonal.
    # Doing it on the union fixes both: a shared vertex moves once, and its normal is averaged across
    # every face that touches it, whichever region the face belongs to.
    region_faces = []
    region_of = []
    for tag, name in REGIONS.items():
        f = boundary_faces(tets[tags == tag])
        region_faces.append(f)
        region_of.append(np.full(len(f), tag, dtype=np.int64))
        print(f"  {name:30} {len(f):7} tris on the raw boundary")
    all_faces = np.concatenate(region_faces)
    all_region = np.concatenate(region_of)

    used, compact = np.unique(all_faces, return_inverse=True)
    compact = compact.reshape(-1, 3)
    # take the slice staircase out at full resolution, because smoothing after decimating only
    # polishes the damage
    verts = taubin(points[used], compact)
    grid = 0.0 if args.full else GRID_MM
    if grid > 0:
        before_v = len(verts)
        # cluster the union, carrying the region label through so the split still knows which face
        # belonged to which structure
        normals = smooth_normals(verts, compact)
        axis = np.abs(normals).argmax(axis=1)
        bucket = axis * 2 + (normals[np.arange(len(normals)), axis] < 0)
        cell = np.concatenate(
            [np.floor(verts / grid).astype(np.int64), bucket.reshape(-1, 1).astype(np.int64)], axis=1)
        _, inverse = np.unique(cell, axis=0, return_inverse=True)
        n = int(inverse.max()) + 1
        merged = np.zeros((n, 3))
        np.add.at(merged, inverse, verts)
        merged /= np.bincount(inverse, minlength=n).reshape(-1, 1)
        moved_faces = inverse[compact]
        keep = ((moved_faces[:, 0] != moved_faces[:, 1]) & (moved_faces[:, 1] != moved_faces[:, 2])
                & (moved_faces[:, 0] != moved_faces[:, 2]))
        compact, all_region = moved_faces[keep], all_region[keep]
        verts = merged
        print(f"  clustered at {grid} mm: {before_v} -> {len(verts)} verts")
        verts = taubin(verts, compact, passes=4)      # a light pass to settle the clustering

    # one normal field for the whole organ, so the septum and the vessel junctions shade through
    normals = smooth_normals(verts, compact)
    # millimetres and z up become world units and y up, keeping the handedness
    moved = (verts - centre) * scale
    world_pos = np.stack([moved[:, 0], moved[:, 2], -moved[:, 1]], axis=1)
    world_nrm = np.stack([normals[:, 0], normals[:, 2], -normals[:, 1]], axis=1)

    meshes: dict = {}
    kept = 0
    for tag, name in REGIONS.items():
        faces = compact[all_region == tag]
        pick, local = np.unique(faces, return_inverse=True)
        meshes[name] = (world_pos[pick], world_nrm[pick], local.reshape(-1, 3))
        kept += len(faces)
        print(f"  {name:30} {len(faces):6} tris, {len(pick):6} verts")

    # landmarks for the conduction system. the wires are drawn, not scanned, but where they are
    # drawn should not be my guess: the AV node sits in the triangle of Koch just above the septal
    # edge of the tricuspid annulus, and the His bundle runs through the fibrous body between the
    # tricuspid and the aortic annulus. both of those planes are tagged in this mesh, so the front
    # end can hang the wires off real landmarks instead of numbers I liked the look of.
    def world(ids: np.ndarray) -> np.ndarray:
        moved = (points[ids] - centre) * scale
        return np.stack([moved[:, 0], moved[:, 2], -moved[:, 1]], axis=1)

    def centroid(tag: int) -> list[float]:
        return [round(float(v), 4) for v in world(np.unique(tets[tags == tag])).mean(axis=0)]

    lv = world(np.unique(tets[tags == 1]))
    ra = world(np.unique(tets[tags == 4]))
    rv = world(np.unique(tets[tags == 2]))
    landmarks = {
        "note": ("Anchors for the drawn conduction system. The valve planes and chamber tags are "
                 "from the mesh, the wires themselves are schematic and are not in any scan."),
        "source": credit,
        "valve-mitral": centroid(7),
        "valve-tricuspid": centroid(8),
        "valve-aortic": centroid(9),
        "valve-pulmonary": centroid(10),
        "centroid-left-ventricle": centroid(1),
        "centroid-right-ventricle": centroid(2),
        "centroid-left-atrium": centroid(3),
        "centroid-right-atrium": centroid(4),
        "apex-left-ventricle": [round(float(v), 4) for v in lv[lv[:, 1].argmin()]],
        "apex-right-ventricle": [round(float(v), 4) for v in rv[rv[:, 1].argmin()]],
        "superior-right-atrium": [round(float(v), 4) for v in ra[ra[:, 1].argmax()]],
    }
    marks_path = args.out.with_name("heart-landmarks.json")
    marks_path.write_text(json.dumps(landmarks, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {marks_path}")

    write_glb(meshes, args.out, credit)
    size = args.out.stat().st_size
    print(f"\nwrote {args.out}, {size/1_048_576:.2f} MB, {len(meshes)} regions, {kept} triangles "
          "")
    print(credit)
    return 0


if __name__ == "__main__":
    sys.exit(main())
