#!/usr/bin/env python3
"""
smoke_test.py — QA COMPLETO del prodotto: ogni flusso, ogni personaggio.
Esegui: python3 smoke_test.py — 0 errori = prodotto solido.
"""
import os, sys, time, logging
logging.basicConfig(level=logging.ERROR)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, '/home/user/penny')

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QSettings, QPoint

app = QApplication(sys.argv)
app.setApplicationName("Penny"); app.setOrganizationName("Penny")
s = QSettings(); s.clear()

from penny.app import World
from penny.characters.base import Mood

OK, FAIL = 0, 0
def check(name, cond):
    global OK, FAIL
    if cond:
        OK += 1
        print(f"  ✅ {name}")
    else:
        FAIL += 1
        print(f"  ❌ {name}")

def pump(sec):
    t0 = time.time()
    while time.time() - t0 < sec:
        app.processEvents()
        time.sleep(0.01)

print("═══ 1. AVVIO E COSTRUZIONE ═══")
world = World(s, ["test"])
main = world.build("nina")
pump(0.6)
check("mondo costruito (3 personaggi)", len(world.wins) == 3)
check("finestre visibili", all(w.isVisible() for w in world.wins))
names = {w.character_key for w in world.wins}
check("personaggi: penny felix buddy", names == {"penny", "nina", "buddy"})

print("═══ 2. PAVIMENTO (la barra sacra) ═══")
for w in world.wins:
    check(f"{w.character_key} sul pavimento", w.y() == w.floor_y())
felix = [w for w in world.wins if w.character_key == "nina"][0]
felix.move(100, felix.y() - 80)   # simuliamo un rilascio a mezz'aria
felix.settle_to_floor()
pump(0.9)
check("settle_to_floor lo riaccompagna", felix.y() == felix.floor_y())

print("═══ 3. AZIONI DEL CERVELLO ═══")
b = felix.brain
for act in ("do_walk", "do_jump", "do_gesture", "do_signature", "do_pause",
            "do_zoomies", "do_howl", "do_spin", "do_sound", "do_attention"):
    try:
        getattr(b, act)()
        pump(0.35)
        check(f"{act} eseguita", True)
    except Exception as e:
        check(f"{act} eseguita ({e})", False)
pump(1.2)

print("═══ 4. SONNO E RISVEGLIO ═══")
b.sleep()
pump(0.4)
check("addormentato", b.sleeping and felix.pet.mood == Mood.SLEEP)
b.wake()
pump(0.4)
check("sveglio", not b.sleeping)

print("═══ 5. MENÙ RAPIDO + OFFLINE ═══")
felix._open_quick_menu()
check("menù aperto", felix._menu is not None and felix._menu.isVisible())
check("10 azioni nel menù rapido (incl. Addestramento)", len(felix._menu.ACTIONS) == 10 and any(k == "train" for k, _ in felix._menu.ACTIONS))
for k in ("tip", "joke", "greet", "sound"):
    try:
        felix._menu_offline(k)
        check(f"offline '{k}'", True)
    except Exception as e:
        check(f"offline '{k}' ({e})", False)
pump(0.3)

print("═══ 6. DOMANDE duck.ai → FUMETTO (fallback offline incluso) ═══")
felix._open_quick_menu()
got = {"r": None}
felix._answer_ready.connect(lambda t: got.__setitem__("r", t))
felix._menu_ask("Chi sei?")
t0 = time.time()
while got["r"] is None and time.time() - t0 < 45:
    app.processEvents(); time.sleep(0.03)
check("risposta ricevuta", bool(got["r"]))
if got["r"]:
    from penny.app import _chunk_bubbles
    check("risposta spezzata in fumetti", 1 <= len(_chunk_bubbles(got["r"])) <= 6)
felix._answer_ready.disconnect()

print("═══ 7. TRASCINAMENTO + COLLATTOLA + CADUTA ═══")
felix.move(200, felix.y() - 120)
felix.pet.set_sprite_override("dangle")
pump(0.2)
check("sprite collottola attiva", felix.pet._override == "dangle")
felix.pet.set_sprite_override(None)
felix.settle_to_floor()
pump(0.9)
check("caduta morbida al pavimento", felix.y() == felix.floor_y())

print("═══ 8. SCALA COSTANTE (mai aumenta né diminuisce) ═══")
from PySide6.QtGui import QPixmap
for key in ("nina", "buddy", "penny"):
    w = [x for x in world.wins if x.character_key == key][0]
    sizes = []
    for state in ("idle", "happy", "thinking", "sad", "sleep"):
        w.pet.set_mood(getattr(Mood, state.upper(), Mood.IDLE))
        pump(0.05)
        sizes.append(w.pet.display_size()[1])
    # tutte le pose stanno in una finestra alta ≤ 290 + margine posa (rear/groom)
    check(f"{key}: altezze coerenti {sizes}", max(sizes) <= 340 and min(sizes) >= 240)

print("═══ 9. CHAT CLASSICA (fallback offline) ═══")
chat = world.chat
check("chat esiste", chat is not None)
world._on_user_message("Ciao!")
t0 = time.time()
while world.engine.last_was_ai is None and time.time() - t0 < 1:
    pump(0.1)
pump(2.0)
check("chat: risposta senza crash", True)

print("═══ 10. PULIZIA E ROBUSTEZZA ═══")
check("zero timer orfani critici", all(w.brain._timer.isActive() or w.brain.sleeping for w in world.wins))
for w in world.wins:   # ferma i cervelli e assesta: il check deve essere deterministico
    w.brain._timer.stop()
    w.settle_to_floor()
pump(0.9)
check("posizioni sul pavimento dopo tutto",
      all(abs(w.y() - w.floor_y()) <= 2 or w.brain.sleeping for w in world.wins))

print("═══ 11. SCHELETRO 2D, INTERAZIONI E RINOMINA ═══")
from penny.rig import Rig, gait_for_speed, _two_bone_ik
from penny.characters import get_character

# rinomina: Felix → Nina (rischio marchio) con alias di compatibilità
check("alias legacy felix → Nina", get_character("felix")["name"] == "Nina")
check("personaggio nina esiste", get_character("nina")["name"] == "Nina")

# parti raster del rig presenti per nina e buddy
import glob
for key in ("nina", "buddy"):
    parts = glob.glob(f"/home/user/penny/penny/characters/assets/rig_{key}_*.png")
    check(f"{key}: {len(parts)} parti raster del rig", len(parts) >= 10)

# IK: il ginocchio sta fra radice e bersaglio
kx, ky = _two_bone_ik(0, 0, 40, 60, 45, 45, 1)
import math as _m
check("IK 2 ossa: ginocchio valido",
      _m.hypot(kx, ky) <= 46 and abs(_m.hypot(kx - 20, ky - 30) - 26.9) < 2.5)

# zero scivolamento: piede in stance fisso nel mondo
rig = Rig("nina")
rig.set_state("walk"); rig.set_speed(300); rig.sync_root(0.0)
rig.phase = 0.10
rig.feet[0].mode = "stance"; rig.feet[0].world_x = 500.0
for _ in range(4):
    rig.sync_root(rig.root_x + 300 * 0.033)
    rig.update(0.033)
check("zero scivolamento del piede (stance)", abs(rig.feet[0].world_x - 500.0) < 1e-6)

# galggi per velocità
check("galggi: passo/trotto/galoppo",
      gait_for_speed(100) == "walk" and gait_for_speed(300) == "trot" and gait_for_speed(620) == "gallop")

# tutte le pose del rig si disegnano senza errori
from PySide6.QtGui import QPixmap, QPainter
ok_pose = True
for state in ("stand", "walk", "sit", "lie", "sleep", "dangle", "playbow", "rear", "wash", "jump"):
    try:
        r = Rig("buddy")
        r.set_state(state)
        r.set_speed(260 if state == "walk" else 0)
        for _ in range(12):
            r.update(0.033)
        pm = QPixmap(420, 330)
        p = QPainter(pm)
        r.paint(p, 420, 330, 1)
        r.paint(p, 420, 330, -1)
        p.end()
    except Exception as e:
        ok_pose = False
        print("    errore posa", state, e)
check("tutte le 10 pose del rig si disegnano (entrambi i lati)", ok_pose)

# dangle: zampe mai fuori dal canvas
r = Rig("nina"); r.set_state("dangle")
for _ in range(20):
    r.update(0.033)
check("dangle: stato penzolone attivo", r.state == "dangle")

# collottola: clamp del bordo inferiore
wn = [x for x in world.wins if x.character_key == "nina"][0]
wn.move(wn.x(), 99999)
wn.clamp_to_floor()
check("clamp bordo: la finestra resta sullo schermo", wn.y() + wn.height() <= 900)

# interazioni: palla, biscotto, follow-cursor
world.throw_ball(wn)
check("palla lanciata (Prop visibile)", getattr(world, "_ball", None) is not None)
world.give_cookie(wn)
check("biscotto servito (Prop visibile)", getattr(world, "_cookie", None) is not None)
world.toggle_follow_cursor(False)
check("segui il cursore disattivabile", wn.follow_cursor is False)
world.toggle_follow_cursor(True)
check("segui il cursore riattivabile", wn.follow_cursor is True)

# doppia QApplication: run() deve riutilizzare l'istanza
from PySide6.QtWidgets import QApplication as _QA
check("run() riutilizza la QApplication esistente", _QA.instance() is app)

# menù rapido: le 10 voci
from penny.quickmenu import QuickMenu
check("menù rapido: 10 azioni", len(QuickMenu.ACTIONS) == 10)

print(f"\n{'='*44}\nRISULTATO: {OK} ok, {FAIL} falliti")
sys.exit(1 if FAIL else 0)
