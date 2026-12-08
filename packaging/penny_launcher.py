"""Entry point PyInstaller: preserva gli import relativi del pacchetto."""

from penny.__main__ import main


if __name__ == "__main__":
    raise SystemExit(main())
