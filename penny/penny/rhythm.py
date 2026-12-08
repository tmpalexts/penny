"""
rhythm.py — Il ritmo vitale: un comportamento MAI prevedibile.

Un vero animale non ripete gli stessi schemi. Questo modulo è l'algoritmo
che rende i personaggi creature artificiali *vive*:

1. SEME TEMPORALE — il carattere del momento nasce dalla combinazione
   (personaggio × giorno × ora × blocco-di-minuti): due giorni diversi
   alla stessa ora producono sequenze diverse, e nessuno può indovinare
   cosa farà il prossimo minuto.
2. OROLOGIO BIOLOGICO — curve circadiane per specie: il gatto è
   crepuscolare, il cane diurno, la pennina creativa nel pomeriggio.
   Energia, velocità e umore seguono l'ora del giorno.
3. CATENA DI MARKOV — ogni azione pesa la successiva: dopo una camminata
   viene una pausa, dopo un salto un gesto... le trame sono organiche.
4. MEMORIA ANTI-RIPETIZIONE — bigrammi e trigrammi recenti vengono
   penalizzati: la stessa sequenza non torna mai.
5. MOMENTO — direzione e velocità di marcia hanno inerzia e "sbandate":
   il percorso è organico, come quello di un animale che esplora.
6. SORPRESE — eventi rari e irripetibili (le "zoomie", un verso
   improvviso, un ballo): il tasso è legato all'energia del momento.
"""

from __future__ import annotations

import hashlib
import math
import random
from datetime import datetime

# ---------------------------------------------------------------- profili
# Ogni personaggio ha un TEMPERAMENTO proprio: mai due uguali.
PERSONALITY = {
    "cat": {  # Nina: indipendente, curioso, esplorativo
        "bold": 0.75,
        "social": 0.45,
        "curious": 0.85,
        "playful": 0.60,
        "base": {
            "walk": 0.24,
            "sound": 0.11,
            "jump": 0.09,
            "gesture": 0.13,
            "signature": 0.18,
            "play": 0.10,
            "curiosity": 0.15,
        },
        "pace": 1.00,
    },
    "dog": {  # Buddy: socievole, energico, giocherellone
        "bold": 0.85,
        "social": 0.90,
        "curious": 0.55,
        "playful": 0.95,
        "base": {
            "walk": 0.22,
            "sound": 0.13,
            "jump": 0.12,
            "gesture": 0.15,
            "signature": 0.13,
            "play": 0.16,
            "curiosity": 0.09,
        },
        "pace": 1.12,
    },
    "pen": {  # Penny: creativa, tranquilla, sognatrice
        "bold": 0.50,
        "social": 0.60,
        "curious": 0.70,
        "playful": 0.50,
        "base": {
            "walk": 0.20,
            "sound": 0.10,
            "jump": 0.08,
            "gesture": 0.13,
            "signature": 0.23,
            "play": 0.08,
            "curiosity": 0.18,
        },
        "pace": 0.85,
    },
}

# catena di Markov: da ogni azione, quanto pesa la successiva
NEXT = {
    None: {
        "walk": 4.0,
        "sound": 1.4,
        "gesture": 1.5,
        "signature": 1.5,
        "curiosity": 1.3,
        "jump": 1.0,
        "play": 1.0,
        "pause": 1.2,
    },
    "walk": {
        "pause": 4.0,
        "walk": 1.1,
        "sound": 1.0,
        "signature": 1.2,
        "gesture": 1.0,
        "curiosity": 1.3,
        "jump": 0.7,
        "play": 0.8,
    },
    "jump": {"pause": 3.5, "gesture": 1.8, "walk": 1.5, "sound": 1.2},
    "gesture": {
        "walk": 2.6,
        "pause": 2.0,
        "sound": 1.2,
        "signature": 1.1,
        "curiosity": 1.0,
        "jump": 0.6,
        "play": 1.2,
    },
    "signature": {"pause": 2.6, "walk": 2.0, "sound": 1.2, "gesture": 1.0, "curiosity": 1.4},
    "sound": {
        "walk": 2.2,
        "gesture": 1.6,
        "pause": 1.8,
        "signature": 1.1,
        "curiosity": 1.2,
        "play": 1.0,
    },
    "play": {"pause": 3.0, "walk": 1.8, "gesture": 1.4, "sound": 1.2},
    "curiosity": {"pause": 3.2, "gesture": 1.5, "walk": 1.6, "signature": 1.2},
    "pause": {
        "walk": 3.0,
        "sound": 1.2,
        "gesture": 1.2,
        "signature": 1.3,
        "curiosity": 1.6,
        "jump": 0.8,
        "play": 0.9,
    },
}

# pause fra le azioni (ms): intense = riposo lungo
PACE_AFTER = {
    "walk": (4200, 9500),
    "jump": (3800, 8500),
    "play": (4200, 9500),
    "gesture": (3500, 8000),
    "signature": (3500, 8000),
    "sound": (3000, 7500),
    "curiosity": (5000, 11000),
    "pause": (2600, 6500),
}

# eventi rari: le SORPRESE (cooldown lungo, irripetibili)
SURPRISES = ["zoomies", "howl", "spin"]


class BehaviorRhythm:
    """Il ritmo vitale di un personaggio: stato, orologio, memoria."""

    def __init__(self, kind: str, name: str):
        self.kind = kind if kind in PERSONALITY else "pen"
        self.name = name
        self.p = PERSONALITY[self.kind]
        self._rng = random.Random()
        self._block: str | None = None
        self._seq: list[str] = []  # memoria anti-ripetizione
        self._recent_targets: list[tuple] = []
        self._heading = random.uniform(0, 2 * math.pi)  # direzione di marcia
        self._surprise_cool = 0.0
        self.reseed()

    # ------------------------------------------------------- seme temporale
    def reseed(self, now: datetime | None = None):
        """Il carattere del momento: combinazione di giorno, ora e minuti.
        Ogni blocco di 5 minuti è un 'umore' nuovo, mai replicabile."""
        now = now or datetime.now()
        block = f"{now.date()}|{now.hour:02d}:{now.minute // 5}"
        if block == self._block:
            return
        self._block = block
        key = f"{self.name}|{block}|{self.kind}".encode()
        h = int(hashlib.sha256(key).hexdigest()[:16], 16)
        self._rng = random.Random(h)

    # ----------------------------------------------------- orologio biologico
    def circadian(self, now: datetime | None = None) -> float:
        """Energia del momento (0.35–1.0) secondo la specie."""
        now = now or datetime.now()
        h = now.hour + now.minute / 60.0
        if self.kind == "cat":  # crepuscolare: alba e tramonto
            v = (
                0.55
                + 0.45 * math.cos((h - 7.5) / 24 * 2 * math.pi)
                + 0.35 * math.cos((h - 19.5) / 24 * 2 * math.pi)
            )
        elif self.kind == "dog":  # diurno: mattina e tardo pomeriggio
            v = (
                0.55
                + 0.45 * math.cos((h - 10.0) / 24 * 2 * math.pi)
                + 0.30 * math.cos((h - 17.5) / 24 * 2 * math.pi)
            )
        else:  # pennina: creativa nel pomeriggio
            v = 0.55 + 0.45 * math.cos((h - 15.5) / 24 * 2 * math.pi)
        return max(0.35, min(1.0, 0.5 + v / 3.2))

    # --------------------------------------------------------------- scelte
    def pick_action(
        self, last: str | None, energy: float, happiness: float, now: datetime | None = None
    ) -> str:
        """L'azione successiva: Markov + memoria + bisogni + orologio."""
        self.reseed(now)
        rng = self._rng
        # ogni azione è sempre possibile (peso base), la Markov la modula
        trans = {
            a: 0.25
            for a in ("walk", "sound", "jump", "gesture", "signature", "play", "curiosity", "pause")
        }
        for a, w in NEXT.get(last, NEXT[None]).items():
            trans[a] = w
        for a in trans:
            trans[a] *= self.p["base"].get(a, 1.0)

        # MEMORIA ANTI-RIPETIZIONE: le trame recenti non si ripetono
        n = len(self._seq)
        for a in trans:
            if n >= 1 and self._seq[-1] == a:
                trans[a] *= 0.22
            if n >= 2 and (self._seq[-2], self._seq[-1]) == (last, a):
                trans[a] *= 0.10
            if n >= 3 and tuple(self._seq[-3:])[-2:] == (last, a) and self._seq[-3] == a:
                trans[a] *= 0.05
            # quante volte negli ultimi 10? satura → deprime
            recent = self._seq[-10:]
            if recent.count(a) >= 3:
                trans[a] *= 0.35

        # bisogni ed energia
        if energy < 40:
            for a in ("jump", "play", "walk"):
                trans[a] *= 0.45
            trans["pause"] *= 2.2
        if happiness < 35:
            trans["gesture"] *= 1.6
            trans["sound"] *= 1.4
        # curiosità più viva in certe fasce orarie
        c = self.circadian(now)
        trans["curiosity"] *= 0.6 + 1.1 * self.p["curious"] * c
        trans["walk"] *= 0.55 + 0.9 * c
        trans["play"] *= 0.4 + 1.2 * self.p["playful"] * c

        options = [a for a, w in trans.items() if w > 0]
        weights = [trans[a] for a in options]
        action = rng.choices(options, weights=weights)[0]
        self._seq.append(action)
        if len(self._seq) > 60:
            self._seq = self._seq[-60:]
        return action

    def next_pause_ms(self, action: str, now: datetime | None = None) -> int:
        """Il tempo prima della prossima azione: organico e imprevedibile."""
        rng = self._rng
        lo, hi = PACE_AFTER.get(action, (3500, 9000))
        c = self.circadian(now)
        base = rng.uniform(lo, hi) / (0.55 + 0.75 * c)  # vivace = più corto
        r = rng.random()
        if r < 0.10:
            base *= 2.3  # lunga contemplazione (imprevedibile)
        elif r < 0.18:
            base *= 0.55  # scatto d'attività (imprevedibile)
        return int(max(1800, min(16000, base)))

    # ------------------------------------------------------------- sorprese
    def surprise(self, now: datetime | None = None) -> str | None:
        """Eventi rari: zoomie, verso improvviso, ballo. Mai prevedibili."""
        self.reseed(now)
        t = datetime.now().timestamp()
        if t < self._surprise_cool:
            return None
        p = 0.014 * (0.5 + self.circadian(now))
        if self._rng.random() < p:
            self._surprise_cool = t + self._rng.uniform(900, 2700)
            return self._rng.choice(SURPRISES)
        return None

    # ----------------------------------------------------------------- marcia
    def next_walk_target(self, x: int, y: int, screen) -> tuple[int, int]:
        """La meta della camminata: avanza lungo il PAVIMENTO con inerzia e
        sbandate. Il personaggio VIVE sulla barra: la Y resta sempre quella!"""
        rng = self._rng
        # inerzia: tende a proseguire, ogni tanto cambia idea del tutto
        self._heading += rng.gauss(0.0, 0.55)
        if rng.random() < 0.22:
            self._heading += math.pi * rng.uniform(0.35, 1.1) * rng.choice((-1, 1))
        dist = rng.uniform(150, 470) * self.p["pace"] * (0.6 + 0.6 * self.circadian())
        tx = x + math.cos(self._heading) * dist
        left, _top, right, _bottom = screen
        for _ in range(4):
            tx = max(left, min(tx, right))
            # evita le mete recenti: se troppo vicina, sbanda ancora
            near = any(abs(tx - rx) < 130 for rx, _ in self._recent_targets)
            if not near:
                break
            self._heading += rng.uniform(0.9, 2.2) * rng.choice((-1, 1))
            tx = x + math.cos(self._heading) * dist
        self._recent_targets.append((tx, y))
        self._recent_targets = self._recent_targets[-4:]
        return int(tx), int(y)  # y = il pavimento: SEMPRE!
