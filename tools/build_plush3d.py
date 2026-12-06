#!/usr/bin/env python3
"""Costruisce Nina, Buddy e Penny come veri peluche tridimensionali.

La geometria nasce da solidi smussati e da un unico campo di distanza:
non ci sono tavole ritagliate, arti 2D, billboard o texture proiettate.
Occhi, naso, bocca e dettagli sono piccoli solidi dello stesso modello e
la superficie è colorata per vertice con materiali procedurali.

Ogni personaggio ha una sola mesh, riutilizzata in tutte le pose; lo
scheletro gerarchico deforma la superficie con pesi morbidi. Lo script è
uno strumento di build: a runtime servono soltanto i file ``.p3d``.

Dipendenze di build (non servono a runtime):
    numpy pillow trimesh scikit-image

Uso:
    python3 tools/build_plush3d.py
    python3 tools/build_plush3d.py --check
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image
from skimage import measure

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "penny" / "penny" / "characters" / "assets"
OUT = ASSETS / "models3d"
JS_OUT = ROOT / "penny" / "rig3d_assets.js"
sys.path.insert(0, str(ROOT / "penny"))

from penny.rig3d_core import Model3D, transform_point  # noqa: E402

BASE_STATE = {"time": 0, "yaw": 0, "action": "idle", "bind": True}
STATE_NAMES = ("base", "dangle", "angry")


# ---------------------------------------------------------------------------
# campi di distanza e volumi morbidi


def smooth_union(a, b, radius=0.10):
    """Unione SDF senza lo spigolo vivo fra due volumi."""
    h = np.clip(0.5 + 0.5 * (b - a) / radius, 0.0, 1.0)
    return b * (1.0 - h) + a * h - radius * h * (1.0 - h)


def ellipsoid(grid, center, radii):
    q = np.zeros_like(grid[0])
    for axis in range(3):
        q += ((grid[axis] - center[axis]) / radii[axis]) ** 2
    return (np.sqrt(q) - 1.0) * min(radii)


def capsule(grid, start, end, r0, r1):
    a = np.array(start, dtype=float)
    b = np.array(end, dtype=float)
    ab = b - a
    length2 = float(ab @ ab)
    p = np.stack([g - a[i] for i, g in enumerate(grid)], axis=0)
    t = np.clip(sum(p[i] * ab[i] for i in range(3)) / max(length2, 1e-8), 0.0, 1.0)
    # ``p`` è relativo ad ``a``: anche il punto più vicino va espresso
    # nello stesso spazio, altrimenti le capsule si spostano nell'origine.
    closest = np.stack([ab[i] * t for i in range(3)], axis=0)
    distance = np.sqrt(sum((p[i] - closest[i]) ** 2 for i in range(3)))
    return distance - (r0 * (1.0 - t) + r1 * t)


def add_volume(field, volume, softness=0.10):
    return volume if field is None else smooth_union(field, volume, softness)


def world_grid(bounds, step):
    axes = [np.arange(lo, hi + step * 0.5, step, dtype=np.float32) for lo, hi in bounds]
    return np.meshgrid(*axes, indexing="ij")


def blob(grid, volumes, softness=0.10):
    field = None
    for volume in volumes:
        field = add_volume(field, volume, softness)
    return field


def mesh_from_field(field, grid, step):
    vertices, faces, _normals, _ = measure.marching_cubes(field, level=0.0, spacing=(step,) * 3)
    origin = np.array([float(grid[i].flat[0]) for i in range(3)], dtype=float)
    mesh = trimesh.Trimesh(vertices=vertices + origin, faces=faces, process=True)
    trimesh.repair.fix_normals(mesh)
    return mesh


def finish_mesh(mesh, target_faces):
    """Leviga la superficie senza perdere le forme morbide del peluche.

    Se la decimazione lascia due microfacce non manifold, una ricostruzione
    volumetrica a passo fine richiude il solido. Così anche Nina risulta un
    corpo continuo, senza fessure o doppie superfici sul pelo chiaro.
    """
    trimesh.smoothing.filter_taubin(mesh, lamb=0.48, nu=-0.52, iterations=4)
    if len(mesh.faces) > target_faces:
        mesh = mesh.simplify_quadric_decimation(face_count=target_faces)
    mesh.remove_unreferenced_vertices()
    trimesh.repair.fix_normals(mesh)
    if not mesh.is_watertight:
        pitch = 0.02
        voxels = mesh.voxelized(pitch).fill()
        mesh = trimesh.voxel.ops.matrix_to_marching_cubes(voxels.matrix, pitch=pitch)
        # ``matrix_to_marching_cubes`` applica già il passo: serve soltanto
        # l'origine della griglia, non una seconda scala.
        mesh.apply_translation(voxels.transform[:3, 3])
        trimesh.smoothing.filter_taubin(mesh, lamb=0.50, nu=-0.53, iterations=3)
        if len(mesh.faces) > target_faces:
            mesh = mesh.simplify_quadric_decimation(face_count=target_faces)
        mesh.remove_unreferenced_vertices()
        trimesh.repair.fix_normals(mesh)
    return mesh


def ellipsoid_mesh(center, radii, color, subdivisions=2):
    mesh = trimesh.creation.icosphere(subdivisions=subdivisions, radius=1.0)
    matrix = np.eye(4)
    matrix[:3, :3] = np.diag(radii)
    matrix[:3, 3] = center
    mesh.apply_transform(matrix)
    colors = np.tile(np.array(color, dtype=float), (len(mesh.vertices), 1))
    return mesh, colors


def star_mesh(center, outer=0.115, inner=0.052, thickness=0.075, points=5):
    """Stellina piena e smussata, orientata lungo l'asse X."""
    cx, cy, cz = center
    ring = []
    for i in range(points * 2):
        angle = math.pi * 0.5 + i * math.pi / points
        radius = outer if i % 2 == 0 else inner
        ring.append((cy + math.cos(angle) * radius, cz + math.sin(angle) * radius))
    vertices = [[cx + thickness * 0.55, cy, cz]]
    for x in (cx + thickness * 0.25, cx - thickness * 0.25):
        vertices.extend([[x, y, z] for y, z in ring])
    vertices.append([cx - thickness * 0.55, cy, cz])
    count = len(ring)
    faces = []
    for i in range(count):
        j = (i + 1) % count
        faces.append((0, 1 + i, 1 + j))
        faces.append((1 + i, 1 + count + i, 1 + count + j))
        faces.append((1 + i, 1 + count + j, 1 + j))
        faces.append((len(vertices) - 1, 1 + count + j, 1 + count + i))
    mesh = trimesh.Trimesh(vertices=np.asarray(vertices), faces=np.asarray(faces), process=True)
    trimesh.repair.fix_normals(mesh)
    return mesh


def mix(a, b, t):
    t = np.clip(t, 0.0, 1.0)
    return np.asarray(a) * (1.0 - t[..., None]) + np.asarray(b) * t[..., None]


def smoothstep(edge0, edge1, value):
    t = np.clip((value - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def bind_points(who):
    model = Model3D.load(who)
    model.apply(BASE_STATE)
    worlds = model.world_matrices()
    return {
        name: np.asarray(transform_point(worlds[name], (0, 0, 0)), dtype=float)
        for name in model.bones
    }


def tail_volumes(grid, who, radii):
    points = bind_points(who)
    names = [f"tail_{i}" for i in range(4)]
    chain = [points[name] for name in names if name in points]
    volumes = []
    for i, (start, end) in enumerate(zip(chain, chain[1:])):
        volumes.append(capsule(grid, start, end, radii[i], radii[i + 1]))
    if len(chain) >= 2:
        direction = chain[-1] - chain[-2]
        direction /= max(1e-8, float(np.linalg.norm(direction)))
        tip = chain[-1] + direction * 0.14
        volumes.append(ellipsoid(grid, tip, (radii[-1],) * 3))
    return volumes


# ---------------------------------------------------------------------------
# anatomia: i volumi seguono lo scheletro, così la deformazione è naturale


def nina_geometry():
    """Nina: gattina peluche eretta, guance, petto e zampe morbide."""
    bounds = ((-1.00, 1.12), (-0.10, 3.28), (-0.96, 0.96))
    step = 0.034
    grid = world_grid(bounds, step)
    volumes = [
        ellipsoid(grid, (0.00, 1.03, 0), (0.48, 0.60, 0.40)),
        ellipsoid(grid, (0.02, 1.43, 0), (0.45, 0.48, 0.38)),
        ellipsoid(grid, (0.02, 1.77, 0), (0.35, 0.31, 0.32)),
        ellipsoid(grid, (0.05, 2.20, 0.126), (0.68, 0.58, 0.60)),
        ellipsoid(grid, (0.05, 2.12, 0.126), (0.70, 0.42, 0.61)),
        ellipsoid(grid, (0.44, 1.98, -0.27), (0.30, 0.23, 0.27)),
        ellipsoid(grid, (0.44, 1.98, 0.27), (0.30, 0.23, 0.27)),
        ellipsoid(grid, (0.64, 2.06, 0.08), (0.34, 0.22, 0.35)),
        ellipsoid(grid, (0.65, 1.98, 0.08), (0.28, 0.13, 0.27)),
        # orecchie a triangolo morbido, con una base piena
        ellipsoid(grid, (-0.04, 2.72, -0.35), (0.26, 0.34, 0.20)),
        ellipsoid(grid, (-0.04, 2.99, -0.35), (0.16, 0.22, 0.12)),
        ellipsoid(grid, (-0.04, 2.72, 0.35), (0.26, 0.34, 0.20)),
        ellipsoid(grid, (-0.04, 2.99, 0.35), (0.16, 0.22, 0.12)),
        # braccia aperte: la silhouette resta leggibile anche di tre quarti
        capsule(grid, (0.00, 1.50, -0.40), (0.08, 1.18, -0.59), 0.15, 0.11),
        capsule(grid, (0.08, 1.18, -0.59), (0.14, 0.90, -0.65), 0.11, 0.09),
        ellipsoid(grid, (0.16, 0.82, -0.66), (0.17, 0.18, 0.16)),
        capsule(grid, (0.00, 1.50, 0.40), (0.08, 1.18, 0.59), 0.15, 0.11),
        capsule(grid, (0.08, 1.18, 0.59), (0.14, 0.90, 0.65), 0.11, 0.09),
        ellipsoid(grid, (0.16, 0.82, 0.66), (0.17, 0.18, 0.16)),
        # gambe e piedini appoggiati
        capsule(grid, (0.00, 0.78, -0.28), (0.03, 0.34, -0.31), 0.20, 0.13),
        capsule(grid, (0.00, 0.78, 0.28), (0.03, 0.34, 0.31), 0.20, 0.13),
        ellipsoid(grid, (0.15, 0.13, -0.34), (0.28, 0.14, 0.21)),
        ellipsoid(grid, (0.15, 0.13, 0.34), (0.28, 0.14, 0.21)),
    ]
    volumes.extend(tail_volumes(grid, "nina", (0.16, 0.13, 0.10, 0.075)))
    mesh = mesh_from_field(blob(grid, volumes, 0.105), grid, step)
    return finish_mesh(mesh, 12500), nina_colors


def buddy_geometry():
    """Buddy: cucciolo golden peluche, orecchie morbide e muso chiaro."""
    bounds = ((-1.00, 1.16), (-0.10, 3.20), (-1.00, 1.00))
    step = 0.035
    grid = world_grid(bounds, step)
    volumes = [
        ellipsoid(grid, (0.00, 1.02, 0), (0.53, 0.62, 0.45)),
        ellipsoid(grid, (0.02, 1.43, 0), (0.50, 0.50, 0.43)),
        ellipsoid(grid, (0.02, 1.77, 0), (0.38, 0.32, 0.36)),
        ellipsoid(grid, (0.05, 2.19, 0), (0.69, 0.59, 0.61)),
        ellipsoid(grid, (0.05, 2.11, 0), (0.71, 0.43, 0.62)),
        ellipsoid(grid, (0.45, 1.98, -0.28), (0.31, 0.24, 0.28)),
        ellipsoid(grid, (0.45, 1.98, 0.28), (0.31, 0.24, 0.28)),
        ellipsoid(grid, (0.65, 2.06, 0.0), (0.38, 0.24, 0.39)),
        ellipsoid(grid, (0.66, 1.97, 0.0), (0.30, 0.14, 0.29)),
        ellipsoid(grid, (-0.01, 2.16, -0.54), (0.26, 0.47, 0.19)),
        ellipsoid(grid, (-0.01, 2.16, 0.54), (0.26, 0.47, 0.19)),
        ellipsoid(grid, (0.02, 1.81, -0.53), (0.21, 0.29, 0.16)),
        ellipsoid(grid, (0.02, 1.81, 0.53), (0.21, 0.29, 0.16)),
        capsule(grid, (0.00, 1.50, -0.43), (0.09, 1.16, -0.61), 0.17, 0.12),
        capsule(grid, (0.09, 1.16, -0.61), (0.15, 0.88, -0.66), 0.12, 0.10),
        ellipsoid(grid, (0.17, 0.80, -0.67), (0.19, 0.19, 0.18)),
        capsule(grid, (0.00, 1.50, 0.43), (0.09, 1.16, 0.61), 0.17, 0.12),
        capsule(grid, (0.09, 1.16, 0.61), (0.15, 0.88, 0.66), 0.12, 0.10),
        ellipsoid(grid, (0.17, 0.80, 0.67), (0.19, 0.19, 0.18)),
        capsule(grid, (0.00, 0.78, -0.30), (0.03, 0.34, -0.34), 0.22, 0.14),
        capsule(grid, (0.00, 0.78, 0.30), (0.03, 0.34, 0.34), 0.22, 0.14),
        ellipsoid(grid, (0.17, 0.13, -0.37), (0.30, 0.14, 0.23)),
        ellipsoid(grid, (0.17, 0.13, 0.37), (0.30, 0.14, 0.23)),
    ]
    volumes.extend(tail_volumes(grid, "buddy", (0.18, 0.15, 0.12, 0.09)))
    mesh = mesh_from_field(blob(grid, volumes, 0.11), grid, step)
    return finish_mesh(mesh, 13500), buddy_colors


def penny_geometry():
    """Penny: pennina-peluche verticale con punta, clip e piedini."""
    bounds = ((-0.72, 0.86), (-0.10, 2.72), (-0.72, 0.72))
    step = 0.028
    grid = world_grid(bounds, step)
    volumes = [
        ellipsoid(grid, (0.00, 1.28, 0), (0.31, 0.95, 0.28)),
        ellipsoid(grid, (0.00, 1.90, 0), (0.30, 0.42, 0.27)),
        ellipsoid(grid, (0.00, 2.24, 0), (0.34, 0.16, 0.31)),
        ellipsoid(grid, (0.00, 0.34, 0), (0.21, 0.27, 0.19)),
        ellipsoid(grid, (0.00, 0.09, 0), (0.10, 0.11, 0.09)),
        capsule(grid, (0.00, 1.50, -0.28), (0.05, 1.20, -0.40), 0.08, 0.065),
        capsule(grid, (0.05, 1.20, -0.40), (0.08, 0.98, -0.44), 0.065, 0.055),
        ellipsoid(grid, (0.08, 0.91, -0.45), (0.11, 0.12, 0.11)),
        capsule(grid, (0.00, 1.50, 0.28), (0.05, 1.20, 0.40), 0.08, 0.065),
        capsule(grid, (0.05, 1.20, 0.40), (0.08, 0.98, 0.44), 0.065, 0.055),
        ellipsoid(grid, (0.08, 0.91, 0.45), (0.11, 0.12, 0.11)),
        ellipsoid(grid, (0.13, 0.12, -0.17), (0.22, 0.11, 0.14)),
        ellipsoid(grid, (0.13, 0.12, 0.17), (0.22, 0.11, 0.14)),
        capsule(grid, (-0.24, 2.18, -0.16), (-0.25, 2.49, -0.16), 0.030, 0.023),
    ]
    mesh = mesh_from_field(blob(grid, volumes, 0.085), grid, step)
    return finish_mesh(mesh, 9000), penny_colors


# ---------------------------------------------------------------------------
# materiali procedurali: colore e finitura, mai pixel di un'immagine


def fur_variation(x, y, z, amount=0.018):
    grain = np.sin(x * 37.0 + np.sin(y * 19.0)) * np.sin(z * 31.0 + y * 17.0)
    return 1.0 + grain * amount


def nina_colors(vertices, normals):
    x, y, z = vertices.T
    base = np.tile((0.19, 0.21, 0.24), (len(vertices), 1))
    back = np.exp(-(((x + 0.22) / 0.46) ** 2) - ((y - 1.48) / 0.95) ** 2)
    base = mix(base, (0.105, 0.12, 0.15), np.clip(back * 0.55, 0, 1))
    muzzle = np.exp(
        -(((x - 0.72) / 0.35) ** 2) - ((y - 1.99) / 0.27) ** 2 - ((z - 0.08) / 0.36) ** 2
    )
    base = mix(base, (0.86, 0.87, 0.82), np.clip(muzzle, 0, 1))
    chest = smoothstep(0.12, 0.42, x) * (1.0 - smoothstep(1.66, 2.02, y))
    chest *= 1.0 - smoothstep(0.22, 0.40, np.abs(z))
    chest *= smoothstep(0.40, 0.75, y)
    base = mix(base, (0.82, 0.84, 0.80), np.clip(chest, 0, 1))
    paws = np.exp(-(((y - 0.15) / 0.20) ** 2)) * smoothstep(0.00, 0.25, x)
    base = mix(base, (0.75, 0.77, 0.73), np.clip(paws, 0, 1))
    hands = np.exp(-(((y - 0.82) / 0.20) ** 2)) * smoothstep(0.40, 0.70, np.abs(z))
    base = mix(base, (0.70, 0.72, 0.69), np.clip(hands * 0.85, 0, 1))
    ear = smoothstep(2.58, 2.92, y) * smoothstep(0.16, 0.32, np.abs(z))
    ear *= np.clip((-np.sign(z) * normals[:, 2]) * 1.4, 0, 1)
    base = mix(base, (0.68, 0.37, 0.42), np.clip(ear, 0, 1))
    points = bind_points("nina")
    tip_center = points["tail_3"] + np.array([-0.12, 0.02, 0.0])
    tip = np.exp(
        -(((x - tip_center[0]) / 0.24) ** 2)
        - ((y - tip_center[1]) / 0.24) ** 2
        - ((z - tip_center[2]) / 0.22) ** 2
    )
    base = mix(base, (0.70, 0.72, 0.69), np.clip(tip, 0, 1))
    base *= fur_variation(x, y, z)[:, None]
    return np.clip(base, 0, 1)


def buddy_colors(vertices, normals):
    x, y, z = vertices.T
    base = np.tile((0.68, 0.46, 0.23), (len(vertices), 1))
    back = np.exp(-(((x + 0.20) / 0.48) ** 2) - ((y - 1.52) / 0.85) ** 2)
    base = mix(base, (0.48, 0.28, 0.12), np.clip(back * 0.55, 0, 1))
    muzzle = np.exp(-(((x - 0.73) / 0.38) ** 2) - ((y - 2.00) / 0.29) ** 2 - (z / 0.40) ** 2)
    base = mix(base, (0.95, 0.87, 0.70), np.clip(muzzle, 0, 1))
    cream = smoothstep(0.12, 0.44, x) * (1.0 - smoothstep(1.65, 2.00, y))
    cream *= 1.0 - smoothstep(0.24, 0.42, np.abs(z))
    cream *= smoothstep(0.36, 0.72, y)
    base = mix(base, (0.93, 0.84, 0.65), np.clip(cream, 0, 1))
    paws = np.exp(-(((y - 0.15) / 0.21) ** 2))
    base = mix(base, (0.94, 0.86, 0.69), np.clip(paws, 0, 1))
    hands = np.exp(-(((y - 0.80) / 0.22) ** 2)) * smoothstep(0.40, 0.70, np.abs(z))
    base = mix(base, (0.91, 0.81, 0.62), np.clip(hands * 0.85, 0, 1))
    ears = np.exp(-(((x + 0.01) / 0.34) ** 2) - ((y - 2.10) / 0.55) ** 2)
    ears *= smoothstep(0.32, 0.52, np.abs(z))
    base = mix(base, (0.36, 0.20, 0.10), np.clip(ears, 0, 1))
    points = bind_points("buddy")
    tail_tip = points.get("tail_3", points["tail_2"])
    tip_center = tail_tip + np.array([-0.10, 0.02, 0.0])
    tip = np.exp(
        -(((x - tip_center[0]) / 0.23) ** 2)
        - ((y - tip_center[1]) / 0.24) ** 2
        - ((z - tip_center[2]) / 0.22) ** 2
    )
    base = mix(base, (0.87, 0.75, 0.54), np.clip(tip * 0.8, 0, 1))
    base *= fur_variation(x, y, z)[:, None]
    return np.clip(base, 0, 1)


def penny_colors(vertices, normals):
    x, y, z = vertices.T
    base = np.tile((0.13, 0.30, 0.50), (len(vertices), 1))
    back = np.exp(-(((x + 0.17) / 0.34) ** 2) - ((y - 1.36) / 0.98) ** 2)
    base = mix(base, (0.075, 0.18, 0.35), np.clip(back * 0.65, 0, 1))
    belly = smoothstep(0.12, 0.32, x) * (1.0 - smoothstep(1.66, 1.94, y))
    belly *= smoothstep(0.32, 0.56, y) * (1.0 - smoothstep(0.20, 0.32, np.abs(z)))
    base = mix(base, (0.91, 0.86, 0.70), np.clip(belly, 0, 1))
    face = np.exp(-(((x - 0.30) / 0.20) ** 2) - ((y - 1.94) / 0.33) ** 2 - (z / 0.30) ** 2)
    base = mix(base, (0.84, 0.85, 0.75), np.clip(face * 0.72, 0, 1))
    cap = smoothstep(2.15, 2.30, y)
    base = mix(base, (0.10, 0.22, 0.38), np.clip(cap, 0, 1))
    band = np.exp(-(((y - 2.11) / 0.035) ** 2)) * smoothstep(0.18, 0.34, np.abs(x) + np.abs(z))
    base = mix(base, (0.84, 0.64, 0.25), np.clip(band, 0, 1))
    nib = (1.0 - smoothstep(0.12, 0.46, y)) * (1.0 - smoothstep(0.22, 0.34, np.abs(z)))
    nib *= 1.0 - smoothstep(0.24, 0.40, np.abs(x))
    base = mix(base, (0.92, 0.50, 0.17), np.clip(nib, 0, 1))
    feet = np.exp(-(((y - 0.12) / 0.14) ** 2)) * smoothstep(0.02, 0.22, x)
    base = mix(base, (0.92, 0.51, 0.19), np.clip(feet, 0, 1))
    hands = np.exp(-(((y - 0.91) / 0.18) ** 2)) * smoothstep(0.25, 0.46, np.abs(z))
    base = mix(base, (0.87, 0.52, 0.20), np.clip(hands * 0.70, 0, 1))
    clip = smoothstep(0.18, 0.30, -x) * np.exp(-(((y - 2.34) / 0.24) ** 2))
    clip *= np.exp(-(((z + 0.16) / 0.11) ** 2))
    base = mix(base, (0.82, 0.62, 0.26), np.clip(clip, 0, 1))
    base *= fur_variation(x, y, z, 0.010)[:, None]
    return np.clip(base, 0, 1)


# ---------------------------------------------------------------------------
# dettagli del viso: solidi volumetrici agganciati alle ossa


FACE_LAYOUT = {
    "nina": {
        "eyes": ((0.72, 2.20, -0.19), (0.72, 2.20, 0.35)),
        "eye_radii": (0.090, 0.135, 0.105),
        "pupil_radii": (0.043, 0.076, 0.047),
        "nose": (0.98, 2.05, 0.08),
        "mouth": (0.95, 1.80, 0.08),
    },
    "buddy": {
        "eyes": ((0.72, 2.24, -0.29), (0.72, 2.24, 0.29)),
        "eye_radii": (0.096, 0.138, 0.108),
        "pupil_radii": (0.045, 0.077, 0.049),
        "nose": (1.01, 2.05, 0.0),
        "mouth": (0.98, 1.81, 0.0),
    },
    "penny": {
        "eyes": ((0.285, 1.93, -0.085), (0.285, 1.93, 0.095)),
        "eye_radii": (0.058, 0.085, 0.054),
        "pupil_radii": (0.027, 0.041, 0.025),
        "mouth": (0.335, 1.81, 0.0),
    },
}


def face_parts(who):
    """Occhi, naso e bocca sono piccoli solidi, non immagini incollate.

    I centri coincidono con le articolazioni del modello condiviso: così
    blink, sguardo e rotazioni del capo muovono volumi reali, non adesivi.
    """
    layout = FACE_LAYOUT[who]
    landmarks = bind_points(who)
    parts = []

    def solid(center, radii, color, label, detail=2):
        return (*ellipsoid_mesh(center, radii, color, subdivisions=detail), label)

    if who in ("nina", "buddy"):
        cat = who == "nina"
        eye_color = (0.25, 0.56, 0.30) if cat else (0.24, 0.13, 0.060)
        for i, tag in enumerate(("l", "r")):
            side = -1 if i == 0 else 1
            center = tuple(landmarks[f"eye_{tag}"])
            x, y, z = center
            parts.append(solid(center, layout["eye_radii"], eye_color, f"eye_{tag}"))
            parts.append(
                solid(
                    (x + 0.070, y, z),
                    layout["pupil_radii"],
                    (0.006, 0.010, 0.012),
                    f"pupil_{tag}",
                    1,
                )
            )
            parts.append(
                solid(
                    (x + 0.104, y + 0.043, z - side * 0.010),
                    (0.020, 0.023, 0.020),
                    (0.98, 0.99, 1.0),
                    f"glint_{tag}",
                    0,
                )
            )
        nx, ny, nz = tuple(landmarks["nose"])
        parts.append(
            solid(
                (nx, ny, nz),
                (0.094, 0.068, 0.104) if cat else (0.108, 0.078, 0.116),
                (0.20, 0.070, 0.082) if cat else (0.040, 0.024, 0.022),
                "nose",
                2,
            )
        )
        mx, my, mz = tuple(landmarks["mouth"])
        parts.append(solid((mx, my, mz), (0.090, 0.026, 0.090), (0.10, 0.032, 0.036), "mouth", 1))
        if not cat:
            parts.append(
                solid(
                    (mx + 0.030, my - 0.026, mz),
                    (0.080, 0.022, 0.064),
                    (0.72, 0.26, 0.28),
                    "mouth",
                    1,
                )
            )
    else:
        for i, tag in enumerate(("l", "r")):
            side = -1 if i == 0 else 1
            center = tuple(landmarks[f"eye_{tag}"])
            x, y, z = center
            parts.append(solid(center, layout["eye_radii"], (0.018, 0.023, 0.027), f"eye_{tag}"))
            parts.append(
                solid(
                    (x + 0.050, y, z),
                    layout["pupil_radii"],
                    (0.004, 0.006, 0.008),
                    f"pupil_{tag}",
                    1,
                )
            )
            parts.append(
                solid(
                    (x + 0.070, y + 0.031, z - side * 0.008),
                    (0.014, 0.017, 0.014),
                    (1.0, 0.98, 0.90),
                    f"glint_{tag}",
                    0,
                )
            )
        mx, my, mz = tuple(landmarks["mouth"])
        parts.append(solid((mx, my, mz), (0.065, 0.024, 0.078), (0.12, 0.050, 0.045), "mouth", 1))
        star = bind_points("penny")["star"]
        star_part = star_mesh(star, outer=0.125, inner=0.058, thickness=0.085)
        colors = np.tile((0.96, 0.73, 0.23), (len(star_part.vertices), 1))
        parts.append((star_part, colors, "star"))
    return parts


def combine_parts(main, main_colors, parts):
    meshes = [main]
    colors = [main_colors]
    labels = [np.full(len(main.vertices), "body", dtype=object)]
    for part_mesh, part_colors, label in parts:
        meshes.append(part_mesh)
        colors.append(part_colors)
        labels.append(np.full(len(part_mesh.vertices), label, dtype=object))
    mesh = trimesh.util.concatenate(meshes)
    return mesh, np.vstack(colors), np.concatenate(labels)


# ---------------------------------------------------------------------------
# pelle scheletrica


BONE_CHAINS = {
    "plush_biped": [
        ["hips", "spine", "chest", "neck", "scruff", "head"],
        ["head", "ear_l"],
        ["head", "ear_r"],
        ["front_l", "fore_l", "front_l_paw"],
        ["front_r", "fore_r", "front_r_paw"],
        ["hind_l", "shin_l", "hind_l_paw"],
        ["hind_r", "shin_r", "hind_r_paw"],
        ["tail_0", "tail_1", "tail_2", "tail_3"],
    ],
    "plush_pen": [
        ["body", "head"],
        ["body", "band"],
        ["body", "cap"],
        ["body", "tip"],
        ["body", "star"],
        ["arm_l", "hand_l"],
        ["arm_r", "hand_r"],
    ],
    "pen": [["body", "head"], ["arm_l", "hand_l"], ["arm_r", "hand_r"]],
}


def bone_segments(model):
    worlds = model.world_matrices()

    def point(name):
        return np.array(transform_point(worlds[name], (0, 0, 0)), dtype=float)

    segments = {}
    for chain in BONE_CHAINS[model.kind]:
        chain = [name for name in chain if name in model.bones]
        for name in chain:
            bone = model.bones[name]
            start = point(name)
            children = [c for c in chain if model.bones[c].parent == name]
            if children:
                end = point(children[0])
            else:
                end = np.array(
                    transform_point(model.mesh_matrix(bone, worlds[name]), (0, 0, 0)),
                    dtype=float,
                )
                if np.linalg.norm(end - start) < 0.05:
                    end = start + np.array([0, -0.18, 0])
            segments[name] = (start, end)
    if "head" in model.bones and "muzzle" in model.bones:
        segments["head"] = (
            point("scruff") if "scruff" in model.bones else point("head"),
            point("muzzle"),
        )
    return segments


def point_segment_distance(points, a, b):
    ab = b - a
    denominator = float(ab @ ab)
    if denominator < 1e-9:
        return np.linalg.norm(points - a, axis=1)
    t = np.clip(((points - a) @ ab) / denominator, 0.0, 1.0)
    return np.linalg.norm(points - (a + t[:, None] * ab), axis=1)


def smooth_weights(faces, weights, iterations=4):
    edges = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    for _ in range(iterations):
        total = np.zeros_like(weights)
        count = np.zeros(len(weights), dtype=float)
        np.add.at(total, edges[:, 0], weights[edges[:, 1]])
        np.add.at(total, edges[:, 1], weights[edges[:, 0]])
        np.add.at(count, edges[:, 0], 1)
        np.add.at(count, edges[:, 1], 1)
        average = total / np.maximum(1.0, count[:, None])
        weights = weights * 0.72 + average * 0.28
        weights /= np.maximum(1e-8, weights.sum(axis=1, keepdims=True))
    return weights


def skin_weights(vertices, faces, labels, model):
    names = list(model.bones)
    index = {name: i for i, name in enumerate(names)}
    segments = bone_segments(model)
    seg_names = list(segments)
    distances = np.column_stack(
        [point_segment_distance(vertices, *segments[name]) for name in seg_names]
    )
    nearest = np.argsort(distances, axis=1)[:, :4]
    d = np.take_along_axis(distances, nearest, axis=1)
    weights = np.exp(-(d - d[:, :1]) / 0.13)
    weights /= np.maximum(1e-8, weights.sum(axis=1, keepdims=True))
    full = np.zeros((len(vertices), len(names)), dtype=float)
    rows = np.arange(len(vertices))[:, None]
    full[rows, np.array([index[n] for n in seg_names])[nearest]] = weights

    # I dettagli seguono il proprio osso: blink e sguardo restano volumetrici.
    for label in set(labels):
        if label == "body":
            continue
        target = label if label in index else ("head" if "head" in index else "body")
        selected = labels == label
        full[selected] = 0.0
        full[selected, index[target]] = 1.0
    full = smooth_weights(faces, full)
    for label in set(labels):
        if label == "body":
            continue
        target = label if label in index else ("head" if "head" in index else "body")
        selected = labels == label
        full[selected] = 0.0
        full[selected, index[target]] = 1.0
    indices = np.argsort(full, axis=1)[:, -4:][:, ::-1]
    selected = np.take_along_axis(full, indices, axis=1)
    selected /= np.maximum(1e-8, selected.sum(axis=1, keepdims=True))
    quantized = np.floor(selected * 255.0 + 0.5).astype(np.int32)
    quantized[:, 0] += 255 - quantized.sum(axis=1)
    quantized = np.clip(quantized, 0, 255).astype(np.uint8)
    return indices.astype(np.uint8), quantized, names


def write_p3d(path, header, arrays):
    raw_header = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    raw_header += b" " * ((4 - ((4 + len(raw_header)) % 4)) % 4)
    with path.open("wb") as stream:
        stream.write(b"P3D1")
        stream.write(struct.pack("<I", len(raw_header)))
        stream.write(raw_header)
        for array in arrays:
            stream.write(np.ascontiguousarray(array).tobytes())


def build_character(who):
    main, color_function = {
        "nina": nina_geometry,
        "buddy": buddy_geometry,
        "penny": penny_geometry,
    }[who]()
    normals = np.array(main.vertex_normals)
    main_colors = color_function(np.array(main.vertices), normals)
    mesh, colors, labels = combine_parts(main, main_colors, face_parts(who))
    mesh.remove_unreferenced_vertices()
    normals = np.array(mesh.vertex_normals, dtype=np.float32)
    vertices = np.array(mesh.vertices, dtype=np.float32)
    faces = np.array(mesh.faces, dtype=np.uint32)
    model = Model3D.load(who)
    model.apply(BASE_STATE)
    indices, weights, bone_names = skin_weights(vertices, faces, labels, model)
    material_name = f"plush_{who}"
    # Un materiale bianco 1×1 mantiene compatibile il vecchio caricatore:
    # il colore vero è l'attributo per vertice, non un'immagine.
    material = Image.fromarray(np.array([[[255, 255, 255, 255]]], dtype=np.uint8), "RGBA")
    uvs = np.zeros((len(vertices), 2), dtype=np.float32)
    colors = np.clip(colors, 0, 1).astype("<f4")
    OUT.mkdir(parents=True, exist_ok=True)
    material.save(OUT / f"{material_name}.png")

    face_normals = normals[faces].mean(axis=1)
    front = face_normals[:, 0] >= 0
    front_faces = faces[front].astype("<u2")
    back_faces = faces[~front].astype("<u2")
    for state in STATE_NAMES:
        header = {
            "version": 2,
            "who": who,
            "state": state,
            "source": material_name,
            "front_texture": material_name,
            "back_texture": material_name,
            "blink_texture": None,
            "reference": BASE_STATE,
            "bones": bone_names,
            "vertices": len(vertices),
            "front_triangles": len(front_faces),
            "back_triangles": len(back_faces),
            "source_size": list(material.size),
            "world_scale": 1.0,
            "kind": "continuous_plush_mesh",
            "material": "vertex_color",
            "vertex_colors": True,
            "geometry": "procedural_sdf",
            "source_image": False,
            "watertight": bool(main.is_watertight),
        }
        write_p3d(
            OUT / f"{who}_{state}.p3d",
            header,
            [
                vertices.astype("<f4"),
                normals.astype("<f4"),
                uvs.astype("<f4"),
                indices,
                weights,
                front_faces.ravel(),
                back_faces.ravel(),
                colors,
            ],
        )
    print(
        f"  {who}: {len(vertices)} vertici, {len(faces)} triangoli, "
        f"{len(bone_names)} ossa, materiale procedurale"
    )
    return len(vertices), len(faces)


def write_js_bundle():
    entries = {}
    for path in sorted(OUT.glob("*.p3d")):
        entries[path.stem] = base64.b64encode(path.read_bytes()).decode("ascii")
    payload = json.dumps(entries, separators=(",", ":"))
    JS_OUT.write_text(
        "/* Generato da tools/build_plush3d.py — non modificare. */\n"
        "window.PENNY_RIG3D_ASSET_DATA = " + payload + ";\n",
        encoding="utf-8",
    )
    print(f"Bundle web: {JS_OUT.relative_to(ROOT)} ({JS_OUT.stat().st_size / 1048576:.2f} MiB)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        missing = [
            f"{who}_{state}"
            for who in ("nina", "buddy", "penny")
            for state in STATE_NAMES
            if not (OUT / f"{who}_{state}.p3d").exists()
        ]
        if missing or not JS_OUT.exists():
            print("Asset mancanti:", ", ".join(missing))
            return 1
        print("Asset 3D continui presenti")
        return 0
    print("Costruzione peluche 3D continui…")
    for who in ("nina", "buddy", "penny"):
        build_character(who)
    write_js_bundle()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
