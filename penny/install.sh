#!/usr/bin/env bash
# Penny — installatore per Ubuntu / Debian e derivati.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

echo "📎 Installazione di Penny — il compagno Linux"
echo

# --- controlli ---
if ! command -v python3 >/dev/null; then
    echo "❌ Serve Python 3.10+. Su Ubuntu: sudo apt install python3 python3-venv"
    exit 1
fi

PYVER=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || {
    echo "❌ Python $PYVER troppo vecchio: serve 3.10+"
    exit 1
}

# --- ambiente virtuale ---
if [ ! -d .venv ]; then
    echo "→ Creo l'ambiente virtuale (.venv)…"
    python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate

echo "→ Installo le dipendenze Python…"
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt
# Installa anche il comando `penny` dentro l'ambiente virtuale.
pip install --quiet --no-deps -e "$HERE/.."

# solver opzionale per la sfida di duck.ai
if command -v node >/dev/null 2>&1; then
    echo "✓ Node.js trovato: la sfida di duck.ai si risolve da sola."
else
    echo "→ Node.js assente: provo a installare mini-racer come solver…"
    pip install --quiet mini-racer 2>/dev/null \
        || pip install --quiet quickjs 2>/dev/null \
        || echo "⚠ Nessun solver JS: Penny funzionerà in modalità offline (consigliato: sudo apt install nodejs)"
fi

# --- icona ---
ICON="$HERE/penny.png"
python3 - <<'PYEOF'
import os
here = os.path.dirname(os.path.abspath(__file__)) if '__file__' in dir() else os.getcwd()
try:
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QPixmap, QPainter, QColor, QPen, QPainterPath
    from PySide6.QtCore import Qt
    import sys
    app = QApplication(sys.argv)
    pix = QPixmap(128, 128)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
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
    p.end()
    pix.save(os.path.join("penny.png"))
    print("✓ Icona creata")
except Exception as e:
    print(f"⚠ Icona non creata ({e}): uso il default")
PYEOF

# --- lanciatore desktop ---
APP_DIR="$HOME/.local/share/applications"
mkdir -p "$APP_DIR"
cat > "$APP_DIR/penny.desktop" <<EOF
[Desktop Entry]
Name=Penny & Friends
GenericName=Amici del desktop
Comment=Penny, Nina e Buddy: tre amici che vivono sul tuo schermo
Exec=$HERE/.venv/bin/penny
TryExec=$HERE/.venv/bin/penny
Path=$HERE
Icon=$ICON
Terminal=false
Type=Application
Categories=Utility;Education;Game;
Keywords=pet;compagnia;bambini;tamagotchi;penny;
StartupNotify=false
StartupWMClass=Penny
EOF
update-desktop-database "$APP_DIR" 2>/dev/null || true

# comando breve ~/.local/bin/penny
BIN_DIR="$HOME/.local/bin"
mkdir -p "$BIN_DIR"
cat > "$BIN_DIR/penny" <<EOF
#!/usr/bin/env bash
exec "$HERE/.venv/bin/penny" "\$@"
EOF
chmod +x "$BIN_DIR/penny"

echo
echo "✅ Fatto! Trovi «Penny & Friends» nel menu applicazioni."
echo "   Avvio rapido:  penny"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) echo "   (aggiungi $BIN_DIR al PATH se il comando non viene trovato)";;
esac
echo
echo "📎 Consigli:"
echo "   - Node.js per le chat AI:  sudo apt install nodejs"
echo "   - Icona del vassoio su GNOME:  sudo apt install gnome-shell-extension-appindicator"
