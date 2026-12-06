"""
curiosity.py — "Cosa faccio oggi?" — ricerche generiche su duck.ai
nei tempi morti, con privacy al primo posto.

GARANZIE DI PRIVACY (codificate, non solo dichiarate):
1. Le richieste vengono SEMPRE da un elenco FISSO e locale: non viene
   mai inviato nulla di ciò che l'utente fa, scrive, apre o possiede.
2. Nessuna lettura di schermo, tastiera, file, appunti o metadati.
3. Ogni curiosità parte da una conversazione NUOVA e senza contesto.
4. Nessuna telemetria o statistiche locali.
5. La funzione si può disattivare dal menu (e resta spenta).
"""

from __future__ import annotations

import logging
import random

log = logging.getLogger("penny.curiosity")

# Elenco FISSO di richieste generiche: è l'unica cosa che parte in rete.
PRIVACY_PROMPTS = [
    "Dammi in italiano una curiosità affascinante da raccontare in due frasi.",
    "Dammi un'idea carina e semplice per rilassarsi oggi, in due frasi.",
    "Raccontami una barzelletta buffa e innocente, in italiano.",
    "Un piccolo esperimento scientifico da casa, sicuro e semplice?",
    "Un consiglio di cucina semplice e goloso, in due frasi.",
    "Un posto bellissimo del mondo da sognare: descrivilo in due frasi.",
    "Un piccolo consiglio per stare bene con le altre persone?",
    "Un fatto sorprendente e simpatico sugli animali?",
    "Una frase gentile per incoraggiare qualcuno oggi?",
    "Un hobby divertente e semplice da provare?",
    "Un gioco di parole o un indovinello facile e buffo?",
    "Una curiosità sui libri, i film o la musica?",
]

PRIVACY_SYSTEM = (
    "Rispondi in italiano, max 2 frasi, tono caldo e semplice, adatto anche "
    "ai bambini. NON chiedere MAI dati personali, nomi, indirizzi, età o "
    "informazioni private. NON inventare richieste di dati: rispondi solo "
    "alla domanda generica."
)

ANNOUNCE = [
    "Ho trovato una curiosità per te!",
    "Sai cosa ho scoperto?",
    "Ecco una cosa bella!",
    "Guarda che interessante!",
    "Ti racconto una curiosità!",
]

THINKING = ["Mmmh, mi incuriosisco…", "Cerco qualche idea…", "Un attimo, penso…"]


class CuriosityFinder:
    """Ricerca generica e privacy-safe su duck.ai, in background."""

    def __init__(self, model: str):
        self.model = model
        self._engine = None

    def set_model(self, model: str):
        self.model = model
        self._engine = None

    def _get(self):
        if self._engine is None:
            from .engine import ChatEngine
            # voce = regola di privacy: rinforza il comportamento del modello
            self._engine = ChatEngine(model=self.model, voice=PRIVACY_SYSTEM,
                                      name="Curiosità", emoji="🔍")
        return self._engine

    def fetch(self, callback):
        """callback(risposta) — oppure None se qualcosa va storto.

        Parte SOLO il prompt scelto a caso dall'elenco fisso locale.
        """
        prompt = random.choice(PRIVACY_PROMPTS)
        engine = self._get()
        engine.reset()  # conversazione sempre nuova: zero contesto personale

        def done(reply):
            text = (reply or "").strip()
            # Una risposta locale non è una "scoperta" online: meglio non
            # presentarla come tale. I contenuti locali restano nei suggerimenti.
            if not engine.last_was_ai or not text or len(text) > 400:
                callback(None)
            else:
                callback(text)

        try:
            engine.ask_background(prompt, done)
        except Exception as e:  # mai far crashare per una curiosità
            log.info("curiosità non disponibile: %s", e)
            callback(None)
