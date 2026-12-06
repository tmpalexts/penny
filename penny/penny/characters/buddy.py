"""
buddy — cucciolo di Golden Retriever realistico: sprite ad alta
qualità con pelo dorato, orecchie cascanti e occhi grandi color miele.
"""

from __future__ import annotations

from .base import ImagePet


class BuddyWidget(ImagePet):
    asset_key = "buddy"
    # scala fisica cotta negli asset (fix_scale.py): nessun fattore runtime
    SPRITE_SCALE = {}
