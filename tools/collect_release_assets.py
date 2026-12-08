#!/usr/bin/env python3
"""Raccoglie gli artefatti di job diversi in un'unica cartella di release."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def collect(source: Path, destination: Path, *, exclude: set[str]) -> list[Path]:
    destination.mkdir(parents=True, exist_ok=True)
    seen = {}
    copied = []
    for path in sorted(source.rglob("*")):
        if not path.is_file() or path.name in exclude:
            continue
        if path.name in seen:
            raise ValueError(f"Artefatto duplicato: {path.name} ({seen[path.name]} e {path})")
        seen[path.name] = path
        target = destination / path.name
        shutil.copy2(path, target)
        copied.append(target)
    return copied


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument(
        "--exclude",
        action="append",
        default=["SHA256SUMS"],
        help="nome da non copiare (ripetibile)",
    )
    args = parser.parse_args(argv)
    copied = collect(args.source, args.destination, exclude=set(args.exclude))
    print(f"Raccolti {len(copied)} artefatti in {args.destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
