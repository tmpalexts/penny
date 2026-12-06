#!/usr/bin/env python3
"""Renderizza pose di sollevamento corrette dal modello 3D.

Le immagini non sono più sprite in piedi ruotate: zampe, coda e braccia
vengono dal modello volumetrico nella posa richiesta. Servono come riserva
quando WebGL non è disponibile e per l'app desktop.

Uso: python3 tools/build_poses.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "penny"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from penny.rig3d import Rig3DView  # noqa: E402

ASSETS = ROOT / "penny" / "penny" / "characters" / "assets"

# Le immagini di riserva nascono dal vero modello 3D, con una telecamera
# laterale (niente scorcio) e un progresso coerente con la fase del gesto.
# Il set è volutamente più ricco: presa, distacco, risalita, varianti laterali,
# penzolamento, braccio e caduta non condividono la stessa immagine.
POSES = {
    "grab": {
        "time": 80,
        "yaw": -0.10,
        "lifting": True,
        "lift_pose": "grab",
        "lift_progress": 0.0,
        "camera_yaw": 0.0,
    },
    "lift": {
        "time": 220,
        "yaw": -0.25,
        "lifting": True,
        "lift_pose": "lift",
        "lift_progress": 0.18,
        "camera_yaw": 0.0,
    },
    "lift_left": {
        "time": 220,
        "yaw": -0.36,
        "lifting": True,
        "lift_pose": "lift_left",
        "lift_progress": 0.20,
        "lean": -0.12,
        "camera_yaw": 0.0,
    },
    "lift_right": {
        "time": 220,
        "yaw": -0.12,
        "lifting": True,
        "lift_pose": "lift_right",
        "lift_progress": 0.20,
        "lean": 0.12,
        "camera_yaw": 0.0,
    },
    "rise": {
        "time": 520,
        "yaw": -0.25,
        "lifting": True,
        "lift_pose": "rise",
        "lift_progress": 0.55,
        "camera_yaw": 0.0,
    },
    "rise_left": {
        "time": 520,
        "yaw": -0.38,
        "lifting": True,
        "lift_pose": "rise_left",
        "lift_progress": 0.60,
        "lean": -0.18,
        "camera_yaw": 0.0,
    },
    "rise_right": {
        "time": 520,
        "yaw": -0.10,
        "lifting": True,
        "lift_pose": "rise_right",
        "lift_progress": 0.60,
        "lean": 0.18,
        "camera_yaw": 0.0,
    },
    "dangle": {
        "time": 1050,
        "yaw": -0.25,
        "lifting": True,
        "lift_pose": "dangle",
        "lift_progress": 1.0,
        "camera_yaw": 0.0,
    },
    "dangle_left": {
        "time": 1300,
        "yaw": -0.38,
        "lifting": True,
        "lift_pose": "dangle_left",
        "lift_progress": 1.0,
        "lean": -0.22,
        "camera_yaw": 0.0,
    },
    "dangle_right": {
        "time": 1300,
        "yaw": -0.12,
        "lifting": True,
        "lift_pose": "dangle_right",
        "lift_progress": 1.0,
        "lean": 0.22,
        "camera_yaw": 0.0,
    },
    "held": {
        "time": 1900,
        "yaw": -0.20,
        "lifting": True,
        "lift_pose": "held",
        "lift_progress": 1.0,
        "happy": True,
        "reacting": True,
        "camera_yaw": 0.0,
    },
    "held_left": {
        "time": 1900,
        "yaw": -0.36,
        "lifting": True,
        "lift_pose": "held_left",
        "lift_progress": 1.0,
        "lean": -0.20,
        "happy": True,
        "reacting": True,
        "camera_yaw": 0.0,
    },
    "held_right": {
        "time": 1900,
        "yaw": -0.04,
        "lifting": True,
        "lift_pose": "held_right",
        "lift_progress": 1.0,
        "lean": 0.20,
        "happy": True,
        "reacting": True,
        "camera_yaw": 0.0,
    },
    "fall": {
        "time": 850,
        "yaw": 0.05,
        "falling": True,
        "lift_pose": "fall",
        "lift_progress": 1.0,
        "lean": 0.16,
        "camera_yaw": 0.0,
    },
    "fall_left": {
        "time": 850,
        "yaw": 0.05,
        "falling": True,
        "lift_pose": "fall_left",
        "lift_progress": 1.0,
        "lean": -0.16,
        "camera_yaw": 0.0,
    },
    "fall_right": {
        "time": 850,
        "yaw": 0.05,
        "falling": True,
        "lift_pose": "fall_right",
        "lift_progress": 1.0,
        "lean": 0.16,
        "camera_yaw": 0.0,
    },
}


def crop_alpha(image: QImage) -> QImage:
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    w, h = image.width(), image.height()
    left, top, right, bottom = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            if (image.pixel(x, y) >> 24) & 0xFF:
                if x < left:
                    left = x
                if x > right:
                    right = x
                if y < top:
                    top = y
                if y > bottom:
                    bottom = y
    if right < left:
        return image
    return image.copy(left, top, right - left + 1, bottom - top + 1)


def render_pose(who: str, state: dict) -> QImage:
    canvas = QImage(520, 620, QImage.Format.Format_ARGB32)
    canvas.fill(QColor(0, 0, 0, 0))
    painter = QPainter(canvas)
    view = Rig3DView(who)
    view._yaw = float(state.get("yaw", -0.25))
    view.paint(painter, 520, 620, state)
    painter.end()
    crop = crop_alpha(canvas)
    # Riquadro comune: le pose non cambiano dimensione durante il trascinamento.
    scale = min(318.0 / max(1, crop.height()), 330.0 / max(1, crop.width()))
    tw = max(1, int(round(crop.width() * scale)))
    th = max(1, int(round(crop.height() * scale)))
    crop = crop.scaled(
        tw, th, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
    )
    out = QImage(360, 360, QImage.Format.Format_ARGB32)
    out.fill(QColor(0, 0, 0, 0))
    target = QPainter(out)
    target.drawImage((360 - tw) // 2, 348 - th, crop)
    target.end()
    return out


def main() -> None:
    app = QApplication.instance() or QApplication(["penny-build-poses"])
    _ = app
    # Queste due tavole sono i disegni originali del cucciolo e del gatto
    # sollevati: non vanno sostituite dalla resa del modello 3D. Il renderer
    # le usa come pelle dedicata e le conserva anche come riserva.
    originali = {("buddy", "dangle"), ("nina", "dangle")}
    for who in ("nina", "buddy", "penny"):
        for pose, state in POSES.items():
            if (who, pose) in originali:
                continue
            image = render_pose(who, dict(state))
            dest = ASSETS / f"{who}_{pose}.png"
            if not image.save(str(dest)):
                raise SystemExit(f"Impossibile scrivere {dest}")
            print(f"  ✓ {dest.name}")
    print("Pose 3D di sollevamento create.")


if __name__ == "__main__":
    main()
