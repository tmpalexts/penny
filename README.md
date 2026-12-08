# 🖊️🐱🐶 Penny & Friends

**Tre piccoli amici che vivono sullo schermo e ti tengono compagnia.**
Penny la pennina creativa, Nina la gattina coccolona e Buddy il cucciolo
Golden: camminano, giocano, dormono, fanno versi e chiacchierano con te.
Niente account, niente pubblicità, niente telemetria.

[![CI](https://github.com/tmpalexts/penny/actions/workflows/ci.yml/badge.svg)](https://github.com/tmpalexts/penny/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![Demo online](https://img.shields.io/badge/demo-online-5b6cff.svg)](https://tmpalexts.github.io/penny/)
[![Licenza MIT](https://img.shields.io/badge/licenza-MIT-green.svg)](LICENSE)

### 👉 [**Prova subito la demo nel browser**](https://tmpalexts.github.io/penny/)

Funziona su computer, tablet e telefono. Non devi installare nulla:
puoi toccare i personaggi, trascinarli, cambiare amico, rispondere alle
domande e cancellare in ogni momento i dati salvati nel browser.

- [**Versione animata**](https://tmpalexts.github.io/penny/) — il desktop
  interattivo, con modello 3D, movimenti e una melodia discreta.
- [**Versione tascabile**](https://tmpalexts.github.io/penny/pocket.html) —
  più leggera e immediata, pensata per il telefono.

> La demo web è completamente statica: **non contatta API e non invia le
> risposte a nessun server**. Il video dimostrativo viene scaricato solo
> se decidi di guardarlo.

![Penny, Nina e Buddy insieme](penny/screenshots/tutti_insieme.png)

### 🐱 Nina, la gattina coccolona

<img src="penny/penny/characters/assets/nina_happy.png" width="190"
     alt="Nina, la gattina nera con gli occhi verdi, sorride">

Nina è il primo amico che incontri nella demo: fa le fusa quando la coccoli,
si lecca le zampe quando la pulisci, gioca con il gomitolo e ti segue con
salti felpati quando scegli **Segui**. Ha un proprio modello 3D, con coda,
orecchie, pelo e movimenti diversi da quelli di Buddy e Penny.

---

## ✨ Che cosa fanno

| | | |
|---|---|---|
| 🚶 **Vivono da soli** | Camminano, saltano, si voltano, si stiracchiano e ogni tanto fanno una sorpresa. |
| 🌅 **Seguono il ritmo del giorno** | Energia, sonno e attività cambiano con l'ora e con il carattere di ciascuno. |
| 🧠 **Non sono mai prevedibili** | Ritmo vitale, catena di Markov e memoria anti-ripetizione guidano le azioni. |
| 🦴 **Hanno un vero corpo 3D** | Nina e Buddy usano le mesh e i materiali dei GLB forniti; Penny ha un volume costruito dalla tavola originale. Scheletro, profondità e pose sono reali: non ruotano come carte né sono collage di parti 2D. |
| 🎾 **Giocano con te** | Palla, biscotti, coccole, corsa, ballo e «segui il cursore». |
| 🖐️ **Puoi prenderli in braccio** | Trascinali delicatamente: penzolano, scalciando e poi tornano sul pavimento, anche su più monitor. |
| 💤 **Hanno bisogni e routine** | Energia e allegria cambiano; di notte dormono e puoi svegliarli con un tocco. |
| 💬 **Chiacchierano** | Sul desktop usano duck.ai senza account oppure la personalità locale offline, con streaming, Stop e Riprova. |
| 🌿 **Ti tengono compagnia con gentilezza** | Check-in, respiro, pause, routine, gratitudine e ricordi locali: niente streak o notifiche insistenti. |
| 👨‍👩‍👧 **Modalità famiglia** | Solo contenuti guidati e risposte locali; il testo libero non parte verso servizi esterni. |
| 🎓 **Imparano a conoscerti** | Una domanda alla volta, con risposte cliccabili; il profilo resta sul dispositivo. |
| 🎵 **Un suono discreto** | Una breve melodia soltanto quando passi il mouse sopra; niente campanelli, versi o suoni automatici. |
| ♿ **Rispettano i tuoi tempi** | Tastiera, focus visibile, movimento ridotto e `prefers-reduced-motion`. |

Penny, Nina e Buddy sono **personaggi originali**, pensati per famiglie e
bambini: niente gergo tecnico nell'interfaccia, niente contenuti violenti
o pubblicitari.

---

## 🚀 Installazione sul computer

Sono predisposti pacchetti per **Linux, Windows, macOS e Android**. Gli
artefatti si trovano nella pagina delle release quando pubblicati; ogni
release include checksum, SBOM e manifest di aggiornamento/rollback. Le
firme del sistema operativo sono attive solo sulle build prodotte con i
certificati del progetto: un archivio privo di firma va trattato come
build di prova.

| Sistema | Pacchetto | Note |
|---|---|---|
| Linux | `.tar.gz` con `install.sh` | installazione per utente, versioni affiancate e rollback |
| Windows | installer `.exe` o `.zip` portabile | nessuna richiesta di amministratore |
| macOS | `.dmg` per Intel o Apple Silicon | aprire solo build firmate/notarizzate |
| Android | `.apk` o `.aab` | demo offline con WebView di sistema, Android 7+ |

L'app Android è una versione tascabile della demo locale: non incorpora il
client desktop e non offre la chat duck.ai. Non richiede il permesso
Internet. Sul desktop la chat resta opzionale e separata dalla demo.

### Installazione dai sorgenti su Linux

L'applicazione completa da sorgente è per **Linux con ambiente grafico**
(sviluppata e provata su Ubuntu/Debian). Serve Python 3.10 o successivo.

```bash
git clone https://github.com/tmpalexts/penny.git
cd penny/penny
./install.sh
```

L'installer:

1. crea un ambiente virtuale isolato in `.venv`;
2. installa le dipendenze e il comando `penny`;
3. crea l'icona e il lanciatore **Penny & Friends** nel menu applicazioni;
4. aggiunge `~/.local/bin/penny` per avviare tutto dal terminale.

Se il comando non viene trovato, aggiungi `export PATH="$HOME/.local/bin:$PATH"`
al tuo `~/.profile` e riapri la sessione.

### Avvio

```bash
penny                      # tutti e tre gli amici
penny --character nina     # Nina per prima (gli altri ci sono comunque)
penny --character buddy    # Buddy per primo
penny --reset-pos          # riporta tutti nell'angolo in basso a destra
penny --model gpt-5.4-mini # sceglie il modello duck.ai
penny --debug              # registri dettagliati per diagnosticare problemi
penny --version            # versione installata
```

### Alternativa con `pip`

Dalla radice del repository:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
penny
```

> Su GNOME, se manca l'icona nel vassoio:
> `sudo apt install gnome-shell-extension-appindicator`.
> Le finestre funzionano anche senza estensione.

---

## 🖱️ Comandi

| Gesto | Effetto |
|---|---|
| **Clic** | Apre la chat; se dormono, li sveglia. |
| **Tieni premuto** | Apre il menù rapido con azioni offline e domande. |
| **Doppio clic** | Un suggerimento carino. |
| **Trascina** | Li prende delicatamente per la collottola. |
| **Scuoti avanti/indietro** | Occhi a spirale e frasi buffe, senza far loro male davvero. |
| **Tasto destro** | Menù completo: palla, biscotto, sonno, curiosità, privacy, famiglia, movimento ridotto, modelli e impostazioni. |
| **Trascina e rilascia** | Li appoggi o li lanci con dolcezza; atterrano con ombra e rimbalzo leggero. |

Le azioni del menù rapido — suggerimenti, battute, versi, ballo, pisolino,
palla, biscotto, «segui», «a casa» e «Momenti» — funzionano **anche senza
internet**. Nella demo web puoi usare anche **Invio**, **M**, **Esc** e le
frecce della tastiera.

### ⌨️ Tastiera e centro di controllo

Sul desktop ogni amico è raggiungibile con **Tab**: il focus è visibile e
lo screen reader trova nome, specie e comandi. **Invio** apre la chat,
**Maiusc+F10** apre il menu, le **frecce** spostano il personaggio
(**Maiusc+frecce** a passi più grandi) ed **Esc** chiude il fumetto.

Dal menu di ogni amico, dal vassoio o dal centro di controllo si aprono
**Impostazioni**, chat, Momenti per te e «Mostra tutti». Se il vassoio di
sistema non è disponibile, il centro di controllo resta come finestra
sempre raggiungibile: l'app non resta mai senza un modo per uscire.

### ⚙️ Primo avvio e preferenze

Al primo avvio una breve finestra spiega che cosa resta locale e quando la
chat contatta duck.ai. Le **Impostazioni** raccolgono amico principale,
modello, curiosità, modalità famiglia, suggerimenti, promemoria, cursore,
suoni, movimento ridotto e avvio automatico.

L'avvio automatico è predisposto per **Linux** (XDG Autostart), **Windows**
(chiave Run dell'utente) e **macOS** (LaunchAgent). È sempre facoltativo e
non richiede privilegi di amministratore. Nei bundle PyInstaller viene
registrato l'eseguibile dell'applicazione, senza dipendere da un Python
esterno.

### 🌿 Compagnia gentile, non dipendenza

I «Momenti per te» sono facoltativi e restano sul dispositivo:

- check-in dell'umore con risposte brevi e non giudicanti;
- respirazione lenta, timer di concentrazione o pausa;
- routine del mattino e della sera, senza caselle da completare;
- gratitudine e piccoli ricordi che puoi rileggere o eliminare;
- promemoria acqua/movimento **solo se li attivi**, ogni 45 minuti e solo
  mentre Penny è aperta;
- modalità famiglia e cancellazione completa con un pulsante.

Niente pubblicità, streak, classifiche, sensi di colpa o notifiche
insistenti. I suggerimenti spontanei del desktop sono disattivati per
default e si attivano dal menù.

---

## 🔒 Privacy, davvero

Penny & Friends non contiene telemetria, pubblicità, tracciamento o
servizi di analisi.

### Nell'applicazione desktop

- Le **curiosità autonome** partono sempre da un elenco fisso e locale di
  richieste generiche. Non viene mai inviato ciò che scrivi, apri o fai.
- Ogni curiosità usa una conversazione nuova, senza il tuo profilo.
- La chat invia a duck.ai **soltanto i messaggi che scrivi nella chat** e
  l'identità del personaggio: interessi, risposte ai check-in, ricordi e
  profilo appreso non vengono mai allegati.
- La chat mostra connessione, verifica, scrittura e attesa; puoi fermare
  una risposta con **Stop** o riprovare dopo un errore. Senza rete passa
  alla personalità locale senza perdere il filo. Il pulsante **duck.ai ↗**
  apre sempre il servizio ufficiale nel browser.
- Il profilo, i nomi, gli interessi, i check-in e i ricordi sono salvati
  localmente in `~/.local/share/penny/profile.json`; **Dimentica tutti i
  dati** li cancella.
- La posizione del cursore è letta solo in locale per lo sguardo e per
  «segui il cursore»; non viene trasmessa.
- Curiosità e inseguimento del cursore si possono disattivare dal menù.

### Nella demo GitHub Pages

- Nessuna chiamata a `/api/*`, duck.ai o altri servizi.
- Nomi e risposte restano nel `localStorage` del browser.
- Il pulsante **«🗑 Dimentica i dati»** cancella tutto.
- Nessun cookie, nessun identificatore pubblicitario, nessuna analitica.
- I link a GitHub si aprono soltanto quando li clicchi.

---

## 🧠 Come è fatto

```text
.
├── android/                   # contenitore Android offline della demo
├── packaging/                 # spec PyInstaller, installer e licenze
├── penny/                     # applicazione desktop
│   ├── penny/
│   │   ├── app.py             # mondo multi-pet, chat, vassoio e menù
│   │   ├── behavior.py        # cervello Tamagotchi e azioni
│   │   ├── rhythm.py          # ritmo vitale, Markov, orologio biologico
│   │   ├── rig3d.py           # rendering 3D e camera volumetrica
│   │   ├── rig3d_core.py      # scheletro, pose e movimenti personali
│   │   ├── rig3d_model.json   # struttura 3D condivisa con il web
│   │   ├── hover_audio.py     # melodia locale solo al passaggio
│   │   ├── profile.py         # profilo locale e domande graduali
│   │   ├── engine.py          # chat duck.ai + personalità offline
│   │   ├── duckai.py          # client non ufficiale, uso moderato
│   │   ├── curiosity.py       # curiosità da elenco fisso
│   │   ├── tips.py            # frasi, battute e suggerimenti
│   │   └── characters/        # Penny, Nina, Buddy e asset runtime
│   ├── demo_server.py         # demo locale con profilo adattivo
│   ├── motion.html            # sorgente della demo animata
│   ├── rig3d.js               # modello 3D originale della demo web
│   ├── demo.html              # sorgente della demo tascabile
│   ├── install.sh             # installer Ubuntu/Debian
│   └── requirements.txt
├── docs/                      # sito statico pubblicato su GitHub Pages
├── tools/                     # build sito, bundle desktop/Android e release
│   ├── rebuild_original_art.py # sola tavola originale di Penny
│   ├── import_gltf_assets.py  # Nina e Buddy dai GLB forniti, con clip
│   ├── standardize_sprites.py # solo ritaglio/scala comuni
│   ├── build_desktop.py       # PyInstaller, smoke test, SBOM e installer
│   ├── build_android.py       # APK/AAB, firma e SBOM Android
│   └── release_manifest.py    # checksum e metadati update/rollback
├── tests/                     # test di cuore, profilo, frasi e sito
├── .github/                   # CI, Dependabot e template della comunità
├── pyproject.toml             # pacchetto, Ruff e comando `penny`
├── requirements.lock          # ambiente di sviluppo completo e riproducibile
├── requirements-ci.lock       # strumenti CI leggeri, con hash
├── .pre-commit-config.yaml    # controlli automatici prima del commit
├── CONTRIBUTING.md            # ambiente, test e regole per i contributi
├── SECURITY.md                # segnalazione privata delle vulnerabilità
├── CODE_OF_CONDUCT.md         # regole della comunità
└── LICENSE
```

Il **ritmo vitale** combina quattro ingredienti:

1. un seme temporale legato a personaggio, giorno, ora e blocco di minuti;
2. una curva circadiana diversa per gatto, cane e pennina;
3. una catena di Markov che rende naturali le sequenze di azioni;
4. una memoria che penalizza ripetizioni e percorsi già fatti.

Nina, Buddy e Penny condividono il motore 3D ma hanno volumi, proporzioni,
ritmi, appoggi e materiali differenti. Nina e Buddy usano i modelli GLB
forniti in `assets_src/models/`: `tools/import_gltf_assets.py` ne campiona
le clip, conserva i colori dei materiali e chiude le micro-cuciture della
pelliccia prima di pubblicare i P3D. Penny, che non ha un GLB allegato,
continua a usare la propria tavola originale gonfiata in una superficie
chiusa da `tools/build_3d_assets.py`.

Ogni personaggio e stato ha una mesh continua con pesi scheletrici; le pose
e gli sprite di riserva sono resi dalla stessa mesh, non da ritagli 2D.
Anche le 20 varianti laterali di Nina e Buddy (`lift`, `rise`, `dangle`,
`held` e `fall`, per entrambi i lati) sono render dei GLB con orientamento
e inclinazione reali: la standardizzazione si limita a ricentrarle.
Per Penny le tavole sorgente vengono ricostruite con
`tools/rebuild_original_art.py`: il fondale croma viene stimato senza
confonderlo con il pelo scuro, mentre i pixel del disegno non vengono
inpaintati né sostituiti. `tools/original_sources.py` assegna agli stati
senza tavola propria una posa originale pulita (per esempio `laugh` →
`happy`). `tools/standardize_sprites.py` cambia soltanto ritaglio, scala e
ancoraggio; per Nina e Buddy usa le rese dei modelli GLB, per Penny mantiene
la priorità delle tavole originali.
Quando vengono sollevati, lo scheletro passa a una posa di presa sulla
collottola: quel punto resta sotto il cursore e il corpo pende verso il
basso, con orecchie e zampe che reagiscono alla direzione del
trascinamento. Non viene mai mostrata una sprite in piedi per errore.
Anche il loop della demo tascabile viene rigenerato dagli stessi modelli:
non resta un vecchio filmato delle tavole precedenti.

---

## 🧪 Sviluppo e test

Prepara un ambiente completo e installa i controlli pre-commit:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e '.[dev]'
pre-commit install
```

I test del cuore non richiedono l'interfaccia grafica; la suite normale
non contatta duck.ai:

```bash
python3 -m pytest
python3 -m ruff check penny tests tools
python3 -m ruff format --check penny tests tools
```

Se PySide6 è installato, i test Qt aggiuntivi girano in modalità offscreen:

```bash
QT_QPA_PLATFORM=offscreen python3 -m pytest tests/test_desktop_qt.py
```

Su una copia appena clonata, ricostruisci il sito prima dei test che ne
controllano gli asset:

```bash
python3 tools/build_site.py --no-optimize
```

Verifica anche la sintassi di tutti i moduli:

```bash
python3 -m py_compile penny/penny/*.py penny/penny/characters/*.py
(cd penny && python3 -m penny --version)
```

Le dipendenze sono fissate in `requirements.lock` (sviluppo completo),
`requirements-ci.lock` (verifica leggera con hash) e
`packaging/requirements-desktop.lock` (bundle con hash). La procedura di
release, le firme e il rollback sono documentati in
[docs/RELEASE.md](docs/RELEASE.md). I contributori trovano il flusso
completo in [CONTRIBUTING.md](CONTRIBUTING.md); le vulnerabilità si
segnalano privatamente secondo [SECURITY.md](SECURITY.md).

### Ricostruire il sito

```bash
python3 tools/build_site.py
```

La build è autonoma: usa solo la libreria standard. Ritratti, hero e
schermate vengono estratti byte per byte dalla demo tascabile originale,
senza render 3D né ricompressione; gli sprite restano PNG perché il WebP
altera i bordi alfa nel browser. Il sito non include audio: la melodia è
sintetizzata solo al passaggio del mouse, dopo un gesto di consenso.

Per provarlo in locale:

```bash
python3 -m http.server 8000 --directory docs
# apri http://localhost:8000
```

### Demo adattiva locale

```bash
cd penny
python3 demo_server.py 8080
# apri http://localhost:8080/motion.html
```

Su GitHub Pages viene invece usata la modalità statica: nessun server
Python è necessario o disponibile.

---

## ❓ Domande frequenti

**Funziona su Windows o macOS?**
La demo web sì. Il repository contiene bundle e installer per entrambi i
sistemi e una pipeline di build nativa. Il collaudo su ambienti grafici
reali resta un passaggio separato: finché non è completato, gli artefatti
devono essere considerati build tecniche e non una certificazione di
compatibilità con ogni computer.

**Devo pagare o creare un account?**
No. La demo è libera e l'app funziona offline. duck.ai è un servizio
pubblico esterno usato senza account, con moderazione.

**Posso usarlo senza internet?**
Sì: movimenti, giochi, battute, suggerimenti, Momenti per te e
personalità locale funzionano offline. Solo la chat AI e le curiosità
online richiedono rete. La modalità famiglia forza le risposte locali.

**La demo web usa duck.ai?**
No. La pagina pubblica e l'app Android restano locali e offline: non
inviano messaggi a servizi esterni. La chat duck.ai è una funzione
dell'app desktop, con Stop, retry e spiegazioni chiare in caso di rete
assente o servizio pieno.

**Come si verifica che la chat duck.ai funzioni davvero?**
Ci sono due controlli distinti:

```bash
# integrazione completa locale: HTTP, sfida JS, payload, streaming e 2 turni
python3 -m unittest tests.test_duckai_e2e_local -v

# conversazione reale con il servizio (da eseguire sulla propria rete)
PENNY_DUCKAI_LIVE=1 python3 -m unittest tests.test_duckai_live -v
```

Il test live invia soltanto «prima prova riuscita» e una domanda di
verifica, senza profilo o dati personali; richiede accesso a duck.ai e
può fallire per limiti del servizio o della rete. L'endpoint è privato e
non ufficiale: se cambia, l'app mostra l'errore e resta utilizzabile con
la personalità locale, senza far passare una risposta locale per una
risposta di duck.ai.

**I personaggi restano dove li metto?**
Sì, la posizione viene ricordata. `penny --reset-pos` la ripristina.

**Posso cambiare il nome a Nina o agli altri?**
Sì, dal menù di addestramento/rinomina. Il nuovo nome viene ricordato.

**Il progetto è affiliato a Microsoft, DuckDuckGo o altri?**
No. Nessun logo o personaggio di terzi è incluso; il client duck.ai è
non ufficiale e va usato con misura.

---

## 🤝 Contribuire

Segnalazioni e miglioramenti sono benvenuti. Prima di una proposta:

1. apri una issue descrivendo comportamento atteso e osservato;
2. mantieni testi e interfaccia adatti a un pubblico generale;
3. non aggiungere tracciamento, dipendenze superflue o contenuti di terzi;
4. segui [CONTRIBUTING.md](CONTRIBUTING.md) per ambiente, test e stile;
5. rispetta il [Codice di condotta](CODE_OF_CONDUCT.md).

Per una vulnerabilità non aprire una issue pubblica: usa il canale
privato descritto in [SECURITY.md](SECURITY.md).

## ⚖️ Licenza

Codice e personaggi originali sono distribuiti con licenza
[MIT](LICENSE): puoi usarli, studiarli e modificarli, mantenendo
l'attribuzione. Il progetto è amatoriale, senza scopo di lucro.

---

Fatto con 🖊️🐱🐶 per tutti. **Buona compagnia!**