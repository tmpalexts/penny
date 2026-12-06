"""Controlli della build GitHub Pages: file, asset, niente base64 o link rotti."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


class SiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = (DOCS / "index.html").read_text(encoding="utf-8")
        cls.pocket = (DOCS / "pocket.html").read_text(encoding="utf-8")

    def test_pagine_e_asset_principali_esistono(self):
        for name in ("index.html", "pocket.html", "404.html", ".nojekyll"):
            self.assertTrue((DOCS / name).exists(), name)
        for folder in ("sprites", "sounds", "portraits"):
            self.assertTrue((DOCS / "assets" / folder).is_dir(), folder)

    def test_demo_principale_e_statica(self):
        self.assertIn('<html lang="it" data-static="true">', self.index)
        self.assertIn("const STATIC_WEB =", self.index)
        self.assertIn("const OFF = loadOff();", self.index)
        self.assertIn("function saveOff()", self.index)
        self.assertIn("if (STATIC_WEB) return offlineApi(path, body);", self.index)
        self.assertNotIn("data:image/png;base64", self.index)
        self.assertNotIn("data:image/jpeg;base64", self.index)
        self.assertNotIn("data:audio", self.index)

    def test_tutti_gli_asset_referenziati_esistono(self):
        for page in (self.index, self.pocket):
            refs = re.findall(r'(?:src|href)="([^"]+)"', page)
            for ref in refs:
                if ref.startswith(("http://", "https://", "#", "mailto:")):
                    continue
                self.assertTrue((DOCS / ref).exists(), ref)

    def test_elenchi_asset_js_validi(self):
        sprites = json.loads(
            re.search(
                r"const SPRITE_DATA = Object\.fromEntries\(\s*(\[.*?\])\.map",
                self.index,
                re.S,
            ).group(1)
        )
        sounds = json.loads(
            re.search(
                r"const AUDIO_DATA = Object\.fromEntries\(\s*(\[.*?\])\.map",
                self.index,
                re.S,
            ).group(1)
        )
        self.assertEqual(len(sprites), 77)
        self.assertEqual(len(sounds), 0)
        for name in sprites:
            matches = list((DOCS / "assets" / "sprites").glob(name + ".*"))
            self.assertEqual(len(matches), 1, name)
        for name in sounds:
            self.assertTrue((DOCS / "assets" / "sounds" / f"{name}.wav").exists())

    def test_javascript_senza_errori_di_sintassi(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js non disponibile")
        scripts = re.findall(r"<script>(.*?)</script>", self.index, re.S)
        self.assertTrue(scripts)
        with tempfile.TemporaryDirectory() as tmp:
            for i, script in enumerate(scripts):
                path = Path(tmp) / f"script-{i}.js"
                path.write_text(script, encoding="utf-8")
                result = subprocess.run(
                    [node, "--check", str(path)], capture_output=True, text=True
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_pose_sollevamento_e_fallback_sicuro(self):
        for name in (
            "nina_dangle",
            "buddy_dangle",
            "penny_dangle",
            "nina_sad",
            "buddy_sad",
            "penny_sad",
        ):
            self.assertIn(f'"{name}"', self.index)
            self.assertEqual(len(list((DOCS / "assets" / "sprites").glob(name + ".*"))), 1)
        for pet in ("nina", "buddy", "penny"):
            for pose in (
                "grab",
                "lift",
                "lift_left",
                "lift_right",
                "rise",
                "rise_left",
                "rise_right",
                "dangle",
                "dangle_left",
                "dangle_right",
                "held",
                "held_left",
                "held_right",
                "fall",
                "fall_left",
                "fall_right",
            ):
                self.assertIn(f'"{pet}_{pose}"', self.index)
                self.assertEqual(
                    len(list((DOCS / "assets" / "sprites").glob(f"{pet}_{pose}.*"))), 1
                )
        self.assertIn("currentLiftPose", self.index)
        self.assertIn("lift_pose", self.index)
        self.assertIn("dragTargetLift > liftY + 10", self.index)
        self.assertIn("#pet.rig3d.lifted #petInner { animation: none; }", self.index)
        self.assertNotIn('"/sprite/" + n + ".png"', self.index)
        self.assertIn("const SAFE_SPRITE", self.index)
        self.assertIn('addEventListener("error", () => {', self.index)
        self.assertIn("prefers-reduced-motion: reduce", self.index)

    def test_modello_3d_e_scheletro_senza_effetto_carta(self):
        self.assertIn("PennyRig3D", self.index)
        self.assertIn("uViewProj", self.index)
        self.assertIn("uCenter", self.index)
        self.assertIn("uScale", self.index)
        self.assertIn("buildModel", self.index)
        self.assertIn("applyPose", self.index)
        self.assertIn('id="pet3d"', self.index)
        self.assertNotIn("perspective(700px) rotateY", self.index)
        self.assertNotIn("/*__RIG3D_MODEL__*/", self.index)

    def test_texture_originale_e_collottola(self):
        for name in (
            "rig_buddy_body",
            "rig_buddy_head",
            "rig_buddy_ear",
            "rig_buddy_leg_fu",
            "rig_buddy_leg_fl",
            "rig_buddy_leg_hu",
            "rig_buddy_leg_hl",
            "rig_buddy_tail_base",
            "rig_buddy_tail_tip",
            "rig_nina_body",
            "rig_nina_head",
            "penny_idle",
            "buddy_idle",
            "buddy_dangle",
            "buddy_sad",
            "nina_idle",
            "nina_dangle",
            "nina_rear",
        ):
            self.assertTrue((DOCS / "assets" / "textures" / f"{name}.png").exists(), name)
        self.assertIn('const RIG_TEXTURE_BASE = "assets/textures";', self.index)
        self.assertIn("uUVRect", self.index)
        self.assertIn("uTexStrength", self.index)
        self.assertIn("uFur", self.index)
        self.assertIn("texture2D(uTexture, vUV)", self.index)
        self.assertIn("texel.a", self.index)
        self.assertIn("UNPACK_FLIP_Y_WEBGL", self.index)
        self.assertIn("1.0 - uUVRect.y - uUVRect.w", self.index)
        self.assertIn("POSE_SKINS", self.index)
        self.assertIn("SKIN_DETAIL_BONES", self.index)
        self.assertIn('dangle: "buddy_dangle"', self.index)
        self.assertIn('angry: "buddy_sad"', self.index)
        self.assertIn("scruff", self.index)
        self.assertIn(" Presa per la collottola", self.index)
        build_poses = (ROOT / "tools" / "build_poses.py").read_text(encoding="utf-8")
        self.assertIn('originali = {("buddy", "dangle"), ("nina", "dangle")}', build_poses)
        self.assertIn('rot(model, "ear_l", 0, 0, 2.20)', self.index)
        self.assertIn('rot(model, "ear_r", 0, 0, -2.20)', self.index)
        self.assertIn('B(model, "head").p[1] = -0.55', self.index)

    def test_audio_solo_al_passaggio_e_senza_campanella(self):
        self.assertIn("function hoverMelody()", self.index)
        self.assertIn('addEventListener("pointerenter", hoverMelody)', self.index)
        self.assertIn("HOVER_COOLDOWN", self.index)
        self.assertNotIn("playSnd", self.index)
        self.assertNotIn("chime", self.index.lower())
        self.assertNotIn("new Audio(", self.index)
        self.assertEqual(list((DOCS / "assets" / "sounds").glob("*.wav")), [])

    def test_renderer_3d_web_con_contesto_grafico_finto(self):
        script = ROOT / "tests" / "web_rig3d_smoke.js"
        result = subprocess.run(
            ["node", str(script)], cwd=ROOT, capture_output=True, text=True, timeout=30
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("web rig3d ok", result.stdout)

    def test_sollevamento_e_trascinamento_reali(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js non disponibile")
        script = ROOT / "tests" / "web_motion_smoke.js"
        result = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("web motion ok", result.stdout)

    def test_compagnia_gentile_senza_telemetria(self):
        for element in (
            "wellPanel",
            "wellCheckin",
            "wellBreathe",
            "wellFocus",
            "wellGratitude",
            "wellMemories",
            "toggleFamily",
        ):
            self.assertIn(element, self.index)
        self.assertIn("Niente obiettivi, classifiche o serie", self.index)
        self.assertNotIn("google-analytics", self.index.lower())
        self.assertNotIn("googletagmanager", self.index.lower())

    def test_video_non_scaricato_alla_apertura(self):
        self.assertIn('preload="none"', self.pocket)
        self.assertNotIn("autoplay", self.pocket)


if __name__ == "__main__":
    unittest.main()
