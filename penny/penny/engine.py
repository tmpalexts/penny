"""
engine.py — motore conversazionale di Penny & Friends.

Prova duck.ai (GPT, Claude, Llama... gratis e senza login); se la rete
mancasse o duck.ai fosse indisponibile, passa alla personalità locale.
Ogni personaggio ha la propria voce nel prompt di sistema. Risposte
semplici e calorose, adatte a TUTTO il pubblico.
"""

from __future__ import annotations

import logging
import random
import threading
from typing import Optional

from . import tips
from .duckai import (
    DEFAULT_MODEL,
    MODELS,
    ChallengeError,
    DuckAIError,
    DuckAIClient,
    ModelUnavailableError,
    RateLimitError,
)

log = logging.getLogger("penny.engine")

BASE_RULES = (
    "Rispondi SEMPRE in italiano, in modo breve (max 3-4 frasi), semplice, "
    "caloroso e spiritoso, adatto a tutti: famiglie, bambini, ragazzi e "
    "adulti. Parla di vita quotidiana, scuola, lavoro, hobby, film, animali, "
    "viaggi, ricette, creatività… dai aiuto pratico e generico quando chiesto. "
    "Evita gergo tecnico e markdown pesante: sei una chiacchierata tra amici."
)

DEFAULT_VOICE = (
    "Sei Penny, una pennina colorata, creativa e curiosa: ami disegnare, "
    "inventare storie e sognare a occhi aperti."
)


class OfflinePersonality:
    """Personalità locale: risposte a keyword, sempre disponibili."""

    def __init__(self, name: str = "Penny", emoji: str = "🖊️"):
        self.name = name
        self.emoji = emoji

    def reply(self, text: str) -> str:
        t = text.lower().strip()
        me = f"Sono {self.name}!"
        if not t:
            return tips.random_classic()
        if tips.is_letter(text):
            return "Sembra che tu stia scrivendo qualcosa! Vuoi una mano con le parole? ✍️"
        if any(k in t for k in ("ciao", "salve", "buongiorno", "buonasera", "ehi", "hello", "hey")):
            return tips.random_greeting()
        if any(k in t for k in ("chi sei", "cosa sei", "presentati", "your name")):
            return f"{me} {random.choice(tips.SELF_DESCRIPTIONS) if hasattr(tips, 'SELF_DESCRIPTIONS') else 'Felice di conoscerti!'}"
        if any(k in t for k in ("barzelt", "scherz", "battut", "joke", "ridere", "divert", "umor")):
            return tips.random_joke()
        if any(k in t for k in ("aiuto", "help", "come faccio", "non funziona", "problema", "consiglio")):
            return ("Tranquillo, ci pensiamo insieme! Dimmi cosa succede e "
                    f"troviamo una soluzione, un passo alla volta. {self.emoji}")
        if any(k in t for k in ("triste", "solo", "stanco", "noia", "noios", "sigh", "ansia")):
            return ("Ehi, sono qui con te. Anche i giorni così passano: vuoi "
                    "una battuta, un consiglio o solo una bella chiacchierata?")
        if any(k in t for k in ("grazie", "thanks", "thx", "gentile")):
            return f"Di nulla! È per questo che sono qui. {self.emoji}"
        if any(k in t for k in ("addio", "arrivederci", "ciao ciao", "bye", "esco", "notte")):
            return "A presto! Io resto qui, sullo schermo, come sempre. 💤"
        if any(k in t for k in ("scuola", "studio", "esame", "compiti", "voto")):
            return ("Lo studio è un viaggio, non una gara! Organizzati con "
                    "piccoli passi e ricorda di fare pause. Ce la farai! 📚")
        if any(k in t for k in ("lavoro", "ufficio", "colleghi", "capo")):
            return ("Il lavoro è importante, ma anche tu lo sei! Ricordati di "
                    "staccare ogni tanto e di festeggiare i piccoli successi. 💪")
        if any(k in t for k in ("cibo", "mangiare", "ricetta", "cucinare", "fame", "dolce")):
            return ("Mmmh, parlar di cibo mi fa venire fame… anche se sono una "
                    "pennina! Hai un piatto preferito? Raccontamelo! 🍝")
        return tips.random_fallback() if random.random() < 0.5 else tips.random_companion()


class ChatEngine:
    """Interfaccia unica: duck.ai quando possibile, personalità locale sennò."""

    def __init__(self, model: str = DEFAULT_MODEL, voice: Optional[str] = None,
                 name: str = "Penny", emoji: str = "🖊️"):
        self.model = model if model in MODELS.values() else DEFAULT_MODEL
        self.voice = voice or DEFAULT_VOICE
        self.name = name
        self.emoji = emoji
        self._client: Optional[DuckAIClient] = None
        self._lock = threading.Lock()
        self.offline = OfflinePersonality(name, emoji)
        self.last_was_ai = False
        self.profile_extra = ""   # contesto dal profilo: coerenza nel tempo

    def set_persona(self, voice: str, name: str, emoji: str):
        self.voice = voice
        self.name = name
        self.emoji = emoji
        self.offline = OfflinePersonality(name, emoji)
        self._client = None  # nuova conversazione con la nuova voce

    def set_profile_extra(self, text: str):
        """Contesto dal profilo (interessi, nome, cose già dette): coerenza."""
        self.profile_extra = text or ""
        self._client = None   # il prompt cambia → nuova conversazione coerente

    def _system_prompt(self) -> str:
        extra = f" {self.profile_extra}" if self.profile_extra else ""
        return f"{self.voice}{extra} {BASE_RULES}"

    def _get_client(self) -> DuckAIClient:
        if self._client is None or self._client.model != self.model:
            self._client = DuckAIClient(model=self.model, system=self._system_prompt())
        return self._client

    def set_model(self, model: str) -> None:
        if model in MODELS.values():
            self.model = model
            self._client = None

    def reset(self) -> None:
        with self._lock:
            if self._client:
                self._client.reset()

    def ask(self, text: str) -> str:
        """Risponde alla domanda. Mai solleva eccezioni verso la GUI."""
        with self._lock:
            try:
                client = self._get_client()
                reply = client.ask(text)
                if reply:
                    self.last_was_ai = True
                    return reply
                raise DuckAIError("risposta vuota")
            except ModelUnavailableError:
                log.warning("modello non disponibile, riprovo con il default")
                try:
                    self.model = DEFAULT_MODEL
                    client = DuckAIClient(model=self.model, system=self._system_prompt())
                    self._client = client
                    reply = client.ask(text)
                    self.last_was_ai = True
                    return reply
                except Exception as e:
                    log.info("fallback offline dopo model error: %s", e)
            except RateLimitError:
                log.info("rate limit duck.ai: passo alla personalità locale")
            except (ChallengeError, DuckAIError, OSError) as e:
                log.info("duck.ai non raggiungibile (%s): personalità locale", e)
            except Exception as e:  # mai far crashare la compagnia
                log.warning("errore inatteso: %s", e)
            self.last_was_ai = False
            return self.offline.reply(text)

    def ask_background(self, text: str, callback) -> None:
        """ask() in un thread: callback(risposta) quando pronta."""
        def run():
            try:
                callback(self.ask(text))
            except Exception as e:  # paranoia suprema
                log.error("worker crash: %s", e)
                callback(self.offline.reply(text))
        threading.Thread(target=run, daemon=True).start()
