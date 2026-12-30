#!/usr/bin/env python3
"""Ubuntu desktop agent. Run as the logged-in desktop user, never root."""
import argparse, fcntl, getpass, json, os, shutil, subprocess, sys, tempfile, time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

CONFIG=Path(os.environ.get("XDG_CONFIG_HOME",str(Path.home()/".config")))/"voicelink"/"agent.json"

def validate_url(value):
    value=value.strip().rstrip("/")
    u=urlsplit(value)
    if u.scheme not in ("http","https") or not u.hostname or u.username or u.password or u.path or u.query or u.fragment:
        raise ValueError("请填写完整服务器地址，例如 http://192.0.2.10:8788")
    return value

def api(url,path,body,secret=None):
    req=Request(url+path,data=json.dumps(body,ensure_ascii=False).encode("utf-8"),headers={"Content-Type":"application/json","Accept":"application/json"},method="POST")
    if secret: req.add_header("Authorization","Bearer "+secret)
    with urlopen(req,timeout=6) as response:
        return json.load(response)

def pair():
    url=validate_url(input("服务器地址（例如 http://192.0.2.10:8788）："))
    if url.startswith("http://"):
        print("提示：HTTP 仅供可信家庭局域网测试，传输内容和凭证未加密。")
        if input("确认继续？[y/N] ").strip().lower()!="y": raise SystemExit(0)
    code=getpass.getpass("一次性配对码：").strip()
    name=input("电脑名称（默认 Ubuntu Desktop）：").strip() or "Ubuntu Desktop"
    allow=input("允许手机触发自动粘贴？[y/N] ").strip().lower()=="y"
    return pair_device(url, code, name, allow)

def pair_device(url, code, name, allow):
    url = validate_url(url)
    if not code.strip():
        raise ValueError("请输入手机网页上的一次性配对码。")
    reg=api(url,"/api/pair",{"code":code.strip(),"name":name.strip() or "Ubuntu Desktop","platform":"Ubuntu"})
    conf={"server":url,"device_id":reg["device_id"],"token":reg["token"],"allow_paste":allow}
    CONFIG.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=CONFIG.parent, delete=False) as f:
        temp_path = Path(f.name)
        try:
            json.dump(conf, f, ensure_ascii=False, indent=2)
            f.close()
            temp_path.replace(CONFIG)
        finally:
            temp_path.unlink(missing_ok=True)
    return conf

@contextmanager
def agent_lock():
    CONFIG.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (CONFIG.parent / "agent.lock").open("a") as lockfile:
        try:
            fcntl.flock(lockfile, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("已有 VoiceLink 接收端在运行，请先退出旧接收端。") from exc
        yield

class PairingExpired(RuntimeError):
    pass

class Desktop:
    def __init__(self,allow,wayland_paste=False,direct_input=False):
        self.session="wayland" if os.environ.get("WAYLAND_DISPLAY") or os.environ.get("XDG_SESSION_TYPE")=="wayland" else "x11"
        self.keyboard = None
        if self.session=="wayland":
            if not shutil.which("wl-copy") or not os.environ.get("WAYLAND_DISPLAY"):
                raise RuntimeError("Wayland：请在桌面终端中安装 wl-clipboard 后运行")
            if direct_input:
                self.keyboard = self.open_wayland_keyboard()
            self.auto=bool(self.keyboard or (allow and wayland_paste and shutil.which("ydotool")))
        else:
            if not shutil.which("xclip") or not os.environ.get("DISPLAY"):
                raise RuntimeError("X11：请在桌面终端中安装 xclip 后运行")
            self.auto=bool((allow or direct_input) and shutil.which("xdotool"))
            if direct_input and not self.auto:
                print("自动输入需要 xdotool，当前使用剪贴板。", flush=True)
        self.modes=["clipboard"]+(["normal","terminal"] if self.auto else [])

    @staticmethod
    def open_wayland_keyboard():
        try:
            from wayland_portal import WaylandKeyboard
        except ImportError:
            print("Wayland 自动输入需要 python3-gi 和配套的 wayland_portal.py，当前使用剪贴板。", flush=True)
            return None
        print("请在 Ubuntu 的桌面授权窗口允许 VoiceLink 使用键盘。", flush=True)
        try:
            return WaylandKeyboard()
        except Exception as exc:
            print(f"Wayland 键盘授权不可用，当前使用剪贴板。{exc}", flush=True)
            return None

    def close(self):
        if self.keyboard is not None:
            self.keyboard.close()
            self.keyboard = None

    def set_clipboard(self,text):
        cmd=["wl-copy","--type","text/plain;charset=utf-8"] if self.session=="wayland" else ["xclip","-selection","clipboard","-in"]
        subprocess.run(cmd,input=text.encode(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=5)

    def focused(self):
        if self.session=="x11" and self.auto:
            return subprocess.check_output(["xdotool","getactivewindow"],text=True,stderr=subprocess.DEVNULL,timeout=2).strip()

    def deliver(self,message):
        mode=message["mode"]; text=message["text"]; submit=bool(message.get("submit"))
        if mode not in self.modes: return "failed","客户端未启用此模式"
        if submit and (mode=="clipboard" or not self.auto): return "failed","客户端未启用自动回车"
        focus=None
        if mode!="clipboard":
            try: focus=self.focused()
            except Exception: pass
        self.set_clipboard(text)
        if mode=="clipboard": return "clipboard_ready",""
        try:
            if self.session=="x11":
                if not focus or focus!=self.focused():
                    return "clipboard_ready","焦点发生变化，已改为剪贴板模式"
                key="ctrl+shift+v" if mode=="terminal" else "ctrl+v"
                subprocess.run(["xdotool","key",key],check=True,timeout=3)
            elif self.keyboard is not None:
                self.keyboard.paste(terminal=mode=="terminal")
            else:
                keys=["29:1"]+(["42:1"] if mode=="terminal" else [])+["47:1","47:0"]+(["42:0"] if mode=="terminal" else [])+["29:0"]
                subprocess.run(["ydotool","key",*keys],check=True,timeout=3)
        except Exception:
            if self.keyboard is not None:
                self.close()
                self.auto = False
                self.modes = ["clipboard"]
            return "clipboard_ready","自动粘贴不可用，请手动粘贴"
        if not submit:
            return "paste_requested",""
        time.sleep(0.08)
        try:
            if self.session=="x11":
                if not focus or focus!=self.focused():
                    return "paste_requested","焦点发生变化，请手动按回车"
                subprocess.run(["xdotool","key","Return"],check=True,timeout=3)
            elif self.keyboard is not None:
                self.keyboard.enter()
            else:
                subprocess.run(["ydotool","key","28:1","28:0"],check=True,timeout=3)
            return "submit_requested",""
        except Exception:
            if self.keyboard is not None:
                self.close()
                self.auto = False
                self.modes = ["clipboard"]
            return "paste_requested","自动回车不可用，请手动按回车"

def receive(conf, desktop, notify, stopped=lambda: False, wait=time.sleep):
    url = validate_url(conf["server"])
    state = None
    while not stopped():
        delay = .7
        try:
            payload={"device_id":conf["device_id"],"modes":desktop.modes,"auto_enter":bool(desktop.auto)}
            answer=api(url,"/api/agent/poll",payload,conf["token"])
            if stopped():
                return
            if state != "online":
                state = "online"
                notify(state, "", desktop.auto)
            m=answer.get("message")
            if m:
                try: status,detail=desktop.deliver(m)
                except Exception as e: status,detail="failed","剪贴板写入失败："+type(e).__name__
                notify("received", status, desktop.auto)
                try: api(url,"/api/agent/ack",{"device_id":conf["device_id"],"message_id":m["id"],"status":status,"detail":detail},conf["token"])
                except Exception: notify("ack_failed", "", desktop.auto)
        except (OSError, ValueError) as exc:
            if isinstance(exc, HTTPError) and exc.code == 401:
                raise PairingExpired("配对已失效，请重新配对。") from exc
            if state != "reconnecting":
                state = "reconnecting"
                notify(state, "", desktop.auto)
            delay = 3
        wait(delay)

def cli_status(state, detail, _automatic):
    messages = {
        "online": "已连接",
        "reconnecting": "连接失败，等待重连",
        "received": f"接收：{detail}",
        "ack_failed": "回执未送达；不自动重新粘贴。",
    }
    print(messages[state], flush=True)

def main():
    p=argparse.ArgumentParser(description="VoiceLink Ubuntu receiver")
    p.add_argument("--reset",action="store_true",help="删除本地配置并重新配对（旧设备需在手机端移除）")
    input_options = p.add_mutually_exclusive_group()
    input_options.add_argument("--direct-input",action="store_true",help="允许本次运行自动粘贴，Ubuntu Wayland 需要桌面键盘授权")
    input_options.add_argument("--wayland-auto",action="store_true",help="仅在已由用户配置好 ydotoold 和权限后启用")
    args=p.parse_args()
    if os.geteuid() == 0: sys.exit("请勿使用 sudo/root 运行桌面接收端")
    with agent_lock():
        if args.reset:
            CONFIG.unlink(missing_ok=True)
        conf=json.loads(CONFIG.read_text()) if CONFIG.exists() else pair()
        url=validate_url(conf["server"])
        desktop=Desktop(conf.get("allow_paste",False),args.wayland_auto,args.direct_input)
        try:
            print(f"VoiceLink · {desktop.session} · {', '.join(desktop.modes)}\n连接 {url}；Ctrl+C 退出。",flush=True)
            if desktop.auto:
                print("请把光标放到要输入的窗口。只有手机开启「发送后自动回车」并手动点发送时才会按回车。",flush=True)
            receive(conf, desktop, cli_status)
        except PairingExpired as exc:
            raise RuntimeError("配对已失效，请运行 --reset 后重新配对。") from exc
        finally:
            desktop.close()
if __name__=="__main__":
    try: main()
    except KeyboardInterrupt: pass
    except Exception as e: sys.exit(str(e))
