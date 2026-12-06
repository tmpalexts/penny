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
            if eye and eye.bind_scale:
                eye.ms = (eye.bind_scale[0], eye.bind_scale[1] * v, eye.bind_scale[2])
            pupil = self.b("pupil_" + side)
            if pupil and pupil.bind_scale:
                pupil.ms = (pupil.bind_scale[0], pupil.bind_scale[1] * v, pupil.bind_scale[2])

    def apply(self, state: Optional[dict] = None) -> "Model3D":
        """Calcola una posa. Non tocca la grafica: è verificabile da sola."""
        self.reset()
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

        if self.kind == "pen":
            self._pen_pose(s, tt, moving, lift, action, gaze, base_yaw)
        else:
            self._quadruped_pose(
                s, tt, moving, speed, lift, action, gaze, base_yaw, self.who == "nina"
            )
        if s.get("angry"):
            if self.kind == "pen":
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
            self.do_blink(t, 0.7 if self.kind == "pen" else (0.3 if self.who == "nina" else 1.8))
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
            self.rot("body", 0, 0, 0.34)
            self.rot("head", 0, 0, -0.30)
            self.rot("arm_l", 0.5, 0, -0.10)
            self.rot("arm_r", 0.5, 0, 0.10)
            self.do_blink(0, 4.49)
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
        elif s.get("happy") or s.get("reacting"):
            root.p = (root.p[0], root.p[1] + abs(math.sin(t * 6.0)) * 0.10, root.p[2])
            self.rot("arm_l", -0.6, 0, -0.70)
            self.rot("arm_r", -0.6, 0, 0.70)

    def _quadruped_pose(self, s, t, moving, speed, lift, action, gaze, base_yaw, cat):
        root = self.root
        gait_rate = 8.2 if cat else 9.4
        phase = t * gait_rate
        gait = clamp(speed / 85.0, 0.25, 1.0) if moving else 0.0
        bob = (
            abs(math.sin(phase)) * (0.035 if cat else 0.065)
            if moving
            else math.sin(t * (1.7 if cat else 2.0)) * 0.018
        )
        root.p = (root.p[0], bob, root.p[2])
        self.rot("spine", 0, 0, math.sin(phase) * 0.025 if moving else 0)
        self.rot("chest", 0, 0, math.sin(phase + 0.7) * 0.035 if moving else 0)
        self.rot(
            "head",
            0,
            gaze * 0.20,
            gaze * 0.045 + math.sin(t * (0.83 if cat else 1.1)) * (0.025 if cat else 0.018),
        )
        self.rot("ear_l", 0, 0, 0.10 if cat else 0.46)
        self.rot("ear_r", 0, 0, -0.10 if cat else -0.46)

        names = ("front_l", "front_r", "hind_l", "hind_r")
        offsets = (0, math.pi, math.pi * 0.5, math.pi * 1.5)
        for i, name in enumerate(names):
            lower = name.replace("front", "fore").replace("hind", "shin")
            wave = math.sin(phase + offsets[i])
            swing = wave * (0.43 if cat else 0.52) * gait
            self.rot(name, 0, 0, swing)
            self.rot(lower, 0, 0, -max(0.0, -wave) * 0.62 * gait)
            self.rot(name + "_paw", 0, 0, -swing * 0.45)
        for i in range(4):
            if not self.b(f"tail_{i}"):
                continue
            sway = math.sin(t * (1.55 if cat else 4.2) + i * 0.62)
            self.rot(
                f"tail_{i}",
                0,
                sway * (0.10 if cat else (0.42 if s.get("happy") or s.get("reacting") else 0.23)),
                (-0.62 if cat else -0.85) + sway * (0.12 if cat else 0.08) - i * 0.04,
            )
        if not cat:
            self.add_rot("ear_l", x=math.sin(phase) * 0.11 * gait)
            self.add_rot("ear_r", x=-math.sin(phase) * 0.11 * gait)

        if lift:
            pose = s.get("lift_pose") or ("fall" if s.get("falling") else "dangle")
            is_fall = pose in ("fall", "fall_left", "fall_right")
            is_held = pose in ("held", "held_left", "held_right")
            is_grab = pose == "grab"
            is_lift = pose in ("lift", "lift_left", "lift_right")
            is_rise = pose in ("rise", "rise_left", "rise_right")
            side = -1 if pose.endswith("_left") else (1 if pose.endswith("_right") else 0)
            held = is_held
            progress = clamp(float(s.get("lift_progress", 1.0)), 0.0, 1.0)
            sway = math.sin(t * (4.2 if held else 1.7))
            # Presa per la collottola: prima il corpo è quasi orizzontale,
            # poi si raddrizza e infine penzola. In braccio resta raccolto;
            # la caduta è una posa distinta.
            if is_fall:
                body_angle = -0.10 + side * 0.10
            elif held:
                body_angle = 0.58 + side * 0.13
            elif is_grab:
                body_angle = 0.08 + 0.22 * progress
            elif is_lift:
                body_angle = 0.28 + 0.45 * progress
            elif is_rise:
                body_angle = 0.78 + 0.48 * progress
            else:
                body_angle = 1.50 + side * 0.14
            root.r = (
                root.r[0],
                root.r[1] + sway * (0.035 if held else 0.075) + side * 0.16,
                body_angle,
            )
            root.p = (
                root.p[0],
                root.p[1] + (0.16 if (is_grab or is_lift or is_rise) else 0.08),
                root.p[2],
            )
            self.rot(
                "spine",
                0,
                0,
                -0.08 if held else (-0.15 if (is_grab or is_lift or is_rise) else -0.05),
            )
            scruff_hang = not (is_fall or held or is_grab or is_lift or is_rise)
            if scruff_hang:
                # Il cucciolo è davvero sospeso per la collottola: il collo
                # cede sotto il peso e le zampe scendono lungo il corpo.
                self.rot("neck", 0, 0, -1.35)
                self.rot("head", 0, gaze * 0.16, -0.10)
                head = self.b("head")
                head.p = (head.p[0], -0.55, head.p[2])
                for name, angle in (("ear_l", 2.20), ("ear_r", -2.20)):
                    ear = self.b(name)
                    ear.p = (ear.p[0], 0.15, ear.p[2])
                    self.rot(name, 0, 0, angle)
            else:
                self.rot("neck", 0, 0, 0)
                self.rot(
                    "head",
                    0,
                    gaze * 0.22,
                    0.18 if held else (-0.10 if is_fall else (0.28 if is_grab else 0.12)),
                )
            if is_grab:
                # Presa appena accennata: il corpo è ancora quasi orizzontale.
                self.rot("front_l", 0, 0, -0.42)
                self.rot("front_r", 0, 0, -0.30)
                self.rot("fore_l", 0, 0, -0.36)
                self.rot("fore_r", 0, 0, -0.28)
                self.rot("hind_l", 0, 0, -0.20)
                self.rot("hind_r", 0, 0, -0.32)
                self.rot("shin_l", 0, 0, -0.18)
                self.rot("shin_r", 0, 0, -0.24)
            elif is_lift or is_rise:
                # Appena staccato da terra: le zampe lasciano il pavimento,
                # poi si raccolgono mentre il corpo si raddrizza.
                reach = (0.55 + 0.45 * progress) if is_lift else (0.82 + 0.35 * progress)
                self.rot("front_l", 0, 0, -0.25 - reach * 0.75)
                self.rot("front_r", 0, 0, -0.15 - reach * 0.75)
                self.rot("fore_l", 0, 0, -0.55 - reach * 0.35)
                self.rot("fore_r", 0, 0, -0.45 - reach * 0.35)
                self.rot("hind_l", 0, 0, -0.40 - reach * 0.35)
                self.rot("hind_r", 0, 0, -0.52 - reach * 0.35)
                self.rot("shin_l", 0, 0, -0.35 - reach * 0.30)
                self.rot("shin_r", 0, 0, -0.42 - reach * 0.30)
            elif is_fall:
                # Riflesso di raddrizzamento: zampe aperte verso il basso.
                self.rot("front_l", 0, 0, 0.30 + side * 0.12)
                self.rot("front_r", 0, 0, 0.22 + side * 0.12)
                self.rot("fore_l", 0, 0, 0.18)
                self.rot("fore_r", 0, 0, 0.12)
                self.rot("hind_l", 0, 0, -0.28 + side * 0.10)
                self.rot("hind_r", 0, 0, -0.36 + side * 0.10)
                self.rot("shin_l", 0, 0, -0.30)
                self.rot("shin_r", 0, 0, -0.24)
                self.add_rot("ear_l", z=0.28)
                self.add_rot("ear_r", z=-0.28)
            elif held:
                # In braccio: zampe raccolte, non rigide come nel penzolamento.
                self.rot("front_l", 0, 0, -0.72 + sway * 0.05 - side * 0.10)
                self.rot("front_r", 0, 0, -0.62 - sway * 0.05 - side * 0.10)
                self.rot("fore_l", 0, 0, -0.78)
                self.rot("fore_r", 0, 0, -0.70)
                self.rot("hind_l", 0, 0, -0.92 + side * 0.08)
                self.rot("hind_r", 0, 0, -1.02 + side * 0.08)
                self.rot("shin_l", 0, 0, -0.50)
                self.rot("shin_r", 0, 0, -0.42)
                root.p = (root.p[0], root.p[1] + abs(math.sin(t * 5.2)) * 0.035, root.p[2])
            else:
                # Penzolamento dalla collottola: gli arti seguono la gravità
                # lungo il dorso, non restano aperti come su un tavolo.
                self.rot("front_l", 0, 0, -1.22 + sway * 0.07 - side * 0.10)
                self.rot("front_r", 0, 0, -1.12 - sway * 0.07 - side * 0.10)
                self.rot("fore_l", 0, 0, -0.20)
                self.rot("fore_r", 0, 0, -0.30)
                self.rot("hind_l", 0, 0, -1.36 + sway * 0.06 + side * 0.08)
                self.rot("hind_r", 0, 0, -1.46 - sway * 0.06 + side * 0.08)
                self.rot("shin_l", 0, 0, 0.22)
                self.rot("shin_r", 0, 0, 0.16)
            for i in range(4):
                if self.b(f"tail_{i}"):
                    self.add_rot(
                        f"tail_{i}",
                        y=math.sin(t * (4.4 if held else 2.0) + i)
                        * (0.30 if held and not cat else 0.10),
                        z=(-0.10 if held else -0.20) - i * 0.045 + side * 0.06,
                    )
        elif action == "sleep" or s.get("sleeping"):
            root.p = (root.p[0], -0.43, root.p[2])
            self.rot("spine", 0, 0, 0.08)
            self.rot("head", 0, 0, -0.48)
            for name in names:
                self.rot(name, 0, 0, 0.86 if name.startswith("front") else -0.58)
                lower = name.replace("front", "fore").replace("hind", "shin")
                self.rot(lower, 0, 0, -1.25)
            for i in range(4):
                if self.b(f"tail_{i}"):
                    self.rot(f"tail_{i}", 0, 0, -0.20 - i * 0.10)
            self.do_blink(0, 4.49)
        elif action == "groom":
            self.rot("head", 0.12, 0.15, -0.62)
            self.rot("front_l", 0, 0, -1.25)
            self.rot("fore_l", 0, 0, -0.75)
            self.rot("front_r", 0, 0, 0.10)
            root.p = (root.p[0], -0.12, root.p[2])
        elif action == "dance":
            root.r = (root.r[0], base_yaw + math.sin(t * 3.4) * 0.42, root.r[2])
            root.p = (root.p[0], abs(math.sin(t * 4.2)) * 0.15, root.p[2])
            self.rot("front_l", 0, 0, 0.60 + math.sin(t * 4.2) * 0.30)
            self.rot("front_r", 0, 0, 0.60 - math.sin(t * 4.2) * 0.30)
            self.rot("head", 0, 0, math.sin(t * 4.2) * 0.14)
        elif action in ("jump", "rear"):
            root.r = (root.r[0], root.r[1], -0.52)
            root.p = (root.p[0], 0.16 + abs(math.sin(t * 4.0)) * 0.10, root.p[2])
            self.rot("front_l", 0, 0, 0.88)
            self.rot("front_r", 0, 0, 0.75)
            self.rot("fore_l", 0, 0, -0.55)
            self.rot("fore_r", 0, 0, -0.42)
            self.rot("head", 0, 0, 0.22)
        elif action == "think":
            self.rot("head", 0.10, gaze * 0.30, 0.18)
            self.add_rot("ear_l", z=0.18 if cat else 0.08)
            root.p = (root.p[0], -0.04, root.p[2])
        elif s.get("happy") or s.get("reacting"):
            root.p = (
                root.p[0],
                root.p[1] + abs(math.sin(t * 6.0)) * (0.055 if cat else 0.085),
                root.p[2],
            )
            self.rot("head", 0, 0, 0.10)

    def world_matrices(self) -> Dict[str, List[float]]:
        out: Dict[str, List[float]] = {}

        def walk(name: str, parent: List[float]):
            b = self.bones[name]
            local = compose(b.p, b.r)
            world = multiply(parent, local)
            out[name] = world
            for child in b.children:
                walk(child, world)

        walk(self.root.name, identity())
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
