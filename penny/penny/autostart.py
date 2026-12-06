"""Avvio automatico per utente, senza privilegi di amministratore.

Linux usa il file XDG Autostart, Windows la chiave Run dell'utente e macOS
un LaunchAgent. Il modulo è volutamente indipendente da Qt: la scelta resta
verificabile e non modifica il sistema finché l'utente non la attiva.
"""

from __future__ import annotations

import os
import plistlib
import shutil
import sys
from pathlib import Path

APP_ID = "penny-and-friends"
APP_NAME = "Penny & Friends"
MAC_LABEL = "com.pennyandfriends.Penny"
WINDOWS_VALUE = "PennyAndFriends"


def default_command() -> list[str]:
    """Comando per riaprire Penny dopo l'accesso dell'utente.

    Nei bundle PyInstaller l'eseguibile contiene già l'applicazione: usare
    ``-m penny`` farebbe invece cercare un interprete Python esterno.
    """
    if getattr(sys, "frozen", False):
        return [sys.executable]
    launcher = shutil.which("penny")
    if launcher:
        return [launcher]
    if sys.platform == "win32":
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        if pythonw.exists():
            return [str(pythonw), "-m", "penny"]
    return [sys.executable, "-m", "penny"]


def desktop_exec_line(command: list[str]) -> str:
    """Serializza Exec secondo la Desktop Entry Specification.

    ``shlex.join`` usa apici singoli, comodi in shell ma non validi come
    delimitatori per tutti i launcher desktop. Qui gli argomenti con spazi
    o caratteri riservati sono racchiusi fra doppi apici.
    """
    reserved = set(" \t\n\"'\\><~|&;$*?#()`%")

    def quote(argument: str) -> str:
        if argument and not any(char in reserved for char in argument):
            return argument
        escaped = (
            argument.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("`", "\\`")
            .replace("$", "\\$")
            .replace("%", "%%")
        )
        return f'"{escaped}"'

    return " ".join(quote(str(argument)) for argument in command)


class AutoStart:
    """Gestisce una voce di avvio automatico per l'utente corrente.

    ``platform_name``, ``home`` e ``environ`` sono iniettabili per testare
    i tre sistemi senza toccare la configurazione reale della macchina.
    """

    def __init__(
        self,
        *,
        platform_name: str | None = None,
        home: Path | None = None,
        environ: dict | None = None,
        command: list[str] | None = None,
        registry=None,
    ):
        self.platform = platform_name or sys.platform
        self.home = Path(home) if home is not None else Path.home()
        self.environ = os.environ if environ is None else environ
        self.command = list(command) if command is not None else default_command()
        self._registry = registry

    @property
    def supported(self) -> bool:
        return self.platform.startswith(("linux", "win", "darwin"))

    # --------------------------------------------------------------- path
    @property
    def linux_path(self) -> Path:
        base = Path(self.environ.get("XDG_CONFIG_HOME", self.home / ".config"))
        return base / "autostart" / f"{APP_ID}.desktop"

    @property
    def mac_path(self) -> Path:
        return self.home / "Library" / "LaunchAgents" / f"{MAC_LABEL}.plist"

    # ------------------------------------------------------------- stato
    def is_enabled(self) -> bool:
        if self.platform.startswith("linux"):
            return self.linux_path.is_file()
        if self.platform == "darwin":
            return self.mac_path.is_file()
        if self.platform.startswith("win"):
            try:
                key = self._open_registry(read_only=True)
                try:
                    self._winreg().QueryValueEx(key, WINDOWS_VALUE)
                    return True
                finally:
                    self._close_registry(key)
            except (FileNotFoundError, OSError):
                return False
        return False

    def set_enabled(self, enabled: bool) -> bool:
        """Applica la scelta. Ritorna False se il sistema non è supportato."""
        if not self.supported:
            return False
        if self.platform.startswith("linux"):
            return self._set_linux(bool(enabled))
        if self.platform == "darwin":
            return self._set_macos(bool(enabled))
        return self._set_windows(bool(enabled))

    # ------------------------------------------------------------- Linux
    def _set_linux(self, enabled: bool) -> bool:
        path = self.linux_path
        if not enabled:
            path.unlink(missing_ok=True)
            return True
        path.parent.mkdir(parents=True, exist_ok=True)
        exec_line = desktop_exec_line(self.command)
        path.write_text(
            "\n".join(
                [
                    "[Desktop Entry]",
                    "Type=Application",
                    f"Name={APP_NAME}",
                    "Comment=Amici originali sul desktop",
                    f"Exec={exec_line}",
                    "Terminal=false",
                    "X-GNOME-Autostart-enabled=true",
                    "",
                ]
            ),
            encoding="utf-8",
        )
        return True

    # ------------------------------------------------------------- macOS
    def _set_macos(self, enabled: bool) -> bool:
        path = self.mac_path
        if not enabled:
            path.unlink(missing_ok=True)
            return True
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "Label": MAC_LABEL,
            "ProgramArguments": self.command,
            "RunAtLoad": True,
            "KeepAlive": False,
            "ProcessType": "Interactive",
        }
        with path.open("wb") as handle:
            plistlib.dump(payload, handle, sort_keys=True)
        return True

    # ----------------------------------------------------------- Windows
    def _winreg(self):
        if self._registry is None:
            import winreg  # type: ignore

            self._registry = winreg
        return self._registry

    def _open_registry(self, *, read_only: bool):
        registry = self._winreg()
        access = registry.KEY_READ if read_only else registry.KEY_SET_VALUE
        return registry.OpenKey(
            registry.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            access,
        )

    def _close_registry(self, key) -> None:
        try:
            self._winreg().CloseKey(key)
        except Exception:
            pass

    def _set_windows(self, enabled: bool) -> bool:
        registry = self._winreg()
        try:
            key = self._open_registry(read_only=False)
        except FileNotFoundError:
            if not enabled:
                return True
            key = registry.CreateKey(
                registry.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
            )
        try:
            if enabled:
                command = subprocess_list2cmdline(self.command)
                registry.SetValueEx(key, WINDOWS_VALUE, 0, registry.REG_SZ, command)
            else:
                try:
                    registry.DeleteValue(key, WINDOWS_VALUE)
                except FileNotFoundError:
                    pass
        finally:
            self._close_registry(key)
        return True


def subprocess_list2cmdline(command: list[str]) -> str:
    """Quoting Windows senza dipendere dal processo corrente."""
    import subprocess

    return subprocess.list2cmdline(command)


def sync_from_settings(settings, *, backend: AutoStart | None = None) -> None:
    """Riallinea il sistema solo dopo una scelta esplicita dell'utente."""
    backend = backend or AutoStart()
    if not backend.supported or not settings.contains("autostart"):
        return
    backend.set_enabled(settings.value("autostart", False, type=bool))
