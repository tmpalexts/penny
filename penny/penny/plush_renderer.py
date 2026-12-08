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
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPolygonF, QTransform

from .rig3d_core import Model3D, look_at, rotation_y, state_asset_for

ASSET_DIR = Path(__file__).resolve().parent / "characters" / "assets" / "models3d"
_BIND_CACHE: Dict[str, Dict[str, np.ndarray]] = {}
# Queste mesh sono già modellate sulla posa originale: lo scheletro conserva
# il movimento globale, ma non deve distorcere di nuovo il disegno.
STATIC_STATE_MESHES = {
    "angry",
    "blink",
    "happy",
    "sad",
    "thinking",
    "sleep",
    "walk1",
    "walk2",
    "walk3",
    "groom",
    "rear",
    "play",
    "doodle",
    "laugh",
    "dance",
    "belly",
}


def _mat4(values: Sequence[float]) -> np.ndarray:
    return np.asarray(values, dtype=np.float64).reshape((4, 4)).T


def _world_matrices(model: Model3D) -> Dict[str, np.ndarray]:
    """Come rig3d_core.world_matrices, ma già in array numpy."""
    out: Dict[str, np.ndarray] = {}
    for name, matrix in model.world_matrices().items():
        out[name] = _mat4(matrix)
    return out


def _bind_inverse(who: str, reference: dict, state: str = "") -> Dict[str, np.ndarray]:
    key = f"{who}:{state}:{sorted(reference.items())}"
    cached = _BIND_CACHE.get(key)
    if cached is not None:
        return cached
    model = Model3D.load(who)
    model.apply(reference)
    # La mesh è memorizzata nella posa completa della tavola, rollio
    # compreso: il bind deve essere esattamente quello della costruzione.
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
        self.front_faces = front.reshape((-1, 3)).astype(np.int32)
        self.back_faces = back.reshape((-1, 3)).astype(np.int32)
        self.faces = np.concatenate((self.front_faces, self.back_faces)).astype(np.int32)
        self.has_vertex_colors = bool(self.header.get("vertex_colors"))
        if self.has_vertex_colors:
            self.colors = floats(count * 3).reshape((-1, 3))
        else:
            self.colors = None
        if self.header.get("orthographic_uvs"):
            self.ortho_uvs = floats(count * 2).reshape((-1, 2))
        else:
            self.ortho_uvs = self.uvs
        self.face_texture = np.concatenate(
            (
                np.zeros(len(self.front_faces), dtype=np.int8),
                np.ones(len(self.back_faces), dtype=np.int8),
            )
        )
        self.state = str(self.header.get("state") or "base")
        self.bind_inverse = _bind_inverse(
            self.header["who"],
            dict(self.header.get("reference") or {}),
            self.state,
        )
        self.front_texture_name = str(self.header.get("front_texture") or "")
        self.back_texture_name = str(self.header.get("back_texture") or "")
        self.blink_texture_name = str(self.header.get("blink_texture") or "")
        self._textures: Dict[str, Optional[QImage]] = {}
        self.who = self.header["who"]
        self.kind = str(self.header.get("kind") or "continuous_plush_mesh")
        self.static_pose = bool(self.header.get("static_pose"))

    def texture(self, name: str) -> Optional[QImage]:
        """Pelle originale associata alla mesh (fronte, retro o blink)."""
        if not name:
            return None
        if name not in self._textures:
            path = self.path.with_name(name + ".png")
            if not path.exists():
                path = self.path.parent.parent / (name + ".png")
            image = QImage(str(path))
            if image.isNull():
                self._textures[name] = None
            else:
                self._textures[name] = image.convertToFormat(
                    QImage.Format.Format_ARGB32_Premultiplied
                )
        return self._textures[name]

    def blink_active(self, state: dict) -> bool:
        if self.state != "base" or not self.blink_texture_name:
            return False
        t = float(state.get("time", 0.0)) / 1000.0
        offset = 0.7 if self.who == "penny" else (0.3 if self.who == "nina" else 1.8)
        q = (t + offset) % 4.7
        blink = 1.0 if q < 4.38 or q > 4.60 else max(0.08, abs((q - 4.49) / 0.11))
        return bool(
            state.get("sleeping")
            or state.get("action") == "sleep"
            or (not state.get("reduced") and blink < 0.985)
        )

    def textures_for(self, state: dict) -> Tuple[Optional[QImage], Optional[QImage]]:
        front_name = self.front_texture_name
        if self.blink_active(state):
            front_name = self.blink_texture_name
        return self.texture(front_name), self.texture(self.back_texture_name)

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
        self._pose_models: Dict[str, Model3D] = {}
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
        name = state_asset_for(self.who, state)
        return self._mesh_for_state(name) or self._mesh_for_state("base")

    def _model_for_mesh(self, mesh: PlushMesh, model: Model3D, state: dict) -> Model3D:
        """Blocca le pose statiche sulla tavola che le ha generate.

        Conserva soltanto posizione e orientamento globali del pet: il
        movimento sulla scrivania, il bob e il trascinamento restano vivi,
        mentre occhi, zampe e silhouette non vengono deformati lontano dal
        disegno originale. Riposo e penzolamento restano dinamici.
        """
        if mesh.state not in STATIC_STATE_MESHES and not mesh.static_pose:
            return model
        canonical = self._pose_models.get(mesh.state)
        if canonical is None:
            canonical = Model3D.load(self.who)
            self._pose_models[mesh.state] = canonical
        reference = dict(mesh.header.get("reference") or {})
        canonical.apply(reference)
        canonical.root.p = list(model.root.p)
        # Le varianti laterali di presa/caduta conservano il volume della
        # mesh, ma devono reagire all'inclinazione: senza questo termine
        # ``fall_left`` e ``fall_right`` uscirebbero identici.
        canonical.root.r = (
            canonical.root.r[0],
            canonical.root.r[1],
            canonical.root.r[2] + float(state.get("lean", 0.0)) * 0.35,
        )
        # La mesh contiene già postura e rollio della tavola.  Lo yaw del
        # pet è una rotazione globale applicata alla posa completa: non va
        # ricomposta con il rollio dentro gli angoli di Eulero del root.
        ref_yaw = float(reference.get("yaw", 0.0))
        current_yaw = float(state.get("yaw", model.root.r[1]))
        canonical.pre_transform = rotation_y(current_yaw - ref_yaw)
        return canonical

    @staticmethod
    def _project(points: np.ndarray, view: np.ndarray, focal: float, w: int, h: int):
        camera = points @ view[:3, :3].T + view[:3, 3]
        depth = np.maximum(0.08, -camera[:, 2])
        # Le tavole originali guardano verso destra; l'asse orizzontale
        # della camera va quindi letto nello stesso verso del disegno.
        x = w * 0.5 - focal * camera[:, 0] / depth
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
        mesh_state = dict(state)
        mesh_state["_oversample"] = oversample
        ok = self._paint_mesh(mesh_painter, model, w * oversample, h * oversample, mesh_state)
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
        positions, normals = mesh.skin(self._model_for_mesh(mesh, model, state))
        if not len(positions) or not len(mesh.faces):
            return False

        if state.get("camera_yaw") is not None:
            yaw = float(state.get("camera_yaw", 0.0))
            eye = (math.sin(yaw) * 6.4, 2.5, math.cos(yaw) * 6.4)
        else:
            # La tavola della camminata è già disegnata di profilo: spostare
            # la camera sul fianco la guarderebbe di taglio e la ridurrebbe
            # a una striscia. Idle e movimento condividono quindi la stessa
            # inquadratura; cambia la mesh, non l'orientamento della scena.
            eye = (6.4, 2.50, 0.0)
        target = (0.12, 1.25, 0.0)
        view = _mat4(look_at(eye, target))
        focal = (h * 0.5) / math.tan(math.radians(32) * 0.5)
        projected, camera = self._project(positions, view, focal, w, h)
        # Le tavole originali sono disegni frontali, non fotografie con
        # prospettiva. Mantenere la stessa proiezione anche nell'app evita
        # che muso, guance e zampe cambino proporzione quando il pet si
        # muove: il volume resta 3D, ma la sua silhouette non si gonfia o si
        # schiaccia per la sola distanza dalla camera.
        orthographic = bool(state.get("export") and state.get("fixed_scale") is not None)
        if not orthographic and state.get("fixed_scale") is None:
            projected = np.column_stack(
                (
                    w * 0.5 - focal * camera[:, 0],
                    h * 0.5 - focal * camera[:, 1],
                )
            )
        if orthographic:
            world_scale = max(1e-6, float(mesh.header.get("world_scale") or 1.0))
            pixel_scale = float(state.get("_oversample", 1)) / world_scale
            projected = np.column_stack(
                (
                    w * 0.5 - camera[:, 0] * pixel_scale,
                    h * 0.5 - camera[:, 1] * pixel_scale,
                )
            )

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
        # La mesh è chiusa: le facce rivolte dalla parte opposta alla
        # camera non devono trasparire nei vuoti della pelle (zampe, coda,
        # baffi), altrimenti il retro sporca il disegno originale.
        visible = np.einsum("ij,ij->i", geometric_normals, to_eye) > 0.0
        if not np.any(visible):
            return False

        min_xy = projected.min(axis=0)
        max_xy = projected.max(axis=0)
        width = max(1.0, float(max_xy[0] - min_xy[0]))
        height = max(1.0, float(max_xy[1] - min_xy[1]))
        lifted = bool(state.get("lifting") or state.get("falling"))
        fixed_scale = state.get("fixed_scale")
        if orthographic:
            # La mesh è costruita in unità-mondo derivate dai pixel della
            # tavola originale: qui il rapporto è esattamente 1 pixel = 1
            # unità di texture, senza ritagli o ricampionamenti arbitrari.
            screen = projected
        elif fixed_scale is not None:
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
        order = np.argsort(-depth)
        order = order[visible[order]]
        if mesh.colors is None:
            # La pelle frontale deve chiudere sopra il retro: il depth sort
            # da solo può alternare i due strati sui bordi trasparenti e
            # sporcare il disegno originale con il pelo della schiena.
            texture_order = mesh.face_texture[order]
            order = np.concatenate((order[texture_order == 1], order[texture_order == 0]))
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(Qt.PenStyle.NoPen)
        if mesh.colors is None:
            front_texture, back_texture = mesh.textures_for(state)
            textures = (front_texture, back_texture)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            for index in order:
                texture = textures[int(mesh.face_texture[index])]
                if texture is None:
                    continue
                points = triangles[index]
                polygon = QPolygonF(
                    [
                        QPointF(float(points[0, 0]), float(points[0, 1])),
                        QPointF(float(points[1, 0]), float(points[1, 1])),
                        QPointF(float(points[2, 0]), float(points[2, 1])),
                    ]
                )
                uv_source = mesh.ortho_uvs if orthographic else mesh.uvs
                uv = uv_source[mesh.faces[index]]
                source = np.column_stack(
                    (
                        uv[:, 0] * (texture.width() - 1),
                        (1.0 - uv[:, 1]) * (texture.height() - 1),
                    )
                )
                transform = self._texture_transform(source, points)
                if transform is None:
                    continue
                brush = QBrush(texture)
                brush.setTransform(transform)
                painter.setBrush(brush)
                painter.drawPolygon(polygon)
            if state.get("angry"):
                painter.save()
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
                painter.fillRect(0, 0, w, h, QColor(255, 70, 45, 58))
                painter.restore()
            painter.restore()
            return True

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

    @staticmethod
    def _texture_transform(source: np.ndarray, destination: np.ndarray) -> Optional[QTransform]:
        """Mappa affine dei tre vertici UV sul triangolo proiettato."""
        matrix = np.column_stack((source, np.ones(3)))
        if abs(float(np.linalg.det(matrix))) < 1e-8:
            return None
        coeff = np.linalg.solve(matrix, destination)
        return QTransform(
            float(coeff[0, 0]),
            float(coeff[1, 0]),
            float(coeff[0, 1]),
            float(coeff[1, 1]),
            float(coeff[2, 0]),
            float(coeff[2, 1]),
        )
