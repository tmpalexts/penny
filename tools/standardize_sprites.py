#!/usr/bin/env python3
"""Porta le tavole pulite alla convenzione unica degli sprite.

Le sorgenti autorevoli restano ``characters/assets/original``.  Le tavole
base vengono soltanto ritagliate, scalate con un rapporto fisico comune e
ancorate al pavimento: nessuno sfondo croma e nessuna erosione dell'alpha.
Le pose di interazione già renderizzate dal modello 3D vengono ricentrate
sulla stessa tela; le varianti laterali sono rotazioni di ±11°.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "penny" / "penny" / "characters" / "assets"
ORIGINALS = ASSETS / "original"
SIZE = 360
FLOOR = 352
MARGIN = 8
CONTENT = SIZE - MARGIN * 2
SCALE = 0.93

BASE_STATES = {
    "nina": [
        "idle",
        "blink",
        "happy",
        "sad",
        "sleep",
        "thinking",
        "walk1",
        "walk2",
        "walk3",
        "rear",
        "groom",
    ],
    "buddy": [
        "idle",
        "blink",
        "happy",
        "sad",
        "sleep",
        "thinking",
        "walk1",
        "walk2",
        "walk3",
        "rear",
        "play",
    ],
    "penny": ["idle", "blink", "happy", "sad", "sleep", "thinking", "doodle"],
}
INTERACTION = ["grab", "lift", "rise", "dangle", "held", "fall"]
SIDE_STATES = ["lift", "rise", "dangle", "held", "fall"]
NEW_STATES = ["laugh", "dance", "angry", "belly"]


def rgba(path: Path) -> Image.Image:
    return Image.open(path).convert("RGBA")


def bbox(image: Image.Image, threshold: int = 20) -> tuple[int, int, int, int] | None:
    alpha = np.asarray(image)[:, :, 3]
    ys, xs = np.where(alpha > threshold)
    if not len(xs):
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def premultiplied_resize(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Resize senza alone scuro/verde: filtra RGB già pesato per alpha."""
    arr = np.asarray(image.convert("RGBA"), dtype=np.float32)
    alpha = arr[:, :, 3:4] / 255.0
    rgb = arr[:, :, :3] * alpha
    pre = np.concatenate([rgb, arr[:, :, 3:4]], axis=2)
    resized = np.asarray(
        Image.fromarray(np.clip(pre, 0, 255).astype(np.uint8), "RGBA").resize(
            size, Image.Resampling.LANCZOS
        ),
        dtype=np.float32,
    )
    out_a = resized[:, :, 3:4]
    out_rgb = np.zeros_like(resized[:, :, :3])
    np.divide(
        resized[:, :, :3] * 255.0,
        out_a,
        out=out_rgb,
        where=out_a > 1e-5,
    )
    out = np.concatenate([np.clip(out_rgb, 0, 255), out_a], axis=2)
    return Image.fromarray(out.astype(np.uint8), "RGBA")


def despill(image: Image.Image) -> Image.Image:
    """Riduce solo la dominante verde, senza cancellare pixel di pelo."""
    arr = np.asarray(image.convert("RGBA"), dtype=np.float32)
    rgb = arr[:, :, :3]
    alpha = arr[:, :, 3]
    limit = (rgb[:, :, 0] + rgb[:, :, 2]) * 0.5 + 12.0
    green = rgb[:, :, 1]
    fix = (alpha > 0) & (green > limit)
    rgb[:, :, 1] = np.where(fix, limit, green)
    arr[:, :, :3] = np.clip(rgb, 0, 255)
    arr[alpha <= 2, :3] = 0
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def paste_floor(image: Image.Image) -> Image.Image:
    box = bbox(image)
    if box is None:
        return Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    crop = image.crop(box)
    x = (SIZE - crop.width) // 2
    y = FLOOR - crop.height
    out = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    out.alpha_composite(crop, (int(x), int(y)))
    return out


def normalize_original(path: Path) -> Image.Image:
    image = despill(rgba(path))
    box = bbox(image)
    if box is None:
        raise ValueError(f"Sprite vuoto: {path}")
    crop = image.crop(box)
    scale = SCALE
    # Le pose molto lunghe (camminata/sonno) entrano nella tela comune senza
    # tagliare code o zampe.  Gli stati seduti usano esattamente 0.93.
    if crop.width * scale > CONTENT or crop.height * scale > CONTENT:
        scale = min(CONTENT / crop.width, CONTENT / crop.height)
    size = (
        max(1, int(round(crop.width * scale))),
        max(1, int(round(crop.height * scale))),
    )
    return paste_floor(premultiplied_resize(crop, size))


def normalize_existing(path: Path) -> Image.Image:
    """Ricentra una posa 3D già a 360 senza cambiarne la scala fisica."""
    image = despill(rgba(path))
    box = bbox(image)
    if box is None:
        raise ValueError(f"Sprite vuoto: {path}")
    crop = image.crop(box)
    # Le pose correnti sono già uscite dal renderer con la scala comune.
    return paste_floor(crop)


def rotate_side(image: Image.Image, degrees: float) -> Image.Image:
    """Ruota attorno al pavimento e ri-ancora senza cambiare la tela."""
    rotated = image.rotate(
        degrees,
        resample=Image.Resampling.BICUBIC,
        center=(SIZE / 2, FLOOR),
    )
    return paste_floor(rotated)


def write(path: Path, image: Image.Image) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, optimize=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--keep-generated",
        action="store_true",
        help="non ricreare le varianti laterali dalle pose base",
    )
    args = parser.parse_args()

    report: dict[str, dict] = {}
    for who, states in BASE_STATES.items():
        for state in states:
            name = f"{who}_{state}"
            src = ORIGINALS / f"{name}.png"
            if not src.exists():
                src = ASSETS / f"{name}.png"
            image = normalize_original(src)
            write(ASSETS / f"{name}.png", image)
            report[name] = {"source": str(src.relative_to(ROOT)), "canvas": [SIZE, SIZE]}

    # Le cinque pose di presa/caduta non hanno una tavola originale pulita:
    # restano le rese raster del modello volumetrico, ma vengono uniformate a
    # tela e pavimento.  Il dangle di Nina e Buddy ha invece una tavola
    # originale e torna a essere la sorgente preferita.
    for who in ("nina", "buddy", "penny"):
        for state in INTERACTION:
            name = f"{who}_{state}"
            original = ORIGINALS / f"{name}.png"
            current = ASSETS / f"{name}.png"
            if original.exists():
                image = normalize_original(original)
                source = str(original.relative_to(ROOT))
            elif current.exists():
                image = normalize_existing(current)
                source = str(current.relative_to(ROOT))
            else:
                raise FileNotFoundError(f"Pose sorgente mancante: {name}")
            write(ASSETS / f"{name}.png", image)
            report[name] = {"source": source, "canvas": [SIZE, SIZE]}

    if not args.keep_generated:
        for who in ("nina", "buddy", "penny"):
            for state in SIDE_STATES:
                base_name = f"{who}_{state}"
                base = rgba(ASSETS / f"{base_name}.png")
                for suffix, degrees in (("left", 11), ("right", -11)):
                    name = f"{base_name}_{suffix}"
                    image = rotate_side(base, degrees)
                    write(ASSETS / f"{name}.png", image)
                    report[name] = {
                        "source": base_name,
                        "rotation": degrees,
                        "canvas": [SIZE, SIZE],
                    }

    (ROOT / ".scratch").mkdir(exist_ok=True)
    (ROOT / ".scratch" / "sprite_build_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Sprite normalizzati: {len(report)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
