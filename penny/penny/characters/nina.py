"""
nina — gattina tigrata grigia realistica: sprite ad alta
qualità con pelo soffice, occhi verdi lucidi e 5 espressioni animate.
"""

from __future__ import annotations

from .base import ImagePet


class NinaWidget(ImagePet):
    asset_key = "nina"
    # scala fisica cotta negli asset (fix_scale.py): nessun fattore runtime
    SPRITE_SCALE = {}
