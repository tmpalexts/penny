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


class FakeAutoStart:
    supported = True

    def __init__(self):
        self.enabled = False
        self.calls = []

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        self.calls.append(bool(enabled))
        return True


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
            for name in ("_settings_panel", "_control_center", "_welcome_dialog"):
                panel = getattr(self.world, name, None)
                if panel is not None:
                    panel.close()
        from penny.app import set_motion_reduced

        set_motion_reduced(False)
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
        # Il renderer software offscreen può impiegare più di 5 secondi per
        # completare il percorso: il limite copre anche le macchine lente.
        deadline = time.monotonic() + 12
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

    def test_impostazioni_accessibili_scrivono_preferenze(self):
        from penny.settings_panel import PennySettingsDialog

        world = self._world()
        auto = FakeAutoStart()
        panel = PennySettingsDialog(world, autostart_backend=auto)
        self.assertEqual(panel.model_box.currentData(), world.engine.model)
        self.assertTrue(panel.curiosity_box.isEnabled())
        panel.family_box.setChecked(True)
        self.assertTrue(world.family_mode)
        self.assertFalse(panel.curiosity_box.isEnabled())
        panel.motion_box.setChecked(True)
        self.assertTrue(self.settings.value("reduce_motion", type=bool))
        panel.follow_box.setChecked(False)
        self.assertFalse(any(win.follow_cursor for win in world.wins))
        panel.autostart_box.setChecked(True)
        self.assertEqual(auto.calls, [True])
        self.assertTrue(self.settings.value("autostart", type=bool))
        self.assertTrue(world.wins[0].accessibleName())
        self.assertTrue(world.chat._input.accessibleName())

    def test_tastiera_muove_pet_e_apre_chat(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        world = self._world()
        win = world.wins[0]
        win.setFocus()
        old_x = win.x()
        QTest.keyClick(win, Qt.Key.Key_Right)
        self.assertGreater(win.x(), old_x)
        screen = win.screen().availableGeometry()
        self.assertLessEqual(win.x() + win.width(), screen.right() + 1)
        QTest.keyClick(win, Qt.Key.Key_Return)
        self._pump(0.05)
        self.assertTrue(world.chat.isVisible())
        world.chat.close()

    def test_centro_controllo_e_benvenuto(self):
        from penny.settings_panel import PennyWelcomeDialog

        world = self._world()
        center = world.open_control_center()
        center.place_top_right()
        self._pump(0.05)
        self.assertTrue(center.isVisible())
        screen = center.screen().availableGeometry()
        self.assertLessEqual(center.x() + center.width(), screen.right() + 1)
        center.close()

        auto = FakeAutoStart()
        welcome = PennyWelcomeDialog(world, autostart_backend=auto)
        welcome.family_box.setChecked(True)
        welcome.autostart_box.setChecked(True)
        welcome._start()
        self.assertTrue(self.settings.value("welcome_done", type=bool))
        self.assertTrue(world.family_mode)
        self.assertEqual(auto.calls, [True])
        self.assertTrue(self.settings.value("autostart", type=bool))

    def test_cache_frame_3d_evita_ricalcoli_identici(self):
        from PySide6.QtGui import QImage, QPainter

        from penny.rig3d import Rig3DView

        view = Rig3DView("buddy")
        image = QImage(260, 300, QImage.Format.Format_ARGB32_Premultiplied)
        painter = QPainter(image)
        state = {"time": 1000, "yaw": -0.25, "action": "idle", "gaze": 0.1}
        view.paint(painter, 260, 300, state)
        first_key = view._frame_key
        first_image = view._frame_image
        self.assertIsNotNone(first_image)
        self.assertFalse(first_image.isNull())
        view.paint(painter, 260, 300, state)
        self.assertEqual(view._frame_key, first_key)
        self.assertIs(view._frame_image, first_image)
        view.paint(
            painter,
            260,
            300,
            {"time": 1600, "yaw": -0.25, "action": "happy", "happy": True},
        )
        self.assertNotEqual(view._frame_key, first_key)
        painter.end()

    @staticmethod
    def _render_at_dpr(view, dpr):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QImage, QPainter

        target = QImage(
            round(260 * dpr), round(300 * dpr), QImage.Format.Format_ARGB32_Premultiplied
        )
        target.fill(Qt.GlobalColor.transparent)
        target.setDevicePixelRatio(dpr)
        painter = QPainter(target)
        view.paint(
            painter,
            260,
            300,
            {"time": 1000, "yaw": -0.25, "action": "idle", "gaze": 0.1},
        )
        painter.end()
        return target

    @staticmethod
    def _alpha_bounds(image):
        min_x, min_y = image.width(), image.height()
        max_x = max_y = -1
        for y in range(image.height()):
            for x in range(image.width()):
                if image.pixelColor(x, y).alpha() > 12:
                    min_x = min(min_x, x)
                    min_y = min(min_y, y)
                    max_x = max(max_x, x)
                    max_y = max(max_y, y)
        return min_x, min_y, max_x, max_y

    def test_cache_frame_3d_hidpi_mantiene_proporzioni_e_trasparenza(self):
        from penny.rig3d import Rig3DView

        bounds = []
        for dpr in (1.0, 2.0):
            view = Rig3DView("buddy")
            image = self._render_at_dpr(view, dpr)
            box = self._alpha_bounds(image)
            bounds.append(tuple(value / dpr for value in box))
            # Il primo fotogramma deve partire da una superficie pulita.
            self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
            self.assertEqual(view._frame_image.devicePixelRatioF(), dpr)
        for actual, expected in zip(bounds[1], bounds[0]):
            self.assertLessEqual(abs(actual - expected), 1.5)

    def test_pet_nascosto_ferma_animazioni_e_riprende(self):
        world = self._world()
        win = world.wins[0]
        self._pump(0.2)
        self.assertIn(win._rig_timer.interval(), (33, 66, 100, 250))
        win.hide()
        self.assertFalse(win._rig_timer.isActive())
        self.assertFalse(win.pet._anim_timer.isActive())
        win.show()
        self.assertTrue(win._rig_timer.isActive())
        if win.rig3d is None:
            self.assertTrue(win.pet._anim_timer.isActive())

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
