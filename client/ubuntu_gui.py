"""Native desktop window for the Ubuntu receiver."""

import importlib
import json
import os
import sys
import threading
from urllib.error import HTTPError

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk


agent = importlib.import_module("voicelink-ubuntu")
APP_ID = "io.github.huahuaya777.VoiceLink"


class ReceiverApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.add_main_option("minimized", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             "登录后在后台启动", None)
        self.window = None
        self.url = ""
        self.stop = threading.Event()
        self.worker = None

    def do_command_line(self, command_line):
        minimized = command_line.get_options_dict().contains("minimized")
        if self.window is None:
            self.build_window()
            if agent.CONFIG.exists():
                self.start_receiver()
            else:
                self.show_pairing()
                minimized = False
        if not minimized:
            self.window.present()
        return 0

    def build_window(self):
        Gtk.Window.set_default_icon_name(APP_ID)
        self.window = Adw.ApplicationWindow(application=self, title="VoiceLink", default_width=440, resizable=False)
        self.window.set_icon_name(APP_ID)
        header = Adw.HeaderBar(title_widget=Gtk.Label(label="VoiceLink 接收端"))
        minimize = Gtk.Button(icon_name="window-minimize-symbolic", tooltip_text="最小化，继续接收文字")
        minimize.connect("clicked", lambda *_: self.window.minimize())
        header.pack_start(minimize)

        layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        layout.append(header)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                       margin_top=22, margin_bottom=22, margin_start=22, margin_end=22)
        layout.append(body)
        self.state = Gtk.Label(label="正在启动…", xalign=0, css_classes=["title-2"], wrap=True)
        body.append(self.state)

        self.address = Adw.ActionRow(title="NAS 服务地址", css_classes=["card"])
        self.address.set_subtitle_selectable(True)
        copy = Gtk.Button(icon_name="edit-copy-symbolic", valign=Gtk.Align.CENTER,
                          tooltip_text="复制服务地址", css_classes=["flat"])
        copy.connect("clicked", lambda *_: self.window.get_clipboard().set(self.url))
        self.address.add_suffix(copy)
        body.append(self.address)
        self.help = Gtk.Label(xalign=0, css_classes=["dim-label"], wrap=True)
        body.append(self.help)

        self.form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        self.server_input = Gtk.Entry(placeholder_text="http://192.168.1.20:8788", input_purpose=Gtk.InputPurpose.URL)
        self.pair_code = Gtk.PasswordEntry(placeholder_text="一次性配对码", show_peek_icon=True)
        for label, field in (("NAS 服务地址", self.server_input), ("手机网页上的配对码", self.pair_code)):
            self.form.append(Gtk.Label(label=label, xalign=0, mnemonic_widget=field))
            self.form.append(field)
        pair_button = Gtk.Button(label="配对并连接", halign=Gtk.Align.END, css_classes=["suggested-action"])
        pair_button.connect("clicked", self.submit_pair)
        self.form.append(pair_button)
        body.append(self.form)
        self.form.set_visible(False)
        self.window.set_content(layout)

    def update_status(self, title, hint="", css_class=""):
        self.state.set_text(title)
        self.state.set_css_classes(["title-2"] + ([css_class] if css_class else []))
        self.help.set_label(hint)
        self.help.set_visible(bool(hint))

    def show_address(self, url):
        self.url = url
        self.address.set_subtitle(url)
        self.address.set_visible(bool(url))

    def show_pairing(self, hint="在手机网页点「添加设备」，填写一次性配对码。HTTP 地址仅用于可信局域网。"):
        self.update_status("连接 NAS 服务", hint)
        self.address.set_visible(False)
        self.server_input.set_text(self.url)
        self.pair_code.set_text("")
        self.form.set_visible(True)

    def submit_pair(self, _button):
        url = self.server_input.get_text()
        try:
            self.url = agent.validate_url(url)
            code = self.pair_code.get_text().strip()
            if not code:
                raise ValueError("请输入一次性配对码。")
        except ValueError as error:
            self.update_status("连接 NAS 服务", str(error), "error")
            return
        self.form.set_visible(False)
        self.show_address(self.url)
        self.update_status("正在配对…")
        self.start_receiver((self.url, code))

    def start_receiver(self, new_pair=None):
        self.worker = threading.Thread(target=self.run_receiver, args=(new_pair,), daemon=True)
        self.worker.start()

    def run_receiver(self, new_pair):
        context = GLib.MainContext.new()
        context.push_thread_default()
        try:
            with agent.agent_lock():
                if new_pair is None:
                    conf = json.loads(agent.CONFIG.read_text(encoding="utf-8"))
                else:
                    try:
                        conf = agent.pair_device(*new_pair, "Ubuntu Desktop", True)
                    except (HTTPError, OSError, ValueError):
                        GLib.idle_add(self.show_pairing, "配对失败，请检查服务器地址或换一个配对码。")
                        return
                GLib.idle_add(self.show_address, agent.validate_url(conf["server"]))
                wayland = os.environ.get("WAYLAND_DISPLAY") or os.environ.get("XDG_SESSION_TYPE") == "wayland"
                if wayland:
                    GLib.idle_add(self.update_status, "等待系统授权", "在 Ubuntu 弹窗中点击「分享」，允许 VoiceLink 使用键盘。")
                desktop = agent.Desktop(conf.get("allow_paste", False), direct_input=True)
                try:
                    GLib.idle_add(self.update_status, "正在连接…")
                    agent.receive(conf, desktop, self.agent_status, self.stop.is_set, self.stop.wait)
                finally:
                    desktop.close()
        except agent.PairingExpired:
            GLib.idle_add(self.show_pairing, "原配对已失效，请用新的配对码连接。")
        except (OSError, ValueError, RuntimeError) as error:
            GLib.idle_add(self.update_status, "接收端未启动", str(error), "error")
        finally:
            context.pop_thread_default()

    def agent_status(self, state, _detail, automatic):
        if state == "reconnecting":
            GLib.idle_add(self.update_status, "正在重连", "请检查 NAS 服务和局域网连接。", "warning")
        elif state in ("online", "received"):
            hint = "自动输入已启用。" if automatic else "剪贴板模式，可在目标窗口手动粘贴。"
            GLib.idle_add(self.update_status, "已连接", hint, "success")

    def do_shutdown(self):
        self.stop.set()
        Adw.Application.do_shutdown(self)


if __name__ == "__main__":
    if os.geteuid() == 0:
        sys.exit("请用当前桌面用户启动 VoiceLink。")
    sys.exit(ReceiverApp().run(sys.argv))
