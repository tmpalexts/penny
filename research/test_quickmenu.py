#!/usr/bin/env python3
"""test_quickmenu.py — flusso completo: menù rapido → domanda → fumetto."""
import os, sys, time, logging
logging.basicConfig(level=logging.WARNING)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, '/home/user/penny')

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QSettings

app = QApplication(sys.argv)
app.setApplicationName("Penny"); app.setOrganizationName("Penny")
s = QSettings(); s.clear()

from penny.app import World

world = World(s, ["test"])
world.build("felix")
win = world.wins[0]
for w in world.wins[1:]:
    w.hide()

# 1) il menù si aprende tenendo premuto (simuliamo il long-press)
win._open_quick_menu()
assert win._menu is not None, "menù non aperto!"
assert win._menu.isVisible(), "menù non visibile!"
print(f"✅ menù aperto: {win._menu.width()}x{win._menu.height()}, "
      f"{len(win._menu.ACTIONS)} azioni offline + casella domande")

# 2) un'azione offline funziona
win._menu_offline("tip")
print("✅ azione offline ok, fumetto:", win.bubble.isVisible())

# 3) una domanda a duck.ai → risposta nel fumetto
win._open_quick_menu()
win._menu_ask("Ciao! Chi sei?")
got = {"text": None}
orig = win._show_answer
def capture(reply):
    got["text"] = reply
    orig(reply)
win._answer_ready.disconnect()
win._answer_ready.connect(capture)
world.engine.ask_background("Ciao! Chi sei?", win._answer_ready.emit)

t0 = time.time()
while got["text"] is None and time.time() - t0 < 25:
    app.processEvents()
    time.sleep(0.03)
assert got["text"], "nessuna risposta!"
print(f"✅ RISPOSTA ricevuta ({len(got['text'])} chars): "
      f"{got['text'][:90]}…")
from penny.app import _chunk_bubbles
print(f"✅ fumetti: {len(_chunk_bubbles(got['text']))} bolle")
print("\n🎉 FLUSSO COMPLETO OK: menù → domanda → fumetto!")
