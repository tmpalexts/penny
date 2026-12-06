#!/usr/bin/env python3
"""
fix_scale.py — pipeline CORRETTA: keying + scala fisica preservata.
Il vecchio metodo (normalizzare ogni sprite a 340px di altezza) DISTRUGGEVA
la scala fisica fra pose diverse. Ora:
  - la BASE definisce l'unità fisica (gatto seduto = 340px)
  - ogni sprite viene scalato per ALLINEARSI alla base (fattori misurati)
  - le sprite rigenerate come "modifica della base" hanno fattore 1.0
  - il canvas finale ha le zampe sul bordo inferiore (pavimento!)
"""
import os, glob
from PIL import Image

SRC = "/home/user/penny/assets_src"
DST = "/home/user/penny/penny/characters/assets"
os.makedirs(DST, exist_ok=True)

# fattori MISURATI (testa/anello) per le sprite NON rigenerate:
# compensano la scala con cui il generatore le ha disegnate
COMPENSATE = {
    "felix": {"blink": 0.96, "groom": 1.11, "happy": 1.02, "sad": 0.94,
              "thinking": 0.96, "walk1": 1.05, "walk2": 1.05, "walk3": 1.05},
    "buddy": {"happy": 0.94, "thinking": 1.04,
              "walk1": 1.09, "walk2": 1.09, "walk3": 1.09},
    "penny": {},
}
# le rigenerate come modifica della base hanno la scala GIUSTA (1.0)
ALIAS = {"base": "idle"}
CANVAS_H = 340   # il gatto seduto riempie 340px: unità fisica del mondo

def key_green(img):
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
                alpha = int(255 * (42 - greenness) / 28)
                gg = min(g, (r + b) // 2 + 10)
                px[x, y] = (r, gg, b, alpha)
            elif g > max(r, b):
                px[x, y] = (r, min(g, (r + b) // 2 + 18), b, a)
    return img

def autocrop(img, pad=6):
    bbox = img.getbbox()
    if not bbox:
        return img
    l, t, r, b = bbox
    return img.crop((max(0, l - pad), max(0, t - pad),
                     min(img.width, r + pad), min(img.height, b + pad)))

count = 0
for pet in ("felix", "buddy", "penny"):
    # 1) la BASE definisce l'unità fisica
    base = autocrop(key_green(Image.open(f"{SRC}/{pet}_base.png")))
    k = CANVAS_H / base.height
    print(f"{pet}: base art {base.width}x{base.height} → k={k:.4f}")

    for src_path in sorted(glob.glob(f"{SRC}/{pet}_*.png")):
        st = os.path.basename(src_path)[len(pet) + 1:-4]
        if st.startswith("_"):
            continue
        img = autocrop(key_green(Image.open(src_path)))
        f = COMPENSATE.get(pet, {}).get(st, 1.0)
        s = k * f
        nw = max(1, int(round(img.width * s)))
        nh = max(1, int(round(img.height * s)))
        img = img.resize((nw, nh), Image.LANCZOS)
        # canvas: zampe sul bordo inferiore, centrato orizzontalmente
        ch = max(CANVAS_H, nh)
        canvas = Image.new("RGBA", (nw, ch), (0, 0, 0, 0))
        canvas.paste(img, (0, ch - nh), img)   # bottom-anchored!
        name = ALIAS.get(st, st)
        canvas.save(f"{DST}/{pet}_{name}.png", optimize=True)
        count += 1
        print(f"  ✓ {pet}_{name}.png  ({nw}x{ch}, fattore {f})")
print(f"{count} sprite a scala fisica salvate ✅")
