import base64
import json
import math
import os
import re
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "penny"))
sys.path.insert(0, str(ROOT / "tools"))

from original_sources import original_name  # noqa: E402

from penny.hover_audio import NOTES, synthesize_melody  # noqa: E402
from penny.rig3d_core import (  # noqa: E402
    Model3D,
    look_at,
    state_asset_for,
    transform_point,
)


class Rig3DModelTests(unittest.TestCase):
    def test_modelli_condivisi_hanno_scheletro_gerarchico(self):
        expected = {"nina": 34, "buddy": 33, "penny": 18}
        for who, count in expected.items():
            model = Model3D.load(who)
            self.assertEqual(len(model.bones), count)
            self.assertIsNone(model.root.parent)
            for bone in model.bones.values():
                if bone.parent is not None:
                    self.assertIn(bone.parent, model.bones)
                    self.assertIn(bone.name, model.bones[bone.parent].children)
            self.assertIn("head", model.bones)
            if who != "penny":
                self.assertIn("scruff", model.bones)

    def test_pelle_originale_e_punto_di_presa(self):
        assets = Path(__file__).resolve().parents[1] / "penny" / "penny" / "characters" / "assets"
        for who, minimum in (("nina", 20), ("buddy", 19), ("penny", 8)):
            model = Model3D.load(who)
            textured = [b for b in model.bones.values() if b.texture]
            self.assertGreaterEqual(len(textured), minimum)
            for bone in textured:
                desc = bone.texture
                self.assertTrue(
                    (assets / (desc["source"] + ".png")).exists(),
                    f"{who}/{bone.name}: {desc['source']}",
                )
                self.assertEqual(len(desc["rect"]), 4)
                self.assertLess(desc["rect"][0], desc["rect"][2])
                self.assertLess(desc["rect"][1], desc["rect"][3])
            if who != "penny":
                furry = [b for b in textured if b.texture.get("fur", 0) > 0]
                self.assertGreaterEqual(len(furry), 15)

    def test_pose_personalizzate_e_niente_piano_che_sparisce(self):
        for who in ("nina", "buddy", "penny"):
            model = Model3D.load(who)
            model.apply({"time": 0, "yaw": -0.25, "action": "idle"})
            idle = {n: (b.p, b.r) for n, b in model.bones.items()}
            model.apply({"time": 800, "yaw": 1.1, "moving": True, "speed": 95, "action": "walk"})
            walk = {n: (b.p, b.r) for n, b in model.bones.items()}
            self.assertNotEqual(idle, walk)
            model.apply({"time": 1200, "yaw": 0.4, "lifting": True, "action": "held"})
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
            model.apply(
                {
                    "time": 1200,
                    "yaw": -0.25,
                    "lifting": True,
                    "lift_pose": "dangle",
                    "lift_progress": 1.0,
                }
            )
            worlds = model.world_matrices()
            head = transform_point(worlds["head"], (0, 0, 0))
            scruff = transform_point(worlds["scruff"], (0, 0, 0))
            paws = [
                transform_point(worlds[name], (0, 0, 0))
                for name in ("front_l_paw", "front_r_paw", "hind_l_paw", "hind_r_paw")
            ]
            root = transform_point(worlds["root"], (0, 0, 0))
            self.assertGreater(head[1] - root[1], 0.9)
            self.assertGreater(head[1], scruff[1])
            self.assertLess(abs(model.root.r[2]), 0.5)
            self.assertLess(model.bones["ear_l"].r[2], 0)
            self.assertGreater(model.bones["ear_r"].r[2], 0)
            self.assertLess(model.bones["head"].r[2], -0.3)
            self.assertTrue(all(p[1] < scruff[1] for p in paws))
            dangle = {n: b.r for n, b in model.bones.items()}
            model.apply(
                {
                    "time": 1200,
                    "yaw": -0.25,
                    "lifting": True,
                    "lift_pose": "held",
                    "lift_progress": 1.0,
                    "happy": True,
                    "reacting": True,
                }
            )
            held = {n: b.r for n, b in model.bones.items()}
            self.assertNotEqual(dangle, held)
            self.assertLess(abs(model.root.r[2]), 0.5)
            model.apply(
                {"time": 1200, "yaw": -0.25, "lifting": True, "lift_pose": "fall", "falling": True}
            )
            self.assertLess(abs(model.root.r[2]), 0.3)
            model.apply(
                {
                    "time": 1200,
                    "yaw": -0.25,
                    "lifting": True,
                    "lift_pose": "rise",
                    "lift_progress": 0.6,
                }
            )
            self.assertNotEqual(dangle, {n: b.r for n, b in model.bones.items()})
            rise = {n: b.r for n, b in model.bones.items()}
            model.apply(
                {
                    "time": 1200,
                    "yaw": -0.25,
                    "lifting": True,
                    "lift_pose": "fall_left",
                    "falling": True,
                }
            )
            left = {n: b.r for n, b in model.bones.items()}
            model.apply(
                {
                    "time": 1200,
                    "yaw": -0.25,
                    "lifting": True,
                    "lift_pose": "fall_right",
                    "falling": True,
                }
            )
            right = {n: b.r for n, b in model.bones.items()}
            self.assertNotEqual(left, right)
            self.assertNotEqual(dangle, rise)

    def test_nina_e_buddy_non_hanno_la_stessa_camminata(self):
        states = {"time": 1450, "moving": True, "speed": 90, "action": "walk"}
        nina = Model3D.load("nina").apply(states)
        buddy = Model3D.load("buddy").apply(states)
        self.assertNotEqual(nina.bones["head"].r, buddy.bones["head"].r)
        self.assertNotEqual(nina.bones["tail_1"].r, buddy.bones["tail_1"].r)

    def test_penny_resta_bipede_anche_camminando(self):
        model = Model3D.load("penny")
        self.assertTrue(model.kind.endswith("pen"))
        model.apply({"time": 800, "yaw": -0.25, "moving": True, "speed": 90, "action": "walk"})
        # Il pinguino non deve usare la camminata quadrupede degli altri pet.
        self.assertAlmostEqual(model.root.r[2], 0.0, places=5)
        self.assertLess(abs(model.root.p[1]), 0.2)
        self.assertNotEqual(model.bones["arm_l"].r, model.bones["arm_r"].r)
        self.assertTrue(all(math.isfinite(v) for v in model.root.p + model.root.r))

    def test_camera_guarda_il_modello_da_davanti(self):
        view = look_at((3.4, 2.5, 6.3), (0, 1.2, 0))
        center = transform_point(view, (0, 1.2, 0))
        self.assertLess(center[2], 0)  # davanti alla camera OpenGL

    def test_attivazione_idle_tardiva_e_svolta_verso_il_retro(self):
        """Il software e il web seguono la stessa regola di attivazione:
        la mesh di riposo arriva anche dopo il bundle, e ``turning`` non
        sostituisce la camminata con la posa rear prima del dovuto."""
        for who in ("nina", "buddy", "penny"):
            self.assertEqual(
                state_asset_for(who, {"action": "idle", "turning": True}),
                "base",
            )
            offset = 0.7 if who == "penny" else (0.3 if who == "nina" else 1.8)
            blink_time = (4.49 - offset) * 1000
            self.assertEqual(
                state_asset_for(who, {"action": "idle", "time": blink_time}),
                "blink",
            )
            self.assertEqual(
                state_asset_for(
                    who,
                    {"action": "idle", "time": blink_time, "happy": True},
                ),
                "happy",
            )
            walking = {
                "action": "walk",
                "moving": True,
                "turning": True,
                "walk_frame": 1,
            }
            self.assertEqual(state_asset_for(who, walking), "walk2")
            self.assertEqual(
                state_asset_for(who, {"action": "rear", "turning": False}),
                "rear",
            )
            for action in ("laugh", "dance", "belly"):
                self.assertEqual(state_asset_for(who, {"action": action}), action)

    def test_ogni_mesh_pubblicata_e_un_volume_chiuso_non_una_tavola(self):
        folder = (
            Path(__file__).resolve().parents[1]
            / "penny"
            / "penny"
            / "characters"
            / "assets"
            / "models3d"
        )
        files = sorted(folder.glob("*.p3d"))
        self.assertGreaterEqual(len(files), 46)
        for path in files:
            raw = path.read_bytes()
            self.assertEqual(raw[:4], b"P3D1", path.name)
            header_len = struct.unpack_from("<I", raw, 4)[0]
            header = json.loads(raw[8 : 8 + header_len].decode("utf-8"))
            count = int(header["vertices"])
            # Gli indici P3D sono a 16 bit: una mesh più densa verrebbe
            # scritta con indici avvolti e quindi corrotta.
            self.assertLessEqual(count, 65535, path.name)
            values = struct.unpack_from("<%df" % (count * 3), raw, 8 + header_len)
            xyz = [values[i : i + 3] for i in range(0, len(values), 3)]
            extents = [max(p[axis] for p in xyz) - min(p[axis] for p in xyz) for axis in range(3)]
            self.assertTrue(header.get("watertight"), path.name)
            self.assertTrue(header.get("orthographic_uvs"), path.name)
            self.assertTrue(all(math.isfinite(v) for p in xyz for v in p), path.name)
            self.assertGreater(extents[0], 0.05, path.name)
            # X è la profondità dello scheletro: una lamina avrebbe
            # extents[0] quasi nullo e non potrebbe voltarsi davvero.
            width = extents[1]
            self.assertGreater(extents[0] / width, 0.05, path.name)
            # Il laterale deve avere una sagoma propria, non solo due
            # texture opposte su una lamina.
            self.assertGreater(width, 0.05, path.name)


class OriginalArtTests(unittest.TestCase):
    def test_stati_nuovi_usano_una_tavola_canonica_esistente(self):
        expected = {
            ("nina", "laugh"): "nina_happy",
            ("nina", "dance"): "nina_happy",
            ("nina", "angry"): "nina_thinking",
            ("buddy", "laugh"): "buddy_happy",
            ("buddy", "dance"): "buddy_play",
            ("buddy", "angry"): "buddy_thinking",
            ("penny", "laugh"): "penny_happy",
            ("penny", "dance"): "penny_happy",
            ("penny", "angry"): "penny_thinking",
            ("penny", "belly"): "penny_happy",
        }
        originals = ROOT / "penny" / "penny" / "characters" / "assets" / "original"
        for (who, state), source in expected.items():
            self.assertEqual(original_name(who, state), source)
            self.assertTrue((originals / f"{source}.png").is_file(), source)

    def test_tavole_generate_difettose_non_sono_piu_sorgenti(self):
        originals = ROOT / "penny" / "penny" / "characters" / "assets" / "original"
        for who in ("nina", "buddy", "penny"):
            for state in ("angry", "laugh", "dance", "belly"):
                self.assertFalse((originals / f"{who}_{state}.png").exists())
        assets = originals.parent
        # Nina ora ha una clip di gioco propria: il suo sprite è una resa
        # del modello fornito, non una vecchia tavola generata.
        self.assertTrue((assets / "nina_play.png").is_file())
        self.assertFalse((assets / "penny_play.png").exists())

    def test_mesh_dichiara_la_tavola_originale_usata(self):
        folder = ROOT / "penny" / "penny" / "characters" / "assets" / "models3d"
        files = sorted(folder.glob("*.p3d"))
        self.assertGreaterEqual(len(files), 46)
        for path in files:
            raw = path.read_bytes()
            header_len = struct.unpack_from("<I", raw, 4)[0]
            header = json.loads(raw[8 : 8 + header_len].decode("utf-8"))
            who = header["who"]
            state = header["state"]
            if header.get("geometry") == "provided_gltf_rig":
                source = ROOT / header["source_model"]
                self.assertTrue(source.is_file(), path.name)
                self.assertEqual(source.name, f"{who.capitalize()}_corpo_coda.glb")
                self.assertTrue(header["source_clip"].startswith(who.capitalize() + "_"))
                self.assertEqual(header["material"], "vertex_colors")
                self.assertTrue(header["vertex_colors"], path.name)
                self.assertTrue(header["static_pose"], path.name)
                self.assertFalse(header["source_image"], path.name)
            else:
                self.assertEqual(header["original_source"], original_name(who, state), path.name)
                self.assertTrue(
                    (folder.parent / "original" / f"{header['original_source']}.png").is_file(),
                    path.name,
                )

    def test_stati_senza_tavola_usano_esattamente_la_posa_di_riserva(self):
        assets = ROOT / "penny" / "penny" / "characters" / "assets"
        pairs = [
            ("penny_laugh", "penny_happy"),
            ("penny_dance", "penny_happy"),
            ("penny_angry", "penny_thinking"),
            ("penny_belly", "penny_happy"),
            ("penny_walk1", "penny_idle"),
            ("penny_walk2", "penny_idle"),
            ("penny_walk3", "penny_idle"),
            ("penny_rear", "penny_idle"),
        ]
        for generated, original in pairs:
            self.assertEqual(
                (assets / f"{generated}.png").read_bytes(),
                (assets / f"{original}.png").read_bytes(),
                generated,
            )

    def test_nina_e_buddy_usano_davvero_i_modelli_forniti(self):
        folder = ROOT / "penny" / "penny" / "characters" / "assets" / "models3d"
        for who in ("nina", "buddy"):
            seen = []
            for state in (
                "base",
                "blink",
                "happy",
                "sad",
                "thinking",
                "sleep",
                "walk1",
                "walk2",
                "walk3",
                "groom",
                "rear",
                "play",
                "dangle",
                "angry",
                "laugh",
                "dance",
                "belly",
            ):
                raw = (folder / f"{who}_{state}.p3d").read_bytes()
                header_len = struct.unpack_from("<I", raw, 4)[0]
                header = json.loads(raw[8 : 8 + header_len].decode("utf-8"))
                self.assertEqual(header["geometry"], "provided_gltf_rig")
                self.assertTrue(header["vertex_colors"])
                self.assertTrue(header["static_pose"])
                seen.append(header["source_clip"])
            self.assertIn(f"{who.capitalize()}_Idle", seen)
            self.assertIn(f"{who.capitalize()}_Walk", seen)
            self.assertIn(f"{who.capitalize()}_Dance_bozza", seen)
            blink = folder / f"{who}_blink.p3d"
            base = folder / f"{who}_base.p3d"
            self.assertNotEqual(blink.read_bytes(), base.read_bytes())
            # Gli stati non sono più copie della stessa tavola 2D.
            assets = folder.parent
            self.assertNotEqual(
                (assets / f"{who}_laugh.png").read_bytes(),
                (assets / f"{who}_happy.png").read_bytes(),
            )

    def test_sito_pubblica_gli_stessi_pixel_e_i_ritratti_originali(self):
        motion = (ROOT / "penny" / "motion.html").read_text(encoding="utf-8")
        match = re.search(
            r"const SPRITE_DATA = Object\.fromEntries\(\s*(\[.*?\])\s*\.map",
            motion,
            re.S,
        )
        self.assertIsNotNone(match)
        names = json.loads(match.group(1))
        for name in names:
            source = ROOT / "penny" / "penny" / "characters" / "assets" / f"{name}.png"
            published = ROOT / "docs" / "assets" / "sprites" / f"{name}.png"
            self.assertEqual(source.read_bytes(), published.read_bytes(), name)

        demo = (ROOT / "penny" / "demo.html").read_text(encoding="utf-8")
        portraits = json.loads(re.search(r"var PORTRAITS = (\{.*?\});", demo, re.S).group(1))
        for pet, moods in portraits.items():
            for mood, uri in moods.items():
                raw = base64.b64decode(uri.split(",", 1)[1])
                published = ROOT / "docs" / "assets" / "portraits" / f"{pet}_{mood}.jpg"
                self.assertEqual(raw, published.read_bytes(), f"{pet}/{mood}")

    def test_penny_non_viene_allargato(self):
        # La tavola grezza è alta e stretta: il vecchio ripristino la
        # portava a 145x340 e deformava tutto il personaggio.
        path = ROOT / "penny" / "penny" / "characters" / "assets" / "original" / "penny_idle.png"
        header = path.read_bytes()[:24]
        width, height = struct.unpack(">II", header[16:24])
        self.assertEqual((width, height), (73, 340))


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
        app = (Path(root) / "penny" / "penny" / "app.py").read_text(encoding="utf-8")
        self.assertNotIn("_play_sfx", app)
        self.assertNotIn("chime", app.lower())
        self.assertNotIn("QSoundEffect", app)
        self.assertIn("Rig3DView", app)
        self.assertIn("def on_pet_hover", app)
        self.assertIn("self._drag_pos = QPoint(self.width() // 2, 12)", app)
        chat = (Path(root) / "penny" / "penny" / "chatpanel.py").read_text(encoding="utf-8")
        self.assertIn("https://duck.ai/", chat)


if __name__ == "__main__":
    unittest.main()
