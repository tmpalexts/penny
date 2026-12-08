#!/usr/bin/env python3
"""Ritratti, scene e loop video del sito resi dai modelli 3D peluche.

Nina e Buddy usano le mesh e i materiali dei GLB forniti; Penny conserva la
propria tavola originale sul volume.  Non si compongono arti o ritagli 2D:
il modello viene soltanto inquadrato su sfondi fotografici/da desktop.
"""

from __future__ import annotations

import base64
import json
import math
import os
import re
import shutil
import subprocess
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


VIDEO_SOURCE = ROOT / "penny" / "demo_loop.mp4"
VIDEO_CACHE = ROOT / ".scratch" / "penny-demo.mp4"


def demo_loop() -> Path | None:
    """Breve filmato degli stessi modelli 3D usati nelle schermate.

    Il vecchio MP4 incorporato nella demo tascabile conteneva le tavole
    precedenti: lasciarlo nel sito avrebbe continuato a mostrare immagini
    rovinate anche dopo la sostituzione degli sprite.  Qui pochi fotogrammi
    chiave vengono composti con i modelli correnti e codificati in H.264.
    """
    refresh = os.environ.get("PENNY_REFRESH_DEMO_VIDEO") == "1"
    if VIDEO_SOURCE.exists() and not refresh:
        return VIDEO_SOURCE
    try:
        import imageio_ffmpeg
    except ImportError:
        imageio_ffmpeg = None
    if imageio_ffmpeg is None:
        return VIDEO_SOURCE if VIDEO_SOURCE.exists() else None

    width, height, fps = 820, 460, 24
    poses = {
        "nina": {
            "idle": {},
            "happy": {"happy": True, "reacting": True, "time": 900},
            "play": {"action": "play", "time": 600},
            "walk1": {"action": "walk", "moving": True, "time": 100, "speed": 80},
            "walk2": {"action": "walk", "moving": True, "time": 310, "speed": 80},
            "walk3": {"action": "walk", "moving": True, "time": 520, "speed": 80},
        },
        "buddy": {
            "idle": {},
            "happy": {"happy": True, "reacting": True, "time": 1100},
            "dance": {"action": "dance", "time": 900},
            "walk1": {"action": "walk", "moving": True, "time": 100, "speed": 80},
            "walk2": {"action": "walk", "moving": True, "time": 310, "speed": 80},
            "walk3": {"action": "walk", "moving": True, "time": 520, "speed": 80},
        },
        "penny": {
            "idle": {},
            "happy": {"happy": True, "reacting": True, "time": 1000},
            "doodle": {"action": "play", "time": 900},
            "walk1": {"action": "walk", "moving": True, "time": 100, "speed": 70},
            "walk2": {"action": "walk", "moving": True, "time": 310, "speed": 70},
            "walk3": {"action": "walk", "moving": True, "time": 520, "speed": 70},
        },
    }
    sprites = {
        who: {name: render_pet(who, state, size=512) for name, state in states.items()}
        for who, states in poses.items()
    }

    def frame(index: int) -> Image.Image:
        t = index / fps
        canvas = background(width, height, (42, 54, 86), (16, 22, 38))
        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle(
            (22, 20, width - 22, height - 22),
            radius=28,
            outline=(140, 160, 220, 90),
            width=2,
        )
        draw.text((46, 38), "Penny & Friends", fill=(238, 242, 255, 255))
        draw.text((47, 62), "Nina · Buddy · Penny", fill=(180, 195, 230, 255))
        draw.rectangle((0, 384, width, height), fill=(120, 150, 146, 55))
        draw.line((0, 384, width, 384), fill=(220, 235, 255, 70), width=2)

        if t < 2.0:
            names = {"nina": "idle", "buddy": "idle", "penny": "idle"}
        elif t < 4.0:
            names = {"nina": "play", "buddy": "dance", "penny": "doodle"}
        elif t < 6.0:
            step = ("walk1", "walk2", "walk3", "walk2")[int(t * 6) % 4]
            names = {"nina": step, "buddy": step, "penny": step}
        else:
            names = {"nina": "happy", "buddy": "happy", "penny": "happy"}
        layout = (
            ("nina", 190, 236, 220),
            ("buddy", 625, 236, 220),
            ("penny", 410, 254, 246),
        )
        for who, cx, floor, pet_height in layout:
            bob = 0.0
            if t < 2.0:
                bob = 5 * math.sin(t * 2.4 + (0 if who == "nina" else 1.2))
            elif t < 4.0:
                bob = 12 * abs(math.sin(t * 4.0 + (0 if who == "buddy" else 1)))
            elif t < 6.0:
                bob = 4 * abs(math.sin(t * 8.0))
            pet = sprites[who][names[who]]
            shadow(canvas, cx, floor + 6, int(pet_height * 0.64))
            place(canvas, pet, cx, int(floor + bob), pet_height)
        return canvas.convert("RGB")

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    VIDEO_CACHE.parent.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "22",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(VIDEO_CACHE),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    assert process.stdin is not None
    try:
        for index in range(fps * 8):
            process.stdin.write(np.asarray(frame(index), dtype=np.uint8).tobytes())
    finally:
        process.stdin.close()
    if process.wait() != 0:
        raise RuntimeError("codifica del video demo non riuscita")
    # Il sorgente versionato rende la build riproducibile anche senza il
    # codificatore; la rigenerazione è esplicita per non riscrivere un
    # binario a ogni build.
    shutil.copyfile(VIDEO_CACHE, VIDEO_SOURCE)
    return VIDEO_SOURCE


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


def sync_pocket_media() -> None:
    """Allinea la demo tascabile ai ritratti 3D appena generati.

    ``build_site.py`` estrae i ritratti incorporati in ``demo.html``: senza
    questo passaggio una build successiva ripubblicherebbe le vecchie
    immagini e annullerebbe la sostituzione dei modelli.
    """
    demo = ROOT / "penny" / "demo.html"
    text = demo.read_text(encoding="utf-8")
    match = re.search(r"var PORTRAITS = (\{.*?\});", text, re.S)
    if not match:
        raise SystemExit("PORTRAITS non trovato in penny/demo.html")
    portraits = json.loads(match.group(1))
    for pet, moods in portraits.items():
        for mood in moods:
            path = OUT / f"{pet}_{mood}.jpg"
            payload = base64.b64encode(path.read_bytes()).decode("ascii")
            portraits[pet][mood] = f"data:image/jpeg;base64,{payload}"
    # Prima si sostituiscono hero/schermate fuori dal blocco PORTRAITS:
    # i data URI dei ritratti non devono essere scambiati per quelli delle
    # altre immagini della pagina.
    marker = 'var PORTRAITS = {"__PENNY_PORTRAITS__"};'
    text = re.sub(
        r"var PORTRAITS = \{.*?\};",
        marker,
        text,
        count=1,
        flags=re.S,
    )
    video = demo_loop()
    replacements = [
        OUT / "hero.jpg",
        OUT / "shot-1.jpg",
        OUT / "shot-2.jpg",
        OUT / "shot-3.jpg",
        OUT / "shot-4.jpg",
    ]
    image_no = 0
    pattern = re.compile(r"data:([^;\"\')]+);base64,([^\"\')]+)")

    def replace_uri(found: re.Match) -> str:
        nonlocal image_no
        if found.group(1) == "video/mp4":
            if video is None:
                return found.group(0)
            payload = base64.b64encode(video.read_bytes()).decode("ascii")
            return f"data:video/mp4;base64,{payload}"
        path = replacements[min(image_no, len(replacements) - 1)]
        image_no += 1
        payload = base64.b64encode(path.read_bytes()).decode("ascii")
        return f"data:image/jpeg;base64,{payload}"

    text = pattern.sub(replace_uri, text)
    text = text.replace(
        marker,
        "var PORTRAITS = " + json.dumps(portraits, ensure_ascii=False) + ";",
        1,
    )
    demo.write_text(text, encoding="utf-8")
    print("  ✓ penny/demo.html (ritratti e schermate 3D)")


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
    sync_pocket_media()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
