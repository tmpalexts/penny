#!/usr/bin/env python3
"""Copia la demo statica negli asset Android, senza duplicarla nel repository."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _digest(files: list[Path], base: Path) -> str:
    digest = hashlib.sha256()
    for path in files:
        digest.update(str(path.relative_to(base)).encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def sync(source: Path, output: Path) -> dict:
    source = source.resolve()
    output = output.resolve()
    required = [source / "index.html", source / "pocket.html"]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Demo web incompleta: {', '.join(missing)}")
    destination = output / "penny"
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for path in source.rglob("*"):
        if not path.is_file() or path.name == ".DS_Store":
            continue
        relative = path.relative_to(source)
        # Documentazione e metadati di GitHub Pages non fanno parte
        # dell'app Android: l'APK contiene soltanto la demo offline.
        if relative.name in {".nojekyll", "CNAME"} or relative.suffix.lower() == ".md":
            continue
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    files = sorted(path for path in destination.rglob("*") if path.is_file())
    manifest = {
        "source": "docs",
        "entry": "penny/index.html",
        "files": len(files),
        "bytes": sum(path.stat().st_size for path in files),
        "sha256": _digest(files, destination),
    }
    (output / "penny-assets.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Prepara gli asset web per Android")
    parser.add_argument("--source", default=str(ROOT / "docs"))
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        manifest = sync(Path(args.source), Path(args.output))
    except Exception as exc:
        print(f"Errore: {exc}", file=sys.stderr)
        return 1
    print(
        f"Asset Android: {manifest['files']} file, "
        f"{manifest['bytes']} byte, sha256 {manifest['sha256'][:12]}…"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
