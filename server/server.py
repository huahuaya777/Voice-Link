#!/usr/bin/env python3
"""VoiceLink private LAN relay; Python standard library only."""
import argparse
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from accounts import ADMIN_ID, APIError, Accounts, password_bytes, username_key, verify_password, write_private
from speech import SpeechService

HERE = Path(__file__).resolve().parent
MAX_BODY = 128 * 1024
MAX_TEXT = 20000
ONLINE_SECONDS = 7
MESSAGE_SECONDS = 20
SESSION_SECONDS = 7 * 86400
VERSION = "1.4.0"
PUBLIC_AUTH_PATHS = ("/api/login", "/api/setup", "/api/register")

def token():
    return secrets.token_urlsafe(32)

def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

def clean_name(value):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 60:
        raise APIError(400, "设备名称需要 1–60 个字符")
    return value.strip()

class Relay:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.speech = SpeechService()
        self.accounts = Accounts(self.directory, os.getenv("VOICELINK_SETUP_CODE", ""))
        self.devices_file = self.directory / "devices.json"
        self.devices = json.loads(self.devices_file.read_text()) if self.devices_file.exists() else {}
        self.sessions, self.codes, self.seen, self.messages, self.pending = {}, {}, {}, {}, {}
        self.login_attempts = {}

    def save_devices(self):
        write_private(self.devices_file, json.dumps(self.devices, ensure_ascii=False, indent=2))

    def prune(self, now):
        self.sessions = {key: value for key, value in self.sessions.items() if value[1] > now}
        self.codes = {key: value for key, value in self.codes.items() if value[1] > now}
        self.login_attempts = {k:v for k,v in self.login_attempts.items() if now-v[0] < 60}
        for mid, m in list(self.messages.items()):
            if m["status"] in ("queued", "claimed") and now > m["expires"]:
                m["status"] = "expired"
                m.pop("text", None)
                if self.pending.get(m["device"]) == mid:
                    self.pending.pop(m["device"], None)
            if now - m["created"] > 120:
                self.messages.pop(mid, None)

    def public_devices(self, now, owner):
        return [{"id":i, "name":d["name"], "platform":d["platform"],
                 "online":now-self.seen.get(i,0) < ONLINE_SECONDS,
                 "modes":d.get("modes",["clipboard"]),
                 "auto_enter":bool(d.get("auto_enter",False))}
                for i,d in self.devices.items() if d.get("owner", ADMIN_ID) == owner]

    def owned_device(self, device_id, owner):
        device = self.devices.get(device_id) if isinstance(device_id, str) else None
        if device is None or device.get("owner", ADMIN_ID) != owner:
            raise APIError(404, "设备不存在")
        return device

    def start_session(self, user, now):
        session = token()
        self.sessions[session] = (user["username"], now + SESSION_SECONDS)
        return {"user": self.accounts.public_user(user)}, session

    def rate_limit(self, key, now):
        start, count = self.login_attempts.get(key, (now, 0))
        if count >= 12:
            raise APIError(429, "尝试过多，请稍后重试")
        self.login_attempts[key] = (start, count + 1)

    def revoke_account_access(self, user):
        self.sessions = {key: value for key, value in self.sessions.items() if value[0] != user["username"]}
        self.codes = {key: value for key, value in self.codes.items() if value[0] != user["id"]}

    def account_action(self, path, body, user, now):
        if path == "/api/account/password":
            limit_key = (path, user["username"])
            self.rate_limit(limit_key, now)
            current = password_bytes(body.get("current_password"))
            if current is None or not verify_password(current, user["password"]):
                raise APIError(403, "当前密码不正确")
            self.accounts.change_password(user, body.get("password"))
            self.login_attempts.pop(limit_key, None)
            self.revoke_account_access(user)
            return self.start_session(user, now)

        if user["id"] != ADMIN_ID:
            raise APIError(403, "需要管理员权限")
        if path == "/api/admin/users":
            users = [self.accounts.public_user(member) for member in self.accounts.users.values()]
            return {"users": users, "registration_open": self.accounts.registration_open}, None
        if path == "/api/admin/users/add":
            member = self.accounts.create(body.get("username"), body.get("password"))
            return {"user": self.accounts.public_user(member)}, None
        if path == "/api/admin/users/password":
            member = self.accounts.users.get(username_key(body.get("username")))
            if member is None:
                raise APIError(404, "用户不存在")
            if member["id"] == ADMIN_ID:
                raise APIError(400, "请在修改密码中更新自己的密码")
            self.accounts.change_password(member, body.get("password"))
            self.revoke_account_access(member)
            return {"ok": True}, None
        if path == "/api/admin/registration":
            enabled = body.get("enabled")
            if not isinstance(enabled, bool):
                raise APIError(400, "无效的注册设置")
            self.accounts.save(self.accounts.users, enabled)
            return {"registration_open": enabled}, None
        raise APIError(404, "接口不存在")

    def authorize_device(self, body, auth):
        i = body.get("device_id")
        d = self.devices.get(i) if isinstance(i,str) else None
        if not d or not auth.startswith("Bearer ") or not hmac.compare_digest(d["token_hash"], digest(auth[7:])):
            raise APIError(401,"设备未配对或凭证已失效")
        return i,d

    def dispatch(self, path, body, session, auth, ip):
        with self.lock:
            now=time.time()
            self.prune(now)
            if path == "/api/auth/options":
                return self.accounts.options(), None
            if path in PUBLIC_AUTH_PATHS:
                limit_key = (path, ip)
                self.rate_limit(limit_key, now)
                if path == "/api/login":
                    user = self.accounts.login(body.get("username"), body.get("password"))
                    self.login_attempts.pop(limit_key, None)
                elif path == "/api/setup":
                    user = self.accounts.setup(body)
                else:
                    if not self.accounts.registration_open:
                        raise APIError(403, "管理员尚未开放注册")
                    user = self.accounts.create(body.get("username"), body.get("password"))
                return self.start_session(user, now)
            if path == "/api/pair":
                code=body.get("code")
                if not isinstance(code,str) or code not in self.codes:
                    raise APIError(403,"配对码错误、已使用或已过期")
                name=clean_name(body.get("name"))
                platform=body.get("platform")
                if platform not in ("Windows","Ubuntu","Linux"):
                    raise APIError(400,"不支持的设备平台")
                if len(self.devices)>=30:
                    raise APIError(409,"设备数量已达上限")
                owner, _ = self.codes[code]
                i,secret=secrets.token_hex(12),token()
                self.devices[i]={"name":name,"platform":platform,"token_hash":digest(secret),"modes":["clipboard"],"auto_enter":False,"owner":owner}
                self.save_devices()
                del self.codes[code]
                return {"device_id":i,"token":secret},None
            if path in ("/api/agent/poll","/api/agent/ack"):
                i,d=self.authorize_device(body,auth)
                self.seen[i]=now
                if path.endswith("/poll"):
                    modes=body.get("modes",["clipboard"])
                    if not isinstance(modes,list): modes=["clipboard"]
                    new_modes=["clipboard"]+[m for m in ("normal","terminal") if m in modes]
                    auto_enter=(body.get("auto_enter") is True) and len(new_modes)>1
                    if new_modes != d.get("modes") or auto_enter != bool(d.get("auto_enter",False)):
                        d["modes"]=new_modes
                        d["auto_enter"]=auto_enter
                        self.save_devices()
                    mid=self.pending.get(i)
                    m=self.messages.get(mid)
                    if m and m["status"]=="queued":
                        if m["mode"] not in new_modes:
                            m["status"]="failed"; m["detail"]="客户端不支持此模式"; m.pop("text",None); self.pending.pop(i,None)
                        elif m.get("submit") and not auto_enter:
                            m["status"]="failed"; m["detail"]="客户端不支持自动回车"; m.pop("text",None); self.pending.pop(i,None)
                        else:
                            m["status"]="claimed"
                            return {"message":{"id":mid,"text":m.pop("text"),"mode":m["mode"],"submit":bool(m.get("submit"))}},None
                    return {"message":None},None
                mid=body.get("message_id")
                m=self.messages.get(mid) if isinstance(mid,str) else None
                if not m or m["device"]!=i or m["status"]!="claimed":
                    raise APIError(409,"任务已过期或不存在")
                allowed=("clipboard_ready","paste_requested","submit_requested","failed")
                status=body.get("status")
                if status not in allowed:
                    raise APIError(400,"无效的回执")
                detail=body.get("detail","")
                m["status"]=status
                m["detail"]=str(detail)[:240]
                if self.pending.get(i)==mid: self.pending.pop(i,None)
                return {"ok":True},None
            if session not in self.sessions:
                raise APIError(401,"请先登录")
            username, _ = self.sessions[session]
            user = self.accounts.users[username]
            owner = user["id"]
            if path=="/api/logout":
                del self.sessions[session]
                return {"ok":True},""
            if path.startswith(("/api/account/", "/api/admin/")):
                return self.account_action(path, body, user, now)
            if path=="/api/devices":
                return {"devices": self.public_devices(now, owner), "user": self.accounts.public_user(user)}, None
            if path=="/api/pair-code":
                if len(self.codes)>=20: raise APIError(429,"配对码过多，请等待旧码过期")
                code=secrets.token_urlsafe(12)
                self.codes[code]=(owner, now+300)
                return {"code":code,"expires_in":300},None
            if path=="/api/rename":
                i=body.get("device_id")
                device = self.owned_device(i, owner)
                device["name"]=clean_name(body.get("name"))
                self.save_devices()
                return {"ok":True},None
            if path=="/api/remove":
                i=body.get("device_id")
                self.owned_device(i, owner)
                del self.devices[i]
                self.seen.pop(i,None)
                mid=self.pending.pop(i,None)
                if mid and mid in self.messages:
                    self.messages[mid]["status"]="failed"; self.messages[mid]["detail"]="设备已移除"; self.messages[mid].pop("text",None)
                self.save_devices()
                return {"ok":True},None
            if path=="/api/send":
                i,mode,txt=body.get("device_id"),body.get("mode"),body.get("text")
                submit=body.get("submit",False)
                device = self.owned_device(i, owner)
                if not isinstance(submit,bool): raise APIError(400,"无效的回车设置")
                if now-self.seen.get(i,0)>=ONLINE_SECONDS: raise APIError(409,"电脑离线，请先启动接收端")
                if mode not in device.get("modes",[]): raise APIError(400,"电脑未启用此输入模式")
                if submit:
                    if mode=="clipboard": raise APIError(400,"剪贴板模式不支持自动回车")
                    if not device.get("auto_enter",False): raise APIError(400,"请先更新电脑接收端并允许自动粘贴")
                if not isinstance(txt,str) or not txt.strip() or len(txt)>MAX_TEXT:
                    raise APIError(400,"请输入 1–20000 个字符")
                if any((ord(c)<32 and c not in "\n\r\t") or 127<=ord(c)<=159 for c in txt):
                    raise APIError(400,"不支持控制字符")
                if i in self.pending: raise APIError(409,"电脑正在处理上一条文字")
                if len(self.messages)>=200: raise APIError(429,"发送过于频繁，请稍后重试")
                if mode!="clipboard":
                    # Replace newline/control characters in automatic paste; Enter is only sent when submit=True.
                    txt=txt.replace("\r\n"," ").replace("\r"," ").replace("\n"," ").replace("\t"," ").replace("\u2028"," ").replace("\u2029"," ")
                mid=secrets.token_hex(16)
                self.messages[mid]={"device":i,"owner":owner,"mode":mode,"text":txt,"submit":submit,"status":"queued","created":now,"expires":now+MESSAGE_SECONDS}
                self.pending[i]=mid
                return {"message_id":mid,"status":"queued"},None
            if path=="/api/status":
                mid=body.get("message_id")
                m=self.messages.get(mid) if isinstance(mid,str) else None
                if not m or m["owner"] != owner: raise APIError(404,"回执已过期或不存在")
                return {"status":m["status"],"detail":m.get("detail","")},None
            if path=="/api/v1/capabilities":
                return {"version":VERSION,"text_relay":True,"speech_recognition":self.speech.capabilities()},None
            if path=="/api/v1/asr/transcribe":
                raise APIError(501,"PVE 语音识别尚未启用；当前请使用手机输入法")
            raise APIError(404,"接口不存在")

class Handler(BaseHTTPRequestHandler):
    server_version=f"VoiceLink/{VERSION}"
    sys_version=""
    def setup(self):
        self.request.settimeout(15)
        super().setup()
    def log_message(self, *_): pass
    def security_headers(self):
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    def reply(self, status, payload, cookie=None):
        data=json.dumps(payload,ensure_ascii=False).encode()
        self.send_response(status)
        self.security_headers()
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        if cookie is not None:
            secure="; Secure" if self.headers.get("X-Forwarded-Proto")=="https" else ""
            self.send_header("Set-Cookie",f"vl_session={cookie}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_SECONDS if cookie else 0}{secure}")
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        path=urlsplit(self.path).path
        files={"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","application/javascript; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8"),"/icon.svg":("icon.svg","image/svg+xml"),"/manifest.webmanifest":("manifest.webmanifest","application/manifest+json")}
        if path=="/health":
            return self.reply(200,{"ok":True,"version":VERSION})
        if path not in files: return self.reply(404,{"error":"Not found"})
        filename,ctype=files[path]
        data=(HERE/"web"/filename).read_bytes()
        self.send_response(200); self.security_headers(); self.send_header("Content-Type",ctype); self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        try:
            origin=self.headers.get("Origin")
            if origin and (urlsplit(origin).netloc.lower() != self.headers.get("Host","").lower() or urlsplit(origin).scheme not in ("http","https")):
                raise APIError(403,"来源不受信任")
            if self.headers.get_content_type()!="application/json": raise APIError(415,"仅支持 JSON")
            try: n=int(self.headers.get("Content-Length","0"))
            except ValueError: raise APIError(400,"请求长度无效")
            if n<=0 or n>MAX_BODY: raise APIError(413,"请求大小无效")
            body=json.loads(self.rfile.read(n))
            if not isinstance(body,dict): raise APIError(400,"请求格式错误")
            cookies=SimpleCookie()
            try: cookies.load(self.headers.get("Cookie",""))
            except Exception: pass
            session=cookies["vl_session"].value if "vl_session" in cookies else ""
            result,cookie=self.server.relay.dispatch(urlsplit(self.path).path,body,session,self.headers.get("Authorization",""),self.client_address[0])
            self.reply(200,result,cookie)
        except APIError as e: self.reply(e.code,{"error":e.message})
        except (ValueError,UnicodeError): self.reply(400,{"error":"请求格式错误"})
        except (BrokenPipeError,ConnectionResetError,TimeoutError): pass
        except Exception as e:
            print("Request failed:",type(e).__name__,flush=True)
            self.reply(500,{"error":"服务内部错误"})

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--data",default=os.getenv("VOICELINK_DATA","data"))
    parser.add_argument("--host",default=os.getenv("VOICELINK_HOST","0.0.0.0"))
    parser.add_argument("--port",type=int,default=int(os.getenv("VOICELINK_PORT","8788")))
    args=parser.parse_args()
    relay=Relay(args.data)
    server=ThreadingHTTPServer((args.host,args.port),Handler)
    server.relay=relay
    print(f"VoiceLink {VERSION} listening on {args.host}:{args.port}.",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__=="__main__": main()
