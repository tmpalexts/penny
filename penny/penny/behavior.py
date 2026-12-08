"""
behavior.py — il cervellino Tamagotchi evoluto di Penny & Friends.

Routine quotidiana (giorno/notte), bisogni (energia e allegria),
movimenti fluidi, azioni caratteristiche per personaggio, gioco di
gruppo e curiosità su duck.ai nel rispetto della privacy.
"""

from __future__ import annotations

import random

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPropertyAnimation, QTimer
from PySide6.QtGui import QCursor

from . import tips
from .characters.base import Mood
from .curiosity import ANNOUNCE, THINKING
from .geometry import pet_travel_bounds, prop_target_x
from .rhythm import BehaviorRhythm

NIGHT_START = 22  # ore 22:00 → 7:00: pisolone notturno
NIGHT_END = 7


class PetBrain(QObject):
    """Stato autonomo del personaggio: più simile a un piccolo compagno."""

    def __init__(self, win, world):
        super().__init__(win)
        self.win = win
        self.world = world
        self.key = win.character_key
        self.info = win.info
        self.kind = self.info.get("kind", "pen")
        self.sleeping = False
        self.night_sleep = False  # sonno notturno (diverso dal pisolino)
        self.energy = random.randint(70, 100)
        self.happiness = random.randint(70, 100)
        self._last_action = None
        self._actions_done = 0
        self._anims = []
        self._turning = False
        self.fact_of_the_day = None  # cosa ha imparato oggi da duck.ai
        # il ritmo vitale: comportamento MAI prevedibile
        self.rhythm = BehaviorRhythm(self.kind, self.key)

        # timer azioni
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.decide)
        self._timer.start(random.randint(6000, 12000))

        # timer bisogni (ogni 60 s)
        self._needs = QTimer(self)
        self._needs.timeout.connect(self._tick_needs)
        self._needs.start(60000)

        self._wake_timer = QTimer(self)
        self._wake_timer.setSingleShot(True)
        self._wake_timer.timeout.connect(lambda: self.wake())

        # micro-movimenti spontanei (si sistema, guarda intorno…)
        self._twitch_t = QTimer(self)
        self._twitch_t.timeout.connect(self._micro_move)
        self._twitch_t.start(random.randint(15000, 32000))

    # ------------------------------------------------------------- bisogni

    def _micro_move(self):
        """Piccoli movimenti spontanei: sembra davvero vivo!"""
        pet = self.win.pet
        if not self.sleeping and not pet.busy and not self._turning:
            v = random.choice([-3.2, 3.2])
            pet.set_tilt(v)
            QTimer.singleShot(260, pet.release_swing)
        self._twitch_t.start(random.randint(15000, 38000))

    def _tick_needs(self):
        self.energy = max(0, self.energy - (2.2 if not self.sleeping else -6))
        self.happiness = max(0, self.happiness - 0.7)
        if self.sleeping and self.energy >= 100 and not self.night_sleep:
            self.wake()

    def on_user_interaction(self):
        """Carezza, gioco o chiacchierata: più allegria!"""
        self.happiness = min(100, self.happiness + 9)

    def is_night_now(self) -> bool:
        from datetime import datetime

        h = datetime.now().hour
        return h >= NIGHT_START or h < NIGHT_END

    # ------------------------------------------------------------ decisione

    def decide(self):
        if self.sleeping:
            if self.night_sleep:
                # di notte si sveglia solo se lo tocchi (o per caso)
                return
            if random.random() < 0.10:
                self.wake()
            return
        if self.win._drag_pos is not None or self._turning:
            return

        # Un gioco avviato dalla persona ha priorità: non sovrapporre una
        # passeggiata autonoma a quella verso palla o biscotto.
        if getattr(self, "_chase", None) is not None or getattr(self, "_feed", None) is not None:
            return

        # notte → si addormenta
        if self.is_night_now():
            self.sleep(night=True)
            return

        # pisolino se stanco
        if self.energy < 24 and random.random() < 0.6:
            self.sleep()
            return

        # SEGUI IL CURSORE (disattivabile dal menù): va verso di te, sulla barra
        if getattr(self.win, "follow_cursor", False) and random.random() < 0.5:
            cur = QCursor.pos()
            geo = self.win.screen().availableGeometry() if self.win.screen() else None
            if geo and geo.contains(cur):
                tx = cur.x() - self.win.width() // 2
                if abs(tx - self.win.x()) > 130:
                    tx = max(geo.left() + 4, min(tx, geo.right() - self.win.width() - 4))
                    self.walk_to(QPoint(tx, self.win.floor_y()))
                    self._timer.start(self.rhythm.next_pause_ms("walk"))
                    return

        # LE DOMANDE VIVONO NEL MENÙ ADDESTRAMENTO 🎓 — niente domande
        # a sorpresa con attese: il pet solo ricorda che ne ha una pronta;
        # l'utente risponde CLICCANDO nel menù, senza sleep.
        prof = self.win.world.profile
        if prof.question_due():
            prof.prepare_question("menu", gap_hint=45 * 60)
            self.win.say(
                "Ho una domanda pronta per te nel menù Addestramento! 🎓",
                mood=Mood.HAPPY,
                instant=True,
            )
            self._timer.start(self.rhythm.next_pause_ms("gesture"))
            return

        # SORPRESE: eventi rari e irripetibili (zoomie, verso, giravolta)
        sp = self.rhythm.surprise()
        if sp:
            self._last_action = sp
            self._actions_done += 1
            getattr(self, f"do_{sp}")()
            self._timer.start(self.rhythm.next_pause_ms("gesture"))
            return

        if self._actions_done >= 5 and random.random() < 0.22:
            self.sleep()
            return
        if self.happiness < 35 and random.random() < 0.35:
            self.do_attention()
            self._timer.start(self.rhythm.next_pause_ms("gesture"))
            return

        # l'algoritmo del ritmo decide: Markov + memoria + orologio biologico
        action = self.rhythm.pick_action(self._last_action, self.energy, self.happiness)
        # la PERSONALITÀ del profilo inclina le azioni: più giocherellone,
        # affettuoso e festoso — si rafforza nel tempo con le interazioni
        ax = self.win.world.profile.axes(self.win.character_key)
        roll = random.random()
        if roll < ax["playful"] * 0.26:
            action = random.choice(["play", "walk", "zoomies"])
        elif roll < ax["playful"] * 0.26 + ax["festive"] * 0.22:
            action = random.choice(["gesture", "sound"])
        elif roll < ax["playful"] * 0.26 + ax["festive"] * 0.22 + ax["affectionate"] * 0.22:
            action = random.choice(["attention", "pause"])
        self._last_action = action
        self._actions_done += 1
        self.energy = max(0, self.energy - 1.5)
        getattr(self, f"do_{action}")()
        self._timer.start(self.rhythm.next_pause_ms(action))

    # ------------------------------------------------- movimento fluido

    def _animate_pos(self, target: QPoint, duration=None, easing=None, done=None):
        target = QPoint(target)
        target.setY(min(target.y(), self.win.floor_y()))  # pavimento: la barra
        anim = QPropertyAnimation(self.win, b"pos", self)
        dist = abs(target.x() - self.win.x()) + abs(target.y() - self.win.y())
        anim.setDuration(duration or int(max(1400, dist * 3.0)))
        anim.setEasingCurve(easing or QEasingCurve.Type.InOutCubic)
        anim.setStartValue(self.win.pos())
        anim.setEndValue(target)
        if done:
            anim.finished.connect(done)
        self._anims.append(anim)
        anim.finished.connect(lambda: self._anims.remove(anim) if anim in self._anims else None)
        anim.start()
        return anim

    def _turn_toward(self, dx: int, then):
        """Si gira con una piccola pausa e una leggera inclinazione naturale."""
        self._turning = True
        self.win.pet.set_facing(dx)
        self.win.pet.set_tilt(4.5 if dx >= 0 else -4.5)  # si protende verso la meta
        QTimer.singleShot(
            190, lambda: (self.win.pet.release_swing(), setattr(self, "_turning", False), then())
        )

    def walk_to(self, target: QPoint, done=None, speed=3.0):
        dx = target.x() - self.win.x()

        def go():
            self.win.pet.set_walking(True)
            hop = None
            if self.kind == "pen" and not getattr(self.win.pet, "_walk_frames", []):
                # una penna "cammina" con piccoli saltetti sul puntale!
                hop = QTimer(self)
                hop.timeout.connect(self.win.pet.landing_bounce)
                hop.start(430)
            # la finestra è cresciuta (profilo): rientra nello schermo.
            # Usa gli stessi limiti di `prop_target_x()`: un pixel di
            # differenza bastava a rendere un biscotto "irraggiungibile".
            screen = self.win.screen().availableGeometry()
            t = QPoint(target)
            low, high = pet_travel_bounds(screen.left(), screen.right(), self.win.width())
            t.setX(max(low, min(t.x(), high)))
            t.setY(max(screen.top() + 4, min(t.y(), self.win.floor_y())))  # pavimento

            def finish():
                self.win.pet.set_walking(False)
                if hop is not None:
                    hop.stop()
                if cadence is not None:
                    cadence.stop()
                self.win.pet.set_walk_cadence(0.95)  # passo calmo da fermo
                self.win.save_position()
                if done:
                    done()

            dur = int(max(1500, abs(dx) * speed * 1.4))
            # passi che accelerano e rallentano con la velocità REALE
            pet = self.win.pet
            st = {"last": QPoint(self.win.pos())}

            def pulse():
                now = self.win.pos()
                v = (now - st["last"]).manhattanLength() / 0.033  # px/s
                st["last"] = QPoint(now)
                pet.set_walk_cadence((v / 150.0) if v > 2 else 0.75)
                if hop is not None:
                    # la penna saltella più in fretta quando va veloce
                    hop.start(max(220, min(650, int(650 - v * 0.55))))

            cadence = QTimer(self)
            cadence.timeout.connect(pulse)
            cadence.start(33)
            self._animate_pos(t, duration=dur, easing=QEasingCurve.Type.InOutSine, done=finish)

        self._turn_toward(dx, go)

    # ------------------------------------------------------------- azioni

    def do_walk(self):
        screen = self.win.screen().availableGeometry() if self.win.screen() else None
        if screen is None:
            return
        w, _h = self.win.width(), self.win.height()
        # la meta nasce dal ritmo: avanza lungo il pavimento, mai prevedibile
        tx, _ = self.rhythm.next_walk_target(
            self.win.x(),
            self.win.y(),
            (screen.left() + 6, screen.top() + 6, screen.right() - w - 6, self.win.floor_y()),
        )
        target = QPoint(tx, self.win.floor_y())  # vive sulla barra!
        if abs(tx - self.win.x()) + abs(target.y() - self.win.y()) < 80:
            return
        self.win.pet.set_mood(Mood.IDLE)

        def maybe_pause():
            # ogni tanto si ferma a guardare intorno
            if random.random() < 0.4:
                self.win.pet.set_mood(Mood.THINKING)
                QTimer.singleShot(
                    random.randint(700, 1500), lambda: self.win.pet.set_mood(Mood.IDLE)
                )

        self.walk_to(target, done=maybe_pause)

    # --------------------------------------------- oggetti: palla e biscotto

    def chase_prop(self, prop):
        self._chase = prop
        if getattr(self, "_prop_timer", None) is None:
            self._prop_timer = QTimer(self)
            self._prop_timer.timeout.connect(self._prop_step)
        self._prop_timer.start(420)

    def feed_prop(self, prop):
        self._feed = prop
        if getattr(self, "_prop_timer", None) is None:
            self._prop_timer = QTimer(self)
            self._prop_timer.timeout.connect(self._prop_step)
        self._prop_timer.start(420)

    def _prop_step(self):
        prop = getattr(self, "_chase", None) or getattr(self, "_feed", None)
        if prop is None or not prop.isVisible():
            self._chase = self._feed = None
            self._prop_timer.stop()
            return
        screen = self.win.screen().availableGeometry() if self.win.screen() else None
        if screen is None:
            self._chase = self._feed = None
            self._prop_timer.stop()
            return

        pet_center = self.win.x() + self.win.width() / 2
        prop_center = prop.x() + prop.width() / 2
        if abs(prop_center - pet_center) > 70:
            target_x = prop_target_x(prop.x(), self.win.width(), screen.left(), screen.right())
            # L'animazione già avviata non va ricreata a ogni tick: prima si
            # conclude il passo, poi si corregge la rotta.
            if self._turning or self.win.pet._walking:
                return
            if abs(target_x - self.win.x()) <= 4:
                # Oggetto irraggiungibile (per esempio una palla uscita dal
                # monitor): il pet non deve restare in camminata per sempre.
                self._chase = self._feed = None
                self._prop_timer.stop()
                self.win.pet.set_walking(False)
                return
            self.walk_to(QPoint(target_x, self.win.floor_y()))
            return

        # raggiunto!
        if getattr(self, "_feed", None) is prop:
            prop.eaten = True
            prop._t.stop()
            prop.hide()
            self.win.pet.set_mood(Mood.HAPPY)
            self.win.say(
                tips.random_groom() if self.kind == "cat" else "Gnam gnam! 🍪",
                mood=Mood.HAPPY,
                instant=True,
            )
            self.happiness = min(100, self.happiness + 14)
            self.energy = min(100, self.energy + 8)
            QTimer.singleShot(900, prop.close)
            QTimer.singleShot(1400, lambda: self.win.pet.set_mood(Mood.IDLE))
        else:
            prop.vx = random.choice([-1, 1]) * random.uniform(240, 460)
            prop.vy = -random.uniform(220, 420)
            self.win.pet.set_mood(Mood.HAPPY)
            self.win.say(
                tips.random_play_reply(self.win.character_key), mood=Mood.HAPPY, instant=True
            )
            QTimer.singleShot(1400, lambda: self.win.pet.set_mood(Mood.IDLE))
        self._chase = self._feed = None
        self._prop_timer.stop()

    def do_sound(self):
        self.win.say(tips.random_sound(self.kind), mood=Mood.TALKING, instant=True)

    # --------------------------------------------- azioni "vive" del ritmo

    def do_pause(self):
        """Si ferma un attimo a guardare intorno: i pensieri di un animale vero."""
        pet = self.win.pet
        pet.set_mood(Mood.THINKING)
        if random.random() < 0.45:
            pet.set_facing(-1 if pet._facing > 0 else 1)  # sbircia dietro
        if random.random() < 0.35:
            QTimer.singleShot(420, lambda: pet.set_tilt(random.choice([-2.6, 2.6])))
            QTimer.singleShot(950, pet.release_swing)
        # ogni tanto ripensa a ciò che ha imparato oggi (duck.ai)
        if self.fact_of_the_day and random.random() < 0.16:
            gist = self.fact_of_the_day.split(".")[0][:70]
            QTimer.singleShot(
                700,
                lambda: self.win.say(f"Mmh… pensa che {gist}…", mood=Mood.THINKING, instant=True),
            )
        QTimer.singleShot(random.randint(1100, 2300), lambda: pet.set_mood(Mood.IDLE))

    def do_zoomies(self):
        """LE ZOOMIE! Scatti improvvisi: nessuno se lo aspetta mai!"""
        self.win.pet.set_mood(Mood.HAPPY)
        self.win.say(
            random.choice(["Viaaa~ 🐾", "Ti prendo! 🐾", "Urrà! 🐾"]), mood=Mood.HAPPY, instant=True
        )

        def burst(i=0):
            if i >= 3:
                self.win.pet.set_mood(Mood.IDLE)
                return
            screen = self.win.screen().availableGeometry()
            t = QPoint(self.win.x() + random.randint(-200, 200), self.win.y())
            t.setX(max(screen.left() + 4, min(t.x(), screen.right() - self.win.width() - 4)))
            t.setY(min(t.y(), self.win.floor_y()))
            self.walk_to(t, speed=2.6, done=lambda: QTimer.singleShot(200, lambda: burst(i + 1)))

        burst()

    def do_howl(self):
        """Un verso improvviso al mondo: a volte gli animali cantano!"""
        pet = self.win.pet
        pet.set_sprite_override("rear")
        pet.set_mood(Mood.WAVE)
        line = {"cat": "MiaoOo~ 🌕", "dog": "Auuu~ 🌕", "pen": "Vibraaaz~ 🌕"}.get(
            self.kind, "Uuuu~ 🌕"
        )
        self.win.say(line, mood=Mood.WAVE, instant=True)
        QTimer.singleShot(1800, lambda: pet.set_sprite_override(None))

    def do_spin(self):
        """Una giravolta: la felicità esplode senza preavviso!"""
        pet = self.win.pet
        pet.set_mood(Mood.HAPPY)
        for i, v in enumerate([14, -14, 11, -11, 8, -8, 4, -4, 0]):
            QTimer.singleShot(i * 110, lambda vv=v: pet.set_tilt(vv))
        self.win.say(random.choice(["Che giravolta! ✨", "Uhù~ ✨"]), mood=Mood.HAPPY, instant=True)

    def do_jump(self):
        """Salto con fisica vera: accovacciata, spinta, volo, atterraggio.
        La barra inferiore è il pavimento: si parte da lì e lì si atterra."""
        pet = self.win.pet
        start = QPoint(self.win.pos())
        start.setY(min(start.y(), self.win.floor_y()))  # mai sotto la barra
        self.win.move(start)
        pet.set_sprite_override("rear")  # ritto su due zampe, come si deve!
        pet.set_mood(Mood.HAPPY)
        jx = random.randint(-16, 16)  # deriva orizzontale coerente
        pet.set_facing(1 if jx >= 0 else -1)  # guarda dove salta!
        top = start + QPoint(jx, -52)
        land = QPoint(start.x() + jx, start.y())  # atterra sulla barra!

        def crouch():
            pet.set_squash(0.17)  # si accovaccia per caricare…
            QTimer.singleShot(190, launch)

        def launch():
            pet.set_squash(-0.15)  # si stirava in avanti!
            up = QPropertyAnimation(self.win, b"pos", self)
            up.setDuration(300)
            up.setEasingCurve(QEasingCurve.Type.OutQuad)  # spinta rapida
            up.setStartValue(start)
            up.setEndValue(top)
            up.finished.connect(hang)
            self._anims.append(up)
            up.start()

        def hang():
            pet.set_squash(0.0)  # un attimo sospeso in alto
            QTimer.singleShot(140, fall)

        def fall():
            pet.set_squash(-0.10)  # si allunga cadendo
            down = QPropertyAnimation(self.win, b"pos", self)
            down.setDuration(240)
            down.setEasingCurve(QEasingCurve.Type.InQuad)  # caduta che accelera
            down.setStartValue(top)
            down.setEndValue(land)
            down.finished.connect(landed)
            self._anims.append(down)
            down.start()

        def landed():
            pet.set_squash(0.20)  # si schiaccia all'atterraggio…
            QTimer.singleShot(120, settle)

        def settle():
            pet.set_sprite_override(None)
            pet.landing_bounce()  # e rimbalza morbido

        crouch()

    def do_gesture(self):
        move = random.choice(["wave", "stretch", "dance"])
        pet = self.win.pet
        if move == "wave":
            pet.set_sprite_override("rear")  # ritto su due zampe per fare ciao
            pet.set_mood(Mood.WAVE)
            for i, v in enumerate([9, -9, 7, -7, 5, -5, 3, -3, 0]):
                QTimer.singleShot(i * 130, lambda vv=v: pet.set_tilt(vv))
            self.win.say(random.choice(["Ciao ciao! 👋", "Eccomi!", "Ehi, ci sono!"]), instant=True)
            QTimer.singleShot(1500, lambda: pet.set_sprite_override(None))
        elif move == "stretch":
            pet.set_mood(Mood.HAPPY)
            pet.landing_bounce()
            self.win.say(
                random.choice(["Mmh, mi stiracchio…", "Che bella sforbicata!"]), instant=True
            )
        else:
            pet.set_sprite_override("rear")  # balla ritto su due zampe
            pet.set_mood(Mood.HAPPY)
            for i, v in enumerate([11, -11, 9, -9, 7, -7, 4, -4, 0]):
                QTimer.singleShot(i * 120, lambda vv=v: pet.set_tilt(vv))
            self.win.say(
                random.choice(["Tralalà~ 🎵", "Balla con me!", "Che musica!"]), instant=True
            )
            QTimer.singleShot(1600, lambda: pet.set_sprite_override(None))

    def do_signature(self):
        """L'azione caratteristica: Nina si pulisce, Buddy gioca, Penny disegna."""
        sprite, line = {
            "cat": ("groom", tips.random_groom()),
            "dog": ("play", tips.random_ball()),
            "pen": ("doodle", tips.random_doodle()),
        }.get(self.kind, ("idle", "Che bello!"))
        pet = self.win.pet
        pet.set_sprite_override(sprite)
        self.win.say(line, mood=Mood.HAPPY, instant=True)
        QTimer.singleShot(random.randint(3200, 4200), lambda: pet.set_sprite_override(None))

    def do_play(self):
        others = [b for b in self.world.brains if b is not self and not b.sleeping]
        if not others:
            self.do_jump()
            return
        other = random.choice(others)
        gap = (self.win.width() // 2 + other.win.width() // 2 + 16) * (
            1 if other.win.x() >= self.win.x() else -1
        )
        target = other.win.pos() + QPoint(gap, 0)
        screen = self.win.screen().availableGeometry()
        target.setX(max(screen.left() + 4, min(target.x(), screen.right() - self.win.width() - 4)))
        target.setY(self.win.floor_y())  # si incontrano sulla barra!

        def arrived():
            self.win.pet.set_mood(Mood.HAPPY)
            self.win.say(
                tips.random_play(self.kind, other.info["name"]), mood=Mood.HAPPY, instant=True
            )
            other.on_user_interaction()
            QTimer.singleShot(
                1200,
                lambda: (
                    other.win.say(
                        tips.random_play_reply(other.info["name"]), mood=Mood.HAPPY, instant=True
                    ),
                    other.win.pet.landing_bounce(),
                ),
            )

        self.walk_to(target, done=arrived)

    def do_curiosity(self):
        """Nei tempi morti cerca una curiosità generica su duck.ai (privacy-safe)."""
        if not self.world.curiosity_enabled or getattr(self.world, "family_mode", False):
            self.do_sound()
            return
        self.win.pet.set_mood(Mood.THINKING)
        self.win.say(random.choice(THINKING), mood=Mood.THINKING, instant=True)

        def announce(text):
            if self.sleeping:
                return
            if text:
                self.fact_of_the_day = text  # l'ha imparata davvero!
                self.win.say(f"{random.choice(ANNOUNCE)} {text}", mood=Mood.HAPPY, instant=True)
                if random.random() < 0.28:
                    # l'apprendimento la rende felice: reazione spontanea
                    QTimer.singleShot(2600, self.do_spin)
            else:
                self.win.say(
                    "Mmh, non ho trovato nulla… ma ci riprovo!", mood=Mood.IDLE, instant=True
                )
            QTimer.singleShot(3000, lambda: self.win.pet.set_mood(Mood.IDLE))

        self.world.curiosity.fetch(announce)

    def do_attention(self):
        pet = self.win.pet
        pet.set_sprite_override("rear")  # si alza su due zampe per farsi notare
        pet.set_mood(Mood.SAD)
        self.win.say(random.choice(tips.ATTENTION_LINES), mood=Mood.SAD, instant=True)
        QTimer.singleShot(2600, lambda: pet.set_sprite_override(None))
        QTimer.singleShot(2600, lambda: pet.set_mood(Mood.IDLE))

    # ------------------------------------------------------- sonno/risveglio

    def sleep(self, night: bool = False):
        self.sleeping = True
        self.night_sleep = night
        # si rannicchia comodo prima di addormentarsi…
        self.win.pet.set_squash(0.14)
        QTimer.singleShot(320, lambda: self.win.pet.set_squash(0.0))
        self.win.pet.set_mood(Mood.SLEEP)
        self.win.say(
            tips.random_night() if night else tips.random_sleep(), mood=Mood.SLEEP, instant=True
        )
        if night:
            self._wake_timer.start(random.randint(600000, 2700000))
        else:
            self._wake_timer.start(random.randint(30000, 80000))
        self._timer.start(random.randint(10000, 20000))

    def wake(self, gentle: bool = False):
        if not self.sleeping:
            return
        was_night = self.night_sleep
        self.sleeping = False
        self.night_sleep = False
        self._wake_timer.stop()
        self._actions_done = 0
        self.energy = max(self.energy, 45)
        # si stiracchia al risveglio!
        self.win.pet.set_squash(-0.13)
        QTimer.singleShot(340, lambda: self.win.pet.set_squash(0.0))
        self.win.pet.set_mood(Mood.HAPPY)
        if gentle:
            msg = "Oh… ciao!"
        elif was_night:
            msg = "Oh! È notte… ma ti tengo compagnia! 🌙"
        else:
            msg = tips.random_wake()
        self.win.say(msg, mood=Mood.HAPPY, instant=True)
        QTimer.singleShot(2400, lambda: self.win.pet.set_mood(Mood.IDLE))
        self._timer.start(random.randint(7000, 14000))
