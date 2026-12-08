"""
app.py — la casa di Penny & Friends: tre amici che vivono sul desktop,
camminano, giocano, dormono… e chattano con te. Stile Tamagotchi!
"""

from __future__ import annotations

import logging
import math
import os
import random
import sys
import time

from PySide6.QtCore import QObject, QPoint, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QCursor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QSystemTrayIcon,
    QWidget,
)

from . import tips
from .behavior import PetBrain
from .bubble import SpeechBubble
from .characters import CHARACTERS, DEFAULT_CHARACTER, Mood, create_pet, get_character
from .chatpanel import ChatPanel
from .curiosity import CuriosityFinder
from .duckai import DEFAULT_MODEL, MODELS
from .engine import ChatEngine
from .geometry import default_pet_x, reachable_prop_x
from .quickmenu import QuickMenu
from .wellbeing import WellbeingPanel

log = logging.getLogger("penny.app")

PROACTIVE_INTERVAL_MS = 10 * 60 * 1000  # suggerimento ogni ~10 minuti
BUBBLE_VISIBLE_MS = 12 * 1000


_MOTION_REDUCED = None


def motion_is_reduced() -> bool:
    """Rispetta la scelta locale e l'ambiente, senza animazioni superflue.

    Il valore viene letto una volta per processo: il rig interroga questa
    funzione a ogni fotogramma e non deve aprire QSettings 90 volte al secondo.
    """
    global _MOTION_REDUCED
    if _MOTION_REDUCED is None:
        if os.environ.get("PENNY_REDUCE_MOTION") == "1":
            _MOTION_REDUCED = True
        else:
            try:
                _MOTION_REDUCED = QSettings().value("reduce_motion", False, type=bool)
            except Exception:
                _MOTION_REDUCED = False
    return bool(_MOTION_REDUCED)


def set_motion_reduced(enabled: bool) -> None:
    global _MOTION_REDUCED
    _MOTION_REDUCED = bool(enabled)


def _chunk_bubbles(text: str, limit: int = 230) -> list:
    """Spezza la risposta in fumetti leggibili: frasi intere, max ~limit."""
    import re

    sents = re.split(r"(?<=[.!?…])\s+", text.strip())
    chunks, cur = [], ""
    for s in sents:
        if len(cur) + len(s) + 1 <= limit:
            cur = (cur + " " + s).strip()
        else:
            if cur:
                chunks.append(cur)
            cur = s[:limit]
    if cur:
        chunks.append(cur)
    return chunks[:6] or [text[:limit]]


class EngineBridge(QObject):
    answered = Signal(str)
    busy = Signal(bool)
    token = Signal(str)
    status = Signal(str, str)


class Prop(QWidget):
    """Oggettino sul pavimento: la palla rimbalzante o il biscotto."""

    def __init__(self, world, kind: str, x: int, y: int, vx: float = 0.0, vy: float = 0.0):
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.world, self.kind = world, kind
        self.vx, self.vy = vx, vy
        self.eaten = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        s = 36 if kind == "ball" else 30
        self.resize(s, s)
        self.move(max(4, x), y)
        self._t = QTimer(self)
        self._t.timeout.connect(self._step)
        self._t.start(33)

    def _step(self):
        if self.eaten or self.kind != "ball":
            return
        self.vy += 1500 * 0.033
        x = self.x() + self.vx * 0.033
        y = self.y() + self.vy * 0.033
        win = self.world.wins[0]
        ground = win.floor_y() + win.height() - self.height()
        screen = (
            QApplication.screenAt(QPoint(int(x), int(y))) or QApplication.primaryScreen()
        ).availableGeometry()
        if y >= ground:
            y = ground
            self.vy = -self.vy * 0.58
            self.vx *= 0.90
            if abs(self.vy) < 46:
                self.vy = 0.0
        if x < screen.left() + 2 or x > screen.right() - self.width() - 2:
            self.vx = -self.vx * 0.8
            x = max(screen.left() + 2, min(x, screen.right() - self.width() - 2))
        self.move(int(x), int(y))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        if self.kind == "ball":
            p.setBrush(QColor("#e0453a"))
            p.drawEllipse(2, 2, self.width() - 4, self.height() - 4)
            p.setBrush(QColor(255, 255, 255, 90))
            p.drawEllipse(9, 7, 11, 8)
        else:
            p.setBrush(QColor("#c98a4b"))
            p.drawEllipse(1, 1, self.width() - 2, self.height() - 2)
            p.setBrush(QColor("#5b3a22"))
            for cx, cy in ((9, 8), (18, 12), (10, 18), (19, 20)):
                p.drawEllipse(cx, cy, 4, 4)
        p.end()


class TrainingPanel(QWidget):
    """🎓 Menù Addestramento: le domande del profilo con risposte CLICCABILI.
    Una domanda alla volta; la successiva arriva subito — nessuna attesa."""

    reacted = Signal(str)  # messaggio di feedback per il fumetto

    def __init__(self, prof, key: str, name: str, parent=None, family: bool = False):
        super().__init__(parent)
        from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

        self.prof, self.key, self.name = prof, key, name
        self.setWindowTitle(f"🎓 Addestramento — {name}")
        self.setFixedWidth(372)
        self.setStyleSheet("""
            QWidget { background: #171c2b; color: #eef2ff;
                      font-size: 13px; border-radius: 14px; }
            QLabel#q { font-size: 15px; font-weight: 700; padding: 6px 2px; }
            QPushButton { background: #232a3f;
                          border: 1px solid rgba(255,255,255,30);
                          border-radius: 10px; padding: 9px 11px;
                          text-align: left; }
            QPushButton:hover { background: #2e3a5c; }
            QLineEdit { background: #10141f;
                        border: 1px solid rgba(255,255,255,40);
                        border-radius: 10px; padding: 8px 10px; }
        """)
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(16, 14, 16, 14)
        self._root.setSpacing(8)
        head = QLabel(f"🎓 {name} ti fa una domanda alla volta — clicca la risposta!")
        head.setWordWrap(True)
        head.setStyleSheet("color: #9fb0d8; font-size: 12px;")
        self._root.addWidget(head)
        self._q_label = QLabel("")
        self._q_label.setObjectName("q")
        self._q_label.setWordWrap(True)
        self._root.addWidget(self._q_label)
        self._opts_box = QVBoxLayout()
        self._opts_box.setSpacing(6)
        self._root.addLayout(self._opts_box)
        row = QHBoxLayout()
        self._input = QLineEdit()
        self._input.setPlaceholderText("…oppure scrivi la tua risposta")
        self._input.returnPressed.connect(self._custom)
        row.addWidget(self._input, 1)
        send = QPushButton("➤")
        send.setFixedWidth(40)
        send.clicked.connect(self._custom)
        row.addWidget(send)
        self._send_btn = send
        if family:
            self._input.setVisible(False)
            send.setVisible(False)
        self._root.addLayout(row)
        row2 = QHBoxLayout()
        nxt = QPushButton("↻ Altra domanda")
        nxt.clicked.connect(self._load)
        row2.addWidget(nxt)
        close = QPushButton("Chiudi")
        close.clicked.connect(self.close)
        row2.addWidget(close)
        self._root.addLayout(row2)
        self._qid = self._q = None
        self._load()

    def _load(self):
        from PySide6.QtWidgets import QPushButton

        self._qid, self._q = self.prof.next_question(self.name)
        self.prof.record_question(self._qid, gap_hint=45 * 60)  # solo contabilità
        self._q_label.setText(self._q)
        while self._opts_box.count():
            it = self._opts_box.takeAt(0)
            w = it.widget()
            if w:
                w.deleteLater()
        for opt in self.prof.question_options(self._qid):
            b = QPushButton(opt["label"])
            b.clicked.connect(lambda _=False, o=opt: self._pick(o["label"], o["topics"]))
            self._opts_box.addWidget(b)
        self._input.clear()

    def _pick(self, label: str, topics):
        self.prof.record_answer(self._qid, self._q, label, extra_topics=topics)
        self.prof.reward(self.key, random.choice(("playful", "affectionate", "festive")), 0.01)
        self.reacted.emit(
            random.choice(
                [
                    "Segnato! Cresciamo insieme 🌟",
                    "Bello saperlo! Lo metto nel tuo profilo 📝",
                    "Ecco fatto, un passo in più per conoscerci! 💛",
                    "Mi piace imparare cose su di te ✨",
                ]
            )
        )
        self._load()  # subito la prossima domanda — nessuna attesa

    def _custom(self):
        t = self._input.text().strip()
        if t:
            self._pick(t, [])


class PetWindow(QWidget):
    """Finestra del personaggio: larga ESATTAMENTE quanto il pet."""

    _answer_ready = Signal(str)  # risposta duck.ai → fumetto (thread-safe!)

    def __init__(self, world, settings: QSettings, character_key: str):
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.world = world
        self.settings = settings
        self.character_key = character_key
        self.info = get_character(character_key)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.pet = create_pet(character_key, self)
        self.pet.move(0, 0)
        self.resize(self.pet.width(), self.pet.height())
        self.pet.on_display_change = self.sync_size

        # bolla personale
        self.bubble = SpeechBubble(None)
        self.bubble.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.bubble.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.bubble.clicked.connect(self.open_chat)
        self._bubble_gen = 0

        self._drag_pos = None
        # menù rapido: si aprende TENENDO PREMUTO sul pet!
        self._menu = None
        self._lp_fired = False
        self._lp_start = QPoint()
        self._lp_timer = QTimer(self)
        self._lp_timer.setSingleShot(True)
        self._lp_timer.timeout.connect(self._open_quick_menu)
        self._answer_ready.connect(self._show_answer)
        self._drag_moved = False
        self._drag_last = None
        self._drag_speed = 0.0
        self._drag_vx = 0.0
        self._drag_vy = 0.0
        self._drag_v_at = 0.0
        self._fall = None
        self._fall_timer = None
        self._shake_reversals = 0
        self._shake_window_start = 0
        self._shake_last_dir = 0
        self._shake_cooldown = 0
        self._petting_time = 0
        self._carrying = False
        self._lift_started_at = 0.0
        self._held_until = 0.0
        self._lift_pose_name = None

        self.brain = PetBrain(self, world)

        # ── Modello 3D volumetrico guidato da uno scheletro gerarchico.
        # Nina, Buddy e Penny hanno solidi, proporzioni e movimenti propri.
        # Non ruotiamo mai una sprite piatta: quando si voltano si vede il
        # volume del corpo, della testa, delle zampe e della coda.
        self.rig = None
        self.rig3d = None
        try:
            from .rig3d import Rig3DView

            self.rig3d = Rig3DView({"felix": "nina"}.get(character_key, character_key))
        except Exception:
            log.exception("modello 3D non disponibile")
        if self.rig3d is not None:
            # Volume comune e abbastanza largo anche per coda e orecchie.
            self.pet.setFixedSize(260, 300)
            self.resize(260, 300)
            # Il renderer 3D ha un proprio orologio: il timer delle sprite
            # 2D farebbe soltanto un secondo repaint identico.
            self.pet.set_animation_active(False)
        self._rig3d_speed = 0.0
        self._rig3d_cursor = QCursor.pos()
        self._last_cursor_move = -1.0e9  # nessuna melodia senza un vero hover
        self._rig_last_pos = QPoint(self.pos())
        self._rig_last_time = time.monotonic()
        self._rig_timer = QTimer(self)
        self._rig_timer.timeout.connect(self._rig_tick)
        self._rig_timer.start(33)
        self.follow_cursor = bool(self.settings.value("follow_cursor", True, type=bool))
        # Accesso da tastiera e screen reader: ogni amico è raggiungibile
        # senza mouse, con una descrizione esplicita dei comandi.
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(f"{self.info['name']} — amico sul desktop")
        self.setAccessibleDescription(
            "Premi Invio per aprire la chat, le frecce per spostare "
            f"{self.info['name']}, Maiusc+F10 per il menu, Esc per chiudere il fumetto."
        )
        self.pet.setAccessibleName(f"{self.info['name']}, {self.info['species']}")
        self.pet.setAccessibleDescription(self.accessibleDescription())

    # ------------------------------------------------------ nome e personalità

    @property
    def display_name(self) -> str:
        """Nome del pet: quello scelto dall'utente, altrimenti quello di fabbrica."""
        return self.world.profile.pet_name(self.character_key, self.info["name"])

    def _rename_pet(self):
        from PySide6.QtWidgets import QInputDialog

        text, ok = QInputDialog.getText(
            self, "Cambia nome", f"Come vuoi chiamare {self.info['name']}?", text=self.display_name
        )
        if ok and text.strip():
            new = self.world.profile.rename_pet(self.character_key, text.strip(), self.info["name"])
            self.say(f"Da oggi mi chiamo {new}! 🥰", mood=Mood.HAPPY, instant=True)
            self.world.engine.set_profile_extra(self.world.profile.chat_persona(self.character_key))
            if self.world.chat.isVisible():
                self.world.chat.set_persona(new, self.info["emoji"])

    def _start_purr(self):
        """Fusa soltanto come piccolo messaggio visivo: nessun audio autonomo."""
        if self.brain.kind != "cat":
            return
        import time as _time

        if _time.time() < getattr(self, "_purr_next", 0.0):
            return
        self._purr_next = _time.time() + 9.0
        if random.random() < 0.55:
            self.say("prrr… 😽", mood=Mood.HAPPY, instant=True)

    def _stop_purr(self):
        # Compatibilità con il rilascio del trascinamento: non c'è audio.
        return

    # ------------------------------------------------------ posizione (memoria)

    def _pos_key(self) -> str:
        return f"pos/{self.character_key}"

    def load_position(self, index: int = 0, total: int = 3):
        pos = self.settings.value(self._pos_key())
        if pos is not None:
            self.move(pos)
            # Un monitor può essere stato scollegato: non lasciare il pet
            # fuori dalla scrivania visibile.
            geo = self._screen_for_rect(self.frameGeometry()).availableGeometry()
            x = max(geo.left(), min(self.x(), geo.right() - self.width() + 1))
            self.move(x, self.floor_y())  # sempre sulla barra!
            return
        screen = QApplication.primaryScreen().availableGeometry()
        # default: fila in basso a destra; su schermi stretti si riduce
        # soltanto lo spazio fra i personaggi, mai la loro visibilità.
        x = default_pet_x(
            screen.left(),
            screen.right(),
            self.width(),
            index,
            total,
        )
        self.move(x, self.floor_y())

    def save_position(self):
        self.settings.setValue(self._pos_key(), self.pos())

    def _set_hover_melody(self, enabled: bool):
        self.world.set_hover_sound(enabled)

    def _set_reduced_motion(self, enabled: bool):
        self.world.set_reduced_motion(enabled)

    def go_home(self):
        """Comando esplicito: riporta l'amico sul monitor principale."""
        if getattr(self, "_fall_timer", None) is not None:
            self._fall_timer.stop()
        self._fall = None
        self._carrying = False
        self.pet.set_sprite_override(None)
        screen = QApplication.primaryScreen()
        geo = screen.availableGeometry()
        self.move(geo.right() - self.width() - 28, geo.top())
        self.move(self.x(), self.floor_y())
        self.clamp_to_floor(use_cursor=False)
        self.save_position()
        self.say("Eccomi a casa! 🏠", mood=Mood.HAPPY, instant=True)

    @staticmethod
    def _desktop_bounds():
        """Unione di tutti i monitor: il trascinamento non si blocca sul
        bordo del primo schermo."""
        screens = QApplication.screens()
        if not screens:
            return QApplication.primaryScreen().geometry()
        bounds = screens[0].geometry()
        for screen in screens[1:]:
            bounds = bounds.united(screen.geometry())
        return bounds

    @staticmethod
    def _screen_for_rect(rect):
        """Monitor sotto il pet; se è in un varco, il più vicino.

        Evita di scegliere il pavimento del monitor sbagliato quando due
        schermi hanno risoluzioni o barre in posizioni diverse.
        """
        screen = QApplication.screenAt(rect.center())
        if screen is not None:
            return screen
        screens = QApplication.screens()
        if not screens:
            return QApplication.primaryScreen()
        p = rect.center()

        def distance(s):
            g = s.geometry()
            dx = max(g.left() - p.x(), 0, p.x() - g.right())
            dy = max(g.top() - p.y(), 0, p.y() - g.bottom())
            return dx * dx + dy * dy

        return min(screens, key=distance)

    def floor_y(self) -> int:
        """Y massima della finestra: le zampe poggiano sulla barra inferiore.
        Il monitor è scelto dalla posizione del pet, così il passaggio da uno
        schermo all'altro non usa il pavimento sbagliato."""
        custom = getattr(self, "custom_floor", None)
        if custom is not None:
            return custom
        screen = self._screen_for_rect(self.frameGeometry())
        geo = screen.availableGeometry()
        return geo.bottom() - self.height() + 1

    def clamp_to_floor(self, use_cursor: bool = True):
        """Durante il trascinamento: il pet resta sul monitor del cursore.

        Così non finisce in un varco fra due schermi, non sbuca sopra il
        bordo e non scende dietro la barra delle applicazioni. Fuori dal
        trascinamento si usa invece il monitor dove il pet si trova.
        """
        screen = (
            QApplication.screenAt(QCursor.pos()) if use_cursor else None
        ) or self._screen_for_rect(self.frameGeometry())
        geo = screen.availableGeometry()
        floor = geo.bottom() - self.height() + 1
        x = max(geo.left(), min(self.x(), geo.right() - self.width() + 1))
        y = max(geo.top(), min(self.y(), floor))
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    def settle_to_floor(self):
        """Rilascio senza lancio: una caduta breve, con gravità."""
        self._start_fall(0.0, 0.0)

    def _start_fall(self, vx: float, vy: float):
        """Fisica condivisa per rilascio e lancio, anche fra monitor."""
        if motion_is_reduced():
            self.move(self.x(), self.floor_y())
            self.save_position()
            return
        old = getattr(self, "_fall_timer", None)
        if old is not None:
            old.stop()
        fy = self.floor_y()
        if self.y() >= fy and abs(vx) < 40 and abs(vy) < 40:
            self.move(self.x(), fy)
            self.save_position()
            return
        self._fall = {
            "x": float(self.x()),
            "y": float(self.y()),
            "vx": max(-1100.0, min(1100.0, float(vx))),
            "vy": max(-950.0, min(950.0, float(vy))),
            "bounces": 0,
        }
        self._fall_timer = QTimer(self)
        self._fall_timer.timeout.connect(self._fall_step)
        self._fall_timer.start(16)

    def _fall_step(self):
        state = getattr(self, "_fall", None)
        if not state:
            return
        dt = 0.016
        state["vy"] += 2250.0 * dt
        state["x"] += state["vx"] * dt
        state["y"] += state["vy"] * dt
        state["vx"] *= math.pow(0.32, dt)
        bounds = self._desktop_bounds()
        if state["x"] < bounds.left():
            state["x"] = bounds.left()
            state["vx"] = abs(state["vx"]) * 0.48
        elif state["x"] > bounds.right() - self.width() + 1:
            state["x"] = bounds.right() - self.width() + 1
            state["vx"] = -abs(state["vx"]) * 0.48
        if state["y"] < bounds.top():
            state["y"] = bounds.top()
            state["vy"] = abs(state["vy"]) * 0.4
        self.move(int(state["x"]), int(state["y"]))
        floor = self.floor_y()
        if state["y"] < floor:
            return
        impact = abs(state["vy"])
        if state["bounces"] < 1 and impact > 610:
            state["bounces"] += 1
            state["y"] = floor - 1
            state["vy"] = -impact * 0.28
            state["vx"] *= 0.62
            return
        self._fall_timer.stop()
        self._fall = None
        self._lift_pose_name = None
        self.pet.set_sprite_override(None)
        geo = self._screen_for_rect(self.frameGeometry()).geometry()
        x = max(geo.left(), min(self.x(), geo.right() - self.width() + 1))
        self.move(x, floor)
        if not motion_is_reduced():
            self.pet.landing_bounce()
        if impact > 720:
            line = (
                tips.random_landing()
                if hasattr(tips, "random_landing")
                else random.choice(["Oplà, sono arrivato!", "Atterraggio morbido!"])
            )
            self.say(line, mood=Mood.HAPPY, instant=True)
        self.save_position()

    def _desired_rig_interval(self) -> int:
        """Frame rate adattivo: 30 fps in azione, 15 fps in quiete, 10 nel sonno."""
        if self._carrying or self._fall is not None or self.pet._walking:
            return 33
        if self.brain.sleeping:
            return 250
        mood = getattr(self.pet, "_mood", Mood.IDLE)
        if mood not in (Mood.IDLE, Mood.SLEEP):
            return 66
        center = self.frameGeometry().center()
        if (QCursor.pos() - center).manhattanLength() < 420:
            return 33
        if abs(self._rig3d_speed) > 12:
            return 33
        return 100

    def _rig_tick(self):
        """Sincronizza la posa (e lo scheletro 3D, se attivo) con il gesto."""
        # La scelta della posa vale anche per le sprite di riserva: non deve
        # dipendere dalla riuscita dell'inizializzazione del renderer 3D.
        self._sync_lift_pose()
        now_mono = time.monotonic()
        elapsed = min(0.2, max(0.001, now_mono - self._rig_last_time))
        self._rig_last_time = now_mono
        if self.rig3d is None:
            return
        now = self.pos()
        vx = (now.x() - self._rig_last_pos.x()) / elapsed
        self._rig_last_pos = QPoint(now)
        self._rig3d_speed = 0.0 if self.brain.sleeping else vx
        cursor = QCursor.pos()
        if (cursor - self._rig3d_cursor).manhattanLength() >= 2:
            self._last_cursor_move = now_mono
        self._rig3d_cursor = cursor
        # Il pendolo si smorza quando il dito si ferma: la variante laterale
        # non resta bloccata dopo l'ultimo movimento.
        if self._carrying and now_mono - self._drag_v_at > 0.18:
            self.pet.set_drag_tilt(float(getattr(self.pet, "_tilt", 0.0)) * 0.82)
        self._sync_lift_pose()
        interval = self._desired_rig_interval()
        if self._rig_timer.interval() != interval:
            self._rig_timer.setInterval(interval)
        self.pet.update()

    # ---------------------------------------------------------- accessibilità
    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.open_chat()
            event.accept()
            return
        if key == Qt.Key.Key_Menu or (
            key == Qt.Key.Key_F10 and event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            self._context_menu(self.mapToGlobal(self.rect().center()))
            event.accept()
            return
        if key == Qt.Key.Key_Escape:
            self.bubble.hide_bubble()
            if self._menu is not None:
                self._menu.close()
            event.accept()
            return
        arrows = {
            Qt.Key.Key_Left: (-1, 0),
            Qt.Key.Key_Right: (1, 0),
            Qt.Key.Key_Up: (0, -1),
            Qt.Key.Key_Down: (0, 1),
        }
        if key in arrows:
            dx, dy = arrows[key]
            step = 48 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 16
            self._keyboard_move(dx * step, dy * step)
            event.accept()
            return
        super().keyPressEvent(event)

    def _keyboard_move(self, dx: int, dy: int):
        if getattr(self, "_fall_timer", None) is not None:
            self._fall_timer.stop()
        self._fall = None
        geo = self._screen_for_rect(self.frameGeometry()).availableGeometry()
        x = max(geo.left(), min(self.x() + dx, geo.right() - self.width() + 1))
        floor = geo.bottom() - self.height() + 1
        y = max(geo.top(), min(self.y() + dy, floor))
        self.move(x, y)
        self.save_position()
        self.pet.update()

    def focusInEvent(self, event):
        self.pet.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.pet.update()
        super().focusOutEvent(event)

    def hideEvent(self, event):
        self._rig_timer.stop()
        self.pet.set_animation_active(False)
        super().hideEvent(event)

    def showEvent(self, event):
        self._rig_last_time = time.monotonic()
        if not self._rig_timer.isActive():
            self._rig_timer.start(self._desired_rig_interval())
        if self.rig3d is None:
            self.pet.set_animation_active(True)
        super().showEvent(event)

    def _sync_lift_pose(self, now: float = None):
        """Aggiorna subito la posa: niente frame con l'immagine precedente."""
        now = time.monotonic() if now is None else now
        pose = self._current_lift_pose(now)
        if pose:
            if pose != self._lift_pose_name or getattr(self.pet, "_override", None) != pose:
                self._lift_pose_name = pose
                self.pet.set_sprite_override(pose)
        elif self._lift_pose_name is not None:
            self._lift_pose_name = None
            self.pet.set_sprite_override(None)

    def _current_lift_pose(self, now: float = None) -> str:
        """Posa coerente con il gesto: presa, risalita, dondolio, braccio o caduta.

        Il primo distacco non deve mai mostrare subito il penzolamento: prima
        si vede la presa, poi la risalita, infine il corpo rilassato. Le
        varianti laterali seguono il verso reale del movimento.
        """
        if self._fall is not None:
            vx = float(self._fall.get("vx", 0.0))
            if abs(vx) > 280:
                return "fall_left" if vx < 0 else "fall_right"
            return "fall"
        if not self._carrying:
            return ""
        now = time.monotonic() if now is None else now
        elapsed = max(0.0, now - self._lift_started_at)
        tilt = float(getattr(self.pet, "_tilt", 0.0))
        height = max(0, self.floor_y() - self.y())
        if now < self._held_until:
            if tilt < -6.0:
                return "held_left"
            if tilt > 6.0:
                return "held_right"
            return "held"
        side = "left" if tilt < -7.0 else ("right" if tilt > 7.0 else "")

        def sided(base):
            return f"{base}_{side}" if side else base

        # La velocità del mouse invecchia: tenendo fermo il dito non si deve
        # continuare a mostrare una risalita o una discesa inesistente.
        fresh = time.monotonic() - self._drag_v_at < 0.16
        ascending = fresh and self._drag_vy < -70.0
        descending = fresh and self._drag_vy > 70.0
        if elapsed < 0.075 and height < 42:
            return sided("lift") if side else "grab"
        if ascending:
            return sided("lift") if height < 54 else sided("rise")
        if height < 34:
            return sided("lift")
        if height < 64 and elapsed < 0.65 and not descending:
            return sided("lift")
        return sided("dangle")

    def rig3d_state(self) -> dict:
        """Stato leggibile dal motore 3D, senza esporre dati personali."""
        mood = getattr(self.pet, "_mood", None)
        name = getattr(mood, "value", "idle")
        action = {
            "happy": "happy",
            "wave": "happy",
            "talking": "happy",
            "thinking": "think",
            "sleep": "sleep",
            "sad": "sad",
            "dizzy": "think",
        }.get(name, "idle")
        override = getattr(self.pet, "_override", None)
        if override:
            action = {
                "rear": "jump",
                "jump": "jump",
                "groom": "groom",
                "dance": "dance",
                "dangle": "held",
            }.get(override, action)
        if self.brain.sleeping:
            action = "sleep"
        moving = bool(getattr(self.pet, "_walking", False))
        walk_phase = int(getattr(self.pet, "_walk_phase", 0.0)) % 4
        walk_frame = self.pet.WALK_CYCLE[walk_phase]
        cur = QCursor.pos()
        center = self.frameGeometry().center()
        gaze = max(-1.0, min(1.0, (cur.x() - center.x()) / 260.0))
        if motion_is_reduced() or not getattr(self, "follow_cursor", True):
            gaze = 0.0
        carrying = bool(self._carrying)
        falling = bool(self._fall is not None)
        tilt = float(getattr(self.pet, "_tilt", 0.0))
        height = max(0, self.floor_y() - self.y())
        lift_pose = self._current_lift_pose() or "dangle"
        return {
            "action": action,
            "yaw": -0.25 if getattr(self.pet, "_facing", 1) >= 0 else math.pi + 0.25,
            "gaze": gaze,
            "moving": moving and not self.brain.sleeping,
            "walk_frame": walk_frame,
            "speed": self._rig3d_speed,
            "lifting": carrying,
            "falling": falling,
            "lift_pose": lift_pose,
            "lift_progress": max(0.0, min(1.0, height / 90.0)),
            "held": time.monotonic() < self._held_until,
            "sleeping": bool(self.brain.sleeping),
            "happy": name in ("happy", "wave", "talking"),
            "reacting": name in ("happy", "wave", "talking"),
            "sad": name == "sad",
            "angry": name == "dizzy",
            "lean": math.radians(tilt),
            "reduced": motion_is_reduced(),
        }

    def on_pet_hover(self):
        """Unico punto in cui può partire un suono: il passaggio del mouse.

        Se è il personaggio a camminare sotto un cursore fermo, la posizione
        non cambia e restiamo in silenzio: niente sorprese mentre lavori.
        """
        if self._carrying or self._fall is not None:
            return
        # Il pet può camminare sotto un cursore fermo: in quel caso il
        # pointer-enter non è un passaggio dell'utente e resta muto.
        if time.monotonic() - self._last_cursor_move <= 0.35:
            self.world.hover_audio.play(self.brain.kind)

    def sync_size(self):
        """La finestra segue la forma della sprite (profilo quando cammina,
        ritto su due zampe quando salta…), tenendo ferma la base."""
        if self.rig3d is not None:
            return  # volume costante: il personaggio non cambia taglia
        w, h = self.pet.display_size()
        if (w, h) == (self.pet.width(), self.pet.height()):
            return
        anchor = self.pos() + QPoint(self.width() // 2, self.height())
        self.pet.setFixedSize(w, h)
        self.resize(w, h)
        self.move(anchor - QPoint(w // 2, h))
        self.clamp_to_floor(use_cursor=False)
        if self.bubble.isVisible():
            self._place_bubble()

    # ------------------------------------------------------------ interazione

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.brain.sleeping:
                self.brain.wake()  # "lo svegli toccandolo"
                return
            g = event.globalPosition().toPoint()
            self._drag_pos = g - self.frameGeometry().topLeft()
            self._drag_last = (g, event.timestamp())
            self._drag_moved = False
            self._drag_speed = 0.0
            self._drag_vx = 0.0
            self._drag_vy = 0.0
            self._drag_v_at = time.monotonic()
            self._shake_reversals = 0
            self._shake_window_start = event.timestamp()
            self._shake_last_dir = 0
            self._petting_time = 0
            self._lp_fired = False
            self._lp_start = g
            self._lp_timer.start(620)  # tieni premuto → menù rapido!
        elif event.button() == Qt.MouseButton.RightButton:
            self._context_menu(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event):
        if self._drag_pos is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        g = event.globalPosition().toPoint()
        self.move(g - self._drag_pos)
        self.clamp_to_floor()  # non si scende sotto la barra inferiore
        if self.bubble.isVisible():
            self._place_bubble()
        # troppo movimento → non è un "tieni premuto": niente menù
        if self._lp_timer.isActive() and (g - self._lp_start).manhattanLength() > 14:
            self._lp_timer.stop()

        if self._drag_last:
            plg, pt = self._drag_last
            dt = max(0.016, (event.timestamp() - pt) / 1000.0)
            vx = (g.x() - plg.x()) / dt
            vy = (g.y() - plg.y()) / dt
            self._drag_vx = self._drag_vx * 0.62 + vx * 0.38
            self._drag_vy = self._drag_vy * 0.62 + vy * 0.38
            self._drag_v_at = time.monotonic()
            self._drag_speed = (vx**2 + vy**2) ** 0.5

            if self._drag_moved and not self._carrying:
                # Preso per la collottola: il puntatore passa davvero sul
                # punto di presa in alto, anche se il clic era sulla pancia.
                self._carrying = True
                if self.rig3d is not None:
                    self._drag_pos = QPoint(self.width() // 2, 12)
                    self.move(g - self._drag_pos)
                self._lift_started_at = time.monotonic()
                self._held_until = 0.0
                self._lift_pose_name = "lift"
                self.pet.set_sprite_override("lift")
                self._sync_lift_pose(self._lift_started_at)
                if random.random() < 0.5:
                    self.say(tips.random_carry(), mood=Mood.IDLE, instant=True)

            # pendolo delicato mentre è sospeso
            self.pet.set_drag_tilt(vx * 0.004)

            now = event.timestamp()
            if now - self._shake_window_start > 1300:
                self._shake_window_start = now
                self._shake_reversals = 0
            direction = 1 if vx > 120 else (-1 if vx < -120 else 0)
            if direction != 0 and self._shake_last_dir != 0 and direction != self._shake_last_dir:
                self._shake_reversals += 1
            if direction != 0:
                self._shake_last_dir = direction
            if self._shake_reversals >= 3 and now > self._shake_cooldown:
                self._shake_cooldown = now + 2600
                self._shake_reversals = 0
                self._do_shake_reaction()

            if self._drag_moved and self._drag_speed < 260:
                self._petting_time += dt
                if self._petting_time > 0.8:
                    self._petting_time = -2.2
                    if self._carrying:
                        self._held_until = time.monotonic() + 1.8
                    self.brain.on_user_interaction()
                    self.world.profile.reward(self.character_key, "affectionate", 0.02)
                    self.world.profile.interact("petting")
                    self._start_purr()  # solo il gatto, e solo come segnale visivo
                    self.say(tips.random_petting(), mood=Mood.HAPPY, instant=True)

        self._drag_moved = True
        self._drag_last = (g, event.timestamp())

    def _do_shake_reaction(self):
        self.pet.set_mood(Mood.DIZZY)
        self.pet.shake_wobble()
        # Reazione visiva e testuale: nessun rumore improvviso.
        self.say(
            random.choice(["Ehi! Piano! 😾", "Ssss! Non mi piace! 😾", "Basta così! 😾"]),
            mood=Mood.DIZZY,
            instant=True,
        )
        QTimer.singleShot(2800, lambda: self.pet.set_mood(Mood.IDLE))

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self._lp_timer.stop()
        if self._lp_fired:
            # il menù rapido è aperto: il rilascio non deve fare altro
            self._lp_fired = False
            self._drag_pos = None
            self._drag_last = None
            return
        self._stop_purr()
        if self._carrying:
            self.pet.set_sprite_override(None)  # posato giù delicatamente
            self._carrying = False
            self._held_until = 0.0
            self._lift_started_at = 0.0
            self._lift_pose_name = None
            self.pet.release_swing()
            fresh = time.monotonic() - self._drag_v_at < 0.13
            vx = self._drag_vx if fresh else 0.0
            vy = self._drag_vy if fresh else 0.0
            self._start_fall(vx, vy)  # rilascio/lancio credibile
            if self._drag_speed > 950:
                self.say(tips.random_landing(), mood=Mood.HAPPY, instant=True)
        elif self._drag_moved:
            self.pet.release_swing()
            self._start_fall(0.0, 0.0)
        elif self.pet.geometry().contains(event.position().toPoint()):
            self.brain.on_user_interaction()
            self.pet.set_mood(Mood.HAPPY)
            QTimer.singleShot(600, lambda: self.pet.set_mood(Mood.IDLE))
            self.open_chat()
        self._drag_pos = None
        self._drag_last = None

    def mouseDoubleClickEvent(self, event):
        self.say(tips.random_tip())

    # --------------------------------------------- menù rapido (tieni premuto)

    def _open_quick_menu(self):
        """Tieni premuto sul pet: menù rapido con azioni offline e domande
        a duck.ai — la risposta arriva nel fumetto!"""
        if self._menu is not None:
            return
        self._lp_fired = True
        self._drag_pos = None  # niente trascinamento col menù aperto
        self._carrying = True  # la metafora: lo stai tenendo in mano
        self._lift_started_at = time.monotonic()
        self._held_until = time.monotonic() + 3600.0
        self._lift_pose_name = "held"
        self.pet.set_sprite_override("held")
        self._sync_lift_pose()
        self.pet.release_swing()
        self.brain._timer.stop()
        self._menu = QuickMenu(self.info)
        self._menu.offline.connect(self._menu_offline)
        self._menu.asked.connect(self._menu_ask)
        self._menu.trained.connect(self._open_training)
        self._menu.closed.connect(self._menu_closed)
        m = self._menu
        m.set_family_mode(self.world.family_mode)
        m.adjustSize()
        screen = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        x = self.x() + self.width() // 2 - m.width() // 2
        y = self.y() - m.height() - 14
        if y < screen.top() + 8:
            y = min(self.y() + self.height() + 10, screen.bottom() - m.height() - 8)
        x = max(screen.left() + 8, min(x, screen.right() - m.width() - 8))
        y = max(screen.top() + 8, min(y, screen.bottom() - m.height() - 8))
        m.move(x, y)
        m.show()
        m.raise_()
        m._input.setFocus()

    def _menu_closed(self):
        self._menu = None
        self._carrying = False
        self._held_until = 0.0
        self._lift_started_at = 0.0
        self._lift_pose_name = None
        self.pet.set_sprite_override(None)
        self.settle_to_floor()
        if not self.brain.sleeping:
            self.brain._timer.start(random.randint(6500, 12000))

    def _menu_offline(self, key: str):
        """Azioni OFFLINE: funzionano sempre, anche senza internet!"""
        if self._menu is not None:
            self._menu.close()  # garantisce la chiusura e il riavvio del ritmo
        if key == "tip":
            self.say(tips.random_tip(), mood=Mood.HAPPY, instant=True)
        elif key == "joke":
            self.say(tips.random_joke(), mood=Mood.HAPPY, instant=True)
        elif key == "greet":
            self.say(tips.random_greeting(), mood=Mood.HAPPY, instant=True)
            self.pet.landing_bounce()
        elif key == "sound":
            self.world.hover_audio.set_enabled(True)
            self.world.settings.setValue("hover_sound", True)
            self.say(
                "La melodia parte solo quando passi su di me. 🎵", mood=Mood.TALKING, instant=True
            )
        elif key == "dance":
            self.world.profile.reward(self.character_key, "festive", 0.02)
            self.world.profile.interact("dance")
            self.brain.do_gesture()
        elif key == "nap":
            self.brain.sleep()
        elif key == "ball":
            self.world.throw_ball(self)
        elif key == "cookie":
            self.world.give_cookie(self)
        elif key == "follow":
            self.world.toggle_follow_cursor()
            on = bool(self.settings.value("follow_cursor", True, type=bool))
            self.say(
                "Ok! Ti seguo con lo sguardo! 🖱️" if on else "Va bene, resto dove sono!",
                mood=Mood.HAPPY,
                instant=True,
            )
        elif key == "home":
            self.go_home()
        elif key == "well":
            self.world.open_wellbeing()

    def _open_training(self):
        """🎓 Menù Addestramento: domande del profilo a risposta CLICCABILE."""
        if self._menu is not None:
            self._menu.close()
        prof = self.world.profile
        panel = TrainingPanel(
            prof, self.character_key, self.display_name(), family=self.world.family_mode
        )
        panel.reacted.connect(self._train_reacted)
        panel.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        screen = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        x = min(self.x() + self.width() + 12, screen.right() - 390)
        y = max(screen.top() + 12, min(self.y(), screen.bottom() - 300))
        panel.move(x, y)
        self._train = panel
        panel.show()
        panel.raise_()

    def _train_reacted(self, msg: str):
        self.say(msg, mood=Mood.HAPPY, instant=True)
        prof = self.world.profile
        self.engine.set_profile_extra(prof.chat_persona(self.character_key))

    def _menu_ask(self, text: str):
        """La domanda parte su duck.ai — la risposta nel fumetto del pet!"""
        if self._menu is not None:
            self._menu.close()  # garantisce la chiusura e il riavvio del ritmo
        self.pet.set_mood(Mood.THINKING)
        self.bubble.thinking()
        self.bubble.show()
        self._place_bubble()
        info = self.info
        self.world.engine.set_persona(info["voice"], info["name"], info["emoji"])
        self.world.engine.set_profile_extra(self.world.profile.chat_persona(self.character_key))
        self.world.engine.ask_background(text, self._answer_ready.emit)

    def _show_answer(self, reply: str):
        """La risposta si popola nel fumetto, un fumetto alla volta!"""
        if not reply:
            self.say(
                "Mmh, non riesco a rispondere… riprova tra poco! 🌐", mood=Mood.SAD, instant=True
            )
            return
        self.pet.set_mood(Mood.TALKING)
        chunks = _chunk_bubbles(reply)
        # La risposta di riserva non deve sembrare una risposta del servizio.
        if not self.world.engine.last_was_ai and self.world.engine.last_error:
            chunks[0] = f"(risposta locale) {chunks[0]}"
        for i, ch in enumerate(chunks):
            QTimer.singleShot(i * 3800, lambda c=ch: self.say(c, mood=Mood.TALKING, instant=True))
        QTimer.singleShot(len(chunks) * 3800 + 3200, lambda: self.pet.set_mood(Mood.IDLE))

    def _context_menu(self, pos):
        menu = QMenu(self)

        chat_action = QAction("💬 Apri chat", menu)
        chat_action.triggered.connect(self.open_chat)
        menu.addAction(chat_action)

        rename_action = QAction(f"✏️ Cambia nome… (ora: {self.display_name})", menu)
        rename_action.triggered.connect(self._rename_pet)
        menu.addAction(rename_action)

        tip_action = QAction("💡 Un suggerimento!", menu)
        tip_action.triggered.connect(lambda: self.say(tips.random_tip()))
        menu.addAction(tip_action)

        joke_action = QAction("😄 Una battuta", menu)
        joke_action.triggered.connect(lambda: self.say(tips.random_joke()))
        menu.addAction(joke_action)

        menu.addSeparator()

        ball_action = QAction("🎾 Lancia la palla!", menu)
        ball_action.triggered.connect(lambda: self.world.throw_ball(self))
        menu.addAction(ball_action)

        cookie_action = QAction("🍪 Dai un biscotto", menu)
        cookie_action.triggered.connect(lambda: self.world.give_cookie(self))
        menu.addAction(cookie_action)

        follow_action = QAction("🖱️ Segui il cursore", menu, checkable=True)
        follow_action.setChecked(bool(self.settings.value("follow_cursor", True, type=bool)))
        follow_action.triggered.connect(self.world.toggle_follow_cursor)
        menu.addAction(follow_action)

        home_action = QAction("🏠 Torna a casa", menu)
        home_action.triggered.connect(self.go_home)
        menu.addAction(home_action)

        reduce_action = QAction("🌿 Movimento ridotto", menu, checkable=True)
        reduce_action.setChecked(motion_is_reduced())
        reduce_action.toggled.connect(self._set_reduced_motion)
        menu.addAction(reduce_action)

        melody_action = QAction("🎵 Melodia solo al passaggio", menu, checkable=True)
        melody_action.setChecked(self.world.hover_audio.enabled)
        melody_action.toggled.connect(self._set_hover_melody)
        menu.addAction(melody_action)

        menu.addSeparator()

        curiosity_action = QAction("🔍 Curiosità da duck.ai", menu, checkable=True)
        curiosity_action.setChecked(self.world.curiosity_enabled)
        curiosity_action.triggered.connect(self.world.toggle_curiosity)
        menu.addAction(curiosity_action)

        privacy_action = QAction("🔒 La tua privacy…", menu)
        privacy_action.triggered.connect(self.world.privacy_note)
        menu.addAction(privacy_action)

        settings_action = QAction("⚙️ Impostazioni…", menu)
        settings_action.triggered.connect(self.world.open_settings)
        menu.addAction(settings_action)

        control_action = QAction("🪟 Centro di controllo…", menu)
        control_action.triggered.connect(self.world.open_control_center)
        menu.addAction(control_action)

        wellbeing_action = QAction("🌿 Momenti per te…", menu)
        wellbeing_action.triggered.connect(self.world.open_wellbeing)
        menu.addAction(wellbeing_action)

        family_action = QAction("👨‍👩‍👧 Modalità famiglia", menu, checkable=True)
        family_action.setChecked(self.world.family_mode)
        family_action.toggled.connect(self.world.set_family_mode)
        menu.addAction(family_action)

        proactive_action = QAction("💡 Suggerimenti ogni tanto", menu, checkable=True)
        proactive_action.setChecked(self.settings.value("proactive", False, type=bool))
        proactive_action.toggled.connect(self.world.toggle_proactive)
        menu.addAction(proactive_action)

        if self.brain.sleeping:
            wake_action = QAction("⏰ Sveglia!", menu)
            wake_action.triggered.connect(lambda: self.brain.wake())
            menu.addAction(wake_action)
        else:
            sleep_action = QAction("💤 Vai a dormire", menu)
            sleep_action.triggered.connect(self.brain.sleep)
            menu.addAction(sleep_action)

        show_all_action = QAction("👀 Mostra tutti", menu)
        show_all_action.triggered.connect(self.world.show_all)
        menu.addAction(show_all_action)

        hide_action = QAction("🙈 Nascondimi", menu)
        hide_action.triggered.connect(self.hide)
        menu.addAction(hide_action)

        menu.addSeparator()

        models = QMenu("🤖 Modello AI", menu)
        group = QActionGroup(models)
        group.setExclusive(True)
        for label, mid in MODELS.items():
            a = QAction(label, models, checkable=True)
            a.setChecked(mid == self.world.engine.model)
            a.triggered.connect(lambda checked=False, m=mid: self.world.set_model(m))
            group.addAction(a)
            models.addAction(a)
        menu.addMenu(models)

        reset_action = QAction("🔄 Nuova conversazione", menu)
        reset_action.triggered.connect(self.world.reset_chat)
        menu.addAction(reset_action)

        menu.addSeparator()
        quit_action = QAction("👋 Esci", menu)
        quit_action.triggered.connect(self.world.quit)
        menu.addAction(quit_action)

        menu.exec(pos)

    # ------------------------------------------------------------------ API

    def say(self, text: str, mood: Mood = Mood.TALKING, instant: bool = False):
        if mood != Mood.SLEEP:
            self.pet.set_mood(mood)
        shown = text.strip()
        if len(shown) > 170:
            cut = shown[:170]
            sp = cut.rfind(" ")
            shown = (cut[:sp] if sp > 60 else cut) + "…"
        self.bubble.say(shown, instant=instant or len(shown) <= 70)
        self.bubble.show()
        self._place_bubble()
        self._bubble_gen += 1
        gen = self._bubble_gen
        QTimer.singleShot(BUBBLE_VISIBLE_MS, lambda: self._hide_bubble_if(gen))
        if mood == Mood.TALKING:
            QTimer.singleShot(3500, lambda: self.pet.set_mood(Mood.IDLE))

    def _hide_bubble_if(self, gen: int):
        if gen == self._bubble_gen:
            self.bubble.hide_bubble()

    def _place_bubble(self):
        screen = QApplication.screenAt(self.pos()) or QApplication.primaryScreen()
        geo = screen.availableGeometry()
        self.bubble.adjustSize()
        bw, bh = self.bubble.width(), self.bubble.height()
        x = self.x() + self.width() // 2 - bw // 2
        y = self.y() - bh - 12
        if y < geo.top() + 8:
            y = self.y() + self.height() + 12
        x = max(geo.left() + 6, min(x, geo.right() - bw - 6))
        self.bubble.move(x, y)

    def open_chat(self):
        self.world.open_chat(self)

    def closeEvent(self, event):
        self.save_position()
        event.accept()


class World(QObject):
    # ── interazioni con gli oggetti (palla, biscotto) e segui-cursore ──

    @property
    def profile(self):
        """Profilo LOCALE dell'installazione (unico, cresce nel tempo)."""
        if getattr(self, "_profile", None) is None:
            from .profile import Profile

            self._profile = Profile()
        return self._profile

    def throw_ball(self, win):
        old = getattr(self, "_ball", None)
        if old is not None:
            try:
                old._t.stop()
                old.close()
            except Exception:
                pass
        ground = win.floor_y() + win.height()
        dirn = 1 if random.random() > 0.5 else -1
        ball = Prop(
            self,
            "ball",
            win.x() + win.width() // 2,
            ground - 150,
            vx=dirn * random.uniform(300, 560),
            vy=-random.uniform(280, 560),
        )
        ball.show()
        self._ball = ball
        win.pet.set_mood(Mood.HAPPY)
        win.say(tips.random_ball(), mood=Mood.HAPPY, instant=True)
        self.profile.reward(win.character_key, "playful", 0.02)
        self.profile.interact("play")
        win.brain.chase_prop(ball)
        QTimer.singleShot(1600, lambda: win.pet.set_mood(Mood.IDLE))

    def give_cookie(self, win):
        old = getattr(self, "_cookie", None)
        if old is not None:
            try:
                old._t.stop()
                old.close()
            except Exception:
                pass
        ground = win.floor_y() + win.height()
        screen = (win.screen() or QApplication.primaryScreen()).availableGeometry()
        desired_x = win.x() + random.randint(140, 300)
        x = reachable_prop_x(
            desired_x,
            30,
            win.width(),
            screen.left(),
            screen.right(),
        )
        cookie = Prop(self, "cookie", x, ground - 30)
        cookie.show()
        self._cookie = cookie
        win.say("Mmmh, un biscotto! 🍪", mood=Mood.HAPPY, instant=True)
        win.brain.feed_prop(cookie)

    def toggle_follow_cursor(self, checked=None):
        val = (
            not bool(self.settings.value("follow_cursor", True, type=bool))
            if checked is None
            else bool(checked)
        )
        self.settings.setValue("follow_cursor", val)
        for w in self.wins:
            w.follow_cursor = val

    def set_hover_sound(self, enabled: bool):
        self.hover_audio.set_enabled(bool(enabled))
        self.settings.setValue("hover_sound", bool(enabled))

    def set_reduced_motion(self, enabled: bool):
        enabled = bool(enabled)
        set_motion_reduced(enabled)
        self.settings.setValue("reduce_motion", enabled)
        for win in self.wins:
            if enabled and getattr(win, "_fall_timer", None) is not None:
                win._fall_timer.stop()
                win._fall = None
                win.move(win.x(), win.floor_y())
            win.pet.update()

    def open_settings(self):
        if getattr(self, "_settings_panel", None) is None:
            from .settings_panel import PennySettingsDialog

            self._settings_panel = PennySettingsDialog(self)
        self._settings_panel.refresh()
        self._settings_panel.show()
        self._settings_panel.raise_()
        self._settings_panel.activateWindow()
        return self._settings_panel

    def open_control_center(self):
        if getattr(self, "_control_center", None) is None:
            from .settings_panel import PennyControlCenter

            self._control_center = PennyControlCenter(self)
        self._control_center.show()
        self._control_center.raise_()
        self._control_center.activateWindow()
        return self._control_center

    def show_welcome(self):
        if getattr(self, "_welcome_dialog", None) is None:
            from .settings_panel import PennyWelcomeDialog

            self._welcome_dialog = PennyWelcomeDialog(self)
        self._welcome_dialog.show()
        self._welcome_dialog.raise_()
        self._welcome_dialog.activateWindow()
        return self._welcome_dialog

    """Il mondo dei tre amici: chat condivisa, vassoio, suggerimenti."""

    def __init__(self, settings: QSettings, argv):
        super().__init__()
        self.settings = settings
        from .hover_audio import HoverMelody

        self.hover_audio = HoverMelody(enabled=settings.value("hover_sound", True, type=bool))
        self.engine = ChatEngine(model=settings.value("model", DEFAULT_MODEL, type=str))
        self.bridge = EngineBridge()
        self.bridge.answered.connect(self._on_answer)
        self.bridge.busy.connect(self._on_busy)
        self.bridge.token.connect(self._on_token)
        self.bridge.status.connect(self._on_status)
        self.chat = ChatPanel()
        self.chat.submitted.connect(self._on_user_message)
        self.chat.model_changed.connect(self.set_model)
        self.chat.reset_requested.connect(self.reset_chat)
        self.chat.stop_requested.connect(self._stop_answer)
        self.chat.retry_requested.connect(self._retry_last)
        self.chat.closed.connect(lambda: self._for_each(lambda w: w.pet.set_mood(Mood.IDLE)))
        self._last_prompt = ""
        self._stream_started = False
        self._active_cancel = None
        self.wins = []
        self.brains = []
        self._speaker = None

        # curiosità privacy-safe su duck.ai
        self.curiosity = CuriosityFinder(self.engine.model)
        self.curiosity_enabled = settings.value("curiosity", True, type=bool)

        self._proactive = QTimer(self)
        self._proactive.timeout.connect(self._proactive_tick)
        if settings.value("proactive", False, type=bool):
            self._proactive.start(PROACTIVE_INTERVAL_MS)

        self.family_mode = settings.value("family_mode", False, type=bool)
        self.engine.family_mode = self.family_mode
        if self.family_mode:
            # All'avvio vale la stessa regola di quando la si attiva.
            self.curiosity_enabled = False
            settings.setValue("curiosity", False)
        self._wellbeing_panel = None
        self._gentle_timer = QTimer(self)
        self._gentle_timer.timeout.connect(self._gentle_tick)
        if settings.value("gentle_reminders", False, type=bool):
            self._gentle_timer.start(45 * 60 * 1000)

    def build(self, primary: str):
        order = [primary] + [k for k in CHARACTERS if k != primary]
        for i, key in enumerate(order):
            win = PetWindow(self, self.settings, key)
            win.load_position(index=i, total=len(order))
            self.wins.append(win)
            self.brains.append(win.brain)
        for win in self.wins:
            win.show()
        main = self.wins[0]
        QTimer.singleShot(500, lambda: main.say(main.info["hello"], mood=Mood.HAPPY))
        QTimer.singleShot(4200, lambda: main.pet.set_mood(Mood.IDLE))
        return main

    def show_all(self):
        """Recupera tutti i personaggi, anche dopo «Nascondimi»."""
        for win in self.wins:
            win.show()
            win.clamp_to_floor(use_cursor=False)
            win.raise_()

    def attach_single_instance(self, server):
        """Riceve i comandi delle successive invocazioni del launcher."""
        if server is None:
            return
        self._single_instance_server = server
        server.newConnection.connect(self._single_instance_connection)

    def _single_instance_connection(self):
        server = getattr(self, "_single_instance_server", None)
        if server is None:
            return
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            conn.readyRead.connect(lambda c=conn: self._single_instance_command(c))
            conn.disconnected.connect(conn.deleteLater)

    def _single_instance_command(self, conn):
        data = bytes(conn.readAll()).decode("utf-8", "replace")
        if "reset" in data:
            self.reset_positions_and_show()
        else:
            self.show_all()
        conn.disconnectFromServer()

    def reset_positions_and_show(self):
        """Ripristina la fila iniziale su tutti i monitor disponibili."""
        for key in tuple(CHARACTERS) + ("felix",):
            self.settings.remove(f"pos/{key}")
        for index, win in enumerate(self.wins):
            win.load_position(index=index, total=len(self.wins))
            win.show()
            win.raise_()
        self.settings.sync()

    def _for_each(self, fn):
        for w in self.wins:
            fn(w)

    def open_chat(self, win: PetWindow):
        self._speaker = win
        win.brain.on_user_interaction()
        info = win.info
        name = win.display_name
        self.engine.set_persona(info["voice"].replace(info["name"], name), name, info["emoji"])
        self.engine.set_profile_extra(self.profile.chat_persona(win.character_key))
        self.chat.set_persona(name, info["emoji"])
        if self.family_mode:
            self.chat.set_status("modalità famiglia · risposte locali")
        elif not self.chat._busy:
            self.chat.set_status(f"duck.ai · {self.engine.model}")
        screen = QApplication.screenAt(win.pos()) or QApplication.primaryScreen()
        geo = screen.availableGeometry()
        cw, ch = self.chat.width(), self.chat.height()
        pos = win.mapToGlobal(QPoint(win.width() + 10, -20))
        if pos.x() + cw > geo.right():
            pos.setX(win.x() - cw - 10)
        pos.setY(max(geo.top() + 8, min(pos.y(), geo.bottom() - ch - 8)))
        self.chat.move(pos)
        self.chat.show()
        self.chat.raise_()
        self.chat.activateWindow()
        win.pet.set_mood(Mood.HAPPY)
        QTimer.singleShot(700, lambda: win.pet.set_mood(Mood.IDLE))

    def _on_user_message(self, text: str, *, retry: bool = False):
        win = self._speaker or self.wins[0]
        self._last_prompt = text
        if not retry:
            prof = self.profile
            pend = prof.pending_question()
            if pend:
                topics = prof.record_answer(pend["q"], pend["text"], text)
                prof.clear_pending()
                prof.reward(pend.get("key") or win.character_key, "affectionate", 0.02)
                for t in (topics or [])[:2]:
                    prof.add_interest(t, 0.5)
            prof.interact("chat")
        win.pet.set_mood(Mood.THINKING)
        win.bubble.thinking()
        win.bubble.show()
        win._place_bubble()
        self._stream_started = False
        self.chat.finish_stream()
        self.chat.set_retry_available(False)
        self.bridge.busy.emit(True)
        self.chat.show_thinking()
        self._active_cancel = self.engine.ask_background(
            text,
            self.bridge.answered.emit,
            on_token=self.bridge.token.emit,
            on_status=self.bridge.status.emit,
        )

    def _retry_last(self):
        if self._last_prompt:
            # Riparti da una conversazione pulita: una risposta interrotta
            # non deve duplicare il messaggio o lasciare metà contesto.
            self.engine.reset()
            self._on_user_message(self._last_prompt, retry=True)

    def _stop_answer(self):
        self.chat.set_status("Annullamento…")
        self.engine.cancel()

    def _on_token(self, token: str):
        if not self._stream_started:
            self._stream_started = True
            self.chat.start_stream_message()
        self.chat.append_stream(token)

    def _on_status(self, state: str, message: str):
        labels = {
            "preparing": "preparo la chat",
            "waiting": "pausa del servizio",
            "connecting": "connessione",
            "challenge": "verifica accesso",
            "streaming": "sta scrivendo",
            "retry": "nuovo tentativo",
            "done": "duck.ai",
            "offline": "modalità locale",
            "cancelled": "richiesta annullata",
            "error": "risposta interrotta",
        }
        label = labels.get(state, state)
        if state == "done":
            self.chat.set_status(f"duck.ai · {self.engine.model}")
        else:
            self.chat.set_status(label, message)

    def _on_answer(self, reply: str):
        self.bridge.busy.emit(False)
        win = self._speaker or self.wins[0]
        cancelled = self.engine.last_was_cancelled
        if cancelled and not reply:
            self.chat.finish_stream()
            self._stream_started = False
            self.chat.set_status("richiesta annullata", self.engine.last_error)
            win.pet.set_mood(Mood.IDLE)
            return
        if self._stream_started:
            self.chat.finish_stream()
        else:
            self.chat.add_message(reply, mine=False)
        self._stream_started = False
        win.say(reply, mood=Mood.HAPPY if self.engine.last_was_ai else Mood.TALKING)
        self.chat.select_model(self.engine.model)
        detail = self.engine.last_error
        if cancelled:
            mode = "risposta interrotta"
        else:
            mode = "duck.ai" if self.engine.last_was_ai else "modalità locale"
        self.chat.set_status(f"{mode} · {self.engine.model}", detail)
        self.chat.set_retry_available(bool(detail))
        QTimer.singleShot(2600, lambda: win.pet.set_mood(Mood.IDLE))

    def _on_busy(self, busy: bool):
        self.chat.set_busy(busy)

    def set_model(self, model_id: str):
        self.engine.set_model(model_id)
        self.curiosity.set_model(model_id)
        self.chat.select_model(model_id)
        self.settings.setValue("model", model_id)
        label = next((k for k, v in MODELS.items() if v == model_id), model_id)
        win = self._speaker or self.wins[0]
        win.say(f"Modello impostato su {label}!", instant=True)

    def _wellbeing_say(self, text: str):
        win = self._speaker or (self.wins[0] if self.wins else None)
        if win is not None:
            win.say(text, mood=Mood.HAPPY, instant=True)

    def open_wellbeing(self):
        if self._wellbeing_panel is None:
            self._wellbeing_panel = WellbeingPanel(
                self.profile,
                family=self.family_mode,
                reminders=self.settings.value("gentle_reminders", False, type=bool),
            )
            self._wellbeing_panel.say.connect(self._wellbeing_say)
            self._wellbeing_panel.reminders_changed.connect(self.toggle_gentle_reminders)
            self._wellbeing_panel.family_changed.connect(self.set_family_mode)
            self._wellbeing_panel.erased.connect(self._after_data_erased)
        self._wellbeing_panel.show()
        self._wellbeing_panel.raise_()
        self._wellbeing_panel.activateWindow()

    def _after_data_erased(self):
        # Ferma subito eventuali risposte in volo e azzera lo stato runtime.
        self.engine.reset()
        self._proactive.stop()
        self._gentle_timer.stop()
        self.family_mode = False
        self.engine.family_mode = False
        self.curiosity_enabled = True
        self.engine.set_model(DEFAULT_MODEL)
        self.curiosity.set_model(DEFAULT_MODEL)
        self.chat.select_model(DEFAULT_MODEL)
        self.hover_audio.set_enabled(True)
        set_motion_reduced(False)
        # Toglie subito anche nome, conversazione e contesto in memoria.
        self.engine.set_profile_extra("")
        self.chat.clear_history()
        if self._wellbeing_panel is not None:
            self._wellbeing_panel.sync_family(False)
            self._wellbeing_panel.sync_reminders(False)
        for item in self.wins:
            item.follow_cursor = True
            item._fall = None
            if getattr(item, "_fall_timer", None) is not None:
                item._fall_timer.stop()
            item.brain.on_user_interaction()
        self.reset_positions_and_show()
        # QSettings non deve conservare posizione, modello o preferenze:
        # il pulsante promette la cancellazione di tutti i dati locali.
        if self.settings.value("autostart", False, type=bool):
            from .autostart import AutoStart

            AutoStart().set_enabled(False)
        self.settings.clear()
        self.settings.sync()
        if getattr(self, "_settings_panel", None) is not None:
            self._settings_panel.refresh()
        win = self._speaker or (self.wins[0] if self.wins else None)
        if win is not None:
            info = win.info
            name = win.display_name
            self.engine.set_persona(info["voice"], name, info["emoji"])
            if self.chat.isVisible():
                self.chat.set_persona(name, info["emoji"])
                self.chat.set_status(f"duck.ai · {self.engine.model}")

    def set_family_mode(self, enabled: bool, announce: bool = True):
        self.family_mode = bool(enabled)
        self.settings.setValue("family_mode", self.family_mode)
        self.engine.family_mode = self.family_mode
        if self.family_mode:
            self.curiosity_enabled = False
            self.settings.setValue("curiosity", False)
        if self._wellbeing_panel is not None:
            self._wellbeing_panel.sync_family(self.family_mode)
        if self.chat.isVisible():
            self.chat.set_status(
                "modalità famiglia · risposte locali"
                if self.family_mode
                else f"duck.ai · {self.engine.model}"
            )
        if announce:
            self._wellbeing_say(
                "Modalità famiglia: risposte locali e contenuti guidati. 👨‍👩‍👧"
                if self.family_mode
                else "Modalità famiglia disattivata."
            )

    def toggle_proactive(self, enabled: bool):
        """Suggerimenti spontanei solo su richiesta: mai notifiche insistenti."""
        enabled = bool(enabled)
        self.settings.setValue("proactive", enabled)
        if enabled:
            self._proactive.start(PROACTIVE_INTERVAL_MS)
        else:
            self._proactive.stop()
        self._wellbeing_say(
            "Ogni tanto ti lascerò un pensierino, senza esagerare. 💡"
            if enabled
            else "Niente suggerimenti spontanei. Resto qui in silenzio. 🌿"
        )

    def toggle_gentle_reminders(self, enabled: bool, announce: bool = True):
        enabled = bool(enabled)
        self.settings.setValue("gentle_reminders", enabled)
        if enabled:
            self._gentle_timer.start(45 * 60 * 1000)
        else:
            self._gentle_timer.stop()
        if announce:
            self._wellbeing_say(
                "Un promemoria leggero ogni tanto, solo con Penny aperta. 💧"
                if enabled
                else "Promemoria spenti. Nessun problema. 🌿"
            )

    def _gentle_tick(self):
        awake = [w for w in self.wins if w.isVisible() and not w.brain.sleeping]
        if not awake:
            return
        win = random.choice(awake)
        win.say(
            random.choice(
                [
                    "Un sorso d'acqua? 💧",
                    "Due spalle morbide e un respiro: come va? 🌿",
                    "Se ti va, appoggia i piedi per terra un momento. 🦶",
                ]
            ),
            instant=True,
        )

    def toggle_curiosity(self, enabled: bool):
        if enabled and self.family_mode:
            self._wellbeing_say("In modalità famiglia resto offline: niente servizi esterni. 🔒")
            return
        self.curiosity_enabled = enabled
        self.settings.setValue("curiosity", enabled)
        win = self._speaker or self.wins[0]
        if enabled:
            win.say("Bene! Nei tempi morti cercherò curiosità carine. 🔍", instant=True)
        else:
            win.say("Ok, niente ricerche: resto in silenzio creativo!", instant=True)

    def privacy_note(self):
        win = self._speaker or self.wins[0]
        win.say(
            "La tua privacy è al sicuro! 🔒 Cerco solo curiosità generiche "
            "da un elenco fisso: non raccolgo, non leggo e non invio mai i "
            "tuoi dati, schermate o digitazioni.",
            mood=Mood.HAPPY,
            instant=True,
        )

    def reset_chat(self):
        self.engine.reset()
        self.chat.finish_stream()
        self._stream_started = False
        self.chat.set_retry_available(False)
        self.bridge.busy.emit(False)
        self.chat.set_status("nuova conversazione")
        self.chat.add_message("— nuova conversazione —", mine=False)
        win = self._speaker or self.wins[0]
        win.say("Nuova conversazione! Ripartiamo da zero.", instant=True)

    def _proactive_tick(self):
        awake = [w for w in self.wins if not w.brain.sleeping and w.isVisible()]
        if not awake:
            return
        win = random.choice(awake)
        r = random.random()
        if r < 0.5:
            win.say(tips.random_tip(), instant=True)
        elif r < 0.8:
            win.say(tips.random_joke(), instant=True)
        else:
            win.say(tips.random_classic(), instant=True)

    def wake_all(self):
        for b in self.brains:
            b.wake(gentle=True)

    def sleep_all(self):
        for b in self.brains:
            if not b.sleeping:
                b.sleep()

    def quit(self):
        for w in self.wins:
            w.save_position()
        self.settings.sync()
        QApplication.quit()

    def close_all(self):
        for w in self.wins:
            w.save_position()
            w.bubble.hide()
        self.chat.close()


def _tray_icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    from PySide6.QtGui import QPainterPath, QPen

    p.setPen(
        QPen(
            QColor("#5fc9c9"),
            10,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    path = QPainterPath()
    path.moveTo(32, 10)
    path.lineTo(32, 46)
    path.moveTo(24, 54)
    path.lineTo(32, 46)
    path.lineTo(40, 54)
    p.drawPath(path)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#171926"))
    p.drawEllipse(24, 12, 8, 8)
    p.drawEllipse(36, 12, 8, 8)
    p.end()
    return QIcon(pix)


def run(argv=None, *, initial_action: str = "show"):
    argv = argv if argv is not None else sys.argv
    # La QApplication va creata UNA SOLA VOLTA: se __main__.py (o un altro
    # chiamante) ne ha già creata una, la riutilizziamo — niente crash da
    # doppia istanza.
    app = QApplication.instance()
    if app is None:
        app = QApplication(argv)
    app.setApplicationName("Penny")
    app.setOrganizationName("Penny")
    app.setQuitOnLastWindowClosed(False)

    from .single_instance import SingleInstance

    single = SingleInstance()
    if not single.try_start():
        if not single.notify_existing(initial_action):
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.warning(
                None,
                "Penny & Friends",
                "Penny risulta già in esecuzione ma non risponde.\n"
                "Chiudi l'altra istanza e riprova.",
            )
        return 0

    settings = QSettings()
    from .autostart import sync_from_settings

    sync_from_settings(settings)
    primary = settings.value("character", DEFAULT_CHARACTER, type=str)
    if primary not in CHARACTERS:
        primary = DEFAULT_CHARACTER

    world = World(settings, argv)
    world.attach_single_instance(single.server)
    world.build(primary)

    first_run = not settings.value("welcome_done", False, type=bool)
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray = QSystemTrayIcon(_tray_icon(), app)
        tray.setToolTip("Penny & Friends — amici del desktop")
        menu = QMenu()
        open_act = QAction("💬 Apri chat", menu)
        open_act.triggered.connect(lambda: world.open_chat(world.wins[0]))
        menu.addAction(open_act)
        tip_act = QAction("💡 Suggerimento", menu)
        tip_act.triggered.connect(lambda: world.wins[0].say(tips.random_tip(), instant=True))
        menu.addAction(tip_act)
        menu.addSeparator()
        show_act = QAction("👀 Mostra tutti", menu)
        show_act.triggered.connect(world.show_all)
        menu.addAction(show_act)
        settings_act = QAction("⚙️ Impostazioni…", menu)
        settings_act.triggered.connect(world.open_settings)
        menu.addAction(settings_act)
        control_act = QAction("🪟 Centro di controllo…", menu)
        control_act.triggered.connect(world.open_control_center)
        menu.addAction(control_act)
        menu.addSeparator()
        wake_act = QAction("⏰ Sveglia tutti", menu)
        wake_act.triggered.connect(world.wake_all)
        menu.addAction(wake_act)
        sleep_act = QAction("💤 Vai tutti a dormire", menu)
        sleep_act.triggered.connect(world.sleep_all)
        menu.addAction(sleep_act)
        menu.addSeparator()
        quit_act = QAction("👋 Esci", menu)
        quit_act.triggered.connect(world.quit)
        menu.addAction(quit_act)
        tray.setContextMenu(menu)
        tray.activated.connect(
            lambda reason: (
                world.open_chat(world.wins[0])
                if reason == QSystemTrayIcon.ActivationReason.Trigger
                else None
            )
        )
        tray.show()

    if not QSystemTrayIcon.isSystemTrayAvailable():
        # Senza tray l'app resta comunque comandabile: niente finestre
        # invisibili o uscita possibile solo dal terminale.
        center = world.open_control_center()
        center.place_top_right()

    if first_run:
        world.show_welcome()

    result = app.exec()
    single.unlock()
    return result
