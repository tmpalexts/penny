# 🖊️ Penny & Friends — amici del desktop per tutti

> 🌐 **Demo online, senza installazione:** <https://tmpalexts.github.io/penny/>
> (versione tascabile: <https://tmpalexts.github.io/penny/pocket.html>)
>
> Il README principale del repository, con installazione, architettura e
> istruzioni per contribuire, è in [`../README.md`](../README.md).

Tre piccoli amici che vivono sul tuo schermo e ti tengono compagnia:

| | |
|---|---|
| 🖊️ **Penny** | una pennina slanciata ed elegante, creativa e sognatrice |
| 🐱 **Nina** | una gattina tigrata grigia, dolce e coccolona |
| 🐶 **Buddy** | un cucciolo di Golden Retriever, giocherellone e leale |

**Stile Tamagotchi**: camminano sullo schermo da soli con movimenti fluidi,
fanno versucci, si puliscono, giocano con la palla, disegnano, ballano…
hanno **energia e allegria**, una **routine giorno/notte** (di notte dormono
con il berretto da notte!) e si ricordano dove li hai lasciati. Puoi
**prenderli delicatamente per la collottola** e spostarli dove vuoi.

Nei tempi morti **cercano curiosità e idee su duck.ai** — sempre con richieste
generiche da un elenco fisso, **senza mai inviare i tuoi dati** (vedi la
sezione privacy).

Perfetti per **tutti**: famiglie, bambini, ragazzi e adulti. Niente gergo
da computer, solo coccole e buonumore.

![La compagnia](screenshots/tutti_insieme.png)

## 🚀 Installazione

```bash
sudo apt install python3 python3-venv
cd penny && ./install.sh
```

Poi avvia *"Penny & Friends"* dal menu applicazioni (o il comando `penny`).

```bash
penny --character nina   # personaggio principale (gli altri vivono comunque!)
penny --reset-pos         # riporta tutti in basso a destra
```

## ✨ Cosa fanno

- **Vivono da soli** — camminano con movimenti fluidi, si voltano, si fermano
  a guardare intorno, saltano, si stiracchiano, ballano e fanno versi
- **Hanno una vita quotidiana** — energia e allegria, routine giorno/notte:
  la mattina "Buongiorno!", di notte dormono (toccali per svegliarli)
- **Azioni caratteristiche** — Nina si lava il muso, Buddy fa l'inchino di
  gioco con la palla, Penny disegna stelline e cuori
- **Giocano con te** — lancia la 🎾 palla (la inseguono!), dai un 🍪 biscotto
  (lo mangiano!), o attiva il 🖱️ "segui il cursore" per farti compagnia
- **Cercano curiosità su duck.ai** nei tempi morti e te le raccontano
  (con privacy al primo posto 👇)
- **Prendili per la collottola** — penzolano piano piano, con dolcezza;
  rilasciali o lanciali e atterrano con ombra, gravità e un rimbalzo leggero
- **Passano da un monitor all'altro** — il trascinamento usa tutta la
  scrivania virtuale; il comando 🏠 li riporta a casa
- **Scuotili** — si girano la testa! 🌀 Occhi a spirale e frasi buffe
- **Accarezzali** — il movimento lento della mano fa le fusa a Nina e
  scodinzolare Buddy, con reazioni e versi coerenti
- **Chiacchierano** — con duck.ai (gratis, senza account) o con la loro
  personalità locale, sempre pronta; streaming, Stop, Riprova e stato
  della connessione nella chat
- **Momenti per te** — check-in, respiro, timer, routine, gratitudine e
  ricordi locali; promemoria facoltativi e modalità famiglia offline
- **Accessibili** — tastiera, focus visibile e movimento ridotto
- **Mai ripetitivi** — un sacchetto di frasi senza ripetizioni
- **Mai prevedibili** — il "ritmo vitale" decide tutto: vedi sotto 👇
- **Vivono sulla barra delle finestre** — il loro pavimento: dimensione
  sempre uguale, non navigano mai sullo schermo
- **Hanno un corpo 3D** — scheletro volumetrico, pose e movimenti
  personalizzati: quando si voltano non spariscono come carte

## 🧠 Comportamento imprevedibile — il ritmo vitale

Un vero animale non fa mai due volte la stessa cosa. Il motore `rhythm.py`
è l'algoritmo che rende Penny & Friends creature artificiali *vive*:

| Livello | Cosa fa |
|---|---|
| 🕰️ **Seme temporale** | Il carattere del momento nasce dalla combinazione **personaggio × giorno × ora × minuti**: nessuna sequenza è replicabile |
| 🌅 **Orologio biologico** | Curve circadiane per specie: Nina è crepuscolare, Buddy diurno, Penny creativa nel pomeriggio |
| 🔗 **Catena di Markov** | Ogni azione pesa la successiva: dopo una camminata viene una pausa, dopo un salto un gesto… |
| 🧠 **Memoria anti-ripetizione** | Bigrammi e trigrammi recenti vengono penalizzati: la stessa trama non torna mai |
| 🐾 **Momento** | La marcia ha inerzia e sbandate: il percorso è organico, come quello di un animale che esplora |
| 🎁 **Sorprese** | Eventi rari e irripetibili: le *zoomie*, una capriola, una giravolta |

Ogni personaggio ha anche un **temperamento** proprio (coraggio, socievolezza,
curiosità, vivacità) che modula ogni scelta.

La **curiosità su duck.ai** è parte del carattere: ciò che imparano lo
ricordano ("Pensa che…"), e a volte l'apprendimento li rende così felici
da saltare di gioia!

## 🦴 Il modello 3D e lo scheletro

Tutti e tre hanno un **modello 3D volumetrico** guidato da uno scheletro
gerarchico. Nina e Buddy usano le mesh, i materiali e le clip dei GLB
forniti: gli sprite di riserva sono rese di quei modelli e non restano
vecchie sprite, texture per osso o tavole sorgente 2D. Anche le venti
varianti laterali di presa/caduta vengono renderizzate dal volume con yaw e
inclinazione reali, non ruotando una tavola in 2D. Penny, che non ha un GLB
allegato, conserva la propria tavola originale gonfiata in una superficie
chiusa. Ogni osso possiede posizione e rotazione nello spazio: fianchi,
muso, zampe e coda restano visibili da ogni lato. Nina ha un appoggio
felpato e la coda lenta, Buddy un molleggio allegro e lo scodinzolio rapido,
Penny braccia e gesti propri.
Le pose di sollevamento distinguono presa,
oscillazioni, pausa e caduta. Quando li prendi, il punto della collottola
resta sotto il cursore e il corpo pende verso il basso, con le orecchie
che cedono. Sul web il renderer è WebGL; sul desktop usa QPainter.

## 🔒 Privacy

La funzione "curiosità" è progettata per **non spiarti in alcun modo**:

1. Le richieste partono **sempre** da un elenco **fisso e locale** di domande
   generiche ("una curiosità sugli animali?", "un'idea per rilassarsi?"):
   non viene mai inviato nulla di ciò che fai, scrivi o apri
2. **Nessuna lettura** di schermo, tastiera, file, appunti o metadati
3. Ogni ricerca parte da una **conversazione nuova**, senza contesto personale
4. **Zero telemetria** e zero servizi di analisi: le sole statistiche
   (coccole, giochi, interessi) sono locali e servono a personalizzare
   la compagnia; puoi cancellare il file del profilo in qualsiasi momento
5. Si può **disattivare** dal menu tasto destro → "🔍 Curiosità da duck.ai"

**Sul mouse** 🖱️ — l'app legge la posizione del cursore, **solo in locale**,
per due motivi: lo sguardo dei personaggi che ti segue e la funzione
"segui il cursore". Nessun dato va su internet. Se non ti piace, disattiva
"🖱️ Segui il cursore" dal menù tasto destro o da quello rapido.

La chat vera e propria invia a duck.ai **solo** i messaggi che scrivi tu
(più il nome del personaggio), come in qualsiasi chat. Interessi, risposte
all'addestramento, check-in e ricordi restano nel profilo locale e non
entrano nel prompt online.

## 🖱️ Comandi

| Azione | Effetto |
|---|---|
| Clic sinistro | apre la chat (o li sveglia se dormono) |
| **Tieni premuto** (mezzo secondo) | ⚡ **menù rapido**: azioni offline + casella per le domande a duck.ai — la risposta arriva nel fumetto! |
| Doppio clic | un suggerimento carino |
| Trascina (dopo aver preso) | li prendi per la collottola, delicatamente |
| Scuoti avanti/indietro | occhi a spirale! 🌀 |
| Tasto destro | menu completo (suggerimenti, sonno, modelli AI…) |

**Come fare le domande a duck.ai** — due modi:
1. **Tieni premuto** sul pet → nel menù scrivi nella casella "Chiedi qualcosa
   a duck.ai…" e premi invio: la risposta compare nel fumetto, un pezzo
   alla volta, come una chiacchierata!
2. **Clic sinistro** → la chat completa, per conversazioni lunghe.

Le 12 azioni del menù rapido (💡 suggerimento, 😄 battuta, 👋 ciao, 🎵 melodia,
🎵 ballo, 💤 pisolino, 🎾 palla, 🍪 biscotto, 🖱️ segui, 🏠 a casa,
🌿 momenti, 🎓 addestramento) sono **offline**: funzionano sempre, anche
senza internet!

Dal **tasto destro** trovi anche: 🎾 lancia la palla, 🍪 dai un biscotto,
🖱️ segui il cursore, 🌿 Momenti per te, 👨‍👩‍👧 modalità famiglia,
💡 suggerimenti spontanei (facoltativi), 🔍 curiosità da duck.ai,
🔒 privacy e 🌿 movimento ridotto.

I **Momenti per te** non usano obiettivi o streak: check-in, respiro,
concentrazione/pause, routine, gratitudine e ricordi locali. I promemoria
acqua/movimento sono spenti finché non li attivi; **Dimentica tutti i
dati** cancella il profilo locale.

Guarda la demo completa: apri `demo.html` (funziona anche dal cellulare!).

## 📁 Struttura del progetto

```
penny/
├── penny/                # codice sorgente
│   ├── app.py            # mondo multi-pet, chat, vassoio, menù rapido
│   ├── behavior.py       # cervellino Tamagotchi (cammina, dorme, gioca)
│   ├── rhythm.py         # ritmo vitale imprevedibile (minuti + ora)
│   ├── rig3d.py          # rendering 3D volumetrico
│   ├── rig3d_core.py     # scheletro e movimenti personalizzati
│   ├── hover_audio.py    # melodia solo al passaggio del mouse
│   ├── quickmenu.py      # menù rapido a pressione lunga
│   ├── characters/       # Penny, Nina, Buddy e asset runtime
│   ├── bubble.py         # fumetto dei personaggi
│   ├── chatpanel.py      # pannello chat
│   ├── engine.py         # chat AI + personalità offline
│   ├── duckai.py         # client duck.ai (gratuito, senza account)
│   ├── stubs.js          # sfida anti-bot duck.ai (quickjs)
│   └── tips.py           # centinaia di frasi (senza ripetizioni)
├── install.sh            # installazione
├── demo.html             # demo interattiva (perfetta sul cellulare)
└── screenshots/          # anteprime del prodotto
```

## ⚖️ Note legali

- Penny, Nina e Buddy sono **personaggi originali** di questo progetto:
- Nessun personaggio richiama marchi registrati: il gatto si chiama **Nina**
  (prima "Felix", rinominato per evitare associazioni con marchi noti).
  puoi usarli e modificarli liberamente secondo la licenza del progetto.
- **Nessuna affiliazione** con Microsoft, DuckDuckGo o altri marchi citati.
  Nessun logo o testo di terzi è incluso.
- duck.ai è un servizio pubblico di DuckDuckGo: questo client è non
  ufficiale e pensato per uso personale e moderato.
- Codice e personaggi originali sono distribuiti con licenza
  [MIT](../LICENSE).

## 🌐 Demo web e manutenzione

La cartella `docs/` contiene la versione statica pubblicata su GitHub Pages.
Si ricostruisce dalla radice del repository:

```bash
python3 tools/build_site.py
python3 -m unittest discover -s tests -v
```

La build separa le immagini dall'HTML, le ottimizza e attiva la modalità
`data-static`: la demo non chiama `/api/*` né servizi esterni e non
scarica audio. La melodia viene sintetizzata solo al passaggio del mouse.
Include tutte le pose di sollevamento, un fallback grafico locale, fisica
a molla, ombra a terra e controlli da tastiera. Nomi, risposte, check-in e
ricordi restano nel browser e si cancellano dal pulsante «Dimentica i
dati».

I test verificano anche il gesto reale di sollevamento/trascinamento,
il multi-touch, la caduta, gli asset mancanti e la sintassi JavaScript.

Per la chat ci sono due verifiche distinte:

```bash
# flusso completo contro un server locale: sfida JS, HTTP, payload, SSE,
# due turni e riuso della sfida ricevuta nella risposta
python3 -m unittest tests.test_duckai_e2e_local -v

# conversazione reale con duck.ai, da eseguire sulla propria rete
PENNY_DUCKAI_LIVE=1 python3 -m unittest tests.test_duckai_live -v
```

Il test live non contiene dati del profilo; usa solo due frasi di prova.
Non viene eseguito automaticamente perché richiede accesso a un servizio
esterno e può essere soggetto a limiti di utilizzo. Se duck.ai non è
raggiungibile, l'interfaccia segnala «modalità locale» e offre «Riprova».

## ❓ FAQ

**Su GNOME il vassoio non si vede?**
`sudo apt install gnome-shell-extension-appindicator`. In alternativa si apre
automaticamente il **centro di controllo**, con chat, amici, impostazioni e
uscita. Le finestre funzionano comunque anche senza vassoio.

**Dove cambio le preferenze?**
Dal menu di ogni amico o dal centro di controllo, in **Impostazioni**:
modello, modalità famiglia, curiosità, suoni, movimento ridotto, promemoria
e avvio automatico facoltativo.

**Posso farli parlare con un'IA?**
Sì: usano duck.ai gratis, senza account. Senza internet passano alla loro
personalità locale — divertenti comunque!

**Posso averli tutti e tre insieme?**
Sempre! Vivono insieme sullo schermo, camminano, giocano e si fanno le
feste. Usa `--character` per scegliere chi apre la chat per primo.

---

Fatto con 🖊️🐱🐶 per tutti. *Buona compagnia!*
