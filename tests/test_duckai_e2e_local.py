"""Giro completo del client contro un piccolo server duck.ai finto.

Esercita HTTP, versione frontend, sfida JS davvero eseguita, header, payload,
SSE e riuso della sfida restituita nel turno successivo. Non sostituisce il
test live con il servizio reale, ma evita che i test si fermino ai mock.
"""
from __future__ import annotations

import base64
import json
import shutil
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "penny"))

from penny import duckai  # noqa: E402
from penny.duckai import DuckAIClient  # noqa: E402

CHALLENGE = """(async function() {
  return {client_hashes: [navigator.userAgent,
                          window.top.__DDG_BE_VERSION__,
                          window.top.__DDG_FE_CHAT_HASH__],
          meta: {origin: "https://duck.ai"}};
})()"""


class FakeDuckAI(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    status_calls = 0
    chats = []

    def log_message(self, *_args):
        pass

    def _bytes(self, data: bytes, content_type: str, headers=None):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            html = (b'<html data-version-tag="test" '
                    b'data-version-sha="abc123"></html>')
            self._bytes(html, "text/html")
            return
        if self.path.startswith("/duckchat/v1/status"):
            type(self).status_calls += 1
            encoded = base64.b64encode(CHALLENGE.encode()).decode()
            self._bytes(b'{"status":"0"}', "application/json",
                        {"x-vqd-hash-1": encoded})
            return
        self.send_error(404)

    def do_POST(self):
        if self.path != "/duckchat/v1/chat":
            self.send_error(404)
            return
        size = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(size))
        type(self).chats.append({
            "body": body,
            "proof": self.headers.get("x-vqd-hash-1"),
            "signals": self.headers.get("x-fe-signals"),
            "model": self.headers.get("x-duckai-chat-model"),
            "version": self.headers.get("x-fe-version"),
        })
        encoded = base64.b64encode(CHALLENGE.encode()).decode()
        answer = b'data: {"message":"Ciao "}\n\n' \
                 b'data: {"message":"dal server"}\n\n' \
                 b'data: [DONE]\n\n'
        self._bytes(answer, "text/event-stream", {"x-vqd-hash-1": encoded})


@unittest.skipUnless(shutil.which("node"), "Node.js non disponibile")
class DuckAIEndToEndTests(unittest.TestCase):
    def test_due_turni_completi_con_sfida_e_contesto(self):
        FakeDuckAI.status_calls = 0
        FakeDuckAI.chats = []
        server = ThreadingHTTPServer(("127.0.0.1", 0), FakeDuckAI)
        server.daemon_threads = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.object(duckai, "BASE", f"http://127.0.0.1:{server.server_port}"), \
                 patch.object(duckai, "_MIN_INTERVAL", 0):
                client = DuckAIClient(system="Sei Nina.")
                first = client.ask("Prima domanda", timeout=10)
                second = client.ask("Seconda domanda", timeout=10)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)
        self.assertEqual(first, "Ciao dal server")
        self.assertEqual(second, "Ciao dal server")
        # Il secondo turno usa la sfida arrivata con la risposta precedente.
        self.assertEqual(FakeDuckAI.status_calls, 1)
        self.assertEqual(len(FakeDuckAI.chats), 2)
        first_chat, second_chat = FakeDuckAI.chats
        self.assertEqual(first_chat["model"], client.model)
        self.assertEqual(first_chat["version"], "test-abc123")
        self.assertTrue(first_chat["proof"])
        proof = json.loads(base64.b64decode(first_chat["proof"]))
        self.assertEqual(proof["client_hashes"][1],
                         duckai._b64_sha256("test"))
        self.assertEqual(proof["client_hashes"][2],
                         duckai._b64_sha256("abc123"))
        self.assertIn("entry.duckai", proof["meta"]["stack"])
        self.assertTrue(json.loads(base64.b64decode(
            first_chat["signals"]))["events"])
        message = second_chat["body"]["messages"][0]
        self.assertEqual(message["role"], "user")
        self.assertIsInstance(message["content"], list)
        self.assertIn("Sei Nina", message["content"][0]["text"])
        self.assertIn("Prima domanda", message["content"][0]["text"])
        self.assertIn("Ciao dal server", message["content"][0]["text"])
        self.assertIn("Seconda domanda", message["content"][0]["text"])
        self.assertNotIn("durableStream", second_chat["body"])
        self.assertEqual([m["role"] for m in client.messages],
                         ["user", "assistant", "user", "assistant"])


if __name__ == "__main__":
    unittest.main()
