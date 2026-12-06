#!/usr/bin/env python3
"""Renderizza Clippi offscreen per anteprime e test visivi."""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, '/home/user/clippi')

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from clippi.character import PaperclipWidget, Mood

app = QApplication(sys.argv)
out = "/home/user/clippi/screenshots"
os.makedirs(out, exist_ok=True)

moods = [("idle", Mood.IDLE), ("happy", Mood.HAPPY), ("thinking", Mood.THINKING),
         ("sad", Mood.SAD), ("wave", Mood.WAVE), ("talking", Mood.TALKING)]

for name, mood in moods:
    w = PaperclipWidget()
    w.set_mood(mood, pop=False)
    # qualche frame di animazione per stabilizzare
    for _ in range(3):
        w._tick()
    w._blink = 0.0
    pix = w.grab()
    pix.save(f"{out}/clippi_{name}.png")
    print("saved", name)

# composita: bolla + personaggio su sfondo trasparente → aggiungo sfondo desktop
from PySide6.QtGui import QPixmap, QPainter, QColor, QLinearGradient, QFont
from PySide6.QtCore import QRectF, Qt
from clippi.bubble import SpeechBubble

scene = QPixmap(720, 460)
p = QPainter(scene)
grad = QLinearGradient(0, 0, 720, 460)
grad.setColorAt(0, QColor("#2b3350"))
grad.setColorAt(1, QColor("#141824"))
p.fillRect(scene.rect(), grad)
p.end()

clip = PaperclipWidget()
clip.set_mood(Mood.HAPPY, pop=False)
for _ in range(3):
    clip._tick()
clip._blink = 0.0

bubble = SpeechBubble()
bubble.resize(330, 120)
bubble.say("Ciao! Sono Clippi 📎\nLa tua graffetta personale per Ubuntu e Linux.\nCliccami per chattare!", instant=True)

p = QPainter(scene)
p.drawPixmap(60, 40, bubble.grab())
p.drawPixmap(430, 150, clip.grab())
p.end()
scene.save(f"{out}/scene_preview.png")
print("saved scene")
