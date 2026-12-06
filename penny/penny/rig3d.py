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
import time
from typing import Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QRadialGradient
from PySide6.QtGui import QBrush, QPen, QPolygonF

from .rig3d_core import Model3D, look_at, multiply, transform_point

Vec3 = Tuple[float, float, float]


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
        grad = QRadialGradient(QPointF(left + (right - left) * 0.34,
                                       top + (bottom - top) * 0.28),
                               max(right - left, bottom - top) * 0.72)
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

    def _mesh_points(self, matrix, view, focal, cx, cy, shape):
        """Punti proiettati di sfera/cilindro/cono; niente sprite piatte."""
        ring = []
        if shape == "sphere":
            # Ellissoide dalla proiezione dei tre assi: mantiene volume e
            # orientamento anche quando l'osso ruota verso la camera.
            center = self._project(self._cam_point(view, transform_point(matrix, (0, 0, 0))),
                                   focal, cx, cy)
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
                vectors.append((focal * (vx * depth - origin[0] * vz) / (depth * depth),
                                -focal * (vy * depth - origin[1] * vz) / (depth * depth)))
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
                points.append((center[0] + l00 * u,
                               center[1] + l10 * u + l11 * v))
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
        center = self._project(self._cam_point(view, transform_point(matrix, (0, 0, 0))),
                               focal, cx, cy)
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

    def paint(self, painter, w: int, h: int, state: dict):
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
        self.model.apply(state)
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
            matrix = self.model.mesh_matrix(bone, worlds[bone.name])
            center, points = self._mesh_points(matrix, view, focal, cx, cy,
                                               bone.shape)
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
            scale = min(1.0, (w - 18) / max(1.0, max_x - min_x),
                        (h - 18) / max(1.0, max_y - min_y))
            dx = w * 0.5 - (min_x + max_x) * 0.5
            adjusted = []
            for depth, bone, points in draw_list:
                moved = []
                for x, y in points:
                    moved.append((w * 0.5 + (x + dx - w * 0.5) * scale,
                                  ground_y + (y - ground_y) * scale))
                adjusted.append((depth, bone, moved))
            if state.get("lifting") or state.get("falling"):
                # Sospeso non c'è un pavimento sotto le zampe: centra il
                # volume verticale, altrimenti coda e arti escono dal basso.
                ys = [y for _, _, points in adjusted for _, y in points]
                dy = h * 0.5 - (min(ys) + max(ys)) * 0.5
                adjusted = [(depth, bone, [(x, y + dy) for x, y in points])
                            for depth, bone, points in adjusted]
            draw_list = adjusted
        painter.save()
        painter.setRenderHint(painter.RenderHint.Antialiasing, True)
        for depth, bone, points in _depth_sorted(draw_list):
            if bone.shape == "sphere":
                self._sphere(painter, points, bone.color, depth)
            else:
                self._solid(painter, points, bone.color)
        painter.restore()
