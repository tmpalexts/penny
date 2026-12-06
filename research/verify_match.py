#!/usr/bin/env python3
"""verify_match.py — per le sprite sospette, mostra il template della faccia
(rosso) accanto alla regione trovata dal matcher (verde) alla STESSA scala:
se combaciano, il fattore misurato è giusto."""
import numpy as np
from PIL import Image, ImageDraw
from numpy.lib.stride_tricks import sliding_window_view

D = "/home/user/penny/penny/characters/assets"
DOWN = 3
FACE = {
    "felix": (70, 45, 200, 135),
    "buddy": (85, 65, 210, 160),
}
SUSPECTS = {
    "felix": ["rear", "sleep", "walk1"],
    "buddy": ["rear", "sleep", "walk1", "walk2", "walk3", "dangle"],
}

def gray_rgba(path, down=DOWN):
    im = Image.open(path).convert("RGBA")
    im = im.resize((im.width // down, im.height // down), Image.LANCZOS)
    arr = np.array(im).astype(float) / 255.0
    rgb, a = arr[..., :3], arr[..., 3]
    return rgb.mean(axis=2) * a + 0.5 * (1 - a)

def ncc_best(I, T0, scales):
    best = (1.0, -2.0, 0, 0)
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
        i, j = np.unravel_index(np.argmax(num / den), num.shape)
        score = float((num / den)[i, j])
        if score > best[1]:
            best = (s, score, i, j)
    return best

for pet, names in SUSPECTS.items():
    box = FACE[pet]
    idle = gray_rgba(f"{D}/{pet}_idle.png")
    T0 = idle[box[1] // DOWN:box[3] // DOWN, box[0] // DOWN:box[2] // DOWN]
    rows = []
    for name in names:
        I = gray_rgba(f"{D}/{pet}_{name}.png")
        s, sc, i, j = ncc_best(I, T0, np.arange(0.30, 4.01, 0.05))
        h, w = max(3, int(T0.shape[0] * s)), max(3, int(T0.shape[1] * s))
        T = np.array(Image.fromarray((T0 * 255).astype(np.uint8)).resize((w, h), Image.LANCZOS)).astype(float) / 255.0
        found = I[i:i + h, j:j + w]
        # template e regione trovata affiancate, stessa altezza (120px)
        def to_img(a):
            im = Image.fromarray((a * 255).astype(np.uint8)).convert("RGB")
            return im.resize((int(im.width * 120 / im.height), 120), Image.LANCZOS)
        t_img, f_img = to_img(T), to_img(found)
        c = Image.new("RGB", (t_img.width + f_img.width + 24, 150), (30, 34, 52))
        c.paste(t_img, (8, 15)); c.paste(f_img, (t_img.width + 16, 15))
        dr = ImageDraw.Draw(c)
        dr.text((8, 0), f"{pet}_{name}: scale {s:.2f} -> fattore {1/s:.2f} (score {sc:.2f})", fill=(255, 220, 120))
        rows.append(c)
    W = max(r.width for r in rows)
    out = Image.new("RGB", (W, sum(r.height for r in rows)), (30, 34, 52))
    y = 0
    for r in rows:
        out.paste(r, (0, y)); y += r.height
    out.save(f"/tmp/verify_{pet}.png")
    print(pet, "ok", names)
