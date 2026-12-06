#!/usr/bin/env python3
"""Sostituisce il disegno dell'icona (graffetta → pennina Penny) in install.sh."""
import re

NEW = '''    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    from PySide6.QtGui import QPolygonF
    from PySide6.QtCore import QPointF
    import math
    p.setPen(Qt.PenStyle.NoPen)
    # punta metallica
    p.setBrush(QColor("#c7ccd8"))
    p.drawPolygon(QPolygonF([QPointF(53, 92), QPointF(75, 92), QPointF(64, 121)]))
    # corpo crema
    p.setBrush(QColor("#f2ead8"))
    p.drawRoundedRect(49, 58, 30, 38, 7, 7)
    # anello corallo
    p.setBrush(QColor("#e8785d"))
    p.drawRect(49, 52, 30, 9)
    # corpo menta
    p.setBrush(QColor("#8fb9c9"))
    p.drawRoundedRect(49, 18, 30, 37, 9, 9)
    # cappuccio e clip
    p.setBrush(QColor("#7aa4b5"))
    p.drawRoundedRect(47, 10, 34, 12, 5, 5)
    p.drawRoundedRect(77, 13, 6, 26, 3, 3)
    # stella oro (il marchio di Penny!)
    p.setBrush(QColor("#e8b64c"))
    star = QPolygonF()
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        r = 8 if i % 2 == 0 else 3.4
        star.append(QPointF(64 + r * math.cos(ang), 27 + r * math.sin(ang)))
    p.drawPolygon(star)
    # occhi simpatici
    p.setBrush(QColor("#171926"))
    p.drawEllipse(54, 38, 7, 8)
    p.drawEllipse(67, 38, 7, 8)
    p.setBrush(QColor("#ffffff"))
    p.drawEllipse(56, 36, 2.5, 2.5)
    p.drawEllipse(69, 36, 2.5, 2.5)
    p.end()'''

path = "/home/user/penny/install.sh"
src = open(path, encoding="utf-8").read()
pat = re.compile(r"    p = QPainter\(pix\).*?    p\.end\(\)", re.S)
assert pat.search(src), "blocco icona non trovato!"
src = pat.sub(lambda m: NEW, src, count=1)
open(path, "w", encoding="utf-8").write(src)
print("icona sostituita ✅")
