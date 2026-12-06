#!/usr/bin/env python3
"""calibrate.py — misura la scala fisica reale di ogni sprite via template
matching della faccia. La faccia ha dimensione fissa: se in una posa è più
grande, quella posa è disegnata a scala maggiore e va ridotta di conseguenza.
Fattore = 1 / best_scale (1.0 = già corretta rispetto a idle)."""
import glob, os, json
import numpy as np
from PIL import Image
from numpy.lib.stride_tricks import sliding_window_view

D = "/home/user/penny/penny/characters/assets"

# ritagli faccia da idle (left, top, right, bottom) — scelti sulla griglia
FACE = {
    "felix": (70, 45, 200, 135),
    "buddy": (85, 65, 210, 160),
    "penny": (12, 90, 62, 165),
}
DOWN = 3  # downsampling per velocità

def gray_rgba(path, down=DOWN):
    im = Image.open(path).convert("RGBA")
    im = im.resize((im.width // down, im.height // down), Image.LANCZOS)
    arr = np.array(im).astype(float) / 255.0
    rgb, a = arr[..., :3], arr[..., 3]
    g = rgb.mean(axis=2) * a + 0.5 * (1 - a)  # composita su grigio
    return g

def ncc_best(I, T0, scales):
    best = (1.0, -2.0)
    for s in scales:
        h, w = max(3, int(T0.shape[0] * s)), max(3, int(T0.shape[1] * s))
        T = np.array(Image.fromarray((T0 * 255).astype(np.uint8)).resize((w, h), Image.LANCZOS)).astype(float) / 255.0
        if T.shape[0] >= I.shape[0] or T.shape[1] >= I.shape[1]:
            continue
        Tm = T - T.mean()
        Tn = np.sqrt((Tm ** 2).sum()) + 1e-8
        win = sliding_window_view(I, T.shape)
        wm = win - win.mean(axis=(2, 3), keepdims=True)
        num = np.einsum("ijkl,kl->ij", wm, Tm, optimize=True)
        den = np.sqrt(np.einsum("ijkl,ijkl->ij", wm, wm, optimize=True)) * Tn + 1e-8
        score = float((num / den).max())
        if score > best[1]:
            best = (s, score)
    return best

results = {}
for pet, box in FACE.items():
    idle = gray_rgba(f"{D}/{pet}_idle.png")
    T0 = idle[box[1] // DOWN:box[3] // DOWN, box[0] // DOWN:box[2] // DOWN]
    res = {}
    for f in sorted(glob.glob(f"{D}/{pet}_*.png")):
        name = os.path.basename(f)[len(pet) + 1:-4]
        if name == "idle":
            res[name] = (1.0, 1.0)
            continue
        I = gray_rgba(f)
        # passa grossolana poi rifinitura
        s, sc = ncc_best(I, T0, np.arange(0.30, 4.01, 0.10))
        s2, sc2 = ncc_best(I, T0, np.arange(max(0.25, s - 0.10), s + 0.101, 0.02))
        if sc2 > sc:
            s, sc = s2, sc2
        res[name] = (round(1.0 / s, 3), round(sc, 3))
    results[pet] = res

for pet, res in results.items():
    print(f"\n=== {pet} ===  (fattore = scala di disegno corretta)")
    for n, (f, sc) in res.items():
        flag = "  ← faccia non trovata!" if sc < 0.55 else ""
        print(f"  {n:9s} fattore {f:5.2f}   (score {sc}){flag}")
json.dump({p: {n: v[0] for n, v in r.items()} for p, r in results.items()},
          open("/tmp/sprite_factors.json", "w"), indent=1)
print("\nfattori salvati in /tmp/sprite_factors.json")
