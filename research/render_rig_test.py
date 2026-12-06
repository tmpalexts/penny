#!/usr/bin/env python3
"""render_rig_test.py — prova visiva del rig: pose e passo, senza app."""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, "/home/user/penny")

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap, QPainter, QColor
from PySide6.QtCore import Qt

app = QApplication(sys.argv)

from penny.rig import Rig

def render(char, state, speed=0.0, frames=1, facing=1):
    W, H = 460, 330
    rig = Rig(char)
    rig.set_state(state)
    rig.set_speed(speed)
    rig.sync_root(0.0)
    rig.set_cursor(300, 60, True)
    dt = 1 / 30
    for _ in range(frames):
        rig.sync_root(rig.root_x + speed * dt)
        rig.update(dt)
    pix = QPixmap(W, H)
    pix.fill(QColor("#232840"))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    # linea del pavimento
    p.setPen(QColor(120, 200, 160, 120))
    p.drawLine(0, H - 1, W, H - 1)
    rig.paint(p, W, H, facing)
    p.end()
    return pix

scenes = [
    ("stand", 0, 40), ("walk lento", 180, 30), ("walk veloce", 560, 30),
    ("sit", 0, 40), ("dangle", 0, 30), ("playbow/wash", 0, 40),
]
state_for = {"stand": "stand", "walk lento": "walk", "walk veloce": "walk",
             "sit": "sit", "dangle": "dangle", "playbow/wash": "play"}

sheet = QPixmap(460 * 3, 330 * 4)
sheet.fill(QColor("#141826"))
p = QPainter(sheet)
row = 0
for char in ("nina", "buddy"):
    for i, (label, speed, frames) in enumerate(scenes):
        pix = render(char, state_for[label], speed, frames)
        col = i % 3
        if i == 3:
            row += 1
        p.drawPixmap(col * 460, row * 330, pix)
        p.setPen(Qt.GlobalColor.white)
        p.drawText(col * 460 + 12, row * 330 + 24, f"{char} — {label}")
    row += 1
p.end()
sheet.save("/home/user/research/rig_test_sheet.png")
print("rig_test_sheet.png ✅")
