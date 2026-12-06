"""
quickmenu.py — Il menù rapido di Penny & Friends.

Tieni premuto sul pet (o sulla penna) e si apre questo menù:
- ⚡ AZIONI OFFLINE — tutto locale, funziona anche senza internet
- 💬 CASELLA PER LE DOMANDE — la domanda parte su duck.ai e la risposta
  arriva nel FUMETTO del pet, come una vera chiacchierata!
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

CARD = "background: rgba(30,35,52,242); border: 1px solid rgba(255,255,255,36);"
BTN = """
    QPushButton {
        background: rgba(255,255,255,16); color: #eef1f8;
        border: 1px solid rgba(255,255,255,26); border-radius: 10px;
        padding: 8px 6px; font-size: 11px;
    }
    QPushButton:hover { background: rgba(120,170,255,60); }
    QPushButton:pressed { background: rgba(120,170,255,110); }
"""
INPUT = """
    QLineEdit {
        background: rgba(255,255,255,14); color: #eef1f8;
        border: 1px solid rgba(255,255,255,30); border-radius: 10px;
        padding: 7px 10px; font-size: 11px;
    }
    QLineEdit:focus { border-color: rgba(130,180,255,140); }
"""


class QuickMenu(QWidget):
    """Menù a comparsa: azioni offline + domande a duck.ai."""

    offline = Signal(str)  # chiave azione offline ("tip", "joke", …)
    asked = Signal(str)  # domanda per duck.ai
    trained = Signal()  # apri il menù Addestramento (domande a risposta cliccabile)
    closed = Signal()

    ACTIONS = [
        ("tip", "💡\nSuggerimento"),
        ("joke", "😄\nBattuta"),
        ("greet", "👋\nCiao!"),
        ("sound", "🎵\nMelodia hover"),
        ("dance", "🎵\nBalla"),
        ("nap", "💤\nPisolino"),
        ("ball", "🎾\nPalla"),
        ("cookie", "🍪\nBiscotto"),
        ("follow", "🖱️\nSegui"),
        ("home", "🏠\nA casa"),
        ("well", "🌿\nMomenti"),
        ("train", "🎓\nAddestramento"),
    ]

    def __init__(self, info: dict, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(318)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(9)

        # intestazione: chi è
        title = QLabel(f"{info.get('emoji', '✨')}  {info.get('name', 'Amico')}")
        title.setStyleSheet(
            "color: #f4f7ff; font-size: 14px; font-weight: 700;"
            " background: transparent; border: none;"
        )
        title.setAccessibleName(f"Menu rapido di {info.get('name', 'Amico')}")
        root.addWidget(title)

        # azioni OFFLINE (sempre disponibili, anche senza internet)
        grid = QGridLayout()
        grid.setSpacing(7)
        for i, (key, label) in enumerate(self.ACTIONS):
            b = QPushButton(label)
            b.setStyleSheet(BTN)
            b.setFixedHeight(46)
            b.setAccessibleName(label.replace("\n", " "))
            b.clicked.connect(lambda _=False, k=key: self._action(k))
            grid.addWidget(b, i // 3, i % 3)
        root.addLayout(grid)

        # casella per le DOMANDE (duck.ai)
        row = QHBoxLayout()
        row.setSpacing(7)
        self._input = QLineEdit()
        self._input.setPlaceholderText("Chiedi qualcosa a duck.ai…")
        self._input.setAccessibleName("Fai una domanda a duck.ai")
        self._input.setAccessibleDescription("Premi Invio per inviare la domanda.")
        self._input.setStyleSheet(INPUT)
        self._input.returnPressed.connect(self._send)
        row.addWidget(self._input, 1)
        send = QPushButton("➤")
        send.setStyleSheet(BTN)
        send.setFixedWidth(42)
        send.setAccessibleName("Invia la domanda")
        send.setToolTip("Invia la domanda (Invio)")
        send.clicked.connect(self._send)
        row.addWidget(send)
        self._send_btn = send
        root.addLayout(row)

        self._input.setFocus()

    def set_family_mode(self, enabled: bool):
        """In famiglia niente testo libero verso servizi esterni."""
        self._input.setVisible(not enabled)
        self._send_btn.setVisible(not enabled)
        self._send_btn.setVisible(not enabled)

    # ------------------------------------------------------------- eventi
    def _send(self):
        text = self._input.text().strip()
        if text:
            self.asked.emit(text)
            self.close()

    def _action(self, key: str):
        if key == "train":
            self.trained.emit()
            self.close()
            return
        self.offline.emit(key)
        self.close()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        path = QPainterPath()
        path.addRoundedRect(1.0, 1.0, self.width() - 2.0, self.height() - 2.0, 16, 16)
        p.fillPath(path, QColor(30, 35, 52, 244))
        p.setPen(QColor(255, 255, 255, 36))
        p.drawPath(path)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.closed.emit()
