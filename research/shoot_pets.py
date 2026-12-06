#!/usr/bin/env python3
"""Renderizza i 3 personaggi e le rispettive finestre pet."""
import os, sys, logging
logging.basicConfig(level=logging.WARNING)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, '/home/user/clippi')

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap, QPainter, QColor, QLinearGradient
from clippi.characters import CHARACTERS, create_pet
from clippi.characters.base import Mood

app = QApplication(sys.argv)
out = "/home/user/clippi/screenshots"
os.makedirs(out, exist_ok=True)

# griglia dei personaggi con tutti gli umori principali
moods = [("idle", Mood.IDLE), ("happy", Mood.HAPPY), ("thinking", Mood.THINKING), ("sad", Mood.SAD)]

for key, info in CHARACTERS.items():
    tiles = []
    for name, mood in moods:
        pet = create_pet(key)
        pet.freeze()
        pet.set_mood(mood, pop=False)
        for _ in range(3):
            pet._tick()
        pet._blink = 0.0
        tiles.append(pet.grab())
        if name == "happy":
            pet.grab().save(f"{out}/{key}_happy.png")
    w = sum(t.width() for t in tiles[:2])
    h = tiles[0].height() * 2 + tiles[1].height()
    # layout 2x2
    W = tiles[0].width() + tiles[1].width()
    H = tiles[0].height() + tiles[2].height()
    grid = QPixmap(W, H)
    grid.fill(QColor(30, 34, 52))
    p = QPainter(grid)
    for i, t in enumerate(tiles):
        x = (i % 2) * tiles[i].width()
        y = (i // 2) * tiles[0].height()
        p.drawPixmap(x, y, t)
    p.end()
    grid.save(f"{out}/grid_{key}.png")
    print("saved", key)

# composita "tutti insieme" su sfondo desktop
scene = QPixmap(900, 420)
p = QPainter(scene)
grad = QLinearGradient(0, 0, 900, 420)
grad.setColorAt(0, QColor("#2b3350"))
grad.setColorAt(1, QColor("#141824"))
p.fillRect(scene.rect(), grad)
x = 60
for key in CHARACTERS:
    pet = create_pet(key)
    pet.freeze()
    pet.set_mood(Mood.HAPPY, pop=False)
    for _ in range(3): pet._tick()
    pet._blink = 0.0
    p.drawPixmap(x, 130, pet.grab())
    x += pet.width() + 60
p.end()
scene.save(f"{out}/tutti_insieme.png")
print("saved tutti_insieme")
