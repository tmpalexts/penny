#!/usr/bin/env python3
"""key_assets.py — rimuove lo sfondo chroma-green, ritaglia e rende
gli sprite trasparenti per il desktop pet."""
import os
from PIL import Image

SRC = "/home/user/penny/assets_src"
DST = "/home/user/penny/penny/characters/assets"
os.makedirs(DST, exist_ok=True)

STATES = ["base", "happy", "thinking", "sad", "blink", "sleep", "dangle", "groom", "play", "doodle", "walk1", "walk2", "walk3", "rear"]
ALIAS = {"base": "idle"}

def key_green(img: Image.Image) -> Image.Image:
    img = img.convert("RGBA")
    px = img.load()
    w, h = img.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            greenness = g - max(r, b)
            if greenness > 42:
                px[x, y] = (r, g, b, 0)
            elif greenness > 14:
                # bordi sfumati: alpha proporzionale + despill
                alpha = int(255 * (42 - greenness) / 28)
                gg = min(g, (r + b) // 2 + 10)
                px[x, y] = (r, gg, b, alpha)
            elif g > max(r, b):
                # leggero despill anche sui peli
                px[x, y] = (r, min(g, (r + b) // 2 + 18), b, a)
    return img

def autocrop(img: Image.Image, pad: int = 6) -> Image.Image:
    bbox = img.getbbox()
    if not bbox:
        return img
    l, t, r, b = bbox
    l = max(0, l - pad); t = max(0, t - pad)
    r = min(img.width, r + pad); b = min(img.height, b + pad)
    return img.crop((l, t, r, b))

count = 0
for pet in ("penny", "felix", "buddy"):
    for st in STATES:
        src = f"{SRC}/{pet}_{st}.png"
        if not os.path.exists(src):
            print(f"  (manca {pet}_{st} — salto)")
            continue
        img = Image.open(src)
        img = key_green(img)
        img = autocrop(img)
        # altezza ~340 px (finestra pet comoda, nitida su schermi HiDPI)
        nh = 340
        nw = int(img.width * nh / img.height)
        img = img.resize((nw, nh), Image.LANCZOS)
        name = ALIAS.get(st, st)
        img.save(f"{DST}/{pet}_{name}.png", optimize=True)
        count += 1
        print(f"  ✓ {pet}_{name}.png  ({nw}x{nh})")
print(f"{count} sprite trasparenti salvati in {DST} ✅")
