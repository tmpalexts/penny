"""
chatpanel.py — pannello di chat di Penny & Friends: cronologia, input e selettore modello.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .duckai import MODELS

_STYLE = """
QWidget#ChatPanel {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #262a3a, stop:1 #1c1f2c);
    border: 1px solid #3a3f55;
    border-radius: 14px;
}
QLabel#HeaderTitle { color: #e8eaf2; font-size: 13px; font-weight: bold; }
QLabel#StatusLine { color: #8d93a8; font-size: 10px; }
QScrollArea { border: none; background: transparent; }
QWidget#ChatArea { background: transparent; }
QLabel[role="msg"] {
    border-radius: 10px;
    padding: 8px 11px;
    font-size: 12px;
}
QLineEdit {
    background: #2c3145;
    border: 1px solid #454c66;
    border-radius: 9px;
    padding: 8px 11px;
    color: #e8eaf2;
    font-size: 12px;
}
QLineEdit:focus { border-color: #6c7bff; }
QPushButton#SendBtn {
    background: #5b6cff;
    color: white;
    border: none;
    border-radius: 9px;
    padding: 8px 15px;
    font-size: 12px;
    font-weight: bold;
}
QPushButton#SendBtn:hover { background: #6c7bff; }
QPushButton#SendBtn:disabled { background: #3a4058; color: #7a8098; }
QComboBox {
    background: #2c3145;
    border: 1px solid #454c66;
    border-radius: 7px;
    padding: 4px 8px;
    color: #c8cde0;
    font-size: 10px;
}
QComboBox QAbstractItemView { background: #2c3145; color: #c8cde0; selection-background-color: #454c66; }
QPushButton#IconBtn {
    background: transparent;
    border: none;
    color: #8d93a8;
    font-size: 13px;
    padding: 2px 6px;
}
QPushButton#IconBtn:hover { color: #e8eaf2; }
"""


class MessageBubble(QWidget):
    def __init__(self, text: str, mine: bool, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 3, 4, 3)
        self.label = QLabel(text)
        lab = self.label
        lab.setWordWrap(True)
        lab.setTextFormat(Qt.TextFormat.PlainText)
        lab.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        lab.setMaximumWidth(300)
        lab.setProperty("role", "msg")
        lab.setAccessibleName(("Tu: " if mine else "Amico: ") + text)
        if mine:
            lab.setStyleSheet(
                "background:#5b6cff; color:#ffffff; border-radius:10px; padding:8px 11px; font-size:12px;"
            )
            lay.addStretch(1)
            lay.addWidget(lab)
        else:
            lab.setStyleSheet(
                "background:#343a52; color:#e8eaf2; border-radius:10px; padding:8px 11px; font-size:12px;"
            )
            lay.addWidget(lab)
            lay.addStretch(1)

    def set_text(self, text: str):
        self.label.setText(text)
        self.label.setAccessibleName(text)


class ChatPanel(QWidget):
    submitted = Signal(str)
    model_changed = Signal(str)
    reset_requested = Signal()
    stop_requested = Signal()
    retry_requested = Signal()
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(
            parent,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setObjectName("ChatPanel")
        self.setStyleSheet(_STYLE)
        self.setMinimumSize(360, 470)
        self.resize(380, 510)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(9)

        # ---- header ----
        head = QHBoxLayout()
        title_box = QVBoxLayout()
        self._title = QLabel("🖊️  Penny & Friends — amici del desktop")
        self._title.setObjectName("HeaderTitle")
        self._title.setAccessibleName("Penny & Friends, amici del desktop")
        self._status = QLabel("duck.ai · pronto")
        self._status.setObjectName("StatusLine")
        self._status.setAccessibleName("Stato della conversazione")
        title_box.addWidget(self._title)
        title_box.addWidget(self._status)
        head.addLayout(title_box)
        head.addStretch(1)

        self.model_box = QComboBox()
        self.model_box.setAccessibleName("Modello duck.ai")
        self.model_box.setAccessibleDescription("Sceglie il modello usato per le risposte online.")
        for label, mid in MODELS.items():
            self.model_box.addItem(label, mid)
        self.model_box.currentIndexChanged.connect(
            lambda i: self.model_changed.emit(self.model_box.itemData(i))
        )
        head.addWidget(self.model_box)

        web_btn = QPushButton("duck.ai ↗")
        web_btn.setObjectName("IconBtn")
        web_btn.setToolTip("Apri il sito ufficiale duck.ai nel browser")
        web_btn.setAccessibleName("Apri il sito ufficiale duck.ai nel browser")
        web_btn.clicked.connect(self.open_duckai_site)
        head.addWidget(web_btn)

        reset_btn = QPushButton("⟳")
        reset_btn.setObjectName("IconBtn")
        reset_btn.setToolTip("Nuova conversazione (Ctrl+R)")
        reset_btn.setAccessibleName("Nuova conversazione")
        reset_btn.setAccessibleDescription("Cancella il contesto e ricomincia da zero.")
        reset_btn.setShortcut(QKeySequence("Ctrl+R"))
        reset_btn.clicked.connect(self.reset_requested.emit)
        head.addWidget(reset_btn)

        close_btn = QPushButton("✕")
        close_btn.setObjectName("IconBtn")
        close_btn.setToolTip("Chiudi (Esc)")
        close_btn.setAccessibleName("Chiudi la chat")
        close_btn.clicked.connect(self.close)
        head.addWidget(close_btn)
        root.addLayout(head)

        # ---- cronologia ----
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setAccessibleName("Cronologia della conversazione")
        self._scroll.setAccessibleDescription(
            "Messaggi scambiati con l'amico; le risposte arrivano in streaming."
        )
        self._area = QWidget()
        self._area.setObjectName("ChatArea")
        self._lay = QVBoxLayout(self._area)
        self._lay.setContentsMargins(2, 4, 2, 4)
        self._lay.setSpacing(5)
        self._lay.addStretch(1)  # in fondo: i messaggi partono dall'alto
        self._scroll.setWidget(self._area)
        root.addWidget(self._scroll, 1)

        # ---- input ----
        row = QHBoxLayout()
        self._input = QLineEdit()
        self._input.setPlaceholderText("Scrivi qualcosa…")
        self._input.setAccessibleName("Scrivi un messaggio per l'amico")
        self._input.setAccessibleDescription("Premi Invio per inviare; Esc chiude la chat.")
        self._input.returnPressed.connect(self._send)
        row.addWidget(self._input, 1)
        self._send_btn = QPushButton("Invia")
        self._send_btn.setObjectName("SendBtn")
        self._send_btn.setAccessibleName("Invia messaggio")
        self._send_btn.setToolTip("Invia il messaggio (Invio)")
        self._send_btn.clicked.connect(self._send_or_stop)
        row.addWidget(self._send_btn)
        self._retry_btn = QPushButton("Riprova")
        self._retry_btn.setObjectName("IconBtn")
        self._retry_btn.setAccessibleName("Riprova l'ultima risposta")
        self._retry_btn.setVisible(False)
        self._retry_btn.clicked.connect(self.retry_requested.emit)
        row.addWidget(self._retry_btn)
        root.addLayout(row)
        self.setTabOrder(self._input, self._send_btn)
        self.setTabOrder(self._send_btn, self._retry_btn)
        self.setTabOrder(self._retry_btn, self.model_box)
        self.setTabOrder(self.model_box, reset_btn)
        self.setTabOrder(reset_btn, close_btn)

        self._thinking_bubble = None
        self._stream_bubble = None
        self._busy = False

    # ------------------------------------------------------------------ API

    @staticmethod
    def open_duckai_site():
        """Alternativa sempre disponibile: il servizio ufficiale nel browser."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl("https://duck.ai/"))

    def set_status(self, text: str, detail: str = ""):
        self._status.setText(text)
        self._status.setToolTip(detail or "")
        self._status.setAccessibleDescription(detail or text)

    def set_persona(self, name: str, emoji: str):
        self._title.setText(f"{emoji}  {name} — amici del desktop")

    def set_busy(self, busy: bool):
        self._busy = bool(busy)
        self._input.setEnabled(not busy)
        self._send_btn.setText("■ Stop" if busy else "Invia")
        self._send_btn.setToolTip("Interrompi la risposta" if busy else "Invia il messaggio")
        self._send_btn.setAccessibleName("Interrompi la risposta" if busy else "Invia messaggio")
        self._send_btn.setEnabled(True)

    def set_retry_available(self, available: bool):
        self._retry_btn.setVisible(bool(available))

    def clear_history(self):
        """Rimuove anche la cronologia visibile (usato da «Dimentica i dati»)."""
        self._clear_thinking()
        self._stream_bubble = None
        while self._lay.count() > 1:  # l'ultimo elemento è lo stretch
            item = self._lay.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._input.clear()
        self.set_busy(False)

    def add_message(self, text: str, mine: bool):
        self._clear_thinking()
        bubble = MessageBubble(text, mine)
        self._lay.insertWidget(self._lay.count() - 1, bubble)  # prima dello stretch finale
        self._scroll_to_bottom()
        return bubble

    def start_stream_message(self):
        """Crea la bolla che si riempie con i token, senza aspettare la fine."""
        self._clear_thinking()
        if self._stream_bubble is None:
            self._stream_bubble = self.add_message("", mine=False)
        return self._stream_bubble

    def append_stream(self, token: str):
        if self._stream_bubble is None:
            self.start_stream_message()
        self._stream_bubble.set_text(self._stream_bubble.label.text() + token)
        self._scroll_to_bottom()

    def finish_stream(self):
        self._stream_bubble = None

    def _clear_thinking(self):
        if self._thinking_bubble is not None:
            self._lay.removeWidget(self._thinking_bubble)
            self._thinking_bubble.deleteLater()
            self._thinking_bubble = None

    def show_thinking(self):
        bubble = self.add_message("• • •", mine=False)
        self._thinking_bubble = bubble

    def select_model(self, model_id: str):
        idx = self.model_box.findData(model_id)
        if idx >= 0:
            self.model_box.blockSignals(True)
            self.model_box.setCurrentIndex(idx)
            self.model_box.blockSignals(False)

    # ------------------------------------------------------------ interni

    def _send_or_stop(self):
        if self._busy:
            self.stop_requested.emit()
            return
        self._send()

    def _send(self):
        if self._busy:
            return
        text = self._input.text().strip()
        if not text:
            return
        self._input.clear()
        self._retry_btn.setVisible(False)
        self.add_message(text, mine=True)
        self.submitted.emit(text)

    def _scroll_to_bottom(self):
        from PySide6.QtCore import QTimer

        def go():
            bar = self._scroll.verticalScrollBar()
            bar.setValue(bar.maximum())

        QTimer.singleShot(0, go)

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self.closed.emit()
        super().closeEvent(event)
