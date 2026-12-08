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
ORIGINALS = ASSETS / "original"
JS_OUT = ROOT / "penny" / "rig3d_assets.js"
sys.path.insert(0, str(ROOT / "penny"))

from original_sources import original_name  # noqa: E402

from penny.rig3d_core import Model3D, transform_point  # noqa: E402

TEXTURE_PAD = 8

# Ogni stato ha una propria superficie chiusa ricavata dalla tavola originale
# corrispondente. Non si deforma più il solo disegno di riposo fino a fargli
# assumere pose che non gli appartengono: camminata, sonno, espressioni e
# giochi conservano silhouette, occhi e dettagli originali, pur restando
# volumi 3D deformabili. La scala mondo→pixel è invece comune a tutte le
# pose, così il personaggio non si rimpicciolisce quando si mette a quattro
# zampe o si sdraia.
STATE_REFS = {
    "base": {"time": 1000, "yaw": 0.0, "action": "idle"},
    "happy": {"time": 1200, "yaw": 0.0, "action": "idle", "happy": True, "reacting": True},
    "sad": {"time": 1200, "yaw": 0.0, "action": "sad", "sad": True},
    "thinking": {"time": 1000, "yaw": 0.0, "action": "think"},
    "sleep": {"time": 1000, "yaw": 0.0, "action": "sleep", "sleeping": True},
    "walk1": {"time": 100, "yaw": 0.0, "action": "walk", "moving": True, "speed": 92},
    "walk2": {"time": 310, "yaw": 0.0, "action": "walk", "moving": True, "speed": 92},
    "walk3": {"time": 520, "yaw": 0.0, "action": "walk", "moving": True, "speed": 92},
    "groom": {"time": 1450, "yaw": 0.0, "action": "groom"},
    "rear": {"time": 700, "yaw": 0.0, "action": "rear"},
    "play": {"time": 600, "yaw": 0.0, "action": "play"},
    "doodle": {"time": 900, "yaw": 0.0, "action": "play"},
    "dangle": {
        "time": 1050,
        "yaw": 0.0,
        "lifting": True,
        "lift_pose": "dangle",
        "lift_progress": 1,
    },
    "angry": {"time": 1200, "yaw": 0.0, "action": "think", "angry": True},
    "laugh": {"time": 900, "yaw": 0.0, "action": "laugh"},
    "dance": {"time": 900, "yaw": 0.0, "action": "dance"},
    "belly": {"time": 900, "yaw": 0.0, "action": "belly"},
}
STATE_SUFFIX = {
    "base": "idle",
    "happy": "happy",
    "sad": "sad",
    "thinking": "thinking",
    "sleep": "sleep",
    "walk1": "walk1",
    "walk2": "walk2",
    "walk3": "walk3",
    "groom": "groom",
    "rear": "rear",
    "play": "play",
    "doodle": "doodle",
    "dangle": "dangle",
    "angry": "angry",
    "laugh": "laugh",
    "dance": "dance",
    "belly": "belly",
}
STATES = {}
for _state, _ref in STATE_REFS.items():
    _sources = {who: f"{who}_{STATE_SUFFIX[_state]}" for who in ("nina", "buddy", "penny")}
    STATES[_state] = {"ref": _ref, "source": _sources}
# Stati senza una tavola dedicata usano una posa originale pulita e vicina.
# Il movimento resta quello di STATE_REFS: cambia solo la pelle, mai con
# tavole generate o già renderizzate (era quel ciclo a rovinare i pet).
for _state in STATES:
    STATES[_state]["original"] = {
        who: original_name(who, _state) for who in ("nina", "buddy", "penny")
    }
# Penny usa ``doodle`` per il gioco: la mesh ``play`` non viene pubblicata
# come doppione. Lo stato resta nel motore, ma non produce un secondo asset.
SKIP_STATES = {("penny", "play")}
DETAIL_STATES = {
    "base",
    "dangle",
    "angry",
    "happy",
    "sad",
    "thinking",
    "sleep",
    "laugh",
    "dance",
    "belly",
}
# Sul pinguino, più sottile, un passo più fitto conserva meglio contorni di
# braccia, occhi e cappuccio. Le pose più ampie (sonno, penzolamento,
# base, tristezza) restano più pulite con il passo generale.
PENNY_FINE_STATES = {"happy", "thinking", "doodle", "angry", "laugh", "dance", "belly"}
_SHARED_SCALE: dict[str, float] = {}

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


def original_texture(name: str) -> Image.Image:
    """Apre una tavola originale, mai uno sprite 3D già renderizzato.

    Le pose generate finiscono in ``assets/`` e non devono rientrare nella
    build come sorgenti: era proprio quel ciclo a far perdere progressivamente
    la texture originale dei personaggi.
    """
    path = ORIGINALS / f"{name}.png"
    if not path.exists():
        raise FileNotFoundError(f"texture originale mancante: {path}")
    return Image.open(path).convert("RGBA")


def state_original(who: str, state_name: str) -> str:
    spec = STATES[state_name]
    return spec.get("original", {}).get(who, spec["source"][who])


def shared_world_scale(who: str) -> float:
    """Rapporto pixel→mondo unico per tutte le pose di un personaggio.

    Le tavole originali hanno la stessa scala di disegno: una camminata non
    deve rimpicciolire il pet solo perché lo scheletro, in quella posa, è
    più basso. Il riferimento è quindi sempre la tavola e il modello di
    riposo, mai il bounding box della singola posa.
    """
    cached = _SHARED_SCALE.get(who)
    if cached is not None:
        return cached
    image = np.array(original_texture(f"{who}_idle"))
    ys, _xs = np.where(image[:, :, 3] >= 16)
    source_height = max(1.0, float(ys.max() - ys.min()))
    model = reference_model(who, STATES["base"]["ref"])
    lo, hi = reference_bounds(model)
    cached = max(0.2, float(hi[1] - lo[1])) / source_height
    _SHARED_SCALE[who] = cached
    return cached


def component_clean(mask: np.ndarray, minimum: int = 6) -> np.ndarray:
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


def smoothstep(edge0, edge1, value):
    t = np.clip((value - edge0) / max(1e-8, edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def finish_mesh(mesh, target_faces=12500):
    """Leviga e alleggerisce il solido senza aprire la pelle.

    La decimazione può lasciare pochi triangoli duplicati o non-manifold:
    vengono rimossi prima di richiudere i microfori. Ogni passaggio è
    accettato soltanto se il volume resta chiuso; le componenti disegnate
    staccate (per esempio il braccio del doodle) non vengono eliminate.
    """

    def drop_specks(source):
        parts = source.split(only_watertight=False)
        if len(parts) <= 1:
            return source
        keep = [part for part in parts if len(part.faces) >= 8]
        if not keep:
            return source
        if len(keep) == 1:
            return keep[0]
        return trimesh.util.concatenate(keep)

    def clean_surface(source):
        source = drop_specks(source)
        source.remove_unreferenced_vertices()
        broken = trimesh.repair.broken_faces(source)
        if len(broken):
            source.update_faces(np.setdiff1d(np.arange(len(source.faces)), broken))
            source.remove_unreferenced_vertices()
        for _ in range(5):
            trimesh.repair.fill_holes(source)
            trimesh.repair.fix_normals(source)
            source.remove_unreferenced_vertices()
            if source.is_watertight:
                break
        return drop_specks(source)

    def voxel_remesh(source, grid=160):
        # Su una mesh molto densa la voxelizzazione diretta può esaurire la
        # memoria: prima si riduce il numero di triangoli, poi si richiude.
        if len(source.faces) > 40000:
            source = source.simplify_quadric_decimation(face_count=40000)
            source = drop_specks(source)
        extent = max(0.2, float(max(source.extents)))
        pitch = max(0.012, min(0.035, extent / float(grid)))
        voxels = source.voxelized(pitch).fill()
        closed = trimesh.voxel.ops.matrix_to_marching_cubes(voxels.matrix, pitch=pitch)
        closed.apply_translation(voxels.transform[:3, 3])
        trimesh.smoothing.filter_taubin(closed, lamb=0.46, nu=-0.50, iterations=3)
        return clean_surface(closed)

    trimesh.smoothing.filter_taubin(mesh, lamb=0.46, nu=-0.50, iterations=3)
    candidate = clean_surface(mesh)
    if not candidate.is_watertight:
        candidate = voxel_remesh(candidate)
    counts = list(range(60000, target_faces, -2500)) + [target_faces]
    for count in counts:
        if count >= len(candidate.faces):
            continue
        reduced = candidate.simplify_quadric_decimation(face_count=count)
        reduced = clean_surface(reduced)
        if reduced.is_watertight:
            candidate = reduced
        if len(candidate.faces) <= target_faces:
            break
    if len(candidate.faces) > target_faces * 1.4:
        remeshed = voxel_remesh(candidate)
        for count in counts:
            if count >= len(remeshed.faces):
                continue
            reduced = remeshed.simplify_quadric_decimation(face_count=count)
            reduced = clean_surface(reduced)
            if reduced.is_watertight:
                remeshed = reduced
            if len(remeshed.faces) <= target_faces:
                break
        if remeshed.is_watertight:
            candidate = remeshed
    # Il formato P3D usa indici unsigned short: oltre 65535 vertici la
    # scrittura avvolgerebbe gli indici e corromperebbe silenziosamente la
    # mesh.  Se la decimazione non riesce, si ripiega su una griglia voxel
    # progressivamente più rada invece di pubblicare un file non valido.
    if len(candidate.vertices) > 60000:
        for grid in (96, 72, 56, 44):
            coarser = voxel_remesh(candidate, grid=grid)
            if coarser.is_watertight and len(coarser.vertices) < len(candidate.vertices):
                candidate = coarser
            if len(candidate.vertices) <= 60000:
                break
    trimesh.repair.fix_normals(candidate)
    return candidate


# Le tavole originali non sono tutte disegnate dalla stessa parte.  Una
# camminata è un profilo, una dormita è sdraiata, il retro è visto da dietro:
# trattarle tutte come un quadro verticale davanti alla camera produceva il
# classico "peluche di cartone".  Qui la silhouette viene invece proiettata
# sul piano della vista originale e lo spessore arriva dall'anatomia dello
# scheletro, già atteggiato nella posa della tavola.
PROJECTION_BY_STATE = {
    "base": "front",
    "happy": "front",
    "sad": "front",
    "thinking": "front",
    "dangle": "front",
    "groom": "front",
    "play": "front",
    "doodle": "front",
    "laugh": "front",
    "dance": "front",
    "belly": "front",
    "walk1": "side",
    "walk2": "side",
    "walk3": "side",
    "sleep": "side",
    "rear": "back",
    "angry": "front",
}


def _turn_vector(vector: np.ndarray, yaw: float) -> np.ndarray:
    """Ruota un asse attorno a Y come ``rotation_y`` del rig."""
    c, s = math.cos(yaw), math.sin(yaw)
    x, y, z = (float(v) for v in vector)
    return np.array([c * x + s * z, y, -s * x + c * z])


def projection_for(who: str, state_name: str) -> dict:
    """Assi della vista originale, orientati verso la camera canonica.

    Le tavole non sono tutte disegnate dallo stesso lato.  La geometria e lo
    scheletro vengono ruotati insieme di ``asset_yaw`` in modo che la vista
    scelta dall'illustratore guardi +X, cioè la camera del renderer desktop e
    web a yaw zero.  A runtime il pet può così voltarsi davvero senza che una
    camminata di profilo diventi una lamina o una posa rear mostri il muso.
    """
    kind = PROJECTION_BY_STATE.get(state_name, "front")
    if kind == "side":
        # Nei disegni di profilo il muso può puntare a destra o a sinistra.
        # L'asse U della tavola resta però sempre il «destro» dell'immagine:
        # ruotarlo insieme alla testa specchiava camminate e sonno nel
        # renderer, che mostra +Z a destra.  Lo scheletro viene invece
        # orientato in modo che il muso coincida con il disegno.
        head_left = who == "nina" and state_name == "sleep"
        return {
            "kind": kind,
            "asset_yaw": math.pi / 2 if head_left else -math.pi / 2,
            "u": np.array([0.0, 0.0, 1.0]),
            "v": np.array([0.0, 1.0, 0.0]),
            "normal": np.array([1.0, 0.0, 0.0]),
        }
    if kind == "back":
        u_axis = np.array([0.0, 0.0, -1.0])
        normal = np.array([-1.0, 0.0, 0.0])
        asset_yaw = math.pi
    else:
        u_axis = np.array([0.0, 0.0, 1.0])
        normal = np.array([1.0, 0.0, 0.0])
        asset_yaw = 0.0
    return {
        "kind": kind,
        "asset_yaw": asset_yaw,
        "u": _turn_vector(u_axis, asset_yaw),
        "v": np.array([0.0, 1.0, 0.0]),
        "normal": _turn_vector(normal, asset_yaw),
    }


def reference_for_geometry(who: str, state_name: str) -> Model3D:
    """Scheletro canonico nella posa e nell'orientamento della tavola."""
    ref = dict(STATES[state_name]["ref"])
    ref["yaw"] = projection_for(who, state_name)["asset_yaw"]
    model = Model3D.load(who)
    model.apply(ref)
    if state_name == "sleep" and who == "penny":
        # La tavola di Penny addormentata è orizzontale: anche lo scheletro
        # deve esserlo, altrimenti la silhouette e l'anatomia si separano.
        model.root.r = (0.0, 0.0, -math.pi / 2)
    return model


def _mat4_np(values) -> np.ndarray:
    return np.asarray(values, dtype=np.float64).reshape((4, 4)).T


def _smooth_min(a, b, radius=0.07):
    h = np.clip(0.5 + 0.5 * (b - a) / max(radius, 1e-6), 0.0, 1.0)
    return b * (1.0 - h) + a * h - radius * h * (1.0 - h)


def _primitive_field(points: np.ndarray, model: Model3D) -> np.ndarray:
    """Unione morbida dei solidi anatomici dello scheletro."""
    worlds = model.world_matrices()
    field = np.full(points.shape[:-1], 10.0, dtype=np.float32)
    for bone in model.bones.values():
        if not bone.shape:
            continue
        matrix = _mat4_np(model.mesh_matrix(bone, worlds[bone.name]))
        try:
            inverse = np.linalg.inv(matrix)
        except np.linalg.LinAlgError:
            continue
        local = points @ inverse[:3, :3].T + inverse[:3, 3]
        scale = max(1e-5, float(min(bone.ms)))
        x, y, z = local[..., 0], local[..., 1], local[..., 2]
        if bone.shape == "sphere":
            value = (np.sqrt(x * x + y * y + z * z) - 1.0) * scale
        elif bone.shape == "cylinder":
            radial = np.hypot(x, z) - 1.0
            axial = np.abs(y) - 0.5
            value = (
                np.minimum(np.maximum(radial, axial), 0.0)
                + np.hypot(np.maximum(radial, 0.0), np.maximum(axial, 0.0))
            ) * scale
        else:  # cono: base in basso, punta in alto, come unit_points()
            radial = np.hypot(x, z) - np.clip(0.5 - y, 0.0, 1.0)
            axial = np.abs(y) - 0.5
            value = (
                np.minimum(np.maximum(radial, axial), 0.0)
                + np.hypot(np.maximum(radial, 0.0), np.maximum(axial, 0.0))
            ) * scale
        field = _smooth_min(field, value.astype(np.float32), 0.055)
    return field


def make_geometry(who: str, state_name: str, source: str, spacing: float):
    """Vero volume chiuso, registrato sulla tavola originale della posa.

    La silhouette resta quella disegnata, ma il piano di proiezione segue la
    vista del disegno (fronte, profilo o retro).  Lo spessore non è una
    estrusione costante: viene integrato dai solidi anatomici dello scheletro
    e si chiude a cupola sul contorno.  Così orecchie, zampe e coda restano
    dettagli del disegno, mentre il corpo ruota con un volume credibile.
    """
    image = original_texture(state_original(who, state_name))
    rgba = np.array(image)
    h, w = rgba.shape[:2]
    mask = component_clean(rgba[:, :, 3] >= 16)
    # La silhouette di costruzione segue il disegno senza chiudere gli
    # spazi fra braccia e corpo: sul pinguino, più sottile, una dilatazione
    # ampia riempiva quei vuoti e il volume perdeva il contorno originale.
    if who == "penny":
        dilation = 2 if state_name in {"dangle", "doodle"} else (1 if state_name == "sleep" else 0)
    else:
        dilation = 3
    volume_mask = ndimage.binary_dilation(mask, iterations=dilation)
    labels, count = ndimage.label(mask)
    if count > 1:
        sizes = np.bincount(labels.ravel())
        for label in range(1, count + 1):
            if sizes[label] >= 600:
                continue
            component = labels == label
            if ndimage.distance_transform_edt(component).max() <= 4.0:
                volume_mask |= ndimage.binary_dilation(component, iterations=4)

    spec = projection_for(who, state_name)
    model = reference_for_geometry(who, state_name)
    lo, hi = reference_bounds(model)
    u_axis, v_axis, normal = spec["u"], spec["v"], spec["normal"]
    corners = np.array(
        [[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])],
        dtype=float,
    )
    u_corners = corners @ u_axis
    v_corners = corners @ v_axis
    n_corners = corners @ normal
    u_lo, u_hi = float(u_corners.min()), float(u_corners.max())
    v_lo = float(v_corners.min())
    n_lo, n_hi = float(n_corners.min()), float(n_corners.max())
    u_center = (u_lo + u_hi) * 0.5
    n_center = (n_lo + n_hi) * 0.5

    ys, xs = np.where(rgba[:, :, 3] >= 16)
    src_min_y, src_max_y = float(ys.min()), float(ys.max())
    src_min_x, src_max_x = float(xs.min()), float(xs.max())
    src_cx = (src_min_x + src_max_x) * 0.5
    # Una sola scala mondo→pixel per tutte le pose: la tavola della
    # camminata non deve rimpicciolire il pet rispetto al riposo.  La
    # silhouette resta quella originale; l'anatomia guida lo spessore, non
    # la taglia complessiva del disegno.
    scale = shared_world_scale(who)
    v_bottom = v_lo

    pad = 5
    padded = np.pad(volume_mask, pad)
    inside = ndimage.gaussian_filter(
        ndimage.distance_transform_edt(padded).astype(np.float32), 0.65
    )
    outside = ndimage.distance_transform_edt(~padded).astype(np.float32)
    pixel_step = max(2.2, min(5.0, float(spacing)))
    rows = np.arange(-pad, h + pad, pixel_step, dtype=np.float32)[::-1]
    cols = np.arange(-pad, w + pad, pixel_step, dtype=np.float32)
    rr, cc = np.meshgrid(rows + pad, cols + pad, indexing="ij")
    sample_in = ndimage.map_coordinates(inside, [rr, cc], order=1, mode="constant", cval=0)
    sample_out = ndimage.map_coordinates(outside, [rr, cc], order=1, mode="constant", cval=0)
    alpha = ndimage.map_coordinates(
        padded.astype(np.float32), [rr, cc], order=1, mode="constant", cval=0
    )
    sample_in *= smoothstep(0.05, 0.45, alpha)
    sample_out = np.maximum(sample_out, 1.0 - alpha)
    silhouette = (sample_out - sample_in) * scale

    # Coordinata verticale e orizzontale mondo dei campioni.
    world_v = v_bottom + (src_max_y - rows) * scale
    world_u = u_center + (cols - src_cx) * scale
    dv = float(abs(world_v[1] - world_v[0]))
    du = float(abs(world_u[1] - world_u[0]))
    dd = max(0.012, min(0.026, scale * 0.65))
    n_extent = max(0.35, n_hi - n_lo)
    offsets = np.arange(-n_extent * 0.65, n_extent * 0.65 + dd, dd, dtype=np.float32)
    depth_coords = n_center + offsets
    U, V = np.meshgrid(world_u, world_v, indexing="xy")
    D, VV, UU = np.meshgrid(depth_coords, world_v, world_u, indexing="ij")
    points = UU[..., None] * u_axis + VV[..., None] * v_axis + D[..., None] * normal
    anatomical = _primitive_field(points.reshape(-1, 3), model).reshape(D.shape)
    # Sezione anatomica: si integra il volume lungo il raggio della vista.
    # Il baricentro evita che ogni colonna resti centrata sullo stesso piano.
    occupancy = np.clip(0.5 - anatomical / max(0.018, dd * 1.4), 0.0, 1.0)
    mass = occupancy.sum(axis=0) * dd
    weight = occupancy.sum(axis=0)
    center = np.full(U.shape, n_center, dtype=np.float32)
    np.divide(
        (occupancy * D).sum(axis=0),
        np.maximum(weight, 1e-6),
        out=center,
        where=weight > 1e-5,
    )
    # Raggio locale della silhouette: sul bordo la cupola si chiude, al
    # centro raggiunge lo spessore anatomico. Le appendici non presenti
    # nello scheletro ricevono comunque un volume morbido, mai una lamina.
    ri = np.clip(np.rint(rr).astype(np.int64), 0, inside.shape[0] - 1)
    ci = np.clip(np.rint(cc).astype(np.int64), 0, inside.shape[1] - 1)
    ridge = (inside >= ndimage.maximum_filter(inside, size=9) - 1e-4) & (inside > 0.8)
    if np.any(ridge):
        _, nearest = ndimage.distance_transform_edt(~ridge, return_indices=True)
        radius_map = np.maximum(inside[nearest[0], nearest[1]], 1.0)
        radius = radius_map[ri, ci]
        section = np.clip(sample_in / np.maximum(radius, 1e-4), 0.0, 1.0)
        dome = np.sqrt(np.maximum(0.0, 2.0 * section - section * section))
        fallback_half = np.maximum(0.012, radius * scale * 0.55) * dome
    else:
        dome = np.clip(sample_in * scale / 0.12, 0.0, 1.0)
        fallback_half = np.maximum(0.012, sample_in * scale * 0.55) * dome
    anatomical_half = np.clip(mass * 0.5, 0.0, 0.85)
    half = np.where(
        mass > 0.035,
        np.maximum(anatomical_half * dome, 0.012),
        np.maximum(fallback_half, 0.012),
    )
    half = ndimage.gaussian_filter(half.astype(np.float32), 0.55)
    center = ndimage.gaussian_filter(center.astype(np.float32), 0.55)
    q = (D - center[None, :, :]) / np.maximum(half[None, :, :], 1e-4)
    section_field = (q * q - 1.0) * np.maximum(half[None, :, :], dd * 0.5)
    field = np.maximum(silhouette[None, :, :], section_field)
    field = ndimage.gaussian_filter(field.astype(np.float32), 0.48)
    vertices, faces, _normals, _ = measure.marching_cubes(field, level=0.0, spacing=(dd, dv, du))
    d_coord = float(offsets[0]) + vertices[:, 0]
    v_coord = float(world_v[0]) + vertices[:, 1]
    u_coord = float(world_u[0]) + vertices[:, 2]
    world_vertices = (
        u_coord[:, None] * u_axis + v_coord[:, None] * v_axis + d_coord[:, None] * normal
    )
    mesh = trimesh.Trimesh(vertices=world_vertices, faces=faces, process=True)
    target_faces = 12500 if state_name in DETAIL_STATES else 8500
    mesh = finish_mesh(mesh, target_faces)
    vertices = np.asarray(mesh.vertices, dtype=float)

    # UV ortografiche: seguono la vista della tavola, non la camera.  La
    # texture resta incollata al volume mentre il pet ruota.
    uv_u = vertices @ u_axis
    uv_v = vertices @ v_axis
    px = src_cx + (uv_u - u_center) / scale
    py = src_max_y - (uv_v - v_bottom) / scale
    uv = np.column_stack([px / max(1, w - 1), 1.0 - py / max(1, h - 1)])

    mesh.fix_normals()
    face_normals = np.asarray(mesh.face_normals)
    faces = np.asarray(mesh.faces, dtype=np.int64)
    facing = face_normals @ normal
    near = facing >= 0.30
    front_faces = faces[near]
    back_faces = faces[~near]
    normals = np.array(mesh.vertex_normals, dtype=np.float64)
    return {
        "mesh": mesh,
        "uv": uv,
        "normals": normals,
        "front_faces": front_faces,
        "back_faces": back_faces,
        "front_count": len(front_faces),
        "back_count": len(back_faces),
        "rim_count": 0,
        "source_size": (w, h),
        "scale": scale,
        "src_bbox": (src_min_x, src_min_y, src_max_x, src_max_y),
        "ref_lo": lo,
        "ref_hi": hi,
        "ref_cz": n_center,
        "world_bottom": v_bottom,
        "u_axis": u_axis,
        "v_axis": v_axis,
        "normal": normal,
        "u_center": u_center,
        "projection": spec["kind"],
        "mask": mask,
    }


def bone_segments(model: Model3D) -> list[tuple[str, np.ndarray, np.ndarray]]:
    """Segmenti anatomici: il peso segue articolazioni reali, non il caso."""
    worlds = model.world_matrices()
    chains = CHAINS["pen" if model.kind.endswith("pen") else "quadruped"]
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
    scale = geo["scale"]
    src_min_x, _src_min_y, src_max_x, src_max_y = geo["src_bbox"]
    src_cx = (src_min_x + src_max_x) * 0.5
    world_bottom = geo["world_bottom"]

    def project(name: str) -> tuple[float, float] | None:
        if name not in model.bones:
            return None
        p = np.array(transform_point(worlds[name], (0, 0, 0)), dtype=float)
        u = float(p @ geo["u_axis"])
        v = float(p @ geo["v_axis"])
        x = src_cx + (u - geo["u_center"]) / scale
        y = src_max_y - (v - world_bottom) / scale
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
    image = original_texture(state_original(who, state_name))
    rgba = np.array(image)
    if geo.get("projection") == "side":
        # Nel profilo la stessa tavola chiude entrambi i fianchi: la faccia
        # non va cancellata, altrimenti il lato lontano diventa una macchia.
        return image
    model = reference_for_geometry(who, state_name)
    mask = face_mask_from_model(model, geo, source_size)
    bgr = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2BGR)
    repaired = cv2.inpaint(bgr, mask, 5, cv2.INPAINT_TELEA)
    rgb = cv2.cvtColor(repaired, cv2.COLOR_BGR2RGB)
    out = np.dstack([rgb, rgba[:, :, 3]])
    return Image.fromarray(out, "RGBA")


def close_alpha_holes(image: Image.Image) -> Image.Image:
    """Chiude i micro-vuoti lasciati dal ricampionamento delle pelli."""
    rgba = np.array(image.convert("RGBA"))
    solid = rgba[:, :, 3] > 16
    holes = ndimage.binary_fill_holes(solid) & ~solid
    if holes.any():
        bgr = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2BGR)
        repaired = cv2.inpaint(bgr, holes.astype(np.uint8) * 255, 5, cv2.INPAINT_TELEA)
        rgb = cv2.cvtColor(repaired, cv2.COLOR_BGR2RGB)
        rgba[:, :, :3][holes] = rgb[holes]
        rgba[:, :, 3][holes] = 255
    rgba[rgba[:, :, 3] <= 2, :3] = 0
    return Image.fromarray(rgba, "RGBA")


def aligned_blink(who: str) -> Image.Image:
    base = original_texture(f"{who}_idle")
    blink = original_texture(f"{who}_blink")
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
    return close_alpha_holes(canvas)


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


def pad_texture(image: Image.Image, pad: int = TEXTURE_PAD) -> Image.Image:
    """Aggiunge un bordo trasparente: il volume non campiona mai il wrap."""
    image = image.convert("RGBA")
    out = Image.new("RGBA", (image.width + pad * 2, image.height + pad * 2), (0, 0, 0, 0))
    out.alpha_composite(image, (pad, pad))
    return out


def state_available(who: str, state_name: str) -> bool:
    if (who, state_name) in SKIP_STATES:
        return False
    source = STATES[state_name]["source"].get(who)
    if not source:
        return False
    try:
        return (ORIGINALS / f"{state_original(who, state_name)}.png").exists()
    except KeyError:
        return False


def build_asset(who: str, state_name: str, spacing: float) -> dict:
    spec = STATES[state_name]
    source = spec["source"][who]
    geo = make_geometry(who, state_name, source, spacing)
    mesh = geo["mesh"]
    model = reference_for_geometry(who, state_name)
    indices, weights, bone_names = skin_weights(mesh, model)
    vertices = np.array(mesh.vertices, dtype="<f4")
    if len(vertices) > 65535:
        raise RuntimeError(
            f"{who}/{state_name}: {len(vertices)} vertici non rappresentabili "
            "dagli indici P3D a 16 bit"
        )
    normals = np.array(geo["normals"], dtype="<f4")
    uv = np.array(geo["uv"], dtype="<f4")
    source_w, source_h = geo["source_size"]
    uv[:, 0] = (uv[:, 0] * (source_w - 1) + TEXTURE_PAD) / (source_w + TEXTURE_PAD * 2 - 1)
    uv[:, 1] = (uv[:, 1] * (source_h - 1) + TEXTURE_PAD) / (source_h + TEXTURE_PAD * 2 - 1)
    front_faces = geo["front_faces"].astype("<u2")
    back_faces = geo["back_faces"].astype("<u2")

    original = original_texture(state_original(who, state_name))
    derived = make_back_texture(who, state_name, source, geo, geo["source_size"])
    kind = geo["projection"]
    OUT.mkdir(parents=True, exist_ok=True)
    if kind == "side":
        # Un profilo disegnato descrive entrambi i fianchi: il lato lontano
        # è la stessa pelle vista in verso opposto, non una toppa di pelo.
        # Anche qui il nome ``_back`` viene rigenerato e referenziato, così
        # non può sopravvivere una pelle posteriore di una build precedente.
        front_name, back_name = source, f"{source}_back"
        front_image = back_image = original
    else:
        front_name, back_name = source, f"{source}_back"
        front_image, back_image = original, derived
    # Fronte e retro vengono sempre riscritti: una build precedente può
    # aver lasciato una pelle posteriore obsoleta con alpha eroso.  Anche
    # nelle viste di profilo, dove il P3D usa la stessa texture su entrambi
    # i lati, teniamo aggiornata la copia ``_back`` pubblicata.
    pad_texture(front_image).save(OUT / f"{front_name}.png")
    pad_texture(back_image).save(OUT / f"{back_name}.png")
    # Le UV sono già ortografiche e solidali alla tavola: il renderer web e
    # quello desktop devono usare esattamente la stessa coordinata.
    ortho_uv = uv.copy()
    header = {
        "version": 2,
        "who": who,
        "state": state_name,
        "source": source,
        # Nome della tavola disegnata davvero usata come pelle. Per gli
        # stati senza disegno dedicato ``source`` resta il nome pubblicato,
        # mentre questo campo conserva la provenienza canonica.
        "original_source": state_original(who, state_name),
        "front_texture": front_name,
        "back_texture": back_name,
        "blink_texture": f"{who}_blink_aligned" if state_name == "base" else None,
        "reference": spec["ref"],
        "bones": bone_names,
        "vertices": len(vertices),
        "front_triangles": len(front_faces),
        "back_triangles": len(back_faces),
        "source_size": geo["source_size"],
        "world_scale": geo["scale"],
        "kind": "continuous_plush_mesh",
        "material": "original_texture",
        "vertex_colors": False,
        "source_image": True,
        "geometry": "anatomical_volume_from_original_view",
        "projection": kind,
        "watertight": bool(mesh.is_watertight),
        "orthographic_uvs": True,
    }
    write_p3d(
        OUT / f"{who}_{state_name}.p3d",
        header,
        [
            vertices,
            normals,
            uv,
            indices,
            weights,
            front_faces.ravel(),
            back_faces.ravel(),
            ortho_uv.astype("<f4"),
        ],
    )
    print(
        f"  {who}/{state_name}: {len(vertices)} vertici, "
        f"{len(front_faces) + len(back_faces)} triangoli, "
        f"{len(bone_names)} ossa"
    )
    return header


def _bundle_text(entries: dict, label: str) -> str:
    # Niente URI data: sono buffer binari, decodificati una sola volta.
    payload = json.dumps(entries, separators=(",", ":"))
    return (
        f"/* Generato da tools/build_3d_assets.py ({label}) — non modificare. */\n"
        "window.PENNY_RIG3D_ASSET_DATA = Object.assign("
        "window.PENNY_RIG3D_ASSET_DATA || {}, " + payload + ");\n"
    )


def write_js_bundle() -> None:
    entries = {}
    for path in sorted(OUT.glob("*.p3d")):
        entries[path.stem] = base64.b64encode(path.read_bytes()).decode("ascii")
    JS_OUT.write_text(_bundle_text(entries, "completo"), encoding="utf-8")
    size = JS_OUT.stat().st_size / 1024 / 1024
    print(f"Bundle web: {JS_OUT.relative_to(ROOT)} ({size:.2f} MiB)")
    # Su mobile il caricamento iniziale riguarda solo il personaggio attivo:
    # i bundle separati vengono richiesti da motion.html quando servono.
    for who in ("nina", "buddy", "penny"):
        part = {key: value for key, value in entries.items() if key.startswith(who + "_")}
        dest = JS_OUT.with_name(f"rig3d_assets_{who}.js")
        dest.write_text(_bundle_text(part, who), encoding="utf-8")
        print(f"  {dest.relative_to(ROOT)} ({dest.stat().st_size / 1024 / 1024:.2f} MiB)")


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
        from import_gltf_assets import STATE_CLIPS

        all_states = set(STATES) | set(STATE_CLIPS)
        missing = [
            f"{w}_{s}"
            for w in ("nina", "buddy", "penny")
            for s in all_states
            if (
                (w in ("nina", "buddy") and s in STATE_CLIPS)
                or (w == "penny" and s in STATES and state_available(w, s))
            )
            and not (OUT / f"{w}_{s}.p3d").exists()
        ]
        if missing or not JS_OUT.exists():
            print("Asset mancanti:", ", ".join(missing + [str(JS_OUT)]))
            return 1
        print("Asset 3D presenti")
        return 0
    print("Costruzione modelli 3D continui…")
    OUT.mkdir(parents=True, exist_ok=True)
    # Niente residui di build precedenti: la pubblicazione copia tutti i
    # PNG e il bundle tutti i P3D di questa cartella, quindi una pelle
    # ``_back`` orfana con buchi o una posa non più disponibile finirebbe
    # comunque sul sito.
    for pattern in ("*.png", "*.p3d"):
        for stale in OUT.glob(pattern):
            stale.unlink()
    # Nina e Buddy hanno come unica sorgente i GLB forniti: non esiste più un
    # fallback alle vecchie tavole 2D.  Se un modello manca la build si
    # interrompe, invece di ripubblicare silenziosamente immagini superate.
    from import_gltf_assets import build_character

    for who in ("nina", "buddy"):
        source = ROOT / "assets_src" / "models" / f"{who.capitalize()}_corpo_coda.glb"
        if not source.exists():
            raise FileNotFoundError(f"Modello 3D fornito mancante: {source}")
        print(f"Modello fornito per {who}: {source.name}")
        build_character(who, STATES)
    # Penny non ha un GLB allegato: conserva la propria tavola originale.
    for who in ("penny",):
        pad_texture(aligned_blink(who)).save(OUT / f"{who}_blink_aligned.png")
        for state_name in STATES:
            if state_available(who, state_name):
                spacing = args.spacing
                if state_name in PENNY_FINE_STATES:
                    spacing = min(spacing, 2.2)
                build_asset(who, state_name, spacing)
    write_js_bundle()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
