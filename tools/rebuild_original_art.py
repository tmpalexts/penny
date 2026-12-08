#!/usr/bin/env python3
"""Ricostruisce le tavole originali dalle sorgenti chroma-key.

Il vecchio keying usava soltanto ``verde - max(rosso, blu)``: il pelo scuro
con un po' di spill diventava trasparente e lasciava buchi nelle tavole.
Qui il fondale viene stimato come superficie liscia, mentre il primo piano
conserva i pixel reali. Il ritaglio e la scala restano quelli storici, così
proporzioni, pavimento e allineamenti non cambiano.

Uso:
    python3 tools/rebuild_original_art.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "penny" / "assets_src"
OUT = ROOT / "penny" / "penny" / "characters" / "assets" / "original"

RAW_PET = {"felix": "nina", "buddy": "buddy", "penny": "penny"}
ALIAS = {"base": "idle"}
# Tavole inventate in una fase precedente: non sono disegni originali e non
# devono sopravvivere a una ricostruzione. Gli stati corrispondenti usano
# ``original_sources`` per scegliere una posa canonica pulita.
GENERATED_STATES = ("angry", "laugh", "dance", "belly")
COMPENSATE = {
    "felix": {
        "blink": 0.96,
        "groom": 1.11,
        "happy": 1.02,
        "sad": 0.94,
        "thinking": 0.96,
        "walk1": 1.05,
        "walk2": 1.05,
        "walk3": 1.05,
    },
    "buddy": {"happy": 0.94, "thinking": 1.04, "walk1": 1.09, "walk2": 1.09, "walk3": 1.09},
    "penny": {},
}


def background_model(rgb: np.ndarray) -> np.ndarray:
    """Stima il fondale verde liscio senza campionare il personaggio."""
    h, w = rgb.shape[:2]
    yy, xx = np.mgrid[:h, :w]
    x = (xx / w - 0.5) * 2
    y = (yy / h - 0.5) * 2
    features = np.stack(
        [np.ones_like(x), x, y, x * x, x * y, y * y, x**3, x * x * y, x * y * y, y**3],
        axis=-1,
    )
    border = np.zeros((h, w), bool)
    border[:24] = True
    border[-24:] = True
    border[:, :24] = True
    border[:, -24:] = True
    design = features.reshape(-1, features.shape[-1])[border.ravel()]
    colors = rgb.reshape(-1, 3)[border.ravel()].astype(np.float32)
    keep = np.ones(len(colors), bool)
    for _ in range(4):
        coef = np.linalg.lstsq(design[keep], colors[keep], rcond=None)[0]
        error = np.linalg.norm(colors - design @ coef, axis=1)
        keep = error < max(8.0, float(np.percentile(error, 75)) * 1.8)
    return (features @ coef).reshape(h, w, 3)


def historical_alpha(rgb: np.ndarray) -> np.ndarray:
    """Maschera storica, usata solo per conservare ritaglio e ingombro."""
    r, g, b = (rgb[:, :, i].astype(np.int16) for i in range(3))
    greenness = g - np.maximum(r, b)
    alpha = np.full(g.shape, 255, np.uint8)
    alpha[greenness > 42] = 0
    soft = (greenness > 14) & (greenness <= 42)
    alpha[soft] = (255 * (42 - greenness[soft]) / 28).astype(np.uint8)
    return alpha


def historical_crop(rgb: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.where(historical_alpha(rgb) > 0)
    h, w = rgb.shape[:2]
    return (
        max(0, int(xs.min()) - 6),
        max(0, int(ys.min()) - 6),
        min(w, int(xs.max()) + 1 + 6),
        min(h, int(ys.max()) + 1 + 6),
    )


def key_foreground(rgb: np.ndarray) -> np.ndarray:
    """Estrae il personaggio senza scambiare il pelo scuro per croma."""
    background = background_model(rgb)
    rgb = rgb.astype(np.float32)
    distance = np.linalg.norm(rgb - background, axis=2)
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    greenness = g - np.maximum(r, b)
    sure = (distance > 45) | (greenness < 8)
    sure = ndimage.binary_opening(sure, iterations=1)
    labels, _count = ndimage.label(sure)
    sizes = np.bincount(labels.ravel())
    keep = sizes >= 30
    keep[0] = False
    sure = keep[labels]
    filled = ndimage.binary_fill_holes(sure)
    filled = ndimage.binary_closing(filled, iterations=2)
    filled = ndimage.binary_fill_holes(filled)

    alpha = np.clip((distance - 10) / 32, 0, 1)
    alpha[filled] = 1
    alpha[sure] = 1
    alpha[~ndimage.binary_dilation(filled, iterations=4)] = 0

    out = rgb.copy()
    # Stessa regola cromatica delle tavole storiche: elimina lo spill ma
    # conserva il teal naturale, soprattutto quello di Penny.
    rr, gg, bb = out[:, :, 0], out[:, :, 1], out[:, :, 2]
    cap = (rr + bb) / 2 + 18
    fix = (alpha > 0) & (gg > np.maximum(rr, bb))
    out[:, :, 1] = np.where(fix, np.minimum(gg, cap), gg)
    a = np.clip(alpha * 255, 0, 255).astype(np.uint8)
    out = np.dstack([np.clip(out, 0, 255).astype(np.uint8), a])
    out[a <= 2, :3] = 0
    return out


def premultiplied_resize(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    arr = np.asarray(image, dtype=np.float32)
    alpha = arr[:, :, 3:4] / 255.0
    pre = np.concatenate([arr[:, :, :3] * alpha, arr[:, :, 3:4]], axis=2)
    resized = np.asarray(
        Image.fromarray(np.clip(pre, 0, 255).astype(np.uint8), "RGBA").resize(
            size, Image.Resampling.LANCZOS
        ),
        dtype=np.float32,
    )
    out_a = resized[:, :, 3:4]
    out_rgb = np.zeros_like(resized[:, :, :3])
    np.divide(resized[:, :, :3] * 255.0, out_a, out=out_rgb, where=out_a > 1e-5)
    out = np.concatenate([np.clip(out_rgb, 0, 255), out_a], axis=2).astype(np.uint8)
    out[out[:, :, 3] <= 2, :3] = 0
    return Image.fromarray(out, "RGBA")


def build_state(pet: str, state: str, base_box: tuple[int, int, int, int]) -> Image.Image:
    raw = np.asarray(Image.open(SRC / f"{pet}_{state}.png").convert("RGB"))
    box = historical_crop(raw)
    base_height = base_box[3] - base_box[1]
    scale = 340.0 / base_height
    scale *= COMPENSATE.get(pet, {}).get(state, 1.0)
    crop = key_foreground(raw)[box[1] : box[3], box[0] : box[2]]
    width = max(1, round(crop.shape[1] * scale))
    height = max(1, round(crop.shape[0] * scale))
    image = premultiplied_resize(Image.fromarray(crop, "RGBA"), (width, height))
    canvas_height = max(340, height)
    canvas = Image.new("RGBA", (width, canvas_height), (0, 0, 0, 0))
    canvas.alpha_composite(image, (0, canvas_height - height))
    return canvas


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for who in ("nina", "buddy", "penny"):
        for state in GENERATED_STATES:
            (OUT / f"{who}_{state}.png").unlink(missing_ok=True)
    report = {}
    for pet, who in RAW_PET.items():
        base_raw = np.asarray(Image.open(SRC / f"{pet}_base.png").convert("RGB"))
        base_box = historical_crop(base_raw)
        for path in sorted(SRC.glob(f"{pet}_*.png")):
            state = path.stem[len(pet) + 1 :]
            name = ALIAS.get(state, state)
            image = build_state(pet, state, base_box)
            dest = OUT / f"{who}_{name}.png"
            image.save(dest, optimize=True)
            alpha = np.asarray(image)[:, :, 3]
            report[f"{who}_{name}"] = {
                "source": str(path.relative_to(ROOT)),
                "size": list(image.size),
                "pixels": int((alpha > 20).sum()),
            }
            print(f"  ✓ {dest.relative_to(ROOT)} {image.size}")
    (ROOT / ".scratch").mkdir(exist_ok=True)
    (ROOT / ".scratch" / "original_rebuild_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Tavole originali ricostruite: {len(report)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
