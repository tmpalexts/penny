#!/usr/bin/env python3
"""cut_rig_parts.py — taglia i fogli delle parti in PNG RGBA per il rig 2D.

- Sfondo bianco → trasparente (flood fill dai bordi: i bianchi INTERNI restano!)
- Segmentazione a griglia (righe × colonne per fasce di vuoto)
- Il buio della pupilla nel pezzo testa viene rimosso (cicatricizzato con la
  pelliccia circostante) e salvato come pezzo 'pupil' da muovere con lo sguardo
"""
import json
from collections import deque

import numpy as np
from PIL import Image, ImageDraw

ASSETS = "/home/user/penny/penny/characters/assets"
CHARS = {"nina": "rig_felix_parts_src", "buddy": "rig_buddy_parts_src"}
# nomi dei pezzi in ordine di lettura (riga 1 e riga 2)
# layout reale dei fogli: 3 righe (2 + 3 + 5 pezzi), ordine diverso per personaggio
CHAR_ROWS = {
    "nina": [["body", "head"], ["ear", "tail_base", "tail_tip"],
             ["leg_fu", "leg_fl", "leg_hu", "leg_hl", "pupil"]],
    "buddy": [["body", "head"], ["tail_base", "ear", "tail_tip"],
              ["leg_fu", "leg_fl", "leg_hu", "leg_hl", "pupil"]],
}


def key_background(im: Image.Image, thresh=30) -> Image.Image:
    rgb = np.array(im.convert("RGB")).astype(int)
    h, w, _ = rgb.shape
    near_white = (rgb.min(axis=2) > 255 - thresh) & (np.ptp(rgb, axis=2) < 26)
    bg = np.zeros((h, w), bool)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if near_white[y, x] and not bg[y, x]:
                bg[y, x] = True
                q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if near_white[y, x] and not bg[y, x]:
                bg[y, x] = True
                q.append((y, x))
    while q:
        y, x = q.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and near_white[ny, nx] and not bg[ny, nx]:
                bg[ny, nx] = True
                q.append((ny, nx))
    alpha = np.where(bg, 0, 255).astype(np.uint8)
    out = np.dstack([np.array(im.convert("RGB")), alpha])
    return Image.fromarray(out, "RGBA")


def connected_components(mask):
    """Componenti connesse 8-vicine: ritorna bbox + centro per ciascuna."""
    h, w = mask.shape
    lab = np.zeros((h, w), int)
    out = []
    cur = 0
    for y in range(h):
        for x in range(w):
            if mask[y, x] and not lab[y, x]:
                cur += 1
                q = deque([(y, x)])
                lab[y, x] = cur
                x0 = x1 = x
                y0 = y1 = y
                n = 0
                while q:
                    cy, cx = q.popleft()
                    n += 1
                    x0, x1 = min(x0, cx), max(x1, cx)
                    y0, y1 = min(y0, cy), max(y1, cy)
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            ny, nx = cy + dy, cx + dx
                            if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not lab[ny, nx]:
                                lab[ny, nx] = cur
                                q.append((ny, nx))
                out.append(dict(x0=x0, x1=x1 + 1, y0=y0, y1=y1 + 1, w=x1 + 1 - x0, h=y1 + 1 - y0,
                                cx=(x0 + x1) / 2, cy=(y0 + y1) / 2, n=n, id=cur))
    return out, lab


def bands(mask_1d, min_gap=8):
    """Indici [start, end) delle fasce con contenuto, separate da vuoti >= min_gap."""
    idx = np.where(mask_1d)[0]
    if len(idx) == 0:
        return []
    out, start, prev = [], idx[0], idx[0]
    for i in idx[1:]:
        if i - prev > min_gap:
            out.append((start, prev + 1))
            start = i
        prev = i
    out.append((start, prev + 1))
    return out


def find_pupil(head_rgba):
    """Trova la pupilla: blob scuro tondo più in alto nella testa (niente naso)."""
    rgb = np.array(head_rgba.convert("RGB")).astype(int)
    alpha = np.array(head_rgba.split()[-1])
    lum = rgb.mean(axis=2)
    dark = (lum < 100) & (alpha > 200)
    h, w = dark.shape
    dark[int(h * 0.60):, :] = False
    comps, lab = connected_components(dark)
    comps = [c for c in comps if c["n"] >= 60 and c["w"] < w * 0.45]
    if not comps:
        return None
    # il più alto (pupilla sopra il naso), poi il più grande
    comps.sort(key=lambda c: (c["y0"], -c["n"]))
    c = comps[0]
    ys, xs = np.where(lab == c["id"])
    return dict(cx=float(xs.mean()), cy=float(ys.mean()), r=max(2.0, (c["n"] / 3.14159) ** 0.5),
                x0=int(xs.min()), x1=int(xs.max()) + 1, y0=int(ys.min()), y1=int(ys.max()) + 1)


def scarify_pupil(head_rgba: Image.Image, pup: dict) -> Image.Image:
    """Rimuove la pupilla dipinta (la ricopre con il colore dell'occhio)."""
    im = head_rgba.copy()
    px = im.load()
    x0, x1, y0, y1 = pup["x0"], pup["x1"], pup["y0"], pup["y1"]
    # colore dell'occhio: campioni luminosi nell'anello attorno alla pupilla
    ring = []
    for y in range(max(0, y0 - 8), min(im.height, y1 + 8)):
        for x in range(max(0, x0 - 8), min(im.width, x1 + 8)):
            r, g, b, a = px[x, y]
            if a > 200 and (r + g + b) / 3 > 150:
                ring.append((r, g, b))
    fill = tuple(int(np.median([c[i] for c in ring])) for i in range(3)) if ring else (250, 250, 250)
    for y in range(max(0, y0 - 2), min(im.height, y1 + 2)):
        for x in range(max(0, x0 - 2), min(im.width, x1 + 2)):
            r, g, b, a = px[x, y]
            if a > 0 and (r + g + b) / 3 < 150:
                px[x, y] = (fill[0], fill[1], fill[2], a)
    return im, fill


def main():
    meta = {}
    for char, sheet in CHARS.items():
        im = Image.open(f"/home/user/research/{sheet}.png")
        im = key_background(im)
        alpha = np.array(im.split()[-1])
        mask = alpha > 40
        comps, lab = connected_components(mask)
        # pulisci componenti piccole (testo, residui): restano solo i pezzi veri
        for c in comps:
            if c["n"] <= 250:
                lab[c["id"]] = 0 if False else lab[c["id"]]
        small = np.isin(lab, [c["id"] for c in comps if c["n"] <= 250])
        mask = mask & ~small
        # griglia a proiezioni: 2 righe × 5 colonne separate da vuoti
        rows = bands(mask.sum(axis=1) > 2, min_gap=14)
        rows = [r for r in rows if (r[1] - r[0]) > 40]
        rowspec = CHAR_ROWS[char]
        assert len(rows) == len(rowspec), f"{char}: {len(rows)} righe: {rows}"
        pieces = {}
        for ri, (y0, y1) in enumerate(rows):
            cols = bands(mask[y0:y1].sum(axis=0) > 2, min_gap=14)
            cols = [c for c in cols if (c[1] - c[0]) > 20]
            names = rowspec[ri]
            assert len(cols) == len(names), f"{char} riga{ri}: {len(cols)} pezzi {cols}, attesi {len(names)}"
            for (x0, x1), name in zip(cols, names):
                piece = im.crop((x0 - 2, y0 - 2, x1 + 2, y1 + 2))
                pieces[name] = piece
        # pupilla: rimuovi dalla testa e salva a parte
        pup = find_pupil(pieces["head"])
        if pup:
            head2, fill = scarify_pupil(pieces["head"], pup)
            pieces["head"] = head2
            pieces["pupil"] = Image.new("RGBA", (int(pup["r"]) * 2 + 2, int(pup["r"]) * 2 + 2), (0, 0, 0, 0))
            d = ImageDraw.Draw(pieces["pupil"])
            d.ellipse([1, 1, int(pup["r"]) * 2, int(pup["r"]) * 2],
                      fill=(35, 38, 56, 255))
        m = {}
        for name, piece in pieces.items():
            path = f"{ASSETS}/rig_{char}_{name}.png"
            piece.save(path)
            m[name] = dict(w=piece.width, h=piece.height)
        if pup:
            m["head_eye"] = dict(cx=pup["cx"], cy=pup["cy"], r=pup["r"])
        meta[char] = m
        print(f"{char}: {len(pieces)} pezzi tagliati ✅", {k: (v['w'], v['h']) for k, v in m.items() if 'w' in v})

    # montaggio di verifica
    for char in CHARS:
        pieces = {n: Image.open(f"{ASSETS}/rig_{char}_{n}.png") for n in CHAR_ROWS[char][0] + CHAR_ROWS[char][1] + CHAR_ROWS[char][2]}
        W = sum(p.width for p in pieces.values()) + 20 * len(pieces)
        H = max(p.height for p in pieces.values()) + 20
        sheet = Image.new("RGBA", (W, H), (60, 66, 90, 255))
        x = 10
        for n in CHAR_ROWS[char][0] + CHAR_ROWS[char][1] + CHAR_ROWS[char][2]:
            p = pieces[n]
            sheet.paste(p, (x, (H - p.height) // 2), p)
            x += p.width + 20
        sheet.convert("RGB").save(f"/tmp/cut_{char}_montage.png")
    with open(f"{ASSETS}/rig_parts_meta.json", "w") as f:
        json.dump(meta, f, indent=1)
    print("meta salvato ✅")


if __name__ == "__main__":
    main()
