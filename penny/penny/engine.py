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
    CancelledError,
    ChallengeError,
    DuckAIClient,
    DuckAIError,
    ModelUnavailableError,
    RateLimitError,
    describe_error,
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
        if any(
            k in t
            for k in ("aiuto", "help", "come faccio", "non funziona", "problema", "consiglio")
        ):
            return (
                "Tranquillo, ci pensiamo insieme! Dimmi cosa succede e "
                f"troviamo una soluzione, un passo alla volta. {self.emoji}"
            )
        if any(k in t for k in ("triste", "solo", "stanco", "noia", "noios", "sigh", "ansia")):
            return (
                "Ehi, sono qui con te. Anche i giorni così passano: vuoi "
                "una battuta, un consiglio o solo una bella chiacchierata?"
            )
        if any(k in t for k in ("grazie", "thanks", "thx", "gentile")):
            return f"Di nulla! È per questo che sono qui. {self.emoji}"
        if any(k in t for k in ("addio", "arrivederci", "ciao ciao", "bye", "esco", "notte")):
            return "A presto! Io resto qui, sullo schermo, come sempre. 💤"
        if any(k in t for k in ("scuola", "studio", "esame", "compiti", "voto")):
            return (
                "Lo studio è un viaggio, non una gara! Organizzati con "
                "piccoli passi e ricorda di fare pause. Ce la farai! 📚"
            )
        if any(k in t for k in ("lavoro", "ufficio", "colleghi", "capo")):
            return (
                "Il lavoro è importante, ma anche tu lo sei! Ricordati di "
                "staccare ogni tanto e di festeggiare i piccoli successi. 💪"
            )
        if any(k in t for k in ("cibo", "mangiare", "ricetta", "cucinare", "fame", "dolce")):
            return (
                "Mmmh, parlar di cibo mi fa venire fame… anche se sono una "
                "pennina! Hai un piatto preferito? Raccontamelo! 🍝"
            )
        return tips.random_fallback() if random.random() < 0.5 else tips.random_companion()


class ChatEngine:
    """Interfaccia unica: duck.ai quando possibile, personalità locale sennò."""

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        voice: Optional[str] = None,
        name: str = "Penny",
        emoji: str = "🖊️",
    ):
        self.model = model if model in MODELS.values() else DEFAULT_MODEL
        self.voice = voice or DEFAULT_VOICE
        self.name = name
        self.emoji = emoji
        self._client: Optional[DuckAIClient] = None
        self._lock = threading.Lock()
        self.offline = OfflinePersonality(name, emoji)
        self.last_was_ai = False
        self.last_was_cancelled = False
        self.last_error = ""
        self.family_mode = False
        self.profile_extra = ""  # contesto dal profilo: coerenza nel tempo
        self._active_cancel = None
        self._cancel_guard = threading.Lock()
        # Generazione della conversazione: un reset invalida subito eventuali
        # risposte ancora in volo senza attendere il lock di rete.
        self._generation = 0

    def set_persona(self, voice: str, name: str, emoji: str):
        if (voice, name, emoji) == (self.voice, self.name, self.emoji):
            return
        self.voice = voice
        self.name = name
        self.emoji = emoji
        self.offline = OfflinePersonality(name, emoji)
        self._client = None  # nuova conversazione con la nuova voce

    def set_profile_extra(self, text: str):
        """Contesto sicuro della persona del pet; non contiene dati utente."""
        clean = text or ""
        if clean == self.profile_extra:
            return
        self.profile_extra = clean
        self._client = None  # il prompt cambia → nuova conversazione coerente

    def _system_prompt(self) -> str:
        extra = f" {self.profile_extra}" if self.profile_extra else ""
        return f"{self.voice}{extra} {BASE_RULES}"

    def _get_client(self, generation: int | None = None) -> DuckAIClient | None:
        # Il lock di generazione evita che un worker, partito prima di un
        # reset, reinstalli un client nuovo dopo che la conversazione è stata
        # azzerata.
        with self._cancel_guard:
            if generation is not None and generation != self._generation:
                return None
            if self._client is None or self._client.model != self.model:
                self._client = DuckAIClient(model=self.model, system=self._system_prompt())
            return self._client

    def set_model(self, model: str) -> None:
        if model in MODELS.values():
            self.model = model
            self._client = None

    def reset(self) -> None:
        """Annulla e dimentica la conversazione senza bloccare la GUI.

        Se una richiesta è in corso non aspettiamo il suo lock: la risposta
        viene invalidata tramite ``_generation`` e il client viene staccato.
        """
        with self._cancel_guard:
            self._generation += 1
        self.cancel()
        if self._lock.acquire(blocking=False):
            try:
                if self._client:
                    self._client.reset()
            finally:
                self._lock.release()
        else:
            with self._cancel_guard:
                self._client = None

    def cancel(self) -> None:
        """Annulla la richiesta in corso senza bloccare il thread della GUI."""
        with self._cancel_guard:
            cancel = self._active_cancel
            client = self._client
        if cancel is not None:
            cancel.set()
        if client is not None:
            client.cancel()

    @staticmethod
    def _consume(client, text, *, timeout, cancel_event, on_token, on_status) -> str:
        chunks = []
        try:
            for event in client.stream(
                text, timeout=timeout, cancel_event=cancel_event, on_status=on_status
            ):
                msg = event.get("message")
                if isinstance(msg, str) and msg:
                    chunks.append(msg)
                    if on_token:
                        on_token(msg)
            return "".join(chunks).strip()
        except Exception as exc:
            # Conserva l'eventuale testo già mostrato: niente duplicati e
            # niente finta risposta completa quando lo stream si interrompe.
            exc.partial_reply = "".join(chunks).strip()
            raise

    def ask(
        self,
        text: str,
        *,
        timeout: float = 90.0,
        on_token=None,
        on_status=None,
        cancel_event=None,
        _generation: int | None = None,
    ) -> str:
        """Risponde alla domanda. Mai solleva eccezioni verso la GUI.

        on_token(testo) riceve i pezzi in streaming; on_status(stato,
        messaggio) spiega in linguaggio semplice cosa sta succedendo.
        """
        with self._cancel_guard:
            current_generation = self._generation
        if _generation is None:
            generation = current_generation
        elif _generation != current_generation:
            return ""
        else:
            generation = _generation

        # Un reset non deve lasciare token o stati della vecchia richiesta
        # nella finestra appena ripulita: i callback sono quindi "generazionali".
        def current() -> bool:
            with self._cancel_guard:
                return generation == self._generation

        def emit_token(piece: str) -> None:
            if on_token and current():
                on_token(piece)

        def emit_status(state: str, message: str) -> None:
            if on_status and current():
                on_status(state, message)

        self.last_error = ""
        self.last_was_cancelled = False
        if self.family_mode:
            self.last_was_ai = False
            emit_status("offline", "Modalità famiglia: risposte locali e guidate.")
            reply = self.offline.reply(text)
            emit_token(reply)
            return reply
        with self._lock:
            with self._cancel_guard:
                stale = generation != self._generation
            if stale:
                self.last_was_cancelled = True
                return ""
            try:
                client = self._get_client(generation)
                if client is None:
                    self.last_was_cancelled = True
                    return ""
                reply = self._consume(
                    client,
                    text,
                    timeout=timeout,
                    cancel_event=cancel_event,
                    on_token=emit_token,
                    on_status=emit_status,
                )
                if reply:
                    self.last_was_ai = True
                    return reply
                raise DuckAIError("risposta vuota")
            except CancelledError as e:
                self.last_was_cancelled = True
                self.last_error = describe_error(e)
                log.info("richiesta duck.ai annullata")
                emit_status("cancelled", self.last_error)
                partial = getattr(e, "partial_reply", "")
                if partial:
                    self.last_was_ai = True
                    return partial
                self.last_was_ai = False
                return ""
            except ModelUnavailableError as e:
                log.warning("modello non disponibile, riprovo con il default")
                self.last_error = describe_error(e)
                if getattr(e, "partial_reply", ""):
                    self.last_was_ai = True
                    return e.partial_reply
                try:
                    self.model = DEFAULT_MODEL
                    with self._cancel_guard:
                        if generation != self._generation:
                            return ""
                        client = DuckAIClient(model=self.model, system=self._system_prompt())
                        self._client = client
                    emit_status("retry", "Cambio modello e riprovo…")
                    reply = self._consume(
                        client,
                        text,
                        timeout=timeout,
                        cancel_event=cancel_event,
                        on_token=emit_token,
                        on_status=emit_status,
                    )
                    if reply:
                        self.last_was_ai = True
                        return reply
                    raise DuckAIError("risposta vuota")
                except Exception as retry_error:
                    log.info("fallback offline dopo model error: %s", retry_error)
                    self.last_error = describe_error(retry_error)
                    partial = getattr(retry_error, "partial_reply", "")
                    if partial:
                        self.last_was_ai = True
                        return partial
            except (RateLimitError, ChallengeError, DuckAIError, OSError) as e:
                log.info("duck.ai non raggiungibile (%s): personalità locale", e)
                self.last_error = describe_error(e)
                partial = getattr(e, "partial_reply", "")
                if partial:
                    self.last_was_ai = True
                    emit_status("error", self.last_error)
                    return partial
            except Exception as e:  # mai far crashare la compagnia
                log.warning("errore inatteso: %s", e)
                self.last_error = describe_error(e)
                partial = getattr(e, "partial_reply", "")
                if partial:
                    self.last_was_ai = True
                    return partial
            self.last_was_ai = False
            emit_status("offline", self.last_error or "Uso la personalità locale.")
            reply = self.offline.reply(text)
            emit_token(reply)
            return reply

    def ask_background(self, text: str, callback, on_token=None, on_status=None) -> threading.Event:
        """ask() in un thread; restituisce l'evento per annullare la richiesta."""
        cancel = threading.Event()
        with self._cancel_guard:
            self._active_cancel = cancel
            generation = self._generation

        def run():
            try:
                try:
                    reply = self.ask(
                        text,
                        on_token=on_token,
                        on_status=on_status,
                        cancel_event=cancel,
                        _generation=generation,
                    )
                except Exception as e:  # paranoia suprema
                    log.error("worker crash: %s", e)
                    self.last_was_ai = False
                    self.last_error = describe_error(e)
                    reply = self.offline.reply(text)
                with self._cancel_guard:
                    current = generation == self._generation
                if current:
                    try:
                        callback(reply)
                    except Exception:
                        log.exception("callback della chat non riuscita")
                else:
                    log.info("risposta di una conversazione azzerata: callback ignorata")
            finally:
                with self._cancel_guard:
                    if self._active_cancel is cancel:
                        self._active_cancel = None

        threading.Thread(target=run, daemon=True).start()
        return cancel
