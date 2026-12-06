"""Verifiche offline di packaging, SBOM, release e asset Android."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from collect_release_assets import collect as collect_release_assets  # noqa: E402
from release_common import project_version, sha256, version_code  # noqa: E402
from release_manifest import build_manifest  # noqa: E402
from sync_android_assets import sync as sync_android_assets  # noqa: E402


class PackagingTests(unittest.TestCase):
    def test_versione_allineata_ai_pacchetti(self):
        version = project_version()
        self.assertRegex(version, r"^\d+\.\d+\.\d+")
        namespace = {}
        init = ROOT / "penny" / "penny" / "__init__.py"
        exec(compile(init.read_text(encoding="utf-8"), str(init), "exec"), namespace)
        self.assertEqual(namespace["__version__"], version)
        android = (ROOT / "android" / "app" / "build.gradle.kts").read_text(encoding="utf-8")
        self.assertIn(f'orElse("{version}")', android)
        self.assertIn("WEB_ENTRY_URL", android)

    def test_lock_desktop_contiene_runtime_senza_webengine(self):
        lock = (ROOT / "packaging" / "requirements-desktop.lock").read_text(encoding="utf-8")
        for package in (
            "pyside6-essentials",
            "pyside6-addons",
            "quickjs",
            "html5lib",
            "pyinstaller",
        ):
            self.assertIn(f"{package}==", lock)
        self.assertNotIn("pyside6-webengine==", lock)
        self.assertIn("--hash=sha256:", lock)

    def test_licenze_e_componenti_sono_presenti(self):
        for name in (
            "LGPL-3.0.txt",
            "GPL-3.0.txt",
            "PSF-2.0.txt",
            "quickjs-MIT.txt",
            "quickjs-engine-MIT.txt",
            "Penny-MIT.txt",
        ):
            path = ROOT / "packaging" / "licenses" / name
            self.assertTrue(path.is_file(), name)
            self.assertGreater(path.stat().st_size, 500)
        notices = (ROOT / "packaging" / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        self.assertIn("Qt", notices)
        self.assertIn("QuickJS", notices)
        self.assertIn("AndroidX WebKit", notices)

    def test_android_manifest_e_contenuto_offline(self):
        manifest = (ROOT / "android" / "app" / "src" / "main" / "AndroidManifest.xml").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("android.permission.INTERNET", manifest)
        self.assertIn('android:allowBackup="false"', manifest)
        self.assertIn('android:usesCleartextTraffic="false"', manifest)
        activity = (
            ROOT
            / "android"
            / "app"
            / "src"
            / "main"
            / "java"
            / "com"
            / "pennyandfriends"
            / "app"
            / "MainActivity.java"
        ).read_text(encoding="utf-8")
        self.assertIn("WebViewAssetLoader", activity)
        self.assertIn("setAllowUniversalAccessFromFileURLs(false)", activity)
        self.assertIn("setAllowFileAccess(false)", activity)

    def test_sbom_contiene_applicazione_e_componenti(self):
        from generate_sbom import build_sbom

        sbom = build_sbom(
            target="android",
            arch="universal",
            extra_components=[
                {
                    "type": "library",
                    "bom-ref": "pkg:maven/example/test@1.0",
                    "name": "example",
                    "version": "1.0",
                }
            ],
        )
        self.assertEqual(sbom["bomFormat"], "CycloneDX")
        self.assertEqual(sbom["specVersion"], "1.5")
        self.assertEqual(sbom["metadata"]["component"]["name"], "Penny & Friends")
        refs = {component.get("bom-ref") for component in sbom["components"]}
        self.assertIn("pkg:maven/example/test@1.0", refs)
        self.assertNotIn(
            "CPython",
            {component.get("name") for component in sbom["components"]},
        )
        self.assertNotIn(
            "pyside6-essentials",
            {component.get("name") for component in sbom["components"]},
        )
        self.assertEqual(
            sbom["metadata"]["properties"][-1],
            {"name": "penny:python_runtime", "value": "not-included"},
        )
        json.dumps(sbom)

    def test_sbom_desktop_include_runtime_python(self):
        try:
            metadata.distribution("PySide6-Essentials")
        except metadata.PackageNotFoundError:
            self.skipTest("dipendenze runtime Qt non installate nel runner")
        from generate_sbom import build_sbom

        sbom = build_sbom(target="linux", arch="x86_64")
        names = {component.get("name") for component in sbom["components"]}
        self.assertIn("quickjs", names)
        self.assertIn("pyside6-essentials", names)
        self.assertIn("pyside6-addons", names)
        quickjs = next(c for c in sbom["components"] if c["name"] == "quickjs")
        self.assertEqual(quickjs["licenses"], [{"license": {"id": "MIT"}}])
        self.assertIn(
            {"name": "penny:python_runtime", "value": "included"},
            sbom["metadata"]["properties"],
        )

    def test_version_code_android_e_monotono(self):
        self.assertEqual(version_code("1.0.0"), 10000)
        self.assertEqual(version_code("1.2.3"), 10203)
        self.assertEqual(version_code("2.0.0-rc1"), 20000)
        self.assertGreater(version_code("1.2.4"), version_code("1.2.3"))
        with self.assertRaises(ValueError):
            version_code("versione")

    def test_raccolta_release_rifiuta_duplicati(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            first = base / "first"
            second = base / "second"
            first.mkdir()
            second.mkdir()
            (first / "app.apk").write_bytes(b"one")
            (first / "SHA256SUMS").write_text("temporaneo", encoding="utf-8")
            (second / "app.apk").write_bytes(b"two")
            with self.assertRaises(ValueError):
                collect_release_assets(
                    base,
                    base / "out",
                    exclude={"SHA256SUMS"},
                )

    def test_sync_asset_android_copia_demo_e_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / "docs"
            source.mkdir()
            (source / "index.html").write_text("<html>ok</html>", encoding="utf-8")
            (source / "pocket.html").write_text("<html>pocket</html>", encoding="utf-8")
            (source / "assets").mkdir()
            (source / "assets" / "game.js").write_text("console.log('ok')", encoding="utf-8")
            output = base / "out"
            manifest = sync_android_assets(source, output)
            self.assertTrue((output / "penny" / "index.html").is_file())
            self.assertTrue((output / "penny" / "assets" / "game.js").is_file())
            self.assertEqual(manifest["files"], 3)
            self.assertEqual(json.loads((output / "penny-assets.json").read_text()), manifest)
            self.assertEqual(
                manifest["sha256"],
                sync_android_assets(source, output)["sha256"],
            )

    def test_manifest_release_url_checksum_e_piattaforme(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            names = [
                "Penny-1.2.3-linux-x86_64.tar.gz",
                "Penny-Setup-1.2.3-windows-x86_64.exe",
                "Penny-1.2.3-macos-arm64.dmg",
                "Penny-1.2.3-android-universal.apk",
            ]
            for name in names:
                (directory / name).write_bytes(name.encode("utf-8"))
            manifest = build_manifest(
                [directory],
                version="1.2.3",
                tag="v1.2.3",
                repository="tmpalexts/penny",
                previous_version="1.2.2",
            )
            self.assertEqual(len(manifest["assets"]), len(names))
            by_name = {asset["name"]: asset for asset in manifest["assets"]}
            linux = by_name[names[0]]
            self.assertEqual(linux["platform"], "linux")
            self.assertEqual(linux["arch"], "x86_64")
            self.assertEqual(linux["sha256"], sha256(directory / names[0]))
            self.assertIn("/releases/download/v1.2.3/", linux["url"])
            self.assertEqual(by_name[names[3]]["arch"], "universal")
            self.assertEqual(manifest["rollback"]["previous_version"], "1.2.2")
            self.assertEqual(manifest["android_version_code"], 10203)

    def test_self_test_cli_quando_qt_disponibile(self):
        try:
            from PySide6.QtWidgets import QApplication  # noqa: F401
        except Exception:
            self.skipTest("PySide6 o librerie grafiche non disponibili")
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "penny"), env.get("PYTHONPATH", "")])
        env.setdefault("QT_QPA_PLATFORM", "offscreen")
        result = subprocess.run(
            [sys.executable, "-m", "penny", "--self-test"],
            cwd=ROOT / "penny",
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Self-test completato", result.stdout)

    def test_workflow_release_multipiattaforma_esiste(self):
        workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        for token in (
            "ubuntu-22.04",
            "windows-latest",
            "macos-13",
            "macos-14",
            "android",
            "PENNY_REQUIRE_SIGNING",
            "PENNY_MAC_SIGN_IDENTITY",
            "PENNY_ANDROID_KEYSTORE",
            "release-manifest.json",
            "release_checksums.py",
        ):
            self.assertIn(token, workflow)


@unittest.skipUnless(sys.platform.startswith("linux"), "installer Linux")
class LinuxInstallerTests(unittest.TestCase):
    def _package(self, base: Path, version: str) -> Path:
        package = base / f"package-{version}"
        package.mkdir()
        app = package / "Penny"
        app.mkdir()
        executable = app / "Penny"
        executable.write_text("#!/bin/sh\necho penny\n", encoding="utf-8")
        executable.chmod(0o755)
        (app / "VERSION").write_text(version + "\n", encoding="utf-8")
        script = package / "install.sh"
        shutil.copy2(ROOT / "packaging" / "linux" / "install.sh", script)
        script.chmod(0o755)
        return script

    def test_installazione_versionata_rollback_e_disinstallazione(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            prefix = base / "prefix"
            first = self._package(base, "1.0.0")
            subprocess.run([str(first), "--prefix", str(prefix), "--no-desktop"], check=True)
            self.assertEqual(
                (prefix / "share/penny-and-friends/current/Penny/VERSION").read_text().strip(),
                "1.0.0",
            )
            second = self._package(base, "1.1.0")
            subprocess.run([str(second), "--prefix", str(prefix), "--no-desktop"], check=True)
            self.assertEqual(
                (prefix / "share/penny-and-friends/current/Penny/VERSION").read_text().strip(),
                "1.1.0",
            )
            subprocess.run([str(second), "--prefix", str(prefix), "--rollback"], check=True)
            self.assertEqual(
                (prefix / "share/penny-and-friends/current/Penny/VERSION").read_text().strip(),
                "1.0.0",
            )
            subprocess.run([str(second), "--prefix", str(prefix), "--uninstall"], check=True)
            self.assertFalse((prefix / "share/penny-and-friends").exists())
            self.assertFalse((prefix / "bin/penny").exists())


if __name__ == "__main__":
    unittest.main()
