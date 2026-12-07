"""Visualizzazione 3D di Nina, Buddy e Penny con QPainter.

È un vero spazio volumetrico: ogni osso ha una posizione e una rotazione 3D,
le mesh vengono proiettate con prospettiva e ordinate in profondità. Quando
il personaggio si volta non viene mai ruotata una sprite piatta: si vedono
fianchi, muso, zampe e coda da ogni lato.

Il modulo importa PySide6 solo all'avvio dell'app; la matematica verificabile
sta in ``rig3d_core.py``.
"""

from __future__ import annotations

import math
import os
import time
from typing import Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)

from .rig3d_core import Model3D, look_at, transform_point

Vec3 = Tuple[float, float, float]

# Le pelli complete delle tavole originali: il modello resta 3D, ma conserva
# espressione, occhi e disegno del personaggio invece di apparire "nudo".
POSE_SKINS = {
    "nina": {"base": "nina_idle", "dangle": "nina_dangle", "angry": "nina_angry"},
    "buddy": {"base": "buddy_idle", "dangle": "buddy_dangle", "angry": "buddy_angry"},
    "penny": {"base": "penny_idle", "dangle": "penny_dangle", "angry": "penny_angry"},
}
SKIN_REFERENCE_STATE = {
    "base": {"time": 0, "yaw": -0.25, "action": "idle"},
    "dangle": {
        "time": 1050,
        "yaw": -0.25,
        "lifting": True,
        "lift_pose": "dangle",
        "lift_progress": 1.0,
    },
    "angry": {"time": 1200, "yaw": -0.25, "action": "think", "angry": True},
}
SKIN_DETAIL_BONES = frozenset(
    {
        "eye_l",
        "eye_r",
        "pupil_l",
        "pupil_r",
        "glint_l",
        "glint_r",
        "nose",
        "mouth",
    }
)


def _shade(color: Sequence[float], factor: float) -> QColor:
    r, g, b = (max(0, min(255, int(round(c * 255 * factor)))) for c in color)
    return QColor(r, g, b)


def _depth_sorted(items):
    return sorted(items, key=lambda item: item[0], reverse=True)


class Rig3DView:
    """Una finestra sul modello: stato, camera e rendering volumetrico."""

    def __init__(self, who: str):
        self.model = Model3D.load(who)
        self.who = who
        self._yaw = -0.25 if who != "penny" else -0.25
        self._last = time.monotonic()
        self._texture_images: Dict[str, Optional[QImage]] = {}
        self._texture_surfaces: Dict[tuple, QImage] = {}
        self._skin_cache: Dict[str, dict] = {}
        self._active_skin = False
        self._texture_root = os.path.join(os.path.dirname(__file__), "characters", "assets")
        # Cache dell'ultimo frame: il timer può restare reattivo senza
        # ricalcolare mesh e pelliccia quando il movimento non è cambiato.
        self._frame_image: Optional[QImage] = None
        self._frame_key = None
        # Modello peluche continuo: stessa mesh della demo, rasterizzata
        # localmente senza WebGL. Le vecchie sagome per osso restano solo
        # come riserva se gli asset non sono installati.
        self.plush = None
        try:
            from .plush_renderer import PlushRenderer

            self.plush = PlushRenderer(self.who)
        except Exception:
            self.plush = None

    def _camera(self, w: int, h: int, state: Optional[dict] = None):
        eye = (3.3, 2.6, 6.4) if self.who == "penny" else (3.4, 2.5, 6.3)
        if state and state.get("camera_yaw") is not None:
            # Orbita opzionale usata dagli strumenti di resa delle pose:
            # yaw=0 guarda il fianco, così il corpo non è in scorcio.
            yaw = float(state.get("camera_yaw", 0.0))
            distance = 7.0
            eye = (math.sin(yaw) * distance, 2.5, math.cos(yaw) * distance)
        target = (0.0, 1.20, 0.0)
        view = look_at(eye, target)
        focal = (h * 0.5) / math.tan(math.radians(32) * 0.5)
        return eye, view, focal, w * 0.5, h * 0.49

    @staticmethod
    def _cam_point(view: List[float], p: Vec3) -> Vec3:
        return transform_point(view, p)

    @staticmethod
    def _project(cam: Vec3, focal: float, cx: float, cy: float) -> Tuple[float, float, float]:
        depth = max(0.08, -cam[2])
        return cx + focal * cam[0] / depth, cy - focal * cam[1] / depth, depth

    def _sphere(self, painter, path_points, color, depth):
        xs = [p[0] for p in path_points]
        ys = [p[1] for p in path_points]
        left, right = min(xs), max(xs)
        top, bottom = min(ys), max(ys)
        if right - left < 0.2 or bottom - top < 0.2:
            return
        path = QPainterPath()
        path.moveTo(path_points[0][0], path_points[0][1])
        for x, y in path_points[1:]:
            path.lineTo(x, y)
        path.closeSubpath()
        grad = QRadialGradient(
            QPointF(left + (right - left) * 0.34, top + (bottom - top) * 0.28),
            max(right - left, bottom - top) * 0.72,
        )
        grad.setColorAt(0.0, _shade(color, 1.24))
        grad.setColorAt(0.46, _shade(color, 1.0))
        grad.setColorAt(1.0, _shade(color, 0.52))
        painter.setPen(QPen(_shade(color, 0.44), 0.65))
        painter.setBrush(QBrush(grad))
        painter.drawPath(path)

    def _solid(self, painter, points, color):
        if len(points) < 3:
            return
        poly = QPolygonF([QPointF(x, y) for x, y in points])
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        rect_top = QPointF(min(xs), min(ys))
        rect_bottom = QPointF(max(xs), max(ys))
        grad = QLinearGradient(rect_top, rect_bottom)
        grad.setColorAt(0.0, _shade(color, 1.20))
        grad.setColorAt(0.52, _shade(color, 0.96))
        grad.setColorAt(1.0, _shade(color, 0.55))
        painter.setPen(QPen(_shade(color, 0.43), 0.7))
        painter.setBrush(QBrush(grad))
        painter.drawPolygon(poly)

    @staticmethod
    def _path(points) -> QPainterPath:
        path = QPainterPath()
        path.moveTo(points[0][0], points[0][1])
        for x, y in points[1:]:
            path.lineTo(x, y)
        path.closeSubpath()
        return path

    @staticmethod
    def _skin_name(state: dict) -> str:
        if state.get("angry"):
            return "angry"
        if state.get("lifting") or state.get("falling"):
            return "dangle"
        return "base"

    def _skin_for(self, name: str) -> dict:
        """Ritaglio normalizzato di ogni osso nella tavola completa."""
        cached = self._skin_cache.get(name)
        if cached is not None:
            return cached
        source = POSE_SKINS.get(self.who, POSE_SKINS["buddy"])[name]
        ref_state = dict(SKIN_REFERENCE_STATE.get(name, SKIN_REFERENCE_STATE["base"]))
        model = Model3D.load(self.who)
        model.apply(ref_state)
        worlds = model.world_matrices()
        w, h = 360, 400
        _eye, view, focal, cx, cy = self._camera(w, h, ref_state)
        bounds = {}
        min_x = min_y = float("inf")
        max_x = max_y = float("-inf")
        for bone in model.bones.values():
            if not bone.shape or not bone.color:
                continue
            matrix = model.mesh_matrix(bone, worlds[bone.name])
            _center, points = self._mesh_points(matrix, view, focal, cx, cy, bone.shape)
            if not points:
                continue
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            box = (min(xs), min(ys), max(xs), max(ys))
            bounds[bone.name] = box
            min_x = min(min_x, box[0])
            min_y = min(min_y, box[1])
            max_x = max(max_x, box[2])
            max_y = max(max_y, box[3])
        width = max(1e-6, max_x - min_x)
        height = max(1e-6, max_y - min_y)
        rects = {}
        for bone_name, (x0, y0, x1, y1) in bounds.items():
            rw = (x1 - x0) / width
            rh = (y1 - y0) / height
            px = max(0.002, rw * 0.025)
            py = max(0.002, rh * 0.025)
            rects[bone_name] = [
                max(0.0, min(1.0, (x0 - min_x) / width - px)),
                max(0.0, min(1.0, (y0 - min_y) / height - py)),
                max(0.0, min(1.0, (x1 - min_x) / width + px)),
                max(0.0, min(1.0, (y1 - min_y) / height + py)),
            ]
        skin = {
            "source": source,
            "rects": rects,
            "fur": 0 if self.who == "penny" else 1,
            "tint": 0,
            "skin": True,
        }
        self._skin_cache[name] = skin
        return skin

    def _apply_skin(self, state: dict) -> bool:
        """Attiva la pelle originale solo quando il file è disponibile."""
        skin = self._skin_for(self._skin_name(state))
        active = self._texture_image({"source": skin["source"]}) is not None
        for bone in self.model.bones.values():
            bone.texture = bone.base_texture
            bone.skin = None
            if active and bone.name in skin["rects"]:
                bone.skin = {
                    "source": skin["source"],
                    "rect": skin["rects"][bone.name],
                    "fur": skin["fur"],
                    "tint": 0,
                    "skin": True,
                }
        self._active_skin = active
        return active

    def _texture_image(self, desc: Optional[dict]) -> Optional[QImage]:
        """Pelle originale del personaggio, caricata una sola volta."""
        if not desc or not desc.get("source"):
            return None
        key = str(desc["source"])
        if key in self._texture_images:
            return self._texture_images[key]
        path = os.path.join(self._texture_root, key + ".png")
        image = QImage(path) if os.path.exists(path) else QImage()
        if not image.isNull():
            image = image.convertToFormat(QImage.Format.Format_ARGB32)
        self._texture_images[key] = None if image.isNull() else image
        return self._texture_images[key]

    def _surface_image(self, desc: dict, color: Sequence[float], image: QImage, source: QRectF):
        """Prepara la pelle originale conservandone colori e trasparenza.

        Il colore anatomico resta solo sotto le parti trasparenti del
        ritaglio; sopra restano i pixel disegnati negli originali, con i
        loro ciuffi e le loro venature. La luce 3D viene aggiunta dopo.
        """
        if not desc.get("tint", 1):
            return image, source
        key = (
            desc.get("source"),
            tuple(round(float(c), 4) for c in color),
            tuple(round(float(v), 4) for v in desc.get("rect", ())),
        )
        cached = self._texture_surfaces.get(key)
        if cached is not None:
            return cached, QRectF(0, 0, cached.width(), cached.height())
        crop = image.copy(source.toRect())
        base = QImage(crop.size(), QImage.Format.Format_ARGB32)
        base.fill(_shade(color, 1.0))
        painter = QPainter(base)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setOpacity(0.96)
        painter.drawImage(0, 0, crop)
        painter.end()
        self._texture_surfaces[key] = base
        return base, QRectF(0, 0, base.width(), base.height())

    def _fur_edge(self, painter, points, bone, strength: float) -> None:
        """Piccoli ciuffi sul profilo: il volume resta, il pelo si vede."""
        if strength <= 0 or len(points) < 4:
            return
        cx = sum(p[0] for p in points) / len(points)
        cy = sum(p[1] for p in points) / len(points)
        painter.save()
        painter.setRenderHint(painter.RenderHint.Antialiasing, True)
        seed = sum(ord(c) for c in bone.name) * 0.37
        for i in range(0, len(points), 2):
            x, y = points[i]
            nx, ny = points[(i + 1) % len(points)]
            dx, dy = nx - x, ny - y
            if dx * dx + dy * dy < 4.0:
                continue
            rx, ry = x - cx, y - cy
            length = math.hypot(rx, ry)
            if length < 0.5:
                continue
            wave = 0.5 + 0.5 * math.sin(seed + i * 2.17)
            reach = (0.8 + 1.7 * wave) * strength
            pen = QPen(_shade(bone.color or (0.6, 0.5, 0.4), 1.10 + wave * 0.12), 0.62)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(
                QPointF(x, y), QPointF(x + rx / length * reach, y + ry / length * reach)
            )
        painter.restore()

    def _paint_mesh(self, painter, bone, points) -> None:
        if bone.shape == "sphere":
            self._sphere(painter, points, bone.color, 0.0)
        else:
            self._solid(painter, points, bone.color)
        desc = bone.texture
        image = self._texture_image(desc)
        using_skin = False
        if bone.skin:
            skin_image = self._texture_image(bone.skin)
            if skin_image is not None:
                desc = bone.skin
                image = skin_image
                using_skin = True
        if image is None or len(points) < 3:
            return
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        left, right = min(xs), max(xs)
        top, bottom = min(ys), max(ys)
        if right - left < 1 or bottom - top < 1:
            return
        rect = desc.get("rect") or [0, 0, 1, 1]
        source = QRectF(
            float(rect[0]) * image.width(),
            float(rect[1]) * image.height(),
            max(1.0, (float(rect[2]) - float(rect[0])) * image.width()),
            max(1.0, (float(rect[3]) - float(rect[1])) * image.height()),
        )
        target = QRectF(left, top, right - left, bottom - top)
        image, source = self._surface_image(desc, bone.color or (0.6, 0.5, 0.4), image, source)
        path = self._path(points)
        painter.save()
        painter.setClipPath(path)
        painter.setOpacity(1.0 if using_skin else (0.96 if desc.get("tint", 1) else 0.90))
        painter.drawImage(target, image, source)
        painter.setOpacity(1.0)
        # La stessa luce morbida della mesh, sopra la texture: il pelo non
        # sembra incollato e gli occhi restano lucidi e volumetrici.
        if bone.shape == "sphere":
            shade = QRadialGradient(
                QPointF(left + (right - left) * 0.34, top + (bottom - top) * 0.28),
                max(right - left, bottom - top) * 0.72,
            )
            shade.setColorAt(0.0, QColor(255, 255, 255, 28))
            shade.setColorAt(0.50, QColor(255, 255, 255, 0))
            shade.setColorAt(1.0, QColor(20, 14, 10, 92))
        else:
            shade = QLinearGradient(QPointF(left, top), QPointF(right, bottom))
            shade.setColorAt(0.0, QColor(255, 255, 255, 24))
            shade.setColorAt(0.55, QColor(255, 255, 255, 0))
            shade.setColorAt(1.0, QColor(20, 14, 10, 88))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(shade))
        painter.drawPath(path)
        painter.restore()
        self._fur_edge(painter, points, bone, float(desc.get("fur", 0)))

    def _mesh_points(self, matrix, view, focal, cx, cy, shape):
        """Punti proiettati di sfera/cilindro/cono; niente sprite piatte."""
        ring = []
        if shape == "sphere":
            # Ellissoide dalla proiezione dei tre assi: mantiene volume e
            # orientamento anche quando l'osso ruota verso la camera.
            center = self._project(
                self._cam_point(view, transform_point(matrix, (0, 0, 0))), focal, cx, cy
            )
            axes = []
            for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
                wp = transform_point(matrix, axis)
                cp = self._cam_point(view, wp)
                axes.append(cp)
            origin = self._cam_point(view, transform_point(matrix, (0, 0, 0)))
            vectors = []
            depth = max(0.08, -origin[2])
            for cp in axes:
                vx, vy, vz = cp[0] - origin[0], cp[1] - origin[1], cp[2] - origin[2]
                vectors.append(
                    (
                        focal * (vx * depth - origin[0] * vz) / (depth * depth),
                        -focal * (vy * depth - origin[1] * vz) / (depth * depth),
                    )
                )
            a = sum(v[0] * v[0] for v in vectors)
            b = sum(v[0] * v[1] for v in vectors)
            d = sum(v[1] * v[1] for v in vectors)
            # Cholesky della covarianza: il cerchio unitario diventa ellisse.
            if a <= 1e-8:
                return center, []
            l00 = math.sqrt(a)
            l10 = b / l00
            rem = max(0.0, d - l10 * l10)
            l11 = math.sqrt(rem) if rem > 1e-10 else 0.0001
            points = []
            for i in range(40):
                ang = i / 40 * math.tau
                u, v = math.cos(ang), math.sin(ang)
                points.append((center[0] + l00 * u, center[1] + l10 * u + l11 * v))
            return center, points

        if shape == "cylinder":
            for y in (-0.5, 0.5):
                for i in range(24):
                    a = i / 24 * math.tau
                    ring.append((math.cos(a), y, math.sin(a)))
        elif shape == "cone":
            ring.append((0, 0.5, 0))
            for i in range(24):
                a = i / 24 * math.tau
                ring.append((math.cos(a), -0.5, math.sin(a)))
        else:
            ring = [(0, 0, 0)]
        projected = []
        for point in ring:
            cam = self._cam_point(view, transform_point(matrix, point))
            projected.append(self._project(cam, focal, cx, cy))
        center = self._project(
            self._cam_point(view, transform_point(matrix, (0, 0, 0))), focal, cx, cy
        )
        return center, self._hull(projected)

    @staticmethod
    def _hull(points: Sequence[Tuple[float, float, float]]):
        """Inviluppo convesso 2D dei vertici proiettati (silhouette piena)."""
        pts = sorted(set((round(p[0], 3), round(p[1], 3)) for p in points))
        if len(pts) <= 2:
            return pts

        def cross(o, a, b):
            return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

        lower = []
        for p in pts:
            while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
                lower.pop()
            lower.append(p)
        upper = []
        for p in reversed(pts):
            while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
                upper.pop()
            upper.append(p)
        return lower[:-1] + upper[:-1]

    def _frame_cache_key(self, state: dict, w: int, h: int, dpr: float) -> tuple:
        action = str(state.get("action", "idle"))
        active = bool(
            state.get("moving")
            or state.get("lifting")
            or state.get("falling")
            or action in ("dance", "jump", "groom", "happy")
        )
        if active:
            time_step = 33
        elif state.get("sleeping") or action == "sleep":
            time_step = 250
        elif state.get("reduced"):
            time_step = 500
        else:
            time_step = 100
        time_key = int(float(state.get("time", 0.0)) // time_step)

        def q(name: str, step: float) -> int:
            return int(round(float(state.get(name, 0.0)) / step))

        return (
            w,
            h,
            round(dpr, 2),
            action,
            time_key,
            q("gaze", 0.05),
            q("speed", 5.0),
            q("lift_progress", 0.04),
            q("lean", 0.02),
            round(self._yaw, 3),
            q("camera_yaw", 0.01),
            bool(state.get("held")),
            bool(state.get("moving")),
            bool(state.get("lifting")),
            bool(state.get("falling")),
            bool(state.get("sleeping")),
            bool(state.get("happy")),
            bool(state.get("reacting")),
            bool(state.get("angry")),
            bool(state.get("turning")),
            bool(state.get("reduced")),
            str(state.get("lift_pose", "")),
        )

    def paint(self, painter, w: int, h: int, state: dict):
        if w <= 0 or h <= 0:
            return
        now = time.monotonic()
        dt = min(0.05, max(0.001, now - self._last))
        self._last = now
        state = dict(state)
        target = float(state.get("yaw", -0.25))
        delta = math.atan2(math.sin(target - self._yaw), math.cos(target - self._yaw))
        self._yaw += delta * (1.0 - math.exp(-dt * 9.0))
        if abs(delta) > 0.03:
            state["turning"] = True
        state["yaw"] = self._yaw
        state.setdefault("time", now * 1000.0)

        dpr = 1.0
        device = painter.device()
        if device is not None and hasattr(device, "devicePixelRatioF"):
            dpr = float(device.devicePixelRatioF())
        key = self._frame_cache_key(state, w, h, dpr)
        if key == self._frame_key and self._frame_image is not None:
            painter.drawImage(0, 0, self._frame_image)
            return

        target_painter = painter
        size = (max(1, int(round(w * dpr))), max(1, int(round(h * dpr))))
        if self._frame_image is None or self._frame_image.size().toTuple() != size:
            self._frame_image = QImage(size[0], size[1], QImage.Format.Format_ARGB32_Premultiplied)
        # QImage appena creata non è inizializzata: azzera sempre il frame,
        # altrimenti il primo fotogramma può contenere pixel residui.
        self._frame_image.fill(Qt.GlobalColor.transparent)
        self._frame_image.setDevicePixelRatio(dpr)
        painter = QPainter(self._frame_image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # QPainter applica già il devicePixelRatio della QImage: una seconda
        # scala renderebbe il modello 2× o 3× troppo grande sugli schermi
        # HiDPI, tagliandolo contro il bordo della finestra.
        self.model.apply(state)
        if self.plush is not None and self.plush.paint(painter, self.model, w, h, state):
            painter.end()
            self._frame_key = key
            target_painter.drawImage(0, 0, self._frame_image)
            return
        self._apply_skin(state)
        worlds = self.model.world_matrices()
        eye, view, focal, cx, cy = self._camera(w, h, state)
        # Il pavimento resta fermo: salti e sollevamenti non vengono
        # "appiccicati" al bordo della finestra.
        origin_cam = self._cam_point(view, (0, 0, 0))
        ground_depth = max(0.08, -origin_cam[2])
        ground_y = h - 16
        cy = ground_y + focal * origin_cam[1] / ground_depth
        draw_list = []
        for bone in self.model.bones.values():
            if not bone.shape or not bone.color:
                continue
            if self._active_skin and bone.name in SKIN_DETAIL_BONES:
                continue
            matrix = self.model.mesh_matrix(bone, worlds[bone.name])
            center, points = self._mesh_points(matrix, view, focal, cx, cy, bone.shape)
            if points:
                draw_list.append((center[2], bone, points))
        # Centra il volume e, solo se serve, lo riduce: mai tagli a testa,
        # orecchie o coda quando si volta. Il pavimento non si muove.
        all_points = [p for _, _, points in draw_list for p in points]
        if all_points:
            min_x = min(p[0] for p in all_points)
            max_x = max(p[0] for p in all_points)
            min_y = min(p[1] for p in all_points)
            max_y = max(p[1] for p in all_points)
            scale = min(1.0, (w - 18) / max(1.0, max_x - min_x), (h - 18) / max(1.0, max_y - min_y))
            if state.get("lifting") and "scruff" in worlds:
                # Il mouse tiene la collottola: quel punto resta fermo in
                # alto e il cucciolo pende da lì, con testa e zampe in basso.
                grip_world = transform_point(worlds["scruff"], (0, 0, 0))
                grip = self._project(self._cam_point(view, grip_world), focal, cx, cy)
                half_span = max(1.0, grip[0] - min_x, max_x - grip[0])
                below = max(1.0, max_y - grip[1])
                above = max(1.0, grip[1] - min_y)
                scale = min(scale, (w * 0.5 - 9) / half_span, (h - 20) / below, 10.0 / above)
                adjusted = []
                for depth, bone, points in draw_list:
                    moved = [
                        (w * 0.5 + (x - grip[0]) * scale, 12.0 + (y - grip[1]) * scale)
                        for x, y in points
                    ]
                    adjusted.append((depth, bone, moved))
            elif state.get("falling"):
                # In caduta non c'è più una presa: il volume resta intero.
                mid_x = (min_x + max_x) * 0.5
                mid_y = (min_y + max_y) * 0.5
                adjusted = [
                    (
                        depth,
                        bone,
                        [
                            (w * 0.5 + (x - mid_x) * scale, h * 0.5 + (y - mid_y) * scale)
                            for x, y in points
                        ],
                    )
                    for depth, bone, points in draw_list
                ]
            else:
                dx = w * 0.5 - (min_x + max_x) * 0.5
                adjusted = []
                for depth, bone, points in draw_list:
                    moved = []
                    for x, y in points:
                        moved.append(
                            (
                                w * 0.5 + (x + dx - w * 0.5) * scale,
                                ground_y + (y - ground_y) * scale,
                            )
                        )
                    adjusted.append((depth, bone, moved))
            draw_list = adjusted
        painter.save()
        painter.setRenderHint(painter.RenderHint.Antialiasing, True)
        for depth, bone, points in _depth_sorted(draw_list):
            self._paint_mesh(painter, bone, points)
        painter.restore()
        painter.end()
        self._frame_key = key
        target_painter.drawImage(0, 0, self._frame_image)
