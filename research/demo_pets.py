#!/usr/bin/env python3
"""
demo_pets.py — DEMO COMPLETA Penny & Friends: gioco col mouse
(collottola, scossa, lancio), sonno Tamagotchi, chat → GIF + scene.
"""
import os, sys, logging
logging.basicConfig(level=logging.WARNING)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, '/home/user/penny')

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap, QPainter, QColor, QLinearGradient
from PySide6.QtCore import QPoint, QSettings, Qt
from PIL import Image

app = QApplication(sys.argv)
app.setApplicationName("Penny"); app.setOrganizationName("Penny")
s = QSettings(); s.clear()

from penny.app import World
from penny.characters.base import Mood

OUT = "/home/user/penny/screenshots"
os.makedirs(OUT, exist_ok=True)

def desktop(w=880, h=520):
    img = QPixmap(w, h)
    p = QPainter(img)
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor("#2c3350")); g.setColorAt(1, QColor("#141826"))
    p.fillRect(img.rect(), g)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 16))
    p.drawRoundedRect(40, 40, 430, 320, 10, 10)
    p.setBrush(QColor(255, 255, 255, 22))
    p.drawRoundedRect(40, 40, 430, 34, 10, 10)
    for i in range(9):
        p.setBrush(QColor(255, 255, 255, 26 + (i % 3) * 14))
        p.drawRoundedRect(64, 96 + i * 28, 240 + (i * 37) % 150, 10, 5, 5)
    p.setBrush(QColor(8, 10, 16, 220))
    p.drawRoundedRect(500, 120, 330, 230, 10, 10)
    p.setBrush(QColor(90, 220, 120))
    for i in range(6):
        p.drawRoundedRect(520, 150 + i * 32, 90 + (i * 53) % 190, 8, 4, 4)
    p.end()
    return img

BASE = desktop()
frames = []
def grab_frame(win, tag):
    canvas = BASE.copy()
    p = QPainter(canvas)
    for w2 in [win]:
        if w2.bubble.isVisible():
            p.drawPixmap(w2.bubble.pos() - QPoint(20, 20), w2.bubble.grab())
        p.drawPixmap(w2.pos() - QPoint(20, 20), w2.grab())
    if win.world.chat.isVisible():
        p.drawPixmap(win.world.chat.pos() - QPoint(20, 20), win.world.chat.grab())
    p.end()
    path = f"/tmp/frame_{tag:03d}.png"
    canvas.save(path)
    frames.append(path)

def tick(n=3):
    for _ in range(n):
        win.pet._tick()
    app.processEvents()

TS = [1000.0]
class FakeP:
    def __init__(self, x, y): self.x, self.y = x, y
    def toPoint(self): return QPoint(int(self.x), int(self.y))
class FakeE:
    def __init__(self, gx, gy, ts, btn=Qt.MouseButton.LeftButton,
                 btns=Qt.MouseButton.LeftButton, lx=0, ly=0):
        self._g, self._p = FakeP(gx, gy), FakeP(lx, ly)
        self._ts, self._btn, self._btns = ts, btn, btns
    def globalPosition(self): return self._g
    def position(self): return self._p
    def timestamp(self): return self._ts
    def button(self): return self._btn
    def buttons(self): return self._btns

def advance(ms):
    TS[0] += ms

# ---- mondo ----
world = World(s, ["demo"])
main = world.build("felix")
main.load_position = lambda index=0: None
main.move(560, 240)
win = main
for w in world.wins:
    w.brain._timer.stop()  # demo guidata: niente automia durante il montaggio
    if w is not win:
        w.hide()
win.show(); app.processEvents()

# 0-2: saluto
win.say("Ciao! Sono Felix 🐱", mood=Mood.HAPPY, instant=True)
for i in range(3):
    tick(4); grab_frame(win, len(frames))

# 3-8: presa per la collottola + trascinamento con scossa
win.mousePressEvent(FakeE(win.x()+100, win.y()+100, TS[0]))
path_pts = [(620,260),(560,262),(620,258),(556,264),(618,256),(556,266),(622,254)]
for i,(gx,gy) in enumerate(path_pts):
    advance(70)
    win.mouseMoveEvent(FakeE(gx, gy, TS[0], btns=Qt.MouseButton.LeftButton))
    tick(2)
    if i in (0,2,4):
        grab_frame(win, len(frames))
print("collottola:", win._carrying, "| shake mood:", win.pet.mood)
tick(3); grab_frame(win, len(frames))

# 9-12: rilascio + rimbalzo
advance(50)
win.mouseReleaseEvent(FakeE(622, 254, TS[0]))
for i in range(3):
    tick(4); grab_frame(win, len(frames))

# 13-15: chat e risposta
win.pet.set_mood(Mood.IDLE)
tick(2)
win.open_chat()
win.world._on_answer("Miao! Sono Felix, il tuo gattino di casa. Adoro le coccole, i pisolini e le chiacchiere!")
for i in range(3):
    tick(4); grab_frame(win, len(frames))

# 16-17: Felix si addormenta (Tamagotchi!)
win.brain.sleep()
for i in range(2):
    tick(4); grab_frame(win, len(frames))
print("sonno:", win.brain.sleeping)

# 18-19: arrivano gli amici (Buddy e Penny)
win.hide(); win.bubble.hide(); world.chat.hide()
buddy = [w for w in world.wins if w.character_key == "buddy"][0]
buddy.move(560, 240); buddy.show()
buddy.say("BAU! Sono Buddy! Giochiamo? 🐶", mood=Mood.HAPPY, instant=True)
tick(4); grab_frame(buddy, len(frames))
penny = [w for w in world.wins if w.character_key == "penny"][0]
penny.move(320, 250); penny.show()
penny.say("Ciao a tutti! Sono Penny 🖊️", mood=Mood.HAPPY, instant=True)
buddy.say("Ehi Penny! Ti disegno un cuore?", instant=True)
tick(4); grab_frame(penny, len(frames))

print("frame totali:", len(frames))

imgs = [Image.open(f).convert("P", palette=Image.ADAPTIVE, colors=192) for f in frames]
durations = [420]*3 + [110]*3 + [130] + [130]*3 + [300] + [200]*3 + [500]*2 + [300]*2
durations = durations[:len(imgs)]
imgs[0].save(f"{OUT}/demo.gif", save_all=True, append_images=imgs[1:],
             duration=durations, loop=0, optimize=True)

# ---- scene statiche ----
win2 = [w for w in world.wins if w.character_key == "felix"][0]
win2.move(560, 240); win2.show(); win2.brain.wake(gentle=True)
win2.say("Giochiamo insieme? Trascinami pure! 🐱", mood=Mood.HAPPY, instant=True)
win2.open_chat()
tick(2)
canvas = BASE.copy()
p = QPainter(canvas)
p.drawPixmap(win2.bubble.pos() - QPoint(20, 20), win2.bubble.grab())
p.drawPixmap(win2.pos() - QPoint(20, 20), win2.grab())
p.drawPixmap(world.chat.pos() - QPoint(20, 20), world.chat.grab())
p.end()
canvas.save(f"{OUT}/scena_felix.png")

buddy.move(560, 240); buddy.show()
canvas = BASE.copy()
p = QPainter(canvas)
p.drawPixmap(buddy.bubble.pos() - QPoint(20, 20), buddy.bubble.grab())
p.drawPixmap(buddy.pos() - QPoint(20, 20), buddy.grab())
p.end()
canvas.save(f"{OUT}/scena_buddy.png")

print("demo.gif e scene salvate ✅")
