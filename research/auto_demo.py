#!/usr/bin/env python3
"""
auto_demo.py — DEMO AUTONOMIA REALE: il cervello agisce da solo,
guidato dal ritmo vitale (rhythm.py). Nessuna scrittura: solo comportamento
spontaneo, imprevedibile, con curiosità vere su duck.ai.
"""
import os, sys, logging, time
logging.basicConfig(level=logging.WARNING)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, '/home/user/penny')

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap, QPainter, QColor, QLinearGradient
from PySide6.QtCore import QPoint, QSettings, Qt

app = QApplication(sys.argv)
app.setApplicationName("Penny"); app.setOrganizationName("Penny")
s = QSettings(); s.clear()

from penny.app import World

OUT = "/home/user/penny/screenshots"
os.makedirs(OUT, exist_ok=True)
W, H = 820, 460
BAR_TOP = H - 74

def desktop():
    img = QPixmap(W, H)
    p = QPainter(img)
    g = QLinearGradient(0, 0, W, H)
    g.setColorAt(0, QColor("#2c3350")); g.setColorAt(1, QColor("#141826"))
    p.fillRect(img.rect(), g)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 14))
    p.drawRoundedRect(30, 30, 300, 220, 10, 10)
    p.setBrush(QColor(255, 255, 255, 20))
    p.drawRoundedRect(30, 30, 300, 28, 10, 10)
    for i in range(6):
        p.setBrush(QColor(255, 255, 255, 24 + (i % 3) * 12))
        p.drawRoundedRect(50, 80 + i * 28, 150 + (i * 41) % 120, 9, 4, 4)
    p.setBrush(QColor(255, 255, 255, 18))
    p.drawRoundedRect(420, 60, 340, 180, 10, 10)
    p.setBrush(QColor(120, 200, 160, 30))
    p.drawRoundedRect(0, BAR_TOP, W, H - BAR_TOP, 0, 0)
    p.end()
    return img

BASE = desktop()
KEY = sys.argv[1] if len(sys.argv) > 1 else "felix"

world = World(s, ["demo"])
world.build(KEY)
for w in world.wins:
    if w.character_key != KEY:
        w.hide()
pet = [w for w in world.wins if w.character_key == KEY][0]
pet.custom_floor = BAR_TOP - pet.height()
pet.move(70, pet.floor_y())
pet.show()

# IL CERVELLO GIRA DA SOLO — comportamento spontaneo (ritmo compresso per la demo)
brain = pet.brain
brain._needs.stop()               # niente decadimento nei 40s della demo
_orig_pause = brain.rhythm.next_pause_ms
brain.rhythm.next_pause_ms = \
    lambda action, now=None: max(1100, int(_orig_pause(action, now) / 3.4))
brain._timer.start(1500)          # decisioni spontanee

frames = []
def grab():
    canvas = BASE.copy()
    p = QPainter(canvas)
    if pet.bubble.isVisible():
        p.drawPixmap(pet.bubble.pos() - QPoint(20, 20), pet.bubble.grab())
    p.drawPixmap(pet.pos() - QPoint(20, 20), pet.grab())
    p.end()
    path = f"/tmp/av_{len(frames):03d}.jpg"
    canvas.save(path, "JPG", 92)
    frames.append(path)

print("cattura 38s di autonomia reale…")
t0 = time.time()
last = 0.0
while (time.time() - t0) < 38.0:
    app.processEvents()
    el = time.time() - t0
    if el - last >= 0.04:          # 25 fps reali
        last = el
        grab()
    else:
        time.sleep(0.004)

import imageio.v2 as imageio
out = f"{OUT}/demo_{KEY}_autonomia.mp4"
with imageio.get_writer(out, fps=25, quality=8, macro_block_size=1) as wtr:
    for f in frames:
        wtr.append_data(imageio.imread(f))
print(f"demo_{KEY}_autonomia.mp4 salvata ({os.path.getsize(out)/1024:.0f} KB, "
      f"{len(frames)} frame) ✅")
print("azioni eseguite dal cervello:", brain._last_action,
      "| storia:", " ".join(a[:4] for a in brain.rhythm._seq[-14:]))
