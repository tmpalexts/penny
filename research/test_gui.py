#!/usr/bin/env python3
"""Test GUI offscreen: crea la finestra completa e la fotografa."""
import os, sys, logging
logging.basicConfig(level=logging.INFO, format='%(name)s %(levelname)s %(message)s')
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, '/home/user/clippi')

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QSettings, QTimer

app = QApplication(sys.argv)
app.setApplicationName("Clippi")
app.setOrganizationName("Clippi")

from clippi.app import CompanionWindow, EngineBridge
from clippi.engine import ChatEngine
from clippi.character import Mood
from clippi import tips

settings = QSettings()
engine = ChatEngine()
bridge = EngineBridge()
win = CompanionWindow(settings, engine, bridge)

# --- scena 1: finestra con saluto ---
win.say("Ciao! Sono Clippi 📎\nLa tua graffetta personale per Ubuntu e Linux.\nCliccami per chattare!", mood=Mood.HAPPY)
for _ in range(2):
    win.character._tick()
win.grab().save("/home/user/clippi/screenshots/app_window.png")
print("saved app_window")

# --- scena 2: chat con risposta REALE di duck.ai ---
win.chat.show()
win.chat.add_message("Ciao Clippi! Dammi un consiglio Linux della giornata.", mine=True)
print("asking duck.ai...")
reply = engine.ask("Dammi un breve consiglio della giornata su Linux, una frase, in italiano.")
print("REPLY:", reply)
win.chat.set_status(("duck.ai" if engine.last_was_ai else "offline") + f" · {engine.model}")
win.chat.add_message(reply, mine=False)
win.say(reply, mood=Mood.HAPPY, instant=True)
app.processEvents()
for _ in range(2):
    win.character._tick()

# fotografa i due widget
win.grab().save("/home/user/clippi/screenshots/app_with_reply.png")
win.chat.grab().save("/home/user/clippi/screenshots/app_chat.png")
print("saved app_with_reply + app_chat")
print("last_was_ai:", engine.last_was_ai)
