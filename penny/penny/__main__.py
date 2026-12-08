"""Penny & Friends — amici del desktop per tutti. Avvio: python -m penny"""

import argparse
import logging
import os
import sys
from pathlib import Path

from . import __version__


def self_test() -> int:
    """Verifica il runtime senza aprire finestre.

    È usato dai bundle di release per controllare che librerie native, motori
    JavaScript e asset siano realmente presenti, non soltanto elencati nella
    configurazione di build.
    """
    checks = []

    def check(name, operation, *, required: bool = True) -> None:
        try:
            detail = operation()
        except Exception as exc:  # il messaggio serve nei log di build
            checks.append((name, False, required, f"{type(exc).__name__}: {exc}"))
        else:
            checks.append((name, True, required, str(detail or "ok")))

    def qt_runtime() -> str:
        from PySide6.QtCore import qVersion

        return f"Qt {qVersion()}"

    def multimedia_runtime() -> str:
        from PySide6.QtMultimedia import QSoundEffect  # noqa: F401

        return "QSoundEffect disponibile"

    def javascript() -> str:
        import quickjs

        return f"risultato {quickjs.Context().eval('40 + 2')}"

    def html_runtime() -> str:
        import html5lib

        return getattr(html5lib, "__version__", "ok")

    def application_imports() -> str:
        from . import (  # noqa: F401
            app,  # noqa: F401
            duckai,
            hover_audio,
            rig3d,
        )

        return "moduli applicazione"

    def resources() -> str:
        base = Path(__file__).resolve().parent
        assets = base / "characters" / "assets"
        required = [
            base / "stubs.js",
            base / "rig3d_model.json",
            assets / "penny_idle.png",
            assets / "nina_idle.png",
            assets / "buddy_idle.png",
        ]
        missing = [str(path) for path in required if not path.is_file()]
        if missing:
            raise FileNotFoundError(", ".join(missing))
        return f"{len(required)} risorse essenziali"

    require_multimedia = os.environ.get("PENNY_REQUIRE_MULTIMEDIA") == "1"
    check("Qt", qt_runtime)
    check("QtMultimedia", multimedia_runtime, required=require_multimedia)
    check("QuickJS", javascript)
    check("html5lib", html_runtime)
    check("import", application_imports)
    check("asset", resources)

    ok = True
    lines = [f"Penny & Friends {__version__} — self-test"]
    for name, passed, required, detail in checks:
        status = "OK" if passed else ("ERRORE" if required else "AVVISO")
        lines.append(f"  [{status}] {name}: {detail}")
        if required:
            ok = ok and passed
    lines.append("Self-test completato." if ok else "Self-test fallito.")
    report = "\n".join(lines)
    print(report)
    report_path = os.environ.get("PENNY_SELF_TEST_REPORT")
    if report_path:
        try:
            Path(report_path).write_text(report + "\n", encoding="utf-8")
        except OSError:
            ok = False
    return 0 if ok else 1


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
    parser.add_argument(
        "--self-test",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    args = parser.parse_args()

    if args.self_test:
        return self_test()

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
    raise SystemExit(main())
