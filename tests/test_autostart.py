"""Test puri dell'avvio automatico: nessuna modifica alla macchina reale."""

from __future__ import annotations

import plistlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "penny"))

from penny.autostart import (  # noqa: E402
    APP_ID,
    MAC_LABEL,
    WINDOWS_VALUE,
    AutoStart,
    default_command,
    desktop_exec_line,
)


class FakeRegistry:
    HKEY_CURRENT_USER = object()
    KEY_READ = 1
    KEY_SET_VALUE = 2
    REG_SZ = 1

    def __init__(self):
        self.values = {}
        self.key = object()

    def OpenKey(self, root, path, reserved, access):
        if not self.values:
            raise FileNotFoundError(path)
        return self.key

    def CreateKey(self, root, path):
        return self.key

    def QueryValueEx(self, key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], self.REG_SZ

    def SetValueEx(self, key, name, reserved, kind, value):
        self.values[name] = value

    def DeleteValue(self, key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]

    def CloseKey(self, key):
        pass


class AutoStartTests(unittest.TestCase):
    def test_linux_scrive_rimuove_file_xdg(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            config = Path(tmp) / "config"
            backend = AutoStart(
                platform_name="linux",
                home=home,
                environ={"XDG_CONFIG_HOME": str(config)},
                command=["/opt/Penny & Friends/penny", "--quiet"],
            )
            self.assertTrue(backend.supported)
            self.assertFalse(backend.is_enabled())
            self.assertTrue(backend.set_enabled(True))
            path = config / "autostart" / f"{APP_ID}.desktop"
            self.assertTrue(path.is_file())
            text = path.read_text(encoding="utf-8")
            self.assertIn("Type=Application", text)
            self.assertIn('Exec="/opt/Penny & Friends/penny" --quiet', text)
            self.assertTrue(backend.is_enabled())
            self.assertTrue(backend.set_enabled(False))
            self.assertFalse(path.exists())

    def test_macos_scrive_launch_agent(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            backend = AutoStart(
                platform_name="darwin",
                home=home,
                command=["/Applications/Penny.app/Contents/MacOS/Penny"],
            )
            self.assertTrue(backend.set_enabled(True))
            path = home / "Library" / "LaunchAgents" / f"{MAC_LABEL}.plist"
            with path.open("rb") as handle:
                payload = plistlib.load(handle)
            self.assertEqual(payload["Label"], MAC_LABEL)
            self.assertTrue(payload["RunAtLoad"])
            self.assertEqual(
                payload["ProgramArguments"],
                ["/Applications/Penny.app/Contents/MacOS/Penny"],
            )
            self.assertTrue(backend.set_enabled(False))
            self.assertFalse(path.exists())

    def test_windows_usa_valore_run_per_utente(self):
        registry = FakeRegistry()
        backend = AutoStart(
            platform_name="win32",
            command=[r"C:\Program Files\Penny\penny.exe"],
            registry=registry,
        )
        self.assertFalse(backend.is_enabled())
        self.assertTrue(backend.set_enabled(True))
        self.assertIn(WINDOWS_VALUE, registry.values)
        self.assertIn("Penny", registry.values[WINDOWS_VALUE])
        self.assertTrue(backend.is_enabled())
        self.assertTrue(backend.set_enabled(False))
        self.assertNotIn(WINDOWS_VALUE, registry.values)
        self.assertFalse(backend.is_enabled())

    def test_piattaforma_sconosciuta_non_modifica_nulla(self):
        backend = AutoStart(platform_name="plan9", command=["penny"])
        self.assertFalse(backend.supported)
        self.assertFalse(backend.set_enabled(True))
        self.assertFalse(backend.is_enabled())

    def test_bundle_frozen_usa_leseguibile_senza_python_esterno(self):
        with (
            mock.patch("penny.autostart.sys.frozen", True, create=True),
            mock.patch("penny.autostart.sys.executable", "/opt/Penny/Penny"),
        ):
            self.assertEqual(default_command(), ["/opt/Penny/Penny"])

    def test_desktop_exec_quota_gli_spazi_secondo_specifica(self):
        self.assertEqual(
            desktop_exec_line(["/opt/Penny & Friends/penny", "--quiet"]),
            '"/opt/Penny & Friends/penny" --quiet',
        )
        self.assertEqual(
            desktop_exec_line(["/opt/penny", "--name=Penny $amico"]),
            '/opt/penny "--name=Penny \$amico"',
        )


if __name__ == "__main__":
    unittest.main()
