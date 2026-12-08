#!/usr/bin/env python3
"""Sorgenti canoniche delle tavole disegnate.

Gli stati nuovi non devono dipendere da tavole generate o riparate: quando
manca un disegno originale dedicato si usa una posa canonica pulita. Il
movimento resta comunque quello dello stato richiesto, perché mesh e
scheletro sono costruiti con la posa di ``STATE_REFS``.
"""

from __future__ import annotations

# Stato logico -> stato della tavola originale da usare come pelle.
FALLBACK_STATE = {
    "base": "idle",
    "angry": "thinking",
    "laugh": "happy",
    "belly": "happy",
    "dance": "happy",
    "play": "happy",
}

# Eccezioni per personaggio, già risolte: Buddy ha una tavola di gioco,
# Penny è bipede e non ha tavole dedicate per camminata, retro o
# penzolamento.
RESOLVED_BY_WHO = {
    "buddy": {"dance": "play", "play": "play"},
    "penny": {
        "walk1": "idle",
        "walk2": "idle",
        "walk3": "idle",
        "rear": "idle",
        "dangle": "idle",
        "play": "doodle",
    },
}


def original_name(who: str, state: str) -> str:
    """Nome della tavola originale pulita per ``who`` e ``state``."""
    resolved = RESOLVED_BY_WHO.get(who, {})
    if state in resolved:
        state = resolved[state]
    else:
        state = FALLBACK_STATE.get(state, state)
    return f"{who}_{state}"
