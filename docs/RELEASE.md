# Release, aggiornamenti e rollback

Questa procedura produce i pacchetti di Penny & Friends senza modificare
mesh o asset dei personaggi. La QA grafica su sistemi reali resta distinta
dal collaudo tecnico dei bundle.

## Artefatti

| Piattaforma | Artefatto | Note |
|---|---|---|
| Linux | `Penny-<versione>-linux-<arch>.tar.gz` | bundle più installer per utente con versioni affiancate |
| Windows | `Penny-Setup-<versione>-windows-<arch>.exe` | installer Inno Setup, senza privilegi di amministratore |
| Windows | `Penny-<versione>-windows-<arch>-portable.zip` | alternativa senza installazione |
| macOS | `Penny-<versione>-macos-<arch>.dmg` | app `Penny.app`, una build per architettura |
| Android | `Penny-<versione>-android-universal.apk` | app offline con WebView di sistema |
| Android | `Penny-<versione>-android-universal.aab` | pacchetto per la pubblicazione su store |
| Tutte | `Penny-<versione>-<target>-<arch>.sbom.cdx.json` | SBOM CycloneDX del target |
| Tutte | `SHA256SUMS`, `release-manifest.json` | verifica, componenti e informazioni per aggiornamenti/rollback |

La build macOS non viene etichettata “universal” se non lo è davvero:
`x86_64` e `arm64` sono artefatti distinti. Android usa invece la demo web
indipendente dall'architettura e il WebView già presente sul dispositivo.

## Build desktop

Servono Python 3.11, le dipendenze bloccate e una macchina del sistema
operativo di destinazione. PyInstaller non effettua cross-compilazione.
Su Linux servono anche le librerie grafiche di sistema usate da Qt e,
per la melodia, quelle multimediali; su una macchina di sviluppo Ubuntu:

```bash
sudo apt install libgl1 libegl1 libxkbcommon0 libdbus-1-3 \
  libxcb-cursor0 libva2 libva-drm2 libpulse0

python3 -m venv .venv-release
. .venv-release/bin/activate
python -m pip install --require-hashes \
  -r packaging/requirements-desktop.lock
python -m pip install --no-deps -e .
python tools/build_desktop.py --target linux --clean
```

Su Windows e macOS si usa rispettivamente `--target windows` e
`--target macos`. Senza Inno Setup o senza gli strumenti Apple viene
comunque creato il bundle; il passaggio mancante viene segnalato nel log.
Per una build di prova senza installer:

```bash
python tools/build_desktop.py --skip-installer
```

Ogni build esegue `--version` e `--self-test` sul bundle appena creato. Il
secondo controllo verifica Qt, QuickJS, html5lib, import dell'applicazione
e asset essenziali. QtMultimedia produce un avviso dove il sistema non
offre i codec: l'app resta utilizzabile in silenzio. Per rendere il
controllo audio obbligatorio:

```bash
python tools/build_desktop.py --require-audio
```

Gli SBOM desktop elencano CPython, le dipendenze Python e Qt. I file di
licenza si trovano sia nella cartella `licenses/` del bundle sia, su
macOS, in `Penny.app/Contents/Resources/licenses/`.

## Build Android

Il progetto non duplica i file della demo: Gradle copia `docs/` negli
asset durante la build tramite `tools/sync_android_assets.py`.

Servono JDK 17, Android SDK 35, build-tools 35.0.0 e Gradle 8.9, oppure
un wrapper Gradle aggiunto in `android/`.

```bash
python tools/build_android.py --version 1.0.0 --clean
# oppure direttamente:
PYTHON=python3 gradle -p android \
  -PpennyVersion=1.0.0 \
  -PpennyVersionCode=10000 \
  :app:assembleRelease :app:bundleRelease
```

Gli output dello script sono in `dist/android/`. Il `versionCode` viene
ricavato dalla versione semantica (`1.2.3` → `10203`) e può essere
sovrascritto con `--version-code`. Una release pubblica deve avere un
codice sempre maggiore della precedente.

La build non dichiara il permesso Internet, disattiva il backup cloud e
apre i collegamenti esterni nel browser solo dopo un tocco. L'app usa la
demo offline: non include la chat duck.ai del client desktop e non
incorpora PySide6 o Chromium.

### Firma Android opzionale in sviluppo

Se queste variabili sono presenti, Gradle firma APK e AAB:

- `PENNY_ANDROID_KEYSTORE`: percorso del file `.jks` o `.p12`;
- `PENNY_ANDROID_STORE_PASSWORD`;
- `PENNY_ANDROID_KEY_ALIAS`;
- `PENNY_ANDROID_KEY_PASSWORD`.

Senza keystore il pacchetto di release resta non firmato e non va
pubblicato. Con `PENNY_REQUIRE_SIGNING=1` lo script fallisce se mancano
le credenziali e verifica l'APK con `apksigner` e l'AAB con `jarsigner`.

## Firma e notarizzazione desktop

La firma non è obbligatoria per lo sviluppo, ma lo è per una distribuzione
pubblica senza avvisi di sicurezza. `PENNY_REQUIRE_SIGNING=1` trasforma
ogni firma mancante in un errore di build.

### Windows

`build_desktop.py` firma eseguibili, DLL e moduli Python nativi del bundle
e, se disponibile, l'installer Inno Setup. Servono `signtool`, normalmente
nel Windows SDK, e:

- `WINDOWS_CERT_PATH`: certificato `.pfx`;
- `WINDOWS_CERT_PASSWORD`: password del certificato.

Il timestamp SHA-256 mantiene valida la firma dopo la scadenza del
certificato. I log oscurano la password. Con firma obbligatoria viene
eseguito anche `signtool verify /pa`.

### macOS

Variabili supportate:

- `PENNY_MAC_SIGN_IDENTITY`: identità “Developer ID Application”;
- `APPLE_ID`, `APPLE_TEAM_ID`, `APPLE_APP_PASSWORD`: notarizzazione;
- `PENNY_MAC_NOTARIZE=1`: richiede che la notarizzazione riesca.

Il workflow importa il certificato `.p12` da `MACOS_CERT_P12_BASE64` con
`MACOS_CERT_PASSWORD` e `MACOS_KEYCHAIN_PASSWORD`. L'app viene firmata con
hardened runtime, verificata, inserita nel DMG, firmata e notarizzata.
Se manca un'identità il DMG viene creato ma chiaramente segnalato come
non firmato; con `PENNY_REQUIRE_SIGNING=1` la build invece fallisce.

## SBOM e licenze

Lo SBOM CycloneDX 1.5 si genera anche separatamente:

```bash
python tools/generate_sbom.py --target linux --arch x86_64 \
  --output dist/sbom.cdx.json
python tools/generate_sbom.py --target android --arch universal \
  --extra-components packaging/sbom_android_components.json \
  --output dist/android-sbom.cdx.json
```

Il target Android non elenca CPython o PySide6, perché non li contiene.
I bundle desktop includono i testi di licenza di CPython, Qt/PySide6,
QuickJS e delle altre dipendenze, oltre a `THIRD_PARTY_NOTICES.md`.
Le librerie Qt restano dinamiche e sostituibili; non vengono applicati
vincoli che impediscano relink o sostituzione secondo la LGPL.

## Verifica degli artefatti

```bash
sha256sum -c SHA256SUMS
python - <<'PY'
import json
m = json.load(open("release-manifest.json", encoding="utf-8"))
for asset in m["assets"]:
    print(asset["platform"], asset["arch"], asset["name"], asset["sha256"])
PY
```

`SHA256SUMS` copre anche il manifest. I checksum intermedi prodotti dai
singoli job non vengono ricaricati nella release: quello finale è
l'unico riferimento.

## Aggiornamenti

Non ci sono aggiornamenti automatici silenziosi, telemetria o controlli in
background. L'utente scarica consapevolmente un artefatto dalla pagina
GitHub Releases e verifica il checksum. Il manifest
`release-manifest.json` contiene URL, dimensioni, SHA-256, piattaforma,
architettura e versione precedente; è predisposto per un futuro pulsante
manuale “Controlla aggiornamenti”, ma non viene contattato alcun server
finché l'utente non lo richiede.

Le installazioni non cancellano il profilo, i ricordi o le preferenze.

## Rollback

- **Linux**: l'installer conserva le versioni affiancate.
  ```bash
  ./install.sh --list-versions
  ./install.sh --rollback
  ```
  Il collegamento `current` torna alla versione precedente; `--uninstall`
  rimuove soltanto l'applicazione.
- **Windows e macOS**: reinstallare l'installer/DMG della versione
  precedente sopra quella corrente. I dati utente restano nelle cartelle
  di sistema dedicate.
- **Android**: conservare l'APK precedente; Android può rifiutare un
  downgrade se il `versionCode` è inferiore o se la firma non coincide.
  In quel caso usare una build di emergenza con `versionCode` maggiore e
  lo stesso contenuto della versione stabile precedente.

La compatibilità dei dati va verificata nella QA di release: un rollback
del solo eseguibile non annulla eventuali migrazioni future del profilo.

## Rilascio da CI

Il workflow `.github/workflows/release.yml` si attiva su tag `v*` oppure
manualmente. Su un tag:

1. verifica che il tag coincida con `penny/penny/__init__.py`;
2. esegue test, smoke test dei bundle e build per Linux, Windows, macOS
   Intel, macOS Apple Silicon e Android;
3. richiede firme Windows/macOS/Android e notarizzazione Apple;
4. genera SBOM, manifest e `SHA256SUMS`;
5. pubblica una GitHub Release con gli artefatti.

Su esecuzione manuale gli artefatti restano artifact del workflow e non
vengono pubblicati. Possono essere non firmati e non vanno distribuiti.

Secret usati dal workflow:

| Piattaforma | Secret |
|---|---|
| Windows | `WINDOWS_CERT_PFX_BASE64`, `WINDOWS_CERT_PASSWORD` |
| macOS | `MACOS_CERT_P12_BASE64`, `MACOS_CERT_PASSWORD`, `MACOS_KEYCHAIN_PASSWORD`, `MACOS_SIGN_IDENTITY`, `APPLE_ID`, `APPLE_TEAM_ID`, `APPLE_APP_PASSWORD` |
| Android | `PENNY_ANDROID_KEYSTORE_BASE64`, `PENNY_ANDROID_STORE_PASSWORD`, `PENNY_ANDROID_KEY_ALIAS`, `PENNY_ANDROID_KEY_PASSWORD` |

Prima di creare il tag verificare inoltre che:

1. i test Qt siano verdi e la QA sui sistemi grafici reali sia conclusa;
2. `requirements-desktop.lock` sia aggiornato;
3. gli asset originali siano presenti nella wheel, nei bundle e negli SBOM;
4. il `versionCode` Android sia maggiore della release precedente;
5. firme e notarizzazione siano configurate; i checksum da soli non
   sostituiscono la firma del sistema operativo.