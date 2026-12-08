# Componenti di terze parti

Penny & Friends è distribuito con i componenti elencati qui sotto. Le
licenze complete dei pacchetti Python e dei componenti nativi sono copiate
nel bundle sotto `licenses/`; questo file è una guida, non li sostituisce.

| Componente | Uso | Licenza |
|---|---|---|
| CPython | Runtime dei bundle desktop | PSF-2.0 |
| Qt / PySide6 / Shiboken6 | Finestre, grafica, rete e multimedialità | LGPL-3.0-only, oppure GPL-2.0-only / GPL-3.0-only secondo l'offerta Qt |
| QuickJS, motore JavaScript | Verifica locale della chat desktop | MIT, Fabrice Bellard e Charlie Gordon |
| quickjs, binding Python | Integrazione del motore QuickJS | MIT |
| html5lib, webencodings, six | Elaborazione HTML della chat | MIT / BSD-3-Clause / MIT |
| OpenSSL, libffi, zlib, bzip2, expat | Librerie native del runtime Python | Apache-2.0 / MIT-like / zlib / BSD-like / MIT-like |
| PyInstaller | Creazione del bundle, non libreria dell'app | GPL con eccezione per i programmi congelati |
| AndroidX WebKit e AndroidX Core | `WebViewAssetLoader`, solo nel pacchetto Android | Apache-2.0 |

## Qt e PySide6

I bundle usano librerie Qt condivise nella cartella dell'applicazione.
Non sono stati applicati vincoli che impediscano la sostituzione o il
relink delle librerie Qt. I testi della LGPL-3.0 e della GPL-3.0 sono
inclusi in `licenses/LGPL-3.0.txt` e `licenses/GPL-3.0.txt`; eventuali
licenze presenti nei pacchetti PySide6 sono copiate nelle rispettive
sottocartelle.

Il codice sorgente completo di Penny & Friends è disponibile nel repository
indicato nel file `LEGGIMI.md`.

## QuickJS

Il motore QuickJS incluso nel binding è distribuito con licenza MIT da
Fabrice Bellard e Charlie Gordon; il testo è in
`licenses/quickjs-engine-MIT.txt`. Il binding Python `quickjs` è un
progetto separato e la sua licenza è conservata in
`licenses/quickjs-MIT.txt` e nella relativa sottocartella.

## Android

L'app Android non incorpora PySide6: usa una WebView di sistema e la demo
statica già presente nel progetto. Non contiene Chromium, non richiede il
permesso Internet e non ha dipendenze pubblicitarie o di analytics.
AndroidX WebKit è la dipendenza runtime diretta; AndroidX Core è dichiarato
esplicitamente per mantenere deterministica la versione. Le licenze
Apache-2.0 sono incluse nei metadati Gradle e nella documentazione della
release.

## Risorse grafiche e audio

Personaggi, mesh, texture, sprite, melodie e icone applicative sono risorse
originali del progetto. La demo web non carica script, font, immagini o
audio da CDN. I file di `docs/assets` provengono dalle risorse del gioco e
sono soggetti alla licenza MIT del progetto salvo diversa indicazione nel
repository.