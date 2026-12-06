"""wellbeing.py — momenti facoltativi di compagnia, solo locali.

Niente diagnosi, obiettivi, streak o notifiche insistenti: check-in,
respiro, timer di pausa/concentrazione e piccoli ricordi scelti dalla
persona. I dati restano nel profilo locale e si possono cancellare.
"""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

_STYLE = """
QWidget { background: #171c2b; color: #eef2ff; font-size: 13px; }
QLabel#title { font-size: 19px; font-weight: 700; }
QLabel#subtitle { color: #aab8d8; font-size: 12px; }
QLabel#phase { font-size: 23px; font-weight: 650; padding: 20px; }
QPushButton {
    background: #252e47; color: #f2f5ff;
    border: 1px solid rgba(255,255,255,35); border-radius: 11px;
    padding: 11px; text-align: left;
}
QPushButton:hover { background: #31405f; }
QPushButton:focus { border: 2px solid #91b5ff; }
QLineEdit { background: #101522; color: #fff; border: 1px solid #46516d;
            border-radius: 9px; padding: 9px; }
QCheckBox { color: #c8d4ed; padding: 5px 0; }
QScrollArea { border: none; }
"""


class WellbeingPanel(QWidget):
    say = Signal(str)
    reminders_changed = Signal(bool)
    family_changed = Signal(bool)
    erased = Signal()

    def __init__(self, profile, family: bool = False, reminders: bool = False, parent=None):
        super().__init__(parent)
        self.profile = profile
        self._family = bool(family)
        self._breath_timer = QTimer(self)
        self._breath_timer.timeout.connect(self._breath_tick)
        self._focus_timer = QTimer(self)
        self._focus_timer.timeout.connect(self._focus_tick)
        self._breath_started = 0.0
        self._focus_end = 0.0
        self._focus_label = ""
        self.setWindowTitle("🌿 Momenti per te")
        self.setMinimumSize(410, 520)
        self.setStyleSheet(_STYLE)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)
        title = QLabel("🌿 Un momento per te")
        title.setObjectName("title")
        root.addWidget(title)
        subtitle = QLabel(
            "Solo se ti va. Niente obiettivi, classifiche o serie da mantenere: "
            "tutto resta su questo dispositivo."
        )
        subtitle.setObjectName("subtitle")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        home = QWidget()
        home_layout = QVBoxLayout(home)
        home_layout.setContentsMargins(0, 6, 0, 0)
        home_layout.setSpacing(8)
        for text, handler in (
            ("💛 Come stai?", self._checkin),
            ("🌬️ Un respiro lento", self._breathe),
            ("⏳ Concentrazione e pause", self._focus),
            ("🌤️ Una routine gentile", self._routine),
            ("🌻 Un ricordo bello", self._gratitude),
            ("📖 I tuoi ricordi locali", self._memories),
        ):
            button = QPushButton(text)
            button.clicked.connect(handler)
            home_layout.addWidget(button)
        home_layout.addStretch(1)
        self.stack.addWidget(home)

        detail = QWidget()
        self.detail_layout = QVBoxLayout(detail)
        self.detail_layout.setContentsMargins(0, 6, 0, 0)
        self.detail_layout.setSpacing(8)
        self.stack.addWidget(detail)

        self.family_box = QCheckBox(
            "👨‍👩‍👧 Modalità famiglia: niente testo libero verso servizi online"
        )
        self.family_box.setChecked(self._family)
        self.family_box.toggled.connect(self._set_family)
        root.addWidget(self.family_box)
        self.reminders_box = QCheckBox(
            "💧 Promemoria gentili ogni 45 minuti, solo con Penny aperta"
        )
        self.reminders_box.setChecked(bool(reminders))
        self.reminders_box.toggled.connect(self.reminders_changed.emit)
        root.addWidget(self.reminders_box)

        bottom = QHBoxLayout()
        self.back_button = QPushButton("← Indietro")
        self.back_button.clicked.connect(self._home)
        self.back_button.setVisible(False)
        bottom.addWidget(self.back_button)
        bottom.addStretch(1)
        close = QPushButton("Chiudi")
        close.clicked.connect(self.close)
        bottom.addWidget(close)
        root.addLayout(bottom)

    # ------------------------------------------------------------- utilità
    def _clear_detail(self):
        self._stop_timers()
        while self.detail_layout.count():
            item = self.detail_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def _show_detail(self, title: str, text: str = ""):
        self._clear_detail()
        heading = QLabel(title)
        heading.setObjectName("title")
        heading.setWordWrap(True)
        self.detail_layout.addWidget(heading)
        if text:
            intro = QLabel(text)
            intro.setObjectName("subtitle")
            intro.setWordWrap(True)
            self.detail_layout.addWidget(intro)
        self.stack.setCurrentIndex(1)
        self.back_button.setVisible(True)

    def _home(self):
        self._clear_detail()
        self.stack.setCurrentIndex(0)
        self.back_button.setVisible(False)

    def _stop_timers(self):
        self._breath_timer.stop()
        self._focus_timer.stop()

    def _add_button(self, text: str, handler):
        button = QPushButton(text)
        button.clicked.connect(handler)
        self.detail_layout.addWidget(button)
        return button

    def sync_family(self, enabled: bool):
        """Allinea il pannello quando la modalità cambia dal menù del pet."""
        self._family = bool(enabled)
        self.family_box.blockSignals(True)
        self.family_box.setChecked(self._family)
        self.family_box.blockSignals(False)
        self._home()  # niente campi liberi rimasti aperti da prima

    def sync_reminders(self, enabled: bool):
        self.reminders_box.blockSignals(True)
        self.reminders_box.setChecked(bool(enabled))
        self.reminders_box.blockSignals(False)

    def _set_family(self, enabled: bool):
        self._family = bool(enabled)
        self.family_changed.emit(self._family)
        self._home()
        self.say.emit(
            "Modalità famiglia attiva: risposte locali e scelte guidate. 👨‍👩‍👧"
            if self._family
            else "Modalità famiglia disattivata."
        )

    # ------------------------------------------------------------- check-in
    def _checkin(self):
        self._show_detail("💛 Come stai?", "Puoi rispondere o chiudere: non c'è nessun obbligo.")
        for mood in ("Sereno", "Stanco", "Un po' giù", "Agitato", "Così così"):
            self._add_button(mood, lambda _=False, m=mood: self._mood(m))

    def _mood(self, mood: str):
        self.profile.add_moment("checkin", mood=mood)
        replies = {
            "Sereno": "Che bello! Goditi questo momento, senza dover fare altro. 🌤️",
            "Stanco": "Allora andiamo piano. Una pausa breve o un bicchiere d'acqua. 💛",
            "Un po' giù": "Mi dispiace. Non devi risolverlo adesso: posso starti vicino.",
            "Agitato": "Facciamo spazio a un attimo di calma, se ti va. 🍃",
            "Così così": "Va bene anche così. Non serve essere sempre al top. 🌤️",
        }
        message = replies.get(mood, "Grazie per avermelo detto. Sono qui con te. 💛")
        self.say.emit(message)
        self._show_detail("💛 Grazie", message)
        self._add_button("🌬️ Respiriamo insieme", self._breathe)
        self._add_button("🌻 Pensa a una cosa bella", self._gratitude)

    # ------------------------------------------------------------- respiro
    def _breathe(self):
        self._show_detail(
            "🌬️ Un respiro lento",
            "Tre giri: inspira 4, trattieni 2, espira 6. Se non è comodo, "
            "torna al tuo respiro normale.",
        )
        self.phase = QLabel("Pronti? 🌿")
        self.phase.setObjectName("phase")
        self.phase.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail_layout.addWidget(self.phase)
        self._breath_started = time.monotonic()
        self._breath_timer.start(200)
        self._breath_tick()

    def _breath_tick(self):
        elapsed = (time.monotonic() - self._breath_started) * 1000
        if elapsed >= 36000:
            self._breath_timer.stop()
            self.phase.setText("Finito 🌿")
            self.profile.add_moment("respiro")
            self._add_button("↻ Ancora una volta", self._breathe)
            return
        at = elapsed % 12000
        if at < 4000:
            name, left = "Inspira", int((4000 - at) / 1000) + 1
        elif at < 6000:
            name, left = "Trattieni", int((6000 - at) / 1000) + 1
        else:
            name, left = "Espira", int((12000 - at) / 1000) + 1
        self.phase.setText(f"{name}… {left}")

    # ------------------------------------------------------------- timer
    def _focus(self):
        self._show_detail(
            "⏳ Concentrazione e pause",
            "Un timer discreto mentre il pannello è aperto: niente notifiche e niente obiettivi.",
        )
        self._add_button("🎯 10 minuti per una cosa", lambda: self._start_focus(10, "Una cosa"))
        self._add_button(
            "🎯 25 minuti di concentrazione", lambda: self._start_focus(25, "Concentrazione")
        )
        self._add_button("☕ 5 minuti di pausa", lambda: self._start_focus(5, "Pausa"))
        self._add_button(
            "💧 Acqua e movimento adesso",
            lambda: self.say.emit("Un sorso d'acqua e due spalle morbide. 💧"),
        )
        self.focus_status = QLabel("Nessun timer in corso.")
        self.focus_status.setObjectName("subtitle")
        self.focus_status.setWordWrap(True)
        self.detail_layout.addWidget(self.focus_status)

    def _start_focus(self, minutes: int, label: str):
        self._focus_label = label
        self._focus_end = time.monotonic() + minutes * 60
        self.focus_status.setText(f"{label}: {minutes}:00")
        self._focus_timer.start(1000)
        self.say.emit(f"{label}: timer avviato. Resto qui senza disturbare.")

    def _focus_tick(self):
        left = max(0, int(self._focus_end - time.monotonic()))
        if left <= 0:
            self._focus_timer.stop()
            self.focus_status.setText(f"{self._focus_label}: finito. Fai come preferisci. 🌿")
            self.say.emit(
                f"{self._focus_label}: è passato il tempo. Puoi continuare o fare una pausa."
            )
            return
        self.focus_status.setText(f"{self._focus_label}: {left // 60}:{left % 60:02d} rimanenti")

    # ------------------------------------------------------------- routine
    def _routine(self):
        self._show_detail(
            "🌤️ Una routine gentile", "Non devi completare nulla: è solo un promemoria leggero."
        )
        self._add_button("🌅 Mattino", lambda: self._show_routine("mattino"))
        self._add_button("🌙 Sera", lambda: self._show_routine("sera"))

    def _show_routine(self, kind: str):
        steps = (
            [
                "Un respiro lento e un sorso d'acqua 💧",
                "Guarda fuori e trova una cosa bella 🌤️",
                "Scegli una sola priorità per oggi 🎯",
            ]
            if kind == "mattino"
            else [
                "Abbassa un po' le luci e rallenta 🌙",
                "Pensa a una cosa buona di oggi 🌻",
                "Prepara il necessario per domani, poi stacca 🧺",
            ]
        )
        self._show_detail("🌅 Mattino leggero" if kind == "mattino" else "🌙 Sera tranquilla")
        for step in steps:
            button = self._add_button(step, lambda: None)
            button.setCheckable(True)
            button.toggled.connect(
                lambda on, b=button, text=step: b.setText(("✅ " if on else "") + text)
            )
        self._add_button("Grazie, basta così 💛", self._routine_done)

    def _routine_done(self):
        self.say.emit("Va bene così. Ci vediamo quando ti va! 💛")
        self._home()

    # ------------------------------------------------------------- ricordi
    def _gratitude(self):
        self._show_detail("🌻 Un ricordo bello", "Una cosa piccola e bella di oggi, solo per te.")
        if self._family:
            for text in (
                "Un momento con qualcuno 💛",
                "Qualcosa di buono 🍓",
                "Un gioco o una risata 😄",
                "Un posto tranquillo 🌳",
            ):
                self._add_button(text, lambda _=False, value=text: self._save_gratitude(value))
            return
        self.gratitude_input = QLineEdit()
        self.gratitude_input.setMaxLength(160)
        self.gratitude_input.setPlaceholderText("Per esempio: il sole sul tavolo…")
        self.gratitude_input.returnPressed.connect(
            lambda: self._save_gratitude(self.gratitude_input.text())
        )
        self.detail_layout.addWidget(self.gratitude_input)
        self._add_button("Conserva", lambda: self._save_gratitude(self.gratitude_input.text()))
        self.gratitude_input.setFocus()

    def _save_gratitude(self, text: str):
        clean = (text or "").strip()[:160]
        if not clean:
            return
        self.profile.add_moment("gratitudine", text=clean)
        self.say.emit("Conservato fra i tuoi ricordi locali. 🌻")
        self._memories()

    def _memories(self):
        self._show_detail("📖 I tuoi ricordi locali", "Puoi eliminare una voce o tutto.")
        moments = list(enumerate(self.profile.moments()))
        if not moments:
            empty = QLabel("Ancora nessun momento conservato. Va benissimo così. 🌱")
            empty.setObjectName("subtitle")
            empty.setWordWrap(True)
            self.detail_layout.addWidget(empty)
        else:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            container = QWidget()
            box = QVBoxLayout(container)
            for index, moment in reversed(moments):
                row = QHBoxLayout()
                when = time.strftime("%d %b", time.localtime(moment.get("at", time.time())))
                if moment.get("kind") == "gratitudine":
                    what = f"🌻 {moment.get('text', '')}"
                elif moment.get("kind") == "checkin":
                    what = f"💛 Mi sentivo: {moment.get('mood', '')}"
                else:
                    what = "🌬️ Un momento di respiro"
                label = QLabel(f"{when} · {what}")
                label.setWordWrap(True)
                row.addWidget(label, 1)
                delete = QPushButton("✕")
                delete.setFixedWidth(38)
                delete.setToolTip("Elimina questo ricordo")
                delete.clicked.connect(lambda _=False, i=index: self._delete_moment(i))
                row.addWidget(delete)
                box.addLayout(row)
            box.addStretch(1)
            scroll.setWidget(container)
            self.detail_layout.addWidget(scroll, 1)
        self._add_button("🗑 Dimentica tutti i dati", self._erase)

    def _delete_moment(self, index: int):
        self.profile.delete_moment(index)
        self._memories()

    def _erase(self):
        answer = QMessageBox.question(
            self,
            "Dimenticare i dati?",
            "Vuoi cancellare nomi, risposte, preferenze e ricordi da questo dispositivo?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.profile.erase_local_data()
        self.family_box.setChecked(False)
        self.reminders_box.setChecked(False)
        self.erased.emit()
        self.say.emit("Memoria locale cancellata. Ricominciamo! 🌱")
        self._home()

    def closeEvent(self, event):
        self._stop_timers()
        super().closeEvent(event)
