# Contribuire a Penny & Friends

Grazie per voler migliorare Penny, Nina e Buddy. Il progetto privilegia
semplicità, privacy, accessibilità e un tono adatto anche alle famiglie:
una funzionalità non è completa se rende il progetto più invasivo o
difficile da capire.

## Prima di iniziare

- cerca una issue esistente o aprine una per descrivere il problema;
- per modifiche grandi, concorda prima l'approccio con i manutentori;
- mantieni le pull request piccole e concentrate su un solo obiettivo;
- non aggiungere account, telemetria, pubblicità o dipendenze superflue;
- non inserire segreti, dati personali o contenuti di terzi senza una
  licenza compatibile e un'attribuzione chiara.

## Ambiente di sviluppo

Servono Python 3.10 o successivo e Git. Node.js 22 è consigliato per gli
smoke test JavaScript; l'app desktop richiede inoltre Linux con ambiente
grafico e Qt.

```bash
git clone https://github.com/tmpalexts/penny.git
cd penny
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
pre-commit install
```

`requirements.lock` fotografa l'ambiente completo di runtime e sviluppo.
Per riprodurlo senza installare il progetto in modalità modificabile:

```bash
python -m pip install -r requirements.lock
```

La CI usa invece `requirements-ci.lock`, più leggero e verificato con
hash. Quando cambiano le dipendenze, aggiorna i lock con `pip-compile`
e verifica sia i test sia il pacchetto.

## Verifiche locali

```bash
# suite completa, inclusi gli smoke test Node disponibili
python -m pytest

# lint e formattazione
python -m ruff check penny tests tools
python -m ruff format --check penny tests tools

# sito statico e pacchetto
python tools/build_site.py --no-optimize
python -m compileall -q penny/penny tools
python -m build
```

Su una copia appena clonata, ricostruisci `docs/` prima dei test del sito.
La suite normale non contatta duck.ai.

### Verifica duck.ai opzionale

Il test locale con server finto controlla HTTP, sfida JavaScript, payload,
streaming e due turni:

```bash
python -m unittest tests.test_duckai_e2e_local -v
```

La conversazione reale richiede rete idonea, consenso esplicito e può
essere limitata dal servizio:

```bash
PENNY_DUCKAI_LIVE=1 python -m unittest tests.test_duckai_live -v
```

Non usare mai dati personali in questi test. Una risposta locale non deve
mai essere presentata come una risposta ricevuta da duck.ai.

## Stile e qualità

- Python 3.10+, type hint dove aiutano e docstring per le API pubbliche.
- Ruff gestisce lint, import e formattazione; i pre-commit hook applicano
  le correzioni ai file modificati.
- La CI verifica il lint sull'intero progetto e la formattazione dei file
  Python cambiati, così l'adozione resta graduale senza bloccare il lavoro.
- Niente `except` silenziosi che nascondono errori rilevanti.
- I test devono verificare comportamento osservabile, non soltanto la
  presenza di una stringa nel codice.
- Per la UI servono anche una schermata o un breve video: i test automatici
  non dimostrano da soli la qualità visiva.

## Regole per personaggi e asset 3D

- Gli sprite originali in `penny/assets_src/` sono sorgenti, non output.
- Non sovrascrivere mai `buddy_dangle` o `nina_dangle` con rendering
  generati dal modello: il sollevamento deve usare le tavole originali.
- Il risultato 3D deve restare una mesh continua con UV, texture e
  deformazione scheletrica, non una tavola applicata a un solido.
- Preserva espressione, occhi, muso e pelo; niente fallback procedurali
  nudi quando esiste la texture prevista.
- La presa per la collottola è un punto dello scheletro e deve restare
  sotto il cursore durante il sollevamento.
- Le build non devono modificare gli originali; scrivi gli artefatti in
  `docs/` o in una cartella temporanea.

## Pull request

1. Crea un branch dalla base aggiornata.
2. Fai commit leggibili, con un messaggio che spieghi l'intento.
3. Esegui test, lint e build pertinenti.
4. Compila il template della pull request e allega evidenze visive se
   cambia l'aspetto o il movimento.
5. Non includere `docs/` generato, cache, ambienti virtuali o file di
   ricerca non necessari, salvo quando gli asset pubblicati fanno parte
   della modifica.

## Sicurezza e condotta

Le vulnerabilità vanno segnalate privatamente secondo
[SECURITY.md](SECURITY.md). Le interazioni nella comunità seguono il
[Codice di condotta](CODE_OF_CONDUCT.md).

Contribuendo accetti che il tuo contributo sia distribuito con la
licenza MIT del progetto.