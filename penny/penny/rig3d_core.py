"""Modello 3D originale e scheletro gerarchico di Penny & Friends.

Nessuna libreria o modello di terzi: il corpo è fatto di solidi volumetrici
collegati da ossa, mentre la pelle arriva dalle tavole originali disegnate
per i personaggi. Questo modulo contiene solo matematica e animazione; il
disegno con Qt vive in ``rig3d.py``.

La struttura iniziale arriva da ``rig3d_model.json`` (condivisa con la demo
web). Le pose sono riscritte qui con tempi propri di Nina, Buddy e Penny.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

Vec3 = Tuple[float, float, float]
TAU = math.tau
WALK_CYCLE = ("walk1", "walk2", "walk3", "walk2")


def state_asset_for(who: str, state: dict) -> str:
    """Nome della mesh P3D coerente con azione, umore e passo.

    ``turning`` non seleziona ``rear``: durante la svolta continua la mesh
    corrente e il vero volume ruota. La posa rear subentra solo quando
    l'azione è davvero ``rear``. Il renderer decide poi se l'asset esiste,
    con fallback sicuro alla mesh di riposo.
    """
    if state.get("lifting") or state.get("falling"):
        return "dangle"
    if state.get("angry"):
        return "angry"
    action = str(state.get("action") or "idle")
    if state.get("sleeping") or action == "sleep":
        return "sleep"
    if action in ("think", "thinking"):
        return "thinking"
    if action in ("jump", "rear"):
        return "rear"
    if action == "groom":
        return "groom"
    if action == "play":
        return "doodle" if who == "penny" else "play"
    if action == "dance":
        return "dance"
    if action == "laugh":
        return "laugh"
    if action == "belly":
        return "belly"
    if state.get("happy") or state.get("reacting") or action == "happy":
        return "happy"
    if state.get("sad") or action == "sad":
        return "sad"
    # I GLB non hanno blend shape: il blink è una mesh con le palpebre
    # chiuse.  Si attiva soltanto nel riposo neutro, così non sostituisce
    # per un istante una posa allegra/triste o un gesto.
    offset = 0.7 if who == "penny" else (0.3 if who == "nina" else 1.8)
    phase = (float(state.get("time", 0.0)) / 1000.0 + offset) % 4.7
    closed = 4.38 < phase < 4.60
    if (
        not state.get("reduced")
        and not state.get("moving")
        and action == "idle"
        and not state.get("happy")
        and not state.get("reacting")
        and not state.get("sad")
        and (closed or state.get("blink"))
    ):
        return "blink"
    if state.get("moving") or action in ("walk", "run", "follow", "zoom"):
        frame = state.get("walk_frame")
        if frame is None:
            frame = int(float(state.get("time", 0.0)) / 180.0)
        return WALK_CYCLE[int(frame) % len(WALK_CYCLE)]
    return "base"


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def v3(x=0.0, y=0.0, z=0.0) -> Vec3:
    return (float(x), float(y), float(z))


def identity() -> List[float]:
    return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]


def multiply(a: List[float], b: List[float]) -> List[float]:
    out = [0.0] * 16
    for c in range(4):
        for r in range(4):
            out[c * 4 + r] = (
                a[r] * b[c * 4]
                + a[4 + r] * b[c * 4 + 1]
                + a[8 + r] * b[c * 4 + 2]
                + a[12 + r] * b[c * 4 + 3]
            )
    return out


def translation(x: float, y: float, z: float) -> List[float]:
    return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1]


def scaling(x: float, y: float, z: float) -> List[float]:
    return [x, 0, 0, 0, 0, y, 0, 0, 0, 0, z, 0, 0, 0, 0, 1]


def rotation_x(a: float) -> List[float]:
    c, s = math.cos(a), math.sin(a)
    return [1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1]


def rotation_y(a: float) -> List[float]:
    c, s = math.cos(a), math.sin(a)
    return [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1]


def rotation_z(a: float) -> List[float]:
    c, s = math.cos(a), math.sin(a)
    return [c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]


def compose(p: Vec3, r: Vec3, s: Vec3 = (1, 1, 1)) -> List[float]:
    m = multiply(translation(*p), rotation_z(r[2]))
    m = multiply(m, rotation_y(r[1]))
    m = multiply(m, rotation_x(r[0]))
    return multiply(m, scaling(*s))


def transform_point(m: List[float], p: Vec3) -> Vec3:
    x, y, z = p
    return (
        m[0] * x + m[4] * y + m[8] * z + m[12],
        m[1] * x + m[5] * y + m[9] * z + m[13],
        m[2] * x + m[6] * y + m[10] * z + m[14],
    )


@dataclass
class Bone:
    name: str
    parent: Optional[str]
    p: Vec3
    r: Vec3
    shape: Optional[str] = None
    scale: Optional[Vec3] = None
    color: Optional[Vec3] = None
    offset: Vec3 = (0, 0, 0)
    texture: Optional[dict] = None
    skin: Optional[dict] = None
    base_texture: Optional[dict] = None
    bind_p: Vec3 = field(default_factory=tuple)  # type: ignore[assignment]
    bind_r: Vec3 = field(default_factory=tuple)  # type: ignore[assignment]
    bind_scale: Optional[Vec3] = None
    pose_scale: Vec3 = (1.0, 1.0, 1.0)
    children: List[str] = field(default_factory=list)

    def __post_init__(self):
        if self.base_texture is None:
            self.base_texture = self.texture
        self.bind_p = tuple(self.p)
        self.bind_r = tuple(self.r)
        self.bind_scale = tuple(self.scale) if self.scale else None
        self.ms = tuple(self.scale) if self.scale else (1, 1, 1)
        self.moff = tuple(self.offset)


class Model3D:
    """Scheletro 3D con mesh volumetriche e movimenti propri del personaggio."""

    def __init__(self, who: str, kind: str, bones: Iterable[Bone]):
        self.who = who
        self.kind = kind
        self.bones: Dict[str, Bone] = {b.name: b for b in bones}
        self.root = next(b for b in self.bones.values() if b.parent is None)
        # Trasformazione globale opzionale (usata dalle mesh statiche già
        # modellate nella posa): la postura resta quella della tavola e lo
        # yaw agisce sul volume intero, senza riapplicare il rollio.
        self.pre_transform: List[float] = identity()
        for b in self.bones.values():
            if b.parent:
                self.bones[b.parent].children.append(b.name)
        self.last_pose: Dict[str, object] = {}

    @classmethod
    def load(cls, who: str, path: Optional[str] = None) -> "Model3D":
        if path is None:
            path = os.path.join(os.path.dirname(__file__), "rig3d_model.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        key = who if who in data else "nina"
        bones = []
        for row in data[key]["bones"]:
            bones.append(
                Bone(
                    name=row["name"],
                    parent=row["parent"],
                    p=tuple(row["p"]),
                    r=tuple(row["r"]),
                    shape=row.get("shape"),
                    scale=tuple(row["scale"]) if row.get("scale") else None,
                    color=tuple(row["color"]) if row.get("color") else None,
                    offset=tuple(row.get("offset") or (0, 0, 0)),
                    texture=row.get("texture"),
                )
            )
        return cls(key, data[key]["kind"], bones)

    def b(self, name: str) -> Optional[Bone]:
        return self.bones.get(name)

    def rot(self, name: str, x=None, y=None, z=None) -> None:
        b = self.b(name)
        if not b:
            return
        p = list(b.r)
        if x is not None:
            p[0] = x
        if y is not None:
            p[1] = y
        if z is not None:
            p[2] = z
        b.r = tuple(p)

    def add_rot(self, name: str, x=0.0, y=0.0, z=0.0) -> None:
        b = self.b(name)
        if b:
            b.r = (b.r[0] + x, b.r[1] + y, b.r[2] + z)

    def reset(self) -> None:
        for b in self.bones.values():
            b.p, b.r = b.bind_p, b.bind_r
            b.ms = b.bind_scale or (1, 1, 1)
            b.moff = tuple(b.offset)
            b.pose_scale = (1.0, 1.0, 1.0)

    @staticmethod
    def blink(t: float, offset: float = 0.0) -> float:
        q = (t + offset) % 4.7
        if q < 4.38 or q > 4.60:
            return 1.0
        return max(0.08, abs((q - 4.49) / 0.11))

    def do_blink(self, t: float, offset: float = 0.0) -> None:
        v = self.blink(t, offset)
        for side in ("l", "r"):
            eye = self.b("eye_" + side)
            if eye:
                eye.pose_scale = (1.0, v, 1.0)
            pupil = self.b("pupil_" + side)
            if pupil:
                pupil.pose_scale = (1.0, v, 1.0)

    def apply(self, state: Optional[dict] = None) -> "Model3D":
        """Calcola una posa. Non tocca la grafica: è verificabile da sola."""
        self.reset()
        self.pre_transform = identity()
        s = state or {}
        t = float(s.get("time", 0.0)) / 1000.0
        reduced = bool(s.get("reduced", False))
        moving = bool(s.get("moving", False))
        speed = abs(float(s.get("speed", 0.0)))
        lift = bool(s.get("lifting", False) or s.get("falling", False))
        action = s.get("action", "idle")
        base_yaw = float(s.get("yaw", -0.25))
        gaze = clamp(float(s.get("gaze", 0.0)), -1, 1)
        root = self.root
        root.r = (root.r[0], base_yaw, root.r[2])
        tt = 0.0 if reduced else t
        if s.get("bind"):
            root.r = (0.0, base_yaw, 0.0)
            self.last_pose = {"rootY": 0.0, "yaw": base_yaw, "action": "bind", "lift": False}
            return self

        if self.kind.endswith("pen"):
            self._pen_pose(s, tt, moving, lift, action, gaze, base_yaw)
        else:
            self._quadruped_pose(
                s, tt, moving, speed, lift, action, gaze, base_yaw, self.who == "nina"
            )
        if s.get("angry"):
            if self.kind.endswith("pen"):
                self.add_rot("body", z=math.sin(tt * 18) * 0.10)
                self.rot("arm_l", -0.5, 0, -1.0)
                self.rot("arm_r", -0.5, 0, 1.0)
            else:
                root.p = (root.p[0], -0.06, root.p[2])
                self.rot("head", 0, 0, -0.24)
                self.add_rot("ear_l", 0, 0, -0.48 if self.who == "nina" else -0.20)
                self.add_rot("ear_r", 0, 0, 0.48 if self.who == "nina" else 0.20)
                if self.who == "nina" and not lift:
                    # La tavola originale della rabbia è impennata.
                    root.r = (root.r[0], root.r[1], 0.48)
                    root.p = (root.p[0], root.p[1] + 0.14, root.p[2])
                    self.rot("front_l", 0, 0, -0.92)
                    self.rot("front_r", 0, 0, -0.78)
                    self.rot("fore_l", 0, 0, -0.86)
                    self.rot("fore_r", 0, 0, -0.72)
                    self.rot("hind_l", 0, 0, -0.20)
                    self.rot("hind_r", 0, 0, -0.28)
                    self.rot("shin_l", 0, 0, -0.18)
                    self.rot("shin_r", 0, 0, -0.24)
        if s.get("turning") and not lift:
            self.add_rot("chest", z=math.sin(tt * 8) * 0.035)
            self.add_rot("head", y=math.sin(tt * 4) * 0.06)
        if not reduced and action != "sleep" and not s.get("sleeping"):
            self.do_blink(
                t, 0.7 if self.kind.endswith("pen") else (0.3 if self.who == "nina" else 1.8)
            )
        root.r = (root.r[0], root.r[1], root.r[2] + float(s.get("lean", 0.0)) * 0.35)
        self.last_pose = {"rootY": root.p[1], "yaw": root.r[1], "action": action, "lift": lift}
        return self

    def _pen_pose(self, s, t, moving, lift, action, gaze, base_yaw):
        root = self.root
        bob = abs(math.sin(t * 7.5)) * 0.13 if moving else math.sin(t * 2.1) * 0.045
        root.p = (root.p[0], bob, root.p[2])
        self.rot("body", 0, 0, math.sin(t * 1.7) * 0.035)
        self.rot("head", 0, gaze * 0.18, gaze * 0.05)
        self.rot("arm_l", math.sin(t * 2.2) * 0.10, 0, -0.18)
        self.rot("arm_r", -math.sin(t * 2.2) * 0.10, 0, 0.18)
        self.rot("star", 0, t * 0.7, 0)
        if moving:
            self.add_rot("body", z=math.sin(t * 7.5) * 0.09)
            self.add_rot("arm_l", z=-0.35)
            self.add_rot("arm_r", z=0.35)
        if lift:
            pose = s.get("lift_pose") or ("fall" if s.get("falling") else "dangle")
            is_fall = pose in ("fall", "fall_left", "fall_right")
            is_held = pose in ("held", "held_left", "held_right")
            is_grab = pose == "grab"
            is_lift = pose in ("lift", "lift_left", "lift_right")
            is_rise = pose in ("rise", "rise_left", "rise_right")
            side = -1 if pose.endswith("_left") else (1 if pose.endswith("_right") else 0)
            root.r = (
                root.r[0],
                root.r[1] + math.sin(t * 1.55) * (0.10 if is_held else 0.22),
                root.r[2],
            )
            root.p = (
                root.p[0],
                root.p[1] + (0.16 if (is_grab or is_lift or is_rise) else 0.06),
                root.p[2],
            )
            body_angle = (
                -0.28
                if is_fall
                else (-0.64 if is_grab else (-0.38 if is_lift else (-0.20 if is_rise else -0.10)))
            )
            self.rot("body", 0, 0, body_angle - side * 0.10)
            self.rot(
                "head",
                0,
                gaze * 0.15,
                0.30 if is_held else (-0.08 if is_fall else (0.38 if is_grab else 0.16)),
            )
            if is_fall:
                self.rot("arm_l", -1.0, 0, -1.15)
                self.rot("arm_r", -1.0, 0, 1.15)
                self.add_rot("star", 0.5, 0, 0.4)
            elif is_held:
                root.p = (root.p[0], root.p[1] + abs(math.sin(t * 5.5)) * 0.045, root.p[2])
                self.rot("arm_l", -0.55, 0, -0.58 - side * 0.16)
                self.rot("arm_r", -0.55, 0, 0.58 - side * 0.16)
            else:
                reach = -1.12 if is_grab else (-0.95 if is_lift else (-0.86 if is_rise else -0.68))
                opening = 0.92 if is_grab else (0.72 if (is_lift or is_rise) else 0.85)
                self.rot("arm_l", reach, 0, -opening - side * 0.20)
                self.rot("arm_r", reach, 0, opening - side * 0.20)
        elif action == "sleep" or s.get("sleeping"):
            root.p = (root.p[0], -0.26, root.p[2])
            root.r = (root.r[0], root.r[1], -math.pi / 2)
            self.rot("body", 0, 0, 0.34)
            self.rot("head", 0, 0, -0.30)
            self.rot("arm_l", 0.5, 0, -0.10)
            self.rot("arm_r", 0.5, 0, 0.10)
            self.do_blink(0, 4.49)
        elif action == "laugh":
            root.p = (root.p[0], abs(math.sin(t * 6.5)) * 0.10, root.p[2])
            self.rot("arm_l", -0.9, 0, -0.85)
            self.rot("arm_r", -0.9, 0, 0.85)
            self.rot("head", -0.12, 0, math.sin(t * 6.5) * 0.08)
        elif action == "belly":
            # Pancia all'aria: il petto ruota verso l'alto, le zampe restano
            # morbide e la coda si appoggia a terra.
            root.p = (0.0, 0.16, 0.0)
            root.r = (0.0, base_yaw, math.pi / 2)
            self.rot("arm_l", -0.35, 0, -0.45)
            self.rot("arm_r", -0.35, 0, 0.45)
            self.rot("head", 0, 0, -0.20)
        elif action == "dance":
            root.r = (root.r[0], base_yaw + t * 2.25, root.r[2])
            root.p = (root.p[0], abs(math.sin(t * 4.2)) * 0.18, root.p[2])
            self.rot("arm_l", -1.2, 0, -0.95)
            self.rot("arm_r", -1.2, 0, 0.95)
            self.rot("body", 0, 0, math.sin(t * 4.2) * 0.14)
        elif action in ("jump", "rear"):
            root.p = (root.p[0], 0.20 + abs(math.sin(t * 4.0)) * 0.10, root.p[2])
            self.rot("arm_l", -1.0, 0, -0.75)
            self.rot("arm_r", -1.0, 0, 0.75)
            self.rot("body", 0, 0, -0.12)
        elif action in ("groom", "think"):
            self.rot("head", 0.10, gaze * 0.25, -0.42 if action == "groom" else 0.18)
            self.add_rot("arm_l", z=-0.65)
        elif s.get("sad"):
            root.p = (root.p[0], -0.08, root.p[2])
            self.rot("body", 0, 0, 0.16)
            self.rot("head", 0, gaze * 0.10, -0.34)
            self.rot("arm_l", 0.20, 0, -0.12)
            self.rot("arm_r", 0.20, 0, 0.12)
            self.rot("star", 0, 0, -0.35)
        elif s.get("happy") or s.get("reacting"):
            root.p = (root.p[0], root.p[1] + abs(math.sin(t * 6.0)) * 0.10, root.p[2])
            self.rot("arm_l", -0.6, 0, -0.70)
            self.rot("arm_r", -0.6, 0, 0.70)

    def _quadruped_pose(self, s, t, moving, speed, lift, action, gaze, base_yaw, cat):
        """Peluche bipede: in riposo sta eretto, cammina a quattro zampe.

        Lo scheletro è lo stesso per ogni posa: nessun cambio di immagine o
        di sagoma. Le transizioni sono rotazioni continue di bacino, colonna,
        testa e arti; la collottola resta un osso reale per il sollevamento.
        """
        root = self.root
        names = ("front_l", "front_r", "hind_l", "hind_r")
        lowers = {
            "front_l": "fore_l",
            "front_r": "fore_r",
            "hind_l": "shin_l",
            "hind_r": "shin_r",
        }
        paws = {
            "front_l": "front_l_paw",
            "front_r": "front_r_paw",
            "hind_l": "hind_l_paw",
            "hind_r": "hind_r_paw",
        }
        root.r = (0.0, base_yaw, 0.0)
        root.p = (0.0, math.sin(t * (1.7 if cat else 2.0)) * 0.012, 0.0)
        self.rot(
            "head", 0, gaze * 0.22, gaze * 0.035 + math.sin(t * (0.83 if cat else 1.1)) * 0.018
        )
        self.rot("ear_l", 0, 0, 0.08 if cat else 0.30)
        self.rot("ear_r", 0, 0, -0.08 if cat else -0.30)
        self.rot("spine", 0, 0, math.sin(t * 1.7) * 0.018)
        self.rot("chest", 0, 0, math.sin(t * 1.7 + 0.7) * 0.015)
        for i, name in enumerate(names):
            side = -1 if name.endswith("_l") else 1
            self.rot(name, -side * 0.08, 0, side * 0.04)
            self.rot(lowers[name], 0, 0, 0)
            self.rot(paws[name], 0, 0, 0)
        for i in range(4):
            if self.b(f"tail_{i}"):
                sway = math.sin(t * (1.55 if cat else 4.2) + i * 0.62)
                self.rot(
                    f"tail_{i}", 0, sway * (0.10 if cat else 0.20), sway * (0.05 if cat else 0.08)
                )

        if moving:
            # Camminata quadrupede: il tronco si porta in avanti e la testa
            # compensa, restando rivolta nella direzione di marcia.
            phase = t * (8.2 if cat else 9.4)
            gait = clamp(speed / 85.0, 0.25, 1.0)
            bob = abs(math.sin(phase)) * (0.035 if cat else 0.055)
            root.p = (0.0, 1.02 + bob, 0.0)
            root.r = (0.0, base_yaw, -1.32)
            self.rot("head", 0, gaze * 0.14, -1.27 + math.sin(phase) * 0.025)
            self.rot("spine", 0, 0, math.sin(phase) * 0.035)
            self.rot("chest", 0, 0, math.sin(phase + 0.7) * 0.035)
            offsets = (0.0, math.pi, math.pi * 0.5, math.pi * 1.5)
            for i, name in enumerate(names):
                side = -1 if name.endswith("_l") else 1
                wave = math.sin(phase + offsets[i])
                swing = wave * (0.42 if cat else 0.50) * gait
                self.rot(name, -side * 0.05, 0, 1.43 + swing)
                self.rot(lowers[name], 0, 0, -max(0.0, -wave) * 0.58 * gait)
                self.rot(paws[name], 0, 0, -swing * 0.45)
            for i in range(4):
                if self.b(f"tail_{i}"):
                    sway = math.sin(t * (1.8 if cat else 4.5) + i * 0.6)
                    self.rot(f"tail_{i}", 0, sway * 0.10, -0.85 + sway * 0.10 - i * 0.04)
            if not cat:
                self.add_rot("ear_l", x=math.sin(phase) * 0.10 * gait)
                self.add_rot("ear_r", x=-math.sin(phase) * 0.10 * gait)
        elif lift:
            pose = s.get("lift_pose") or ("fall" if s.get("falling") else "dangle")
            is_fall = pose in ("fall", "fall_left", "fall_right")
            held = pose in ("held", "held_left", "held_right")
            grab = pose == "grab"
            is_lift = pose in ("lift", "lift_left", "lift_right")
            is_rise = pose in ("rise", "rise_left", "rise_right")
            side = -1 if pose.endswith("_left") else (1 if pose.endswith("_right") else 0)
            progress = clamp(float(s.get("lift_progress", 1.0)), 0.0, 1.0)
            sway = math.sin(t * (4.2 if held else 1.7))
            root.p = (0.0, 0.07 + abs(math.sin(t * 5.2)) * (0.025 if held else 0.0), 0.0)
            root.r = (
                0.0,
                base_yaw + sway * 0.045 + side * 0.13,
                (0.16 if held else (-0.10 if is_fall else 0.06)) + side * 0.08,
            )
            self.rot("spine", 0, 0, -0.08 if held else 0.04)
            self.rot("head", 0, gaze * 0.16, -0.38 if is_fall else (-0.30 if held else -0.46))
            self.rot("ear_l", 0, 0, -0.34 if cat else -0.62)
            self.rot("ear_r", 0, 0, 0.34 if cat else 0.62)
            if is_fall:
                self.rot("front_l", 0.20, 0, -2.35)
                self.rot("front_r", -0.20, 0, 2.35)
                self.rot("fore_l", 0, 0, -0.30)
                self.rot("fore_r", 0, 0, 0.30)
                self.rot("hind_l", 0, 0, -0.42)
                self.rot("hind_r", 0, 0, 0.42)
            elif held:
                self.rot("front_l", 0, 0, -0.70 - side * 0.10)
                self.rot("front_r", 0, 0, 0.70 - side * 0.10)
                self.rot("fore_l", 0, 0, -0.85)
                self.rot("fore_r", 0, 0, 0.85)
                self.rot("hind_l", 0, 0, -0.35 + sway * 0.05)
                self.rot("hind_r", 0, 0, 0.35 - sway * 0.05)
                self.rot("shin_l", 0, 0, -0.45)
                self.rot("shin_r", 0, 0, 0.45)
            else:
                reach = 0.18 if grab else (0.30 if is_lift else (0.42 if is_rise else 0.24))
                self.rot("front_l", 0, 0, -0.30 - reach + sway * 0.04)
                self.rot("front_r", 0, 0, 0.30 + reach - sway * 0.04)
                self.rot("fore_l", 0, 0, -0.18)
                self.rot("fore_r", 0, 0, 0.18)
                self.rot("hind_l", 0, 0, -0.20 + sway * 0.05 + side * 0.06)
                self.rot("hind_r", 0, 0, 0.20 - sway * 0.05 + side * 0.06)
                self.rot("shin_l", 0, 0, 0.18)
                self.rot("shin_r", 0, 0, -0.18)
                if is_rise:
                    root.r = (root.r[0], root.r[1], root.r[2] - 0.18 * progress)
            for i in range(4):
                if self.b(f"tail_{i}"):
                    self.add_rot(f"tail_{i}", y=sway * 0.08, z=-0.10 - i * 0.03)
        elif action == "sleep" or s.get("sleeping"):
            root.p = (0.0, 0.47, 0.0)
            root.r = (0.0, base_yaw, -1.34)
            self.rot("head", 0, 0, -1.25)
            self.rot("spine", 0, 0, 0.08)
            for i, name in enumerate(names):
                self.rot(name, 0, 0, 1.36 + (0.16 if i < 2 else -0.10))
                self.rot(lowers[name], 0, 0, -0.95)
                self.rot(paws[name], 0, 0, 0.35)
            for i in range(4):
                if self.b(f"tail_{i}"):
                    self.rot(f"tail_{i}", 0, 0, -0.55 - i * 0.12)
            self.do_blink(0, 4.49)
        elif action == "laugh":
            root.p = (0.0, abs(math.sin(t * 6.5)) * 0.10, 0.0)
            self.rot("front_l", 0, 0, -0.75)
            self.rot("front_r", 0, 0, 0.75)
            self.rot("head", -0.10, 0, math.sin(t * 6.5) * 0.10)
        elif action == "belly":
            root.p = (0.0, 0.16, 0.0)
            root.r = (0.0, base_yaw, math.pi / 2)
            self.rot("head", 0, 0, -0.20)
            for name in names:
                self.rot(name, 0, 0, 0.55)
                self.rot(lowers[name], 0, 0, -0.90)
                self.rot(paws[name], 0, 0, 0.35)
        elif action == "dance":
            root.r = (0.0, base_yaw + math.sin(t * 2.8) * 0.42, math.sin(t * 5.0) * 0.09)
            root.p = (0.0, abs(math.sin(t * 5.0)) * 0.22, 0.0)
            self.rot("front_l", 0, 0, -2.35 + math.sin(t * 5.0) * 0.30)
            self.rot("front_r", 0, 0, 2.35 - math.sin(t * 5.0) * 0.30)
            self.rot("fore_l", 0, 0, -0.35)
            self.rot("fore_r", 0, 0, 0.35)
            self.rot("head", 0, 0, math.sin(t * 5.0) * 0.14)
        elif action in ("jump", "rear"):
            root.p = (0.0, 0.18 + abs(math.sin(t * 4.0)) * 0.20, 0.0)
            root.r = (0.0, base_yaw, -0.10)
            self.rot("front_l", 0, 0, -2.30)
            self.rot("front_r", 0, 0, 2.30)
            self.rot("fore_l", 0, 0, -0.45)
            self.rot("fore_r", 0, 0, 0.45)
            self.rot("head", 0, gaze * 0.20, -0.14)
        elif action == "groom":
            wash = math.sin(t * 5.4)
            left = wash >= 0
            root.p = (0.0, -0.08, 0.0)
            self.rot("head", 0.12, 0.28 if left else -0.28, -0.55)
            self.rot("front_l", 0, 0, -2.05 + wash * 0.12 if left else -0.15)
            self.rot("fore_l", 0, 0, -0.70 if left else 0.0)
            self.rot("front_r", 0, 0, 0.15 if left else 2.05 + wash * 0.12)
            self.rot("fore_r", 0, 0, 0.0 if left else 0.70)
            self.rot("hind_l", 0, 0, -0.18)
            self.rot("hind_r", 0, 0, 0.18)
        elif action == "play":
            pounce = abs(math.sin(t * 5.8))
            root.p = (0.0, pounce * 0.20, 0.0)
            root.r = (0.0, base_yaw, -0.18 + pounce * 0.14)
            self.rot("front_l", 0, 0, -0.85 - pounce * 0.30)
            self.rot("front_r", 0, 0, 0.85 + pounce * 0.30)
            self.rot("fore_l", 0, 0, -0.65)
            self.rot("fore_r", 0, 0, 0.65)
            self.rot("head", 0, gaze * 0.20, 0.12)
        elif action == "think":
            self.rot("head", 0.10, gaze * 0.28, 0.20)
            self.add_rot("ear_l", z=0.12 if cat else 0.06)
            self.rot("front_l", 0, 0, -0.60)
            root.p = (root.p[0], -0.04, root.p[2])
        elif s.get("sad"):
            root.p = (root.p[0], -0.09, root.p[2])
            self.rot("spine", 0, 0, 0.10)
            self.rot("head", 0, gaze * 0.10, -0.48)
            self.rot("ear_l", 0, 0, -0.30 if cat else -0.55)
            self.rot("ear_r", 0, 0, 0.30 if cat else 0.55)
            self.rot("front_l", 0, 0, -0.12)
            self.rot("front_r", 0, 0, 0.12)
            for i in range(4):
                if self.b(f"tail_{i}"):
                    self.add_rot(f"tail_{i}", z=-0.18 - i * 0.04)
        elif s.get("happy") or s.get("reacting"):
            root.p = (root.p[0], root.p[1] + abs(math.sin(t * 6.0)) * 0.10, root.p[2])
            self.rot("front_l", 0, 0, -0.75)
            self.rot("front_r", 0, 0, 0.75)
            self.rot("head", 0, gaze * 0.18, 0.08)
        if s.get("angry"):
            root.p = (root.p[0], root.p[1] - 0.04, root.p[2])
            self.rot("head", 0, 0, -0.26)
            self.rot("ear_l", 0, 0, -0.46 if cat else -0.60)
            self.rot("ear_r", 0, 0, 0.46 if cat else 0.60)
            self.rot("front_l", 0, 0, -1.25)
            self.rot("front_r", 0, 0, 1.25)
            self.add_rot("spine", z=math.sin(t * 16) * 0.05)
            for i in range(4):
                if self.b(f"tail_{i}"):
                    self.add_rot(f"tail_{i}", y=math.sin(t * 16 + i) * 0.28)

    def world_matrices(self) -> Dict[str, List[float]]:
        out: Dict[str, List[float]] = {}

        def walk(name: str, parent: List[float]):
            b = self.bones[name]
            local = compose(b.p, b.r, b.pose_scale)
            world = multiply(parent, local)
            out[name] = world
            for child in b.children:
                walk(child, world)

        walk(self.root.name, self.pre_transform)
        return out

    def mesh_matrix(self, bone: Bone, world: List[float]) -> List[float]:
        m = multiply(world, translation(*bone.moff))
        return multiply(m, scaling(*bone.ms))


_MODELS: Dict[str, Model3D] = {}


def get_model(who: str) -> Model3D:
    """Un modello per personaggio; ogni finestra ne possiede una copia."""
    # Non condividere l'istanza: le pose non devono mescolarsi tra finestre.
    return Model3D.load(who)


def look_at(eye: Vec3, center: Vec3, up: Vec3 = (0, 1, 0)) -> List[float]:
    """Matrice mondo → camera (convenzione OpenGL, guarda verso -Z)."""
    zx, zy, zz = eye[0] - center[0], eye[1] - center[1], eye[2] - center[2]
    length = math.sqrt(zx * zx + zy * zy + zz * zz) or 1.0
    zx, zy, zz = zx / length, zy / length, zz / length
    xx = up[1] * zz - up[2] * zy
    xy = up[2] * zx - up[0] * zz
    xz = up[0] * zy - up[1] * zx
    length = math.sqrt(xx * xx + xy * xy + xz * xz) or 1.0
    xx, xy, xz = xx / length, xy / length, xz / length
    yx = zy * xz - zz * xy
    yy = zz * xx - zx * xz
    yz = zx * xy - zy * xx
    return [
        xx,
        yx,
        zx,
        0,
        xy,
        yy,
        zy,
        0,
        xz,
        yz,
        zz,
        0,
        -(xx * eye[0] + xy * eye[1] + xz * eye[2]),
        -(yx * eye[0] + yy * eye[1] + yz * eye[2]),
        -(zx * eye[0] + zy * eye[1] + zz * eye[2]),
        1,
    ]
