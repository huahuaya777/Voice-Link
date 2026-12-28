"""Build the Windows installer for the NAS receiver with NSIS."""

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--makensis", default="makensis")
    args = parser.parse_args()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    flag = "/D" if os.name == "nt" else "-D"
    with tempfile.TemporaryDirectory(prefix="voicelink-nas-receiver-") as directory:
        stage = Path(directory)
        for name in ("VoiceLink-Windows.ps1", "VoiceLink-Windows-GUI.ps1"):
            shutil.copyfile(PROJECT / "client" / name, stage / name)
        icon = stage / "voicelink.ico"
        shutil.copyfile(PROJECT / "windows" / icon.name, icon)
        launcher = stage / "VoiceLink-NAS-Receiver.exe"
        subprocess.run([args.makensis, f"{flag}OUTPUT={launcher}", f"{flag}ICON={icon}",
                        str(PROJECT / "windows/nas_receiver_launcher.nsi")], check=True)
        subprocess.run([args.makensis, f"{flag}OUTPUT={output}", f"{flag}STAGING={stage}",
                        str(PROJECT / "windows/nas_receiver_setup.nsi")], check=True)
    print(output)


if __name__ == "__main__":
    main()
