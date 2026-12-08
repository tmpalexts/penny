# Politica di sicurezza

## Versioni supportate

| Versione | Supporto |
| --- | --- |
| 1.0.x | Correzioni di sicurezza |
| precedenti | Non supportate |

## Segnalare una vulnerabilità

**Non aprire una issue pubblica per una vulnerabilità.** Usa il canale
privato di GitHub:

1. apri <https://github.com/tmpalexts/penny/security/advisories/new>;
2. descrivi il problema, l'impatto e i passi minimi per riprodurlo;
3. indica versione o commit, sistema operativo e configurazione;
4. allega una prova solo se necessaria, rimuovendo dati personali.

Se il modulo non è disponibile, apri una issue chiedendo soltanto un
contatto privato, senza dettagli tecnici o dati sensibili.

Le segnalazioni vengono valutate con impegno, ma il progetto non offre
un programma di ricompense né garantisce tempi di risposta o correzione.

## Ambito

Sono pertinenti, per esempio:

- esecuzione involontaria di codice o comandi;
- accesso o modifica non autorizzati ai dati locali;
- esposizione di contenuti privati verso servizi esterni;
- problemi nel trattamento delle risposte di duck.ai;
- vulnerabilità nelle dipendenze che abbiano un impatto concreto
  sull'applicazione o sulla demo.

Non sono normalmente vulnerabilità i limiti del servizio duck.ai non
ufficiale, il rate limiting o un semplice arresto dovuto a una rete non
disponibile. Vanno comunque segnalati come problemi funzionali.

## Note sul modello di dati

- La demo pubblica è statica e non invia messaggi a servizi esterni.
- Nell'app desktop, profilo, nomi e momenti personali restano locali;
  la chat online riceve soltanto il contesto previsto dal codice.
- La modalità famiglia forza le risposte locali.
- I file locali non sono una cassaforte cifrata: la protezione
  dell'account di sistema resta importante.
- Il client duck.ai è non ufficiale e va usato con moderazione;
  un cambiamento del servizio non deve mai far passare una risposta
  locale per una risposta online.

## Buone pratiche per i contributori

- non inserire segreti, token o dati personali nel repository;
- non aggiungere telemetria o destinazioni di rete non documentate;
- mantieni le dipendenze minime e aggiornate;
- non disattivare controlli TLS o validazioni per “far funzionare” un test;
- segnala in privato anche una divulgazione accidentale di credenziali.