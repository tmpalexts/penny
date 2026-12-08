#!/usr/bin/env python3
"""Schermata ufficiale: Nina, Buddy e Penny resi dai modelli 3D reali."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "penny"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
logging.basicConfig(level=logging.ERROR)

from PySide6.QtCore import QPoint, QSettings, Qt  # noqa: E402
from PySide6.QtGui import (  # noqa: E402
    QColor,
    QLinearGradient,
    QPainter,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication  # noqa: E402

from penny.app import World  # noqa: E402

OUT = ROOT / "penny" / "screenshots"
W, H = 1280, 720
FLOOR = H - 110


def desktop() -> QPixmap:
    image = QPixmap(W, H)
    painter = QPainter(image)
    gradient = QLinearGradient(0, 0, W, H)
    gradient.setColorAt(0, QColor("#465372"))
    gradient.setColorAt(1, QColor("#1c2438"))
    painter.fillRect(image.rect(), gradient)
    # Aloni chiari dietro i personaggi: anche Nina, scura, resta leggibile.
    for x, color in ((370, "#a9c7e8"), (670, "#f2d6ae"), (980, "#b8d8ef")):
        glow = QRadialGradient(x, 420, 250)
        glow.setColorAt(0.0, QColor(color + "66"))
        glow.setColorAt(0.55, QColor(color + "24"))
        glow.setColorAt(1.0, QColor(color + "00"))
        painter.fillRect(image.rect(), glow)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(255, 255, 255, 18))
    painter.drawRoundedRect(50, 50, 460, 330, 14, 14)
    painter.setBrush(QColor(255, 255, 255, 24))
    painter.drawRoundedRect(50, 50, 460, 42, 12, 12)
    for i in range(7):
        painter.setBrush(QColor(255, 255, 255, 28 + (i % 3) * 12))
        painter.drawRoundedRect(80, 120 + i * 38, 220 + (i * 53) % 160, 12, 5, 5)
    painter.setBrush(QColor(255, 255, 255, 22))
    painter.drawRoundedRect(640, 90, 540, 270, 14, 14)
    painter.setBrush(QColor(150, 190, 170, 55))
    painter.drawRect(0, FLOOR, W, H - FLOOR)
    painter.setBrush(QColor(255, 255, 255, 34))
    painter.drawRect(0, FLOOR, W, 2)
    painter.end()
    return image


def grab(widget) -> QPixmap:
    pixmap = QPixmap(widget.size())
    pixmap.fill(Qt.GlobalColor.transparent)
    widget.render(pixmap)
    return pixmap


def main() -> int:
    app = QApplication.instance() or QApplication(["penny-showcase"])
    app.setApplicationName("Penny")
    app.setOrganizationName("Penny")
    settings = QSettings()
    settings.clear()
    world = World(settings, ["demo"])
    world.build("nina")
    windows = {window.character_key: window for window in world.wins}
    for window in world.wins:
        window.brain._timer.stop()
        window.brain._needs.stop()
        window.custom_floor = FLOOR - window.height()
        window.hide()
    app.processEvents()

    base = desktop()
    canvas = base.copy()
    painter = QPainter(canvas)
    placements = (("nina", 250), ("buddy", 535), ("penny", 850))
    for key, x in placements:
        window = windows[key]
        window.move(x, window.floor_y())
        window.show()
        app.processEvents()
        painter.drawPixmap(window.pos() - QPoint(20, 20), grab(window))
    painter.end()
    OUT.mkdir(parents=True, exist_ok=True)
    destination = OUT / "tutti_insieme.png"
    if not canvas.save(str(destination)):
        raise SystemExit(f"Impossibile scrivere {destination}")
    print(f"✓ {destination.relative_to(ROOT)}")
    for window in world.wins:
        window.hide()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
