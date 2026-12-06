#!/usr/bin/env python3
"""Scrive SHA256SUMS per una cartella di artefatti di release."""

from __future__ import annotations

import argparse
from pathlib import Path

from release_common import write_sha256sums


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--exclude",
        action="append",
        default=["SHA256SUMS"],
        help="nome da escludere (ripetibile)",
    )
    args = parser.parse_args(argv)
    output = args.output or args.directory / "SHA256SUMS"
    destination = write_sha256sums(
        args.directory,
        output,
        exclude=frozenset(args.exclude),
    )
    print(f"Checksum: {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
