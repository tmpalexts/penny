#!/usr/bin/env python3
"""Compatibilità: costruisce i peluche 3D con le texture originali.

La pipeline storica resta disponibile sotto questo nome. Il modello non è
una tavola ritagliata: la silhouette originale viene gonfiata in una mesh
chiusa e deformabile, sulla quale resta mappata la pelle originale.
"""

from build_3d_assets import main

if __name__ == "__main__":
    raise SystemExit(main())
