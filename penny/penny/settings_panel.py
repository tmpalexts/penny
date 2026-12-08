"""Finestre di controllo e impostazioni, leggibili anche senza vassoio.

Le finestre non contengono logica di business: usano i metodi di ``World``
e leggono QSettings, così menu, tray e centro di controllo restano coerenti.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QGroupBox,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from . import autostart as autostart_module
from .characters import CHARACTERS
from .duckai import MODELS

_PANEL_STYLE = """
QDialog, QWidget#ControlCenter {
    background: #171c2b; color: #eef2ff; font-size: 13px;
}
QGroupBox {
    border: 1px solid #35405d; border-radius: 10px; margin-top: 10px;
    padding: 12px 10px 10px 10px; font-weight: 600;
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
QLabel#subtitle { color: #aab8d8; font-size: 12px; font-weight: 400; }
QLabel#title { font-size: 20px; font-weight: 700; }
QPushButton {
    background: #252e47; color: #f2f5ff; border: 1px solid #46516d;
    border-radius: 9px; padding: 9px 11px; text-align: left;
}
QPushButton:hover { background: #31405f; }
QPushButton:focus { border: 2px solid #91b5ff; }
QCheckBox { color: #d8e0f3; padding: 4px 0; }
QComboBox {
    background: #252e47; color: #f2f5ff; border: 1px solid #46516d;
    border-radius: 8px; padding: 7px;
}
QScrollArea { border: none; }
"""


def _subtitle(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("subtitle")
    label.setWordWrap(True)
    return label


class PennySettingsDialog(QDialog):
    """Preferenze locali in un unico posto, con effetti immediati."""

    def __init__(self, world, autostart_backend=None, parent=None):
        super().__init__(parent)
        self.world = world
        self.settings = world.settings
        self.autostart = autostart_backend or autostart_module.AutoStart()
        self.setWindowTitle("Impostazioni — Penny & Friends")
        self.setMinimumSize(460, 590)
        self.setStyleSheet(_PANEL_STYLE)
        self.setModal(False)

        root = QVBoxLayout(self)
        title = QLabel("⚙️ Impostazioni")
        title.setObjectName("title")
        root.addWidget(title)
        root.addWidget(
            _subtitle(
                "Le scelte restano su questo dispositivo. Le animazioni, i giochi "
                "e la personalità locale funzionano anche senza internet."
            )
        )

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setAccessibleName("Sezioni delle impostazioni")
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setSpacing(8)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        # ---- amici e conversazione
        friends = QGroupBox("Amici e conversazione")
        friends_layout = QVBoxLayout(friends)
        friends_layout.addWidget(QLabel("Amico principale al prossimo avvio"))
        self.character_box = QComboBox()
        self.character_box.setAccessibleName("Amico principale al prossimo avvio")
        for key, info in CHARACTERS.items():
            self.character_box.addItem(f"{info['emoji']} {info['name']}", key)
        self.character_box.currentIndexChanged.connect(self._character_changed)
        friends_layout.addWidget(self.character_box)
        friends_layout.addWidget(QLabel("Modello per la chat duck.ai"))
        self.model_box = QComboBox()
        self.model_box.setAccessibleName("Modello per la chat duck.ai")
        for label, model_id in MODELS.items():
            self.model_box.addItem(label, model_id)
        self.model_box.currentIndexChanged.connect(self._model_changed)
        friends_layout.addWidget(self.model_box)
        self.curiosity_box = self._checkbox(
            "🔍 Cerca curiosità generiche online",
            "curiosity",
            True,
            self._curiosity_changed,
            "Usa solo un elenco fisso di argomenti, senza leggere ciò che scrivi.",
        )
        friends_layout.addWidget(self.curiosity_box)
        self.family_box = self._checkbox(
            "👨‍👩‍👧 Modalità famiglia: solo risposte locali e guidate",
            "family_mode",
            False,
            self._family_changed,
            "Blocca il testo libero verso i servizi esterni e disattiva le curiosità online.",
        )
        friends_layout.addWidget(self.family_box)
        body_layout.addWidget(friends)

        # ---- comportamento
        behavior = QGroupBox("Come vivono sul desktop")
        behavior_layout = QVBoxLayout(behavior)
        self.proactive_box = self._checkbox(
            "💡 Ogni tanto un suggerimento",
            "proactive",
            False,
            self._proactive_changed,
        )
        behavior_layout.addWidget(self.proactive_box)
        self.reminders_box = self._checkbox(
            "💧 Promemoria gentili ogni 45 minuti",
            "gentle_reminders",
            False,
            self._reminders_changed,
        )
        behavior_layout.addWidget(self.reminders_box)
        self.follow_box = self._checkbox(
            "🖱️ Segui il cursore",
            "follow_cursor",
            True,
            self._follow_changed,
        )
        behavior_layout.addWidget(self.follow_box)
        self.hover_box = self._checkbox(
            "🎵 Melodia breve al passaggio del mouse",
            "hover_sound",
            True,
            self._hover_changed,
        )
        behavior_layout.addWidget(self.hover_box)
        body_layout.addWidget(behavior)

        # ---- accessibilità e avvio
        comfort = QGroupBox("Accessibilità e avvio")
        comfort_layout = QVBoxLayout(comfort)
        self.motion_box = self._checkbox(
            "🌿 Movimento ridotto",
            "reduce_motion",
            False,
            self._motion_changed,
            "Ferma cadute e oscillazioni non essenziali. Vale subito.",
        )
        comfort_layout.addWidget(self.motion_box)
        self.autostart_box = self._checkbox(
            "🚀 Avvia Penny quando accedo al computer",
            "autostart",
            False,
            self._autostart_changed,
            "Crea soltanto una voce per il tuo utente, senza privilegi di amministratore.",
        )
        if not self.autostart.supported:
            self.autostart_box.setEnabled(False)
            self.autostart_box.setToolTip("Non disponibile su questo sistema.")
        comfort_layout.addWidget(self.autostart_box)
        body_layout.addWidget(comfort)

        # ---- azioni utili
        actions = QGroupBox("Azioni")
        actions_layout = QVBoxLayout(actions)
        self._action(actions_layout, "👀 Mostra tutti gli amici", self.world.show_all)
        self._action(
            actions_layout,
            "🔄 Ripristina le posizioni iniziali",
            self.world.reset_positions_and_show,
        )
        self._action(actions_layout, "🌿 Privacy, ricordi e dati", self.world.open_wellbeing)
        body_layout.addWidget(actions)
        body_layout.addStretch(1)

        close = QPushButton("Chiudi")
        close.setAccessibleName("Chiudi le impostazioni")
        close.clicked.connect(self.close)
        close.setDefault(True)
        root.addWidget(close)
        self.refresh()

    # ------------------------------------------------------------- helper
    def _checkbox(self, text, key, default, handler, description=""):
        checkbox = QCheckBox(text)
        checkbox.setAccessibleName(text)
        if description:
            checkbox.setAccessibleDescription(description)
            checkbox.setToolTip(description)
        checkbox.setChecked(self.settings.value(key, default, type=bool))
        checkbox.toggled.connect(handler)
        return checkbox

    def _action(self, layout, text, handler):
        button = QPushButton(text)
        button.setAccessibleName(text)
        button.clicked.connect(handler)
        layout.addWidget(button)
        return button

    def refresh(self):
        """Rilegge le preferenze senza generare nuovi eventi."""
        for widget, key, default in (
            (self.curiosity_box, "curiosity", True),
            (self.family_box, "family_mode", False),
            (self.proactive_box, "proactive", False),
            (self.reminders_box, "gentle_reminders", False),
            (self.follow_box, "follow_cursor", True),
            (self.hover_box, "hover_sound", True),
            (self.motion_box, "reduce_motion", False),
            (self.autostart_box, "autostart", False),
        ):
            widget.blockSignals(True)
            widget.setChecked(self.settings.value(key, default, type=bool))
            widget.blockSignals(False)
        self.curiosity_box.setEnabled(not self.world.family_mode)
        primary = self.world.wins[0].character_key if self.world.wins else "penny"
        for box, key, fallback in (
            (self.character_box, "character", primary),
            (self.model_box, "model", self.world.engine.model),
        ):
            box.blockSignals(True)
            value = self.settings.value(key, fallback, type=str)
            index = box.findData(value)
            if index >= 0:
                box.setCurrentIndex(index)
            box.blockSignals(False)

    # ------------------------------------------------------------ eventi
    def _character_changed(self, index):
        if index >= 0:
            self.settings.setValue("character", self.character_box.itemData(index))

    def _model_changed(self, index):
        if index >= 0:
            self.world.set_model(self.model_box.itemData(index))

    def _curiosity_changed(self, enabled):
        self.world.toggle_curiosity(enabled)
        self.refresh()

    def _family_changed(self, enabled):
        self.world.set_family_mode(enabled, announce=False)
        self.refresh()

    def _proactive_changed(self, enabled):
        self.world.toggle_proactive(enabled)
        self.refresh()

    def _reminders_changed(self, enabled):
        self.world.toggle_gentle_reminders(enabled, announce=False)
        self.refresh()

    def _follow_changed(self, enabled):
        self.world.toggle_follow_cursor(enabled)
        self.refresh()

    def _hover_changed(self, enabled):
        self.world.set_hover_sound(enabled)
        self.refresh()

    def _motion_changed(self, enabled):
        self.world.set_reduced_motion(enabled)
        self.refresh()

    def _autostart_changed(self, enabled):
        ok = self.autostart.set_enabled(enabled)
        self.settings.setValue("autostart", bool(enabled and ok))
        if enabled and not ok:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.warning(
                self,
                "Avvio automatico",
                "Non riesco a configurare l'avvio automatico su questo sistema.",
            )
        self.refresh()


class PennyControlCenter(QWidget):
    """Fallback visibile quando il vassoio di sistema non è disponibile."""

    def __init__(self, world, parent=None):
        super().__init__(parent)
        self.world = world
        self.setObjectName("ControlCenter")
        self.setWindowTitle("Penny & Friends — centro di controllo")
        self.setWindowFlags(Qt.WindowType.Tool)
        self.setStyleSheet(_PANEL_STYLE)
        self.setMinimumWidth(310)

        layout = QVBoxLayout(self)
        title = QLabel("🖊️ Penny & Friends")
        title.setObjectName("title")
        layout.addWidget(title)
        layout.addWidget(
            _subtitle(
                "Da qui puoi raggiungere chat, amici e impostazioni anche se il "
                "vassoio di sistema non c'è."
            )
        )
        self._button(layout, "💬 Apri chat", "Ctrl+Shift+C", self._chat)
        self._button(layout, "👀 Mostra tutti", "Ctrl+Shift+S", self.world.show_all)
        self._button(layout, "⚙️ Impostazioni", "Ctrl+,", self.world.open_settings)
        self._button(layout, "🌿 Momenti per te", "Ctrl+Shift+M", self.world.open_wellbeing)
        self._button(layout, "👋 Esci", "Ctrl+Q", self.world.quit)
        self.setAccessibleName("Centro di controllo di Penny & Friends")

    def _button(self, layout, text, shortcut, handler):
        button = QPushButton(text)
        button.setAccessibleName(text.split("  ")[-1])
        button.setShortcut(QKeySequence(shortcut))
        button.setToolTip(f"{text}  ({shortcut})")
        button.clicked.connect(handler)
        layout.addWidget(button)
        return button

    def _chat(self):
        if self.world.wins:
            self.world.open_chat(self.world.wins[0])

    def place_top_right(self):
        screen = self.screen() or self.world.wins[0].screen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.adjustSize()
        self.move(geo.right() - self.width() - 18, geo.top() + 18)


class PennyWelcomeDialog(QDialog):
    """Primo avvio breve: privacy chiara, scelta locale e avvio automatico."""

    def __init__(self, world, autostart_backend=None, parent=None):
        super().__init__(parent)
        self.world = world
        self.settings = world.settings
        self.autostart = autostart_backend or autostart_module.AutoStart()
        self.setWindowTitle("Benvenuto in Penny & Friends")
        self.setMinimumWidth(470)
        self.setStyleSheet(_PANEL_STYLE)
        self.setModal(False)

        layout = QVBoxLayout(self)
        title = QLabel("🖊️🐱🐶 Benvenuto!")
        title.setObjectName("title")
        layout.addWidget(title)
        intro = _subtitle(
            "Penny, Nina e Buddy vivono sul desktop. Puoi giocare, coccolarli e "
            "usare la personalità locale anche senza connessione."
        )
        layout.addWidget(intro)
        privacy = _subtitle(
            "🔒 Niente account, pubblicità o telemetria. I ricordi restano qui. "
            "Quando usi chat o curiosità online, la richiesta va a duck.ai; in "
            "modalità famiglia il testo libero resta disattivato."
        )
        layout.addWidget(privacy)

        self.family_box = QCheckBox("👨‍👩‍👧 Inizia in modalità famiglia (solo offline)")
        self.family_box.setAccessibleDescription(
            "Disattiva chat libera e curiosità online fin da subito."
        )
        layout.addWidget(self.family_box)
        self.autostart_box = QCheckBox("🚀 Avvia Penny quando accedo al computer")
        self.autostart_box.setChecked(False)
        if self.autostart.supported:
            layout.addWidget(self.autostart_box)

        start = QPushButton("Inizia con Penny & Friends")
        start.setAccessibleName("Inizia con Penny & Friends")
        start.setDefault(True)
        start.clicked.connect(self._start)
        layout.addWidget(start)
        self.setAccessibleName("Benvenuto in Penny & Friends")

    def _start(self):
        if self.family_box.isChecked():
            self.world.set_family_mode(True, announce=False)
        if self.autostart.supported:
            enabled = self.autostart_box.isChecked()
            ok = self.autostart.set_enabled(enabled)
            self.settings.setValue("autostart", bool(enabled and ok))
        self.settings.setValue("welcome_done", True)
        self.settings.sync()
        self.accept()

    def reject(self):
        # Chiudere la finestra non deve farla riapparire a ogni avvio.
        self.settings.setValue("welcome_done", True)
        self.settings.sync()
        super().reject()
