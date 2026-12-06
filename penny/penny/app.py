"""
app.py — la casa di Penny & Friends: tre amici che vivono sul desktop,
camminano, giocano, dormono… e chattano con te. Stile Tamagotchi!
"""

from __future__ import annotations

import logging
import random
import sys

from PySide6.QtCore import (QObject, QPoint, Qt, QTimer, QSettings, Signal,
                            QPropertyAnimation, QEasingCurve)
from PySide6.QtGui import QCursor, QAction, QActionGroup, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QSystemTrayIcon,
    QWidget,
)

from . import tips
from .behavior import PetBrain
from .bubble import SpeechBubble
from .quickmenu import QuickMenu
from .characters import CHARACTERS, DEFAULT_CHARACTER, Mood, create_pet, get_character
from .chatpanel import ChatPanel
from .curiosity import CuriosityFinder
from .duckai import DEFAULT_MODEL, MODELS
from .engine import ChatEngine

log = logging.getLogger("penny.app")

PROACTIVE_INTERVAL_MS = 10 * 60 * 1000  # suggerimento ogni ~10 minuti
BUBBLE_VISIBLE_MS = 12 * 1000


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



class Prop(QWidget):
    """Oggettino sul pavimento: la palla rimbalzante o il biscotto."""

    def __init__(self, world, kind: str, x: int, y: int, vx: float = 0.0, vy: float = 0.0):
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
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
        screen = (QApplication.screenAt(QPoint(int(x), int(y))) or QApplication.primaryScreen()).availableGeometry()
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

    reacted = Signal(str)     # messaggio di feedback per il fumetto

    def __init__(self, prof, key: str, name: str, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel,
                                       QPushButton, QLineEdit)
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
            b.clicked.connect(
                lambda _=False, o=opt: self._pick(o["label"], o["topics"]))
            self._opts_box.addWidget(b)
        self._input.clear()

    def _pick(self, label: str, topics):
        self.prof.record_answer(self._qid, self._q, label, extra_topics=topics)
        self.prof.reward(self.key, random.choice(
            ("playful", "affectionate", "festive")), 0.01)
        self.reacted.emit(random.choice([
            "Segnato! Cresciamo insieme 🌟",
            "Bello saperlo! Lo metto nel tuo profilo 📝",
            "Ecco fatto, un passo in più per conoscerci! 💛",
            "Mi piace imparare cose su di te ✨"]))
        self._load()   # subito la prossima domanda — nessuna attesa

    def _custom(self):
        t = self._input.text().strip()
        if t:
            self._pick(t, [])


class PetWindow(QWidget):
    """Finestra del personaggio: larga ESATTAMENTE quanto il pet."""

    _answer_ready = Signal(str)   # risposta duck.ai → fumetto (thread-safe!)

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
        self._shake_reversals = 0
        self._shake_window_start = 0
        self._shake_last_dir = 0
        self._shake_cooldown = 0
        self._petting_time = 0
        self._carrying = False

        self.brain = PetBrain(self, world)

        # ── Scheletro 2D invisibile (rig): pilota le sprite RASTER di Nina e
        # Buddy con IK, galggi e molle. Nessuna grafica vettoriale: solo
        # composizione delle parti raster. Penny resta con le sue sprite.
        self.rig = None
        rig_key = {"felix": "nina", "nina": "nina", "buddy": "buddy"}.get(character_key)
        if rig_key:
            try:
                from .rig import Rig
                self.rig = Rig(rig_key)
            except Exception:
                self.rig = None
        self._rig_last_pos = QPoint(self.pos())
        self._rig_timer = QTimer(self)
        self._rig_timer.timeout.connect(self._rig_tick)
        self._rig_timer.start(33)
        self.follow_cursor = bool(self.settings.value("follow_cursor", True, type=bool))

    # ------------------------------------------------------ nome e personalità

    @property
    def display_name(self) -> str:
        """Nome del pet: quello scelto dall'utente, altrimenti quello di fabbrica."""
        return self.world.profile.pet_name(self.character_key, self.info["name"])

    def _rename_pet(self):
        from PySide6.QtWidgets import QInputDialog
        text, ok = QInputDialog.getText(
            self, "Cambia nome", f"Come vuoi chiamare {self.info['name']}?",
            text=self.display_name)
        if ok and text.strip():
            new = self.world.profile.rename_pet(
                self.character_key, text.strip(), self.info["name"])
            self.say(f"Da oggi mi chiamo {new}! 🥰", mood=Mood.HAPPY, instant=True)
            self.world.engine.set_profile_extra(
                self.world.profile.persona_extra(self.character_key))
            if self.world.chat.isVisible():
                self.world.chat.set_persona(new, self.info["emoji"])

    def _start_purr(self):
        """Le fusa sono SOLO del gatto — coerente con la specie.
        Suonano UNA volta e poi c'è una pausa: mai troppe di fila."""
        if self.brain.kind != "cat":
            return
        import time as _time
        if _time.time() < getattr(self, "_purr_next", 0.0):
            return
        self._purr_next = _time.time() + 9.0
        if getattr(self, "_purr", None) is None:
            try:
                import os as _os
                from PySide6.QtCore import QUrl
                from PySide6.QtMultimedia import QSoundEffect
                wav = _os.path.join(_os.path.dirname(__file__), "characters",
                                    "assets", "purr.wav")
                if not _os.path.exists(wav):
                    return
                eff = QSoundEffect()
                eff.setSource(QUrl.fromLocalFile(wav))
                eff.setLoopCount(1)          # UNA riproduzione, poi attesa
                eff.setVolume(0.5)
                self._purr = eff
            except Exception:
                self._purr = None
                return
        try:
            self._purr.play()
            QTimer.singleShot(3600, self._stop_purr)
            if random.random() < 0.55:
                self.say("prrr… 😽", mood=Mood.HAPPY, instant=True)
        except Exception:
            pass

    def _stop_purr(self):
        eff = getattr(self, "_purr", None)
        if eff is not None:
            try:
                eff.stop()
            except Exception:
                pass

    def _play_sfx(self, name: str, volume: float = 0.6):
        """Riproduce un verso REALE dagli asset (meow/bark/pant/chime)."""
        try:
            import os as _os
            from PySide6.QtCore import QUrl
            from PySide6.QtMultimedia import QSoundEffect
            wav = _os.path.join(_os.path.dirname(__file__), "characters",
                                "assets", f"{name}.wav")
            if not _os.path.exists(wav):
                return
            eff = QSoundEffect()
            eff.setSource(QUrl.fromLocalFile(wav))
            eff.setVolume(volume)
            sfx = getattr(self, "_sfx", [])
            sfx.append(eff)
            self._sfx = sfx[-6:]
            eff.play()
        except Exception:
            pass

    def _species_sound(self, volume: float = 0.8):
        """Il verso giusto per la specie: il gatto miagola, il cane abbaia,
        la penna emette il suo campanellio."""
        if self.brain.kind == "cat":
            self._play_sfx("meow", volume)
        elif self.brain.kind == "dog":
            self._play_sfx("bark", volume)
        else:
            self._play_sfx("chime", volume)

    # ------------------------------------------------------ posizione (memoria)

    def _pos_key(self) -> str:
        return f"pos/{self.character_key}"

    def load_position(self, index: int = 0):
        pos = self.settings.value(self._pos_key())
        if pos is not None:
            self.move(pos)
            self.move(self.x(), self.floor_y())   # sempre sulla barra!
            return
        screen = QApplication.primaryScreen().availableGeometry()
        # default: angolo in basso a destra, appoggiato alla barra inferiore
        self.move(screen.right() - self.width() - 28 - index * (self.width() + 18),
                  self.floor_y())

    def save_position(self):
        self.settings.setValue(self._pos_key(), self.pos())

    def floor_y(self) -> int:
        """Y massima della finestra: le zampe poggiano sulla barra inferiore.
        Il pet può accucciarsi, ma non deve mai nascondersi dietro la barra
        o scendere sotto di essa. 'custom_floor' (opzionale) serve alla demo
        o a chi vuole un pavimento proprio."""
        custom = getattr(self, "custom_floor", None)
        if custom is not None:
            return custom
        screen = QApplication.screenAt(self.pos()) or QApplication.primaryScreen()
        geo = screen.availableGeometry()
        return geo.bottom() - self.height()

    def clamp_to_floor(self):
        """Mai sotto la barra inferiore e mai fuori dal bordo dello schermo:
        anche preso per la collottola, le zampe restano sempre visibili."""
        fy = self.floor_y()
        if self.y() > fy:
            self.move(self.x(), fy)
        screen = (QApplication.screenAt(QCursor.pos())
                  or QApplication.screenAt(self.pos())
                  or QApplication.primaryScreen()).geometry()
        if self.y() + self.height() > screen.bottom() + 1:
            self.move(self.x(), screen.bottom() - self.height() + 1)
        if self.y() < screen.top():
            self.move(self.x(), screen.top())
        if self.x() < screen.left():
            self.move(screen.left(), self.y())
        elif self.x() > screen.right() - self.width():
            self.move(screen.right() - self.width(), self.y())

    def settle_to_floor(self):
        """Quando lo lasci, ricade dolcemente sulla barra inferiore:
        un animale vero non rimane a mezz'aria!"""
        fy = self.floor_y()
        if self.y() >= fy:
            self.move(self.x(), fy)
            return
        if getattr(self, "_settle", None) is not None:
            self._settle.stop()
        self._settle = QPropertyAnimation(self, b"pos", self)
        self._settle.setDuration(min(700, 160 + (fy - self.y()) * 3))
        self._settle.setEasingCurve(QEasingCurve.Type.InQuad)  # gravità
        self._settle.setStartValue(self.pos())
        self._settle.setEndValue(QPoint(self.x(), fy))
        self._settle.finished.connect(self.pet.landing_bounce)
        self._settle.start()

    def _rig_tick(self):
        """Aggiorna lo scheletro: velocità reale della finestra → passo senza
        scivolamento (i piedi restano piantati nel mondo)."""
        if self.rig is None:
            return
        now = self.pos()
        vx = (now.x() - self._rig_last_pos.x()) / 0.033
        self._rig_last_pos = QPoint(now)
        if self.brain.sleeping:
            self.rig.set_speed(0.0)
        else:
            self.rig.set_speed(vx)
        self.rig.sync_root(now.x() + self.width() / 2)
        cur = QCursor.pos()
        self.rig.set_cursor(cur.x() - now.x(), cur.y() - now.y(),
                            bool(getattr(self, "follow_cursor", True)))
        self.rig.update(0.033)
        self.pet.update()

    def sync_size(self):
        """La finestra segue la forma della sprite (profilo quando cammina,
        ritto su due zampe quando salta…), tenendo ferma la base."""
        w, h = self.pet.display_size()
        if (w, h) == (self.pet.width(), self.pet.height()):
            return
        anchor = self.pos() + QPoint(self.width() // 2, self.height())
        self.pet.setFixedSize(w, h)
        self.resize(w, h)
        self.move(anchor - QPoint(w // 2, h))
        self.clamp_to_floor()
        if self.bubble.isVisible():
            self._place_bubble()

    # ------------------------------------------------------------ interazione

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.brain.sleeping:
                self.brain.wake()          # "lo svegli toccandolo"
                return
            g = event.globalPosition().toPoint()
            self._drag_pos = g - self.frameGeometry().topLeft()
            self._drag_last = (g, event.timestamp())
            self._drag_moved = False
            self._drag_speed = 0.0
            self._shake_reversals = 0
            self._shake_window_start = event.timestamp()
            self._shake_last_dir = 0
            self._petting_time = 0
            self._lp_fired = False
            self._lp_start = g
            self._lp_timer.start(620)   # tieni premuto → menù rapido!
        elif event.button() == Qt.MouseButton.RightButton:
            self._context_menu(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event):
        if self._drag_pos is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        g = event.globalPosition().toPoint()
        self.move(g - self._drag_pos)
        self.clamp_to_floor()   # non si scende sotto la barra inferiore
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
            self._drag_speed = (vx ** 2 + vy ** 2) ** 0.5

            if self._drag_moved and not self._carrying:
                # preso per la collottola: dolcemente penzoloni
                self._carrying = True
                self.pet.set_sprite_override("dangle")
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
                    self.brain.on_user_interaction()
                    self.world.profile.reward(self.character_key, "affectionate", 0.02)
                    self.world.profile.interact("petting")
                    self._start_purr()   # fusa SOLO del gatto (dentro c'è il check)
                    if self.brain.kind == "dog":
                        self._play_sfx("pant", 0.5)     # il cane ansima di gioia
                    elif self.brain.kind == "pen":
                        self._play_sfx("chime", 0.5)
                    self.say(tips.random_petting(), mood=Mood.HAPPY, instant=True)

        self._drag_moved = True
        self._drag_last = (g, event.timestamp())

    def _do_shake_reaction(self):
        self.pet.set_mood(Mood.DIZZY)
        self.pet.shake_wobble()
        # scuotendolo si ARRAbbia: sibilo per il gatto, ringhio per il cane
        self._play_sfx({"cat": "hiss", "dog": "growl"}.get(self.brain.kind, "chime"), 0.7)
        self.say(random.choice(["Ehi! Piano! 😾", "Ssss! Non mi piace! 😾",
                                "Basta così! 😾"]), mood=Mood.DIZZY, instant=True)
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
            self.pet.release_swing()
            self.settle_to_floor()               # torna sulla barra con un balzo
            if self._drag_speed > 950:
                self.say(tips.random_landing(), mood=Mood.HAPPY, instant=True)
            self.save_position()
        elif self._drag_moved:
            self.settle_to_floor()
            self.pet.release_swing()
            self.save_position()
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
        self._drag_pos = None            # niente trascinamento col menù aperto
        self._carrying = True            # la metafora: lo stai tenendo in mano
        self.pet.set_sprite_override("dangle")
        self.pet.release_swing()
        self.brain._timer.stop()
        self._menu = QuickMenu(self.info)
        self._menu.offline.connect(self._menu_offline)
        self._menu.asked.connect(self._menu_ask)
        self._menu.trained.connect(self._open_training)
        self._menu.closed.connect(self._menu_closed)
        m = self._menu
        m.adjustSize()
        screen = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        x = self.x() + self.width() // 2 - m.width() // 2
        y = self.y() - m.height() - 14
        if y < screen.top() + 8:
            y = min(self.y() + self.height() + 10,
                    screen.bottom() - m.height() - 8)
        x = max(screen.left() + 8, min(x, screen.right() - m.width() - 8))
        y = max(screen.top() + 8, min(y, screen.bottom() - m.height() - 8))
        m.move(x, y)
        m.show()
        m.raise_()
        m._input.setFocus()

    def _menu_closed(self):
        self._menu = None
        self._carrying = False
        self.pet.set_sprite_override(None)
        self.settle_to_floor()
        if not self.brain.sleeping:
            self.brain._timer.start(random.randint(6500, 12000))

    def _menu_offline(self, key: str):
        """Azioni OFFLINE: funzionano sempre, anche senza internet!"""
        if self._menu is not None:
            self._menu.close()   # garantisce la chiusura e il riavvio del ritmo
        if key == "tip":
            self.say(tips.random_tip(), mood=Mood.HAPPY, instant=True)
        elif key == "joke":
            self.say(tips.random_joke(), mood=Mood.HAPPY, instant=True)
        elif key == "greet":
            self.say(tips.random_greeting(), mood=Mood.HAPPY, instant=True)
            self.pet.landing_bounce()
        elif key == "sound":
            self._species_sound(0.9)   # verso REALE: miao / bau / ding
            self.say(tips.random_sound(self.brain.kind), mood=Mood.TALKING,
                     instant=True)
        elif key == "dance":
            self.world.profile.reward(self.character_key, "festive", 0.02)
            self.world.profile.interact("dance")
            self.brain.do_gesture()
        elif key == "nap":
            self.brain.sleep()
        elif key == "ball":
            if self.brain.kind == "dog":
                self._play_sfx("bark", 0.7)
            self.world.throw_ball(self)
        elif key == "cookie":
            self.world.give_cookie(self)
        elif key == "follow":
            self.world.toggle_follow_cursor()
            on = bool(self.settings.value("follow_cursor", True, type=bool))
            self.say("Ok! Ti seguo con lo sguardo! 🖱️" if on else "Va bene, resto dove sono!",
                     mood=Mood.HAPPY, instant=True)

    def _open_training(self):
        """🎓 Menù Addestramento: domande del profilo a risposta CLICCABILE."""
        if self._menu is not None:
            self._menu.close()
        prof = self.world.profile
        panel = TrainingPanel(prof, self.character_key, self.display_name())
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
        self.engine.set_profile_extra(prof.persona_extra(self.character_key))

    def _menu_ask(self, text: str):
        """La domanda parte su duck.ai — la risposta nel fumetto del pet!"""
        if self._menu is not None:
            self._menu.close()   # garantisce la chiusura e il riavvio del ritmo
        self.pet.set_mood(Mood.THINKING)
        self.bubble.thinking()
        self.bubble.show()
        self._place_bubble()
        info = self.info
        self.world.engine.set_persona(info["voice"], info["name"], info["emoji"])
        self.world.engine.ask_background(text, self._answer_ready.emit)

    def _show_answer(self, reply: str):
        """La risposta si popola nel fumetto, un fumetto alla volta!"""
        if not reply:
            self.say("Mmh, non riesco a rispondere… riprova tra poco! 🌐",
                     mood=Mood.SAD, instant=True)
            return
        self.pet.set_mood(Mood.TALKING)
        chunks = _chunk_bubbles(reply)
        for i, ch in enumerate(chunks):
            QTimer.singleShot(i * 3800,
                              lambda c=ch: self.say(c, mood=Mood.TALKING,
                                                    instant=True))
        QTimer.singleShot(len(chunks) * 3800 + 3200,
                          lambda: self.pet.set_mood(Mood.IDLE))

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

        menu.addSeparator()

        curiosity_action = QAction("🔍 Curiosità da duck.ai", menu, checkable=True)
        curiosity_action.setChecked(self.world.curiosity_enabled)
        curiosity_action.triggered.connect(self.world.toggle_curiosity)
        menu.addAction(curiosity_action)

        privacy_action = QAction("🔒 La tua privacy…", menu)
        privacy_action.triggered.connect(self.world.privacy_note)
        menu.addAction(privacy_action)

        if self.brain.sleeping:
            wake_action = QAction("⏰ Sveglia!", menu)
            wake_action.triggered.connect(lambda: self.brain.wake())
            menu.addAction(wake_action)
        else:
            sleep_action = QAction("💤 Vai a dormire", menu)
            sleep_action.triggered.connect(self.brain.sleep)
            menu.addAction(sleep_action)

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
                old._t.stop(); old.close()
            except Exception:
                pass
        ground = win.floor_y() + win.height()
        dirn = 1 if random.random() > 0.5 else -1
        ball = Prop(self, "ball", win.x() + win.width() // 2, ground - 150,
                    vx=dirn * random.uniform(300, 560), vy=-random.uniform(280, 560))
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
                old._t.stop(); old.close()
            except Exception:
                pass
        ground = win.floor_y() + win.height()
        cookie = Prop(self, "cookie", win.x() + random.randint(140, 300), ground - 30)
        cookie.show()
        self._cookie = cookie
        win.say("Mmmh, un biscotto! 🍪", mood=Mood.HAPPY, instant=True)
        win.brain.feed_prop(cookie)

    def toggle_follow_cursor(self, checked=None):
        val = not bool(self.settings.value("follow_cursor", True, type=bool)) \
            if checked is None else bool(checked)
        self.settings.setValue("follow_cursor", val)
        for w in self.wins:
            w.follow_cursor = val

    """Il mondo dei tre amici: chat condivisa, vassoio, suggerimenti."""

    def __init__(self, settings: QSettings, argv):
        super().__init__()
        self.settings = settings
        self.engine = ChatEngine(model=settings.value("model", DEFAULT_MODEL, type=str))
        self.bridge = EngineBridge()
        self.bridge.answered.connect(self._on_answer)
        self.bridge.busy.connect(self._on_busy)
        self.chat = ChatPanel()
        self.chat.submitted.connect(self._on_user_message)
        self.chat.model_changed.connect(self.set_model)
        self.chat.reset_requested.connect(self.reset_chat)
        self.chat.closed.connect(lambda: self._for_each(lambda w: w.pet.set_mood(Mood.IDLE)))
        self.wins = []
        self.brains = []
        self._speaker = None

        # curiosità privacy-safe su duck.ai
        self.curiosity = CuriosityFinder(self.engine.model)
        self.curiosity_enabled = settings.value("curiosity", True, type=bool)

        self._proactive = QTimer(self)
        self._proactive.timeout.connect(self._proactive_tick)
        if settings.value("proactive", True, type=bool):
            self._proactive.start(PROACTIVE_INTERVAL_MS)

    def build(self, primary: str):
        order = [primary] + [k for k in CHARACTERS if k != primary]
        for i, key in enumerate(order):
            win = PetWindow(self, self.settings, key)
            win.load_position(index=i)
            self.wins.append(win)
            self.brains.append(win.brain)
        for win in self.wins:
            win.show()
        main = self.wins[0]
        QTimer.singleShot(500, lambda: main.say(main.info["hello"], mood=Mood.HAPPY))
        return main

    def _for_each(self, fn):
        for w in self.wins:
            fn(w)

    def open_chat(self, win: PetWindow):
        self._speaker = win
        win.brain.on_user_interaction()
        info = win.info
        name = win.display_name
        self.engine.set_persona(info["voice"].replace(info["name"], name), name, info["emoji"])
        self.engine.set_profile_extra(self.profile.persona_extra(win.character_key))
        self.chat.set_persona(name, info["emoji"])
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

    def _on_user_message(self, text: str):
        win = self._speaker or self.wins[0]
        prof = self.profile
        pend = prof.pending_question()
        if pend:
            topics = prof.record_answer(pend["q"], pend["text"], text)
            prof.clear_pending()
            prof.reward(pend.get("key") or win.character_key, "affectionate", 0.02)
            for t in (topics or [])[:2]:
                prof.add_interest(t, 0.5)
        prof.interact("chat")
        self.engine.set_profile_extra(prof.persona_extra(win.character_key))
        win.pet.set_mood(Mood.THINKING)
        win.bubble.thinking()
        win.bubble.show()
        win._place_bubble()
        self.bridge.busy.emit(True)
        self.chat.show_thinking()
        self.engine.ask_background(text, self.bridge.answered.emit)

    def _on_answer(self, reply: str):
        self.bridge.busy.emit(False)
        win = self._speaker or self.wins[0]
        win.say(reply, mood=Mood.HAPPY if self.engine.last_was_ai else Mood.TALKING)
        self.chat.add_message(reply, mine=False)
        mode = "duck.ai" if self.engine.last_was_ai else "modalità locale"
        self.chat.set_status(f"{mode} · {self.engine.model}")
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

    def toggle_curiosity(self, enabled: bool):
        self.curiosity_enabled = enabled
        self.settings.setValue("curiosity", enabled)
        win = self._speaker or self.wins[0]
        if enabled:
            win.say("Bene! Nei tempi morti cercherò curiosità carine. 🔍", instant=True)
        else:
            win.say("Ok, niente ricerche: resto in silenzio creativo!", instant=True)

    def privacy_note(self):
        win = self._speaker or self.wins[0]
        win.say("La tua privacy è al sicuro! 🔒 Cerco solo curiosità generiche "
                "da un elenco fisso: non raccolgo, non leggo e non invio mai i "
                "tuoi dati, schermate o digitazioni.", mood=Mood.HAPPY, instant=True)

    def reset_chat(self):
        self.engine.reset()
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
    from PySide6.QtGui import QPen, QPainterPath
    p.setPen(QPen(QColor("#5fc9c9"), 10, Qt.PenStyle.SolidLine,
                  Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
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


def run(argv=None):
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

    settings = QSettings()
    primary = settings.value("character", DEFAULT_CHARACTER, type=str)
    if primary not in CHARACTERS:
        primary = DEFAULT_CHARACTER

    world = World(settings, argv)
    world.build(primary)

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
            lambda reason: world.open_chat(world.wins[0])
            if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        tray.show()

    return app.exec()
