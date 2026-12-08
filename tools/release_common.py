"""Utility condivise dagli strumenti di release di Penny & Friends."""

from __future__ import annotations

import ast
import hashlib
import platform
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
PACKAGING = ROOT / "packaging"


def project_version() -> str:
    """Legge la versione senza importare il pacchetto o le dipendenze Qt."""
    init = ROOT / "penny" / "penny" / "__init__.py"
    tree = ast.parse(init.read_text(encoding="utf-8"), filename=str(init))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            return str(value)
    raise RuntimeError("Versione non trovata in penny/penny/__init__.py")


def host_target() -> str:
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def host_arch() -> str:
    machine = platform.machine().lower()
    if machine in {"amd64", "x86_64", "x64"}:
        return "x86_64"
    if machine in {"aarch64", "arm64"}:
        return "arm64"
    return machine or "unknown"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_id() -> str:
    """Identificativo della build, utile nei metadati e negli SBOM."""
    import os

    return os.environ.get("GITHUB_SHA") or os.environ.get("PENNY_BUILD_ID") or "local"


def version_code(version: str) -> int:
    """Converte una versione semantica in un versionCode Android monotono."""
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:[-+][0-9A-Za-z.-]+)?", version)
    if not match:
        raise ValueError(f"Versione non valida per Android: {version}")
    major, minor, patch = (int(part) for part in match.groups())
    if minor > 99 or patch > 99:
        raise ValueError("Minori e patch devono restare fra 0 e 99 per versionCode")
    code = major * 10000 + minor * 100 + patch
    if not 1 <= code <= 2_100_000_000:
        raise ValueError(f"versionCode Android fuori intervallo: {code}")
    return code


def write_sha256sums(
    directory: Path,
    output: Path | None = None,
    *,
    exclude: set[str] | frozenset[str] = frozenset({"SHA256SUMS"}),
) -> Path:
    """Scrive checksum SHA-256 dei file diretti, in ordine deterministico."""
    directory = Path(directory)
    output = Path(output) if output is not None else directory / "SHA256SUMS"
    lines = []
    for path in sorted(directory.iterdir(), key=lambda item: item.name):
        if not path.is_file() or path.name in exclude or path == output:
            continue
        lines.append(f"{sha256(path)}  {path.name}")
    output.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return output


if __name__ == "__main__":
    print(project_version())
