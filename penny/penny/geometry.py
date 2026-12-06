"""Calcoli di geometria puri, condivisi dai comportamenti del desktop.

Le coordinate sono in pixel virtuali Qt e possono essere negative negli
ambienti multi-monitor. Tenere qui i limiti di schermo rende i casi difficili
verificabili senza avviare una QApplication.
"""

from __future__ import annotations


def clamp(value: int, low: int, high: int) -> int:
    """Limita ``value`` all'intervallo chiuso ``[low, high]``."""
    if high < low:
        low, high = high, low
    return max(low, min(value, high))


def pet_travel_bounds(
    screen_left: int, screen_right: int, pet_width: int, margin: int = 4
) -> tuple[int, int]:
    """Intervallo di x in cui la finestra del pet resta sul monitor."""
    low = screen_left + margin
    high = screen_right - pet_width - margin + 1
    if high < low:
        middle = (screen_left + screen_right - pet_width + 1) // 2
        return middle, middle
    return low, high


def default_pet_x(
    screen_left: int,
    screen_right: int,
    pet_width: int,
    index: int,
    count: int,
    *,
    left_margin: int = 4,
    right_margin: int = 28,
    gap: int = 18,
) -> int:
    """Posizione iniziale della fila, dal lato destro verso sinistra.

    Se lo schermo non basta per tre finestre affiancate, lo spazio fra loro
    diventa negativo: i personaggi si sovrappongono leggermente invece di
    finire fuori dallo schermo.
    """
    count = max(1, int(count))
    index = max(0, min(int(index), count - 1))
    first = screen_right - right_margin - pet_width
    if count == 1:
        x = first
    else:
        available = screen_right - screen_left + 1 - left_margin - right_margin
        actual_gap = min(gap, (available - count * pet_width) // (count - 1))
        x = first - index * (pet_width + actual_gap)
    low = screen_left
    high = max(low, screen_right - pet_width + 1)
    return clamp(x, low, high)


def prop_target_x(
    prop_x: int,
    pet_width: int,
    screen_left: int,
    screen_right: int,
    *,
    margin: int = 4,
) -> int:
    """X della finestra per avvicinarsi il più possibile all'oggetto."""
    low, high = pet_travel_bounds(screen_left, screen_right, pet_width, margin)
    return clamp(prop_x - pet_width // 2, low, high)


def reachable_prop_x(
    desired_x: int,
    prop_width: int,
    pet_width: int,
    screen_left: int,
    screen_right: int,
    *,
    reach: int = 70,
    margin: int = 4,
) -> int:
    """Mantiene un oggetto visibile e realmente raggiungibile dal pet.

    Il centro dell'oggetto deve poter arrivare entro ``reach`` pixel dal
    centro del pet, considerando tutta la corsa orizzontale disponibile.
    """
    pet_low, pet_high = pet_travel_bounds(screen_left, screen_right, pet_width, margin)
    visible_low = screen_left + margin
    visible_high = screen_right - prop_width - margin + 1
    reachable_low = pet_low + pet_width // 2 - reach - prop_width // 2
    reachable_high = pet_high + pet_width // 2 + reach - prop_width // 2
    low = max(visible_low, reachable_low)
    high = min(visible_high, reachable_high)
    if high < low:
        return clamp(desired_x, visible_low, max(visible_low, visible_high))
    return clamp(desired_x, low, high)
