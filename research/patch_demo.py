#!/usr/bin/env python3
"""patch_demo.py — aggiorna build_demo.py al nuovo mondo Penny & Friends."""
import re

p = '/home/user/research/build_demo.py'
s = open(p, encoding='utf-8').read()

s = s.replace('/home/user/clippi', '/home/user/penny')
s = s.replace('for pet in ("clippi", "felix", "buddy")', 'for pet in ("penny", "felix", "buddy")')

s = s.replace('<title>Clippi &amp; Friends — Demo interattiva</title>',
              '<title>Penny &amp; Friends — Demo interattiva</title>')
s = s.replace('<h1>Clippi &amp; Friends</h1>', '<h1>Penny &amp; Friends</h1>')
s = s.replace('Tre compagni desktop animati per Linux: una graffetta, un gattino e un cucciolo.\n    Questa è la loro demo — <b>funziona anche sul tuo cellulare</b>.',
              'Tre amici che vivono sul tuo schermo: Penny la pennina, Felix il gattino e Buddy il cucciolo.\n    Camminano, giocano, dormono… e chiacchierano con te. <b>Funziona anche sul tuo cellulare</b>.')
s = s.replace('<button class="pet-tab active" data-pet="clippi">📎 Clippi</button>',
              '<button class="pet-tab active" data-pet="penny">🖊️ Penny</button>')
s = s.replace('<div class="bub" id="hello-bubble">Ciao! Sono Clippi 📎</div>',
              '<div class="bub" id="hello-bubble">Ciao! Sono Penny 🖊️</div>')
s = s.replace('<h2><span class="num">3</span>Gioca con loro sul desktop</h2>',
              '<h2><span class="num">3</span>Vivono da soli, come un Tamagotchi</h2>')
s = s.replace('<div class="play-item">🖱️ <b>Trascina</b> — dondolano come un pendolo</div>',
              '<div class="play-item">🖐️ <b>Prendili per la collottola</b> — penzolano piano piano</div>')
s = s.replace('<div class="play-item">🌀 <b>Scuoti</b> — occhi a spirale e frasi buffe</div>',
              '<div class="play-item">🚶 <b>Camminano</b> da soli, saltano e fanno gesti</div>')
s = s.replace('<div class="play-item">🚀 <b>Lancia</b> — rimbalzano al rilascio</div>',
              '<div class="play-item">💤 <b>Dormono</b> e si svegliano con un tocco</div>')
s = s.replace('<div class="play-item">🤚 <b>Accarezza</b> — mmmh, che grattatina…</div>',
              '<div class="play-item">🌀 <b>Scuotili</b> — occhi a spirale e frasi buffe</div>')
s = s.replace('La vera chat di Clippi &amp; Friends, con duck.ai',
              'La vera chat di Penny &amp; Friends — con duck.ai, gratis')
s = s.replace('<div class="feat"><span class="ic">🖥️</span><b>Fluttuano sul desktop</b><br>sempre in primo piano, sopra le finestre</div>',
              '<div class="feat"><span class="ic">🖥️</span><b>Vivono sullo schermo</b><br>sempre in primo piano, tra le tue finestre</div>')
s = s.replace('<div class="feat"><span class="ic">✨</span><b>6 umori animati</b><br>sbattano le palpebre, pensano, scodinzolano</div>',
              '<div class="feat"><span class="ic">✨</span><b>Stile Tamagotchi</b><br>camminano, giocano insieme e dormono</div>')
s = s.replace('<div class="feat"><span class="ic">🤖</span><b>Chiacchierano con duck.ai</b><br>GPT, Claude, Llama… gratis e senza account</div>',
              '<div class="feat"><span class="ic">🤖</span><b>Chiacchierano con te</b><br>risposte intelligenti gratis, senza account</div>')
s = s.replace('cd clippi &amp;&amp; ./install.sh', 'cd penny &amp;&amp; ./install.sh')
s = s.replace('clippi --character felix', 'penny --character felix')
s = s.replace('Clippi &amp; Friends — fatti con 📎🐱🐶 per la community Linux.<br>',
              'Penny &amp; Friends — fatti con 🖊️🐱🐶 per tutti.<br>')
s = s.replace('"Clippy/Clippit" è un marchio di Microsoft Corporation;\n    Clippi è un omaggio indipendente al personaggio originale di Kevan J. Atteberry.\n    Felix e Buddy sono personaggi originali di questo progetto.',
              'Penny, Felix e Buddy sono personaggi originali di questo progetto.')
s = s.replace('<span class="c"># avvia il tuo amico preferito</span>',
              '<span class="c"># avvia i tuoi nuovi amici</span>')

new_pets = '''var PETS = {
  penny: {
    hello: "Ciao! Sono Penny 🖊️",
    desc: "La pennina colorata, creativa e curiosa: ama disegnare, inventare storie e sognare a occhi aperti. Perfetta per tutti, dai bambini agli adulti.",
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
  felix: {
    hello: "Miao! Sono Felix 🐱",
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
};'''
s = re.sub(r'var PETS = \{.*?\n\};', lambda m: new_pets, s, count=1, flags=re.S)

new_tips = '''var TIPS = [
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
];'''
s = re.sub(r'var TIPS = \[.*?\n\];', lambda m: new_tips, s, count=1, flags=re.S)

open(p, 'w', encoding='utf-8').write(s)
print('build_demo.py aggiornato ✅')
