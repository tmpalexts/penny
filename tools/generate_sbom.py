#!/usr/bin/env python3
"""Genera un SBOM CycloneDX dei componenti distribuiti con Penny.

Non usa servizi esterni: i componenti Python provengono dai metadati
installati, mentre i componenti nativi/Android possono essere aggiunti con
un file JSON. Il formato resta leggibile e verificabile anche offline.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import uuid
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from release_common import ROOT, host_arch, host_target, project_version, run_id


def _declared_dependencies(root_name: str) -> list[str]:
    """Legge pyproject.toml se il pacchetto non è installato (test o CI)."""
    try:
        import tomllib
    except ImportError:  # Python 3.10
        try:
            import tomli as tomllib
        except ImportError:
            return []
    pyproject = ROOT / "pyproject.toml"
    if not pyproject.is_file():
        return []
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    project = data.get("project", {})
    if project.get("name", "").lower().replace("_", "-") != root_name:
        return []
    return list(project.get("dependencies", []))


def _runtime_closure(root_name: str) -> set[str]:
    try:
        from packaging.requirements import Requirement
        from packaging.utils import canonicalize_name
    except Exception:
        return {root_name.lower()}
    found: set[str] = set()
    queue = [canonicalize_name(root_name)]
    while queue:
        name = queue.pop()
        if name in found:
            continue
        found.add(name)
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            requirements = (
                _declared_dependencies(root_name)
                if name == root_name.lower().replace("_", "-")
                else []
            )
        else:
            requirements = list(dist.requires or [])
        for raw in requirements:
            try:
                req = Requirement(raw)
            except Exception:
                continue
            if req.marker and not req.marker.evaluate():
                continue
            dep = canonicalize_name(req.name)
            if dep not in found:
                queue.append(dep)
    return found


def runtime_distribution_names(root_name: str = "penny-and-friends") -> set[str]:
    """Nomi canonici delle distribuzioni Python che compongono il runtime."""
    return _runtime_closure(root_name)


def _license_info(dist) -> list[dict]:
    expression = (dist.metadata.get("License-Expression") or "").strip()
    if expression:
        return [{"expression": expression}]
    names = [
        value.split(":")[-1].strip()
        for value in dist.metadata.get_all("Classifier") or []
        if value.startswith("License ::")
    ]
    if names:
        return [{"license": {"name": name}} for name in sorted(set(names))]
    name = (dist.metadata.get("Name") or "").strip().lower().replace("_", "-")
    if name == "quickjs":
        # Il wheel quickjs 1.19.4 non espone il campo License nei metadati,
        # ma distribuisce il motore QuickJS con licenza MIT.
        return [{"license": {"id": "MIT"}}]
    text = (dist.metadata.get("License") or "").strip()
    if text:
        first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
        if "MIT" in first_line:
            return [{"license": {"id": "MIT"}}]
        if "Apache" in first_line:
            return [{"license": {"id": "Apache-2.0"}}]
        if "BSD" in first_line:
            return [{"license": {"name": first_line[:120]}}]
        if len(text) < 120:
            return [{"license": {"name": text}}]
    return []


def _python_components(root_name: str) -> list[dict]:
    components = []
    for name in sorted(_runtime_closure(root_name)):
        if name == root_name.lower().replace("_", "-"):
            continue
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        version = dist.version
        component = {
            "type": "library",
            "bom-ref": f"pkg:pypi/{name}@{version}",
            "name": name,
            "version": version,
            "purl": f"pkg:pypi/{name}@{version}",
        }
        licenses = _license_info(dist)
        if licenses:
            component["licenses"] = licenses
        components.append(component)
    return components


def _load_extra_components(paths: list[str]) -> list[dict]:
    components = []
    for raw in paths:
        path = Path(raw)
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, list):
            components.extend(payload)
        elif isinstance(payload, dict) and "components" in payload:
            components.extend(payload["components"])
        elif isinstance(payload, dict):
            components.append(payload)
        else:
            raise ValueError(f"Componenti SBOM non validi: {path}")
    return components


def build_sbom(
    *,
    root_name: str = "penny-and-friends",
    target: str | None = None,
    arch: str | None = None,
    version: str | None = None,
    include_python: bool | None = None,
    extra_components: list[dict] | None = None,
) -> dict:
    target = target or host_target()
    arch = arch or host_arch()
    version = version or project_version()
    if include_python is None:
        include_python = target != "android"
    components = _python_components(root_name) if include_python else []
    components.extend(extra_components or [])
    # Rimuove eventuali duplicati mantenendo l'ordine deterministico.
    unique = {}
    for component in components:
        unique[component.get("bom-ref") or component.get("purl") or component["name"]] = component
    now = datetime.now(timezone.utc).isoformat()
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": now,
            "component": {
                "type": "application",
                "bom-ref": f"pkg:generic/penny-and-friends@{version}",
                "name": "Penny & Friends",
                "version": version,
                "purl": f"pkg:generic/penny-and-friends@{version}",
                "licenses": [{"license": {"id": "MIT"}}],
            },
            "tools": [{"vendor": "Penny & Friends", "name": "penny-sbom", "version": "2"}],
            "properties": [
                {"name": "penny:target", "value": target},
                {"name": "penny:arch", "value": arch},
                {"name": "penny:build_id", "value": run_id()},
                {"name": "python", "value": platform.python_version()},
                {
                    "name": "penny:python_runtime",
                    "value": "included" if include_python else "not-included",
                },
            ],
        },
        "components": [unique[key] for key in sorted(unique)],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Genera SBOM CycloneDX di Penny & Friends")
    parser.add_argument("--output", default="dist/sbom.cdx.json")
    parser.add_argument("--target", choices=["linux", "windows", "macos", "android"])
    parser.add_argument("--arch")
    parser.add_argument("--version", default=project_version())
    parser.add_argument(
        "--include-python",
        choices=["auto", "yes", "no"],
        default="auto",
        help="include il runtime CPython (auto: solo target desktop)",
    )
    parser.add_argument(
        "--extra-components",
        action="append",
        default=[],
        metavar="FILE",
        help="JSON con componenti aggiuntivi (per esempio Android/Gradle)",
    )
    args = parser.parse_args(argv)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    sbom = build_sbom(
        target=args.target,
        arch=args.arch,
        version=args.version,
        include_python={
            "auto": None,
            "yes": True,
            "no": False,
        }[args.include_python],
        extra_components=_load_extra_components(args.extra_components),
    )
    output.write_text(json.dumps(sbom, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"SBOM: {output} ({len(sbom['components'])} componenti)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
