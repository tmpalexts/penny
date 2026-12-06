#!/usr/bin/env bash
# Installazione per utente di Penny & Friends (Linux).
# Supporta versioni affiancate e rollback senza toccare i dati personali.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${PENNY_PREFIX:-$HOME/.local}"
ACTION="install"
DESKTOP=1

while [[ $# -gt 0 ]]; do
    case "$1" in
        --prefix) PREFIX="$2"; shift 2 ;;
        --uninstall) ACTION="uninstall"; shift ;;
        --rollback) ACTION="rollback"; shift ;;
        --list-versions) ACTION="list"; shift ;;
        --no-desktop) DESKTOP=0; shift ;;
        -h|--help)
            cat <<'EOF'
Uso: install.sh [--prefix PERCORSO] [--rollback] [--list-versions]
                [--uninstall] [--no-desktop]

Le versioni sono installate in share/penny-and-friends/versions e il
collegamento "current" indica quella attiva. I dati del profilo e le
preferenze non vengono mai rimossi da questo script.
EOF
            exit 0
            ;;
        *) echo "Opzione sconosciuta: $1" >&2; exit 2 ;;
    esac
done

ROOT="$PREFIX/share/penny-and-friends"
VERSIONS_DIR="$ROOT/versions"
CURRENT_LINK="$ROOT/current"
PREVIOUS_FILE="$ROOT/previous"
BIN_DIR="$PREFIX/bin"
APPS_DIR="$PREFIX/share/applications"
ICONS_DIR="$PREFIX/share/icons/hicolor/256x256/apps"
DESKTOP_FILE="$APPS_DIR/penny-and-friends.desktop"
ICON_FILE="$ICONS_DIR/penny-and-friends.png"

current_version() {
    if [[ -L "$CURRENT_LINK" ]]; then
        basename "$(readlink -f "$CURRENT_LINK")"
    fi
}

activate_version() {
    local version="$1" previous="${2:-}"
    [[ -d "$VERSIONS_DIR/$version/Penny" ]] || {
        echo "Versione non installata: $version" >&2
        exit 1
    }
    ln -sfn "$VERSIONS_DIR/$version" "$CURRENT_LINK"
    mkdir -p "$BIN_DIR"
    ln -sfn "$CURRENT_LINK/Penny/Penny" "$BIN_DIR/penny"
    if [[ -n "$previous" && "$previous" != "$version" ]]; then
        printf '%s\n' "$previous" > "$PREVIOUS_FILE"
    fi
    echo "✓ Versione attiva: $version"
}

if [[ "$ACTION" == "list" ]]; then
    if [[ -d "$VERSIONS_DIR" ]]; then
        for dir in "$VERSIONS_DIR"/*; do
            [[ -d "$dir" ]] || continue
            marker=" "
            [[ "$(current_version)" == "$(basename "$dir")" ]] && marker="*"
            printf '%s %s\n' "$marker" "$(basename "$dir")"
        done
    fi
    exit 0
fi

if [[ "$ACTION" == "uninstall" ]]; then
    rm -rf "$ROOT"
    rm -f "$BIN_DIR/penny" "$DESKTOP_FILE" "$ICON_FILE"
    echo "Penny & Friends è stato rimosso da $PREFIX."
    echo "Profilo e preferenze locali non sono stati toccati."
    exit 0
fi

if [[ "$ACTION" == "rollback" ]]; then
    current="$(current_version)"
    [[ -n "$current" ]] || { echo "Nessuna versione attiva." >&2; exit 1; }
    previous=""
    if [[ -f "$PREVIOUS_FILE" ]]; then
        candidate="$(head -n 1 "$PREVIOUS_FILE")"
        [[ -d "$VERSIONS_DIR/$candidate/Penny" ]] && previous="$candidate"
    fi
    if [[ -z "$previous" ]]; then
        while IFS= read -r candidate; do
            [[ "$candidate" != "$current" ]] && previous="$candidate"
        done < <(find "$VERSIONS_DIR" -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | sort -V)
    fi
    [[ -n "$previous" ]] || { echo "Nessuna versione precedente disponibile." >&2; exit 1; }
    activate_version "$previous" "$current"
    echo "Rollback completato: $current → $previous"
    exit 0
fi

VERSION=""
if [[ -f "$HERE/Penny/VERSION" ]]; then
    VERSION="$(tr -d '[:space:]' < "$HERE/Penny/VERSION")"
fi
if [[ -z "$VERSION" ]]; then
    echo "File Penny/VERSION mancante: archivio non valido." >&2
    exit 1
fi

mkdir -p "$VERSIONS_DIR" "$BIN_DIR" "$APPS_DIR" "$ICONS_DIR"
previous="$(current_version)"
DESTINATION="$VERSIONS_DIR/$VERSION/Penny"
rm -rf "$DESTINATION"
mkdir -p "$VERSIONS_DIR/$VERSION"
cp -R "$HERE/Penny" "$DESTINATION"
chmod +x "$DESTINATION/Penny" 2>/dev/null || true
if [[ -f "$HERE/penny.png" ]]; then
    cp "$HERE/penny.png" "$ICON_FILE"
fi
activate_version "$VERSION" "$previous"

if [[ "$DESKTOP" == "1" ]]; then
    cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=Penny & Friends
Comment=Amici originali sul desktop
Exec="$BIN_DIR/penny"
Icon=penny-and-friends
Terminal=false
Categories=Game;Education;
StartupNotify=true
EOF
fi

echo "  Cartella: $DESTINATION"
echo "  Comando: $BIN_DIR/penny"
if [[ "$DESKTOP" == "1" ]]; then
    echo "  Menu applicazioni: Penny & Friends"
fi
if [[ -n "$previous" && "$previous" != "$VERSION" ]]; then
    echo "  Rollback disponibile: $0 --prefix \"$PREFIX\" --rollback"
fi
echo "Per rimuovere l'applicazione: $0 --prefix \"$PREFIX\" --uninstall"