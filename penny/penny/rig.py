"""penny/rig.py — Scheletro 2D invisibile con IK che pilota gli sprite RASTER.

Il rig NON è uno stile grafico: composita le parti raster esistenti
(rig_<char>_*.png, tagliate dalle sprite originali) con trasformazioni di
traslazione/rotazione — nessun vettoriale, nessun ridisegno.

Cinema: zampe a 2 ossa con IK analitica, galggi passo/trotto/galoppo con
piedi PIANTATI nel mondo (zero scivolamento), coda e orecchie a molla,
testa che segue il cursore, pose: in piedi, seduto, sdraiato, dormire,
collottola (penzolone), inchino di gioco, lavaggio muso, salto, ritto.
"""

from __future__ import annotations

import json
import math
import os
import random

from PySide6.QtCore import QPointF
from PySide6.QtGui import QPainter, QPixmap, QTransform

ASSETS = os.path.join(os.path.dirname(__file__), "characters", "assets")

# ─────────────────────────────────────────────────────── matematica base


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def _lerp(a, b, t):
    return a + (b - a) * t


def _two_bone_ik(ax, ay, tx, ty, l1, l2, bend: float):
    """IK analitica a 2 ossi: ritorna il ginocchio. bend>0 piega da un lato."""
    dx, dy = tx - ax, ty - ay
    d = math.hypot(dx, dy)
    d = _clamp(d, abs(l1 - l2) + 1e-3, l1 + l2 - 1e-3)
    a = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, l1 * l1 - a * a))
    ux, uy = dx / math.hypot(dx, dy), dy / math.hypot(dx, dy)
    mx, my = ax + ux * a, ay + uy * a
    # perpendicolare
    px, py = -uy * bend, ux * bend
    return mx + px * h, my + py * h


class Spring:
    """Molla angolare con smorzamento — per coda e orecchie."""

    def __init__(self, theta=0.0, k=140.0, c=14.0):
        self.theta = theta
        self.omega = 0.0
        self.k = k
        self.c = c
        self.target = theta

    def step(self, dt: float, target: float, k=None, c=None, torque=0.0):
        k = self.k if k is None else k
        c = self.c if c is None else c
        acc = -k * (self.theta - target) - c * self.omega + torque
        self.omega += acc * dt
        self.theta += self.omega * dt
        return self.theta


# ───────────────────────────────────────────────────────────── galggi

GAITS = {
    # nome: (duty, [offset dei 4 piedi: ant-sup vicino, ant-lontano, post-sup vicino, post-lontano], altezza salto)
    "walk": (0.68, [0.0, 0.5, 0.25, 0.75], 0.16),
    "trot": (0.48, [0.0, 0.5, 0.5, 0.0], 0.22),
    "gallop": (0.34, [0.55, 0.65, 0.0, 0.14], 0.30),
}
GAIT_SPEEDS = [(0.0, "walk"), (240.0, "trot"), (520.0, "gallop")]


def gait_for_speed(v: float) -> str:
    name = "walk"
    for thresh, g in GAIT_SPEEDS:
        if v >= thresh:
            name = g
    return name


class Foot:
    """Un piede: piantato nel MONDO durante la stance → mai scivolamento."""

    def __init__(self, phase_off: float):
        self.phase_off = phase_off
        self.mode = "stance"
        self.world_x = None  # x piantata durante la stance
        self.swing_from = 0.0
        self.swing_to = 0.0
        self.lift = 0.0  # altezza corrente sopra il pavimento

    def plan(
        self,
        phase: float,
        root_world_x: float,
        stride: float,
        duty: float,
        lift_h: float,
        dt: float,
        speed: float,
    ):
        p = (phase + self.phase_off) % 1.0
        if p < duty:
            # STANCE: il piede resta fisso nel mondo; si muove solo il corpo
            if self.mode != "stance" or self.world_x is None:
                self.mode = "stance"
                self.world_x = self.swing_to if self.swing_to else root_world_x
            self.lift = 0.0
        else:
            # SWING: arco dal liftoff al landing (nel mondo: avanza di una passata)
            if self.mode != "swing":
                self.mode = "swing"
                self.swing_from = self.world_x if self.world_x is not None else root_world_x
                self.world_x = self.swing_from
                self.swing_to = self.swing_from + stride
            sp = (p - duty) / (1.0 - duty)
            smooth = sp * sp * (3 - 2 * sp)  # smoothstep
            self.world_x = _lerp(self.swing_from, self.swing_to, smooth)
            self.lift = math.sin(math.pi * sp) * lift_h
        return self.world_x, self.lift


# ─────────────────────────────────────────────────────── pose (mixabili)


class Pose:
    """Parametri della posa: si interpolano per transizioni morbide."""

    KEYS = (
        "hip_h",
        "body_pitch",
        "head_pitch",
        "head_out",
        "leg_front",
        "leg_hind",
        "tail_rest",
        "ear_rest",
        "leg_lift",
        "paw_front",
        "paw_hind",
    )

    def __init__(self, **kw):
        for k in self.KEYS:
            setattr(self, k, kw.get(k, 0.0))

    def mix(self, other: "Pose", t: float) -> "Pose":
        return Pose(**{k: _lerp(getattr(self, k), getattr(other, k), t) for k in self.KEYS})


# valori nominali (in unità "lunghezza zampa piena" = 1.0 per la verticale)
POSE_STAND = Pose(
    hip_h=0.95,
    body_pitch=0.0,
    head_pitch=-0.12,
    head_out=1.0,
    leg_front=1.0,
    leg_hind=1.0,
    tail_rest=2.85,
    ear_rest=0.0,
    leg_lift=0.0,
    paw_front=0.0,
    paw_hind=0.0,
)
POSE_SIT = Pose(
    hip_h=0.34,
    body_pitch=0.62,
    head_pitch=-0.55,
    head_out=0.9,
    leg_front=1.02,
    leg_hind=0.55,
    tail_rest=2.60,
    ear_rest=0.0,
    paw_front=0.0,
    paw_hind=0.62,
)
POSE_LIE = Pose(
    hip_h=0.20,
    body_pitch=0.06,
    head_pitch=-0.30,
    head_out=0.85,
    leg_front=0.55,
    leg_hind=0.50,
    tail_rest=2.95,
    ear_rest=0.05,
    paw_front=0.55,
    paw_hind=0.60,
)
POSE_SLEEP = Pose(
    hip_h=0.17,
    body_pitch=0.10,
    head_pitch=0.55,
    head_out=0.55,
    leg_front=0.48,
    leg_hind=0.45,
    tail_rest=3.55,
    ear_rest=0.45,
    paw_front=0.62,
    paw_hind=0.66,
)
POSE_DANGLE = Pose(
    hip_h=0.55,
    body_pitch=1.50,
    head_pitch=0.35,
    head_out=0.5,
    leg_front=0.42,
    leg_hind=0.42,
    tail_rest=3.70,
    ear_rest=0.5,
    leg_lift=0.0,
    paw_front=0.0,
    paw_hind=0.0,
)
POSE_PLAYBOW = Pose(
    hip_h=0.78,
    body_pitch=-0.16,
    head_pitch=0.18,
    head_out=1.05,
    leg_front=0.62,
    leg_hind=1.0,
    tail_rest=2.45,
    ear_rest=0.0,
    paw_front=0.55,
    paw_hind=0.0,
)
POSE_REAR = Pose(
    hip_h=0.72,
    body_pitch=-1.32,
    head_pitch=-0.15,
    head_out=1.0,
    leg_front=0.42,
    leg_hind=1.02,
    tail_rest=3.10,
    ear_rest=0.0,
    paw_front=0.55,
    paw_hind=0.0,
)
POSE_WASH = Pose(
    hip_h=0.34,
    body_pitch=0.58,
    head_pitch=-0.35,
    head_out=0.85,
    leg_front=0.85,
    leg_hind=0.55,
    tail_rest=2.65,
    ear_rest=0.1,
    paw_front=0.35,
    paw_hind=0.62,
)


# ─────────────────────────────────────────────────────── parti raster


class RigParts:
    """Carica e ridimensiona le parti raster (una sola volta!)."""

    def __init__(self, char: str, scale: float):
        self.char = char
        self.scale = scale
        self.pix = {}
        meta_path = os.path.join(ASSETS, "rig_parts_meta.json")
        self.meta = {}
        if os.path.exists(meta_path):
            with open(meta_path) as f:
                self.meta = json.load(f).get(char, {})
        for name in (
            "body",
            "head",
            "ear",
            "tail_base",
            "tail_tip",
            "leg_fu",
            "leg_fl",
            "leg_hu",
            "leg_hl",
            "pupil",
        ):
            path = os.path.join(ASSETS, f"rig_{char}_{name}.png")
            pix = QPixmap(path) if os.path.exists(path) else QPixmap()
            if pix.isNull():
                raise FileNotFoundError(f"parte raster mancante: {path}")
            self.pix[name] = pix
        # le zampe raster sono pezzi INTERI: si spezzano alla "vita" (la riga
        # più stretta nel terzo centrale) in segmento alto e basso — così IK
        # e molle possono piegarle senza inventare grafica vettoriale.
        for leg in ("leg_fu", "leg_fl", "leg_hu", "leg_hl"):
            pix = self.pix[leg]
            img = pix.toImage()
            wpx, hpx = img.width(), img.height()
            best_y, best_w = hpx // 2, 10**9
            for y in range(int(hpx * 0.30), int(hpx * 0.72)):
                xs = [x for x in range(wpx) if img.pixelColor(x, y).alpha() > 40]
                if xs and (xs[-1] - xs[0]) < best_w:
                    best_w = xs[-1] - xs[0]
                    best_y = y
            self.pix[leg + "_u"] = pix.copy(0, 0, wpx, min(hpx, best_y + 3))
            self.pix[leg + "_l"] = pix.copy(0, max(0, best_y - 3), wpx, hpx - max(0, best_y - 3))
        # palpebra raster: un ritaglio di pelliccia della testa sopra l'occhio
        hpix = self.pix["head"]
        eye = self.meta.get("head_eye", {})
        ex = int(eye.get("cx", hpix.width() * 0.55))
        ey = int(eye.get("cy", hpix.height() * 0.35))
        er = max(6, int(eye.get("r", 8)))
        lid_w, lid_h = er * 3, er * 2
        lx = _clamp(ex - lid_w // 2, 0, max(0, hpix.width() - lid_w))
        ly = _clamp(ey - lid_h + er // 2, 0, max(0, hpix.height() - lid_h))
        self.pix["lid"] = hpix.copy(lx, ly, min(lid_w, hpix.width()), min(lid_h, hpix.height()))
        self.lid_anchor = (ex - lx, ey - ly)
        # geometria derivate dalle dimensioni reali dei pezzi
        b = self.pix["body"]
        self.body_w = b.width() * scale
        self.body_h = b.height() * scale
        # Buddy: la testa nel foglio guardava a sinistra — specchiala per
        # allinearla al corpo (le coordinate dell'occhio si specchiano di pari)
        if self.char == "buddy":
            t = QTransform()
            self.pix["body"] = self.pix["body"].transformed(
                t.translate(self.pix["body"].width(), 0).scale(-1, 1)
            )
        if self.pix["head"].width() and self.char == "buddy":
            t = QTransform()
            self.pix["head"] = self.pix["head"].transformed(
                t.translate(self.pix["head"].width(), 0).scale(-1, 1)
            )
            eye = self.meta.get("head_eye")
            if eye:
                eye["cx"] = self.pix["head"].width() - eye["cx"]
        # lunghezze ossa: i segmenti reali delle zampe spezzate
        self.leg_up = self.pix["leg_fu_u"].height() * scale
        self.leg_lo = self.pix["leg_fu_l"].height() * scale
        self.leg_full = self.leg_up + self.leg_lo
        self.tail_len = (self.pix["tail_base"].width() + self.pix["tail_tip"].width()) * scale * 0.8
        # ancore sul corpo (frazioni del rettangolo del corpo; convenzione:
        # l'animale guarda a destra nel pezzo grezzo)
        self.neck = (0.86, 0.16)  # (fx, fy) sul body
        self.shoulder = (0.62, 0.72)
        self.hip_joint = (0.22, 0.68)
        self.tail_anchor = (0.10, 0.24)
        self.head_pivot = (0.22, 0.82)  # collo della testa (sotto, lato sinistro)
        eye = self.meta.get("head_eye", {})
        hp = self.pix["head"]
        self.eye = (
            eye.get("cx", hp.width() * 0.55) * scale,
            eye.get("cy", hp.height() * 0.35) * scale,
        )
        self.eye_r = eye.get("r", 6) * scale
        # l'occhio nel foglio di Buddy è piccolo: la pupilla si riscalda al vivo
        self.pupil_gain = {"nina": 1.15, "buddy": 2.1}.get(char, 1.2)

    def scaled(self, name: str) -> QPixmap:
        pix = self.pix[name]
        if name in ("pupil",):
            return pix
        tw = max(1, int(round(pix.width() * self.scale)))
        th = max(1, int(round(pix.height() * self.scale)))
        if pix.width() != tw or pix.height() != th:
            return pix.scaled(
                tw,
                th,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        return pix


# import Qt qui per non appesantire l'header
from PySide6.QtCore import Qt  # noqa: E402


class Rig:
    """Lo scheletro invisibile: aggiorna lo stato e disegna le parti raster."""

    def __init__(self, char: str, scale: float = 290.0 / 340.0):
        self.parts = RigParts(char, scale)
        self.char = char
        self.scale = scale
        self.state = "stand"
        self.pose = POSE_STAND
        self.pose_from = POSE_STAND
        self.pose_to = POSE_STAND
        self.pose_t = 1.0
        self.phase = 0.0
        self.speed = 0.0  # px/s reali della finestra
        self.gait = "walk"
        self.feet = [Foot(0.0), Foot(0.5), Foot(0.25), Foot(0.75)]
        self.root_x = 0.0  # x del bacino nel MONDO (px)
        self.bob = 0.0
        self.tail = [Spring(0.45, 120, 12), Spring(0.35, 90, 9)]
        self.ear = [Spring(0.0, 160, 11), Spring(0.0, 160, 11)]
        self.head_spring = Spring(-0.12, 150, 13)
        self.look = (0.0, 0.0)  # cursore nel mondo
        self.look_at = False
        self.blink = 0.0
        self.time = 0.0
        self.wobble = 0.0  # penzolone: oscillazione pendolare
        self.wobble_v = 0.0
        self.wash_t = 0.0
        self.jump_t = -1.0
        self.rng = random.Random(1234)
        self.twitch = 0.0
        self.facing = 1

    # ───────────────────────────────────────────────────── API

    def set_state(self, state: str):
        state = {
            "idle": "stand",
            "walk": "walk",
            "dangle": "dangle",
            "rear": "rear",
            "sleep": "sleep",
            "sit": "sit",
            "play": "playbow" if self.char == "buddy" else "wash",
            "playbow": "playbow",
            "wash": "wash",
            "lie": "lie",
            "groom": "wash",
            "blink": "stand",
            "jump": "jump",
        }.get(state, state)
        if state != self.state:
            self.state = state
            self.pose_from = self.pose
            self.pose_to = POSES.get(state, POSE_STAND)
            self.pose_t = 0.0
            if state == "wash":
                self.wash_t = 0.0
            if state == "jump":
                self.jump_t = 0.0

    def set_speed(self, px_per_s: float):
        self.speed = abs(px_per_s)
        if self.state in ("stand", "walk"):
            moving = self.speed > 24
            self.set_state("walk" if moving else "stand")

    def set_cursor(self, world_x: float, world_y: float, enabled: bool = True):
        self.look = (world_x, world_y)
        self.look_at = enabled

    def sync_root(self, root_world_x: float):
        self.root_x = root_world_x

    # ───────────────────────────────────────────────────── update

    def update(self, dt: float):
        dt = min(dt, 0.05)
        self.time += dt
        # transizione posa (morbida)
        if self.pose_t < 1.0:
            self.pose_t = min(1.0, self.pose_t + dt / 0.28)
        self.pose = self.pose_from.mix(
            self.pose_to, self.pose_t * self.pose_t * (3 - 2 * self.pose_t)
        )

        # galoppo del passo: la fase avanza in funzione della VELOCITÀ REALE
        self.gait = gait_for_speed(self.speed)
        duty, offs, lift = GAITS[self.gait]
        if self.speed > 24 and self.state in ("walk", "jump"):
            T = {"walk": 0.58, "trot": 0.42, "gallop": 0.34}[self.gait]
            self.phase = (self.phase + dt / T) % 1.0
            stride = max(28.0, self.speed * T * 0.92)
            for f in self.feet:
                f.plan(
                    self.phase,
                    self.root_x,
                    stride,
                    duty,
                    lift * self.parts.leg_full,
                    dt,
                    self.speed,
                )
            amp = {"walk": 0.020, "trot": 0.032, "gallop": 0.045}[self.gait]
            self.bob = math.sin(self.phase * 2 * math.pi) * self.parts.leg_full * amp
        else:
            self.phase = 0.0
            self.bob *= 0.85
            for f in self.feet:
                f.lift = 0.0
                if f.world_x is None:
                    f.world_x = self.root_x

        # coda: molla + spinta dal movimento + rumorino
        sway = -self.speed * 0.00035 + math.sin(self.time * 1.7) * 0.05
        if self.state == "playbow":
            sway += math.sin(self.time * 9.0) * 0.45  # scodinzolio veloce!
        if self.state == "wash":
            sway += math.sin(self.time * 3.2) * 0.18
        self.tail[0].step(dt, self.pose.tail_rest + sway)
        self.tail[1].step(dt, self.pose.tail_rest * 0.8 + sway * 1.6)

        # orecchie: molla + guizzi casuali (non prevedibili!)
        self.twitch = max(0.0, self.twitch - dt * 3.2)
        if self.rng.random() < dt * 0.22:
            self.twitch = 1.0
        tw = self.twitch * self.rng.uniform(0.10, 0.26)
        for i, e in enumerate(self.ear):
            e.step(dt, self.pose.ear_rest + tw * (1 if i == 0 else -1))

        # testa: segue il cursore con molla
        target = self.pose.head_pitch
        if self.look_at:
            # angolo verso il cursore rispetto al collo
            target += _clamp(
                math.atan2(self.look[1], max(30.0, abs(self.look[0]))) * 0.35, -0.38, 0.38
            )
        self.head_spring.step(dt, target)

        # blink (usa la palpebra raster!)
        self.blink += dt
        if self.blink > self.rng.uniform(2.2, 5.4):
            self.blink = -0.14

        # penzolone: pendolo smorzato
        if self.state == "dangle":
            acc = -26.0 * self.wobble - 4.5 * self.wobble_v + self.speed * 0.0016
            self.wobble_v += acc * dt
            self.wobble += self.wobble_v * dt
        else:
            self.wobble *= 0.9

        if self.state == "wash":
            self.wash_t += dt

    # ───────────────────────────────────────────────────── disegno

    def _draw_part(
        self,
        p: QPainter,
        name: str,
        x: float,
        y: float,
        angle: float = 0.0,
        anchor=(0.5, 0.5),
        flip_y: bool = False,
        alpha: float = 1.0,
    ):
        pix = self.parts.scaled(name)
        ax, ay = pix.width() * anchor[0], pix.height() * anchor[1]
        p.save()
        if alpha < 0.999:
            p.setOpacity(alpha)
        p.translate(x, y)
        p.rotate(math.degrees(angle))
        if flip_y:
            p.scale(1, -1)
        p.drawPixmap(QPointF(-ax, -ay), pix)
        p.restore()

    def paint(self, p: QPainter, w: int, h: int, facing: int = 1):
        """Disegna il personaggio RIGATO sul fondo della finestra (pavimento)."""
        self.facing = facing
        if facing < 0:
            # le parti raster guardano a destra: specchia l'intero rig
            p.save()
            p.translate(w, 0)
            p.scale(-1, 1)
        ground = h - 1.0
        cx = w * 0.5
        pose = self.pose
        P = self.parts
        hip_h = pose.hip_h * P.leg_full
        hip = QPointF(cx - P.body_w * 0.22, ground - hip_h + self.bob)
        pitch = pose.body_pitch + (self.wobble * 0.9 if self.state == "dangle" else 0.0)

        ca_p, sa_p = math.cos(pitch), math.sin(pitch)

        def rot(offx: float, offy: float) -> QPointF:
            """Ruota un offset solidale al corpo (segue il pitch della posa)."""
            return QPointF(offx * ca_p - offy * sa_p, offx * sa_p + offy * ca_p)

        body_c = None

        def body_pt(fx: float, fy: float) -> QPointF:
            """Punto nel sistema del corpo (frazioni del pezzo), ruotato di pitch."""
            off = rot((fx - 0.5) * P.body_w, (fy - 0.5) * P.body_h)
            return QPointF(body_c.x() + off.x(), body_c.y() + off.y())

        def draw_body():
            nonlocal body_c
            off = rot(P.body_w * 0.06, -P.body_h * 0.06)
            body_c = QPointF(hip.x() + off.x(), hip.y() + off.y())
            self._draw_part(p, "body", body_c.x(), body_c.y(), pitch, anchor=(0.5, 0.5))

        def leg_target(kind: str, foot_i: int) -> QPointF:
            """Posa del piede nello spazio della finestra."""
            if self.speed > 24 and self.state in ("walk", "jump"):
                f = self.feet[foot_i]
                # world_x → finestra: la finestra si muove, il piede no!
                fx = cx + (f.world_x - self.root_x) * 1.0
                return QPointF(fx, ground - f.lift)
            # pose statica: piedi ai loro posti
            base = {"front": hip.x() + P.body_w * 0.34, "hind": hip.x() - P.body_w * 0.26}[kind]
            spread = pose.paw_front if kind == "front" else pose.paw_hind
            x = base + spread * P.leg_full * 0.35
            y = ground - (pose.leg_lift * P.leg_full)
            if self.state == "sit" and kind == "hind":
                y = ground
                x = hip.x() + P.leg_full * 0.30
            if self.state in ("lie", "sleep") and kind == "front":
                x = hip.x() + P.body_w * 0.42
            return QPointF(x, y)

        def draw_leg(
            kind: str,
            upper: str,
            lower: str,
            foot_i: int,
            root_off: QPointF,
            bend: float,
            alpha: float,
        ):
            if kind == "front":
                root = body_pt(P.shoulder[0], P.shoulder[1])
                root = QPointF(
                    root.x() + root_off.x() * P.body_w * 0.06,
                    root.y() + root_off.y() * P.body_h * 0.06,
                )
            else:
                root = body_pt(P.hip_joint[0], P.hip_joint[1])
                root = QPointF(
                    root.x() + root_off.x() * P.body_w * 0.06,
                    root.y() + root_off.y() * P.body_h * 0.06,
                )
            if self.state == "dangle":
                # penzolone: la zampa scende dalla propria radice ruotata,
                # con un dondolìo indipendente per piede (molle!)
                ph = (
                    self.wobble * (1.0 + 0.22 * foot_i)
                    + math.sin(self.time * 2.2 + foot_i * 1.7) * 0.05
                )
                hang = (P.leg_up + P.leg_lo) * 0.96
                tgt = QPointF(
                    root.x() + math.sin(ph) * 14.0 + (foot_i % 2) * 6.0, min(root.y() + hang, h - 4)
                )
            else:
                tgt = leg_target(kind, foot_i)
            l1, l2 = (
                P.leg_up * (pose.leg_front if kind == "front" else pose.leg_hind),
                P.leg_lo * (pose.leg_front if kind == "front" else pose.leg_hind),
            )
            l1, l2 = max(6.0, l1), max(6.0, l2)
            kx, ky = _two_bone_ik(root.x(), root.y(), tgt.x(), tgt.y(), l1, l2, bend)
            a1 = math.atan2(ky - root.y(), kx - root.x()) + math.pi / 2
            a2 = math.atan2(tgt.y() - ky, tgt.x() - kx) + math.pi / 2
            self._draw_part(
                p, upper + "_u", root.x(), root.y(), a1, anchor=(0.5, 0.06), alpha=alpha
            )
            self._draw_part(p, lower + "_l", kx, ky, a2, anchor=(0.5, 0.06), alpha=alpha)

        def draw_tail():
            base = body_pt(P.tail_anchor[0], P.tail_anchor[1])
            a0 = self.tail[0].theta + pitch * 0.4
            x, y = base.x(), base.y()
            seg1 = P.tail_len * 0.55
            self._draw_part(p, "tail_base", x, y, a0, anchor=(0.06, 0.5))
            ex = x + math.cos(a0) * seg1
            ey = y + math.sin(a0) * seg1
            a1 = a0 + self.tail[1].theta * 0.8
            self._draw_part(p, "tail_tip", ex, ey, a1, anchor=(0.06, 0.5))

        def draw_head():
            neck = body_pt(P.neck[0], P.neck[1])
            ha = self.head_spring.theta + pitch * 0.75
            hx = neck.x() + math.cos(ha) * P.body_w * 0.16
            hy = neck.y() + math.sin(ha) * P.body_w * 0.16
            self._draw_part(p, "head", hx, hy, ha, anchor=P.head_pivot)
            ca, sa = math.cos(ha), math.sin(ha)
            # orecchio (molla) ancorato alla sommità della testa ruotata
            hpx = P.pix["head"]
            erel_x = hpx.width() * 0.42 - hpx.width() * P.head_pivot[0]
            erel_y = hpx.height() * 0.10 - hpx.height() * P.head_pivot[1]
            earx = hx + (erel_x * ca - erel_y * sa) * P.scale
            eary = hy + (erel_x * sa + erel_y * ca) * P.scale
            self._draw_part(
                p, "ear", earx, eary, ha * 0.8 + self.ear[0].theta * 0.5, anchor=(0.5, 0.92)
            )
            # occhio: ruota l'ancora dell'occhio con la testa, poi pupilla + palpebra
            rel_x = P.eye[0] / P.scale - hpx.width() * P.head_pivot[0]
            rel_y = P.eye[1] / P.scale - hpx.height() * P.head_pivot[1]
            ex = hx + (rel_x * ca - rel_y * sa) * P.scale
            ey = hy + (rel_x * sa + rel_y * ca) * P.scale
            look = 0.0
            if self.look_at:
                look = _clamp((self.look[0] - ex) / 240.0, -1.0, 1.0) * P.eye_r * 0.55
            if self.blink < 0 or self.state == "sleep":
                # palpebra: ritaglio raster di pelliccia della stessa testa
                la = P.lid_anchor
                self._draw_part(
                    p,
                    "lid",
                    ex - la[0] * P.scale + P.scale * 0,
                    ey - la[1] * P.scale,
                    ha,
                    anchor=(la[0] / P.pix["lid"].width(), la[1] / P.pix["lid"].height()),
                )
            else:
                ppix = P.pix["pupil"]
                gw = max(2, int(ppix.width() * P.pupil_gain))
                gh = max(2, int(ppix.height() * P.pupil_gain))
                if gw != ppix.width():
                    ppix = ppix.scaled(
                        gw,
                        gh,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                x0, y0 = ex + look - ppix.width() / 2, ey - ppix.height() / 2
                p.drawPixmap(QPointF(x0, y0), ppix)

        # ordine: zampe lontane, coda, corpo, zampe vicine, testa
        off = rot(P.body_w * 0.06, -P.body_h * 0.06)
        body_c = QPointF(hip.x() + off.x(), hip.y() + off.y())
        draw_leg(
            "hind", "leg_hu", "leg_hl", 2, QPointF(-P.body_w * 0.14, P.body_h * 0.08), -1.0, 0.72
        )
        draw_leg(
            "front", "leg_fu", "leg_fl", 1, QPointF(P.body_w * 0.34, P.body_h * 0.10), 1.0, 0.72
        )
        draw_tail()
        draw_body()
        draw_leg(
            "hind", "leg_hu", "leg_hl", 0, QPointF(-P.body_w * 0.10, P.body_h * 0.14), -1.0, 1.0
        )
        draw_leg(
            "front", "leg_fu", "leg_fl", 0, QPointF(P.body_w * 0.38, P.body_h * 0.16), 1.0, 1.0
        )
        draw_head()
        if facing < 0:
            p.restore()

    # bounding per le finestre: il rig sta in un box costante
    def canvas_size(self, base_w: int, base_h: int):
        return base_w, base_h


POSES = {
    "stand": POSE_STAND,
    "walk": POSE_STAND,
    "sit": POSE_SIT,
    "lie": POSE_LIE,
    "sleep": POSE_SLEEP,
    "dangle": POSE_DANGLE,
    "playbow": POSE_PLAYBOW,
    "rear": POSE_REAR,
    "wash": POSE_WASH,
    "jump": POSE_STAND,
}
