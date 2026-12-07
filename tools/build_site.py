#!/usr/bin/env python3
"""Costruisce la versione web statica di Penny & Friends.

Sorgenti:  penny/motion.html e penny/demo.html
Uscita:    docs/ (pronta per GitHub Pages)

La demo principale non contiene più immagini/audio in base64: gli sprite
vengono copiati in docs/assets come PNG e i WAV ricampionati a 22 kHz.
Ritratti e scene sono nuove rese dei modelli 3D peluche, salvate in JPEG.
Niente WebP: anche in modalità lossless Chrome/Skia può ricampionare in modo
diverso i bordi semitrasparenti. La pagina risultante non effettua alcuna
richiesta a server o API esterne.

Uso:
    python3 tools/build_site.py
    python3 tools/build_site.py --no-optimize
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOTION = ROOT / "penny" / "motion.html"
RIG3D = ROOT / "penny" / "rig3d.js"
DEMO = ROOT / "penny" / "demo.html"
ASSET_SRC = ROOT / "penny" / "penny" / "characters" / "assets"
OUT = ROOT / "docs"

DATA_URI = re.compile(r"data:([^;\"')]+);base64,([^\"')]+)")


def optimize_image(src: Path, dest: Path, enabled: bool) -> Path:
    """Converte in WebP senza perdere i colori delle tavole pixel-art.

    Il WebP lossy creava aloni e cambiava le tinte piatte degli sprite: per
    questi asset la fedeltà visiva conta più della massima compressione.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    if enabled and shutil.which("convert"):
        command = ["convert", str(src), "-strip"]
        if dest.suffix.lower() == ".webp":
            command += [
                "-define",
                "webp:lossless=true",
                "-quality",
                "100",
            ]
        else:
            command += ["-quality", "82"]
        command.append(str(dest))
        try:
            subprocess.run(
                command,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
            )
            return dest
        except (OSError, subprocess.SubprocessError):
            pass
    fallback = dest.with_suffix(src.suffix.lower())
    shutil.copyfile(src, fallback)
    return fallback


def optimize_wav(src: Path, dest: Path, enabled: bool) -> None:
    """I versi restano WAV PCM, ma mono 22 kHz: metà byte, stessa allegria."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not enabled:
        shutil.copyfile(src, dest)
        return
    try:
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            import audioop  # rimosso in Python 3.13: fallback alla copia

        with wave.open(str(src), "rb") as inp:
            channels = inp.getnchannels()
            width = inp.getsampwidth()
            rate = inp.getframerate()
            frames = inp.readframes(inp.getnframes())
        if rate > 22050:
            frames, _ = audioop.ratecv(frames, width, channels, rate, 22050, None)
            rate = 22050
        with wave.open(str(dest), "wb") as out:
            out.setnchannels(channels)
            out.setsampwidth(width)
            out.setframerate(rate)
            out.writeframes(frames)
    except (ImportError, OSError, EOFError, wave.Error):
        shutil.copyfile(src, dest)


def asset_names(text: str, name: str) -> list[str]:
    """Legge sia il vecchio formato base64 sia il nuovo elenco di nomi."""
    embedded = re.search(rf"const {name} = \{{(.*?)\}};", text, re.S)
    if embedded:
        found = re.findall(r'["\']([a-z0-9_]+)["\']\s*:', embedded.group(1))
        if found:
            return found
    listed = re.search(rf"const {name} = Object\.fromEntries\(\s*(\[.*?\])\s*\.map", text, re.S)
    if listed:
        return json.loads(listed.group(1))
    raise SystemExit(f"Costante {name} non trovata")


def replace_asset_assignment(text: str, name: str, replacement: str) -> str:
    patterns = [
        rf"const {name} = \{{.*?\}};",
        rf"const {name} = Object\.fromEntries\(.*?\);",
    ]
    for pattern in patterns:
        if re.search(pattern, text, re.S):
            return re.sub(pattern, lambda _m: replacement, text, count=1, flags=re.S)
    raise SystemExit(f"Assegnazione {name} non trovata")


def build_motion(optimize: bool) -> None:
    text = MOTION.read_text(encoding="utf-8")
    marker = "/*__RIG3D_MODEL__*/"
    if marker not in text:
        raise SystemExit("Segnaposto del modello 3D non trovato")
    text = text.replace(marker, RIG3D.read_text(encoding="utf-8"), 1)
    sprite_names = asset_names(text, "SPRITE_DATA")
    audio_names = asset_names(text, "AUDIO_DATA")
    # Niente WebP per gli sprite: Chrome/Skia ricampiona in modo diverso
    # i colori premoltiplicati dei bordi alfa e rovina la pixel-art, anche
    # quando il file VP8L è dichiarato lossless. Copiamo i PNG sorgente.
    ext = ".png"
    for name in sprite_names:
        src = ASSET_SRC / f"{name}.png"
        if not src.exists():
            raise SystemExit(f"Asset mancante: {src}")
        dest = OUT / "assets" / "sprites" / f"{name}{ext}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
    sounds_dir = OUT / "assets" / "sounds"
    sounds_dir.mkdir(parents=True, exist_ok=True)
    for name in audio_names:
        src = ASSET_SRC / f"{name}.wav"
        if not src.exists():
            raise SystemExit(f"Audio mancante: {src}")
        optimize_wav(src, sounds_dir / f"{name}.wav", optimize)
    # I vecchi campanelli/registrazioni non devono restare nella build.
    for old in sounds_dir.glob("*.wav"):
        if old.stem not in audio_names:
            old.unlink()

    text = replace_asset_assignment(
        text,
        "SPRITE_DATA",
        "const SPRITE_DATA = Object.fromEntries(\n"
        f"  {json.dumps(sprite_names)}.map(n => [n, `assets/sprites/${{n}}{ext}`]))",
    )
    text = replace_asset_assignment(
        text,
        "AUDIO_DATA",
        "const AUDIO_DATA = Object.fromEntries(\n"
        f"  {json.dumps(audio_names)}.map(n => [n, `assets/sounds/${{n}}.wav`]))",
    )
    # Le costanti ASSET_BASE/SPRITE_EXT non servono nella build statica.
    text = re.sub(
        r"const ASSET_BASE = window\.PENNY_ASSET_BASE \|\|.*?\n"
        r"  \(location\.protocol === \"file:\" \? \"penny/characters/assets\" : \"/assets\"\);\n"
        r"const SPRITE_EXT = window\.PENNY_SPRITE_EXT \|\| \"\.png\";\n",
        "",
        text,
        count=1,
        flags=re.S,
    )
    # Pelli originali dei peluche applicate alle mesh volumetriche: il
    # renderer non incorpora tavole ritagliate né pelli 2D per singolo osso.
    texture_dir = OUT / "assets" / "textures"
    texture_dir.mkdir(parents=True, exist_ok=True)
    models_dir = ASSET_SRC / "models3d"
    if not (ROOT / "penny" / "rig3d_assets.js").exists():
        raise SystemExit("Bundle 3D mancante: esegui tools/build_plush3d.py")
    for path in models_dir.glob("*.png"):
        shutil.copyfile(path, texture_dir / path.name)
    # Su Pages i bundle sono separati per personaggio e caricati lazy:
    # la pagina iniziale non deve scaricare i dati dei tre pet. Il bundle
    # completo resta soltanto nella sorgente per test e strumenti locali.
    # Una build precedente poteva contenere il bundle completo: non deve
    # restare pubblicato insieme ai tre caricamenti lazy.
    full_bundle = OUT / "rig3d_assets.js"
    if full_bundle.exists():
        full_bundle.unlink()
    for who in ("nina", "buddy", "penny"):
        bundle = ROOT / "penny" / f"rig3d_assets_{who}.js"
        if not bundle.exists():
            raise SystemExit(f"Bundle 3D mancante: {bundle.name}")
        shutil.copyfile(bundle, OUT / bundle.name)
    texture_pattern = (
        r"const RIG_TEXTURE_BASE = window\.PENNY_RIG3D_TEXTURE_BASE \|\| ASSET_BASE;\n"
        r"const RIG_TEXTURE_BASES = window\.PENNY_RIG3D_TEXTURE_BASES \|\| \[\n"
        r"  RIG_TEXTURE_BASE, ASSET_BASE \+ \"/models3d\", ASSET_BASE \+ \"/textures\"\n"
        r"\];"
    )
    replacement = (
        'const RIG_TEXTURE_BASE = "assets/textures";\nconst RIG_TEXTURE_BASES = [RIG_TEXTURE_BASE];'
    )
    text, replacements = re.subn(texture_pattern, replacement, text, count=1)
    if replacements != 1:
        raise SystemExit("Configurazione texture 3D non trovata nella demo")
    # Il motore è già incorporato nella pagina statica: il piccolo loader
    # serve soltanto quando si apre direttamente penny/motion.html.
    text = re.sub(
        r"<script>\n// Apertura diretta del file sorgente:.*?</script>\n",
        "",
        text,
        count=1,
        flags=re.S,
    )
    text = text.replace('<html lang="it">', '<html lang="it" data-static="true">')
    text = text.replace(
        "<title>Penny &amp; Friends — come appare installato</title>",
        "<title>Penny &amp; Friends — gioca nel browser</title>\n"
        '<meta name="description" content="Penny, Nina e Buddy: tre amici originali '
        'da coccolare nel browser. Nessuna installazione, nessun account, zero dati inviati.">\n'
        '<meta name="theme-color" content="#2b3a5c">\n'
        '<meta property="og:title" content="Penny &amp; Friends">\n'
        '<meta property="og:description" content="Coccole, giochi e pisolini con '
        'Penny, Nina e Buddy. Funziona anche senza internet.">\n'
        '<meta property="og:type" content="website">',
    )
    # Nella build statica il profilo resta nel browser e può essere cancellato.
    if 'onclick="resetOffline()"' not in text:
        text = text.replace(
            "<button onclick=\"hide('trainPanel')\">Chiudi</button>",
            '<button onclick="resetOffline()">🗑 Dimentica i dati</button>\n'
            "      <button onclick=\"hide('trainPanel')\">Chiudi</button>",
        )
    text = text.replace(
        "<button class=\"task\" onclick=\"window.open('/','_blank')\">🧠 Profilo &amp; AI</button>",
        '<button class="task" onclick="location.href=\'pocket.html\'">📱 Versione tascabile</button>',
    )
    text = text.replace(
        "⚠️ <b>Modalità offline</b> (profilo locale).",
        "🔒 <b>Demo offline</b>: nomi e risposte restano in questo browser.",
    )
    nav_css = """
  #webnav { position: fixed; z-index: 100; top: 12px; right: 14px; display: flex;
    gap: 8px; align-items: center; font: 600 13px system-ui, sans-serif; }
  #webnav a { color: #fff; text-decoration: none; padding: 8px 12px; border-radius: 999px;
    background: rgba(15,22,38,.58); border: 1px solid rgba(255,255,255,.24);
    backdrop-filter: blur(8px); }
  #webnav a:hover { background: rgba(15,22,38,.82); }
  @media (max-width: 760px) { #webnav { top: 8px; right: 8px; }
    #webnav a { padding: 7px 9px; font-size: 12px; } }
"""
    text = text.replace("</style>", nav_css + "</style>", 1)
    text = text.replace(
        "<body>",
        '<body>\n<nav id="webnav" aria-label="Navigazione demo">'
        '<a href="pocket.html">📱 Tascabile</a>'
        '<a href="https://github.com/tmpalexts/penny#readme" '
        'target="_blank" rel="noopener">ℹ️ Progetto</a></nav>',
        1,
    )
    (OUT / "index.html").write_text(text, encoding="utf-8")


def build_pocket(optimize: bool) -> None:
    text = DEMO.read_text(encoding="utf-8")
    match = re.search(r"var PORTRAITS = (\{.*?\});", text, re.S)
    if not match:
        raise SystemExit("PORTRAITS non trovato nella demo tascabile")
    portraits = json.loads(match.group(1))
    # JPEG opaco: niente WebP per nessuna immagine del sito.
    ext = ".jpg"
    mapping: dict[str, dict[str, str]] = {}
    for pet, moods in portraits.items():
        mapping[pet] = {}
        for mood, uri in moods.items():
            parsed = DATA_URI.fullmatch(uri)
            if not parsed:
                raise SystemExit(f"Ritratto non valido: {pet}/{mood}")
            raw = base64.b64decode(parsed.group(2))
            src = OUT / ".tmp_portrait.jpg"
            src.write_bytes(raw)
            dest = OUT / "assets" / "portraits" / f"{pet}_{mood}{ext}"
            actual = optimize_image(src, dest, optimize)
            src.unlink()
            mapping[pet][mood] = f"assets/portraits/{actual.name}"
    text = re.sub(
        r"var PORTRAITS = \{.*?\};",
        "var PORTRAITS = " + json.dumps(mapping, ensure_ascii=False) + ";",
        text,
        count=1,
        flags=re.S,
    )

    # Dopo PORTRAITS restano: hero, video e quattro schermate.
    image_no = 0
    hero_rel = ""

    def replace_uri(m: re.Match) -> str:
        nonlocal image_no, hero_rel
        mime, payload = m.group(1), m.group(2)
        raw = base64.b64decode(payload)
        if mime == "video/mp4":
            dest = OUT / "assets" / "penny-demo.mp4"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
            return "assets/penny-demo.mp4"
        image_no += 1
        name = "hero" if image_no == 1 else f"shot-{image_no - 1}"
        src = OUT / f".tmp_{name}.jpg"
        src.write_bytes(raw)
        dest = OUT / "assets" / "portraits" / f"{name}{ext}"
        actual = optimize_image(src, dest, optimize)
        src.unlink()
        rel = f"assets/portraits/{actual.name}"
        if image_no == 1:
            hero_rel = rel
        return rel

    text = DATA_URI.sub(replace_uri, text)
    text = text.replace('<html lang="it">', '<html lang="it">')
    text = text.replace(
        "<title>Penny &amp; Friends — Demo interattiva</title>",
        "<title>Penny &amp; Friends — demo tascabile</title>\n"
        '<meta name="description" content="Penny, Nina e Buddy sul tuo telefono: '
        'umori, chat e suggerimenti. Tutto locale, senza account.">\n'
        '<meta name="theme-color" content="#1a1f30">',
    )
    text = text.replace(
        '<video class="demo-gif" src="assets/penny-demo.mp4" autoplay loop muted playsinline></video>',
        '<video class="demo-gif" src="assets/penny-demo.mp4" controls loop muted '
        f'playsinline preload="none" poster="{hero_rel}"></video>',
    )
    nav = (
        '<nav style="display:flex;justify-content:space-between;gap:10px;'
        'font-size:13px;font-weight:700;margin-bottom:18px">'
        '<a style="color:#a9b4ff" href="index.html">← Versione animata</a>'
        '<a style="color:#a9b4ff" href="https://github.com/tmpalexts/penny#readme" '
        'target="_blank" rel="noopener">Codice e installazione ↗</a></nav>'
    )
    text = text.replace('<div class="wrap">', '<div class="wrap">\n' + nav, 1)
    (OUT / "pocket.html").write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-optimize", action="store_true", help="copia gli asset senza convertirli"
    )
    args = parser.parse_args()

    cname = OUT / "CNAME"
    saved_cname = cname.read_text(encoding="utf-8") if cname.exists() else None
    # Ritratti e scene sono generati dal motore 3D e versionati: in CI o in
    # un ambiente senza Qt/NumPy restano quelli già verificati, invece di
    # far fallire l'intera build statica o tornare alle vecchie tavole.
    media_dir = OUT / "assets" / "portraits"
    saved_media = (
        {path.name: path.read_bytes() for path in media_dir.glob("*") if path.is_file()}
        if media_dir.is_dir()
        else {}
    )
    # Documentazione di release e note manuali vivono accanto al sito
    # generato: non vanno cancellate a ogni rebuild.
    saved_markdown = (
        {path.name: path.read_bytes() for path in OUT.glob("*.md") if path.is_file()}
        if OUT.exists()
        else {}
    )
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "assets").mkdir(parents=True)
    if saved_cname:
        cname.write_text(saved_cname, encoding="utf-8")
    for name, content in saved_markdown.items():
        (OUT / name).write_bytes(content)
    (OUT / ".nojekyll").write_text("", encoding="utf-8")

    build_motion(not args.no_optimize)
    build_pocket(not args.no_optimize)
    # Ritratti, hero e schermate sono nuove rese dei modelli 3D, non le
    # vecchie tavole incorporate nella demo tascabile. Se gli strumenti di
    # rendering non sono installati, conserviamo i media 3D già presenti.
    try:
        from build_media import main as build_media
    except (ImportError, OSError) as error:
        print(f"⚠ Rendering 3D non disponibile ({error}); uso i media già generati.")
        if saved_media:
            media_dir.mkdir(parents=True, exist_ok=True)
            for name, content in saved_media.items():
                (media_dir / name).write_bytes(content)
    else:
        build_media()

    # La pagina 404 riporta alla demo senza dipendere da percorsi assoluti.
    (OUT / "404.html").write_text(
        '<!doctype html><html lang="it"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>Penny &amp; Friends</title>"
        '<body style="font-family:system-ui;background:#1a1f30;color:#e8eaf2;'
        'display:grid;place-items:center;min-height:100vh;text-align:center">'
        "<main><h1>Ops, qui non c'è nessuno 🐾</h1>"
        '<p><a style="color:#a9b4ff" href="index.html">Torna da Penny &amp; Friends</a>'
        "</p></main></body></html>",
        encoding="utf-8",
    )

    total = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
    print(f"✓ Sito creato in {OUT.relative_to(ROOT)} ({total / 1024 / 1024:.2f} MiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
