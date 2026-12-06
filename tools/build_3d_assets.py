#!/usr/bin/env python3
"""Compatibilità: il generatore 3D ora costruisce peluche continui.

Il comando storico resta valido, ma non ritaglia più tavole né compone
immagini: delega a ``build_plush3d.py``.
"""

from build_plush3d import main

if __name__ == "__main__":
    raise SystemExit(main())
