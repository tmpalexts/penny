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
        sprites = json.loads(re.search(
            r"const SPRITE_DATA = Object\.fromEntries\(\s*(\[.*?\])\.map",
            self.index, re.S,
        ).group(1))
        sounds = json.loads(re.search(
            r"const AUDIO_DATA = Object\.fromEntries\(\s*(\[.*?\])\.map",
            self.index, re.S,
        ).group(1))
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
        for name in ("nina_dangle", "buddy_dangle", "penny_dangle",
                     "nina_sad", "buddy_sad", "penny_sad"):
            self.assertIn(f'"{name}"', self.index)
            self.assertEqual(len(list((DOCS / "assets" / "sprites").glob(name + ".*"))), 1)
        for pet in ("nina", "buddy", "penny"):
            for pose in ("grab", "lift", "lift_left", "lift_right",
                         "rise", "rise_left", "rise_right", "dangle",
                         "dangle_left", "dangle_right", "held", "held_left",
                         "held_right", "fall", "fall_left", "fall_right"):
                self.assertIn(f'"{pet}_{pose}"', self.index)
                self.assertEqual(
                    len(list((DOCS / "assets" / "sprites").glob(
                        f"{pet}_{pose}.*"))), 1)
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
        result = subprocess.run(["node", str(script)], cwd=ROOT,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("web rig3d ok", result.stdout)

    def test_sollevamento_e_trascinamento_reali(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js non disponibile")
        script = ROOT / "tests" / "web_motion_smoke.js"
        result = subprocess.run(
            [node, str(script)], capture_output=True, text=True, timeout=30
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("web motion ok", result.stdout)

    def test_compagnia_gentile_senza_telemetria(self):
        for element in ("wellPanel", "wellCheckin", "wellBreathe", "wellFocus",
                        "wellGratitude", "wellMemories", "toggleFamily"):
            self.assertIn(element, self.index)
        self.assertIn("Niente obiettivi, classifiche o serie", self.index)
        self.assertNotIn("google-analytics", self.index.lower())
        self.assertNotIn("googletagmanager", self.index.lower())

    def test_video_non_scaricato_alla_apertura(self):
        self.assertIn('preload="none"', self.pocket)
        self.assertNotIn("autoplay", self.pocket)


if __name__ == "__main__":
    unittest.main()