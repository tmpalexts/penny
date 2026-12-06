"""Verifica reale opzionale: due turni di conversazione con duck.ai.

Non viene eseguita nella suite normale, perché richiede rete e un indirizzo
non limitato dal servizio. Sul proprio computer:

    PENNY_DUCKAI_LIVE=1 python3 -m unittest tests.test_duckai_live -v

Il test non invia dati del profilo: solo due frasi di prova inventate.
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "penny"))

from penny.duckai import DuckAIClient  # noqa: E402


@unittest.skipUnless(
    os.environ.get("PENNY_DUCKAI_LIVE") == "1", "richiede PENNY_DUCKAI_LIVE=1 e accesso a duck.ai"
)
class DuckAILiveTests(unittest.TestCase):
    def test_due_turni_reali_e_storico(self):
        client = DuckAIClient(system="Rispondi in italiano, con una frase breve.")
        first = client.ask("Rispondi esattamente con: prima prova riuscita", timeout=90)
        self.assertTrue(first.strip(), "prima risposta vuota")
        second = client.ask(
            "Quale parola ti ho chiesto di ripetere nel messaggio precedente? "
            "Rispondi con una sola parola.",
            timeout=90,
        )
        self.assertTrue(second.strip(), "seconda risposta vuota")
        self.assertEqual(
            [m["role"] for m in client.messages], ["user", "assistant", "user", "assistant"]
        )
        self.assertEqual(
            client.messages[0]["content"], "Rispondi esattamente con: prima prova riuscita"
        )
        print("\nDuck.ai reale:", first[:100], "/", second[:100])


if __name__ == "__main__":
    unittest.main()
