"""
base — framework dei pet: umori, animazioni, fisica di trascinamento,
sguardo e parti del viso condivise (realistiche).
"""

from __future__ import annotations

import math
import random
import time
from enum import Enum

from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget


class Mood(Enum):
    IDLE = "idle"
    HAPPY = "happy"
    THINKING = "thinking"
    TALKING = "talking"
    SAD = "sad"
    WAVE = "wave"
    DIZZY = "dizzy"
    SLEEP = "sleep"


# --------------------------------------------------------------------- occhi


def draw_eye(
    p: QPainter, cx, cy, rx, ry, pupil_r, gaze_scale=1.0, iris: str = "#e8c34a", dizzy: bool = False
):
    """Occhio realistico: sclera, iride a gradiente radiale, pupilla,
    luci speculari, rima inferiore e ombra della palpebra."""
    # sclera
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#f7f4ee"))
    p.drawEllipse(int(cx - rx), int(cy - ry), int(rx * 2), int(ry * 2))

    # iride a gradiente radiale (più scura sul bordo)
    g = QRadialGradient(cx, cy + ry * 0.12, rx * 1.25)
    base = QColor(iris)
    g.setColorAt(0.0, base.lighter(128))
    g.setColorAt(0.55, base)
    g.setColorAt(1.0, base.darker(165))
    p.setBrush(QBrush(g))
    p.drawEllipse(int(cx - rx * 0.94), int(cy - ry * 0.94), int(rx * 1.88), int(ry * 1.88))

    # pupilla (dilatata se spaventato/girato)
    pr = pupil_r * (1.5 if dizzy else 1.0)
    p.setBrush(QColor("#12100c"))
    p.drawEllipse(int(cx - pr), int(cy - pr * 1.12), int(pr * 2), int(pr * 2.24))

    # luci speculari
    p.setBrush(QColor(255, 255, 255, 235))
    p.drawEllipse(int(cx - rx * 0.42), int(cy - ry * 0.5), int(rx * 0.38), int(ry * 0.42))
    p.setBrush(QColor(255, 255, 255, 120))
    p.drawEllipse(int(cx + rx * 0.28), int(cy + ry * 0.22), int(rx * 0.2), int(ry * 0.22))

    # rima luce inferiore (riflesso caldo sotto l'iride)
    p.setBrush(QColor(255, 255, 255, 60))
    p.drawEllipse(int(cx - rx * 0.55), int(cy + ry * 0.38), int(rx * 1.1), int(ry * 0.3))

    # contorno palpebra
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QColor("#221c14"))
    p.drawEllipse(int(cx - rx), int(cy - ry), int(rx * 2), int(ry * 2))

    # ombra palpebra superiore
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(20, 14, 8, 70))
    lid = QPainterPath()
    lid.moveTo(cx - rx, cy - ry * 0.1)
    lid.quadTo(cx, cy - ry * 1.42, cx + rx, cy - ry * 0.1)
    lid.quadTo(cx, cy - ry * 0.62, cx - rx, cy - ry * 0.1)
    p.drawPath(lid)

    if dizzy:
        # occhi a spirale
        p.setPen(QColor(255, 255, 255, 170))
        for i in range(14):
            a = i * 0.9
            r = 2 + i * (rx * 0.052)
            x = cx + math.cos(a) * r
            y = cy + math.sin(a) * r * 1.12
            p.drawEllipse(int(x - 1.4), int(y - 1.4), 3, 3)


def brow_arc(p: QPainter, cx, cy, rot, arch, length, color, width=4):
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QColor(color))
    p.setPen(p.pen())
    pen = p.pen()
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    a = math.radians(rot)
    dx, dy = math.cos(a) * length / 2, math.sin(a) * length / 2
    mx = cx - math.sin(a) * arch
    my = cy + math.cos(a) * arch
    path = QPainterPath()
    path.moveTo(cx - dx, cy - dy)
    path.quadTo(mx, my, cx + dx, cy + dy)
    p.drawPath(path)


def brow_params(mood: Mood):
    if mood == Mood.HAPPY:
        return (68, -12, 13, 112, 12, 13)
    if mood == Mood.THINKING:
        return (62, -16, 16, 122, 8, 4)
    if mood == Mood.TALKING:
        return (65, -8, 11, 115, 8, 11)
    if mood == Mood.SAD:
        return (114, 4, 8, 66, -4, 8)
    if mood == Mood.WAVE:
        return (66, -10, 13, 114, 10, 13)
    if mood == Mood.DIZZY:
        return (70, -18, 18, 110, 18, 18)
    return (72, -4, 10, 108, 4, 10)


def draw_ground_shadow(p: QPainter, cx, cy, rx, ry=12):
    g = QRadialGradient(cx, cy, rx)
    g.setColorAt(0.0, QColor(0, 0, 0, 90))
    g.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(g))
    p.drawEllipse(int(cx - rx), int(cy - ry), int(rx * 2), int(ry * 2))


def fur_tufts(p: QPainter, points, color, size=7.0, angle_base=0.0):
    """Ciuffi di pelo triangolari lungo un profilo (lista di x, y, angolo)."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    for pt in points:
        x, y = pt[0], pt[1]
        ang = math.radians(pt[2] if len(pt) > 2 else angle_base)
        w = pt[3] if len(pt) > 3 else size
        tipx = x + math.cos(ang) * w
        tipy = y + math.sin(ang) * w
        perp = ang + math.pi / 2
        path = QPainterPath()
        path.moveTo(x + math.cos(perp) * w * 0.55, y + math.sin(perp) * w * 0.55)
        path.lineTo(tipx, tipy)
        path.lineTo(x - math.cos(perp) * w * 0.55, y - math.sin(perp) * w * 0.55)
        path.closeSubpath()
        p.drawPath(path)


class PetWidget(QWidget):
    """Base dei personaggi: animazioni, umori e fisica di gioco."""

    def __init__(self, pet_width: int = 220, pet_height: int = 250, parent=None):
        super().__init__(parent)
        self.setFixedSize(pet_width, pet_height)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._mood = Mood.IDLE
        self._t = 0.0
        self._bob = 0.0
        self._sway = 0.0
        self._pop = 0.0
        self._blink = 0.0
        self._gaze = (0.0, 0.0)
        self._gaze_target = (0.0, 0.0)
        self._blink_timer = random.randint(240, 460)
        self._tilt = 0.0
        self._squash = 0.0
        self._pupil_jitter = 0.0
        self._facing = 1  # 1 = destra, -1 = sinistra
        self._walking = False  # camminata: ciclo di zampe
        self._override = None  # sprite forzata (es. "dangle" per la collottola)
        self._walk_phase = 0.0  # fase continua del ciclo di camminata
        self._walk_cadence = 1.6  # "battiti" del passo al secondo
        self._cat = None  # stato visivo corrente (per il crossfade)
        self._fade_prev = None  # sprite precedente in dissolvenza
        self._fade = 1.0  # 0→1 = quanto è già entrato il nuovo stato

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick)
        self._anim_last = time.monotonic()
        self._anim_timer.start(33)

        self._tilt_anim = QPropertyAnimation(self, b"tilt", self)
        self._squash_anim = QPropertyAnimation(self, b"squash", self)

    # -------- proprietà animate (fisica) --------
    def get_tilt(self) -> float:
        return self._tilt

    def set_tilt(self, v: float):
        self._tilt = max(-34.0, min(34.0, v))
        self.update()

    tilt = Property(float, get_tilt, set_tilt)

    def get_squash(self) -> float:
        return self._squash

    def set_squash(self, v: float):
        self._squash = max(-0.32, min(0.32, v))
        self.update()

    squash = Property(float, get_squash, set_squash)

    def set_drag_tilt(self, v: float):
        """Inclinazione mentre si trascina (pendolo)."""
        self._tilt_anim.stop()
        self._tilt = max(-30.0, min(30.0, v))
        self.update()

    def release_swing(self):
        """Ritorno elastico allo stato fermo."""
        self._tilt_anim.stop()
        self._tilt_anim.setDuration(1100)
        self._tilt_anim.setEasingCurve(QEasingCurve.Type.OutElastic)
        self._tilt_anim.setStartValue(self._tilt)
        self._tilt_anim.setEndValue(0.0)
        self._tilt_anim.start()

    def landing_bounce(self):
        """Rimbalzo quando lo si "lancia"."""
        self._squash_anim.stop()
        self._squash_anim.setDuration(640)
        self._squash_anim.setEasingCurve(QEasingCurve.Type.OutBounce)
        self._squash_anim.setStartValue(0.22)
        self._squash_anim.setEndValue(0.0)
        self._squash_anim.start()

    def shake_wobble(self):
        """Dondolio da testa girata (agitarlo)."""
        seq = [18, -16, 12, -9, 6, -3, 0]
        for i, v in enumerate(seq):
            QTimer.singleShot(i * 95, lambda vv=v: self.set_tilt(vv))
        self._pupil_jitter = 1.0

    # -------- umore / congelamento / sguardo --------
    def set_mood(self, mood: Mood, pop: bool = True):
        self._mood = mood
        if pop:
            self._pop = 1.0
        self.update()
        self._display_changed()

    @property
    def mood(self) -> Mood:
        return self._mood

    def freeze(self):
        self._anim_timer.stop()

    def _desired_animation_interval(self) -> int:
        """Mantiene fluido il gioco e risparmia CPU quando l'amico riposa."""
        if self._walking or self._mood in (Mood.HAPPY, Mood.TALKING, Mood.WAVE, Mood.DIZZY):
            return 33
        if self._blink > 0 or self._pop > 0.02 or self._pupil_jitter > 0.02:
            return 33
        return 250 if self._mood == Mood.SLEEP else 100

    def set_animation_active(self, active: bool):
        if active:
            self._anim_last = time.monotonic()
            if not self._anim_timer.isActive():
                self._anim_timer.start(self._desired_animation_interval())
            self.update()
        else:
            self._anim_timer.stop()

    def _tick(self):
        now = time.monotonic()
        elapsed = min(0.15, max(0.001, now - self._anim_last))
        self._anim_last = now
        # Le formule storiche erano calibrate su frame da 33 ms. Mantenere
        # lo stesso movimento a 15 fps evita scatti o animazioni accelerate.
        scale = elapsed / 0.033
        self._t += 0.045 * scale
        self._bob = math.sin(self._t * 2.0) * 2.5
        self._sway = math.sin(self._t * 1.35 + 0.6) * 1.3
        self._pop *= math.pow(0.86, scale)
        self._pupil_jitter *= math.pow(0.90, scale)
        self._blink_timer -= scale
        if self._blink_timer <= 0:
            self._blink = 1.0
            self._blink_timer = random.randint(210, 470)
        if self._blink > 0:
            self._blink = max(0.0, self._blink - 0.14 * scale)
        gx, gy = self._gaze
        tx, ty = self._gaze_target
        smoothing = 1.0 - math.pow(1.0 - 0.16, scale)
        self._gaze = (gx + (tx - gx) * smoothing, gy + (ty - gy) * smoothing)
        if self._mood == Mood.DIZZY:
            self._pupil_jitter = max(self._pupil_jitter, 0.6)
        interval = self._desired_animation_interval()
        if self._anim_timer.interval() != interval:
            self._anim_timer.setInterval(interval)
        self.update()

    def enterEvent(self, e):
        self._gaze_target = (0.42, -0.2)
        hover = getattr(self.window(), "on_pet_hover", None)
        if hover is not None:
            hover()

    def leaveEvent(self, e):
        self._gaze_target = (0.0, 0.0)

    def mousePressEvent(self, e):
        self._gaze_target = (0.6, 0.3)
        # Il personaggio occupa tutta la finestra: senza inoltro esplicito
        # la pressione resterebbe qui e il trascinamento non inizierebbe mai.
        self._forward_mouse("mousePressEvent", e)

    def mouseMoveEvent(self, e):
        self._forward_mouse("mouseMoveEvent", e)

    def mouseReleaseEvent(self, e):
        self._forward_mouse("mouseReleaseEvent", e)

    def mouseDoubleClickEvent(self, e):
        self._forward_mouse("mouseDoubleClickEvent", e)

    def contextMenuEvent(self, e):
        win = self.window()
        if win is not self and hasattr(win, "_context_menu"):
            win._context_menu(e.globalPos())
            e.accept()

    def _forward_mouse(self, name, event):
        """Porta il gesto alla finestra, mantenendo coordinate coerenti."""
        win = self.window()
        handler = getattr(win, name, None)
        if win is self or not callable(handler):
            return False
        if name == "mousePressEvent" and hasattr(win, "setFocus"):
            win.setFocus(Qt.FocusReason.MouseFocusReason)
        handler(event)
        event.accept()
        return True

    # -------- pittura --------
    def body_transform(self, p: QPainter):
        w, h = self.width(), self.height()
        bob = self._bob * (1.6 if self._mood in (Mood.HAPPY, Mood.WAVE) else 1.0)
        lean = 0.0
        if self._walking:
            bob += self._step_bob  # rimbalzo del passo, morbido e sincronizzato
            lean = 2.2 * self._facing  # si protende in avanti mentre cammina
        sway = self._sway * (2.2 if self._mood == Mood.THINKING else 1.0)
        pop = 1.0 + self._pop * 0.06

        p.translate(w / 2, h - 8)
        p.rotate(self._tilt * 0.35 + sway * 0.4 + lean)
        p.scale(pop, pop * (1.0 - self._squash))
        p.scale(1.0 + self._squash * 0.6, 1.0 - self._squash * 0.5)
        # respiro: petto che si alza e abbassa (più profondo mentre dorme)
        if self._walking:
            br = 0.0
        else:
            amp = 0.020 if self._mood == Mood.SLEEP else 0.011
            freq = 0.9 if self._mood == Mood.SLEEP else 1.5
            br = math.sin(self._t * freq) * amp
        p.scale(1.0 - br * 0.35, 1.0 + br)
        p.translate(-w / 2, -h + 8 + bob)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # ombra a dimensione FISSA: non deve cambiare con la posa
        shadow_w = getattr(self, "_shadow_w", None) or self.width() * 0.36
        draw_ground_shadow(p, self.width() / 2, self.height() - 10, shadow_w)
        p.save()
        view = getattr(self.window(), "rig3d", None)
        if view is not None:
            # Modello volumetrico: la posa la calcola lo scheletro 3D,
            # non una trasformazione della sprite (niente effetto carta).
            try:
                state = self.window().rig3d_state()
            except Exception:
                state = {}
            view.paint(p, self.width(), self.height(), state)
        else:
            self.body_transform(p)
            self.paint_pet(p, self.width(), self.height())
        p.restore()
        win = self.window()
        if win is not None and win.hasFocus():
            from PySide6.QtCore import QRectF

            p.setPen(QPen(QColor("#91b5ff"), 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(2, 2, self.width() - 4, self.height() - 4), 13, 13)

    def paint_pet(self, p: QPainter, w, h):
        raise NotImplementedError


class ImagePet(PetWidget):
    """Personaggio realistico: sprite PNG ad alta qualità (pelo vero,
    occhi lucidi) con animazioni, umori e fisica di gioco."""

    asset_key: str = ""
    MOOD_IMAGE = {
        Mood.IDLE: "idle",
        Mood.HAPPY: "happy",
        Mood.TALKING: "happy",
        Mood.WAVE: "happy",
        Mood.THINKING: "thinking",
        Mood.DIZZY: "thinking",
        Mood.SAD: "sad",
        Mood.SLEEP: "sleep",
    }
    # Scala fisica: ORA COTTA NEGLI ASSET (research/fix_scale.py) —
    # ogni pixel ha lo stesso significato mondiale, nessun fattore runtime.
    SPRITE_SCALE: dict = {}

    def _bridge_rig(self, state: str):
        """Lo stato va comunicato anche allo scheletro 2D (se presente)."""
        rig = getattr(self.window(), "rig", None)
        if rig is not None:
            rig.set_state(state)

    def set_sprite_override(self, name):
        """Forza una sprite (es. 'dangle' per la collottola, 'rear' per saltare)."""
        self._override = name
        self._bridge_rig(name or "stand")
        self.update()
        self._display_changed()

    def set_facing(self, direction: int):
        self._facing = 1 if direction >= 0 else -1
        self.update()

    def set_walking(self, flag: bool):
        self._walking = flag
        if flag:
            self._walk_phase = 0.0
        self._bridge_rig("walk" if flag else "stand")
        self.update()
        self._display_changed()

    def set_walk_cadence(self, beats_per_sec: float):
        """Sincronizza il passo con la velocità reale di movimento."""
        self._walk_cadence = max(0.7, min(3.4, beats_per_sec))

    # ---------- transizioni morbide tra stati ----------
    def _category(self):
        """Cosa sta mostrando adesso: override > camminata > umore."""
        if self._override:
            return ("o", self._override)
        if self._walking and self._walk_frames:
            return ("w", None)
        return ("m", self.MOOD_IMAGE.get(self._mood, "idle"))

    def _cat_pix(self, cat):
        """Ritorna (pixmap, nome) dello stato — il nome serve per la scala."""
        if cat is None:
            return None
        if cat[0] == "w":
            return (self._walk_frames[0], "walk1") if self._walk_frames else None
        return (self._load(cat[1]), cat[1])

    @property
    def busy(self) -> bool:
        """Vero quando è impegnato in un'animazione importante."""
        return bool(self._override or self._walking)

    def _display_changed(self):
        """Aggiorna lo stato visivo: se cambia, parte una dissolvenza morbida."""
        cat = self._category()
        if cat != self._cat:
            self._fade_prev = self._cat_pix(self._cat)
            self._fade = 0.0
            self._cat = cat
        fn = getattr(self, "on_display_change", None)
        if fn:
            fn()
        if self._mood == Mood.SLEEP:
            self._bridge_rig("sleep")
        elif self._mood == Mood.IDLE and not self._walking and not self._override:
            self._bridge_rig("stand")

    def __init__(self, parent=None):
        import os

        self._dir = os.path.join(os.path.dirname(__file__), "assets")
        self._pix = {}
        self._resolved = {}  # sprite mancanti → nome reale usato (per la scala)
        self._scaled_cache = {}  # cache dei ridimensionamenti: pittura fluida!
        idle = self._load("idle")
        h = 290
        w = max(60, int(idle.width() * h / idle.height()))
        self._shadow_w = w * 0.36  # ombra fissa: mai "cresce" con le pose
        # ciclo di camminata: zampe che si muovono davvero!
        self._walk_frames = []
        for i in (1, 2, 3):
            path = f"{self._dir}/{self.asset_key}_walk{i}.png"
            if os.path.exists(path):
                self._walk_frames.append(QPixmap(path))
        self._step_bob = 0.0
        super().__init__(w, h, parent)

    WALK_CYCLE = [0, 1, 2, 1]  # passo: zampe sinistra → passaggio → destra → passaggio

    def display_size(self):
        """Finestra della posa corrente. La scala è fissa e cotta negli asset:
        il personaggio resta SEMPRE della stessa taglia fisica."""
        if self._override:
            name = self._override
        elif self._walking and self._walk_frames:
            name = "walk1"
        else:
            name = self.MOOD_IMAGE.get(self._mood, "idle")
        pix = self._load(name)
        h = max(40, int(round(pix.height() * self.SCALE)))
        w = max(60, int(round(pix.width() * self.SCALE)))
        return w, h

    def _tick(self):
        super()._tick()
        # avanza la dissolvenza tra stati (≈170 ms)
        if self._fade < 1.0:
            self._fade = min(1.0, self._fade + 0.058)
        if self._walking and self._walk_frames:
            # fase continua: le pose si sfumano l'una nell'altra
            self._walk_phase = (self._walk_phase + self._walk_cadence * 0.033) % 4.0
            # dondolio morbido: più va veloce, più il passo è vivace
            amp = 1.5 + min(self._walk_cadence, 3.0) * 0.5
            self._step_bob = math.sin(self._walk_phase / 4.0 * 2 * math.pi) * amp
        else:
            self._step_bob *= 0.82

    def _load(self, name: str) -> QPixmap:
        if name not in self._pix:
            path = f"{self._dir}/{self.asset_key}_{name}.png"
            pix = QPixmap(path)
            if pix.isNull():  # variante mancante → ripiega sull'asset base
                pix = QPixmap(f"{self._dir}/{self.asset_key}_idle.png")
                self._resolved[name] = "idle"
            self._pix[name] = pix
        return self._pix[name]

    # Scala MONDIALE fissa: ogni pixel della sprite vale sempre lo stesso.
    # La scala fisica fra pose diverse è COTTA negli asset (fix_scale.py):
    # il personaggio NON può aumentare né diminuire, mai.
    SCALE = 290.0 / 340.0

    def _draw_sprite(
        self, p: QPainter, w: int, h: int, pix: QPixmap, alpha: float = 1.0, name: str = "idle"
    ):
        th = max(1, int(round(pix.height() * self.SCALE)))
        tw = max(1, int(round(pix.width() * self.SCALE)))
        key = (name, tw, th, self._facing)
        target = self._scaled_cache.get(key)
        if target is None:
            target = pix.scaled(
                tw,
                th,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            if len(self._scaled_cache) > 32:
                self._scaled_cache.clear()
            self._scaled_cache[key] = target
        x = (w - target.width()) // 2
        y = h - target.height()
        if alpha < 0.999:
            p.setOpacity(alpha)
        if self._facing < 0:
            p.save()
            p.translate(w, 0)
            p.scale(-1, 1)
            p.drawPixmap(w - x - target.width(), y, target)
            p.restore()
        else:
            p.drawPixmap(x, y, target)
        if alpha < 0.999:
            p.setOpacity(1.0)

    def paint_pet(self, p: QPainter, w, h):
        rig = getattr(self.window(), "rig", None)
        if rig is not None:
            # le ESPRESSIONI restano le sprite frontali; movimenti e pose sono
            # pilotati dallo scheletro 2D (parti raster composte dal rig)
            expr = self._mood in (Mood.HAPPY, Mood.THINKING, Mood.SAD, Mood.DIZZY, Mood.TALKING)
            if not expr:
                rig.paint(p, w, h, self._facing)
                return
        fade = self._fade if self._fade_prev is not None else 1.0
        if self._fade_prev is not None and fade < 0.999:
            # dissolvenza dallo stato precedente: mai un cambiamento scattoso
            pix, pname = self._fade_prev
            self._draw_sprite(p, w, h, pix, alpha=1.0 - fade, name=pname)
        if self._walking and self._walk_frames and not self._override:
            # morphing continuo tra le pose di passo (effetto blur naturale)
            beats = self.WALK_CYCLE
            i0 = int(self._walk_phase) % 4
            i1 = (i0 + 1) % 4
            frac = self._walk_phase - int(self._walk_phase)
            self._draw_sprite(p, w, h, self._walk_frames[beats[i0]], alpha=fade, name="walk1")
            if frac > 0.03:
                self._draw_sprite(
                    p, w, h, self._walk_frames[beats[i1]], alpha=fade * frac, name="walk1"
                )
            return
        name = self._override or self.MOOD_IMAGE.get(self._mood, "idle")
        if not self._override and self._mood != Mood.SLEEP and self._blink > 0.45:
            import os

            if os.path.exists(f"{self._dir}/{self.asset_key}_blink.png"):
                name = "blink"
        self._draw_sprite(p, w, h, self._load(name), alpha=fade, name=name)
