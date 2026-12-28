#!/usr/bin/python3
"""Install or update the current user's graphical VoiceLink launchers."""

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


SOURCE = Path(__file__).resolve().parent
APP_ID = "io.github.huahuaya777.VoiceLink"


def write_shortcut(target, value):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, delete=False) as file:
        temp = Path(file.name)
        try:
            file.write(value)
            file.close()
            temp.chmod(0o755)
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)


def launcher(script, icon, minimized=False):
    # Desktop Entry Exec values are parsed as an entry string and then as an argument list.
    quoted = str(script).replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
    quoted = quoted.replace("\\", "\\\\").replace("%", "%%")
    command = f'/usr/bin/bash "{quoted}" --gui'
    if minimized:
        command += " --minimized"
    icon_value = str(icon).replace("\\", "\\\\")
    return f"""[Desktop Entry]
Type=Application
Name=VoiceLink 接收端
Comment=查看 NAS 地址并接收手机输入
Exec={command}
Icon={icon_value}
Terminal=false
Categories=Utility;
"""


def main():
    parser = argparse.ArgumentParser(description="安装 VoiceLink Ubuntu 图形接收端")
    parser.add_argument("--autostart", action="store_true", help="启用登录时后台启动，已有自启设置会自动升级")
    options = parser.parse_args()
    if os.geteuid() == 0:
        parser.exit(1, "请用桌面普通用户安装 VoiceLink。\n")
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
    except (ImportError, ValueError):
        parser.exit(1, "请先安装 python3-gi、gir1.2-gtk-4.0 和 gir1.2-adw-1。\n")

    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    folder = data / "voicelink-receiver"
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("start-ubuntu.sh", "voicelink-ubuntu.py", "wayland_portal.py", "ubuntu_gui.py"):
        source, target = SOURCE / name, folder / name
        if source != target:
            shutil.copyfile(source, target)
        target.chmod(0o644)
    icon_source = SOURCE / "icon.svg"
    if not icon_source.exists():
        icon_source = SOURCE.parent / "server/web/icon.svg"
    icon = data / "icons/hicolor/scalable/apps" / f"{APP_ID}.svg"
    icon.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(icon_source, icon)

    script = folder / "start-ubuntu.sh"
    entry = launcher(script, icon)
    write_shortcut(data / "applications" / f"{APP_ID}.desktop", entry)
    xdg_user_dir = shutil.which("xdg-user-dir")
    if xdg_user_dir:
        desktop = Path(subprocess.check_output([xdg_user_dir, "DESKTOP"], text=True).strip())
        if desktop.is_dir() and desktop != Path.home():
            shortcut = desktop / "VoiceLink 接收端.desktop"
            write_shortcut(shortcut, entry)
            if shutil.which("gio"):
                subprocess.run(["gio", "set", str(shortcut), "metadata::trusted", "true"], check=False)

    autostart = config / "autostart/voicelink-receiver.desktop"
    if options.autostart or autostart.exists():
        enabled = "true"
        if autostart.exists() and not options.autostart:
            current = autostart.read_text(encoding="utf-8").splitlines()
            if "Hidden=true" in current or "X-GNOME-Autostart-enabled=false" in current:
                enabled = "false"
        content = launcher(script, icon, minimized=True) + f"X-GNOME-Autostart-enabled={enabled}\n"
        if enabled == "false":
            content += "Hidden=true\n"
        write_shortcut(autostart, content)
    print("已安装 VoiceLink 图形接收端，可从桌面或应用菜单打开。")


if __name__ == "__main__":
    main()
