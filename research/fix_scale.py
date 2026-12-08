#!/usr/bin/env python3
"""Deprecato: usa ``tools/rebuild_original_art.py``.

La nuova pipeline mantiene la stessa scala fisica e lo stesso ancoraggio,
ma non trasforma più il pelo scuro in buchi trasparenti.
"""

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
raise SystemExit(
    subprocess.call([sys.executable, str(ROOT / "tools" / "rebuild_original_art.py")])
)
