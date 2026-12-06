#!/usr/bin/env python3
"""
move_demo.py — DEMO MOVIMENTI: camminata naturale sul pavimento (la barra
inferiore!), svolte, fisica del salto, gesti e sonno. 30 fps reali in MP4.
Uso: python3 move_demo.py [felix|buddy|penny]
"""
import os, sys, logging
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
from penny.characters.base import Mood

OUT = "/home/user/penny/screenshots"
os.makedirs(OUT, exist_ok=True)

W, H = 820, 460
BAR_TOP = H - 74   # la barra inferiore: il pavimento dei nostri amici

def desktop():
    img = QPixmap(W, H)
    p = QPainter(img)
    g = QLinearGradient(0, 0, W, H)
    g.setColorAt(0, QColor("#2c3350")); g.setColorAt(1, QColor("#141826"))
    p.fillRect(img.rect(), g)
    # parete + pavimento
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
HELLO = {
    "felix": ("Guarda come cammino! 🐱", "Su, andiamo!"),
    "buddy": ("Guarda come corro! 🐶", "Su, andiamo!"),
    "penny": ("Guarda come mi muovo! ✏️", "Su, andiamo!"),
}.get(KEY, ("Eccomi!", "Su, andiamo!"))

world = World(s, ["demo"])
world.build(KEY)
for w in world.wins:
    w.brain._timer.stop(); w.brain._needs.stop()
    if w.character_key != KEY:
        w.hide()
pet = [w for w in world.wins if w.character_key == KEY][0]
# LA BARRA INFERIORE È IL PAVIMENTO: mai dietro, mai sotto.
pet.custom_floor = BAR_TOP - pet.height()
pet.move(70, pet.floor_y())
pet.show()

frames = []

def grab(win):
    canvas = BASE.copy()
    p = QPainter(canvas)
    if win.bubble.isVisible():
        p.drawPixmap(win.bubble.pos() - QPoint(20, 20), win.bubble.grab())
    p.drawPixmap(win.pos() - QPoint(20, 20), win.grab())
    p.end()
    path = f"/tmp/mv_{len(frames):03d}.jpg"
    canvas.save(path, "JPG", 92)
    frames.append(path)

def run_capture(win, ms, step=33):
    """Cattura a 30 fps: la vera fluidità si vede solo al passo giusto!"""
    import time
    t0 = time.time()
    last = 0.0
    while (time.time() - t0) * 1000 < ms:
        app.processEvents()
        el = (time.time() - t0) * 1000
        if el - last >= step:
            last = el
            grab(win)
        else:
            time.sleep(0.005)

FLOOR = pet.floor_y()

# 1) saluto (in piedi sulla barra)
pet.say(HELLO[0], mood=Mood.HAPPY, instant=True)
run_capture(pet, 900)
grab(pet)

# 2) camminata in profilo lungo il pavimento, verso destra
pet.say(HELLO[1], mood=Mood.IDLE, instant=True)
pet.brain.walk_to(QPoint(560, FLOOR))
run_capture(pet, 3600)

# 3) si volta e cammina verso sinistra
pet.brain.walk_to(QPoint(150, FLOOR))
run_capture(pet, 3600)

# 4) si ferma a guardare intorno
pet.pet.set_mood(Mood.THINKING)
pet.say("Mmh, cosa c'è di là?", mood=Mood.THINKING, instant=True)
run_capture(pet, 1100)

# 5) azione caratteristica (toeletta / palla / disegno)
pet.brain.do_signature()
run_capture(pet, 1500)

# 6) SALTO con fisica vera — parte e atterra sulla barra
pet.brain.do_jump()
run_capture(pet, 1300)

# 7) ballettino
pet.brain.do_gesture()
run_capture(pet, 1600)

# 8) coccola e pisolino (si rannicchia sulla barra)
pet.brain.on_user_interaction()
pet.say("Che bello… ora dormo un po'. Zzz…", mood=Mood.HAPPY, instant=True)
run_capture(pet, 1000)
pet.brain.sleep()
run_capture(pet, 1200)

print("frame:", len(frames))

# ---- MP4 a 30 fps: la fluidità vera, perfetta sul telefono ----
import imageio.v2 as imageio
out = f"{OUT}/demo_{KEY}_moves.mp4"
with imageio.get_writer(out, fps=30, quality=8, macro_block_size=1) as wtr:
    for f in frames:
        wtr.append_data(imageio.imread(f))
kb = os.path.getsize(out) / 1024
print(f"demo_{KEY}_moves.mp4 salvata ({kb:.0f} KB) ✅")
