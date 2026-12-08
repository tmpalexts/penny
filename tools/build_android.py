#!/usr/bin/env python3
"""Build e raccolta degli artefatti Android di Penny & Friends.

Richiede JDK 17, Android SDK e Gradle 8.9 (oppure un wrapper nel progetto).
La demo statica viene copiata negli asset da Gradle prima della build.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from release_common import (
    ROOT,
    project_version,
    run_id,
    version_code,
    write_sha256sums,
)

ANDROID = ROOT / "android"
COMPONENTS = ROOT / "packaging" / "sbom_android_components.json"


def run(command, *, cwd=ROOT, env=None) -> None:
    print("+", " ".join(str(part) for part in command), flush=True)
    merged = os.environ.copy()
    if env:
        merged.update(env)
    subprocess.run([str(part) for part in command], cwd=cwd, env=merged, check=True)


def find_gradle() -> str | None:
    configured = os.environ.get("GRADLE")
    if configured:
        return configured
    wrapper = ANDROID / ("gradlew.bat" if os.name == "nt" else "gradlew")
    if wrapper.is_file():
        return str(wrapper)
    return shutil.which("gradle")


def _required_signing_environment() -> list[str]:
    required = [
        "PENNY_ANDROID_KEYSTORE",
        "PENNY_ANDROID_STORE_PASSWORD",
        "PENNY_ANDROID_KEY_ALIAS",
        "PENNY_ANDROID_KEY_PASSWORD",
    ]
    return [name for name in required if not os.environ.get(name)]


def _android_sdk_roots() -> list[Path]:
    roots = []
    for name in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        value = os.environ.get(name)
        if value:
            roots.append(Path(value))
    return roots


def find_apksigner() -> str | None:
    found = shutil.which("apksigner")
    if found:
        return found
    candidates = []
    for root in _android_sdk_roots():
        build_tools = root / "build-tools"
        if build_tools.is_dir():
            candidates.extend(build_tools.glob("*/apksigner"))
    return str(sorted(candidates)[-1]) if candidates else None


def verify_signed_artifacts(artifacts: list[Path]) -> None:
    missing = _required_signing_environment()
    if missing:
        raise RuntimeError(
            "Firma Android obbligatoria ma variabili mancanti: " + ", ".join(missing)
        )
    apksigner = find_apksigner()
    jarsigner = shutil.which("jarsigner")
    for artifact in artifacts:
        if artifact.suffix == ".apk":
            if not apksigner:
                raise RuntimeError("apksigner non trovato: verifica APK impossibile")
            run([apksigner, "verify", "--verbose", "--print-certs", artifact])
        elif artifact.suffix == ".aab":
            if not jarsigner:
                raise RuntimeError("jarsigner non trovato: verifica AAB impossibile")
            run([jarsigner, "-verify", artifact])


def _single_artifact(directory: Path, suffix: str) -> Path:
    candidates = sorted(directory.glob(f"*{suffix}"))
    if not candidates:
        raise FileNotFoundError(f"Nessun artefatto {suffix} in {directory}")
    if len(candidates) > 1:
        print(f"Attenzione: più artefatti {suffix}, uso {candidates[0].name}")
    return candidates[0]


def write_android_sbom(output: Path, version: str) -> Path:
    from generate_sbom import _load_extra_components, build_sbom

    extra = _load_extra_components([str(COMPONENTS)])
    for component in extra:
        if component.get("bom-ref") == "pkg:generic/penny-web-demo":
            component["version"] = version
    sbom = build_sbom(
        target="android",
        arch="universal",
        version=version,
        include_python=False,
        extra_components=extra,
    )
    destination = output / f"Penny-{version}-android-universal.sbom.cdx.json"
    destination.write_text(json.dumps(sbom, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return destination


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Costruisce gli artefatti Android")
    parser.add_argument("--version", default=project_version())
    parser.add_argument("--version-code", type=int)
    parser.add_argument("--output", default=str(ROOT / "dist" / "android"))
    parser.add_argument("--gradle", default=None)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--skip-bundle", action="store_true", help="crea solo l'APK")
    args = parser.parse_args(argv)

    required_signing = os.environ.get("PENNY_REQUIRE_SIGNING") == "1"
    missing_signing = _required_signing_environment()
    if required_signing and missing_signing:
        raise RuntimeError(
            "Firma Android obbligatoria ma variabili mancanti: " + ", ".join(missing_signing)
        )
    signing_configured = not missing_signing
    gradle = args.gradle or find_gradle()
    if not gradle:
        raise RuntimeError(
            "Gradle non trovato: installa Gradle 8.9, imposta GRADLE oppure "
            "aggiungi il wrapper in android/."
        )
    code = args.version_code or version_code(args.version)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)

    tasks = [":app:assembleRelease"]
    if not args.skip_bundle:
        tasks.append(":app:bundleRelease")
    if args.clean:
        tasks.insert(0, "clean")
    command = [
        gradle,
        "-p",
        ANDROID,
        "--no-daemon",
        f"-PpennyVersion={args.version}",
        f"-PpennyVersionCode={code}",
        *tasks,
    ]
    run(command, env={"PYTHON": sys.executable})

    artifacts = []
    apk = _single_artifact(ANDROID / "app" / "build" / "outputs" / "apk" / "release", ".apk")
    apk_target = output / f"Penny-{args.version}-android-universal.apk"
    shutil.copy2(apk, apk_target)
    artifacts.append(apk_target)
    if not args.skip_bundle:
        aab = _single_artifact(ANDROID / "app" / "build" / "outputs" / "bundle" / "release", ".aab")
        aab_target = output / f"Penny-{args.version}-android-universal.aab"
        shutil.copy2(aab, aab_target)
        artifacts.append(aab_target)

    if signing_configured:
        verify_signed_artifacts(artifacts)

    sbom = write_android_sbom(output, args.version)
    build_info = {
        "product": "Penny & Friends",
        "version": args.version,
        "version_code": code,
        "target": "android",
        "arch": "universal",
        "build_id": run_id(),
        "built_at": datetime.now(timezone.utc).isoformat(),
        "signed": signing_configured,
        "artifacts": [path.name for path in artifacts],
    }
    (output / f"Penny-{args.version}-android-universal.build.json").write_text(
        json.dumps(build_info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    checksums = write_sha256sums(output)
    print(f"Artefatti Android: {', '.join(path.name for path in artifacts)}")
    print(f"SBOM: {sbom.name}")
    print(f"Checksum: {checksums}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
