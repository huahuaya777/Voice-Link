"""Optional mobile browser smoke test (requires Playwright + Chromium)."""
import json, os, pathlib, re, sys, tempfile, threading, urllib.request
from playwright.sync_api import sync_playwright
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"server"))
import server
with tempfile.TemporaryDirectory() as tmp:
    relay=server.Relay(tmp)
    http=server.ThreadingHTTPServer(("127.0.0.1",0),server.Handler);http.relay=relay
    threading.Thread(target=http.serve_forever,daemon=True).start()
    base=f"http://127.0.0.1:{http.server_port}"
    def post(path,body,secret=None):
        h={"Content-Type":"application/json"}
        if secret:h["Authorization"]="Bearer "+secret
        with urllib.request.urlopen(urllib.request.Request(base+path,data=json.dumps(body).encode(),headers=h),timeout=4) as r:return json.load(r)
    with sync_playwright() as p:
        browser=p.chromium.launch(**({"executable_path":os.environ["CHROMIUM_PATH"]} if os.environ.get("CHROMIUM_PATH") else {}),args=["--no-sandbox"])
        page=browser.new_page(viewport={"width":390,"height":844},device_scale_factor=1,is_mobile=True,has_touch=True)
        errors=[]; page.on("pageerror",lambda err:errors.append(str(err)))
        admin_password = "first-admin-password"
        page.goto(base)
        page.locator("#setup-code").fill(relay.accounts.setup_path.read_text().strip())
        page.locator("#setup-username").fill("admin")
        page.locator("#setup-password").fill(admin_password)
        page.locator("#setup-confirm").fill(admin_password)
        page.locator("#setup-form button").click()
        page.locator("#workspace").wait_for(state="visible")
        page.locator("#users-panel summary").click()
        page.locator("#open-registration").check()
        page.get_by_text("已开放自主注册。").wait_for()
        page.locator("#add-username").fill("invited")
        page.locator("#add-password").fill("initial-invited-password")
        page.locator("#add-user-form button").click()
        page.get_by_text("已添加用户 invited。").wait_for()
        page.locator("#reset-username").select_option("invited")
        page.locator("#reset-password").fill("reset-invited-password")
        page.locator("#reset-user-form button").click()
        page.get_by_text("密码已重置，该用户需重新登录。").wait_for()
        member=browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
        member.on("pageerror",lambda err:errors.append(str(err)))
        member.goto(base)
        member.locator("#register-panel summary").click()
        member.locator("#register-username").fill("selfregistered")
        member.locator("#register-password").fill("first-member-password")
        member.locator("#register-confirm").fill("first-member-password")
        member.locator("#register-form button").click()
        member.locator("#workspace").wait_for(state="visible")
        assert not member.locator("#users-panel").is_visible()
        member.locator("#account-summary").click()
        member.locator("#current-password").fill("first-member-password")
        member.locator("#new-password").fill("second-member-password")
        member.locator("#new-confirm").fill("second-member-password")
        member.locator("#password-form button").click()
        member.get_by_text("密码已修改，其他登录会话已退出。").wait_for()
        member.locator("#logout").click()
        member.locator("#username").fill("selfregistered")
        member.locator("#password").fill("second-member-password")
        member.locator("#login-form button").click()
        member.locator("#workspace").wait_for(state="visible")
        assert member.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        member.close()
        page.locator("#users-panel summary").click()
        creds=[]
        for name,platform in [("Ubuntu Desktop","Ubuntu"),("Windows 电脑 1","Windows"),("Windows 电脑 2","Windows")]:
            page.locator("#pair").click()
            page.locator("#pair-code").wait_for(state="visible")
            code=page.locator("#pair-code").inner_text()
            d=post("/api/pair",{"code":code,"name":name,"platform":platform});creds.append(d)
            post("/api/agent/poll",{"device_id":d["device_id"],"modes":["clipboard","normal","terminal"]},d["token"])
            page.locator("#close-pair").click()
        page.get_by_role("button",name=re.compile("Windows 电脑 2.*Windows.*在线")).wait_for()
        page.get_by_role("button",name=re.compile("Windows 电脑 2.*Windows.*在线")).click()
        page.locator("#mode").select_option("terminal");page.locator("#message").fill("帮我检查 Docker Compose 配置\n不要直接修改")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.screenshot(path="/tmp/voicelink-mobile.png",full_page=True)
        page.locator("#send").click();page.wait_for_timeout(350)
        for d in creds[:2]:assert post("/api/agent/poll",{"device_id":d["device_id"],"modes":["clipboard","normal","terminal"]},d["token"])["message"] is None
        d=creds[2];m=post("/api/agent/poll",{"device_id":d["device_id"],"modes":["clipboard","normal","terminal"]},d["token"])["message"]
        assert m["text"]=="帮我检查 Docker Compose 配置 不要直接修改"
        post("/api/agent/ack",{"device_id":d["device_id"],"message_id":m["id"],"status":"paste_requested"},d["token"])
        page.get_by_text("已发送粘贴按键，请检查电脑当前窗口。").wait_for()
        auto=page.locator("#auto-send")
        assert auto.is_disabled()
        ubuntu=creds[0]
        modes=["clipboard","normal","terminal"]
        def poll(device):
            return post("/api/agent/poll",{"device_id":device["device_id"],"modes":modes},device["token"])["message"]
        poll(ubuntu)
        page.get_by_role("button",name=re.compile("Ubuntu Desktop.*Ubuntu.*在线")).click()
        textarea=page.locator("#message")
        page.locator("#clear").click()
        auto.check()
        page.locator("#mode").select_option("terminal")
        textarea.dispatch_event("compositionstart")
        textarea.fill("这句话还在识别")
        page.wait_for_timeout(2200)
        assert poll(ubuntu) is None
        textarea.fill("检查中文输入\n然后保留回车")
        with page.expect_response(lambda response: response.url.endswith("/api/send") and response.ok,timeout=6000):
            textarea.dispatch_event("compositionend")
        auto_message=poll(ubuntu)
        assert auto_message["text"]=="检查中文输入 然后保留回车"
        assert auto_message["mode"]=="terminal"
        assert poll(d) is None
        post("/api/agent/ack",{"device_id":ubuntu["device_id"],"message_id":auto_message["id"],"status":"paste_requested"},ubuntu["token"])
        page.get_by_text("已请求自动粘贴，请在 Ubuntu 输入框确认文字后按回车。").wait_for()
        assert textarea.input_value()==""
        assert auto.is_checked()
        textarea.fill("切换设备时保留草稿")
        page.get_by_role("button",name=re.compile("Windows 电脑 2.*Windows.*在线")).click()
        page.wait_for_timeout(2200)
        assert poll(ubuntu) is None and poll(d) is None
        assert not auto.is_checked() and textarea.input_value()=="切换设备时保留草稿"
        assert not errors,errors
        print("PASS: mobile account setup, Chinese relay, automatic dictation and cancellation on device switch")
        browser.close()
    http.shutdown();http.server_close()
