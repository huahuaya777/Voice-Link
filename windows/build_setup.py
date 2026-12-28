"""Build a self-contained Windows installer with NSIS on Windows or Linux."""

import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.request import urlretrieve
from zipfile import ZipFile

PROJECT = Path(__file__).resolve().parents[1]
RUNTIME_URL = "https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip"
RUNTIME_SHA256 = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"


def stage_files(stage, runtime_zip):
    if runtime_zip is None:
        runtime_zip = stage / "python.zip"
        urlretrieve(RUNTIME_URL, runtime_zip)
    with runtime_zip.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != RUNTIME_SHA256:
        raise ValueError("Unexpected Python runtime SHA-256")
    with ZipFile(runtime_zip) as archive:
        archive.extractall(stage / "runtime")

    shutil.copytree(PROJECT / "server/web", stage / "server/web")
    for filename in ("server.py", "accounts.py", "speech.py"):
        shutil.copy2(PROJECT / "server" / filename, stage / "server" / filename)
    for relative in ("client/VoiceLink-Windows.ps1", "client/VoiceLink-Windows-GUI.ps1", "windows/desktop.py"):
        target = stage / relative
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(PROJECT / relative, target)
    shutil.copy2(PROJECT / "windows/voicelink.ico", stage / "client/voicelink.ico")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--runtime-zip", type=Path)
    parser.add_argument("--makensis", default="makensis")
    parser.add_argument("--version", default="1.4.0-preview.2")
    args = parser.parse_args()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    flag = "/D" if os.name == "nt" else "-D"
    with tempfile.TemporaryDirectory(prefix="voicelink-setup-") as directory:
        stage = Path(directory)
        stage_files(stage, args.runtime_zip)
        subprocess.run([
            args.makensis, f"{flag}STAGING={stage}", f"{flag}OUTPUT={output}",
            f"{flag}APP_VERSION={args.version}", str(PROJECT / "windows/setup.nsi"),
        ], check=True)
    print(output)


if __name__ == "__main__":
    main()
