import importlib.util
import json
import pathlib
import sys
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
import http.cookiejar
from unittest.mock import patch

p=pathlib.Path(__file__).resolve().parents[1]/"server"/"server.py"
sys.path.insert(0,str(p.parent))
spec=importlib.util.spec_from_file_location("vl_server",p)
vl=importlib.util.module_from_spec(spec);spec.loader.exec_module(vl)

class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.password = "example-legacy-password"
        pathlib.Path(self.tmp.name, "admin-secret").write_text(self.password + "\n")
        self.relay=vl.Relay(self.tmp.name)
        self.server=vl.ThreadingHTTPServer(("127.0.0.1",0),vl.Handler)
        self.server.relay=self.relay
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.base="http://127.0.0.1:"+str(self.server.server_port)
        self.browser=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();self.tmp.cleanup()
    def request(self,path,data=None,browser=False,secret=None,origin=None):
        headers={"Content-Type":"application/json"}
        if secret: headers["Authorization"]="Bearer "+secret
        if origin: headers["Origin"]=origin
        req=urllib.request.Request(self.base+path,data=json.dumps(data if data is not None else {}).encode(),headers=headers,method="POST")
        try:
            opener=self.browser if browser is True else browser or urllib.request
            with opener.open(req,timeout=4) if browser else opener.urlopen(req,timeout=4) as r:
                return r.status,json.load(r)
        except urllib.error.HTTPError as e: return e.code,json.load(e)
    def login(self):
        code,_=self.request("/api/login",{"username":"admin","password":self.password},True);self.assertEqual(code,200)
    def pair(self,name,os="Windows"):
        c,b=self.request("/api/pair-code",browser=True);self.assertEqual(c,200)
        body={"code":b["code"],"name":name,"platform":os}
        c,d=self.request("/api/pair",body);self.assertEqual(c,200)
        self.assertEqual(self.request("/api/pair",body)[0],403)
        return d
    def poll(self,d,modes=None,auto_enter=None):
        body={"device_id":d["device_id"],"modes":modes or ["clipboard","normal","terminal"]}
        if auto_enter is not None: body["auto_enter"]=auto_enter
        return self.request("/api/agent/poll",body,secret=d["token"])
    def send(self,d,text,mode="clipboard",submit=None):
        body={"device_id":d["device_id"],"mode":mode,"text":text}
        if submit is not None: body["submit"]=submit
        return self.request("/api/send",body,True)
    def test_three_devices_exact_routing_and_unicode(self):
        self.login();a=self.pair("Windows 1");b=self.pair("Windows 2");c=self.pair("Ubuntu","Ubuntu")
        for d in (a,b,c): self.assertEqual(self.poll(d)[0],200)
        for d in (a,b,c):
            text="检查 PVE、Docker Compose\n第二行：中文 😀"
            code,response=self.send(d,text);self.assertEqual(code,200);mid=response["message_id"]
            for other in (a,b,c):
                got=self.poll(other)[1]["message"]
                if other==d:
                    self.assertEqual(got["text"],text);self.assertEqual(got["id"],mid)
                else: self.assertIsNone(got)
            self.assertIsNone(self.poll(d)[1]["message"]) # never duplicate
            code,_=self.request("/api/agent/ack",{"device_id":d["device_id"],"message_id":mid,"status":"clipboard_ready"},secret=d["token"])
            self.assertEqual(code,200)
            self.assertEqual(self.request("/api/status",{"message_id":mid},True)[1]["status"],"clipboard_ready")
            self.assertNotIn("text",self.relay.messages[mid])
    def test_terminal_single_line_and_ack_access(self):
        self.login();a=self.pair("A");b=self.pair("B")
        self.poll(a);self.poll(b)
        code,m=self.send(a,"请检查\r\nDocker\tCompose\u2028配置","terminal"); self.assertEqual(code,200)
        self.assertEqual(self.poll(a)[1]["message"]["text"],"请检查 Docker Compose 配置")
        ack={"device_id":b["device_id"],"message_id":m["message_id"],"status":"paste_requested"}
        self.assertEqual(self.request("/api/agent/ack",ack,secret=b["token"])[0],409)
        ack["device_id"]=a["device_id"];self.assertEqual(self.request("/api/agent/ack",ack,secret=a["token"])[0],200)
        self.assertEqual(self.send(a,"bad\x1b","terminal")[0],400)
    def test_auth_offline_and_capabilities(self):
        self.assertEqual(self.request("/api/devices")[0],401)
        self.assertEqual(self.request("/api/login",{"password":"bad"},True)[0],401)
        self.login()
        self.assertEqual(self.request("/api/pair-code",browser=True,origin="https://evil.example")[0],403)
        a=self.pair("A")
        self.assertEqual(self.send(a,"offline")[0],409)
        self.assertEqual(self.request("/api/agent/poll",{"device_id":a["device_id"]},secret="bad")[0],401)
        self.poll(a,["clipboard"])
        self.assertEqual(self.send(a,"text","terminal")[0],400)
        self.assertEqual(self.request("/api/v1/asr/transcribe",browser=True)[0],501)
        self.assertFalse(self.request("/api/v1/capabilities",browser=True)[1]["speech_recognition"]["enabled"])
        self.assertEqual(self.request("/api/remove",{"device_id":a["device_id"]},True)[0],200)
        self.assertEqual(self.poll(a)[0],401)
    def test_expiration_no_stale_delivery_and_persistence(self):
        self.login();a=self.pair("A");self.poll(a)
        code,m=self.send(a,"will expire");self.assertEqual(code,200)
        self.assertEqual(self.send(a,"second")[0],409)
        with self.relay.lock:self.relay.messages[m["message_id"]]["expires"]=0
        self.assertIsNone(self.poll(a)[1]["message"])
        self.assertEqual(self.request("/api/status",{"message_id":m["message_id"]},True)[1]["status"],"expired")
        self.assertEqual(self.request("/api/rename",{"device_id":a["device_id"],"name":"A renamed"},True)[0],200)
        new=vl.Relay(self.tmp.name)
        self.assertEqual(new.devices[a["device_id"]]["name"],"A renamed")
        self.assertEqual(new.accounts.login("admin", self.password)["id"], vl.ADMIN_ID)
        self.assertNotIn(a["token"],new.devices_file.read_text())
        self.assertEqual(new.messages,{})
        self.assertFalse(new.public_devices(vl.time.time(), vl.ADMIN_ID)[0]["online"])
    def test_http_static(self):
        with urllib.request.urlopen(self.base+"/") as r:
            self.assertIn("VoiceLink",r.read().decode())
            self.assertEqual(r.headers["X-Frame-Options"],"DENY")
        with urllib.request.urlopen(self.base+"/health") as r:self.assertEqual(json.load(r)["version"],vl.VERSION)

    def test_first_admin_keeps_legacy_devices_and_bootstrap_is_single_use(self):
        secret = "original-device-token"
        old_devices = {"legacy": {"name":"Legacy PC", "platform":"Windows", "token_hash":vl.digest(secret), "modes":["clipboard"]}}
        self.relay.devices_file.write_text(json.dumps(old_devices))
        self.relay = self.server.relay = vl.Relay(self.tmp.name)
        code = self.relay.accounts.setup_path.read_text().strip()
        password = "s3tPwd"
        self.assertEqual(self.request("/api/auth/options")[1], {"setup_required":True,"legacy_login":True,"registration_open":False})
        self.assertEqual(self.request("/api/register", {"username":"outsider", "password":password})[0], 403)
        body = {"username":"owner", "password":password, "code":"invalid"}
        self.assertEqual(self.request("/api/setup", body)[0], 403)
        body["code"] = code
        self.assertEqual(self.request("/api/setup", {**body, "password": password[:5]})[0], 400)
        self.assertEqual(self.request("/api/setup", {**body, "password": "x" * 129})[0], 400)
        self.assertEqual(self.request("/api/setup", body, True)[1]["user"], {"username":"owner","admin":True})
        self.assertEqual(self.request("/api/setup", body)[0], 409)
        self.assertEqual(self.request("/api/devices", browser=True)[1]["devices"][0]["id"], "legacy")
        self.assertEqual(self.poll({"device_id":"legacy", "token":secret})[0], 200)
        self.assertFalse(self.relay.accounts.legacy_path.exists())
        self.assertFalse(self.relay.accounts.setup_path.exists())
        self.assertNotIn(password, self.relay.accounts.path.read_text())

    def test_members_cannot_manage_or_send_to_another_users_devices(self):
        self.login()
        device = self.pair("Admin PC")
        self.poll(device)
        status, sent = self.send(device, "Admin-only message")
        self.assertEqual(status, 200)
        self.assertEqual(self.request("/api/admin/registration", {"enabled":True}, True)[0], 200)
        member = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        supplied = {"username":"member", "password":"n3wPwd", "admin":True}
        self.assertEqual(self.request("/api/register", {**supplied, "password": supplied["password"][:5]})[0], 400)
        self.assertEqual(self.request("/api/register", supplied, member)[1]["user"], {"username":"member","admin":False})
        self.assertEqual(self.request("/api/devices", browser=member)[1]["devices"], [])
        for path in ("/api/admin/users", "/api/admin/users/add", "/api/admin/users/password", "/api/admin/registration"):
            self.assertEqual(self.request(path, supplied, member)[0], 403)
        for path in ("/api/rename", "/api/remove", "/api/send"):
            self.assertEqual(self.request(path, {"device_id":device["device_id"]}, member)[0], 404)
        self.assertEqual(self.request("/api/status", sent, member)[0], 404)
        code = self.request("/api/pair-code", browser=member)[1]["code"]
        added = self.request("/api/pair", {"code":code,"name":"Member PC","platform":"Ubuntu"})[1]
        self.assertEqual([d["id"] for d in self.request("/api/devices", browser=member)[1]["devices"]], [added["device_id"]])
        self.assertEqual([d["id"] for d in self.request("/api/devices", browser=True)[1]["devices"]], [device["device_id"]])

    def test_account_password_changes_revoke_other_sessions(self):
        self.login()
        other_admin = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.assertEqual(self.request("/api/login", {"username":"admin","password":self.password}, other_admin)[0], 200)
        admin_password = "ch4nge"
        self.assertEqual(self.request("/api/account/password", {"current_password":"bad", "password":admin_password}, True)[0], 403)
        change = {"current_password": self.password, "password": admin_password}
        self.assertEqual(self.request("/api/account/password", {**change, "password": admin_password[:5]}, True)[0], 400)
        self.assertEqual(self.request("/api/account/password", change, True)[0], 200)
        self.assertEqual(self.request("/api/devices", browser=True)[0], 200)
        self.assertEqual(self.request("/api/devices", browser=other_admin)[0], 401)
        self.assertEqual(self.request("/api/login", {"username":"admin","password":self.password})[0], 401)
        self.assertEqual(self.request("/api/login", {"username":"admin","password":admin_password})[0], 200)
        user = {"username":"member","password":"1nit42"}
        self.assertEqual(self.request("/api/admin/users/add", {**user, "password": user["password"][:5]}, True)[0], 400)
        self.assertEqual(self.request("/api/admin/users/add", user, True)[0], 200)
        member = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.assertEqual(self.request("/api/login", user, member)[0], 200)
        pairing_code = self.request("/api/pair-code", browser=member)[1]["code"]
        password = "r3set4"
        self.assertEqual(self.request("/api/admin/users/password", {**user, "password": password[:5]}, True)[0], 400)
        self.assertEqual(self.request("/api/admin/users/password", {**user,"password":password}, True)[0], 200)
        self.assertEqual(self.request("/api/devices", browser=member)[0], 401)
        self.assertEqual(self.request("/api/pair", {"code":pairing_code,"name":"PC","platform":"Windows"})[0], 403)
        self.assertEqual(self.request("/api/login", user)[0], 401)
        self.assertEqual(self.request("/api/login", {**user,"password":password})[0], 200)

    def test_auto_enter_capability_and_submit_delivery(self):
        self.login();legacy=self.pair("Legacy");modern=self.pair("Modern","Ubuntu")
        self.poll(legacy)
        self.assertFalse(self.request("/api/devices",browser=True)[1]["devices"][0]["auto_enter"])
        self.assertEqual(self.send(legacy,"test","normal",submit=True)[0],400)
        self.poll(modern,modes=["clipboard"],auto_enter=True)
        devs={d["id"]:d for d in self.request("/api/devices",browser=True)[1]["devices"]}
        self.assertFalse(devs[modern["device_id"]]["auto_enter"])
        self.assertEqual(self.send(modern,"test","clipboard",submit=True)[0],400)
        self.poll(modern,modes=["clipboard","normal","terminal"],auto_enter=True)
        devs={d["id"]:d for d in self.request("/api/devices",browser=True)[1]["devices"]}
        self.assertTrue(devs[modern["device_id"]]["auto_enter"])
        self.assertEqual(self.send(modern,"test","normal",submit="yes")[0],400)
        self.assertEqual(self.send(modern,"test","clipboard",submit=True)[0],400)
        code,sent=self.send(modern,"运行\n检查","terminal",submit=True);self.assertEqual(code,200)
        msg=self.poll(modern,modes=["clipboard","normal","terminal"],auto_enter=True)[1]["message"]
        self.assertEqual(msg["text"],"运行 检查")
        self.assertTrue(msg["submit"])
        code,_=self.request("/api/agent/ack",{"device_id":modern["device_id"],"message_id":sent["message_id"],"status":"submit_requested"},secret=modern["token"])
        self.assertEqual(code,200)
        self.assertEqual(self.request("/api/status",{"message_id":sent["message_id"]},True)[1]["status"],"submit_requested")
        code,sent2=self.send(modern,"降级测试","normal",submit=True);self.assertEqual(code,200)
        self.assertIsNone(self.poll(modern,modes=["clipboard","normal","terminal"],auto_enter=False)[1]["message"])
        st=self.request("/api/status",{"message_id":sent2["message_id"]},True)[1]
        self.assertEqual(st["status"],"failed")
        self.assertEqual(st["detail"],"客户端不支持自动回车")
        code,sent3=self.send(legacy,"兼容测试","normal");self.assertEqual(code,200)
        self.assertFalse(self.poll(legacy)[1]["message"]["submit"])

if __name__=="__main__":unittest.main()
