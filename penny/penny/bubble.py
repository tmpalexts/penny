"""
bubble.py — il fumetto dei personaggi, con effetto macchina da scrivere.
L'ombra è disegnata a mano: niente QGraphicsDropShadowEffect (che ritaglia
il contenuto ai bordi del widget).
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class SpeechBubble(QWidget):
    """Bolla con coda puntata verso il personaggio (basso-destra)."""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._full_text = ""
        self._shown = ""
        self._typing = False
        self._visible_chars = 0
        self.setMinimumSize(180, 70)
        self.setMaximumWidth(350)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName("Fumetto del personaggio")
        self.setAccessibleDescription(
            "Messaggio di Penny o dei suoi amici. Premi Invio per aprire la chat, "
            "Esc per chiudere il fumetto."
        )

        self._typewriter = QTimer(self)
        self._typewriter.timeout.connect(self._advance)

    # ------------------------------------------------------------------ API

    def say(self, text: str, instant: bool = False):
        self._typewriter.stop()
        self._full_text = text.strip()
        self._shown = ""
        self._visible_chars = 0
        self._typing = True
        self.setAccessibleName(f"Messaggio: {self._full_text}")
        self.resize(*self._compute_size())
        self.update()
        if instant or len(self._full_text) <= 40:
            self._visible_chars = len(self._full_text)
            self._typing = False
            self._shown = self._full_text
            self.resize(*self._compute_size())
            self.update()
        else:
            self._typewriter.start(14)

    def thinking(self):
        self.say("• • •", instant=True)

    def hide_bubble(self):
        self._typewriter.stop()
        self.hide()

    # ------------------------------------------------------------ interni

    def _advance(self):
        if self._visible_chars < len(self._full_text):
            self._visible_chars += 2
            self._shown = self._full_text[: self._visible_chars]
            self.resize(*self._compute_size())
            self.update()
        else:
            self._typewriter.stop()
            self._typing = False

    def sizeHint(self):
        from PySide6.QtCore import QSize

        w, h = self._compute_size()
        return QSize(int(w), int(h))

    def _font(self) -> QFont:
        font = QFont(self.font())
        font.setPointSizeF(10.5)
        return font

    def _compute_size(self):
        fm = QFontMetricsF(self._font())
        text = self._shown or self._full_text or " "
        natural = fm.horizontalAdvance(text.replace("\n", " "))
        width = min(max(natural + 52, 190), 350.0)
        # misura al largo di disegno (conservativo): niente tagli
        rect = fm.boundingRect(QRectF(0, 0, width - 52, 100000), Qt.TextFlag.TextWordWrap, text)
        return int(width), int(rect.height() + 62)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = self.width(), self.height()
        body = QRectF(10, 8, w - 20, h - 34)
        radius = 16.0

        path = QPainterPath()
        path.addRoundedRect(body, radius, radius)

        # coda verso il personaggio (basso-destra)
        tail = QPainterPath()
        tail.moveTo(w - 72, body.bottom() - 1)
        tail.lineTo(w - 42, body.bottom() + 16)
        tail.lineTo(w - 52, body.bottom() - 1)
        tail.closeSubpath()
        path = path.united(tail)

        # ombra morbida in tre passate (finto blur)
        p.setPen(Qt.PenStyle.NoPen)
        for i, alpha in enumerate((22, 26, 30)):
            p.setBrush(QColor(8, 10, 22, alpha))
            m = 8 - i * 2.4
            shadow_path = QPainterPath()
            shadow_path.addRoundedRect(
                QRectF(
                    body.x() + 1 + i * 0.8,
                    body.y() + 4 + i * 1.6,
                    body.width() - 2 + m,
                    body.height() - 2 + m,
                ),
                radius + 2,
                radius + 2,
            )
            p.drawPath(shadow_path)

        # corpo
        from PySide6.QtGui import QLinearGradient

        grad = QLinearGradient(body.x(), body.y(), body.x(), body.bottom())
        grad.setColorAt(0.0, QColor("#ffffff"))
        grad.setColorAt(1.0, QColor("#eef0f6"))
        p.setPen(QPen(QColor("#b9bfcf"), 1.6))
        p.setBrush(grad)
        p.drawPath(path)

        # testo
        p.setPen(QColor("#2b2e3a"))
        p.setFont(self._font())
        text_rect = QRectF(body.x() + 14, body.y() + 12, body.width() - 28, body.height() - 22)
        p.drawText(text_rect, Qt.TextFlag.TextWordWrap, self._shown)

        # cursore lampeggiante durante la scrittura
        if self._typing:
            br = p.boundingRect(text_rect, Qt.TextFlag.TextWordWrap, self._shown)
            cx = br.right() + 2
            cy = min(br.bottom() - 2, body.bottom() - 8)
            if int(self._visible_chars / 3) % 2 == 0:
                p.fillRect(QRectF(cx, cy - 9, 2.5, 11), QColor("#2b2e3a"))

        p.end()

    def mousePressEvent(self, event):
        self.clicked.emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.hide_bubble()
            event.accept()
            return
        super().keyPressEvent(event)
