# 🖊️🐱🐶 Penny & Friends

**Tre piccoli amici che vivono sullo schermo e ti tengono compagnia.**
Penny la pennina creativa, Nina la gattina coccolona e Buddy il cucciolo
Golden: camminano, giocano, dormono, fanno versi e chiacchierano con te.
Niente account, niente pubblicità, niente telemetria.

[![Demo online](https://img.shields.io/badge/demo-online-5b6cff.svg)](https://tmpalexts.github.io/penny/)
[![Licenza MIT](https://img.shields.io/badge/licenza-MIT-green.svg)](LICENSE)

### 👉 [**Prova subito la demo nel browser**](https://tmpalexts.github.io/penny/)

Funziona su computer, tablet e telefono. Non devi installare nulla:
puoi toccare i personaggi, trascinarli, cambiare amico, rispondere alle
domande e cancellare in ogni momento i dati salvati nel browser.

- [**Versione animata**](https://tmpalexts.github.io/penny/) — il desktop
  interattivo, con movimenti, audio e tre personaggi.
- [**Versione tascabile**](https://tmpalexts.github.io/penny/pocket.html) —
  più leggera e immediata, pensata per il telefono.

> La demo web è completamente statica: **non contatta API e non invia le
> risposte a nessun server**. Il video dimostrativo viene scaricato solo
> se decidi di guardarlo.

![Penny, Nina e Buddy insieme](penny/screenshots/tutti_insieme.png)

---

## ✨ Che cosa fanno

| | | |
|---|---|---|
| 🚶 **Vivono da soli** | Camminano, saltano, si voltano, si stiracchiano e ogni tanto fanno una sorpresa. |
| 🌅 **Seguono il ritmo del giorno** | Energia, sonno e attività cambiano con l'ora e con il carattere di ciascuno. |
| 🧠 **Non sono mai prevedibili** | Ritmo vitale, catena di Markov e memoria anti-ripetizione guidano le azioni. |
| 🦴 **Si muovono con naturalezza** | Nina e Buddy usano uno scheletro 2D con cinematica inversa sulle zampe. |
| 🎾 **Giocano con te** | Palla, biscotti, coccole, corsa, ballo e «segui il cursore». |
| 🖐️ **Puoi prenderli in braccio** | Trascinali delicatamente: penzolano, scalciando e poi tornano sul pavimento. |
| 💤 **Hanno bisogni e routine** | Energia e allegria cambiano; di notte dormono e puoi svegliarli con un tocco. |
| 💬 **Chiacchierano** | Sul desktop usano duck.ai senza account oppure la personalità locale offline. |
| 🎓 **Imparano a conoscerti** | Una domanda alla volta, con risposte cliccabili; il profilo resta sul dispositivo. |
| 🔊 **Hanno una voce** | Miagolii, fusa, abbaiare e un piccolo carillon, senza effetti sonori di terzi. |

Penny, Nina e Buddy sono **personaggi originali**, pensati per famiglie e
bambini: niente gergo tecnico nell'interfaccia, niente contenuti violenti
o pubblicitari.

---

## 🚀 Installazione sul computer

L'applicazione completa è per **Linux con ambiente grafico** (sviluppata e
provata su Ubuntu/Debian). Serve Python 3.10 o successivo.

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
| **Tasto destro** | Menù completo: palla, biscotto, sonno, curiosità, privacy e modelli. |

Le azioni del menù rapido — suggerimenti, battute, versi, ballo, pisolino,
palla, biscotto e «segui» — funzionano **anche senza internet**.

---

## 🔒 Privacy, davvero

Penny & Friends non contiene telemetria, pubblicità, tracciamento o
servizi di analisi.

### Nell'applicazione desktop

- Le **curiosità autonome** partono sempre da un elenco fisso e locale di
  richieste generiche. Non viene mai inviato ciò che scrivi, apri o fai.
- Ogni curiosità usa una conversazione nuova, senza il tuo profilo.
- La chat invia a duck.ai **soltanto i messaggi che scrivi nella chat**.
- Il profilo, i nomi, gli interessi e le risposte sono salvati localmente
  in `~/.local/share/penny/profile.json`.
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
├── penny/                     # applicazione desktop
│   ├── penny/
│   │   ├── app.py             # mondo multi-pet, chat, vassoio e menù
│   │   ├── behavior.py        # cervello Tamagotchi e azioni
│   │   ├── rhythm.py          # ritmo vitale, Markov, orologio biologico
│   │   ├── rig.py             # scheletro 2D e cinematica inversa
│   │   ├── profile.py         # profilo locale e domande graduali
│   │   ├── engine.py          # chat duck.ai + personalità offline
│   │   ├── duckai.py          # client non ufficiale, uso moderato
│   │   ├── curiosity.py       # curiosità da elenco fisso
│   │   ├── tips.py            # frasi, battute e suggerimenti
│   │   └── characters/        # Penny, Nina, Buddy e asset originali
│   ├── demo_server.py         # demo locale con profilo adattivo
│   ├── motion.html            # sorgente della demo animata
│   ├── demo.html              # sorgente della demo tascabile
│   ├── install.sh             # installer Ubuntu/Debian
│   └── requirements.txt
├── docs/                      # sito statico pubblicato su GitHub Pages
├── tools/build_site.py        # genera docs/ senza dipendenze obbligatorie
├── tests/                     # test di cuore, profilo, frasi e sito
├── pyproject.toml             # pacchetto Python e comando `penny`
└── LICENSE
```

Il **ritmo vitale** combina quattro ingredienti:

1. un seme temporale legato a personaggio, giorno, ora e blocco di minuti;
2. una curva circadiana diversa per gatto, cane e pennina;
3. una catena di Markov che rende naturali le sequenze di azioni;
4. una memoria che penalizza ripetizioni e percorsi già fatti.

Le zampe di Nina e Buddy non scivolano: la cinematica inversa pianta i
piedi nel mondo mentre il corpo si muove. La grafica resta interamente
raster, come nelle illustrazioni originali.

---

## 🧪 Sviluppo e test

I test del cuore non richiedono PySide6:

```bash
python3 -m unittest discover -s tests -v
```

Verifica anche la sintassi di tutti i moduli:

```bash
python3 -m py_compile penny/penny/*.py penny/penny/characters/*.py
(cd penny && python3 -m penny --version)
```

### Ricostruire il sito

```bash
python3 tools/build_site.py
```

La build è autonoma: usa solo la libreria standard. Se trova
ImageMagick (`convert`) ottimizza le immagini in WebP; in caso contrario
copia i PNG/JPEG originali. Gli audio WAV diventano mono 22 kHz per
ridurre il peso senza cambiare i personaggi.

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
La demo web sì. L'applicazione desktop è pensata per Linux; il supporto
ad altri sistemi è un possibile sviluppo futuro.

**Devo pagare o creare un account?**
No. La demo è libera e l'app funziona offline. duck.ai è un servizio
pubblico esterno usato senza account, con moderazione.

**Posso usarlo senza internet?**
Sì: movimenti, giochi, versi, battute, suggerimenti e personalità locale
funzionano offline. Solo la chat AI e le curiosità online richiedono rete.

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
4. esegui `python3 -m unittest discover -s tests -v`.

## ⚖️ Licenza

Codice e personaggi originali sono distribuiti con licenza
[MIT](LICENSE): puoi usarli, studiarli e modificarli, mantenendo
l'attribuzione. Il progetto è amatoriale, senza scopo di lucro.

---

Fatto con 🖊️🐱🐶 per tutti. **Buona compagnia!**