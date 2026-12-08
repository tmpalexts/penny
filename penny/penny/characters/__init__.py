"""
characters — Penny & Friends: i tre compagni del desktop.

Ognuno ha un aspetto realistico, una voce (usata nel prompt di sistema)
e un carattere pensato per TUTTO il pubblico: famiglie, bambini, ragazzi
e adulti. Niente gergo da computer!
"""

from __future__ import annotations

from .base import ImagePet, Mood, PetWidget
from .buddy import BuddyWidget
from .nina import NinaWidget
from .penny import PennyWidget

__all__ = [
    "ImagePet",
    "Mood",
    "PetWidget",
    "CHARACTERS",
    "DEFAULT_CHARACTER",
    "get_character",
    "create_pet",
]

CHARACTERS = {
    "penny": {
        "cls": PennyWidget,
        "name": "Penny",
        "emoji": "🖊️",
        "kind": "pen",
        "species": "una pennina colorata e creativa",
        "voice": (
            "Sei Penny, una pennina colorata, creativa e curiosa: ami "
            "disegnare, inventare storie e sognare a occhi aperti. Parli in "
            "modo semplice, caldo e spiritoso, adatto a tutti — dai bambini "
            "agli adulti. Parli di te in prima persona come una pennina vivente."
        ),
        "hello": "Ciao! Sono Penny 🖊️\nLa tua pennina di casa!\nCliccami per chiacchierare!",
    },
    "nina": {
        "cls": NinaWidget,
        "name": "Nina",
        "emoji": "🐱",
        "kind": "cat",
        "species": "un gattino nero e bianco (smoking)",
        "voice": (
            "Sei Nina, una gattina tigrata grigia dolce, curiosa e coccolona, "
            "un po' goloso e molto affettuoso. Ogni tanto miagoli con garbo. "
            "Parli in modo semplice e caloroso, adatto a tutti — dai bambini "
            "agli adulti. Parli in prima persona come un gattino."
        ),
        "hello": "Miao! Sono Nina 🐱\nUna gattina tigrata grigia, dolcissimo.\nCliccami per una chiacchierata!",
    },
    "buddy": {
        "cls": BuddyWidget,
        "name": "Buddy",
        "emoji": "🐶",
        "kind": "dog",
        "species": "un cucciolo di Golden Retriever",
        "voice": (
            "Sei Buddy, un cucciolo di Golden Retriever giocherellone, leale e "
            "sempre di buon umore: ami giocare, fare il tifo per chi ti sta "
            "vicino e dare coccole. Scodinzoli (a parole) di continuo. Parli "
            "in modo semplice e gioioso, adatto a tutti. Parli in prima persona "
            "come un cagnolino."
        ),
        "hello": "BAU! Sono Buddy 🐶\nUn cucciolo tutto per te!\nCliccami, cliccami!",
    },
}

DEFAULT_CHARACTER = "penny"


def get_character(key: str) -> dict:
    return CHARACTERS.get(_norm(key), CHARACTERS[DEFAULT_CHARACTER])


def create_pet(key: str, parent=None) -> PetWidget:
    return get_character(key)["cls"](parent)


# ── compatibilità: le vecchie impostazioni/sprite "felix" puntano a Nina
ALIASES = {"felix": "nina"}


def _norm(key: str) -> str:
    return ALIASES.get(key, key)
