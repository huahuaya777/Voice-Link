"""Keyboard-only XDG desktop portal session for pasting on Wayland."""

import secrets

from gi.repository import Gio, GLib


BUS = "org.freedesktop.portal.Desktop"
ROOT = "/org/freedesktop/portal/desktop"
REMOTE = "org.freedesktop.portal.RemoteDesktop"
REQUEST = "org.freedesktop.portal.Request"
SESSION = "org.freedesktop.portal.Session"
KEYBOARD = 1
CTRL_L = 0xFFE3
SHIFT_L = 0xFFE1
KEY_V = ord("v")
RETURN = 0xFF0D


class WaylandKeyboard:
    def __init__(self):
        self.connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.session = None
        try:
            options = {"session_handle_token": GLib.Variant("s", "voicelink_" + secrets.token_hex(8))}
            created = self.request("CreateSession", "(a{sv})", (), options)
            self.session = created["session_handle"]
            self.request("SelectDevices", "(oa{sv})", (self.session,), {"types": GLib.Variant("u", KEYBOARD)})
            started = self.request("Start", "(osa{sv})", (self.session, ""), {})
            if not started.get("devices", 0) & KEYBOARD:
                raise RuntimeError("桌面系统未授予键盘权限")
        except BaseException:
            self.close()
            raise

    def call(self, path, interface, method, arguments=None):
        return self.connection.call_sync(
            BUS, path, interface, method, arguments, None, Gio.DBusCallFlags.NONE, 5000, None
        )

    def request(self, method, signature, arguments, options):
        token = "voicelink_" + secrets.token_hex(8)
        sender = self.connection.get_unique_name()[1:].replace(".", "_")
        expected_path = f"{ROOT}/request/{sender}/{token}"
        loop = GLib.MainLoop.new(GLib.MainContext.get_thread_default(), False)
        response = None

        def on_response(_connection, _sender, _path, _interface, _signal, parameters):
            nonlocal response
            response = parameters.unpack()
            loop.quit()

        def on_timeout(*_):
            loop.quit()
            return GLib.SOURCE_REMOVE

        subscription = self.connection.signal_subscribe(
            BUS, REQUEST, "Response", expected_path, None, Gio.DBusSignalFlags.NONE, on_response
        )
        timeout = GLib.timeout_source_new_seconds(90)
        timeout.set_callback(on_timeout)
        try:
            request_options = {**options, "handle_token": GLib.Variant("s", token)}
            reply = self.call(ROOT, REMOTE, method, GLib.Variant(signature, (*arguments, request_options)))
            (actual_path,) = reply.unpack()
            if actual_path != expected_path:
                self.call(actual_path, REQUEST, "Close")
                raise RuntimeError("桌面门户返回的授权请求路径不匹配")
            timeout.attach(loop.get_context())
            if response is None:
                loop.run()
            if response is None:
                self.call(actual_path, REQUEST, "Close")
                raise RuntimeError("桌面键盘授权超时")
            code, result = response
            if code == 1:
                raise RuntimeError("未批准 VoiceLink 使用桌面键盘")
            if code != 0:
                raise RuntimeError(f"桌面门户 {method} 失败，返回代码 {code}")
            return result
        finally:
            timeout.destroy()
            self.connection.signal_unsubscribe(subscription)

    def paste(self, terminal):
        keys = (CTRL_L, SHIFT_L, KEY_V) if terminal else (CTRL_L, KEY_V)
        pressed = []
        error = None
        try:
            for key in keys:
                pressed.append(key)
                self.notify(key, 1)
        finally:
            for key in reversed(pressed):
                try:
                    self.notify(key, 0)
                except GLib.Error as exc:
                    error = exc
        if error is not None:
            raise error

    def enter(self):
        error = None
        try:
            self.notify(RETURN, 1)
        finally:
            try:
                self.notify(RETURN, 0)
            except GLib.Error as exc:
                error = exc
        if error is not None:
            raise error

    def notify(self, key, state):
        self.call(ROOT, REMOTE, "NotifyKeyboardKeysym", GLib.Variant("(oa{sv}iu)", (self.session, {}, key, state)))

    def close(self):
        if self.session is not None:
            try:
                self.call(self.session, SESSION, "Close")
            except GLib.Error:
                pass
            finally:
                self.session = None
