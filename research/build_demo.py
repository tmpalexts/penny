#!/usr/bin/env python3
"""Costruisce /home/user/penny/demo.html: demo interattiva mobile-ready,
autonoma (immagini in data-URI, nessun riferimento esterno)."""
import base64, io, os
from PIL import Image

SS = "/home/user/penny/screenshots"
OUT = "/home/user/penny/demo.html"

def b64(img, fmt="JPEG", q=76, maxw=880):
    if fmt in ("GIF", "MP4"):
        # media animati: incapsulati così come sono
        with open(img, "rb") as f:
            mime = "image/gif" if fmt == "GIF" else "video/mp4"
            return f"data:{mime};base64," + base64.b64encode(f.read()).decode()
    if isinstance(img, str):
        img = Image.open(img)
    if img.width > maxw:
        img = img.resize((maxw, int(img.height * maxw / img.width)), Image.LANCZOS)
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=q, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()

# ---- ritratti per umore dagli sprite realistici (compositi su scuro) ----
ASSETS = "/home/user/penny/penny/characters/assets"
MOODS = ["idle", "happy", "thinking", "sad"]
portraits = {}
for pet in ("penny", "nina", "buddy"):
    portraits[pet] = {}
    for m in MOODS:
        spr = Image.open(f"{ASSETS}/{pet}_{m}.png").convert("RGBA")
        H = 380
        W = max(60, int(spr.width * H / spr.height))
        bg = Image.new("RGB", (W, H), (30, 37, 60))
        spr = spr.resize((W, H), Image.LANCZOS)
        bg.paste(spr, (0, 0), spr)
        portraits[pet][m] = b64(bg, maxw=460)

def _video_from_demohtml():
    """Fallback: estrae il video MP4 già incorporato nel demo.html esistente."""
    try:
        html = open(OUT, encoding="utf-8").read()
        i = html.find("data:video/mp4;base64,")
        if i < 0:
            return ""
        j = html.find('"', i)
        return html[i:j]
    except Exception:
        return ""


IMG = {
    "HERO": b64(f"{SS}/tutti_insieme.png"),
    "GIF": (b64(f"{SS}/demo_nina_moves.mp4", fmt="MP4") if os.path.exists(f"{SS}/demo_nina_moves.mp4")
            else _video_from_demohtml()),
    "SHAKE": b64(f"{SS}/demo_frame_scossa.png"),
    "SCENE_FELIX": b64(f"{SS}/scena_nina.png"),
    "SCENE_BUDDY": b64(f"{SS}/scena_buddy.png"),
    "APPCHAT": b64(f"{SS}/app_chat_new.png"),
}


def _video_from_demohtml():
    """Fallback: estrae il video MP4 già incorporato nel demo.html esistente."""
    try:
        html = open(OUT, encoding="utf-8").read()
        i = html.find("data:video/mp4;base64,")
        if i < 0:
            return ""
        j = html.find('"', i)
        return html[i:j]
    except Exception:
        return ""

import json
PJ = {}
for pet in portraits:
    PJ[pet] = portraits[pet]
PORT_JSON = json.dumps(PJ)

TEMPLATE = r'''<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Penny &amp; Friends — Demo interattiva</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html { scroll-behavior: smooth; }
  body {
    font-family: system-ui, "Segoe UI", Roboto, sans-serif;
    background: radial-gradient(1100px 650px at 25% -10%, #2c3554 0%, #1a1f30 55%, #12151f 100%);
    background-attachment: fixed;
    color: #e8eaf2; min-height: 100vh; overflow-x: hidden;
    -webkit-font-smoothing: antialiased;
  }
  .wrap { max-width: 680px; margin: 0 auto; padding: 26px 18px 70px; }
  section { margin-top: 44px; }
  h2 { font-size: 21px; margin-bottom: 14px; }
  h2 .num {
    display: inline-flex; width: 28px; height: 28px; border-radius: 50%;
    background: #5b6cff; color: #fff; align-items: center; justify-content: center;
    font-size: 14px; margin-right: 8px;
  }
  /* ---- hero ---- */
  .hero { text-align: center; padding-top: 18px; }
  .badge {
    display: inline-block; background: rgba(91,108,255,.18); color: #a9b4ff;
    border: 1px solid rgba(91,108,255,.4); border-radius: 999px;
    font-size: 12px; padding: 6px 14px; font-weight: 600;
  }
  .hero h1 { font-size: clamp(30px, 8vw, 44px); margin: 14px 0 8px; }
  .hero .sub { color: #a7aec8; font-size: 15px; line-height: 1.55; max-width: 460px; margin: 0 auto; }
  .hero-img {
    width: 100%; border-radius: 18px; margin-top: 20px;
    border: 1px solid #333c5c; box-shadow: 0 18px 50px rgba(0,0,0,.45);
  }
  /* ---- tabs personaggi ---- */
  .pet-tabs { display: flex; gap: 8px; }
  .pet-tab {
    flex: 1; padding: 13px 6px; font-size: 15px; font-weight: 700;
    border-radius: 14px; border: 1px solid #333c5c; background: #1c2338;
    color: #aab2cc; cursor: pointer; transition: all .18s;
  }
  .pet-tab.active { background: #5b6cff; color: #fff; border-color: #5b6cff; transform: translateY(-2px); }
  .pet-card {
    margin-top: 14px; background: rgba(255,255,255,.05); border: 1px solid #2c3552;
    border-radius: 18px; padding: 18px; text-align: center;
  }
  .portrait-wrap { position: relative; display: inline-block; }
  #portrait {
    width: min(230px, 56vw); border-radius: 16px;
    background: linear-gradient(160deg, #242c47, #171c2c);
    animation: bob 3.2s ease-in-out infinite;
  }
  @keyframes bob { 0%,100% { transform: translateY(0) } 50% { transform: translateY(-7px) } }
  .bub {
    position: absolute; left: 50%; top: -16px; transform: translateX(-50%);
    background: #fff; color: #20242e; font-size: 12.5px; font-weight: 600;
    padding: 8px 12px; border-radius: 12px; white-space: nowrap;
    box-shadow: 0 8px 22px rgba(0,0,0,.35); transition: all .25s;
  }
  .bub::after {
    content: ""; position: absolute; left: 50%; bottom: -7px; transform: translateX(-50%);
    border: 8px solid transparent; border-top-color: #fff; border-bottom: 0;
  }
  .bub.pop { animation: pop .32s ease; }
  @keyframes pop { 0% { transform: translateX(-50%) scale(.6); opacity: 0 } 100% { transform: translateX(-50%) scale(1); opacity: 1 } }
  #pet-desc { margin-top: 16px; color: #c3c9dd; font-size: 14.5px; line-height: 1.6; }
  /* ---- umori ---- */
  .mood-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }
  .mood-btn {
    padding: 12px 4px; font-size: 13px; font-weight: 700; border-radius: 12px;
    border: 1px solid #333c5c; background: #1c2338; color: #aab2cc; cursor: pointer;
    transition: all .15s;
  }
  .mood-btn.active { background: #7c5cff; border-color: #7c5cff; color: #fff; }
  .mood-btn:active, .pet-tab:active, .chip:active, .big-btn:active { transform: scale(.95); }
  /* ---- demo gioco ---- */
  .demo-gif, .shot {
    width: 100%; border-radius: 16px; border: 1px solid #333c5c; display: block;
    box-shadow: 0 14px 40px rgba(0,0,0,.4);
  }
  .play-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 14px; }
  .play-item {
    background: rgba(255,255,255,.05); border: 1px solid #2c3552;
    border-radius: 14px; padding: 13px; font-size: 13.5px; line-height: 1.5; color: #c9cfe3;
  }
  .play-item b { color: #fff; }
  figure { margin-top: 16px; text-align: center; }
  figcaption { color: #9aa2bd; font-size: 13px; margin-top: 8px; }
  /* ---- chat ---- */
  .chatbox {
    background: rgba(255,255,255,.05); border: 1px solid #2c3552;
    border-radius: 18px; padding: 16px;
  }
  .msgs { display: flex; flex-direction: column; gap: 10px; min-height: 130px; }
  .msg {
    max-width: 82%; padding: 11px 14px; border-radius: 16px; font-size: 14px;
    line-height: 1.5; animation: msgin .28s ease;
  }
  @keyframes msgin { from { opacity: 0; transform: translateY(8px) } to { opacity: 1; transform: none } }
  .msg.me { align-self: flex-end; background: #5b6cff; color: #fff; border-bottom-right-radius: 5px; }
  .msg.ai { align-self: flex-start; background: #fff; color: #20242e; border-bottom-left-radius: 5px; }
  .typing { display: inline-flex; gap: 4px; padding: 13px 16px; }
  .typing i {
    width: 7px; height: 7px; border-radius: 50%; background: #8b93ad;
    animation: blinkdot 1s infinite;
  }
  .typing i:nth-child(2) { animation-delay: .18s } .typing i:nth-child(3) { animation-delay: .36s }
  @keyframes blinkdot { 0%,100% { opacity: .25; transform: translateY(0) } 50% { opacity: 1; transform: translateY(-3px) } }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
  .chip {
    padding: 10px 14px; font-size: 13px; font-weight: 600; border-radius: 999px;
    border: 1px solid #3d4870; background: #222b45; color: #cdd4ea; cursor: pointer;
  }
  .chip:disabled { opacity: .38; }
  /* ---- tip ---- */
  .big-btn {
    width: 100%; padding: 15px; font-size: 15px; font-weight: 800; border: 0;
    border-radius: 14px; background: linear-gradient(135deg, #5b6cff, #7c5cff);
    color: #fff; cursor: pointer; box-shadow: 0 10px 28px rgba(91,108,255,.35);
  }
  .tip-bub {
    margin-top: 12px; background: #fff; color: #20242e; border-radius: 14px;
    padding: 14px 16px; font-size: 14.5px; line-height: 1.55; font-weight: 600;
    display: none;
  }
  .tip-bub.show { display: block; animation: pop .3s ease; }
  /* ---- features ---- */
  .feat-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .feat {
    background: rgba(255,255,255,.05); border: 1px solid #2c3552;
    border-radius: 14px; padding: 15px; font-size: 13.5px; line-height: 1.5; color: #c9cfe3;
  }
  .feat .ic { font-size: 22px; display: block; margin-bottom: 7px; }
  .feat b { color: #fff; }
  /* ---- install ---- */
  .code {
    background: #0d1119; border: 1px solid #2c3552; border-radius: 14px;
    padding: 16px; font-family: ui-monospace, monospace; font-size: 12.5px;
    line-height: 1.9; color: #8fe6a8; overflow-x: auto; white-space: pre;
  }
  .code .c { color: #6b7494; }
  footer { margin-top: 50px; text-align: center; color: #6b7494; font-size: 12.5px; line-height: 1.8; }
  .shots { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 14px; }
</style>
</head>
<body>
<div class="wrap">

  <div class="hero">
    <div class="badge">📎🐱🐶 DEMO INTERATTIVA — TOCCA E GIOCA</div>
    <h1>Penny &amp; Friends</h1>
    <p class="sub">Tre amici che vivono sul tuo schermo: Penny la pennina, Nina il gattino e Buddy il cucciolo.
    Camminano, giocano, dormono… e chiacchierano con te. <b>Funziona anche sul tuo cellulare</b>.</p>
    <img class="hero-img" src="@@HERO@@" alt="Penny, Nina e Buddy insieme">
  </div>

  <section>
    <h2><span class="num">1</span>Scegli il tuo amico</h2>
    <div class="pet-tabs">
      <button class="pet-tab active" data-pet="penny">🖊️ Penny</button>
      <button class="pet-tab" data-pet="nina">🐱 Nina</button>
      <button class="pet-tab" data-pet="buddy">🐶 Buddy</button>
    </div>
    <div class="pet-card">
      <div class="portrait-wrap">
        <div class="bub" id="hello-bubble">Ciao! Sono Penny 🖊️</div>
        <img id="portrait" alt="il personaggio scelto">
      </div>
      <p id="pet-desc"></p>
    </div>
  </section>

  <section>
    <h2><span class="num">2</span>Prova gli umori</h2>
    <div class="mood-row">
      <button class="mood-btn active" data-mood="idle">😴 Riposo</button>
      <button class="mood-btn" data-mood="happy">😄 Felice</button>
      <button class="mood-btn" data-mood="thinking">🤔 Pensieroso</button>
      <button class="mood-btn" data-mood="sad">😢 Triste</button>
    </div>
  </section>

  <section>
    <h2><span class="num">3</span>Vivono da soli, come un Tamagotchi</h2>
    <video class="demo-gif" src="@@GIF@@" autoplay loop muted playsinline></video>
    <div class="play-grid">
      <div class="play-item">🖐️ <b>Prendili per la collottola</b> — penzolano piano piano</div>
      <div class="play-item">🚶 <b>Camminano</b> da soli, saltano e fanno gesti</div>
      <div class="play-item">💤 <b>Dormono</b> e si svegliano con un tocco</div>
      <div class="play-item">🌀 <b>Scuotili</b> — occhi a spirale e frasi buffe</div>
    </div>
    <figure>
      <img class="shot" src="@@SHAKE@@" alt="Nina stordita con occhi a spirale">
      <figcaption>🌀 Scuotendoli: "Oh no, dove è finito l'alto?"</figcaption>
    </figure>
    <div class="shots">
      <img class="shot" src="@@SCENE_FELIX@@" alt="Nina sul desktop">
      <img class="shot" src="@@SCENE_BUDDY@@" alt="Buddy sul desktop">
    </div>
  </section>

  <section>
    <h2><span class="num">4</span>Chatta con loro</h2>
    <div class="chatbox">
      <div class="msgs" id="msgs"></div>
      <div class="chips" id="chips"></div>
    </div>
  </section>

  <section>
    <h2><span class="num">5</span>Un suggerimento vero (mai ripetitivo)</h2>
    <button class="big-btn" id="tip-btn">💡 Dammi un suggerimento!</button>
    <div class="tip-bub" id="tip-out"></div>
    <figure>
      <img class="shot" src="@@APPCHAT@@" alt="la chat dell'applicazione">
      <figcaption>La vera chat di Penny &amp; Friends — con duck.ai, gratis</figcaption>
    </figure>
  </section>

  <section>
    <h2><span class="num">6</span>Che cosa fanno sul tuo PC</h2>
    <div class="feat-grid">
      <div class="feat"><span class="ic">🖥️</span><b>Vivono sullo schermo</b><br>sempre in primo piano, tra le tue finestre</div>
      <div class="feat"><span class="ic">🧲</span><b>Ricordano la posizione</b><br>li sposti e restano dove li lasci</div>
      <div class="feat"><span class="ic">🤖</span><b>Chiacchierano con te</b><br>risposte intelligenti gratis, senza account</div>
      <div class="feat"><span class="ic">📴</span><b>Funzionano anche offline</b><br>battute e suggerimenti senza internet</div>
      <div class="feat"><span class="ic">🔍</span><b>Curiosità autonome</b><br>nei tempi morti cercano idee su duck.ai, senza inviare i tuoi dati</div>
      <div class="feat"><span class="ic">🔒</span><b>Privacy al primo posto</b><br>solo richieste generiche da un elenco fisso: zero spionaggio</div>
      <div class="feat"><span class="ic">✨</span><b>Stile Tamagotchi</b><br>routine giorno/notte, bisogni, coccole e pisolini</div>
      <div class="feat"><span class="ic">👆</span><b>Menù rapido</b><br>tieni premuto sul personaggio: coccole, battute e domande vere</div>
      <div class="feat"><span class="ic">🐾</span><b>Movimenti naturali</b><br>camminata a 4 zampe in profilo, salti su due zampe, mai ripetitivi</div>
      <div class="feat"><span class="ic">📏</span><b>Sempre sul pavimento</b><br>vivono sulla barra delle finestre: stessa dimensione, stesso posto</div>
    </div>
  </section>

  <section>
    <h2><span class="num">7</span>Installazione sul tuo computer</h2>
    <div class="code"><span class="c"># dipendenze base</span>
sudo apt install python3 python3-venv

<span class="c"># scarica e installa</span>
cd penny &amp;&amp; ./install.sh

<span class="c"># avvia i tuoi nuovi amici</span>
penny --character nina</div>
  </section>

  <footer>
    Penny &amp; Friends — fatti con 🖊️🐱🐶 per tutti.<br>
    Progetto amatoriale open source, senza scopo di lucro, non affiliato a Microsoft,
    a DuckDuckGo o ad altri. Penny, Nina e Buddy sono personaggi originali di questo progetto.
  </footer>
</div>

<script>
var PORTRAITS = @@PORT_JSON@@;

var PETS = {
  penny: {
    hello: "Ciao! Sono Penny 🖊️",
    desc: "Una pennina slanciata ed elegante, creativa e curiosa: ama disegnare, inventare storie e sognare a occhi aperti. Perfetta per tutti.",
    mood: {
      idle: "Che bella giornata per disegnare!",
      happy: "Evviva! Disegniamo qualcosa! ✏️",
      thinking: "Mmmh, che storia inventiamo oggi…",
      sad: "La mia punta è un po' arrugginita…"
    },
    chat: [
      ["Come ti chiami?", "Sono Penny! La tua pennina di casa 🖊️"],
      ["Cosa sai fare?", "Chiacchieriamo, inventiamo storie, raccontiamo battute e ti disegno un cuore!"],
      ["Raccontami una battuta", "Cosa dice una penna smarrita? Mi sento senza punti!"],
      ["Mi aiuti con una storia?", "Certo! C'era una volta una pennina che adorava le avventure: la tua! Continuiamo?"]
    ]
  },
  nina: {
    hello: "Miao! Sono Nina 🐱",
    desc: "Il gattino nero e bianco dolce e curioso, un po' goloso e molto coccolone. Ogni tanto miagola, spesso si addormenta sulla tastiera.",
    mood: {
      idle: "Miao.",
      happy: "Ronrrr! Che giornata! ☀️",
      thinking: "Quel puntatore laser… dove è finito?",
      sad: "Mi hanno tolto la cuccetta…"
    },
    chat: [
      ["Miao?", "Miao! Traduco: voglio coccole e un pisolino. 🐱"],
      ["Cosa fai tutto il giorno?", "Gioco, dormo, miagolo… e ti tengo compagnia, ovviamente!"],
      ["Raccontami una battuta", "Cosa fa un gatto sul computer? Sorveglia il mouse!"],
      ["Ti piacciono le coccole?", "AMO le coccole! Soprattutto dietro le orecchie, grazie."]
    ]
  },
  buddy: {
    hello: "BAU! Sono Buddy 🐶",
    desc: "Il cucciolo di Golden Retriever giocherellone e leale, sempre di buon umore. Scodinzola di continuo e fa il tifo per te, sempre.",
    mood: {
      idle: "Bau! Qualcosa da fare?",
      happy: "BAAU! Amo tutto! 🎾",
      thinking: "Quel profumo… è merenda?",
      sad: "Mi manchi quando esci…"
    },
    chat: [
      ["Bau?", "Bau bau! Significa: ti voglio bene e voglio giocare! 🐶"],
      ["Cosa fai tutto il giorno?", "Gioco, scodinzolo, annuso tutto… e dormo tantissimo!"],
      ["Raccontami una battuta", "Come si chiama un cane mago? Labrador-cadabra!"],
      ["Facciamo una passeggiata?", "SÌ! SÌ! SÌ! Aspetta che prendo… no, non ho guinzaglio. ANDIAMO!"]
    ]
  }
};

var TIPS = [
  "Una passeggiata di dieci minuti rinfresca le idee.",
  "Bevi un bicchiere d'acqua: fa bene al corpo e al buonumore.",
  "Scrivi una cosa bella di oggi su un foglio.",
  "Chiama un amico che non senti da tempo.",
  "Metti in ordine la scrivania: la mente ringrazia.",
  "Ascolta la tua canzone preferita, ad alto volume (quasi).",
  "Sorridi a uno sconosciuto: funziona quasi sempre.",
  "Fai una pausa dagli schermi e guarda fuori dalla finestra.",
  "Ricorda: anche i giorni nuvolosi alla fine passano.",
  "Leggi dieci pagine di un libro prima di dormire.",
  "Abbraccia qualcuno. Anche te stesso va benissimo.",
  "Organizza una piccola avventura per il weekend.",
  "Tieni una pianta sulla scrivania: è una compagna silenziosa.",
  "Oggi concediti una piccola gioia, senza sensi di colpa.",
  "Scrivi un messaggio di incoraggiamento a qualcuno oggi."
];

var state = { pet: "penny", mood: "idle" };
var tipBag = [], tipRecent = [];

function popBubble(text) {
  var b = document.getElementById("hello-bubble");
  b.textContent = text;
  b.classList.remove("pop"); void b.offsetWidth; b.classList.add("pop");
}

function renderPet() {
  document.getElementById("portrait").src = PORTRAITS[state.pet][state.mood];
  document.getElementById("pet-desc").textContent = PETS[state.pet].desc;
  popBubble(PETS[state.pet].mood[state.mood]);
  renderChips();
}

function renderChips() {
  var box = document.getElementById("chips");
  box.innerHTML = "";
  PETS[state.pet].chat.forEach(function (qa, i) {
    var b = document.createElement("button");
    b.className = "chip";
    b.textContent = qa[0];
    b.onclick = function () { ask(qa, b); };
    box.appendChild(b);
  });
}

function addMsg(text, mine, typing) {
  var box = document.getElementById("msgs");
  var d = document.createElement("div");
  d.className = "msg " + (mine ? "me" : "ai");
  if (typing) { d.innerHTML = '<span class="typing"><i></i><i></i><i></i></span>'; }
  else { d.textContent = text; }
  box.appendChild(d);
  d.scrollIntoView({ behavior: "smooth", block: "nearest" });
  return d;
}

function ask(qa, btn) {
  btn.disabled = true;
  addMsg(qa[0], true, false);
  var t = addMsg("", false, true);
  setTimeout(function () {
    t.remove();
    addMsg(qa[1], false, false);
  }, 850);
}

function nextTip() {
  if (!tipBag.length) {
    tipBag = TIPS.filter(function (t) { return tipRecent.indexOf(t) < 0; });
    if (!tipBag.length) { tipBag = TIPS.slice(); tipRecent = []; }
    for (var i = tipBag.length - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1));
      var tmp = tipBag[i]; tipBag[i] = tipBag[j]; tipBag[j] = tmp;
    }
  }
  var tip = tipBag.pop();
  tipRecent.push(tip);
  if (tipRecent.length > 6) tipRecent.shift();
  var out = document.getElementById("tip-out");
  out.textContent = tip;
  out.classList.remove("show"); void out.offsetWidth; out.classList.add("show");
}

document.querySelectorAll(".pet-tab").forEach(function (b) {
  b.onclick = function () {
    document.querySelectorAll(".pet-tab").forEach(function (x) { x.classList.remove("active"); });
    b.classList.add("active");
    state.pet = b.dataset.pet;
    document.getElementById("msgs").innerHTML = "";
    renderPet();
    popBubble(PETS[state.pet].hello);
  };
});
document.querySelectorAll(".mood-btn").forEach(function (b) {
  b.onclick = function () {
    document.querySelectorAll(".mood-btn").forEach(function (x) { x.classList.remove("active"); });
    b.classList.add("active");
    state.mood = b.dataset.mood;
    renderPet();
  };
});
document.getElementById("tip-btn").onclick = nextTip;

renderPet();
popBubble(PETS.penny.hello);
</script>
</body>
</html>
'''

html = TEMPLATE
for k, v in IMG.items():
    html = html.replace(f"@@{k}@@", v)
html = html.replace("@@PORT_JSON@@", PORT_JSON)
with open(OUT, "w", encoding="utf-8") as f:
    f.write(html)
print(f"demo.html scritto: {os.path.getsize(OUT)/1024:.0f} KB ✅")
