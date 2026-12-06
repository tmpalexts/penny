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
        self.assertNotIn("data:image", self.index)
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
        self.assertEqual(len(sprites), 26)
        self.assertEqual(len(sounds), 7)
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

    def test_video_non_scaricato_alla_apertura(self):
        self.assertIn('preload="none"', self.pocket)
        self.assertNotIn("autoplay", self.pocket)


if __name__ == "__main__":
    unittest.main()