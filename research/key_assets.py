#!/usr/bin/env python3
"""Deprecato: usa ``tools/rebuild_original_art.py``.

Il vecchio keying basato solo sul canale verde cancellava il pelo scuro.
Il nuovo strumento ricostruisce le tavole originali preservando pixel,
colori, scala e ancoraggio.
"""

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
raise SystemExit(
    subprocess.call([sys.executable, str(ROOT / "tools" / "rebuild_original_art.py")])
)
