"""Renderer software dei peluche 3D continui.

Il modello non è una tavola e non viene scomposto in ossa disegnate: è la
stessa mesh chiusa usata dalla demo web, deformata dai pesi scheletrici e
rasterizzata triangolo per triangolo. Il modulo resta volutamente autonomo
così l'app desktop e gli strumenti di esportazione vedono gli stessi volumi.
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from typing import Dict, Optional, Sequence, Tuple

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPolygonF

from .rig3d_core import Model3D, look_at

ASSET_DIR = Path(__file__).resolve().parent / "characters" / "assets" / "models3d"
_BIND_CACHE: Dict[str, Dict[str, np.ndarray]] = {}


def _mat4(values: Sequence[float]) -> np.ndarray:
    return np.asarray(values, dtype=np.float64).reshape((4, 4)).T


def _world_matrices(model: Model3D) -> Dict[str, np.ndarray]:
    """Come rig3d_core.world_matrices, ma già in array numpy."""
    out: Dict[str, np.ndarray] = {}
    for name, matrix in model.world_matrices().items():
        out[name] = _mat4(matrix)
    return out


def _bind_inverse(who: str, reference: dict) -> Dict[str, np.ndarray]:
    key = f"{who}:{sorted(reference.items())}"
    cached = _BIND_CACHE.get(key)
    if cached is not None:
        return cached
    model = Model3D.load(who)
    model.apply(reference)
    worlds = _world_matrices(model)
    cached = {}
    for name, matrix in worlds.items():
        try:
            cached[name] = np.linalg.inv(matrix)
        except np.linalg.LinAlgError:
            cached[name] = np.eye(4)
    _BIND_CACHE[key] = cached
    return cached


class PlushMesh:
    """Una mesh P3D con palette materiale e pesi già decodificati."""

    def __init__(self, path: Path):
        self.path = Path(path)
        raw = self.path.read_bytes()
        if raw[:4] != b"P3D1":
            raise ValueError("formato peluche non valido")
        header_length = struct.unpack_from("<I", raw, 4)[0]
        self.header = json.loads(raw[8 : 8 + header_length].decode("utf-8"))
        offset = 8 + header_length
        count = int(self.header["vertices"])

        def floats(n: int) -> np.ndarray:
            nonlocal offset
            out = np.frombuffer(raw, dtype="<f4", count=n, offset=offset).copy()
            offset += n * 4
            return out

        def bytes_(n: int) -> np.ndarray:
            nonlocal offset
            out = np.frombuffer(raw, dtype=np.uint8, count=n, offset=offset).copy()
            offset += n
            return out

        def shorts(n: int) -> np.ndarray:
            nonlocal offset
            out = np.frombuffer(raw, dtype="<u2", count=n, offset=offset).copy()
            offset += n * 2
            return out

        self.positions = floats(count * 3).reshape((-1, 3))
        self.normals = floats(count * 3).reshape((-1, 3))
        self.uvs = floats(count * 2).reshape((-1, 2))
        self.bone_indices = bytes_(count * 4).reshape((-1, 4))
        self.bone_weights = bytes_(count * 4).reshape((-1, 4)).astype(np.float64) / 255.0
        front = shorts(int(self.header["front_triangles"]) * 3)
        back = shorts(int(self.header["back_triangles"]) * 3)
        self.faces = np.concatenate((front, back)).reshape((-1, 3)).astype(np.int32)
        self.bind_inverse = _bind_inverse(
            self.header["who"], dict(self.header.get("reference") or {})
        )
        if self.header.get("vertex_colors"):
            self.colors = floats(count * 3).reshape((-1, 3))
        else:
            palette_path = self.path.with_name(self.header["front_texture"] + ".png")
            image = QImage(str(palette_path)).convertToFormat(QImage.Format.Format_RGB32)
            if image.isNull():
                palette = np.full((256, 3), 0.65, dtype=np.float64)
            else:
                palette = np.array(
                    [
                        [
                            image.pixelColor(i, 0).redF(),
                            image.pixelColor(i, 0).greenF(),
                            image.pixelColor(i, 0).blueF(),
                        ]
                        for i in range(image.width())
                    ],
                    dtype=np.float64,
                )
            indices = np.clip((self.uvs[:, 0] * len(palette)).astype(np.int32), 0, len(palette) - 1)
            self.colors = palette[indices]
        self.who = self.header["who"]
        self.kind = "continuous_plush_mesh"

    def skin(self, model: Model3D) -> Tuple[np.ndarray, np.ndarray]:
        worlds = _world_matrices(model)
        matrices = np.tile(np.eye(4), (len(self.header["bones"]), 1, 1))
        for i, name in enumerate(self.header["bones"]):
            current = worlds.get(name)
            inverse = self.bind_inverse.get(name)
            if current is not None and inverse is not None:
                matrices[i] = current @ inverse
        positions = np.zeros_like(self.positions, dtype=np.float64)
        normals = np.zeros_like(self.normals, dtype=np.float64)
        source = self.positions.astype(np.float64)
        source_normals = self.normals.astype(np.float64)
        for slot in range(4):
            weight = self.bone_weights[:, slot]
            active = weight > 0.0001
            if not np.any(active):
                continue
            matrix = matrices[self.bone_indices[active, slot]]
            w = weight[active, None]
            local_p = source[active]
            local_n = source_normals[active]
            rotated_p = np.einsum("nij,nj->ni", matrix[:, :3, :3], local_p)
            rotated_n = np.einsum("nij,nj->ni", matrix[:, :3, :3], local_n)
            positions[active] += w * (rotated_p + matrix[:, :3, 3])
            normals[active] += w * rotated_n
        lengths = np.linalg.norm(normals, axis=1, keepdims=True)
        normals /= np.maximum(lengths, 1e-9)
        return positions, normals


class PlushRenderer:
    """Proietta e rasterizza la mesh continua dentro una QImage."""

    def __init__(self, who: str):
        self.who = who
        self._cache: Dict[str, Optional[PlushMesh]] = {}
        self._mesh_for_state("base")

    def _mesh_for_state(self, state: str) -> Optional[PlushMesh]:
        if state not in self._cache:
            path = ASSET_DIR / f"{self.who}_{state}.p3d"
            try:
                self._cache[state] = PlushMesh(path)
            except (OSError, ValueError, KeyError, json.JSONDecodeError):
                self._cache[state] = None
        return self._cache[state]

    def mesh_for(self, state: dict) -> Optional[PlushMesh]:
        if state.get("lifting") or state.get("falling"):
            name = "dangle"
        elif state.get("angry"):
            name = "angry"
        else:
            name = "base"
        return self._mesh_for_state(name) or self._mesh_for_state("base")

    @staticmethod
    def _project(points: np.ndarray, view: np.ndarray, focal: float, w: int, h: int):
        camera = points @ view[:3, :3].T + view[:3, 3]
        depth = np.maximum(0.08, -camera[:, 2])
        x = w * 0.5 + focal * camera[:, 0] / depth
        y = h * 0.5 - focal * camera[:, 1] / depth
        return np.column_stack((x, y)), camera

    def paint(self, painter: QPainter, model: Model3D, w: int, h: int, state: dict) -> bool:
        """Rasterizza la mesh con antialiasing per sovracampionamento.

        Disegnare i triangoli direttamente evita il costo dei tracciati con
        migliaia di sotto-percorsi; il sovracampionamento e la riduzione
        finale eliminano sia i bordi seghettati sia le cuciture interne.
        """
        if w <= 0 or h <= 0:
            return False
        requested = state.get("oversample")
        if requested is None:
            requested = 2 if state.get("export") else 3
        oversample = max(1, min(4, int(requested)))
        big = QImage(
            w * oversample,
            h * oversample,
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        big.fill(Qt.GlobalColor.transparent)
        mesh_painter = QPainter(big)
        ok = self._paint_mesh(mesh_painter, model, w * oversample, h * oversample, state)
        mesh_painter.end()
        if not ok:
            return False
        if oversample > 1:
            big = big.scaled(
                w,
                h,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        painter.save()
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.drawImage(0, 0, big)
        painter.restore()
        return True

    def _paint_mesh(self, painter: QPainter, model: Model3D, w: int, h: int, state: dict) -> bool:
        mesh = self.mesh_for(state)
        if mesh is None:
            return False
        positions, normals = mesh.skin(model)
        if not len(positions) or not len(mesh.faces):
            return False

        if state.get("camera_yaw") is not None:
            yaw = float(state.get("camera_yaw", 0.0))
            eye = (math.sin(yaw) * 7.0, 2.5, math.cos(yaw) * 7.0)
        elif state.get("moving"):
            eye = (0.25, 2.45, 7.0)
        else:
            # Tre quarti frontale: si leggono entrambi gli occhi e il volume
            # del muso; durante la corsa la camera passa al profilo.
            eye = (6.4, 2.55, 2.0)
        target = (0.12, 1.25, 0.0)
        view = _mat4(look_at(eye, target))
        focal = (h * 0.5) / math.tan(math.radians(32) * 0.5)
        projected, camera = self._project(positions, view, focal, w, h)

        cam_faces = camera[mesh.faces]
        depth = -cam_faces[:, :, 2].mean(axis=1)
        face_vectors = np.cross(
            positions[mesh.faces[:, 1]] - positions[mesh.faces[:, 0]],
            positions[mesh.faces[:, 2]] - positions[mesh.faces[:, 0]],
        )
        geometric_normals = face_vectors / np.maximum(
            np.linalg.norm(face_vectors, axis=1, keepdims=True), 1e-9
        )
        centers = positions[mesh.faces].mean(axis=1)
        to_eye = np.asarray(eye) - centers
        visible = np.einsum("ij,ij->i", geometric_normals, to_eye) > 0.0
        if not np.any(visible):
            return False

        min_xy = projected.min(axis=0)
        max_xy = projected.max(axis=0)
        width = max(1.0, float(max_xy[0] - min_xy[0]))
        height = max(1.0, float(max_xy[1] - min_xy[1]))
        lifted = bool(state.get("lifting") or state.get("falling"))
        fixed_scale = state.get("fixed_scale")
        if fixed_scale is not None:
            # Esportazione degli sprite: la scala e il centro non dipendono
            # dalla posa, quindi camminata, salto e sollevamento conservano
            # la stessa taglia fisica del personaggio.
            scale = float(fixed_scale)
            pivot = self._project(np.asarray([target], dtype=np.float64), view, focal, w, h)[0][0]
            screen = np.empty_like(projected)
            screen[:, 0] = w * 0.5 + (projected[:, 0] - pivot[0]) * scale
            screen[:, 1] = h * 0.45 + (projected[:, 1] - pivot[1]) * scale
        else:
            fit_w = max(10.0, w - 24.0 * (w / 260.0))
            fit_h = max(10.0, h - (24.0 if lifted else 30.0) * (h / 300.0))
            scale = min(1.0, fit_w / width, fit_h / height)
            midpoint = (min_xy + max_xy) * 0.5
            screen = np.empty_like(projected)
            if lifted:
                screen[:, 0] = w * 0.5 + (projected[:, 0] - midpoint[0]) * scale
                screen[:, 1] = h * 0.5 + (projected[:, 1] - midpoint[1]) * scale
            else:
                baseline = h - max(10.0 * (h / 300.0), h * 0.045)
                screen[:, 0] = w * 0.5 + (projected[:, 0] - midpoint[0]) * scale
                screen[:, 1] = baseline - (max_xy[1] - projected[:, 1]) * scale
        triangles = screen[mesh.faces]

        base_color = mesh.colors[mesh.faces].mean(axis=1)
        vertex_normals = normals[mesh.faces]
        smooth_normals = vertex_normals.mean(axis=1)
        smooth_normals /= np.maximum(np.linalg.norm(smooth_normals, axis=1, keepdims=True), 1e-9)
        light_dir = np.array([0.45, 0.80, 0.55], dtype=np.float64)
        light_dir /= np.linalg.norm(light_dir)
        diffuse = np.clip(smooth_normals @ light_dir, 0.0, 1.0)
        view_dir = to_eye / np.maximum(np.linalg.norm(to_eye, axis=1, keepdims=True), 1e-9)
        rim = np.clip(1.0 - np.abs(np.einsum("ij,ij->i", smooth_normals, view_dir)), 0.0, 1.0)
        light = 0.82 + 0.34 * diffuse + 0.12 * rim
        if self.who == "penny":
            light += 0.04
        colors = np.clip(base_color * light[:, None], 0.0, 1.0)
        if state.get("angry"):
            colors[:, 0] = np.clip(colors[:, 0] * 1.16 + 0.05, 0.0, 1.0)
            colors[:, 1] *= 0.86
            colors[:, 2] *= 0.86
        rgb = np.clip(np.rint(colors * 255.0), 0, 255).astype(np.int32)

        order = np.argsort(-depth)
        order = order[visible[order]]
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(Qt.PenStyle.NoPen)
        color_cache = {}
        for index in order:
            points = triangles[index]
            key = (int(rgb[index, 0]), int(rgb[index, 1]), int(rgb[index, 2]))
            color = color_cache.get(key)
            if color is None:
                color = QColor(key[0], key[1], key[2])
                color_cache[key] = color
            painter.setBrush(color)
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(float(points[0, 0]), float(points[0, 1])),
                        QPointF(float(points[1, 0]), float(points[1, 1])),
                        QPointF(float(points[2, 0]), float(points[2, 1])),
                    ]
                )
            )
        painter.restore()
        return True
