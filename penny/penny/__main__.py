"""Penny & Friends — amici del desktop per tutti. Avvio: python -m penny"""

import argparse
import logging
import sys

from . import __version__


def main():
    parser = argparse.ArgumentParser(
        prog="penny", description="Penny & Friends — amici del desktop"
    )
    parser.add_argument("--version", action="version", version=f"Penny & Friends {__version__}")
    parser.add_argument("--model", help="id modello duck.ai (es. gpt-5.4-mini)")
    parser.add_argument(
        "--character",
        choices=["penny", "nina", "buddy", "felix"],
        help="personaggio principale (gli altri vivono comunque sullo schermo)",
    )
    parser.add_argument(
        "--reset-pos",
        action="store_true",
        help="riporta i personaggi nell'angolo in basso a destra",
    )
    parser.add_argument("--debug", action="store_true", help="log dettagliati")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )

    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    app.setApplicationName("Penny")
    app.setOrganizationName("Penny")

    settings = QSettings()
    # migrazione: la vecchia "felix" ora è "Nina" (rischio di marchio)
    if settings.value("character", type=str) == "felix":
        settings.setValue("character", "nina")
    if settings.contains("pos/felix") and not settings.contains("pos/nina"):
        settings.setValue("pos/nina", settings.value("pos/felix"))
    if args.model:
        settings.setValue("model", args.model)
    if args.character:
        settings.setValue("character", args.character)
    if args.reset_pos:
        for key in ("penny", "nina", "buddy", "felix"):
            settings.remove(f"pos/{key}")

    from .app import run

    sys.exit(run([sys.argv[0]], initial_action="reset" if args.reset_pos else "show"))


if __name__ == "__main__":
    main()
