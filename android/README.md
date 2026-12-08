# Penny & Friends per Android

## Scelta architetturale

Questa prima versione Android è un contenitore nativo minimo della demo
web già esistente. Non porta l'applicazione desktop PySide6 su Android:
le finestre desktop, il tray, l'avvio automatico, l'istanza singola e la
chat duck.ai non sono disponibili. La scelta mantiene l'APK piccolo,
offline e senza un runtime Python o Chromium incorporato.

La WebView è quella fornita e aggiornata dal dispositivo. La demo viene
servita da `WebViewAssetLoader` all'origine fittizia
`https://appassets.androidplatform.net/assets/penny/index.html`:

- nessun permesso `INTERNET`;
- nessun accesso `file://` o `content://`;
- JavaScript necessario alla demo e DOM storage locale;
- nessun accesso universale da origini `file://`;
- contenuti misti bloccati;
- link esterni aperti nel browser soltanto dopo una navigazione esplicita;
- backup cloud e trasferimento dati disattivati.

## Build

Servono JDK 17, Android SDK 35, build-tools 35.0.0 e Gradle 8.9, oppure un
wrapper Gradle. Dalla radice del repository:

```bash
python tools/build_android.py --version 1.0.0 --clean
```

Lo script invoca `assembleRelease` e `bundleRelease`, verifica le firme
quando richieste e raccoglie APK, AAB, SBOM e checksum in `dist/android/`.
Le dipendenze Android dirette sono fissate a versioni esatte; il build
Gradle rifiuta versioni dinamiche (`+`) e risoluzioni non riproducibili.

Per firmare una build locale si impostano `PENNY_ANDROID_KEYSTORE`,
`PENNY_ANDROID_STORE_PASSWORD`, `PENNY_ANDROID_KEY_ALIAS` e
`PENNY_ANDROID_KEY_PASSWORD`. Senza queste variabili il pacchetto è una
build di prova non firmata.

## QA richiesta

Su dispositivo reale restano da verificare: rendering della demo,
orientamento, tastiera e accessibilità, audio dopo gesto esplicito,
comportamento del pulsante Indietro, collegamenti esterni, aggiornamento,
downgrade, ripristino dopo rotazione e assenza di traffico di rete.