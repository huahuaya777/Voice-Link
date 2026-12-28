"""Run VoiceLink in the Windows user's session with a loopback-only panel."""

import argparse
import ctypes
import hmac
import ipaddress
import json
import logging
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from html import escape
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "server"))
from server import Handler, Relay, ThreadingHTTPServer, write_private


PORTS = range(8788, 8799)
LOOPBACK = "127.0.0.1"
ADMIN_HEADER = "X-VoiceLink-Desktop"
DIRECT_HTTP = build_opener(ProxyHandler({}))


def phone_addresses(port):
    addresses = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            # UDP connect selects an interface without transmitting any data.
            probe.connect(("192.0.2.1", 9))
            addresses.append(probe.getsockname()[0])
        except OSError:
            pass
    try:
        addresses.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    for value in dict.fromkeys(addresses):
        ip = ipaddress.IPv4Address(value)
        if not (ip.is_loopback or ip.is_link_local or ip.is_unspecified):
            yield f"http://{ip}:{port}/"


class DesktopHandler(Handler):
    def is_local_panel(self):
        port = self.server.server_port
        return self.client_address[0] == LOOPBACK and self.headers.get("Host") == f"{LOOPBACK}:{port}"

    def do_GET(self):
        if urlsplit(self.path).path != "/desktop":
            return super().do_GET()
        if not self.is_local_panel():
            return self.reply(404, {"error": "Not found"})
        with self.server.relay.lock:
            code = self.server.relay.accounts.setup_code
        addresses = "".join(f'<li><code>{escape(url)}</code></li>' for url in phone_addresses(self.server.server_port))
        address_list = f"<ul>{addresses}</ul>" if addresses else "<p>连接 Wi-Fi 或网线后，刷新此页查看手机地址。</p>"
        setup = (f"<p>首次使用请在输入页创建管理员，初始化码为 <code>{escape(code.decode())}</code>。</p>"
                 if code else "<p>手机打开上方地址后，使用已创建的账号登录。</p>")
        html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>VoiceLink 连接面板</title><link rel="stylesheet" href="/style.css"><link rel="icon" href="/icon.svg"></head>
<body><header class="top"><div class="brand"><img src="/icon.svg" alt=""><strong>VoiceLink</strong></div></header>
<main><section class="panel"><h1>手机连接地址</h1>
<p>让手机和电脑连接到同一局域网，在手机浏览器打开下列地址。</p>{address_list}
{setup}<a href="/" target="_blank" rel="noopener">在这台电脑打开输入页</a></section>
<section class="panel"><h2>让这台电脑接收文字</h2>
<p>从 Windows 开始菜单打开「VoiceLink 接收端」。首次连接时，在输入页点「添加设备」，把一次性配对码填到接收端。</p>
<p>在接收端勾选「允许手机自动粘贴」，再在手机上选中这台电脑，打开「说完自动输入到电脑」。</p>
<p>关闭本页后服务继续运行。停止服务时，在开始菜单点击「停止 VoiceLink」。</p></section></main></body></html>"""
        data = html.encode("utf-8")
        self.send_response(200)
        self.security_headers()
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        path = urlsplit(self.path).path
        if path not in ("/desktop/status", "/desktop/receive", "/desktop/stop"):
            return super().do_POST()
        key = self.headers.get(ADMIN_HEADER, "").encode("iso-8859-1")
        if not self.is_local_panel() or not hmac.compare_digest(key, self.server.control_key):
            return self.reply(404, {"error": "Not found"})
        if path == "/desktop/receive":
            try:
                self.server.receiver.start()
            except OSError:
                logging.exception("Could not start the Windows receiver")
                return self.reply(500, {"error": "接收端启动失败"})
        self.reply(200, {"ok": True})
        if path == "/desktop/stop":
            self.server.stopped.set()


def show_receiver_window(process):
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenEventW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.OpenEventW.restype = wintypes.HANDLE
    kernel.SetEvent.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    deadline = time.monotonic() + 4
    while process.poll() is None:
        handle = kernel.OpenEventW(2, False, r"Local\VoiceLinkDesktopShow")  # EVENT_MODIFY_STATE
        if handle:
            try:
                if not kernel.SetEvent(handle):
                    raise ctypes.WinError(ctypes.get_last_error())
                return True
            finally:
                kernel.CloseHandle(handle)
        if time.monotonic() >= deadline:
            raise OSError("VoiceLink 接收端窗口没有响应。")
        time.sleep(0.1)
    return False


class Receiver:
    def __init__(self, folder, port):
        self.folder = folder
        self.url = f"http://{LOOPBACK}:{port}"
        self.process = None
        self.lock = threading.Lock()

    def start(self, minimized=False):
        with self.lock:
            if self.process and self.process.poll() is None:
                if minimized or show_receiver_window(self.process):
                    return
            powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
            script = PROJECT / "client/VoiceLink-Windows-GUI.ps1"
            self.process = subprocess.Popen([
                str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-STA", "-ExecutionPolicy", "Bypass", "-File", str(script),
                "-ConfigDirectory", str(self.folder), "-LocalUrl", self.url,
                *(["-Minimized"] if minimized else []),
            ], creationflags=subprocess.CREATE_NO_WINDOW)

    def stop(self):
        with self.lock:
            if self.process and self.process.poll() is None:
                self.process.terminate()
                self.process.wait(timeout=5)


@contextmanager
def instance_lock(folder):
    import msvcrt

    with (folder / "desktop.lock").open("a+b") as file:
        file.seek(0)
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            yield False
        else:
            try:
                yield True
            finally:
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)


def bind_desktop(ports=PORTS):
    class DesktopServer(ThreadingHTTPServer):
        # Windows SO_REUSEADDR can allow overlapping listeners on the same port.
        allow_reuse_address = False
        allow_reuse_port = False

        def server_bind(self):
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            super().server_bind()

    for port in ports:
        try:
            return DesktopServer(("0.0.0.0", port), DesktopHandler)
        except OSError:
            continue
    raise OSError("No available VoiceLink port in 8788–8798")


def background(folder):
    with instance_lock(folder) as acquired:
        if not acquired:
            return
        state_file = folder / "desktop.json"
        relay = Relay(folder / "data")
        with bind_desktop() as http:
            http.relay = relay
            http.stopped = threading.Event()
            http.control_key = secrets.token_hex(32).encode("ascii")
            http.receiver = Receiver(folder / "receiver", http.server_port)
            worker = threading.Thread(target=http.serve_forever, daemon=True)
            worker.start()
            try:
                write_private(state_file, json.dumps({"port": http.server_port, "key": http.control_key.decode("ascii")}))
                if (http.receiver.folder / "agent.json").exists():
                    try:
                        http.receiver.start(minimized=True)
                    except OSError:
                        logging.exception("Could not resume the Windows receiver")
                http.stopped.wait()
            finally:
                http.shutdown()
                try:
                    http.receiver.stop()
                finally:
                    state_file.unlink(missing_ok=True)


def active_server(folder, action="status"):
    try:
        state = json.loads((folder / "desktop.json").read_text(encoding="utf-8"))
        port = state["port"]
        if type(port) is not int or port not in PORTS:
            return None
        base = f"http://{LOOPBACK}:{port}"
        request = Request(f"{base}/desktop/{action}", method="POST", headers={ADMIN_HEADER: state["key"]})
        with DIRECT_HTTP.open(request, timeout=5 if action == "receive" else 1) as response:
            if json.load(response) == {"ok": True}:
                return base
    except (OSError, URLError, ValueError, KeyError, TypeError):
        return None
    return None


def ensure_server(folder):
    base = active_server(folder)
    if base:
        return base
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "background"], creationflags=subprocess.CREATE_NO_WINDOW)
    deadline = time.monotonic() + 9
    while time.monotonic() < deadline:
        base = active_server(folder)
        if base:
            return base
        time.sleep(0.2)
    raise RuntimeError("VoiceLink 服务未启动，请检查 8788–8798 端口和运行日志。")


def stop_server(folder):
    # Wait for the old process to release the installation files before an upgrade.
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        if active_server(folder, "stop"):
            break
        with instance_lock(folder) as acquired:
            if acquired:
                return
        time.sleep(0.2)
    while time.monotonic() < deadline:
        with instance_lock(folder) as acquired:
            if acquired:
                return
        time.sleep(0.2)
    raise RuntimeError("VoiceLink 未能停止。")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("open", "background", "receive", "stop"))
    args = parser.parse_args()
    folder = Path(os.environ["LOCALAPPDATA"]) / "VoiceLink/Desktop"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(filename=folder / "desktop.log", encoding="utf-8", level=logging.INFO)
        if args.action == "background":
            background(folder)
        elif args.action == "stop":
            stop_server(folder)
        elif args.action == "receive":
            ensure_server(folder)
            if not active_server(folder, "receive"):
                raise RuntimeError("接收端启动失败，请查看运行日志。")
        else:
            os.startfile(ensure_server(folder) + "/desktop")
    except (OSError, RuntimeError) as error:
        logging.exception("VoiceLink Desktop command failed")
        if args.action in ("open", "receive"):
            ctypes.windll.user32.MessageBoxW(None, f"{error}\n\n运行日志：{folder / 'desktop.log'}", "VoiceLink", 0x10)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
