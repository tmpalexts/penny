#!/usr/bin/env python3
"""demo_server.py — DEMO PROVABILE della personalità adattiva di Penny & Friends.

Avvio:  python3 demo_server.py [porta]
Poi apri l'indirizzo mostrato. Ogni sessione = un'installazione con il PROPRIO
profilo (install_id unico) che cresce nel tempo.

Solo libreria standard + i moduli veri del prodotto (profile, tips).
"""

import http.server
import json
import os
import random
import socketserver
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from penny import tips  # noqa: E402
from penny.profile import Profile  # noqa: E402

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "penny", "characters", "assets")
SPRITES_OK = {f for f in os.listdir(ASSETS) if f.endswith(".png")}
ASSETS_OK = {f for f in os.listdir(ASSETS) if f.endswith((".png", ".wav"))}
MIME = {".png": "image/png", ".wav": "audio/wav"}
KIND = {"nina": "cat", "buddy": "dog", "penny": "pen"}
EMOJI = {"nina": "🐱", "buddy": "🐶", "penny": "🖊️"}
BASE_NAME = {"nina": "Nina", "buddy": "Buddy", "penny": "Penny"}
DEMO_GAP = 26.0  # secondi fra una domanda e l'altra in demo (accelerato)

SESSIONS = {}
DEMO_DIR = os.path.join(os.path.expanduser("~"), ".penny_demo_profiles")
os.makedirs(DEMO_DIR, exist_ok=True)


def _clean_sid(s):
    return "".join(c for c in str(s or "") if c.isalnum())[:32]


def get_session(handler):
    """Sessione via ?sid=… (localStorage) — i cookie in un iframe di
    terze parti vengono bloccati: la query string funziona sempre."""
    sid = ""
    qs = handler.path.split("?", 1)[1] if "?" in handler.path else ""
    for part in qs.split("&"):
        if part.startswith("sid="):
            sid = _clean_sid(part[4:])
    if not sid:
        for part in handler.headers.get("Cookie", "").split(";"):
            part = part.strip()
            if part.startswith("sid="):
                sid = _clean_sid(part[4:])
    fresh = False
    if not sid:
        sid = uuid.uuid4().hex[:12]
        fresh = True
    if sid not in SESSIONS:
        prof = Profile(path=os.path.join(DEMO_DIR, f"{sid}.json"))
        prof.schedule_first_demo_question(12.0)  # prima domanda tra ~12s
        SESSIONS[sid] = {"profile": prof, "sid": sid}
        fresh = True
    handler._set_sid = sid if fresh else None
    return SESSIONS[sid]


def pet_state(sess, pet):
    prof = sess["profile"]
    d = {
        "pet": pet,
        "name": prof.pet_name(pet, BASE_NAME[pet]),
        "emoji": EMOJI[pet],
        "kind": KIND[pet],
        "name_history": prof.data["pets"].get(pet, {}).get("name_history", []),
    }
    d.update(prof.axes(pet))  # playful/affectionate/festive in chiaro
    return d


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    # CORS: la demo deve funzionare dentro QUALSIASI anteprima/iframe
    # (dove l'origine è opaca e cookie/storage sono bloccati).
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    # ───────────────────────────────────────────────────── util

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if getattr(self, "_set_sid", None):
            self.send_header("Set-Cookie", f"sid={self._set_sid}; Path=/; Max-Age=86400")
        self.end_headers()
        self.wfile.write(body)

    def _read(self):
        n = int(self.headers.get("Content-Length", 0))
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return {}

    # ───────────────────────────────────────────────────── rotte

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/motion", "/motion.html"):
            here = os.path.dirname(os.path.abspath(__file__))
            with open(os.path.join(here, "motion.html"), "rb") as f:
                body = f.read()
            with open(os.path.join(here, "rig3d.js"), "rb") as f:
                rig3d = f.read()
            body = body.replace(b"/*__RIG3D_MODEL__*/", rig3d, 1)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            sess = get_session(self)
            if getattr(self, "_set_sid", None):
                self.send_header("Set-Cookie", f"sid={self._set_sid}; Path=/; Max-Age=86400")
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/":
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            sess = get_session(self)
            if getattr(self, "_set_sid", None):
                self.send_header("Set-Cookie", f"sid={self._set_sid}; Path=/; Max-Age=86400")
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/rig3d_assets.js" or path in {
            "/rig3d_assets_nina.js",
            "/rig3d_assets_buddy.js",
            "/rig3d_assets_penny.js",
        }:
            # I bundle 3D sono accanto a motion.html, non nella cartella immagini.
            bundle = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), path.rsplit("/", 1)[-1]
            )
            with open(bundle, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=3600")
            self.end_headers()
            self.wfile.write(data)
            return
        if path.startswith(("/sprite/", "/assets/")):
            prefix = "/sprite/" if path.startswith("/sprite/") else "/assets/"
            relative = path[len(prefix) :]
            # Le pelli complete stanno in assets/models3d: consentiamo solo
            # quel percorso relativo, mai risalite o file arbitrari.
            parts = relative.split("/")
            allowed = (len(parts) == 1 and parts[0] in ASSETS_OK) or (
                len(parts) == 2
                and parts[0] == "models3d"
                and parts[1].endswith(".png")
                and ".." not in parts[1]
            )
            if allowed:
                source = os.path.join(ASSETS, *parts)
                if os.path.isfile(source):
                    with open(source, "rb") as f:
                        data = f.read()
                    ext = os.path.splitext(parts[-1])[1].lower()
                    self.send_response(200)
                    self.send_header("Content-Type", MIME.get(ext, "application/octet-stream"))
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "public, max-age=3600")
                    self.end_headers()
                    self.wfile.write(data)
                    return
            self.send_error(404)
            return
        sess = get_session(self)
        prof = sess["profile"]
        if path == "/api/state":
            self._json(self._state(sess))
        elif path == "/api/question":
            if prof.question_due():
                qid, qtext = prof.next_question()
                prof.record_question(qid, gap_hint=DEMO_GAP)
                prof.set_pending(qid, qtext, "nina")
                self._json({"question": qtext, "q": qid})
            else:
                self._json({"due_in": max(0, round(prof.data["next_question_at"] - time.time()))})
        elif path == "/api/train":
            self._json(self._draw_train(prof))
        elif path == "/api/suggestion":
            self._json({"suggestion": prof.suggestion()})
        else:
            self.send_error(404)

    def _draw_train(self, prof):
        """Estrae una domanda PRONTA da subito: nessuna attesa, nessun countdown."""
        qid, qtext = prof.next_question("menu")
        prof.record_question(qid, gap_hint=DEMO_GAP)
        prof.set_pending(qid, qtext, "nina")
        return {
            "qid": qid,
            "question": qtext,
            "options": [
                {"label": o["label"], "topics": o["topics"]} for o in prof.question_options(qid)
            ],
        }

    def do_POST(self):
        path = self.path.split("?")[0]
        sess = get_session(self)
        prof = sess["profile"]
        data = self._read()
        if path == "/api/train":
            qid = data.get("qid") or ""
            text = (data.get("text") or "").strip()
            topics = data.get("topics") or []
            if not text:
                self._json({"error": "risposta vuota"}, 400)
                return
            pend = prof.pending_question()
            qtext = pend["text"] if pend and pend.get("q") == qid else qid
            got = prof.record_answer(qid, qtext, text, extra_topics=topics)
            prof.clear_pending()
            prof.reward("nina", random.choice(("playful", "affectionate", "festive")), 0.02)
            prof.interact("train")
            pretty = [t.replace(chr(95), chr(32)) for t in got[:3]]
            reaction = random.choice(
                [
                    (
                        "Segnato! "
                        + (
                            "Interessi nuovi: " + ", ".join(pretty)
                            if pretty
                            else "Lo terrò a mente"
                        )
                        + " 🌟"
                    ),
                    "Bello saperlo! Lo metto nel tuo profilo 📝",
                    "Ecco fatto, un passo in più per conoscerci! 💛",
                ]
            )
            self._json(
                {"reaction": reaction, "state": self._state(sess), "next": self._draw_train(prof)}
            )
        elif path == "/api/answer":
            text = (data.get("text") or "").strip()
            if not text:
                self._json({"error": "risposta vuota"}, 400)
                return
            pend = prof.pending_question()
            reaction = "Interessante! Me lo segno 📝"
            if pend:
                topics = prof.record_answer(pend["q"], pend["text"], text)
                prof.clear_pending()
                prof.reward(pend.get("key", "nina"), "affectionate", 0.02)
                if topics:
                    reaction = random.choice(
                        [
                            f"Ah, ti piace {topics[0].replace(chr(95), chr(32))}! Lo terrò a mente 🌟",
                            f"{topics[0].replace(chr(95), chr(32)).capitalize()}… mi hai fatto venire curiosità! 📝",
                            "Segnato! Da oggi sappiamo qualcosa in più su di te 😊",
                        ]
                    )
            prof.interact("chat")
            self._json({"reaction": reaction, "state": self._state(sess)})
        elif path == "/api/rename":
            pet = data.get("pet", "nina")
            name = data.get("name", "")
            new = prof.rename_pet(pet, name, BASE_NAME.get(pet, "Pet"))
            self._json(
                {
                    "name": new,
                    "state": self._state(sess),
                    "reaction": f"Da oggi mi chiamo {new}! 🥰",
                }
            )
        elif path == "/api/action":
            kind = data.get("kind", "pet")
            pet = data.get("pet", "nina")
            line, purr = self._action(prof, pet, kind)
            self._json({"line": line, "purr": purr, "state": self._state(sess)})
        elif path == "/api/ask":
            text = (data.get("text") or "").strip()[:300]
            reply, source = self._ask(prof, pet := data.get("pet", "nina"), text)
            self._json({"reply": reply, "source": source})
        elif path == "/api/reset":
            sid = uuid.uuid4().hex[:10]
            prof = Profile(path=os.path.join(DEMO_DIR, f"{sid}.json"))
            prof.schedule_first_demo_question(12.0)
            SESSIONS[sid] = {"profile": prof, "sid": sid}
            self._set_sid = sid
            self._json(
                {
                    "state": self._state(SESSIONS[sid]),
                    "reaction": "Nuova installazione: profilo nuovo di zecca! 🆕",
                }
            )
        else:
            self.send_error(404)

    # ───────────────────────────────────────────────────── logica

    def _action(self, prof, pet, kind):
        name = prof.pet_name(pet, BASE_NAME.get(pet, "Pet"))
        if kind == "pet":
            prof.reward(pet, "affectionate", 0.03)
            prof.interact("petting")
            if KIND.get(pet) == "cat":
                return f"{name}: prrr… 😽 {tips.random_petting()}", True
            if KIND.get(pet) == "dog":
                return f"{name}: *scodinzola* 🐶 {tips.random_petting()}", False
            return f"{name}: ✨ {tips.random_companion()}", False
        if kind == "play":
            prof.reward(pet, "playful", 0.03)
            prof.interact("play")
            return f"{name}: {tips.random_ball()}", False
        if kind == "dance":
            prof.reward(pet, "festive", 0.03)
            prof.interact("dance")
            return (
                f"{name}: {random.choice(['🎵 Tarantella!', '🎶 Muoviamo il bacino!', tips.random_joke()])}",
                False,
            )
        if kind == "sleep":
            return f"{name}: {tips.random_sleep()}", False
        return f"{name}: {tips.random_wake()}", False

    def _ask(self, prof, pet, text):
        """duck.ai con il solo testo scritto → fallback locale. Mai crasha."""
        name = prof.pet_name(pet, BASE_NAME.get(pet, "Pet"))
        # Solo il nome del personaggio va online: interessi e risposte
        # dell'utente non lasciano questo computer.
        extra = prof.chat_persona(pet)
        try:
            from concurrent.futures import ThreadPoolExecutor
            from concurrent.futures import TimeoutError as _T

            from penny.engine import ChatEngine

            eng = getattr(self, "_eng", None)
            if eng is None:
                eng = ChatEngine()
                self._eng = eng
            voice = f"Sei {name}, un personaggio dolce e vivace di Penny & Friends. Rispondi in italiano, breve e caloroso."
            eng.set_persona(voice, name, EMOJI.get(pet, "✨"))
            eng.set_profile_extra(extra)
            ex = ThreadPoolExecutor(max_workers=1)
            try:
                fut = ex.submit(eng.ask, text)
                try:
                    reply = fut.result(timeout=12)  # la demo non deve far attendere
                except _T:
                    # Il context manager aspetterebbe comunque il thread:
                    # annulliamo la richiesta e rispondiamo subito in locale.
                    eng.cancel()
                    return f"{name}: {tips.random_fallback()}", "locale (duck.ai lento)"
                return reply, ("duck.ai" if eng.last_was_ai else "locale")
            finally:
                ex.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass
        return f"{name}: {tips.random_fallback()}", "locale"

    def _state(self, sess):
        prof = sess["profile"]
        snap = prof.snapshot()
        pend = prof.pending_question()
        due = max(0, round(prof.data["next_question_at"] - time.time()))
        return {
            "install_id": prof.install_id,
            "created": snap["created"],
            "interests": snap["interests"],
            "answers_count": snap["answers_count"],
            "questions_asked": snap["questions_asked"],
            "suggestions_count": snap["suggestions_count"],
            "interactions": snap["interactions"],
            "pets": {k: pet_state(sess, k) for k in ("nina", "buddy", "penny")},
            "pending": pend,
            "question_due_in": due,
            "persona_preview": prof.persona_extra("nina")[:400],
        }


PAGE = r"""<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Penny &amp; Friends — Demo personalità adattiva</title>
<style>
  :root { --bg:#141826; --card:#1d2338; --ink:#eef1fb; --dim:#9aa3c0;
          --acc:#7cc7ff; --ok:#7dde9c; --warm:#ffb26b; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:system-ui, -apple-system, "Segoe UI", sans-serif;
         background:linear-gradient(160deg,#171d31,#10141f); color:var(--ink); }
  header { padding:18px 22px 6px; display:flex; flex-wrap:wrap; gap:12px; align-items:center; }
  h1 { font-size:20px; margin:0; }
  .badge { background:#232c4a; border:1px solid #33406e; border-radius:999px;
           padding:6px 12px; font-size:12px; color:var(--acc); }
  .btn { border:0; border-radius:12px; padding:10px 14px; font-size:14px; font-weight:600;
         background:#2a3556; color:var(--ink); cursor:pointer; }
  .btn:hover { background:#33406e; }
  .btn.primary { background:#3b6fe0; }
  .btn.ghost { background:transparent; border:1px solid #33406e; }
  main { display:grid; grid-template-columns:1.15fr 1fr; gap:16px; padding:12px 22px 40px; }
  @media (max-width:900px){ main { grid-template-columns:1fr; } }
  .card { background:var(--card); border:1px solid #262f4f; border-radius:18px; padding:16px; }
  .stage { text-align:center; min-height:340px; position:relative; overflow:hidden; }
  .stage img.pet { height:220px; image-rendering:auto; transition:transform .25s; }
  .stage img.pet.happy { transform:rotate(-2deg) scale(1.03); }
  .bubble { display:inline-block; background:#f4f7ff; color:#20263c; border-radius:16px;
            padding:10px 14px; max-width:85%; font-size:14px; margin:8px auto; }
  .purr { color:#57c98a; font-weight:700; letter-spacing:2px; opacity:0;
          transition:opacity .4s; }
  .purr.on { opacity:1; animation:purr 1.2s ease-in-out infinite; }
  @keyframes purr { 0%,100%{ transform:scale(1) } 50%{ transform:scale(1.06) } }
  .tabs { display:flex; gap:8px; justify-content:center; margin:6px 0 10px; flex-wrap:wrap; }
  .tab { padding:8px 12px; border-radius:999px; background:#242e50; cursor:pointer; font-size:13px; }
  .tab.active { background:#3b6fe0; }
  .actions { display:flex; gap:8px; justify-content:center; flex-wrap:wrap; margin-top:10px; }
  .bar { height:10px; background:#242e50; border-radius:999px; overflow:hidden; margin:4px 0 12px; }
  .bar i { display:block; height:100%; border-radius:999px; transition:width .5s; }
  .chips { display:flex; flex-wrap:wrap; gap:6px; margin:8px 0; }
  .chip { background:#243055; border:1px solid #33406e; border-radius:999px;
          padding:4px 10px; font-size:12px; }
  .muted { color:var(--dim); font-size:12px; }
  .qcard { border-left:4px solid var(--acc); }
  input[type=text] { width:100%; padding:11px 12px; border-radius:12px; border:1px solid #33406e;
          background:#141a2e; color:var(--ink); font-size:14px; margin:8px 0; }
  .feed div { background:#20294a; border-radius:12px; padding:10px 12px; margin:8px 0; font-size:13px; }
  .row { display:flex; gap:8px; }
  .row > * { flex:1; }
  .stat { display:flex; justify-content:space-between; font-size:13px; padding:3px 0; }
  .stat b { color:var(--ok); }
</style>
</head>
<body>
<header>
  <h1>🐾 Penny &amp; Friends — Demo personalità adattiva</h1>
  <a class="btn primary" href="/motion" style="text-decoration:none">▶ Vedi come SI MUOVE (prodotto installato)</a>
  <span class="badge" id="installBadge">profilo installazione: …</span>
  <button class="btn ghost" onclick="resetInstall()">🆕 Nuova installazione</button>
  <span class="muted">Ogni installazione ha il suo database, unico e cresciuto nel tempo.</span>
</header>

<main>
  <section>
    <div class="card stage">
      <div class="tabs" id="tabs">
        <div class="tab active" data-pet="nina">🐱 Nina</div>
        <div class="tab" data-pet="buddy">🐶 Buddy</div>
        <div class="tab" data-pet="penny">🖊️ Penny</div>
      </div>
      <img class="pet" id="petImg" src="/sprite/nina_idle.png" alt="pet">
      <div class="purr" id="purr">p r r r …</div>
      <div class="bubble" id="bubble">Ciao! Sono pronta a conoscerti meglio 🌟</div>
      <div class="actions">
        <button class="btn primary" onclick="act('pet')">🐾 Accarezza</button>
        <button class="btn" onclick="act('play')">🎾 Gioca</button>
        <button class="btn" onclick="act('dance')">🎵 Balla</button>
        <button class="btn" onclick="act('sleep')">💤 Dormi</button>
      </div>
      <div class="muted" id="speciesNote">Le fusa? Solo per il gatto! 😽</div>
    </div>

    <div class="card qcard" style="margin-top:16px">
      <b>🎓 Menù Addestramento</b>
      <div class="muted">Una domanda alla volta — <b>clicca la risposta</b>. La prossima
        arriva subito dopo: niente attese, niente countdown.</div>
      <div id="qBox">
        <div class="bubble" id="qText" style="display:block">Carico la prima domanda…</div>
        <div id="trainOpts"></div>
        <input type="text" id="qAnswer" placeholder="…oppure scrivi la tua risposta">
        <button class="btn primary" onclick="sendAnswer()">Rispondi</button>
        <button class="btn" onclick="loadTrain()">↻ Altra domanda</button>
      </div>
    </div>

    <div class="card" style="margin-top:16px">
      <b>🤖 Chiedi al pet (duck.ai con il profilo nel prompt)</b>
      <input type="text" id="askText" placeholder="Es: cosa mi consigli di fare oggi?">
      <button class="btn primary" onclick="askAI()">Chiedi</button>
      <div class="bubble" id="askReply" style="display:none"></div>
      <div class="muted" id="askSource"></div>
    </div>
  </section>

  <section>
    <div class="card">
      <b>📊 Profilo dell'installazione</b>
      <div class="stat"><span>Installazione</span><b id="instId">…</b></div>
      <div class="stat"><span>Domande a cui hai risposto</span><b id="cAnswers">0</b></div>
      <div class="stat"><span>Suggerimenti dati</span><b id="cSugg">0</b></div>
      <div class="stat"><span>Accarezzamenti</span><b id="cPet">0</b></div>
      <div class="stat"><span>Partite a palla</span><b id="cPlay">0</b></div>
      <div class="stat"><span>Ballerino/a</span><b id="cDance">0</b></div>

      <div style="margin-top:14px"><b>🎭 Personalità del pet (si rafforza!)</b></div>
      <div class="muted">Giocherellone</div>
      <div class="bar"><i id="barPlayful" style="width:50%;background:#7cc7ff"></i></div>
      <div class="muted">Affettuoso</div>
      <div class="bar"><i id="barAff" style="width:50%;background:#ff8fab"></i></div>
      <div class="muted">Festoso</div>
      <div class="bar"><i id="barFest" style="width:50%;background:#ffb26b"></i></div>

      <div style="margin-top:14px"><b>🔎 Interessi scoperti (uno alla volta)</b></div>
      <div class="chips" id="interests"><span class="muted">ancora nessuno: rispondi alle domande!</span></div>
    </div>

    <div class="card" style="margin-top:16px">
      <b>✏️ Cambia il nome del pet</b>
      <div class="row">
        <input type="text" id="newName" placeholder="Nuovo nome…">
        <button class="btn primary" onclick="renamePet()" style="flex:0 0 auto">Rinomina</button>
      </div>
      <div class="muted">Aggiorna subito profilo, UI e memoria. Ogni pet ha il suo nome.</div>
    </div>

    <div class="card feed" style="margin-top:16px">
      <b>💡 Suggerimenti personalizzati (mai ripetuti)</b>
      <div id="suggFeed"></div>
      <button class="btn" onclick="getSuggestion()">💡 Altro suggerimento</button>
      <div class="muted">Generati dai tuoi interessi + cronologia: niente due volte uguali.</div>
    </div>

    <div class="card" style="margin-top:16px">
      <b>📜 Cosa succede nel profilo</b>
      <div class="muted" id="personaPreview">…</div>
    </div>
  </section>
</main>

<script>
let pet = "nina";
let state = null;

function img(stateName) {
  return `/sprite/${pet}_${stateName}.png`;
}
function setBubble(t) {
  document.getElementById("bubble").textContent = t;
}
function fmt(n){ return (n ?? 0); }

function _sid() {
  try {
    let s = localStorage.getItem("penny_sid");
    if (!s) { s = Math.random().toString(36).slice(2, 12);
              localStorage.setItem("penny_sid", s); }
    return s;
  } catch (e) {
    window._sidv = window._sidv || Math.random().toString(36).slice(2, 12);
    return window._sidv;
  }
}
async function api(path, body) {
  const sep = path.includes("?") ? "&" : "?";
  const opt = body ? {method:"POST", headers:{"Content-Type":"application/json"},
                      body:JSON.stringify(body)} : {};
  const r = await fetch(path + sep + "sid=" + _sid(), opt);
  return r.json();
}

function render(s) {
  state = s;
  document.getElementById("installBadge").textContent =
    `profilo installazione: #${s.install_id}`;
  document.getElementById("instId").textContent = `#${s.install_id}`;
  document.getElementById("cAnswers").textContent = fmt(s.answers_count);
  document.getElementById("cSugg").textContent = fmt(s.suggestions_count);
  document.getElementById("cPet").textContent = fmt(s.interactions.petting);
  document.getElementById("cPlay").textContent = fmt(s.interactions.play);
  document.getElementById("cDance").textContent = fmt(s.interactions.dance);
  const petInfo = s.pets[pet] || {playful:.5, affectionate:.5, festive:.5};
  document.getElementById("barPlayful").style.width = (petInfo.playful*100)+"%";
  document.getElementById("barAff").style.width = (petInfo.affectionate*100)+"%";
  document.getElementById("barFest").style.width = (petInfo.festive*100)+"%";
  const ints = Object.keys(s.interests);
  document.getElementById("interests").innerHTML = ints.length
    ? ints.slice(0,10).map(t=>`<span class="chip">🔎 ${t.replaceAll("_"," ")}</span>`).join("")
    : '<span class="muted">ancora nessuno: rispondi alle domande!</span>';
  document.getElementById("personaPreview").textContent = s.persona_preview || "…";
}

async function refresh() {
  render(await api("/api/state"));
}

function drawTrain(d) {
  window._train = d;
  document.getElementById("qText").textContent = d.question;
  const box = document.getElementById("trainOpts");
  box.innerHTML = "";
  (d.options || []).forEach(o => {
    const b = document.createElement("button");
    b.className = "btn";
    b.style.cssText = "margin:6px 6px 0 0";
    b.textContent = o.label;
    b.onclick = () => answerTrain(o.label, o.topics);
    box.appendChild(b);
  });
}

async function loadTrain() {
  drawTrain(await api("/api/train"));
  document.getElementById("petImg").src = img("thinking");
  setTimeout(()=> document.getElementById("petImg").src = img("idle"), 1600);
}

async function answerTrain(text, topics) {
  const d = await api("/api/train",
    {qid: (window._train || {}).qid, text, topics: topics || []});
  setBubble(d.reaction);
  document.getElementById("petImg").src = img("happy");
  setTimeout(()=> document.getElementById("petImg").src = img("idle"), 2000);
  render(d.state);
  if (d.next) drawTrain(d.next);
}

async function sendAnswer() {
  const el = document.getElementById("qAnswer");
  const text = el.value.trim();
  if (!text) return;
  el.value = "";
  await answerTrain(text, []);
}

async function act(kind) {
  const d = await api("/api/action", {kind, pet});
  setBubble(d.line);
  document.getElementById("petImg").src = img(kind === "sleep" ? "sleep" : "happy");
  setTimeout(()=> document.getElementById("petImg").src = img("idle"), 2200);
  showPurr(d.purr);
  document.getElementById("speciesNote").textContent = d.purr
    ? "Le fusa… solo il gatto sa farle! 😽"
    : (pet === "buddy" ? "Buddy non fa le fusa: scodinzola! 🐶"
                       : "Penny non fa le fusa: brillucica! ✨");
  render(d.state);
}

async function renamePet() {
  const el = document.getElementById("newName");
  const name = el.value.trim();
  if (!name) return;
  el.value = "";
  const d = await api("/api/rename", {pet, name});
  setBubble(d.reaction);
  render(d.state);
}

async function getSuggestion() {
  const d = await api("/api/suggestion");
  const feed = document.getElementById("suggFeed");
  const div = document.createElement("div");
  div.textContent = "💡 " + d.suggestion;
  feed.prepend(div);
  refresh();
}

async function askAI() {
  const el = document.getElementById("askText");
  const text = el.value.trim();
  if (!text) return;
  el.value = "";
  const box = document.getElementById("askReply");
  box.style.display = "block";
  box.textContent = "…pensiero …";
  const d = await api("/api/ask", {text, pet});
  box.textContent = d.reply;
  document.getElementById("askSource").textContent =
    d.source === "duck.ai" ? "fonte: duck.ai 🌐" : "fonte: personalità locale (offline) 📴";
}

function showPurr(on) {
  document.getElementById("purr").classList.toggle("on", !!on);
}

document.getElementById("tabs").addEventListener("click", e => {
  const t = e.target.closest(".tab");
  if (!t) return;
  document.querySelectorAll(".tab").forEach(x=>x.classList.remove("active"));
  t.classList.add("active");
  pet = t.dataset.pet;
  document.getElementById("petImg").src = img("idle");
  showPurr(false);
  setBubble(pet === "nina" ? "Miao! Accarezzami e sentirai le fusa 😽"
           : pet === "buddy" ? "Bau! Io scodinzolo, ma le fusa non le so fare 🐶"
           : "Ciao! Io brillucico invece di fare le fusa ✨");
  refresh();
});

document.getElementById("qAnswer").addEventListener("keydown", e => {
  if (e.key === "Enter") sendAnswer();
});
document.getElementById("askText").addEventListener("keydown", e => {
  if (e.key === "Enter") askAI();
});

async function resetInstall() {
  const d = await api("/api/reset", {});
  render(d.state);
  setBubble(d.reaction);
  document.getElementById("suggFeed").innerHTML = "";
}

refresh();
loadTrain();
setInterval(refresh, 15000);
</script>
</body>
</html>
"""


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8088
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("0.0.0.0", port), Handler) as httpd:
        print(f"DEMO Penny & Friends pronta su http://localhost:{port}")
        httpd.serve_forever()


if __name__ == "__main__":
    main()
