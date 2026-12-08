"""
duckai.py — client non ufficiale per duck.ai (DuckDuckGo AI Chat).

Nessuna API key, nessun login: duck.ai è il proxy anonimo di DuckDuckGo
davanti a GPT, Claude, Llama, Mistral e compagnia.

Questo modulo implementa da zero il protocollo osservato del servizio:
  1. warm-up: GET della homepage per cookie e versione del frontend
  2. GET /duckchat/v1/status -> header "x-vqd-hash-1" (sfida proof-of-work)
  3. la sfida è un blob JS offuscato: va eseguito in un runtime con stub DOM
  4. POST /duckchat/v1/chat con la soluzione -> stream SSE dei token

Limiti noti: duck.ai applica rate limit per IP (~1 richiesta ogni 15 s,
più severi per IP datacenter). Le chiamate fallite alzano DuckAIError.
"""

from __future__ import annotations

import base64
import hashlib
import http.client
import io
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from http.cookies import SimpleCookie
from typing import Any, Dict, Iterator, List, Optional, Tuple
from urllib.error import HTTPError
from urllib.parse import urlsplit

log = logging.getLogger("penny.duckai")

BASE = "https://duck.ai"

# Deve coincidere con lo User-Agent HTTP: la sfida lo incorpora nell'hash.
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36"
)

# Header "di browser" coerenti con USER_AGENT: duck.ai li richiede.
_BROWSER_HEADERS = {
    "Accept-Language": "it-IT,it;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": f"{BASE}/",
    "Origin": BASE,
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "Sec-Ch-Ua": '"Chromium";v="145", "Not_A Brand";v="24"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Linux"',
}

# Aggiornato automaticamente dal warm-up quando possibile.
DEFAULT_FE_VERSION = "serp_20261021_050521_ET-15b3c7c83d3199da0e30d34a2256d07cf59ef054"

# Modelli gratuiti attualmente esposti da duck.ai.
MODELS: Dict[str, str] = {
    "GPT-6 Luna": "gpt-6-luna",
    "GPT-5.6 Luna": "gpt-5.6-luna",
    "GPT-5.4 mini": "gpt-5.4-mini",
    "GPT-5.4 nano": "gpt-5.4-nano",
    "Claude Haiku 4.5": "claude-haiku-4-5",
    "Mistral Small": "mistral-small-2603",
}
DEFAULT_MODEL = "gpt-5.4-mini"

# Effort di ragionamento predefinito per i modelli che lo supportano
# (duck.ai lo richiede esplicitamente nel payload).
_MODEL_EFFORT: Dict[str, str] = {
    "gpt-6-luna": "none",
    "gpt-5.6-luna": "none",
    "gpt-5.4-mini": "none",
    "gpt-5.4-nano": "none",
    "claude-haiku-4-5": "none",
    "mistral-small-2603": "none",
}

_MIN_INTERVAL = 1.0  # pausa minima; il 429 usa il backoff del server


class DuckAIError(Exception):
    """Errore generico del client duck.ai."""


class ChatTimeoutError(DuckAIError):
    """Il servizio non ha risposto entro il tempo previsto."""


class TransientNetworkError(DuckAIError):
    """Errore di rete temporaneo: ha senso un nuovo tentativo."""


class CancelledError(DuckAIError):
    """La persona ha annullato la richiesta."""


class ChallengeError(DuckAIError):
    """La sfida proof-of-work non è stata risolta."""


class RateLimitError(DuckAIError):
    """HTTP 429 — troppe richieste da questo IP."""

    def __init__(self, msg: str, retry_after: Optional[float] = None):
        super().__init__(msg)
        self.retry_after = retry_after


class ModelUnavailableError(DuckAIError):
    """Il modello richiesto non esiste più o non è disponibile."""


# ---------------------------------------------------------------------
# Soluzione della sfida
# ---------------------------------------------------------------------

_STUBS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stubs.js")


def _load_stubs() -> str:
    with open(_STUBS_PATH, encoding="utf-8") as f:
        return f.read()


def _extract_html_inputs(js: str) -> List[str]:
    """Stringhe letterali "<...>" incassate nel codice della sfida."""
    out: List[str] = []
    seen = set()
    for m in re.finditer(r"""(['"])(<[^'"]{1,400}?)\1""", js):
        s = m.group(2)
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _normalize_html(s: str) -> Tuple[str, int]:
    """Normalizza un frammento HTML come farebbe un browser e conta gli elementi."""
    try:
        import html5lib  # opzionale ma consigliato

        frag = html5lib.parseFragment(s, treebuilder="etree", namespaceHTMLElements=False)

        def ser(node) -> str:
            buf = ""
            for child in node:
                tag = child.tag
                if not isinstance(tag, str):
                    continue
                if "}" in tag:
                    tag = tag.split("}", 1)[1]
                attrs = "".join(f' {k}="{v}"' for k, v in child.attrib.items())
                buf += f"<{tag}{attrs}>"
                if child.text:
                    buf += child.text
                buf += ser(child)
                buf += f"</{tag}>"
                if child.tail:
                    buf += child.tail
            return buf

        inner = ser(frag)
        count = sum(1 for e in frag.iter() if isinstance(e.tag, str)) - 1
        return inner, max(count, 0)
    except Exception:
        count = len(re.findall(r"<[a-zA-Z][a-zA-Z0-9-]*(?=[\s/>])", s))
        return s, count


def _build_html_lookup(js: str) -> Dict[str, Dict[str, Any]]:
    lookup: Dict[str, Dict[str, Any]] = {}
    for s in _extract_html_inputs(js):
        html, count = _normalize_html(s)
        lookup[s] = {"html": html, "count": count}
    return lookup


def _b64_sha256(s: str) -> str:
    return base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode("ascii")


def _prepare_stubs(challenge_js: str, fe_tag: str = "dev", fe_sha: str = "hash") -> str:
    lookup = _build_html_lookup(challenge_js)
    return (
        _load_stubs()
        .replace("__UA_JSON__", json.dumps(USER_AGENT))
        .replace("__HTML_LOOKUP_JSON__", json.dumps(lookup))
        .replace("__FE_TAG_JSON__", json.dumps(fe_tag))
        .replace("__FE_SHA_JSON__", json.dumps(fe_sha))
    )


def _challenge_text(value: Any) -> str:
    """Conversione uguale a String() di JavaScript per gli hash."""
    if value is True:
        return "true"
    if value is False:
        return "false"
    if value is None:
        return "null"
    return str(value)


def _finish_result(
    res: Dict[str, Any], started: Optional[float] = None, stack: Optional[str] = None
) -> str:
    """Trasforma il risultato della sfida nell'header x-vqd-hash-1."""
    client_hashes = list(res.get("client_hashes") or [])
    if not client_hashes:
        raise ChallengeError("la sfida non ha prodotto client_hashes")
    client_hashes[0] = USER_AGENT
    res["client_hashes"] = [_b64_sha256(_challenge_text(v)) for v in client_hashes]
    meta = res.get("meta") or {}
    meta["origin"] = "https://duck.ai"
    bundle = stack or "https://duck.ai/dist/duckai-dist/entry.duckai.js"
    meta["stack"] = f"Error\n    at l ({bundle}:2:1695625)\n    at async {bundle}:2:1519117"
    elapsed = int((time.monotonic() - started) * 1000) if started else 15
    # Il browser misura solo l'esecuzione della sfida (tipicamente 8–27 ms),
    # non l'avvio del runtime: un valore enorme sembra automazione.
    meta["duration"] = str(max(5, min(40, elapsed)))
    res["meta"] = meta
    payload = json.dumps(res, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(payload).decode("ascii")


# ---- runtime: Node.js ----

_NODE_RUNNER = r"""
const fs = require('fs');
const vm = require('vm');
const [stubsPath, challengePath] = process.argv.slice(2);
const stubs = fs.readFileSync(stubsPath, 'utf8');
const challenge = fs.readFileSync(challengePath, 'utf8');
const sandbox = {
  console, Proxy, Reflect, Symbol, Object, Array, JSON, Math, Number, String,
  Boolean, Promise, Error, TypeError, RangeError, Date, RegExp,
  parseInt, parseFloat, isNaN, isFinite,
  encodeURIComponent, decodeURIComponent, encodeURI, decodeURI,
  Uint8Array, Uint16Array, Uint32Array, Int8Array, Int16Array, Int32Array,
  Float32Array, Float64Array, ArrayBuffer, DataView, Map, Set, WeakMap, WeakSet,
  BigInt, globalThis: null
};
vm.createContext(sandbox);
sandbox.globalThis = sandbox;
vm.runInContext(stubs, sandbox, { filename: 'stubs.js' });
let p;
try {
  p = vm.runInContext('(' + challenge + ')', sandbox, { filename: 'challenge.js' });
} catch (e) {
  process.stdout.write(JSON.stringify({ ok: false, error: String((e && e.stack) || e) }));
  process.exit(0);
}
Promise.resolve(p).then(
  (v) => process.stdout.write(JSON.stringify({ ok: true, result: v })),
  (e) => process.stdout.write(JSON.stringify({ ok: false, error: String((e && e.stack) || e) }))
);
"""


def _solve_with_node(challenge_js: str, stubs: str) -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="penny-chal-") as td:
        stubs_path = os.path.join(td, "stubs.js")
        chal_path = os.path.join(td, "challenge.b64")
        run_path = os.path.join(td, "runner.js")
        with open(stubs_path, "w", encoding="utf-8") as f:
            f.write(stubs)
        with open(chal_path, "w", encoding="utf-8") as f:
            f.write(challenge_js)
        with open(run_path, "w", encoding="utf-8") as f:
            f.write(_NODE_RUNNER)
        proc = subprocess.run(
            ["node", run_path, stubs_path, chal_path],
            capture_output=True,
            timeout=30,
        )
    try:
        data = json.loads(proc.stdout.decode("utf-8", "replace"))
    except Exception:
        raise ChallengeError(
            f"node: output illeggibile: {proc.stderr.decode('utf-8', 'replace')[:200]}"
        )
    if not data.get("ok"):
        raise ChallengeError(f"node: {data.get('error', 'errore sconosciuto')}")
    return data["result"]


# ---- runtime: engine Python embeddedi ----


def _solve_with_engine(challenge_js: str, stubs: str) -> Dict[str, Any]:
    """Prova py_mini_racer / mini_racer / quickjs in ordine."""
    errors: List[str] = []

    wrapper = (
        "(%s).then(function(v){__R=v;}).catch(function(e){__E=String((e&&e.stack)||e);});"
        % challenge_js
    )

    def run_mini_racer(mod) -> Dict[str, Any]:
        ctx = mod.MiniRacer()
        ctx.eval(stubs)
        ctx.eval(wrapper)
        for _ in range(150):
            if ctx.execute("__R !== null || __E !== null"):
                break
            time.sleep(0.02)
        err = ctx.execute("__E")
        if err:
            raise ChallengeError(str(err))
        res = ctx.execute("__R")
        return res

    def run_quickjs() -> Dict[str, Any]:
        import quickjs

        ctx = quickjs.Context()
        ctx.eval(stubs)
        ctx.eval(wrapper)
        for _ in range(500):
            if ctx.eval("__R !== null || __E !== null"):
                break
            try:
                ctx.execute_pending_job()
            except Exception:
                pass
            time.sleep(0.01)
        err = ctx.eval("__E")
        if err:
            raise ChallengeError(str(err))
        res = ctx.eval("__R")
        if isinstance(res, dict):
            return res
        # quickjs restituisce un wrapper opaco per gli oggetti: la forma
        # JSON è il ponte affidabile verso Python.
        return json.loads(ctx.eval("JSON.stringify(__R)"))

    for name, fn in (
        ("py_mini_racer", lambda: run_mini_racer(__import__("py_mini_racer"))),
        ("mini_racer", lambda: run_mini_racer(__import__("mini_racer"))),
        ("quickjs", run_quickjs),
    ):
        try:
            res = fn()
            if isinstance(res, dict):
                return res
            errors.append(f"{name}: risultato non valido")
        except ChallengeError:
            raise
        except Exception as e:
            errors.append(f"{name}: {e}")
    raise ChallengeError("; ".join(errors) or "nessun runtime JS disponibile")


def solve_challenge(
    challenge_b64: str, stack: Optional[str] = None, fe_version: Optional[str] = None
) -> str:
    """Risolve la sfida x-vqd-hash-1 e restituisce l'header da inviare.

    ``fe_version`` è ``<tag>-<sha>`` e viene esposto alla pagina come
    ``__DDG_BE_VERSION__`` / ``__DDG_FE_CHAT_HASH__``.
    """
    started = time.monotonic()
    try:
        raw = str(challenge_b64).strip()
        raw += "=" * (-len(raw) % 4)
        js = base64.b64decode(raw).decode("utf-8", errors="replace")
    except Exception as e:
        raise ChallengeError(f"sfida non valida: {e}")

    tag, sha = "dev", "hash"
    if fe_version and "-" in fe_version:
        tag, sha = fe_version.rsplit("-", 1)
    stubs = _prepare_stubs(js, tag, sha)
    res: Optional[Dict[str, Any]] = None
    try:
        res = _solve_with_node(js, stubs)
    except FileNotFoundError:
        pass  # node assente: niente di male
    except Exception as e:
        log.debug("solver node fallito: %s", e)
    if res is None:
        res = _solve_with_engine(js, stubs)
    if not isinstance(res, dict):
        raise ChallengeError("la sfida non ha prodotto un risultato")
    return _finish_result(res, started, stack)


def make_fe_signals() -> str:
    """Telemetria di interazione del frontend (header x-fe-signals).

    La forma segue il flusso reale della pagina: prime impressioni, apertura
    della chat, alcuni eventi di digitazione e invio. I delta sono crescenti
    e ``end`` è successivo all'ultimo evento, come nel frontend.
    """
    now = int(time.time() * 1000)
    delta = 80 + int(time.time() * 1000) % 101
    events = [
        {"name": "onboarding_impression_1", "delta": delta},
    ]
    delta += 120 + int(time.time() * 1000) % 141
    events.append({"name": "onboarding_impression_2", "delta": delta})
    delta += 200 + int(time.time() * 1000) % 301
    events.append({"name": "startNewChat", "delta": delta})
    for _ in range(6 + int(time.time() * 1000) % 13):
        delta += 40 + int(time.time() * 1000) % 141
        events.append({"name": "user_input", "delta": delta, "trusted": True})
    delta += 120 + int(time.time() * 1000) % 231
    events.append({"name": "user_submit", "delta": delta, "trusted": True})
    payload = {
        "start": now - 3000,
        "events": events,
        "end": max(delta + 20 + int(time.time() * 1000) % 71, 3000),
    }
    return base64.b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode("ascii")


# ---------------------------------------------------------------------
# Client HTTP
# ---------------------------------------------------------------------


class DuckAIClient:
    """Sessione di chat verso duck.ai con storico, streaming e annullamento.

    Il chiamante non deve mai restare "appeso": ogni operazione di rete ha
    un timeout, gli errori sono tipizzati e `cancel()` chiude la risposta
    attiva. Lo storico viene aggiornato solo per risposte complete.
    """

    def __init__(self, model: str = DEFAULT_MODEL, system: Optional[str] = None):
        self.model = model if model in MODELS.values() else DEFAULT_MODEL
        self.messages: List[Dict[str, str]] = []
        self.system = system or None
        self.fe_version = DEFAULT_FE_VERSION
        self.fe_stack = "https://duck.ai/dist/duckai-dist/entry.duckai.js"
        # Una sola connessione HTTP/1.1 tiene insieme warm-up, sfida e chat:
        # alcuni controlli duck.ai legano la prova alla sessione TLS.
        self._conn = None
        self._conn_key = None
        self._cookies: Dict[str, str] = {}
        self._pending_hash: Optional[str] = None
        self._vqd4: Optional[str] = None
        self._last_request = 0.0
        self._warmed = False
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._response_guard = threading.Lock()
        self._active_response = None

    # ---- infrastruttura ----

    @staticmethod
    def _notify(callback, state: str, message: str = "") -> None:
        if callback:
            try:
                callback(state, message)
            except Exception:
                log.debug("callback di stato non riuscita", exc_info=True)

    def _check_cancel(self, cancel_event=None) -> None:
        if self._cancel.is_set() or (cancel_event is not None and cancel_event.is_set()):
            raise CancelledError("richiesta annullata")

    def _wait(self, seconds: float, cancel_event=None) -> None:
        """Attesa interrompibile: Stop non deve aspettare il rate limit."""
        deadline = time.monotonic() + max(0.0, seconds)
        while True:
            self._check_cancel(cancel_event)
            left = deadline - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(0.15, left))

    def cancel(self) -> None:
        """Annulla la richiesta corrente e chiude il socket di streaming."""
        self._cancel.set()
        with self._response_guard:
            response = self._active_response
        if response is not None:
            try:
                response.close()
            except Exception:
                pass

    def _set_active_response(self, response) -> None:
        with self._response_guard:
            self._active_response = response

    def _remember_cookies(self, response) -> None:
        values = []
        try:
            values = response.headers.get_all("Set-Cookie") or []
        except Exception:
            pass
        for value in values:
            jar = SimpleCookie()
            try:
                jar.load(value)
            except Exception:
                continue
            for key, morsel in jar.items():
                self._cookies[key] = morsel.value

    def _connection_for(self, url: str, timeout: float):
        parsed = urlsplit(url)
        secure = parsed.scheme == "https"
        key = (parsed.scheme, parsed.hostname, parsed.port or (443 if secure else 80))
        if self._conn is not None and key != self._conn_key:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
        if self._conn is None:
            cls = http.client.HTTPSConnection if secure else http.client.HTTPConnection
            self._conn = cls(parsed.hostname, key[2], timeout=timeout)
            self._conn_key = key
        else:
            self._conn.timeout = timeout
        return self._conn, parsed.path + (("?" + parsed.query) if parsed.query else "")

    def _open(
        self,
        method: str,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        body: Optional[bytes] = None,
        timeout: float = 30.0,
    ):
        """Richiesta HTTP con cookie e connessione riutilizzabile.

        La sfida anti-abuso e il POST successivo viaggiano sullo stesso
        canale: una connessione nuova per il chat può invalidare la prova.
        """
        base_headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "identity"}
        base_headers.update(_BROWSER_HEADERS)
        if headers:
            base_headers.update(headers)
        if self._cookies and not any(k.lower() == "cookie" for k in base_headers):
            base_headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self._cookies.items())
        conn, target = self._connection_for(url, timeout)
        try:
            conn.request(method, target, body=body, headers=base_headers)
            response = conn.getresponse()
        except (OSError, http.client.HTTPException):
            try:
                conn.close()
            except Exception:
                pass
            self._conn = None
            self._conn_key = None
            raise
        self._remember_cookies(response)
        if response.status >= 400:
            payload = response.read()
            try:
                response.close()
            except Exception:
                pass
            raise HTTPError(
                url, response.status, response.reason, response.headers, io.BytesIO(payload)
            )
        return response

    def _warm(self, cancel_event=None) -> None:
        if self._warmed:
            return
        self._check_cancel(cancel_event)
        html_headers = {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1",
        }
        try:
            r = self._open("GET", f"{BASE}/", headers=html_headers, timeout=15.0)
            self._set_active_response(r)
            try:
                html = r.read(500_000).decode("utf-8", "replace")
            finally:
                self._set_active_response(None)
                try:
                    r.close()
                except Exception:
                    pass
            tag = re.search(r"data-version-tag=[\"\']([^\"\']+)", html)
            sha = re.search(r"data-version-sha=[\"\']([^\"\']+)", html)
            if tag and sha:
                self.fe_version = f"{tag.group(1)}-{sha.group(1)}"
                log.info("fe_version: %s", self.fe_version)
            script = re.search(
                r"<script[^>]+src=[\"\']([^\"\']*"
                r"/dist/duckai-dist/entry\.duckai\.[a-zA-Z0-9]+\.js)[\"\']",
                html,
            )
            if script:
                src = script.group(1)
                self.fe_stack = src if src.startswith("http") else f"{BASE}{src}"
            self._warmed = True
        except CancelledError:
            raise
        except Exception as e:
            # Il prossimo messaggio riprova il warm-up, invece di restare
            # per sempre con una versione frontend potenzialmente vecchia.
            log.debug("warm-up non riuscito (proseguo): %s", e)

    def _fetch_challenge(self, cancel_event=None) -> str:
        self._check_cancel(cancel_event)
        if self._pending_hash:
            h = self._pending_hash
            self._pending_hash = None
            return h
        try:
            r = self._open(
                "GET",
                f"{BASE}/duckchat/v1/status",
                headers={
                    "Accept": "*/*",
                    "x-vqd-accept": "1",
                    "Cache-Control": "no-store",
                    "Pragma": "no-cache",
                    "Referer": f"{BASE}/",
                    "Origin": BASE,
                    "x-fe-version": self.fe_version,
                },
                timeout=15.0,
            )
            self._set_active_response(r)
            try:
                r.read()
            finally:
                self._set_active_response(None)
                try:
                    r.close()
                except Exception:
                    pass
        except HTTPError as e:
            self._raise_http(e)
        except CancelledError:
            raise
        except (OSError, TimeoutError, http.client.HTTPException) as e:
            self._check_cancel(cancel_event)
            raise TransientNetworkError(f"connessione a duck.ai non riuscita: {e}") from e
        self._check_cancel(cancel_event)
        self._vqd4 = r.headers.get("x-vqd-4") or self._vqd4
        challenge = r.headers.get("x-vqd-hash-1")
        if not challenge:
            raise ChallengeError("il server non ha restituito x-vqd-hash-1")
        return challenge

    # ---- chat ----

    def ask(
        self,
        prompt: str,
        *,
        model: Optional[str] = None,
        timeout: float = 90.0,
        cancel_event=None,
        on_status=None,
    ) -> str:
        """Invia un messaggio e restituisce la risposta completa."""
        chunks: List[str] = []
        for ev in self.stream(
            prompt, model=model, timeout=timeout, cancel_event=cancel_event, on_status=on_status
        ):
            msg = ev.get("message")
            if isinstance(msg, str):
                chunks.append(msg)
        return "".join(chunks).strip()

    @staticmethod
    def _conversation_text(system: Optional[str], messages: List[Dict[str, str]]) -> str:
        """Riduce lo storico a un solo turno utente, il formato accettato.

        duck.ai non conserva una conversazione lato server e rifiuta i turni
        ``assistant`` nel corpo. Il contesto resta quindi nel testo: il nuovo
        messaggio è sempre l'ultima riga e non si perde fra una domanda e
        l'altra. Nessun ruolo o marcatore inventato viene inviato come campo.
        """
        parts: List[str] = []
        if system:
            parts.append(system.strip())
        history = [m for m in messages if m.get("content", "").strip()]
        if history:
            # Il servizio rifiuta prompt troppo grandi: conserviamo sempre il
            # nuovo messaggio e accorciamo solo il contesto più vecchio.
            latest = history[-1]
            latest_line = (
                f"Nuovo messaggio della persona: {latest['content'].strip()}"
                if latest.get("role") == "user"
                else f"Ultimo messaggio: {latest.get('content', '').strip()}"
            )
            budget = max(800, 12000 - sum(len(p) for p in parts) - len(latest_line))
            older = []
            used = 0
            for message in reversed(history[:-1]):
                speaker = "Tu" if message.get("role") == "assistant" else "Persona"
                line = f"{speaker}: {message.get('content', '').strip()}"
                if used + len(line) + 2 > budget:
                    break
                older.append(line)
                used += len(line) + 2
            if older:
                parts.append("Conversazione finora (per contesto):")
                parts.extend(reversed(older))
            parts.append(latest_line)
        text = "\n\n".join(parts)
        # Il servizio rifiuta prompt oltre circa 16k caratteri: conserva
        # l'inizio (istruzioni) e la fine (la domanda appena scritta).
        if len(text) > 15000:
            text = text[:6800] + "\n\n[contesto accorciato]\n\n" + text[-8000:]
        return text

    def _build_payload(self, model: str, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        """Costruisce il corpo realmente accettato da ``/duckchat/v1/chat``.

        Il contenuto è una lista di parti (non una stringa) e il messaggio
        corrente è l'unico turno ``user``. Il vecchio campo ``durableStream``
        viene omesso: una chiave RSA inventata dal client provoca HTTP 400.
        """
        text = self._conversation_text(self.system, messages)
        payload: Dict[str, Any] = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": [{"type": "text", "text": text}],
                }
            ],
            "canUseTools": False,
            "canUseApproxLocation": None,
            "canDelegateImageGeneration": None,
            "canShowGreeting": False,
        }
        effort = _MODEL_EFFORT.get(model)
        if effort:
            payload["reasoningEffort"] = effort
        return payload

    def stream(
        self,
        prompt: str,
        *,
        model: Optional[str] = None,
        timeout: float = 90.0,
        cancel_event=None,
        on_status=None,
    ) -> Iterator[Dict[str, Any]]:
        """Genera gli eventi SSE appena arrivano (campo 'message' = token).

        Un solo retry automatico per sfida scaduta o errore di rete, e solo
        se non è ancora arrivato testo: mai risposte duplicate a metà.
        """
        self._cancel.clear()
        chosen_model = model or self.model
        with self._lock:
            self.messages.append({"role": "user", "content": prompt})
            chunks: List[str] = []
            challenge_retries = 0
            network_retries = 0
            rate_retries = 0
            try:
                self._notify(on_status, "preparing", "Preparo una conversazione sicura…")
                self._warm(cancel_event)
                while True:
                    self._check_cancel(cancel_event)
                    body = self._build_payload(chosen_model, list(self.messages))
                    try:
                        for ev in self._stream_once(
                            body, timeout=timeout, cancel_event=cancel_event, on_status=on_status
                        ):
                            self._check_cancel(cancel_event)
                            msg = ev.get("message")
                            if isinstance(msg, str) and msg:
                                chunks.append(msg)
                            yield ev
                        break
                    except ChallengeError:
                        if chunks or challenge_retries >= 2:
                            raise
                        challenge_retries += 1
                        self._pending_hash = None
                        self._notify(on_status, "retry", "Rinnovo il controllo di accesso…")
                        self._wait(0.6 + challenge_retries * 0.6, cancel_event)
                    except RateLimitError as e:
                        if chunks or rate_retries >= 1:
                            raise
                        rate_retries += 1
                        pause = min(30.0, max(2.0, e.retry_after or 8.0))
                        self._notify(
                            on_status, "waiting", "duck.ai chiede una breve pausa: riprovo…"
                        )
                        self._wait(pause, cancel_event)
                    except (
                        OSError,
                        TimeoutError,
                        http.client.HTTPException,
                        TransientNetworkError,
                        ChatTimeoutError,
                    ):
                        if chunks or network_retries >= 1:
                            raise
                        network_retries += 1
                        self._notify(on_status, "retry", "Connessione instabile: riprovo…")
                        self._wait(1.2, cancel_event)
                reply = "".join(chunks).strip()
                if reply:
                    self.messages.append({"role": "assistant", "content": reply})
                    self._notify(on_status, "done", "")
                else:
                    self.messages.pop()
                    raise DuckAIError("risposta vuota")
            except CancelledError:
                if not chunks and self.messages and self.messages[-1].get("role") == "user":
                    self.messages.pop()
                self._notify(on_status, "cancelled", "Richiesta annullata")
                raise
            except Exception:
                if not chunks and self.messages and self.messages[-1].get("role") == "user":
                    self.messages.pop()
                raise

    def _stream_once(
        self, body: Dict[str, Any], *, timeout: float, cancel_event=None, on_status=None
    ) -> Iterator[Dict[str, Any]]:
        self._check_cancel(cancel_event)
        wait = _MIN_INTERVAL - (time.monotonic() - self._last_request)
        if wait > 0:
            self._notify(on_status, "waiting", "Rispetto una piccola pausa del servizio…")
            self._wait(wait, cancel_event)

        self._notify(on_status, "connecting", "Mi collego a duck.ai…")
        challenge = self._fetch_challenge(cancel_event)
        self._check_cancel(cancel_event)
        self._notify(on_status, "challenge", "Verifico l'accesso al servizio…")
        solution = solve_challenge(challenge, stack=self.fe_stack, fe_version=self.fe_version)
        self._check_cancel(cancel_event)
        self._last_request = time.monotonic()

        payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        try:
            r = self._open(
                "POST",
                f"{BASE}/duckchat/v1/chat",
                headers={
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream",
                    "X-Vqd-Hash-1": solution,
                    "x-fe-signals": make_fe_signals(),
                    "x-fe-version": self.fe_version,
                    **({"x-vqd-4": self._vqd4} if self._vqd4 else {}),
                    "x-ddg-journey-id": uuid.uuid4().hex,
                    "x-duckai-chat-model": str(body.get("model", "")),
                    "x-duckai-response-id": uuid.uuid4().hex,
                    "x-duckai-consent-purposes": ("user-location,image-generation,web-search"),
                },
                body=payload,
                timeout=timeout,
            )
        except HTTPError as e:
            self._raise_http(e)
            return
        except (OSError, TimeoutError, http.client.HTTPException) as e:
            raise TransientNetworkError(f"connessione a duck.ai non riuscita: {e}") from e

        self._set_active_response(r)
        new_hash = r.headers.get("x-vqd-hash-1")
        if new_hash:
            self._pending_hash = new_hash
        self._vqd4 = r.headers.get("x-vqd-4") or self._vqd4

        saw_message = False
        buf = b""
        # read1 restituisce i byte già disponibili: con SSE i token non
        # restano fermi nel buffer in attesa di un blocco da 8 KiB.
        read_chunk = getattr(r, "read1", None) or r.read
        deadline = time.monotonic() + max(5.0, timeout)
        try:
            self._notify(on_status, "streaming", "Sto scrivendo…")
            while True:
                self._check_cancel(cancel_event)
                if time.monotonic() > deadline:
                    raise ChatTimeoutError("duck.ai non risponde: tempo scaduto")
                chunk = read_chunk(8192)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    line = line.rstrip(b"\r").decode("utf-8", "replace")
                    if not line.startswith("data:"):
                        continue
                    data = line[5:]
                    if data.startswith(" "):
                        data = data[1:]
                    if data == "[DONE]":
                        if not saw_message:
                            raise DuckAIError("stream vuoto")
                        return
                    if data.startswith(("[CHAT_TITLE", "[LIMIT", "[PING")):
                        continue
                    try:
                        obj = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    if obj.get("action") == "error":
                        self._handle_event_error(obj)
                    if isinstance(obj.get("message"), str) and obj["message"]:
                        saw_message = True
                    yield obj
            if not saw_message:
                raise DuckAIError("stream interrotto prima della risposta")
        except Exception as e:
            self._check_cancel(cancel_event)
            if isinstance(e, (DuckAIError, CancelledError)):
                raise
            if isinstance(e, (OSError, TimeoutError, http.client.HTTPException, ValueError)):
                raise TransientNetworkError(f"stream interrotto: {e}") from e
            raise
        finally:
            self._set_active_response(None)
            try:
                r.close()
            except Exception:
                pass

    @staticmethod
    def _handle_event_error(obj: Dict[str, Any]) -> None:
        msg = obj.get("type") or obj.get("error") or json.dumps(obj)
        status = obj.get("status")
        if status == 429 or msg == "ERR_RATE_LIMIT":
            retry = obj.get("retry_after") or obj.get("retryAfter")
            raise RateLimitError(str(msg), float(retry) if retry else None)
        if msg == "ERR_CONVERSATION_LIMIT":
            raise DuckAIError("conversazione troppo lunga: avviane una nuova")
        if msg in ("ERR_CHALLENGE", "ERR_INVALID_CHALLENGE"):
            raise ChallengeError(str(msg))
        if msg == "ERR_MODEL_UNAVAILABLE":
            raise ModelUnavailableError(str(msg))
        raise DuckAIError(str(msg))

    @staticmethod
    def _raise_http(e: HTTPError) -> None:
        body = ""
        try:
            body = e.read(2000).decode("utf-8", "replace")
        except Exception:
            pass
        if e.code == 429:
            if "ERR_INPUT_LIMIT" in body or "input" in body.lower() and "limit" in body.lower():
                raise DuckAIError("messaggio troppo lungo per duck.ai")
            ra = e.headers.get("Retry-After")
            try:
                retry = float(ra) if ra else None
            except ValueError:
                retry = None
            raise RateLimitError(body or "troppe richieste", retry)
        if e.code == 404 and "ERR_MODEL_UNAVAILABLE" in body:
            raise ModelUnavailableError(body)
        if e.code == 418:
            raise ChallengeError(f"sfida rifiutata: {body[:200]}")
        if e.code in (401, 403):
            raise ChallengeError(f"accesso non autorizzato (HTTP {e.code})")
        if e.code >= 500:
            raise DuckAIError("duck.ai è temporaneamente indisponibile")
        raise DuckAIError(f"HTTP {e.code}: {body[:200]}")

    def reset(self) -> None:
        self.messages = []
        self._pending_hash = None
        self._cancel.set()


def describe_error(exc: BaseException) -> str:
    """Traduce gli errori tecnici in una frase comprensibile per la UI."""
    if isinstance(exc, (TransientNetworkError, TimeoutError, OSError)):
        return "Non riesco a raggiungere duck.ai: controlla la connessione o riprova."
    if isinstance(exc, RateLimitError):
        if exc.retry_after:
            return f"duck.ai chiede una pausa: riprova fra circa {int(exc.retry_after)} secondi."
        return "duck.ai è un po' affollato: riprova fra poco."
    if isinstance(exc, ChatTimeoutError):
        return "duck.ai ci sta mettendo troppo: controlla la connessione o riprova."
    if isinstance(exc, ModelUnavailableError):
        return "Questo modello non è disponibile adesso: ne provo un altro."
    if isinstance(exc, ChallengeError):
        return "Il controllo di accesso di duck.ai non è riuscito: riprova fra poco."
    if isinstance(exc, CancelledError):
        return "Richiesta annullata."
    text = str(exc).lower()
    if "connessione" in text or "network" in text or "urlopen" in text:
        return "Non riesco a raggiungere duck.ai: controlla la connessione."
    return "duck.ai non è disponibile in questo momento."


def chat_once(
    prompt: str, *, model: str = DEFAULT_MODEL, system: Optional[str] = None, timeout: float = 90.0
) -> str:
    """Convenienza: singola domanda senza memoria."""
    return DuckAIClient(model=model, system=system).ask(prompt, timeout=timeout)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(chat_once(" ".join(sys.argv[1:]) or "Rispondi solo: OK"))
