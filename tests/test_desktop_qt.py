"""Test Qt opzionali: eseguiti dove PySide6 è installato.

La CI leggera non installa il toolkit grafico; questi test vengono saltati
con un motivo esplicito. In sviluppo, con le dipendenze complete, girano in
modalità offscreen.
"""

from __future__ import annotations

import importlib.util
import os
import random
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "penny"))

from penny.geometry import default_pet_x  # noqa: E402


def _qt_available() -> bool:
    if not importlib.util.find_spec("PySide6"):
        return False
    try:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication  # noqa: F401
    except Exception:
        return False
    return True


QT_AVAILABLE = _qt_available()


@unittest.skipUnless(QT_AVAILABLE, "PySide6 o librerie grafiche di sistema non disponibili")
class DesktopQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication(["penny-tests"])
        cls.app.setQuitOnLastWindowClosed(False)
        cls.settings_cls = QSettings
        cls.tmpdir = tempfile.TemporaryDirectory()
        os.environ["XDG_DATA_HOME"] = str(Path(cls.tmpdir.name) / "data")
        os.environ["XDG_CONFIG_HOME"] = str(Path(cls.tmpdir.name) / "config")

    @classmethod
    def tearDownClass(cls):
        cls.tmpdir.cleanup()

    def setUp(self):
        from PySide6.QtCore import QSettings

        path = str(Path(self.tmpdir.name) / f"settings-{self.id().rsplit('.', 1)[-1]}.ini")
        self.settings = QSettings(path, QSettings.Format.IniFormat)
        self.settings.setValue("curiosity", False)
        self.settings.setValue("proactive", False)
        self.settings.setValue("hover_sound", False)
        self.world = None

    def tearDown(self):
        if self.world is not None:
            for win in self.world.wins:
                win.hide()
            self.world.chat.close()
        self.settings.clear()
        self.settings.sync()

    def _world(self):
        from penny.app import World

        self.world = World(self.settings, ["penny-tests"])
        self.world.curiosity_enabled = False
        self.world.build("penny")
        self._pump(0.1)
        return self.world

    def _pump(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)

    def test_posizione_iniziale_reale_non_esce_dallo_schermo(self):
        world = self._world()
        screen = self.app.primaryScreen().availableGeometry()
        for index, win in enumerate(world.wins):
            self.assertGreaterEqual(win.x(), screen.left())
            self.assertLessEqual(win.x() + win.width(), screen.right() + 1)
            self.assertEqual(
                win.x(),
                default_pet_x(screen.left(), screen.right(), win.width(), index, len(world.wins)),
            )

    def test_biscotto_raggiungibile_e_mangiato_dal_bordo_destro(self):
        world = self._world()
        win = world.wins[0]
        win.go_home()
        self._pump(0.2)
        random.seed(5)
        world.give_cookie(win)
        prop = world._cookie
        self.assertLessEqual(prop.x() + prop.width(), win.screen().availableGeometry().right() + 1)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and (not prop.eaten or win.pet._walking):
            self._pump(0.1)
        self.assertTrue(prop.eaten)
        self.assertFalse(win.pet._walking)
        self.assertLessEqual(prop.x() + prop.width(), win.screen().availableGeometry().right() + 1)

    def test_mostra_tutti_recupera_i_pet_nascosti(self):
        world = self._world()
        for win in world.wins:
            win.hide()
        self.assertFalse(any(win.isVisible() for win in world.wins))
        world.show_all()
        self._pump(0.05)
        self.assertTrue(all(win.isVisible() for win in world.wins))

    def test_seconda_istanza_avvisa_la_prima(self):
        from PySide6.QtNetwork import QLocalServer

        from penny.single_instance import SingleInstance

        app_id = f"penny-tests-{os.getpid()}"
        first = SingleInstance(app_id)
        second = SingleInstance(app_id)
        self.assertTrue(first.try_start())
        try:
            self.assertFalse(second.try_start())
            received = []

            def read_command(conn):
                data = bytes(conn.readAll()).decode("utf-8", "replace")
                if data:
                    received.append(data)
                    conn.disconnectFromServer()

            def receive():
                while first.server.hasPendingConnections():
                    conn = first.server.nextPendingConnection()
                    conn.readyRead.connect(lambda c=conn: read_command(c))
                    if conn.bytesAvailable():
                        read_command(conn)

            first.server.newConnection.connect(receive)
            self.assertTrue(second.notify_existing("show"))
            deadline = time.monotonic() + 1
            while time.monotonic() < deadline and not received:
                self._pump(0.05)
            self.assertEqual(received, ["show\n"])
        finally:
            first.server.close()
            first.unlock()
            QLocalServer.removeServer(first.name)

    def test_dimentica_dati_azzera_anche_le_preferenze(self):
        world = self._world()
        self.settings.setValue("model", "gpt-5.4-nano")
        self.settings.setValue("pos/nina", win_pos(12, 34))
        self.settings.setValue("follow_cursor", False)
        self.settings.setValue("reduce_motion", True)
        self.settings.setValue("curiosity", True)
        self.settings.sync()
        world._after_data_erased()
        self.assertEqual(self.settings.allKeys(), [])
        self.assertTrue(all(win.follow_cursor for win in world.wins))
        self.assertEqual(world.engine.model, "gpt-5.4-mini")


def win_pos(x, y):
    from PySide6.QtCore import QPoint

    return QPoint(x, y)


if __name__ == "__main__":
    unittest.main()
