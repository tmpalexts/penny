"""Test del client duck.ai senza rete: streaming, storico e annullamento."""

from __future__ import annotations

import base64
import importlib.util
import json
import shutil
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "penny"))

from penny import duckai  # noqa: E402
from penny.duckai import (  # noqa: E402
    CancelledError,
    ChatTimeoutError,
    DuckAIClient,
    DuckAIError,
    RateLimitError,
    describe_error,
)
from penny.engine import ChatEngine  # noqa: E402


class FakeResponse:
    def __init__(self, chunks, headers=None):
        self.chunks = list(chunks)
        self.headers = headers or {}
        self.closed = False

    def read(self, _size=-1):
        if not self.chunks:
            return b""
        return self.chunks.pop(0)

    def read1(self, _size=-1):
        return self.read(_size)

    def close(self):
        self.closed = True


class DuckAIClientTests(unittest.TestCase):
    def _client(self, chunks):
        client = DuckAIClient()
        response = FakeResponse(chunks, {"x-vqd-hash-1": "prossima-sfida"})
        client._warm = lambda cancel_event=None: None
        client._wait = lambda seconds, cancel_event=None: None
        client._fetch_challenge = lambda cancel_event=None: "sfida"
        client._open = lambda *args, **kwargs: response
        return client, response

    def test_payload_rispetta_il_protocollo_reale_e_conserva_il_contesto(self):
        client = DuckAIClient(system="Sei Nina, rispondi in italiano.")
        payload = client._build_payload(
            client.model,
            [
                {"role": "user", "content": "Mi chiamo Alex"},
                {"role": "assistant", "content": "Piacere Alex!"},
                {"role": "user", "content": "Come mi chiamo?"},
            ],
        )
        self.assertNotIn("durableStream", payload)
        self.assertEqual(len(payload["messages"]), 1)
        message = payload["messages"][0]
        self.assertEqual(message["role"], "user")
        self.assertIsInstance(message["content"], list)
        text = message["content"][0]["text"]
        self.assertIn("Sei Nina", text)
        self.assertIn("Mi chiamo Alex", text)
        self.assertIn("Piacere Alex", text)
        self.assertIn("Come mi chiamo?", text)
        self.assertNotIn('"role": "assistant"', str(payload))
        self.assertFalse(payload["canUseTools"])

    def test_header_di_sfida_e_segnali_sono_completi(self):
        import base64
        import json

        client = DuckAIClient()
        client.fe_version = "versione-prova"
        captured = {}

        class Resp:
            headers = {"x-vqd-hash-1": "abc"}

            def read(self):
                return b""

            def close(self):
                pass

        def fake_open(method, url, headers=None, body=None, timeout=0):
            captured["headers"] = headers or {}
            return Resp()

        client._open = fake_open
        client._fetch_challenge()
        self.assertEqual(captured["headers"].get("x-fe-version"), "versione-prova")
        signals = json.loads(base64.b64decode(duckai.make_fe_signals()))
        self.assertTrue(signals["events"])
        self.assertGreaterEqual(signals["start"], 0)
        deltas = [event["delta"] for event in signals["events"]]
        self.assertEqual(deltas, sorted(deltas))
        self.assertTrue(any(event.get("trusted") for event in signals["events"]))
        self.assertIn("user_submit", [event["name"] for event in signals["events"]])
        self.assertGreater(signals["end"], deltas[-1])

    @unittest.skipUnless(shutil.which("node"), "Node.js non disponibile")
    def test_solver_node_esegue_una_sfida_con_dom_minimale(self):
        challenge = """(async function() {
          var d = document.createElement('div');
          var metriche = d.offsetWidth > 0 && d.offsetHeight > 0 &&
                         d.getBoundingClientRect().height > 0;
          d.innerHTML = '<span>uno</span><span>due</span>';
          return {client_hashes: [navigator.userAgent, String(metriche),
                                  String(d.querySelectorAll('*').length)],
                  meta: {}};
        })()"""
        raw = base64.b64encode(challenge.encode()).decode().rstrip("=")
        solved = duckai.solve_challenge(raw)
        proof = json.loads(base64.b64decode(solved))
        self.assertEqual(
            proof["client_hashes"],
            [
                duckai._b64_sha256(duckai.USER_AGENT),
                duckai._b64_sha256("true"),
                duckai._b64_sha256("2"),
            ],
        )
        self.assertEqual(proof["meta"]["origin"], "https://duck.ai")
        self.assertLessEqual(int(proof["meta"]["duration"]), 40)

    @unittest.skipUnless(importlib.util.find_spec("quickjs"), "quickjs non installato")
    def test_solver_quickjs_senza_node_restituisce_un_oggetto(self):
        challenge = """(async function() {
          var d = document.createElement('div');
          d.innerHTML = '<i>uno</i><i>due</i>';
          return {client_hashes: [navigator.userAgent,
                                  String(d.querySelectorAll('*').length)], meta: {}};
        })()"""
        raw = base64.b64encode(challenge.encode()).decode()
        with patch.object(
            duckai, "_solve_with_node", side_effect=FileNotFoundError("node assente")
        ):
            solved = duckai.solve_challenge(raw)
        proof = json.loads(base64.b64decode(solved))
        self.assertEqual(proof["client_hashes"][1], duckai._b64_sha256("2"))

    def test_streaming_arriva_un_pezzo_alla_volta_e_aggiorna_storico(self):
        client, _response = self._client(
            [
                b'data: {"message":"Ciao "}\n\n',
                b'data: {"message":"Nina!"}\n\n',
                b"data: [DONE]\n\n",
            ]
        )
        with (
            patch.object(duckai, "solve_challenge", return_value="ok"),
            patch.object(duckai, "_MIN_INTERVAL", 0),
        ):
            events = client.stream("Come va?")
            first = next(events)
            self.assertEqual(first["message"], "Ciao ")
            second = next(events)
            self.assertEqual(second["message"], "Nina!")
            self.assertEqual(list(events), [])
        self.assertEqual(
            client.messages,
            [
                {"role": "user", "content": "Come va?"},
                {"role": "assistant", "content": "Ciao Nina!"},
            ],
        )
        self.assertEqual(client._pending_hash, "prossima-sfida")

    def test_un_solo_retry_di_rete_senza_duplicare_il_messaggio(self):
        client = DuckAIClient()
        client._warm = lambda cancel_event=None: None
        client._wait = lambda seconds, cancel_event=None: None
        calls = []

        def flaky(body, *, timeout, cancel_event=None, on_status=None):
            calls.append(1)
            if len(calls) == 1:
                raise duckai.TransientNetworkError("rete instabile")
            yield {"message": "Tutto bene"}

        client._stream_once = flaky
        events = list(client.stream("ciao"))
        self.assertEqual([e["message"] for e in events], ["Tutto bene"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(
            client.messages,
            [
                {"role": "user", "content": "ciao"},
                {"role": "assistant", "content": "Tutto bene"},
            ],
        )

    def test_annullamento_chiude_la_risposta_attiva(self):
        client, response = self._client([])
        client._set_active_response(response)
        client.cancel()
        self.assertTrue(client._cancel.is_set())
        self.assertTrue(response.closed)
        with self.assertRaises(CancelledError):
            client._check_cancel()

    def test_evento_esterno_di_annullamento(self):
        client = DuckAIClient()
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(CancelledError):
            client._check_cancel(cancel)

    def test_errori_http_hanno_significato_per_la_persona(self):
        self.assertIn("affollato", describe_error(RateLimitError("x")))
        self.assertIn("pausa", describe_error(RateLimitError("x", 12)))
        self.assertIn("troppo", describe_error(ChatTimeoutError("x")))
        self.assertIn("annullata", describe_error(CancelledError("x")))


class FakeOnlineClient:
    def __init__(self, model):
        self.model = model
        self.cancelled = False

    def stream(self, text, *, timeout=90.0, cancel_event=None, on_status=None):
        yield {"message": "Ciao "}
        yield {"message": "dal web"}

    def reset(self):
        pass

    def cancel(self):
        self.cancelled = True


class FakeBrokenClient(FakeOnlineClient):
    def stream(self, text, *, timeout=90.0, cancel_event=None, on_status=None):
        raise DuckAIError("offline")
        yield  # pragma: no cover


class ChatEngineTests(unittest.TestCase):
    def test_reset_non_blocca_la_gui_e_ignora_la_risposta_vecchia(self):
        class BlockingClient(FakeOnlineClient):
            def __init__(self, model):
                super().__init__(model)
                self.started = threading.Event()
                self.release = threading.Event()

            def stream(self, text, *, timeout=90.0, cancel_event=None, on_status=None):
                self.started.set()
                self.release.wait(3)
                yield {"message": "risposta vecchia"}

        engine = ChatEngine()
        client = BlockingClient(engine.model)
        engine._client = client
        replies = []
        tokens = []
        states = []
        engine.ask_background(
            "prima", replies.append, on_token=tokens.append, on_status=states.append
        )
        self.assertTrue(client.started.wait(1))
        started = time.monotonic()
        engine.reset()
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 0.4)
        self.assertIsNone(engine._client)
        client.release.set()
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            with engine._cancel_guard:
                if engine._active_cancel is None:
                    break
            time.sleep(0.01)
        self.assertEqual(replies, [])
        self.assertEqual(tokens, [])
        self.assertEqual(states, [])

    def test_reset_senza_richiesta_resetta_il_client(self):
        class ResettableClient(FakeOnlineClient):
            def __init__(self, model):
                super().__init__(model)
                self.reset_called = False

            def reset(self):
                self.reset_called = True

        engine = ChatEngine()
        client = ResettableClient(engine.model)
        engine._client = client
        engine.reset()
        self.assertTrue(client.reset_called)
        self.assertIs(engine._client, client)

    def test_contesto_identico_non_azzera_la_conversazione(self):
        engine = ChatEngine()
        marker = object()
        engine._client = marker
        engine.set_profile_extra("solo nome")
        self.assertIsNone(engine._client)
        engine._client = marker
        engine.set_profile_extra("solo nome")
        self.assertIs(engine._client, marker)
        engine.set_persona(engine.voice, engine.name, engine.emoji)
        self.assertIs(engine._client, marker)
        engine.set_persona("Voce nuova", engine.name, engine.emoji)
        self.assertIsNone(engine._client)

    def test_streaming_online_passa_i_token_e_segna_la_fonte(self):
        engine = ChatEngine()
        engine._client = FakeOnlineClient(engine.model)
        tokens = []
        states = []
        reply = engine.ask(
            "ciao", on_token=tokens.append, on_status=lambda state, msg: states.append(state)
        )
        self.assertEqual(reply, "Ciao dal web")
        self.assertEqual(tokens, ["Ciao ", "dal web"])
        self.assertTrue(engine.last_was_ai)
        self.assertEqual(engine.last_error, "")

    def test_fallback_locale_e_spiegato_senza_eccezioni(self):
        engine = ChatEngine()
        engine._client = FakeBrokenClient(engine.model)
        tokens = []
        states = []
        reply = engine.ask(
            "ciao", on_token=tokens.append, on_status=lambda state, msg: states.append(state)
        )
        self.assertTrue(reply)
        self.assertEqual(tokens, [reply])
        self.assertFalse(engine.last_was_ai)
        self.assertTrue(engine.last_error)
        self.assertIn("offline", states)

    def test_annullamento_non_mostra_una_risposta_locale_indesiderata(self):
        class CancelClient(FakeOnlineClient):
            def stream(self, text, *, timeout=90.0, cancel_event=None, on_status=None):
                raise CancelledError("stop")
                yield  # pragma: no cover

        engine = ChatEngine()
        engine._client = CancelClient(engine.model)
        tokens = []
        reply = engine.ask("ciao", on_token=tokens.append)
        self.assertEqual(reply, "")
        self.assertTrue(engine.last_was_cancelled)
        self.assertEqual(tokens, [])


if __name__ == "__main__":
    unittest.main()
