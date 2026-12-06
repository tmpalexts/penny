#!/usr/bin/env python3
"""make_shots.py — schermate ufficiali del prodotto con gli asset CORRENTI."""
import os, sys, logging
logging.basicConfig(level=logging.ERROR)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, '/home/user/penny')

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap, QPainter, QColor, QLinearGradient
from PySide6.QtCore import QSettings, QPoint, Qt

app = QApplication(sys.argv)
app.setApplicationName("Penny"); app.setOrganizationName("Penny")
s = QSettings(); s.clear()

from penny.app import World
from penny.characters.base import Mood

OUT = "/home/user/penny/screenshots"
W, H = 1280, 720
BAR = H - 110

def desktop():
    img = QPixmap(W, H)
    p = QPainter(img)
    g = QLinearGradient(0, 0, W, H)
    g.setColorAt(0, QColor("#2c3350")); g.setColorAt(1, QColor("#141826"))
    p.fillRect(img.rect(), g)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 14))
    p.drawRoundedRect(50, 50, 460, 330, 14, 14)
    p.setBrush(QColor(255, 255, 255, 20))
    p.drawRoundedRect(50, 50, 460, 42, 12, 12)
    for i in range(7):
        p.setBrush(QColor(255, 255, 255, 24 + (i % 3) * 12))
        p.drawRoundedRect(80, 120 + i * 38, 220 + (i * 53) % 160, 12, 5, 5)
    p.setBrush(QColor(255, 255, 255, 18))
    p.drawRoundedRect(640, 90, 540, 270, 14, 14)
    p.setBrush(QColor(120, 200, 160, 30))
    p.drawRoundedRect(0, BAR, W, H - BAR, 0, 0)
    p.end()
    return img

BASE = desktop()

def grab_w(widget):
    """Cattura affidabile: render() forza paintEvent anche su sfondi traslucidi."""
    pix = QPixmap(widget.size())
    pix.fill(Qt.GlobalColor.transparent)
    widget.render(pix)
    return pix
world = World(s, ["demo"])
world.build("nina")
wins = {w.character_key: w for w in world.wins}
for w in world.wins:
    w.brain._timer.stop(); w.brain._needs.stop()
    w.custom_floor = BAR - w.height()

def place(key, x, mood=None, override=None, walking=False, facing=None):
    w = wins[key]
    if override is not None:
        w.pet.set_sprite_override(override)
    if walking:
        w.pet.set_walking(True)
        w.pet._walk_phase = 0.7
    if mood is not None:
        w.pet.set_mood(mood)
    if facing is not None:
        w.pet.set_facing(facing)
    w.move(x, w.floor_y())
    w.show()
    app.processEvents()
    return w

def compose(path, keys_x, bubbles=None):
    canvas = BASE.copy()
    p = QPainter(canvas)
    for key, x in keys_x:
        w = wins[key]
        p.drawPixmap(w.pos() - QPoint(20, 20), grab_w(w))
    if bubbles:
        for key, txt in bubbles:
            w = wins[key]
            w.say(txt, mood=w.pet.mood, instant=True)
            app.processEvents()
        for key, txt in bubbles:
            w = wins[key]
            if w.bubble.isVisible():
                p.drawPixmap(w.bubble.pos() - QPoint(20, 20), grab_w(w.bubble))
    p.end()
    canvas.save(path)
    for key, _ in keys_x:
        w = wins[key]
        w.pet.set_sprite_override(None)
        w.pet.set_walking(False)
        w.hide()
        w.bubble.hide_bubble()
    app.processEvents()
    print("✓", os.path.basename(path))

# 1) HERO: tutti e tre insieme sulla barra
for k in wins: wins[k].hide(); app.processEvents()
place("nina", 300, mood=Mood.IDLE)
place("buddy", 560, mood=Mood.HAPPY)
place("penny", 860, mood=Mood.HAPPY)
compose(f"{OUT}/tutti_insieme.png",
        [("nina", 300), ("buddy", 560), ("penny", 860)],
        bubbles=[("nina", "Ciao! Siamo Penny & Friends! 🐱"),
                 ("buddy", "Bau! Che bello vederti! 🐶"),
                 ("penny", "Insieme siamo una squadra! ✏️")])

# 2) scena Nina: camminata in profilo
place("nina", 420, walking=True, facing=1)
compose(f"{OUT}/scena_nina.png", [("nina", 420)],
        bubbles=[("nina", "Guarda come cammino sul mio pavimento! 🐾")])

# 3) scena Buddy: ritto su due zampe
place("buddy", 480, override="rear", mood=Mood.HAPPY)
compose(f"{OUT}/scena_buddy.png", [("buddy", 480)],
        bubbles=[("buddy", "Bau! Giochiamo insieme? 🐶")])

# 4) scossa: occhi a spirale!
place("nina", 520, mood=Mood.DIZZY)
wins["nina"].pet.shake_wobble()
app.processEvents()
compose(f"{OUT}/demo_frame_scossa.png", [("nina", 520)],
        bubbles=[("nina", "Ehi! Mi gira tutto la testa! 🌀")])

# 5) la vera chat
chat = world.chat
chat.set_persona("Nina", "🐱")
chat.add_message("Ciao Nina! Come stai oggi?", mine=True)
chat.add_message("Miao! Sto benissimo! Ho appena scoperto che le gatte dormono 16 ore al giorno. Invidiosa? 😺", mine=False)
chat.add_message("Eh sì! Raccontami un'altra curiosità!", mine=True)
chat.show()
chat.resize(430, 470)
app.processEvents()
canvas = BASE.copy()
p = QPainter(canvas)
place("nina", 300, mood=Mood.HAPPY)
p.drawPixmap(wins["nina"].pos() - QPoint(20, 20), grab_w(wins["nina"]))
p.drawPixmap(chat.pos() - QPoint(20, 20), grab_w(chat))
p.end()
canvas.save(f"{OUT}/app_chat_new.png")
print("✓ app_chat_new.png")
print("tutte le schermate rigenerate ✅")
