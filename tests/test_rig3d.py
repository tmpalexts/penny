import math
import os
import tempfile
import unittest
import wave
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "penny"))

from penny.hover_audio import NOTES, synthesize_melody
from penny.rig3d_core import Model3D, look_at, transform_point


class Rig3DModelTests(unittest.TestCase):
    def test_modelli_condivisi_hanno_scheletro_gerarchico(self):
        expected = {"nina": 33, "buddy": 32, "penny": 18}
        for who, count in expected.items():
            model = Model3D.load(who)
            self.assertEqual(len(model.bones), count)
            self.assertIsNone(model.root.parent)
            for bone in model.bones.values():
                if bone.parent is not None:
                    self.assertIn(bone.parent, model.bones)
                    self.assertIn(bone.name, model.bones[bone.parent].children)
            self.assertIn("head", model.bones)

    def test_pose_personalizzate_e_niente_piano_che_sparisce(self):
        for who in ("nina", "buddy", "penny"):
            model = Model3D.load(who)
            model.apply({"time": 0, "yaw": -0.25, "action": "idle"})
            idle = {n: (b.p, b.r) for n, b in model.bones.items()}
            model.apply({"time": 800, "yaw": 1.1, "moving": True,
                         "speed": 95, "action": "walk"})
            walk = {n: (b.p, b.r) for n, b in model.bones.items()}
            self.assertNotEqual(idle, walk)
            model.apply({"time": 1200, "yaw": 0.4, "lifting": True,
                         "action": "held"})
            self.assertTrue(model.last_pose["lift"])
            matrices = model.world_matrices()
            self.assertEqual(set(matrices), set(model.bones))
            for matrix in matrices.values():
                point = transform_point(matrix, (0.2, 0.3, 0.1))
                self.assertTrue(all(math.isfinite(v) for v in point))
            # Anche di profilo resta una profondità reale.
            xs = [transform_point(m, (0, 0, 0))[0] for m in matrices.values()]
            self.assertGreater(max(xs) - min(xs), 0.2)

    def test_penzolamento_verticale_e_pose_in_braccio_distinte(self):
        for who in ("nina", "buddy"):
            model = Model3D.load(who)
            model.apply({"time": 1200, "yaw": -0.25, "lifting": True,
                         "lift_pose": "dangle", "lift_progress": 1.0})
            worlds = model.world_matrices()
            head = transform_point(worlds["head"], (0, 0, 0))
            root = transform_point(worlds["root"], (0, 0, 0))
            self.assertGreater(head[1] - root[1], 0.9)
            self.assertGreater(model.root.r[2], 1.2)
            dangle = {n: b.r for n, b in model.bones.items()}
            model.apply({"time": 1200, "yaw": -0.25, "lifting": True,
                         "lift_pose": "held", "lift_progress": 1.0,
                         "happy": True, "reacting": True})
            held = {n: b.r for n, b in model.bones.items()}
            self.assertNotEqual(dangle, held)
            self.assertLess(model.root.r[2], 1.0)
            model.apply({"time": 1200, "yaw": -0.25, "lifting": True,
                         "lift_pose": "fall", "falling": True})
            self.assertLess(model.root.r[2], 0.3)
            model.apply({"time": 1200, "yaw": -0.25, "lifting": True,
                         "lift_pose": "rise", "lift_progress": 0.6})
            self.assertGreater(model.root.r[2], 0.7)
            rise = {n: b.r for n, b in model.bones.items()}
            model.apply({"time": 1200, "yaw": -0.25, "lifting": True,
                         "lift_pose": "fall_left", "falling": True})
            left = {n: b.r for n, b in model.bones.items()}
            model.apply({"time": 1200, "yaw": -0.25, "lifting": True,
                         "lift_pose": "fall_right", "falling": True})
            right = {n: b.r for n, b in model.bones.items()}
            self.assertNotEqual(left, right)
            self.assertNotEqual(dangle, rise)

    def test_nina_e_buddy_non_hanno_la_stessa_camminata(self):
        states = {"time": 1450, "moving": True, "speed": 90, "action": "walk"}
        nina = Model3D.load("nina").apply(states)
        buddy = Model3D.load("buddy").apply(states)
        self.assertNotEqual(nina.bones["head"].r, buddy.bones["head"].r)
        self.assertNotEqual(nina.bones["tail_1"].r, buddy.bones["tail_1"].r)

    def test_camera_guarda_il_modello_da_davanti(self):
        view = look_at((3.4, 2.5, 6.3), (0, 1.2, 0))
        center = transform_point(view, (0, 1.2, 0))
        self.assertLess(center[2], 0)  # davanti alla camera OpenGL


class HoverMelodyTests(unittest.TestCase):
    def test_melodie_brevi_e_diverse_senza_file_esterni(self):
        durations = []
        for kind in ("cat", "dog", "pen"):
            path = os.path.join(tempfile.mkdtemp(), kind + ".wav")
            synthesize_melody(kind, path)
            with wave.open(path, "rb") as wav:
                self.assertEqual(wav.getnchannels(), 1)
                self.assertEqual(wav.getsampwidth(), 2)
                duration = wav.getnframes() / wav.getframerate()
                durations.append(duration)
                self.assertGreater(duration, 0.8)
                self.assertLess(duration, 1.5)
        self.assertEqual(len(set(NOTES.values())), 3)

    def test_app_non_usa_piu_campanelli_o_versi_automatici(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        app = (Path(root) / "penny" / "penny" / "app.py").read_text(
            encoding="utf-8")
        self.assertNotIn("_play_sfx", app)
        self.assertNotIn("chime", app.lower())
        self.assertNotIn("QSoundEffect", app)
        self.assertIn("Rig3DView", app)
        self.assertIn("def on_pet_hover", app)
        chat = (Path(root) / "penny" / "penny" / "chatpanel.py").read_text(
            encoding="utf-8")
        self.assertIn("https://duck.ai/", chat)


if __name__ == "__main__":
    unittest.main()
