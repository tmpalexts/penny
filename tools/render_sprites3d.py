#!/usr/bin/env python3
"""Genera gli sprite di riserva dal vero modello 3D peluche.

Le immagini non sono tavole ritagliate né collage: ogni posa è la resa dello
stesso modello volumetrico con scheletro, materiali e camera prospettica.
La scala mondo→pixel resta identica fra tutte le pose di un personaggio.

Uso: python3 tools/render_sprites3d.py [--check]
"""

from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "penny"))
sys.path.insert(0, str(ROOT / "tools"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np  # noqa: E402
from build_poses import POSES  # noqa: E402
from PIL import Image  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from penny.rig3d import Rig3DView  # noqa: E402

ASSETS = ROOT / "penny" / "penny" / "characters" / "assets"
RENDER_SIZE = 900
FIXED_SCALE = 1.0
CAMERA_YAW = math.pi / 2
BASE_HEIGHT = 318


def _pil(image: QImage) -> Image.Image:
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    data = bytes(image.constBits())
    return Image.frombytes("RGBA", (image.width(), image.height()), data, "raw", "RGBA")


def crop_alpha(image: Image.Image) -> Image.Image:
    alpha = np.asarray(image)[:, :, 3]
    ys, xs = np.where(alpha > 2)
    if not len(xs):
        return image
    return image.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))


def render(who: str, state: dict) -> Image.Image:
    full = {
        "time": 1000,
        "yaw": -0.25,
        "action": "idle",
        "camera_yaw": CAMERA_YAW,
        "fixed_scale": FIXED_SCALE,
        "export": True,
        "oversample": 2,
    }
    full.update(state)
    view = Rig3DView(who)
    view._yaw = float(full.get("yaw", -0.25))
    image = QImage(RENDER_SIZE, RENDER_SIZE, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    view.paint(painter, RENDER_SIZE, RENDER_SIZE, full)
    painter.end()
    return crop_alpha(_pil(image))


def scaled(image: Image.Image, scale: float) -> Image.Image:
    size = (
        max(1, int(round(image.width * scale))),
        max(1, int(round(image.height * scale))),
    )
    return image.resize(size, Image.Resampling.LANCZOS)


def save_normal(path: Path, image: Image.Image, scale: float) -> None:
    image = scaled(image, scale)
    # Un piccolo margine evita che l'antialiasing tocchi i bordi del file.
    out = Image.new("RGBA", (image.width + 6, image.height + 6), (0, 0, 0, 0))
    out.alpha_composite(image, (3, 3))
    out.save(path)


def save_lift(path: Path, image: Image.Image, scale: float) -> None:
    image = scaled(image, scale)
    out = Image.new("RGBA", (360, 360), (0, 0, 0, 0))
    x = (360 - image.width) // 2
    y = 348 - image.height
    if y < 2:
        # La posa resta intera anche se è più verticale del solito.
        image = scaled(image, (346.0 / max(1, image.height)))
        x = (360 - image.width) // 2
        y = 348 - image.height
    out.alpha_composite(image, (x, y))
    out.save(path)


def normal_states(who: str) -> dict[str, dict]:
    states = {
        "idle": {},
        "happy": {"time": 1200, "happy": True, "reacting": True},
        # La palpebra è geometria dedicata: forziamo la mesh blink ma
        # manteniamo lo stesso istante/bob della posa di riposo, così fra
        # idle e blink cambiano soltanto gli occhi.
        "blink": {"time": 1000, "blink": True},
        "sad": {"time": 1200, "sad": True},
        "thinking": {"action": "think"},
        "sleep": {"action": "sleep", "sleeping": True},
    }
    if who == "nina":
        states["groom"] = {"action": "groom", "time": 1450}
        states["rear"] = {"action": "rear", "time": 700}
    if who == "buddy":
        states["play"] = {"action": "play", "time": 600}
        states["rear"] = {"action": "rear", "time": 700}
    if who == "penny":
        states["doodle"] = {"action": "play", "time": 900}
    if who != "penny":
        for i, ms in enumerate((100, 310, 520), start=1):
            states[f"walk{i}"] = {
                "action": "walk",
                "moving": True,
                "speed": 92,
                "time": ms,
            }
    else:
        for i, ms in enumerate((100, 310, 520), start=1):
            states[f"walk{i}"] = {
                "action": "walk",
                "moving": True,
                "speed": 82,
                "time": ms,
            }
        states["rear"] = {"action": "rear", "time": 700}
    if who != "penny":
        # Il gioco di Penny usa ``doodle``: un secondo sprite ``play``
        # sarebbe un doppione e viene rimosso dalla standardizzazione.
        states["play"] = {"action": "play", "time": 600}
    states["laugh"] = {"action": "laugh", "time": 900}
    states["dance"] = {"action": "dance", "time": 900}
    states["angry"] = {"action": "think", "angry": True, "time": 1100}
    states["belly"] = {"action": "belly", "time": 900}
    return states


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    expected = set()
    for who in ("nina", "buddy", "penny"):
        expected.update(f"{who}_{name}" for name in normal_states(who))
        expected.update(f"{who}_{name}" for name in POSES)
    if args.check:
        missing = [name for name in sorted(expected) if not (ASSETS / f"{name}.png").exists()]
        if missing:
            print("Mancano sprite 3D:", ", ".join(missing))
            return 1
        print(f"Sprite 3D presenti: {len(expected)}")
        return 0

    app = QApplication.instance() or QApplication(["penny-render-sprites3d"])
    _ = app
    for who in ("nina", "buddy", "penny"):
        states = normal_states(who)
        base = render(who, states["idle"])
        scale = BASE_HEIGHT / max(1, base.height)
        for name, state in states.items():
            dest = ASSETS / f"{who}_{name}.png"
            save_normal(dest, render(who, state), scale)
            print(f"  ✓ {dest.name}")
        for name, pose in POSES.items():
            state = dict(pose)
            # Anche le pose di presa/penzolamento conservano il disegno
            # originale: la camera resta frontale, il volume viene dalle
            # deformazioni dello scheletro e non da un ritaglio laterale.
            state["camera_yaw"] = CAMERA_YAW
            dest = ASSETS / f"{who}_{name}.png"
            save_lift(dest, render(who, state), scale)
            print(f"  ✓ {dest.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
