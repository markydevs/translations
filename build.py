"""Build portable desktop ZIPs. Run with Python 3.12 and uv on a Unix host."""

from __future__ import annotations

import argparse
import hashlib
import os
import plistlib
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SUPPORT = ROOT / "packaging_files"
TARGETS = {
    "mac": (
        "aarch64-apple-darwin",
        "3bd0bed8be496ce15ab7cd4e6d0426a43d72c238c3e101a618f078b8204ce937",
    ),
    "windows": (
        "x86_64-pc-windows-msvc",
        "7e10570ab4d0c7b21560f86ddf8b2214f4192a9ec4428c57b8250adab68755cd",
    ),
    "linux": (
        "x86_64-unknown-linux-gnu",
        "cd332a11067f6b347839bc5f88a350b0bc00437a1e1db7629d66e03a7d4fba56",
    ),
}
SOURCES = [
    "app.py",
    "translation.py",
    "resources.py",
    "pdf_reader.py",
    "engine.py",
    "exports.py",
    "interface.py",
    "style.qss",
    "examples/Museum-visit.pdf",
    "examples/translation.json",
    "NOTICES.md",
]


def copy(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def dependencies(cache, osname):
    triple, sha = TARGETS[osname]
    home = cache / triple
    home.mkdir(parents=True, exist_ok=True)
    archive = cache / (triple + ".tgz")
    if not archive.is_file():
        url = (
            "https://releases.astral.sh/github/python-build-standalone/releases/download/"
            f"20261211/cpython-3.12.16%2B20261211-{triple}-install_only_stripped.tar.gz"
        )
        with (
            urllib.request.urlopen(url, timeout=120) as src,
            archive.with_suffix(".part").open("wb") as f,
        ):
            shutil.copyfileobj(src, f)
        archive.with_suffix(".part").replace(archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != sha:
        raise ValueError(f"Unexpected interpreter archive: {archive}")
    with tarfile.open(archive, "r:gz") as tar:
        tar.extractall(home, filter="data")
    platform = triple if osname != "linux" else "x86_64-manylinux_2_34"
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--target",
            str(home / "site"),
            "--python-version",
            "3.12",
            "--python-platform",
            platform,
            "--only-binary",
            ":all:",
            "-r",
            str(ROOT / "requirements.txt"),
        ],
        check=True,
        env={**os.environ, "MACOSX_DEPLOYMENT_TARGET": "15.0"},
    )
    if not (home / "site" / "llama_cpp").is_dir():
        raise RuntimeError("Missing inference runtime")
    return home


def app_bundle(directory, installer=False):
    name = "Install Parallel" if installer else "Parallel"
    contents = directory / (name + ".app") / "Contents"
    executable = "Install" if installer else "Parallel"
    copy(SUPPORT / ("Install" if installer else "launch"), contents / "MacOS" / executable)
    (contents / "MacOS" / executable).chmod(0o755)
    resources = contents / "Resources"
    resources.mkdir()
    copy(SUPPORT / "Parallel.icns", resources / "Parallel.icns")
    info = dict(
        CFBundleName=name,
        CFBundleDisplayName=name,
        CFBundleExecutable=executable,
        CFBundleIdentifier="dev.marky.parallel" + (".install" if installer else ""),
        CFBundleShortVersionString="1.0.0",
        CFBundleVersion="1",
        CFBundlePackageType="APPL",
        CFBundleIconFile="Parallel.icns",
        LSMinimumSystemVersion="15.0",
        NSHighResolutionCapable=True,
        NSDocumentsFolderUsageDescription="Install Parallel in Documents or save your exported files.",
    )
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    return resources


def build(osname, cache, destination, installer=False):
    if installer and osname != "mac":
        raise ValueError("The Documents installer is for macOS.")
    home = dependencies(cache, osname)
    destination.mkdir(exist_ok=True, parents=True)
    fname = "Install-Parallel-Mac.zip" if installer else f"Parallel-{osname}.zip"
    with tempfile.TemporaryDirectory() as td:
        stage = Path(td)
        if osname == "mac":
            root = app_bundle(app_bundle(stage, True) if installer else stage)
        else:
            root = stage / "Parallel" / "runtime"
            if osname == "linux":
                copy(SUPPORT / "launch", root.parent / "Parallel")
                (root.parent / "Parallel").chmod(0o755)
            else:
                copy(SUPPORT / "Parallel.cmd", root.parent / "Parallel.cmd")
        copy(SUPPORT / "boot.py", root / "boot.py")
        for filename in SOURCES:
            copy(ROOT / filename, root / "src" / filename)
        with zipfile.ZipFile(destination / fname, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
            for item in sorted(stage.rglob("*")):
                if item.is_file():
                    z.write(item, item.relative_to(stage))
            for folder in ("python", "site"):
                for item in sorted((home / folder).rglob("*")):
                    relative = item.relative_to(home)
                    if (
                        not item.is_file()
                        or "__pycache__" in relative.parts
                        or item.name == ".lock"
                    ):
                        continue
                    # No build headers, duplicate linker artifacts or test trees.
                    if relative.parts[1] in {
                        "include",
                        "lib64",
                        "libs",
                        "Scripts",
                    } or relative.parts[:2] == ("site", "lib"):
                        continue
                    if "tests" in relative.parts or "test" in relative.parts:
                        continue
                    if item.suffix in (".pyc", ".pyo", ".lib", ".a"):
                        continue
                    z.write(item, root.relative_to(stage) / relative)
    print(destination / fname)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("platform", choices=TARGETS)
    ap.add_argument("--documents-installer", action="store_true")
    ap.add_argument("--cache", type=Path, default=ROOT / "build")
    args = ap.parse_args()
    build(args.platform, args.cache.resolve(), ROOT / "dist", args.documents_installer)
