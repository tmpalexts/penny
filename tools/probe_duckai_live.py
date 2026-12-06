#!/usr/bin/env python3
"""Diagnostica live di duck.ai, usata anche dal workflow CI.

Stampa solo informazioni tecniche e salva la sfida pubblica in ``artifacts/``
così il solver può essere verificato senza indovinare il protocollo.
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "penny"))

from penny import duckai  # noqa: E402

OUT = ROOT / "artifacts"
OUT.mkdir(exist_ok=True)


def main() -> int:
    client = duckai.DuckAIClient(system="Rispondi in italiano, breve.")
    report = {"ok": False, "model": client.model}
    try:
        client._warm()
        report["fe_version"] = client.fe_version
        report["fe_stack"] = client.fe_stack
        report["warmed"] = client._warmed
        print("frontend:", client.fe_version)
        print("bundle:", client.fe_stack)
        challenge = client._fetch_challenge()
        report["challenge_chars"] = len(challenge)
        (OUT / "challenge.b64").write_text(challenge, encoding="ascii")
        print("challenge chars:", len(challenge))
        proof = duckai.solve_challenge(
            challenge, stack=client.fe_stack, fe_version=client.fe_version
        )
        decoded = json.loads(__import__("base64").b64decode(proof))
        report["solved"] = {
            "keys": sorted(decoded),
            "client_hashes": len(decoded.get("client_hashes") or []),
            "server_hashes": len(decoded.get("server_hashes") or []),
            "meta": decoded.get("meta"),
        }
        print("solved:", json.dumps(report["solved"], ensure_ascii=False)[:1600])
        (OUT / "proof.json").write_text(json.dumps(decoded, indent=2), encoding="utf-8")
        client._last_request = 0
        body = client._build_payload(
            client.model,
            [
                {"role": "user", "content": "Rispondi esattamente con: prova live riuscita"},
            ],
        )
        events = list(client._stream_once(body, timeout=90))
        text = "".join(e.get("message", "") for e in events)
        report["answer"] = text
        report["ok"] = bool(text.strip())
        print("answer:", text[:1000])
    except BaseException as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        report["traceback"] = traceback.format_exc()
        print(report["error"])
        print(report["traceback"])
    finally:
        (OUT / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
