#!/usr/bin/env python3
"""Costruisce veri modelli 3D texturizzati dalle tavole originali.

La mesh non è una tavola appoggiata a un solido: la silhouette originale
viene gonfiata in una superficie chiusa, con profondità e normali proprie,
UV, pesi scheletrici e una pelle posteriore ricavata dal pelo originale.
Ogni stato principale (riposo, collottola, rabbia) ha una mesh continua
coerente con il disegno di quello stato e resta deformabile dallo scheletro.

Dipendenze di build (non servono a chi usa Penny):
    numpy pillow scipy scikit-image trimesh opencv-python-headless

Uso:
    python3 tools/build_3d_assets.py
    python3 tools/build_3d_assets.py --check
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import struct
import sys
from pathlib import Path

import cv2
import numpy as np
import trimesh
from PIL import Image
from scipy import ndimage
from scipy.spatial import Delaunay
from skimage import measure

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "penny" / "penny" / "characters" / "assets"
OUT = ASSETS / "models3d"
JS_OUT = ROOT / "penny" / "rig3d_assets.js"
sys.path.insert(0, str(ROOT / "penny"))

from penny.rig3d_core import Model3D, transform_point  # noqa: E402

STATES = {
    "base": {
        "ref": {"time": 0, "yaw": 0, "action": "idle"},
        "source": {"nina": "nina_idle", "buddy": "buddy_idle", "penny": "penny_idle"},
    },
    "dangle": {
        "ref": {"time": 1050, "yaw": 0, "lifting": True, "lift_pose": "dangle", "lift_progress": 1},
        "source": {"nina": "nina_dangle", "buddy": "buddy_dangle", "penny": "penny_dangle"},
    },
    "angry": {
        "ref": {"time": 1200, "yaw": 0, "action": "think", "angry": True},
        "source": {"nina": "nina_rear", "buddy": "buddy_sad", "penny": "penny_sad"},
    },
}

CHAINS = {
    "quadruped": [
        ["hips", "spine", "chest", "neck", "scruff", "head"],
        ["head", "ear_l"],
        ["head", "ear_r"],
        ["front_l", "fore_l", "front_l_paw"],
        ["front_r", "fore_r", "front_r_paw"],
        ["hind_l", "shin_l", "hind_l_paw"],
        ["hind_r", "shin_r", "hind_r_paw"],
        ["tail_0", "tail_1", "tail_2", "tail_3"],
    ],
    "pen": [
        ["body", "head"],
        ["arm_l", "hand_l"],
        ["arm_r", "hand_r"],
    ],
}


def unit_points(shape: str) -> np.ndarray:
    if shape == "sphere":
        pts = []
        for y in (-1, 0, 1):
            for x in (-1, 1):
                pts.append((x, y, 0))
        q = 1 / math.sqrt(3)
        for x in (-q, q):
            for y in (-q, q):
                for z in (-q, q):
                    pts.append((x, y, z))
        for axis in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            pts.append(axis)
        return np.array(pts, dtype=float)
    if shape == "cone":
        pts = [(0, 0.5, 0)]
        for i in range(16):
            a = i / 16 * math.tau
            pts.append((math.cos(a), -0.5, math.sin(a)))
        return np.array(pts, dtype=float)
    pts = []
    for y in (-0.5, 0.5):
        for i in range(16):
            a = i / 16 * math.tau
            pts.append((math.cos(a), y, math.sin(a)))
    return np.array(pts, dtype=float)


def reference_model(who: str, state: dict) -> Model3D:
    model = Model3D.load(who)
    model.apply(dict(state))
    return model


def reference_bounds(model: Model3D) -> tuple[np.ndarray, np.ndarray]:
    worlds = model.world_matrices()
    points = []
    for bone in model.bones.values():
        if not bone.shape:
            continue
        matrix = model.mesh_matrix(bone, worlds[bone.name])
        for local in unit_points(bone.shape):
            points.append(transform_point(matrix, tuple(local)))
    points = np.array(points)
    return points.min(axis=0), points.max(axis=0)


def component_clean(mask: np.ndarray, minimum: int = 14) -> np.ndarray:
    labels, count = ndimage.label(mask)
    if count <= 1:
        return mask
    sizes = np.bincount(labels.ravel())
    keep = sizes >= minimum
    keep[0] = False
    return keep[labels]


def sample_contour(contour: np.ndarray, spacing: float) -> np.ndarray:
    """Campiona un contorno (riga, colonna) a passo quasi costante."""
    closed = np.vstack([contour, contour[:1]])
    delta = np.diff(closed, axis=0)
    length = np.hypot(delta[:, 0], delta[:, 1])
    total = length.sum()
    count = max(8, int(math.ceil(total / spacing)))
    distances = np.linspace(0, total, count, endpoint=False)
    cumulative = np.concatenate([[0], np.cumsum(length)])
    out = []
    for d in distances:
        i = min(len(length) - 1, int(np.searchsorted(cumulative, d, side="right") - 1))
        local = (d - cumulative[i]) / max(1e-6, length[i])
        out.append(closed[i] + local * delta[i])
    return np.array(out)


def triangulate_silhouette(mask: np.ndarray, spacing: float):
    """Superficie 2D con bordo fedele alla silhouette, senza buchi casuali."""
    h, w = mask.shape
    yy, xx = np.mgrid[spacing / 2 : h : spacing, spacing / 2 : w : spacing]
    gx = xx.ravel()
    gy = yy.ravel()
    inside = (
        ndimage.map_coordinates(mask.astype(float), [gy, gx], order=0, mode="constant", cval=0)
        > 0.5
    )
    points = [np.column_stack([gx[inside], gy[inside]])]
    boundary_counts = []
    contours = measure.find_contours(mask.astype(np.float32), 0.5)
    for contour in contours:
        if len(contour) < 4:
            continue
        sampled = sample_contour(contour, spacing * 0.72)
        # riga,colonna -> x,y
        points.append(np.column_stack([sampled[:, 1], sampled[:, 0]]))
        boundary_counts.append(len(sampled))
    points = np.vstack(points)
    points = np.unique(np.round(points, 3), axis=0)
    tri = Delaunay(points)
    faces = tri.simplices
    centers = points[faces].mean(axis=1)
    valid = (
        ndimage.map_coordinates(
            mask.astype(float), [centers[:, 1], centers[:, 0]], order=0, mode="constant", cval=0
        )
        > 0.5
    )
    # Tutti i punti di controllo devono stare nella silhouette: evita
    # triangoli che attraversano una coda o lo spazio fra due zampe.
    bary = np.array([[0.5, 0.5, 0.0], [0.5, 0.0, 0.5], [0.0, 0.5, 0.5]])
    for b in bary:
        p = points[faces] * b[None, :, None]
        q = p.sum(axis=1)
        ok = (
            ndimage.map_coordinates(
                mask.astype(float), [q[:, 1], q[:, 0]], order=0, mode="constant", cval=0
            )
            > 0.5
        )
        valid &= ok
    faces = faces[valid]
    return points, faces


def boundary_edges(faces: np.ndarray) -> np.ndarray:
    edges = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    edges.sort(axis=1)
    unique, counts = np.unique(edges, axis=0, return_counts=True)
    return unique[counts == 1]


def make_geometry(who: str, state_name: str, source: str, spacing: float):
    image = Image.open(ASSETS / f"{source}.png").convert("RGBA")
    rgba = np.array(image)
    mask = component_clean(rgba[:, :, 3] >= 120)
    h, w = mask.shape
    points, faces = triangulate_silhouette(mask, spacing)
    n = len(points)
    ref_state = STATES[state_name]["ref"]
    model = reference_model(who, ref_state)
    lo, hi = reference_bounds(model)
    ys, xs = np.where(mask)
    src_min_y, src_max_y = float(ys.min()), float(ys.max())
    src_min_x, src_max_x = float(xs.min()), float(xs.max())
    ref_height = max(0.2, float(hi[1] - lo[1]))
    scale = ref_height / max(1.0, src_max_y - src_min_y)
    src_cx = (src_min_x + src_max_x) * 0.5
    ref_cz = float(hi[2] + lo[2]) * 0.5
    mid_x = float(hi[0] + lo[0]) * 0.5
    dist = ndimage.gaussian_filter(ndimage.distance_transform_edt(mask).astype(np.float32), 0.8)
    px = points[:, 0]
    py = points[:, 1]
    depth = ndimage.map_coordinates(dist, [py, px], order=1, mode="constant", cval=0)
    world_y = float(hi[1]) - (py - src_min_y) * scale
    world_z = ref_cz - (px - src_cx) * scale
    # Gonfiaggio lungo il raggio della camera di riferimento: ogni vertice
    # frontale resta esattamente registrato sul pixel originale. Il volume
    # è reale (fronte e retro hanno profondità diverse), ma la vista di
    # riposo conserva occhi, muso ed espressione del disegno.
    eye = np.array([6.5, 2.4, 0.0], dtype=float)
    target_plane = np.column_stack([np.full(n, mid_x), world_y, world_z])
    rays = target_plane - eye
    distances = np.linalg.norm(rays, axis=1)
    rays /= np.maximum(1e-8, distances[:, None])
    depth_world = depth * scale
    front = eye + rays * (distances - depth_world * 1.02)[:, None]
    back = eye + rays * (distances + depth_world * 0.84)[:, None]
    vertices = np.vstack([front, back]).astype(np.float64)
    front_faces = faces.astype(np.int64)
    back_faces = (faces[:, ::-1] + n).astype(np.int64)
    edges = boundary_edges(faces)
    rim = []
    for a, b in edges:
        rim.append((a, b, b + n))
        rim.append((a, b + n, a + n))
    rim = np.array(rim, dtype=np.int64).reshape(-1, 3)
    all_faces = np.vstack([front_faces, back_faces, rim])
    mesh = trimesh.Trimesh(vertices=vertices, faces=all_faces, process=False)
    trimesh.repair.fix_normals(mesh)
    normals = np.array(mesh.vertex_normals, dtype=np.float64)
    if mesh.volume < 0:
        mesh.invert()
        normals = np.array(mesh.vertex_normals, dtype=np.float64)
    # UV in coordinate WebGL: v=1 è il bordo alto della tavola.
    uv = np.column_stack([px / max(1, w - 1), 1.0 - py / max(1, h - 1)])
    uv = np.vstack([uv, uv]).astype(np.float64)
    return {
        "mesh": mesh,
        "uv": uv,
        "normals": normals,
        "front_count": len(front_faces),
        "back_count": len(back_faces),
        "rim_count": len(rim),
        "source_size": (w, h),
        "scale": scale,
        "src_bbox": (src_min_x, src_min_y, src_max_x, src_max_y),
        "ref_lo": lo,
        "ref_hi": hi,
        "ref_cz": ref_cz,
        "mid_x": mid_x,
        "mask": mask,
    }


def bone_segments(model: Model3D) -> list[tuple[str, np.ndarray, np.ndarray]]:
    """Segmenti anatomici: il peso segue articolazioni reali, non il caso."""
    worlds = model.world_matrices()
    chains = CHAINS["pen" if model.kind == "pen" else "quadruped"]
    segments: dict[str, tuple[np.ndarray, np.ndarray]] = {}

    def point(name: str) -> np.ndarray:
        return np.array(transform_point(worlds[name], (0, 0, 0)), dtype=float)

    for chain in chains:
        chain = [name for name in chain if name in model.bones]
        for name in chain:
            bone = model.bones[name]
            start = point(name)
            children = [c for c in chain if model.bones[c].parent == name]
            if children:
                end = point(children[0])
            else:
                # Foglia: arriva al centro del volume originale dell'osso.
                center = bone.offset or (0, 0, 0)
                end = np.array(
                    transform_point(model.mesh_matrix(bone, worlds[name]), tuple(center)),
                    dtype=float,
                )
                if np.linalg.norm(end - start) < 0.05:
                    end = start + np.array([0, -0.18, 0])
            segments[name] = (start, end)
    # La testa comprende anche il muso, senza ossa facciali nella pelle.
    if "head" in model.bones and "muzzle" in model.bones:
        segments["head"] = (
            point("scruff") if "scruff" in model.bones else point("head"),
            point("muzzle"),
        )
    return [(name, a, b) for name, (a, b) in segments.items()]


def point_segment_distance(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    ab = b - a
    denom = float(ab @ ab)
    if denom < 1e-9:
        return np.linalg.norm(p - a, axis=1)
    t = np.clip(((p - a) @ ab) / denom, 0.0, 1.0)
    closest = a + t[:, None] * ab
    return np.linalg.norm(p - closest, axis=1)


def smooth_weights(
    vertices: np.ndarray, faces: np.ndarray, weights: np.ndarray, iterations: int = 2
) -> np.ndarray:
    n = len(vertices)
    edges = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    for _ in range(iterations):
        total = np.zeros_like(weights)
        count = np.zeros(n, dtype=np.float64)
        np.add.at(total, edges[:, 0], weights[edges[:, 1]])
        np.add.at(total, edges[:, 1], weights[edges[:, 0]])
        np.add.at(count, edges[:, 0], 1)
        np.add.at(count, edges[:, 1], 1)
        avg = total / np.maximum(1.0, count[:, None])
        weights = weights * 0.72 + avg * 0.28
        weights /= np.maximum(1e-8, weights.sum(axis=1, keepdims=True))
    return weights


def skin_weights(mesh: trimesh.Trimesh, model: Model3D) -> tuple[np.ndarray, np.ndarray]:
    segments = bone_segments(model)
    names = [s[0] for s in segments]
    vertices = np.array(mesh.vertices)
    distances = np.column_stack([point_segment_distance(vertices, a, b) for _, a, b in segments])
    nearest = np.argsort(distances, axis=1)[:, :4]
    d = np.take_along_axis(distances, nearest, axis=1)
    # Peso continuo attorno alle articolazioni; le 4 ossa più vicine.
    w = np.exp(-(d - d[:, :1]) / 0.17)
    w /= np.maximum(1e-8, w.sum(axis=1, keepdims=True))
    full = np.zeros((len(vertices), len(names)), dtype=np.float64)
    rows = np.arange(len(vertices))[:, None]
    full[rows, nearest] = w
    full = smooth_weights(vertices, np.array(mesh.faces), full)
    indices = np.argsort(full, axis=1)[:, -4:][:, ::-1]
    weights = np.take_along_axis(full, indices, axis=1)
    weights /= np.maximum(1e-8, weights.sum(axis=1, keepdims=True))
    # Quantizzazione stabile: la somma resta esattamente 255.
    q = np.floor(weights * 255.0 + 0.5).astype(np.int32)
    q[:, 0] += 255 - q.sum(axis=1)
    q = np.clip(q, 0, 255).astype(np.uint8)
    return indices.astype(np.uint8), q, names


def face_mask_from_model(model: Model3D, geo: dict, source_size: tuple[int, int]) -> np.ndarray:
    """Maschera dei soli occhi/muso da cancellare nella pelle posteriore."""
    w, h = source_size
    mask = np.zeros((h, w), dtype=np.uint8)
    worlds = model.world_matrices()
    hi = geo["ref_hi"]
    scale = geo["scale"]
    src_min_x, src_min_y, src_max_x, src_max_y = geo["src_bbox"]
    src_cx = (src_min_x + src_max_x) * 0.5

    def project(name: str) -> tuple[float, float] | None:
        if name not in model.bones:
            return None
        p = transform_point(worlds[name], (0, 0, 0))
        x = src_cx - (p[2] - geo["ref_cz"]) / scale
        y = src_min_y + (float(hi[1]) - p[1]) / scale
        return x, y

    radii = {"eye_l": 0.17, "eye_r": 0.17, "nose": 0.18, "muzzle": 0.26, "mouth": 0.14}
    for name, radius in radii.items():
        uv = project(name)
        if uv is None:
            continue
        x, y = uv
        rx = max(4.0, radius / scale)
        ry = max(4.0, radius / scale * 0.85)
        cv2.ellipse(mask, (int(round(x)), int(round(y))), (int(rx), int(ry)), 0, 0, 360, 255, -1)
    # Anche eventuali baffi/contorni della faccia non devono riapparire
    # come un secondo volto sulla schiena.
    mask = cv2.dilate(mask, np.ones((5, 5), np.uint8), iterations=1)
    return mask


def make_back_texture(
    who: str, state_name: str, source: str, geo: dict, source_size: tuple[int, int]
) -> Image.Image:
    image = Image.open(ASSETS / f"{source}.png").convert("RGBA")
    rgba = np.array(image)
    model = reference_model(who, STATES[state_name]["ref"])
    mask = face_mask_from_model(model, geo, source_size)
    bgr = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2BGR)
    repaired = cv2.inpaint(bgr, mask, 5, cv2.INPAINT_TELEA)
    rgb = cv2.cvtColor(repaired, cv2.COLOR_BGR2RGB)
    out = np.dstack([rgb, rgba[:, :, 3]])
    return Image.fromarray(out, "RGBA")


def aligned_blink(who: str) -> Image.Image:
    base = Image.open(ASSETS / f"{who}_idle.png").convert("RGBA")
    blink = Image.open(ASSETS / f"{who}_blink.png").convert("RGBA")
    base_arr = np.array(base)
    blink_arr = np.array(blink)

    def bbox(arr):
        ys, xs = np.where(arr[:, :, 3] >= 120)
        return xs.min(), ys.min(), xs.max(), ys.max()

    bx0, by0, bx1, by1 = bbox(base_arr)
    kx0, ky0, kx1, ky1 = bbox(blink_arr)
    crop = blink.crop((kx0, ky0, kx1 + 1, ky1 + 1))
    target_size = (max(1, bx1 - bx0 + 1), max(1, by1 - by0 + 1))
    resized = crop.resize(target_size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", base.size, (0, 0, 0, 0))
    canvas.alpha_composite(resized, (bx0, by0))
    return canvas


def write_p3d(path: Path, header: dict, arrays: list[np.ndarray]) -> None:
    raw_header = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    padding = (4 - ((4 + len(raw_header)) % 4)) % 4
    raw_header += b" " * padding
    with path.open("wb") as f:
        f.write(b"P3D1")
        f.write(struct.pack("<I", len(raw_header)))
        f.write(raw_header)
        for array in arrays:
            f.write(np.ascontiguousarray(array).tobytes())


def build_asset(who: str, state_name: str, spacing: float) -> dict:
    spec = STATES[state_name]
    source = spec["source"][who]
    geo = make_geometry(who, state_name, source, spacing)
    mesh = geo["mesh"]
    model = reference_model(who, spec["ref"])
    indices, weights, bone_names = skin_weights(mesh, model)
    vertices = np.array(mesh.vertices, dtype="<f4")
    normals = np.array(geo["normals"], dtype="<f4")
    uv = np.array(geo["uv"], dtype="<f4")
    faces = np.array(mesh.faces, dtype=np.uint32)
    front_count = geo["front_count"]
    back_count = geo["back_count"]
    # La mesh semplificata non riordina i triangoli: prima la superficie
    # frontale, poi retro e bordo, tutti con la stessa texture di stato.
    front_faces = faces[:front_count].astype("<u2")
    back_faces = faces[front_count : front_count + back_count + geo["rim_count"]].astype("<u2")
    back_name = f"{source}_back"
    back = make_back_texture(who, state_name, source, geo, geo["source_size"])
    OUT.mkdir(parents=True, exist_ok=True)
    back.save(OUT / f"{back_name}.png")
    header = {
        "version": 1,
        "who": who,
        "state": state_name,
        "source": source,
        "front_texture": source,
        "back_texture": back_name,
        "blink_texture": f"{who}_blink_aligned" if state_name == "base" else None,
        "reference": spec["ref"],
        "bones": bone_names,
        "vertices": len(vertices),
        "front_triangles": len(front_faces),
        "back_triangles": len(back_faces),
        "source_size": geo["source_size"],
        "world_scale": geo["scale"],
        "kind": "continuous_uv_skinned_mesh",
    }
    write_p3d(
        OUT / f"{who}_{state_name}.p3d",
        header,
        [vertices, normals, uv, indices, weights, front_faces.ravel(), back_faces.ravel()],
    )
    print(
        f"  {who}/{state_name}: {len(vertices)} vertici, "
        f"{len(front_faces) + len(back_faces)} triangoli, "
        f"{len(bone_names)} ossa"
    )
    return header


def write_js_bundle() -> None:
    entries = {}
    for path in sorted(OUT.glob("*.p3d")):
        key = path.stem
        entries[key] = base64.b64encode(path.read_bytes()).decode("ascii")
    # Niente URI data: sono buffer binari, decodificati una sola volta.
    payload = json.dumps(entries, separators=(",", ":"))
    JS_OUT.write_text(
        "/* Generato da tools/build_3d_assets.py — non modificare. */\n"
        "window.PENNY_RIG3D_ASSET_DATA = " + payload + ";\n",
        encoding="utf-8",
    )
    size = JS_OUT.stat().st_size / 1024 / 1024
    print(f"Bundle web: {JS_OUT.relative_to(ROOT)} ({size:.2f} MiB)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--spacing", type=float, default=4.4, help="passo della mesh in pixel della tavola"
    )
    parser.add_argument(
        "--check", action="store_true", help="verifica soltanto che gli asset esistano"
    )
    args = parser.parse_args()
    if args.check:
        missing = [
            f"{w}_{s}"
            for w in ("nina", "buddy", "penny")
            for s in STATES
            if not (OUT / f"{w}_{s}.p3d").exists()
        ]
        if missing or not JS_OUT.exists():
            print("Asset mancanti:", ", ".join(missing + [str(JS_OUT)]))
            return 1
        print("Asset 3D presenti")
        return 0
    print("Costruzione modelli 3D continui…")
    OUT.mkdir(parents=True, exist_ok=True)
    for who in ("nina", "buddy", "penny"):
        aligned_blink(who).save(OUT / f"{who}_blink_aligned.png")
        for state_name in STATES:
            build_asset(who, state_name, args.spacing)
    write_js_bundle()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
