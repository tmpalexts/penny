#!/usr/bin/env python3
"""Ritratti e scene del sito resi dai modelli 3D peluche.

Ogni personaggio è una singola mesh volumetrica, deformata dallo scheletro e
texturizzata con le tavole originali: non si compongono arti o ritagli 2D.
Qui il modello viene soltanto inquadrato su sfondi fotografici/da desktop.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "penny"))
sys.path.insert(0, str(ROOT / "tools"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from render_sprites3d import crop_alpha  # noqa: E402

from penny.rig3d import Rig3DView  # noqa: E402

OUT = ROOT / "docs" / "assets" / "portraits"


def render_pet(who: str, state: dict | None = None, size: int = 768) -> Image.Image:
    full = {"time": 1100, "yaw": -0.18, "action": "idle", "export": True}
    full.update(state or {})
    view = Rig3DView(who)
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    view.paint(painter, size, size, full)
    painter.end()
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    raw = bytes(image.constBits())
    pil = Image.frombytes("RGBA", (image.width(), image.height()), raw, "raw", "RGBA")
    return crop_alpha(pil)


def background(width: int, height: int, top=(35, 44, 72), bottom=(15, 20, 34)) -> Image.Image:
    y = np.linspace(0, 1, height, dtype=np.float32)[:, None]
    x = np.linspace(0, 1, width, dtype=np.float32)[None, :]
    top_a = np.asarray(top, dtype=np.float32)
    bottom_a = np.asarray(bottom, dtype=np.float32)
    mix = np.clip(y * 0.85 + x * 0.15, 0, 1)[:, :, None]
    rgb = top_a * (1 - mix) + bottom_a * mix
    glow = np.exp(-(((x - 0.5) / 0.55) ** 2) - ((y - 0.30) / 0.55) ** 2)[:, :, None]
    rgb += glow * np.asarray((34, 42, 68), dtype=np.float32)
    alpha = np.full((height, width, 1), 255, dtype=np.float32)
    return Image.fromarray(
        np.clip(np.concatenate((rgb, alpha), axis=2), 0, 255).astype(np.uint8), "RGBA"
    )


def shadow(canvas: Image.Image, cx: int, floor: int, width: int) -> None:
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.ellipse((cx - width // 2, floor - 20, cx + width // 2, floor + 12), fill=(0, 0, 0, 105))
    layer = layer.filter(ImageFilter.GaussianBlur(12))
    canvas.alpha_composite(layer)


def place(canvas: Image.Image, pet: Image.Image, cx: int, floor: int, height: int) -> None:
    width = max(1, int(round(pet.width * height / pet.height)))
    pet = pet.resize((width, height), Image.Resampling.LANCZOS)
    x = int(cx - width / 2)
    y = int(floor - height)
    canvas.alpha_composite(pet, (x, y))


def portrait(who: str, mood: str) -> Image.Image:
    states = {
        "idle": {},
        "happy": {"happy": True, "reacting": True, "time": 900},
        "thinking": {"action": "think", "time": 1300},
        "sad": {"sad": True, "time": 700},
    }
    pet = render_pet(who, states[mood])
    canvas = background(512, 512)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((14, 14, 498, 498), radius=38, outline=(110, 130, 190, 120), width=2)
    shadow(canvas, 256, 456, min(290, int(pet.width * 410 / pet.height)))
    place(canvas, pet, 256, 452, 410)
    return canvas.convert("RGB")


def desktop_scene(kind: str = "nina", mood: str = "idle") -> Image.Image:
    canvas = background(960, 600, (59, 74, 108), (22, 28, 46))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((38, 40, 550, 390), radius=16, fill=(240, 244, 252, 26))
    draw.rounded_rectangle((38, 40, 550, 86), radius=14, fill=(255, 255, 255, 40))
    for i in range(7):
        draw.rounded_rectangle(
            (70, 120 + i * 35, 270 + (i * 47) % 210, 134 + i * 35),
            radius=5,
            fill=(255, 255, 255, 38),
        )
    draw.rectangle((0, 500, 960, 600), fill=(130, 164, 154, 60))
    draw.line((0, 500, 960, 500), fill=(255, 255, 255, 60), width=2)
    state = {"angry": True, "action": "think"} if mood == "angry" else {}
    pet = render_pet(kind, state)
    shadow(canvas, 725, 500, 280 if kind != "penny" else 170)
    place(canvas, pet, 725, 496, 450)
    return canvas.convert("RGB")


def hero() -> Image.Image:
    canvas = background(1200, 675, (53, 67, 105), (18, 23, 39))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((44, 42, 650, 408), radius=18, fill=(255, 255, 255, 20))
    for i in range(6):
        draw.rounded_rectangle(
            (80, 94 + i * 44, 330 + (i * 61) % 240, 108 + i * 44),
            radius=6,
            fill=(255, 255, 255, 30),
        )
    draw.rectangle((0, 566, 1200, 675), fill=(125, 157, 148, 58))
    draw.line((0, 566, 1200, 566), fill=(255, 255, 255, 60), width=2)
    for who, cx, height, sw in (
        ("nina", 290, 454, 285),
        ("buddy", 610, 468, 305),
        ("penny", 936, 420, 190),
    ):
        pet = render_pet(who, {"time": 1100 + (0 if who == "nina" else 170)})
        shadow(canvas, cx, 562, sw)
        place(canvas, pet, cx, 558, height)
    return canvas.convert("RGB")


def chat_scene(app: QApplication) -> Image.Image:
    from penny.chatpanel import ChatPanel

    panel = ChatPanel()
    panel.resize(430, 520)
    panel.set_persona("Nina", "🐱")
    panel.set_status("duck.ai · pronto")
    panel.add_message("Ciao Nina! Come stai?", mine=True)
    panel.add_message("Miao! Sono qui con te. Facciamo una pausa? 🐾", mine=False)
    panel.add_message("Sì, mostrami un gioco.", mine=True)
    panel.add_message("Prendi la palla e lanciamela: arrivo di corsa!", mine=False)
    panel.show()
    app.processEvents()
    pix = panel.grab()
    panel.close()
    path = OUT / ".chat_tmp.png"
    pix.save(str(path))
    chat = Image.open(path).convert("RGBA")
    path.unlink()

    canvas = background(960, 600, (44, 54, 85), (18, 22, 36))
    pet = render_pet("nina", {"happy": True, "reacting": True})
    shadow(canvas, 225, 510, 245)
    place(canvas, pet, 225, 505, 440)
    chat.thumbnail((430, 520), Image.Resampling.LANCZOS)
    canvas.alpha_composite(chat, (505, 40))
    return canvas.convert("RGB")


def main() -> int:
    app = QApplication.instance() or QApplication(["penny-site-media"])
    _ = app
    OUT.mkdir(parents=True, exist_ok=True)
    for who in ("nina", "buddy", "penny"):
        for mood in ("idle", "happy", "thinking", "sad"):
            dest = OUT / f"{who}_{mood}.jpg"
            portrait(who, mood).save(dest, quality=92, optimize=True)
            print(f"  ✓ {dest.relative_to(ROOT)}")
    hero().save(OUT / "hero.jpg", quality=92, optimize=True)
    print("  ✓ docs/assets/portraits/hero.jpg")
    scenes = {
        "shot-1.jpg": desktop_scene("nina", "angry"),
        "shot-2.jpg": desktop_scene("nina"),
        "shot-3.jpg": desktop_scene("buddy"),
        "shot-4.jpg": chat_scene(app),
    }
    for name, image in scenes.items():
        dest = OUT / name
        image.save(dest, quality=92, optimize=True)
        print(f"  ✓ {dest.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
