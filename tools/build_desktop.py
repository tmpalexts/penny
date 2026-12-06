#!/usr/bin/env python3
"""Build dei bundle desktop di Penny & Friends.

PyInstaller crea il bundle sul sistema operativo di destinazione; lo script
aggiunge licenze, SBOM, archivi/installer, smoke test e checksum. Le firme
sono opzionali in sviluppo e obbligatorie con ``PENNY_REQUIRE_SIGNING=1``.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from release_common import (
    DIST,
    PACKAGING,
    ROOT,
    host_arch,
    host_target,
    project_version,
    run_id,
    write_sha256sums,
)

BUNDLE = DIST / "Penny"
APP_BUNDLE = DIST / "Penny.app"
TARGETS = ("linux", "windows", "macos")


def run(command, *, cwd=ROOT, env=None, redact=()) -> None:
    """Esegue un comando senza mai stampare eventuali segreti passati."""
    secrets = tuple(str(value) for value in redact if value)
    printable = []
    for part in command:
        text = str(part)
        for secret in secrets:
            text = text.replace(secret, "***")
        printable.append(text)
    print("+", " ".join(printable), flush=True)
    merged = os.environ.copy()
    if env:
        merged.update(env)
    subprocess.run([str(part) for part in command], cwd=cwd, env=merged, check=True)


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._+-]+", "_", value)


def _pyside_version() -> str:
    try:
        return metadata.version("PySide6-Essentials")
    except metadata.PackageNotFoundError:
        return "sconosciuta"


def _version_info(version: str, target: str, arch: str) -> dict:
    qt_version = _pyside_version()
    return {
        "product": "Penny & Friends",
        "version": version,
        "target": target,
        "arch": arch,
        "python": platform.python_version(),
        "pyside6": qt_version,
        "build_id": run_id(),
        "built_at": datetime.now(timezone.utc).isoformat(),
    }


def payload_directory(target: str) -> Path:
    """Posizione dei file destinati all'utente dentro il bundle."""
    if target == "macos":
        return APP_BUNDLE / "Contents" / "Resources"
    return BUNDLE


def _runtime_package_names() -> set[str]:
    from generate_sbom import runtime_distribution_names

    return runtime_distribution_names("penny-and-friends")


def _collect_python_licenses(destination: Path, package_names: set[str]) -> None:
    """Copia soltanto le licenze delle distribuzioni Python del runtime."""
    destination.mkdir(parents=True, exist_ok=True)
    wanted = {_canonical(name) for name in package_names}
    seen = set()
    for dist in metadata.distributions():
        name = (dist.metadata.get("Name") or "").strip()
        if not name or _canonical(name) not in wanted or not dist.files:
            continue
        key = (_canonical(name), dist.version)
        if key in seen:
            continue
        seen.add(key)
        license_files = [
            item
            for item in dist.files
            if any(part.upper().startswith(("LICENSE", "COPYING", "NOTICE")) for part in item.parts)
        ]
        if not license_files:
            continue
        folder = destination / f"{_safe_name(name)}-{_safe_name(dist.version)}"
        for index, item in enumerate(license_files):
            try:
                source = Path(dist.locate_file(item))
            except Exception:
                continue
            if not source.is_file():
                continue
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / source.name
            if target.exists():
                target = folder / f"{index}-{source.name}"
            shutil.copy2(source, target)


def _prepare_license_stage(clean: bool) -> Path:
    stage = ROOT / "build" / "runtime-licenses"
    if clean:
        shutil.rmtree(ROOT / "build", ignore_errors=True)
    elif stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)
    for license_file in (PACKAGING / "licenses").iterdir():
        if license_file.is_file():
            shutil.copy2(license_file, stage / license_file.name)
    _collect_python_licenses(stage, _runtime_package_names())
    return stage


def _write_payload_file(target: str, name: str, content: str) -> None:
    payload = payload_directory(target)
    payload.mkdir(parents=True, exist_ok=True)
    (payload / name).write_text(content, encoding="utf-8")


def prepare_bundle(version: str, target: str, arch: str, *, clean: bool) -> dict:
    if clean:
        shutil.rmtree(BUNDLE, ignore_errors=True)
        shutil.rmtree(APP_BUNDLE, ignore_errors=True)
    stage = _prepare_license_stage(clean)
    env = {
        "PENNY_VERSION": version,
        "PENNY_RUNTIME_LICENSES": str(stage),
        "PYTHONHASHSEED": "0",
    }
    run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            PACKAGING / "penny.spec",
        ],
        env=env,
    )
    payload = payload_directory(target)
    payload.mkdir(parents=True, exist_ok=True)
    shutil.copytree(stage, payload / "licenses", dirs_exist_ok=True)
    for source, name in (
        (ROOT / "README.md", "LEGGIMI.md"),
        (ROOT / "LICENSE", "LICENSE.txt"),
        (PACKAGING / "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.md"),
    ):
        shutil.copy2(source, payload / name)
    info = _version_info(version, target, arch)
    _write_payload_file(target, "VERSION", version + "\n")
    _write_payload_file(
        target,
        "BUILD_INFO.json",
        json.dumps(info, indent=2, ensure_ascii=False) + "\n",
    )
    return info


def write_sbom(
    output: Path,
    version: str,
    target: str,
    arch: str,
    *,
    inside_bundle: bool,
) -> Path:
    from generate_sbom import build_sbom

    qt_version = _pyside_version()
    extra = [
        {
            "type": "framework",
            "bom-ref": f"pkg:generic/cpython@{platform.python_version()}",
            "name": "CPython",
            "version": platform.python_version(),
            "purl": f"pkg:generic/cpython@{platform.python_version()}",
            "licenses": [{"license": {"id": "PSF-2.0"}}],
        },
        {
            "type": "framework",
            "bom-ref": f"pkg:generic/qt@{qt_version}",
            "name": "Qt (componente runtime nativo)",
            "version": qt_version,
            "licenses": [{"expression": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only"}],
        },
        {
            "type": "library",
            "bom-ref": "pkg:generic/quickjs-engine",
            "name": "QuickJS JavaScript Engine",
            "description": (
                "Motore nativo incorporato nel binding quickjs; "
                "la versione segue il pacchetto Python bloccato"
            ),
            "licenses": [{"license": {"id": "MIT"}}],
        },
    ]
    payload = build_sbom(
        target=target,
        arch=arch,
        version=version,
        include_python=True,
        extra_components=extra,
    )
    filename = f"Penny-{version}-{target}-{arch}.sbom.cdx.json"
    destination = output / filename
    destination.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    if inside_bundle:
        payload_dir = payload_directory(target)
        payload_dir.mkdir(parents=True, exist_ok=True)
        (payload_dir / "sbom.cdx.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return destination


def smoke_test(target: str, version: str, *, skip_audio: bool = True) -> None:
    """Avvia il bundle senza finestre e verifica runtime, asset e versione."""
    if target == "macos":
        executable = APP_BUNDLE / "Contents" / "MacOS" / "Penny"
    elif target == "windows":
        executable = BUNDLE / "Penny.exe"
    else:
        executable = BUNDLE / "Penny"
    if not executable.is_file():
        raise FileNotFoundError(f"Eseguibile del bundle non trovato: {executable}")
    env = os.environ.copy()
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    if skip_audio:
        env["PENNY_REQUIRE_MULTIMEDIA"] = "0"
    with tempfile.TemporaryDirectory(prefix="penny-smoke-") as tmp:
        report = Path(tmp) / "self-test.txt"
        env["PENNY_SELF_TEST_REPORT"] = str(report)
        version_run = subprocess.run(
            [str(executable), "--version"],
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        if version_run.returncode != 0:
            raise RuntimeError(
                f"Il bundle non si avvia (--version): {version_run.stderr or version_run.stdout}"
            )
        self_test = subprocess.run(
            [str(executable), "--self-test"],
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        details = report.read_text(encoding="utf-8") if report.is_file() else ""
        output = details or self_test.stdout or self_test.stderr
        if output:
            print(output.rstrip())
        if self_test.returncode != 0:
            raise RuntimeError(f"Self-test del bundle fallito ({self_test.returncode})")
    print(f"Smoke test {target}: OK (versione {version})")


def make_linux_archive(version: str, arch: str, output: Path) -> Path:
    archive = output / f"Penny-{version}-linux-{arch}.tar.gz"
    with tarfile.open(archive, "w:gz", compresslevel=9) as tar:
        tar.add(BUNDLE, arcname="Penny")
        tar.add(PACKAGING / "linux" / "install.sh", arcname="install.sh")
        tar.add(PACKAGING / "icons" / "penny.png", arcname="penny.png")
        tar.add(payload_directory("linux") / "licenses", arcname="licenses")
    print(f"Archivio Linux: {archive}")
    return archive


def make_windows_portable(version: str, arch: str, output: Path) -> Path:
    base = output / f"Penny-{version}-windows-{arch}-portable"
    archive = shutil.make_archive(str(base), "zip", root_dir=DIST, base_dir="Penny")
    print(f"Archivio Windows: {archive}")
    return Path(archive)


def find_inno() -> str | None:
    candidates = [
        shutil.which("ISCC"),
        shutil.which("iscc"),
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles", "")) / "Inno Setup 6" / "ISCC.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(candidate)
    return None


def find_signtool() -> str | None:
    found = shutil.which("signtool")
    if found:
        return found
    roots = [
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Windows Kits" / "10" / "bin",
        Path(os.environ.get("ProgramFiles", "")) / "Windows Kits" / "10" / "bin",
    ]
    candidates = []
    for root in roots:
        if root.is_dir():
            candidates.extend(root.glob("*/x64/signtool.exe"))
    return str(sorted(candidates)[-1]) if candidates else None


def sign_windows(path: Path, *, required: bool = False, verify: bool = False) -> bool:
    certificate = os.environ.get("WINDOWS_CERT_PATH")
    signtool = find_signtool()
    if not certificate or not signtool or not path.exists():
        message = f"Firma Windows non disponibile per {path.name}: "
        if required:
            raise RuntimeError(message + "certificato o signtool mancante")
        print(message + "l'artefatto resta non firmato.")
        return False
    password = os.environ.get("WINDOWS_CERT_PASSWORD", "")
    command = [
        signtool,
        "sign",
        "/fd",
        "SHA256",
        "/f",
        certificate,
        "/p",
        password,
        "/tr",
        "http://timestamp.digicert.com",
        "/td",
        "SHA256",
        path,
    ]
    run(command, redact=(password,))
    if verify:
        run([signtool, "verify", "/pa", path])
    return True


def sign_windows_bundle(*, required: bool) -> bool:
    if not os.environ.get("WINDOWS_CERT_PATH") or not find_signtool():
        message = "Firma Windows non disponibile:"
        if required:
            raise RuntimeError(message + " certificato o signtool mancante")
        print(message + " i binari del bundle restano non firmati.")
        return False
    candidates = []
    for pattern in ("*.exe", "*.dll", "*.pyd"):
        candidates.extend(BUNDLE.rglob(pattern))
    if not candidates:
        if required:
            raise RuntimeError("Nessun binario Windows da firmare")
        return False
    signed = False
    for path in sorted(candidates):
        signed = sign_windows(path, required=required) or signed
    sign_windows(BUNDLE / "Penny.exe", required=required, verify=required)
    return signed


def make_windows_installer(version: str, arch: str, output: Path, *, required: bool) -> Path | None:
    compiler = find_inno()
    if compiler is None:
        if required:
            raise RuntimeError("Inno Setup non trovato: impossibile creare l'installer")
        print("Inno Setup non trovato: creo soltanto l'archivio portabile.")
        return None
    run(
        [
            compiler,
            f"/DMyAppVersion={version}",
            f"/DMyArch={arch}",
            PACKAGING / "windows" / "penny.iss",
        ]
    )
    installer = output / f"Penny-Setup-{version}-windows-{arch}.exe"
    sign_windows(installer, required=required, verify=required)
    return installer


def _notarization_required() -> bool:
    return os.environ.get("PENNY_MAC_NOTARIZE") == "1" or (
        os.environ.get("PENNY_REQUIRE_SIGNING") == "1"
    )


def make_macos_image(version: str, arch: str, output: Path, *, required: bool) -> Path | None:
    app = APP_BUNDLE
    if not app.exists():
        message = "Bundle .app non trovato"
        if required:
            raise RuntimeError(message)
        print(message + ": salto il DMG.")
        return None
    identity = os.environ.get("PENNY_MAC_SIGN_IDENTITY")
    apple_id = os.environ.get("APPLE_ID")
    team = os.environ.get("APPLE_TEAM_ID")
    password = os.environ.get("APPLE_APP_PASSWORD")
    notarize_required = _notarization_required()
    if required and not identity:
        raise RuntimeError("PENNY_MAC_SIGN_IDENTITY mancante: firma macOS obbligatoria")
    if identity:
        run(
            [
                "codesign",
                "--deep",
                "--force",
                "--timestamp",
                "--options",
                "runtime",
                "--entitlements",
                PACKAGING / "macos" / "entitlements.plist",
                "--sign",
                identity,
                app,
            ]
        )
        run(["codesign", "--verify", "--deep", "--strict", "--verbose=2", app])
    else:
        print("Nessuna identità macOS: il DMG non sarà firmato né notarizzato.")
    dmg = output / f"Penny-{version}-macos-{arch}.dmg"
    run(
        [
            "hdiutil",
            "create",
            "-volname",
            "Penny & Friends",
            "-srcfolder",
            app,
            "-ov",
            "-format",
            "UDZO",
            dmg,
        ]
    )
    if identity:
        run(["codesign", "--force", "--timestamp", "--sign", identity, dmg])
    if identity and apple_id and team and password:
        run(
            [
                "xcrun",
                "notarytool",
                "submit",
                dmg,
                "--apple-id",
                apple_id,
                "--team-id",
                team,
                "--password",
                password,
                "--wait",
            ],
            redact=(password,),
        )
        run(["xcrun", "stapler", "staple", dmg])
        run(["xcrun", "stapler", "validate", dmg])
    elif notarize_required:
        raise RuntimeError(
            "Notarizzazione macOS richiesta ma identità o credenziali Apple mancanti"
        )
    return dmg


def checksums(output: Path) -> Path:
    destination = write_sha256sums(
        output,
        exclude=frozenset({"SHA256SUMS", "release-manifest.json"}),
    )
    print(f"Checksum: {destination}")
    return destination


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Costruisce i bundle desktop di Penny")
    parser.add_argument("--target", choices=TARGETS, default=host_target())
    parser.add_argument("--version", default=project_version())
    parser.add_argument("--arch", default=host_arch())
    parser.add_argument("--output", default=str(DIST / "desktop"))
    parser.add_argument("--skip-installer", action="store_true")
    parser.add_argument("--clean", action="store_true")
    parser.add_argument(
        "--require-audio",
        action="store_true",
        help="considera QtMultimedia obbligatorio nello smoke test",
    )
    args = parser.parse_args(argv)

    if args.target != host_target():
        parser.error(
            f"PyInstaller non crea bundle per {args.target} da {host_target()}: "
            "usa una macchina o un runner del sistema di destinazione."
        )
    required = os.environ.get("PENNY_REQUIRE_SIGNING") == "1"
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    prepare_bundle(args.version, args.target, args.arch, clean=args.clean)
    write_sbom(
        output,
        args.version,
        args.target,
        args.arch,
        inside_bundle=True,
    )

    if args.target == "windows":
        sign_windows_bundle(required=required)
    if not args.skip_installer:
        if args.target == "linux":
            make_linux_archive(args.version, args.arch, output)
        elif args.target == "windows":
            make_windows_portable(args.version, args.arch, output)
            make_windows_installer(
                args.version,
                args.arch,
                output,
                required=required,
            )
        elif args.target == "macos":
            make_macos_image(
                args.version,
                args.arch,
                output,
                required=required,
            )
    smoke_test(args.target, args.version, skip_audio=not args.require_audio)
    checksums(output)
    print(f"Fatto: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
