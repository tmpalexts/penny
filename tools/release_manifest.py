#!/usr/bin/env python3
"""Crea il manifest di una release con URL e checksum per update/rollback."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from release_common import ROOT, project_version, sha256, version_code

ARTIFACT_SUFFIXES = (".tar.gz", ".zip", ".exe", ".dmg", ".apk", ".aab")


def _platform(name: str) -> tuple[str, str]:
    lower = name.lower()
    if "windows" in lower:
        platform = "windows"
    elif "macos" in lower:
        platform = "macos"
    elif "android" in lower:
        platform = "android"
    elif "linux" in lower:
        platform = "linux"
    else:
        platform = "unknown"
    arch = "unknown"
    for candidate in ("x86_64", "arm64", "universal", "x64", "aarch64"):
        if candidate in lower:
            arch = {"x64": "x86_64", "aarch64": "arm64"}.get(candidate, candidate)
            break
    if platform == "android" and name.lower().endswith(".apk"):
        arch = "universal"
    return platform, arch


def build_manifest(
    artifact_dirs: list[Path],
    *,
    version: str,
    tag: str,
    repository: str,
    previous_version: str | None = None,
) -> dict:
    assets = []
    seen_names = set()
    for directory in artifact_dirs:
        for path in sorted(directory.rglob("*")):
            if not path.is_file() or path.name in {"release-manifest.json", "SHA256SUMS"}:
                continue
            if not path.name.endswith(ARTIFACT_SUFFIXES):
                continue
            if path.name in seen_names:
                raise ValueError(f"Artefatto duplicato nella release: {path.name}")
            seen_names.add(path.name)
            platform, arch = _platform(path.name)
            assets.append(
                {
                    "name": path.name,
                    "platform": platform,
                    "arch": arch,
                    "size": path.stat().st_size,
                    "sha256": sha256(path),
                    "url": (
                        f"https://github.com/{repository}/releases/download/"
                        f"{quote(tag)}/{quote(path.name)}"
                    ),
                }
            )
    assets.sort(key=lambda item: (item["platform"], item["arch"], item["name"]))
    return {
        "schema": 1,
        "product": "penny-and-friends",
        "version": version,
        "tag": tag,
        "released_at": datetime.now(timezone.utc).isoformat(),
        "release_url": f"https://github.com/{repository}/releases/tag/{quote(tag)}",
        "android_version_code": version_code(version),
        "update_policy": {
            "channel": "stable",
            "automatic": False,
            "check": "manual",
            "notes": "Nessun controllo in background: l'utente sceglie quando aggiornare.",
        },
        "rollback": {
            "previous_version": previous_version,
            "data_compatible": True,
            "instructions": "docs/RELEASE.md",
            "linux_command": "install.sh --rollback",
            "desktop": "Reinstalla l'installer della versione precedente: profilo e preferenze restano invariati.",
        },
        "assets": assets,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Genera il manifest della release")
    parser.add_argument("--artifacts", action="append", required=True, metavar="DIR")
    parser.add_argument("--version", default=project_version())
    parser.add_argument("--tag", default=None)
    parser.add_argument("--repository", default="tmpalexts/penny")
    parser.add_argument("--previous-version")
    parser.add_argument("--output", default=str(ROOT / "dist" / "release-manifest.json"))
    args = parser.parse_args(argv)
    tag = args.tag or os.environ.get("GITHUB_REF_NAME") or f"v{args.version}"
    manifest = build_manifest(
        [Path(path) for path in args.artifacts],
        version=args.version,
        tag=tag,
        repository=args.repository,
        previous_version=args.previous_version,
    )
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Manifest: {output} ({len(manifest['assets'])} artefatti)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
