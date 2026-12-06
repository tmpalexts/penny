"""
penny — Penny, la pennina simpatica: sprite realistici con berretto,
espressioni animate e tanto carattere creativo.
"""

from __future__ import annotations

from .base import ImagePet


class PennyWidget(ImagePet):
    asset_key = "penny"
    # scala fisica cotta negli asset (fix_scale.py): nessun fattore runtime
    SPRITE_SCALE = {}
