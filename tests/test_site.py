"""Controlli della build GitHub Pages: file, asset, niente base64 o link rotti."""

from __future__ import annotations

import base64
import json
import re
import shutil
import struct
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
        self.assertEqual(len(sprites), 94)
        self.assertIn("nina_play", sprites)
        self.assertEqual(len(sounds), 0)
        for name in sprites:
            matches = list((DOCS / "assets" / "sprites").glob(name + ".*"))
            self.assertEqual(len(matches), 1, name)
        for name in sounds:
            self.assertTrue((DOCS / "assets" / "sounds" / f"{name}.wav").exists())

    def test_sprite_png_fedeli_ai_file_sorgente(self):
        """Il WebP rovina gli alfa nel browser: gli sprite restano PNG.

        Il confronto byte per byte impedisce sia conversioni lossy sia
        ricolorazioni/aloni introdotti da una nuova pipeline di build.
        """
        sprites = json.loads(
            re.search(
                r"const SPRITE_DATA = Object\.fromEntries\(\s*(\[.*?\])\.map",
                self.index,
                re.S,
            ).group(1)
        )
        self.assertEqual(len(sprites), 94)
        self.assertIn(".png", self.index)
        self.assertNotIn("assets/sprites/${n}.webp", self.index)
        source = ROOT / "penny" / "penny" / "characters" / "assets"
        built = DOCS / "assets" / "sprites"
        self.assertEqual(len(list(built.glob("*.webp"))), 0)
        for name in sprites:
            original = source / f"{name}.png"
            published = built / f"{name}.png"
            self.assertTrue(published.is_file(), published)
            self.assertEqual(published.read_bytes(), original.read_bytes(), name)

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

    def test_materiale_3d_continuo_e_collottola(self):
        # Il volume è 3D, ma la pelle resta quella originale disegnata: le
        # texture complete non vengono sostituite da materiali procedurali.
        # Nina e Buddy usano i materiali dei GLB forniti: il P3D non
        # referenzia più le vecchie pelli estratte dalle tavole.
        for name in ("p3d_white", "penny_blink_aligned"):
            self.assertTrue((DOCS / "assets" / "textures" / f"{name}.png").exists(), name)
        # Nina e Buddy chiudono gli occhi con la mesh ``blink``: le vecchie
        # palpebre 2D non devono restare pubblicate come texture orfane.
        for name in ("nina_blink_aligned", "buddy_blink_aligned"):
            self.assertFalse((DOCS / "assets" / "textures" / f"{name}.png").exists(), name)
        for name in (
            "nina_idle",
            "buddy_idle",
            "nina_dangle",
            "buddy_dangle",
        ):
            self.assertFalse((DOCS / "assets" / "textures" / f"{name}.png").exists(), name)
        # Penny conserva invece la pelle originale sul volume.
        for name in ("penny_idle", "penny_dangle"):
            self.assertTrue((DOCS / "assets" / "textures" / f"{name}.png").exists(), name)
        # Le vecchie pelli 2D per osso non fanno più parte del sito.
        for name in ("rig_nina_head", "rig_buddy_head"):
            self.assertFalse((DOCS / "assets" / "textures" / f"{name}.png").exists(), name)
        self.assertIn('const RIG_TEXTURE_BASE = "assets/textures";', self.index)
        self.assertIn("uUVRect", self.index)
        self.assertIn("uTexStrength", self.index)
        self.assertIn("uFur", self.index)
        self.assertIn("texture2D(uTexture,vUV)", self.index)
        self.assertIn("texel.a", self.index)
        self.assertIn("UNPACK_FLIP_Y_WEBGL", self.index)
        self.assertIn("1.0-uUVRect.y-uUVRect.w", self.index)
        self.assertIn("function skinAsset", self.index)
        self.assertIn("frontIndices", self.index)
        self.assertIn("backIndices", self.index)
        self.assertIn("scruff", self.index)
        self.assertIn(" Presa per la collottola", self.index)

        # Ogni stato usa la stessa mesh chiusa, non una tavola ritagliata.
        payload = {}
        bundle_re = (
            r"Object\.assign\(window\.PENNY_RIG3D_ASSET_DATA \|\| \{\}, "
            r"(\{.*\})\);"
        )
        for who in ("buddy", "nina", "penny"):
            bundle_path = DOCS / f"rig3d_assets_{who}.js"
            self.assertTrue(bundle_path.is_file(), bundle_path.name)
            bundle = bundle_path.read_text(encoding="utf-8")
            match = re.search(bundle_re, bundle)
            self.assertIsNotNone(match, bundle_path.name)
            part = json.loads(match.group(1))
            self.assertTrue(part)
            self.assertTrue(all(key.startswith(who + "_") for key in part))
            payload.update(part)
        self.assertFalse(
            (DOCS / "rig3d_assets.js").exists(), "il bundle completo non deve appesantire Pages"
        )
        for who in ("buddy", "nina", "penny"):
            for state in ("base", "dangle", "angry", "laugh", "dance", "belly"):
                key = f"{who}_{state}"
                self.assertIn(key, payload)
                raw = base64.b64decode(payload[key])
                self.assertEqual(raw[:4], b"P3D1")
                header_len = struct.unpack_from("<I", raw, 4)[0]
                header = json.loads(raw[8 : 8 + header_len].decode("utf-8"))
                self.assertEqual(header["who"], who)
                self.assertEqual(header["state"], state)
                self.assertEqual(header["kind"], "continuous_plush_mesh")
                provided = who in ("nina", "buddy")
                if provided:
                    self.assertEqual(header["geometry"], "provided_gltf_rig")
                    self.assertEqual(header["material"], "vertex_colors")
                    self.assertTrue(header["vertex_colors"])
                    self.assertTrue(header["static_pose"])
                    self.assertTrue((ROOT / header["source_model"]).is_file(), key)
                else:
                    self.assertEqual(header["material"], "original_texture")
                    self.assertFalse(header["vertex_colors"])
                expected = {
                    "nina": {
                        "base": "nina_idle",
                        "dangle": "nina_dangle",
                        "angry": "nina_angry",
                        "laugh": "nina_laugh",
                        "dance": "nina_dance",
                        "belly": "nina_belly",
                    },
                    "buddy": {
                        "base": "buddy_idle",
                        "dangle": "buddy_dangle",
                        "angry": "buddy_angry",
                        "laugh": "buddy_laugh",
                        "dance": "buddy_dance",
                        "belly": "buddy_belly",
                    },
                    "penny": {
                        "base": "penny_idle",
                        "dangle": "penny_dangle",
                        "angry": "penny_angry",
                        "laugh": "penny_laugh",
                        "dance": "penny_dance",
                        "belly": "penny_belly",
                    },
                }[who][state]
                if provided:
                    self.assertEqual(header["front_texture"], "p3d_white")
                    self.assertEqual(header["back_texture"], "p3d_white")
                    self.assertIsNone(header["blink_texture"])
                    self.assertEqual(header["bones"], ["hips"])
                    self.assertEqual(header["back_triangles"], 0)
                else:
                    self.assertEqual(header["front_texture"], expected)
                    self.assertEqual(header["back_texture"], expected + "_back")
                    if state == "base":
                        self.assertEqual(header["blink_texture"], f"{who}_blink_aligned")
                    else:
                        self.assertIsNone(header["blink_texture"])
                    self.assertIn("head", header["bones"])
                    self.assertGreater(header["back_triangles"], 500)
                self.assertGreater(header["vertices"], 800)
                self.assertGreater(header["front_triangles"], 500)
                if who != "penny" and not provided:
                    self.assertIn("scruff", header["bones"])

        build = (ROOT / "tools" / "build_3d_assets.py").read_text(encoding="utf-8")
        self.assertIn("measure.marching_cubes", build)
        self.assertIn("skin_weights", build)
        self.assertIn("original_texture", build)
        self.assertNotIn(
            "tavole ritagliate, collage", build.replace("Niente tavole ritagliate, collage", "")
        )

    def test_azioni_visibili_e_segui_che_salta(self):
        self.assertIn('id="followBtn"', self.index)
        self.assertIn("let followJumpY = 0", self.index)
        self.assertIn("followJumpY += followJumpV * dt", self.index)
        self.assertIn('id="moodFx"', self.index)
        self.assertIn('petEl.classList.toggle("angry", angryNow)', self.index)
        self.assertIn("sleepGuardUntil", self.index)
        self.assertIn('href="https://duck.ai/"', self.index)
        self.assertIn('rel="noopener noreferrer"', self.index)
        self.assertIn('draggable="false"', self.index)
        self.assertNotIn('id="petImg" alt="pet"', self.index)
        self.assertIn("RIG_TEXTURE_BASES = [RIG_TEXTURE_BASE]", self.index)
        self.assertIn("textureBases: RIG_TEXTURE_BASES", self.index)
        self.assertIn("if (!front || !back) return false;", self.index)
        self.assertIn("if (front.failed || back.failed) return false;", self.index)
        self.assertIn("if (!front.ready || !back.ready) {", self.index)

    def test_readme_mostra_davvero_nina(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        match = re.search(r'<img src="([^"]*nina_happy\.png)"[^>]*alt="Nina', readme)
        self.assertIsNotNone(match)
        self.assertTrue((ROOT / match.group(1)).exists(), match.group(1))

    def test_mappa_asset_pubblicati_e_bundle_lazy(self):
        """La build Pages non deve contenere riferimenti orfani o il bundle
        completo: ogni personaggio ha il proprio caricamento differito."""
        self.assertIn("function loadRig3DBundle(who)", self.index)
        self.assertIn("script.src = RIG3D_BUNDLE_BASE + file;", self.index)
        self.assertIn("script.async = true;", self.index)
        # Un solo caricamento per personaggio: niente doppio parser del
        # bundle iniziale e niente download dei pet non selezionati.
        self.assertNotIn('<script defer src="rig3d_assets_nina.js"></script>', self.index)
        self.assertNotIn('<script src="rig3d_assets.js"></script>', self.index)
        self.assertIn("function assetData()", self.index)
        self.assertIn("const encoded = assetData()[key];", self.index)
        # Le texture citate da ogni P3D pubblicato devono esistere davvero.
        bundle_re = (
            r"Object\.assign\(window\.PENNY_RIG3D_ASSET_DATA \|\| \{\}, "
            r"(\{.*\})\);"
        )
        for who in ("nina", "buddy", "penny"):
            bundle = (DOCS / f"rig3d_assets_{who}.js").read_text(encoding="utf-8")
            payload = json.loads(re.search(bundle_re, bundle).group(1))
            for key, encoded in payload.items():
                raw = base64.b64decode(encoded)
                header_len = struct.unpack_from("<I", raw, 4)[0]
                header = json.loads(raw[8 : 8 + header_len].decode("utf-8"))
                for field in ("front_texture", "back_texture", "blink_texture"):
                    name = header.get(field)
                    if name:
                        self.assertTrue(
                            (DOCS / "assets" / "textures" / f"{name}.png").exists(),
                            f"{key}: {name}",
                        )
        # Nessun riferimento assoluto alla radice del dominio: Pages può
        # vivere sotto /<repository>/ o sotto un dominio personalizzato.
        refs = re.findall(r'(?:src|href)="(/[^"]*)"', self.index)
        self.assertEqual(refs, [])
        self.assertIn('href="index.html"', (DOCS / "404.html").read_text())

    def test_svolta_3d_e_inquadratura_stabile(self):
        self.assertIn("framePositions || positions", self.index)
        self.assertIn("asset.positions);", self.index)
        self.assertNotIn('action === "jump" || action === "rear" || s.turning', self.index)
        self.assertIn("stateNameFor: skinNameForState", self.index)
        self.assertIn("function projectedBounds", self.index)
        # Il preload iniziale non deve decodificare tutte le pose.
        self.assertIn('getAsset(this.who, "base")', self.index)
        self.assertNotIn("for (const key of stateNamesFor(this.who))", self.index)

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

    def test_video_pubblicato_e_il_loop_dei_modelli_correnti(self):
        # Il vecchio MP4 conteneva le tavole rovinate: il sito e la demo
        # tascabile devono incorporare lo stesso loop 3D aggiornato.
        source = ROOT / "penny" / "demo_loop.mp4"
        self.assertTrue(source.is_file())
        self.assertEqual((DOCS / "assets" / "penny-demo.mp4").read_bytes(), source.read_bytes())
        demo = (ROOT / "penny" / "demo.html").read_text(encoding="utf-8")
        match = re.search(r"data:video/mp4;base64,([A-Za-z0-9+/=]+)", demo)
        self.assertIsNotNone(match)
        self.assertEqual(base64.b64decode(match.group(1)), source.read_bytes())


if __name__ == "__main__":
    unittest.main()
