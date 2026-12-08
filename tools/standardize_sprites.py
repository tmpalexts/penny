#!/usr/bin/env python3
"""Porta gli sprite alla convenzione unica di tela, scala e pavimento.

Nina e Buddy hanno come unica sorgente le rese dei rispettivi GLB forniti:
nessuna tavola 2D, rotazione planare o vecchia texture può rientrare nella
pubblicazione.  Per Penny restano invece valide le tavole originali.
Le pose di interazione e le varianti laterali sono già renderizzate dal
modello volumetrico e vengono soltanto ricentrate sulla tela comune.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from original_sources import original_name
from PIL import Image
from scipy import ndimage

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
    "penny": [
        "idle",
        "blink",
        "happy",
        "sad",
        "sleep",
        "thinking",
        "doodle",
        "walk1",
        "walk2",
        "walk3",
        "rear",
        "laugh",
        "dance",
        "angry",
        "belly",
        "play",
    ],
}
# Stati che non hanno una tavola originale: restano le rese del modello
# volumetrico, ricentrate sulla tela comune.
RENDERED_STATES = {
    "nina": ["laugh", "dance", "angry", "belly", "play"],
    "buddy": ["laugh", "dance", "angry", "belly"],
    "penny": ["walk1", "walk2", "walk3", "rear", "laugh", "dance", "angry", "belly", "play"],
}
INTERACTION = ["grab", "lift", "rise", "dangle", "held", "fall"]
SIDE_STATES = ["lift", "rise", "dangle", "held", "fall"]
# Penny non pubblica un doppione di ``play``: il gioco usa ``doodle``.
# Nina e Buddy, invece, usano i modelli 3D forniti e hanno uno stato
# ``play`` proprio, reso dalla clip Bow.
STALE_RENDERED = ("penny_play",)
PROVIDED_3D = {"nina", "buddy"}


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
    # La tavola originale è la sorgente autorevole: non va despillerata,
    # inpaintata o "riparata". Conserviamo i pixel disegnati e cambiamo
    # soltanto ritaglio, scala e ancoraggio.
    image = rgba(path)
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
    image = rgba(path)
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


def clean_published(image: Image.Image, close_all_holes: bool = False) -> Image.Image:
    """Rifinitura finale dopo il ricampionamento.

    Il resize può riaprire micro-buchi e creare frange verdi.  Sulle tavole
    originali si chiudono i difetti fino a 128 pixel, preservando i vuoti
    anatomici più grandi.  Sui rendering 3D, invece, la texture sorgente è
    già piena: ogni buco chiuso è una lacuna di rasterizzazione e va
    richiuso, qualunque dimensione abbia.  Il despill resta limitato alla
    banda del bordo.
    """
    rgba = np.array(image.convert("RGBA"))
    for _ in range(8):
        alpha = rgba[:, :, 3]
        solid = alpha > 16
        labels, count = ndimage.label(solid)
        if count:
            sizes = np.bincount(labels.ravel())
            keep = sizes >= 12
            keep[0] = False
            solid = keep[labels]
        holes = ndimage.binary_fill_holes(solid) & ~solid
        labels, count = ndimage.label(holes)
        if count:
            sizes = np.bincount(labels.ravel())
            if close_all_holes:
                # Su un rendering 3D ogni buco chiuso e' una lacuna di
                # rasterizzazione; sulle tavole originali si conserva
                # invece il limite prudente per i vuoti anatomici.
                fill_ids = [index for index in range(1, count + 1) if sizes[index] >= 1]
            else:
                # Anche 1-3 pixel, se completamente circondati, sono quasi
                # sempre artefatti del ricampionamento e non disegno.
                fill_ids = [index for index in range(1, count + 1) if 1 <= sizes[index] <= 128]
            holes = np.isin(labels, fill_ids)
        if not holes.any():
            rgba[:, :, 3][~solid] = 0
            break
        bgr = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2BGR)
        repaired = cv2.inpaint(bgr, holes.astype(np.uint8) * 255, 5, cv2.INPAINT_TELEA)
        rgb = cv2.cvtColor(repaired, cv2.COLOR_BGR2RGB)
        rgba[:, :, :3][holes] = rgb[holes]
        rgba[:, :, 3][holes] = 255
        rgba[:, :, 3][~solid & ~holes] = 0
        rgba[rgba[:, :, 3] <= 2, :3] = 0
    rgba[rgba[:, :, 3] <= 2, :3] = 0
    # Despill limitato ai pixel di bordo: la pelliccia verde interna resta.
    edge = ndimage.binary_dilation(rgba[:, :, 3] > 0, iterations=2)
    edge &= rgba[:, :, 3] < 255
    rgb = rgba[:, :, :3].astype(np.float32)
    peak = np.maximum(rgb[:, :, 0], rgb[:, :, 2])
    limit = peak * 1.04 + 2.0
    fix = edge & (rgb[:, :, 1] > peak * 1.10 + 4.0)
    rgb[:, :, 1] = np.where(fix, limit, rgb[:, :, 1])
    rgba[:, :, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    rgba[rgba[:, :, 3] <= 2, :3] = 0
    return Image.fromarray(rgba, "RGBA")


def write(
    path: Path,
    image: Image.Image,
    clean: bool = False,
    close_all_holes: bool = False,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Le tavole originali non passano dalla pulizia: buchi anatomici,
    # trasparenze e colori fanno parte del disegno. La rifinitura serve
    # soltanto alle rese raster 3D, che possono avere lacune di sampling.
    if clean:
        image = clean_published(image, close_all_holes=close_all_holes)
    image.save(path, optimize=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--keep-generated",
        action="store_true",
        help="non ricreare le varianti laterali dalle pose base",
    )
    args = parser.parse_args()

    for stale in STALE_RENDERED:
        (ASSETS / f"{stale}.png").unlink(missing_ok=True)

    report: dict[str, dict] = {}
    for who, base_states in BASE_STATES.items():
        # Unione ordinata: le tavole originali hanno priorità; gli stati
        # soltanto renderizzati vengono comunque portati sulla tela comune.
        states = list(dict.fromkeys(base_states + RENDERED_STATES.get(who, [])))
        for state in states:
            name = f"{who}_{state}"
            if name in STALE_RENDERED:
                continue
            canonical = original_name(who, state)
            src = ORIGINALS / f"{canonical}.png"
            if who not in PROVIDED_3D and src.exists():
                image = normalize_original(src)
                rendered = False
            else:
                # Nina e Buddy arrivano dai GLB allegati: la resa 3D è la
                # sorgente autorevole anche per gli stati che un tempo
                # avevano una tavola originale.  Per Penny restano valide
                # soltanto le pose senza una tavola originale pulita.
                src = ASSETS / f"{name}.png"
                if not src.exists():
                    raise FileNotFoundError(f"Sprite sorgente mancante: {name}")
                image = normalize_existing(src)
                rendered = True
            write(ASSETS / f"{name}.png", image, clean=rendered, close_all_holes=rendered)
            report[name] = {
                "source": str(src.relative_to(ROOT)),
                "canvas": [SIZE, SIZE],
                "rendered_cleanup": rendered,
            }

    # Le cinque pose di presa/caduta non hanno una tavola originale pulita:
    # restano le rese raster del modello volumetrico, ma vengono uniformate a
    # tela e pavimento.  Il dangle di Nina e Buddy ha invece una tavola
    # originale e torna a essere la sorgente preferita.
    for who in ("nina", "buddy", "penny"):
        for state in INTERACTION:
            name = f"{who}_{state}"
            original = ORIGINALS / f"{name}.png"
            current = ASSETS / f"{name}.png"
            rendered = False
            if who not in PROVIDED_3D and original.exists():
                image = normalize_original(original)
                source = str(original.relative_to(ROOT))
            elif current.exists():
                image = normalize_existing(current)
                source = str(current.relative_to(ROOT))
                rendered = True
            else:
                raise FileNotFoundError(f"Pose sorgente mancante: {name}")
            write(ASSETS / f"{name}.png", image, clean=rendered, close_all_holes=rendered)
            report[name] = {
                "source": source,
                "canvas": [SIZE, SIZE],
                "rendered_cleanup": rendered,
            }

    if not args.keep_generated:
        for who in ("nina", "buddy", "penny"):
            for state in SIDE_STATES:
                base_name = f"{who}_{state}"
                for suffix, degrees in (("left", 11), ("right", -11)):
                    name = f"{base_name}_{suffix}"
                    if who in PROVIDED_3D:
                        # Le varianti laterali sono già state renderizzate
                        # dal GLB con uno yaw reale in render_sprites3d.
                        # Non ruotare in 2D una tavola: si perderebbe il
                        # volume e si reintrodurrebbe un asset non 3D.
                        src = ASSETS / f"{name}.png"
                        image = normalize_existing(src)
                        write(
                            ASSETS / f"{name}.png",
                            image,
                            clean=True,
                            close_all_holes=True,
                        )
                        report[name] = {
                            "source": str(src.relative_to(ROOT)),
                            "yaw_degrees": degrees,
                            "canvas": [SIZE, SIZE],
                            "rendered_cleanup": True,
                        }
                    else:
                        base = rgba(ASSETS / f"{base_name}.png")
                        image = rotate_side(base, degrees)
                        write(ASSETS / f"{name}.png", image)
                        report[name] = {
                            "source": base_name,
                            "rotation": degrees,
                            "canvas": [SIZE, SIZE],
                            "rendered_cleanup": False,
                        }

    (ROOT / ".scratch").mkdir(exist_ok=True)
    (ROOT / ".scratch" / "sprite_build_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Sprite normalizzati: {len(report)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
