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
import json
import logging
import os
import random
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from http.cookiejar import CookieJar
from typing import Any, Dict, Iterator, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import HTTPCookieProcessor, Request, build_opener

log = logging.getLogger("penny.duckai")

BASE = "https://duck.ai"
DDG_BASE = "https://duckduckgo.com"

# Deve coincidere con lo User-Agent HTTP: la sfida lo incorpora nell'hash.
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Header "di browser" coerenti con USER_AGENT: duck.ai li richiede.
_BROWSER_HEADERS = {
    "Accept-Language": "it-IT,it;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": f"{BASE}/",
    "Origin": BASE,
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "Sec-Ch-Ua": '"Chromium";v="131", "Not_A Brand";v="24"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Linux"',
}

# Aggiornato automaticamente dal warm-up quando possibile.
DEFAULT_FE_VERSION = "serp_20261021_050521_ET-15b3c7c83d3199da0e30d34a2256d07cf59ef054"

# Modelli gratuiti attualmente esposti da duck.ai.
MODELS: Dict[str, str] = {
    "GPT-5.4 mini": "gpt-5.4-mini",
    "GPT-6 Luna": "gpt-6-luna",
    "Claude Haiku 4.5": "claude-haiku-4-5",
    "Mistral Small": "mistral-small-2603",
    "GPT-OSS 120B": "tinfoil/gpt-oss-120b",
    "Gemma 4 31B": "tinfoil/gemma4-31b",
}
DEFAULT_MODEL = "gpt-5.4-mini"

# Effort di ragionamento predefinito per i modelli che lo supportano
# (duck.ai lo richiede esplicitamente nel payload).
_MODEL_EFFORT: Dict[str, str] = {
    "gpt-6-luna": "none",
    "gpt-5.4-mini": "none",
    "claude-haiku-4-5": "none",
    "tinfoil/gpt-oss-120b": "low",
    "tinfoil/gemma4-31b": "none",
    "mistral-small-2603": "",  # nessun reasoningEffort per Mistral
}

_MIN_INTERVAL = 15.0  # secondi fra una richiesta e l'altra (rate limit duck.ai)


class DuckAIError(Exception):
    """Errore generico del client duck.ai."""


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


def _prepare_stubs(challenge_js: str) -> str:
    lookup = _build_html_lookup(challenge_js)
    return (
        _load_stubs()
        .replace("__UA_JSON__", json.dumps(USER_AGENT))
        .replace("__HTML_LOOKUP_JSON__", json.dumps(lookup))
    )


def _finish_result(res: Dict[str, Any], started: Optional[float] = None) -> str:
    """Trasforma il risultato della sfida nell'header x-vqd-hash-1."""
    client_hashes = list(res.get("client_hashes") or [])
    if not client_hashes:
        raise ChallengeError("la sfida non ha prodotto client_hashes")
    client_hashes[0] = USER_AGENT
    res["client_hashes"] = [_b64_sha256(t) for t in client_hashes]
    meta = res.get("meta") or {}
    meta["origin"] = "https://duck.ai"
    meta.setdefault("stack", "Error\nat solve (penny)")
    elapsed = int((time.monotonic() - started) * 1000) if started else 15
    meta["duration"] = str(max(elapsed, 1))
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
            capture_output=True, timeout=30,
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
        return ctx.eval("__R")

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


def solve_challenge(challenge_b64: str) -> str:
    """Risolve la sfida x-vqd-hash-1 e restituisce l'header da inviare."""
    started = time.monotonic()
    try:
        js = base64.b64decode(challenge_b64).decode("utf-8", errors="replace")
    except Exception as e:
        raise ChallengeError(f"sfida non valida: {e}")

    stubs = _prepare_stubs(js)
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
    return _finish_result(res, started)


def make_fe_signals() -> str:
    """Telemetria di interazione del frontend (header x-fe-signals).

    Il frontend reale invia b64(JSON({start, events, end})); per un client
    headless l'oggetto minimo è sufficiente.
    """
    payload = {"start": int(time.time() * 1000), "events": [], "end": 0}
    return base64.b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode("ascii")


# ---------------------------------------------------------------------
# Chiave pubblica RSA effimera per "durableStream" (solo pubblica: serve
# al server per riprendere lo stream, non decifriamo nulla lato client)
# ---------------------------------------------------------------------


def _b64u_int(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8 or 1, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _is_probable_prime(n: int) -> bool:
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47):
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while not d & 1:
        d //= 2
        s += 1
    for a in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def _random_prime(bits: int) -> int:
    while True:
        n = secrets.randbits(bits) | (1 << (bits - 1)) | 1
        if _is_probable_prime(n):
            return n


def generate_jwk() -> Dict[str, Any]:
    while True:
        p, q = _random_prime(1024), _random_prime(1024)
        n = p * q
        if p != q and n.bit_length() == 2048:
            break
    return {
        "alg": "RSA-OAEP-256",
        "e": _b64u_int(65537),
        "ext": True,
        "key_ops": ["encrypt"],
        "kty": "RSA",
        "n": _b64u_int(n),
        "use": "enc",
    }


# ---------------------------------------------------------------------
# Client HTTP
# ---------------------------------------------------------------------


class DuckAIClient:
    """Sessione di chat verso duck.ai con storico."""

    def __init__(self, model: str = DEFAULT_MODEL, system: Optional[str] = None):
        self.model = model if model in MODELS.values() else DEFAULT_MODEL
        self.messages: List[Dict[str, str]] = []
        # duck.ai accetta solo ruoli user/assistant: il system prompt viene
        # unito al primo messaggio utente al momento del payload.
        self.system = system or None
        self.fe_version = DEFAULT_FE_VERSION
        self._cookiejar = CookieJar()
        self._opener = build_opener(HTTPCookieProcessor(self._cookiejar))
        self._pending_hash: Optional[str] = None
        self._last_request = 0.0
        self._warmed = False
        self._jwk: Optional[Dict[str, Any]] = None
        self._lock = threading.Lock()

    # ---- infrastruttura ----

    def _open(self, method: str, url: str, headers: Optional[Dict[str, str]] = None,
              body: Optional[bytes] = None, timeout: float = 30.0):
        base_headers = {"User-Agent": USER_AGENT}
        base_headers.update(_BROWSER_HEADERS)
        if headers:
            base_headers.update(headers)
        req = Request(url, data=body, headers=base_headers, method=method)
        return self._opener.open(req, timeout=timeout)

    def _warm(self) -> None:
        if self._warmed:
            return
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
            html = r.read(500_000).decode("utf-8", "replace")
            tag = re.search(r'data-version-tag=["\']([^"\']+)', html)
            sha = re.search(r'data-version-sha=["\']([^"\']+)', html)
            if tag and sha:
                self.fe_version = f"{tag.group(1)}-{sha.group(1)}"
                log.info("fe_version: %s", self.fe_version)
            # cookie di sessione "di default" del frontend duck.ai
            from http.cookiejar import Cookie

            for name, value in (("5", "1"), ("ah", "wt-wt"), ("dcs", "1"),
                                ("dcm", "3"), ("isRecentChatOn", "1")):
                for domain in (".duck.ai", ".duckduckgo.com"):
                    self._cookiejar.set_cookie(Cookie(
                        0, name, value, None, False, domain, True,
                        domain.startswith("."), "/", True, True, None,
                        True, None, None, {}, False))
            self._open(
                "GET",
                f"{DDG_BASE}/?q=DuckDuckGo+AI+Chat&ia=chat&duckai=1",
                headers=html_headers, timeout=15.0,
            )
        except Exception as e:
            log.debug("warm-up non riuscito (proseguo): %s", e)
        self._warmed = True

    def _fetch_challenge(self) -> str:
        if self._pending_hash:
            h = self._pending_hash
            self._pending_hash = None
            return h
        r = self._open(
            "GET",
            f"{BASE}/duckchat/v1/status?request={uuid.uuid4().hex}",
            headers={
                "Accept": "*/*",
                "x-vqd-accept": "1",
                "Cache-Control": "no-store",
                "Pragma": "no-cache",
                "Referer": f"{BASE}/",
                "Origin": BASE,
            },
            timeout=15.0,
        )
        r.read()
        challenge = r.headers.get("x-vqd-hash-1")
        if not challenge:
            raise ChallengeError("il server non ha restituito x-vqd-hash-1")
        return challenge

    # ---- chat ----

    def ask(self, prompt: str, *, model: Optional[str] = None, timeout: float = 90.0) -> str:
        """Invia un messaggio e restituisce la risposta completa."""
        chunks: List[str] = []
        for ev in self.stream(prompt, model=model, timeout=timeout):
            msg = ev.get("message")
            if isinstance(msg, str):
                chunks.append(msg)
        return "".join(chunks).strip()

    def _build_payload(self, model: str, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        if self._jwk is None:
            self._jwk = generate_jwk()
        wire: List[Dict[str, str]] = [dict(m) for m in messages]
        if self.system and wire:
            for m in wire:
                if m["role"] == "user":
                    m["content"] = f"{self.system}\n\n{m['content']}"
                    break
        payload: Dict[str, Any] = {
            "model": model,
            "metadata": {
                "toolChoice": {
                    "NewsSearch": False,
                    "VideosSearch": False,
                    "LocalSearch": False,
                    "WeatherForecast": False,
                }
            },
            "messages": wire,
            "canUseTools": True,
        }
        effort = _MODEL_EFFORT.get(model, "none")
        if effort:
            payload["reasoningEffort"] = effort
        payload["canUseApproxLocation"] = None
        payload["canDelegateImageGeneration"] = False
        payload["canUseWebSearch"] = False
        payload["canUploadFiles"] = False
        payload["canShowGreeting"] = False
        payload["canShowQuestionCards"] = False
        payload["durableStream"] = {
            "messageId": str(uuid.uuid4()),
            "conversationId": str(uuid.uuid4()),
            "publicKey": self._jwk,
        }
        return payload

    def stream(self, prompt: str, *, model: Optional[str] = None,
               timeout: float = 90.0) -> Iterator[Dict[str, Any]]:
        """Invia un messaggio e genera gli eventi SSE (campo 'message' = token)."""
        with self._lock:
            self.messages.append({"role": "user", "content": prompt})
            body = self._build_payload(model or self.model, list(self.messages))
            try:
                events = list(self._stream_once(body, timeout=timeout))
            except ChallengeError:
                # una seconda chance con sfida nuova: a volte il server rifiuta
                self._pending_hash = None
                body = self._build_payload(model or self.model, list(self.messages))
                events = list(self._stream_once(body, timeout=timeout))
            reply = "".join(e.get("message", "") for e in events if isinstance(e.get("message"), str))
            if reply:
                self.messages.append({"role": "assistant", "content": reply})
            else:
                self.messages.pop()  # conversazione coerente anche in caso d'errore
            yield from events

    def _stream_once(self, body: Dict[str, Any], *, timeout: float) -> Iterator[Dict[str, Any]]:
        self._warm()
        wait = _MIN_INTERVAL - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)

        challenge = self._fetch_challenge()
        solution = solve_challenge(challenge)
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
                    "x-ddg-journey-id": uuid.uuid4().hex,
                    "x-duckai-response-id": uuid.uuid4().hex,
                    "x-duckai-continuation": "resubmit-context",
                    "x-duckai-consent-purposes": "user-location,image-generation,web-search",
                    "x-duckai-tool-approval": "web-search",
                },
                body=payload,
                timeout=timeout,
            )
        except HTTPError as e:
            self._raise_http(e)
            return  # mai raggiunto

        new_hash = r.headers.get("x-vqd-hash-1")
        if new_hash:
            self._pending_hash = new_hash

        saw = False
        buf = b""
        for chunk in iter(lambda: r.read(8192), b""):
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
                    if not saw:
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
                    saw = True
                yield obj
        if not saw:
            raise DuckAIError("stream interrotto prima della risposta")

    @staticmethod
    def _handle_event_error(obj: Dict[str, Any]) -> None:
        msg = obj.get("type") or obj.get("error") or json.dumps(obj)
        status = obj.get("status")
        if status == 429 or msg == "ERR_RATE_LIMIT":
            raise RateLimitError(str(msg))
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
            ra = e.headers.get("Retry-After")
            raise RateLimitError(body or "rate limit", float(ra) if ra else None)
        if e.code == 404 and "ERR_MODEL_UNAVAILABLE" in body:
            raise ModelUnavailableError(body)
        if e.code == 418:
            raise ChallengeError(f"sfida rifiutata: {body[:200]}")
        raise DuckAIError(f"HTTP {e.code}: {body[:200]}")

    def reset(self) -> None:
        self.messages = []


def chat_once(prompt: str, *, model: str = DEFAULT_MODEL,
              system: Optional[str] = None, timeout: float = 90.0) -> str:
    """Convenienza: singola domanda senza memoria."""
    return DuckAIClient(model=model, system=system).ask(prompt, timeout=timeout)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(chat_once(" ".join(sys.argv[1:]) or "Rispondi solo: OK"))
