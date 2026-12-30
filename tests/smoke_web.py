"""Optional mobile browser smoke test (requires Playwright + Chromium)."""
import json, os, pathlib, re, sys, tempfile, threading, urllib.request
from playwright.sync_api import expect, sync_playwright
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
        phone_context=browser.new_context(viewport={"width":390,"height":844},device_scale_factor=1,is_mobile=True,has_touch=True,color_scheme="light")
        page=phone_context.new_page()
        errors=[]; page.on("pageerror",lambda err:errors.append(str(err)))
        admin_password = "s3tPwd"
        page.goto(base)
        theme=page.get_by_role("switch",name="暗色模式")
        expect(theme).not_to_be_checked()
        expect(page.locator("html")).to_have_attribute("data-theme","light")
        theme.check()
        expect(page.locator("html")).to_have_attribute("data-theme","dark")
        assert page.locator("html").evaluate("root => getComputedStyle(root).backgroundColor")=="rgb(14, 14, 16)"
        page.reload()
        expect(theme).to_be_checked()
        theme.uncheck()
        expect(page.locator("html")).to_have_attribute("data-theme","light")
        assert page.locator("html").evaluate("root => getComputedStyle(root).backgroundColor")=="rgb(247, 247, 249)"
        page.locator("#setup-code").fill(relay.accounts.setup_path.read_text().strip())
        page.locator("#setup-username").fill("admin")
        setup_password = page.locator("#setup-password")
        setup_password.press_sequentially(admin_password[:5])
        assert setup_password.evaluate("field => field.validity.tooShort")
        setup_password.press_sequentially(admin_password[5:])
        assert setup_password.evaluate("field => field.validity.valid")
        page.locator("#setup-confirm").fill(admin_password)
        page.locator("#setup-form button").click()
        page.locator("#workspace").wait_for(state="visible")
        page.locator("#users-panel summary").click()
        page.locator("#open-registration").check()
        page.get_by_text("已开放自主注册。").wait_for()
        page.locator("#add-username").fill("invited")
        page.locator("#add-password").fill("1nit42")
        page.locator("#add-user-form button").click()
        page.get_by_text("已添加用户 invited。").wait_for()
        page.locator("#reset-username").select_option("invited")
        page.locator("#reset-password").fill("r3set4")
        page.locator("#reset-user-form button").click()
        page.get_by_text("密码已重置，该用户需重新登录。").wait_for()
        member=browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
        member.on("pageerror",lambda err:errors.append(str(err)))
        member.goto(base)
        member.locator("#register-panel summary").click()
        member.locator("#register-username").fill("selfregistered")
        member.locator("#register-password").fill("n3wPwd")
        member.locator("#register-confirm").fill("n3wPwd")
        member.locator("#register-form button").click()
        member.locator("#workspace").wait_for(state="visible")
        assert not member.locator("#users-panel").is_visible()
        member.locator("#account-summary").click()
        member.locator("#current-password").fill("n3wPwd")
        member.locator("#new-password").fill("ch4nge")
        member.locator("#new-confirm").fill("ch4nge")
        member.locator("#password-form button").click()
        member.get_by_text("密码已修改，其他登录会话已退出。").wait_for()
        member.locator("#logout").click()
        member.locator("#username").fill("selfregistered")
        member.locator("#password").fill("ch4nge")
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
            available_modes = ["clipboard"] if name == "Windows 电脑 1" else ["clipboard", "normal", "terminal"]
            post("/api/agent/poll",{"device_id":d["device_id"],"modes":available_modes,"auto_enter":len(available_modes)>1},d["token"])
            page.locator("#close-pair").click()
        page.get_by_role("button",name=re.compile("Windows 电脑 2.*Windows.*在线")).wait_for()
        page.get_by_role("button",name=re.compile("Windows 电脑 2.*Windows.*在线")).click()
        def mode(name):
            return page.locator(f'#mode input[value="{name}"]')
        auto=page.get_by_role("switch",name="说完自动输入到电脑")
        auto_enter=page.get_by_role("switch",name="发送后自动回车")
        expect(auto).to_be_checked()
        expect(auto_enter).not_to_be_checked()
        expect(mode("normal")).to_be_checked()
        auto_enter.check()
        expect(auto_enter).to_be_checked()
        expect(auto).not_to_be_checked()
        auto.check()
        expect(auto).to_be_checked()
        expect(auto_enter).not_to_be_checked()
        auto.uncheck()
        textarea=page.locator("#message")
        mode("terminal").check();textarea.fill("帮我检查 Docker Compose 配置\n不要直接修改")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.screenshot(path="/tmp/voicelink-mobile.png",full_page=True)
        page.locator("#send").click();page.wait_for_timeout(350)
        for device, available_modes in zip(creds[:2], (["clipboard", "normal", "terminal"], ["clipboard"])):
            assert post("/api/agent/poll",{"device_id":device["device_id"],"modes":available_modes},device["token"])["message"] is None
        d=creds[2];m=post("/api/agent/poll",{"device_id":d["device_id"],"modes":["clipboard","normal","terminal"]},d["token"])["message"]
        assert m["text"]=="帮我检查 Docker Compose 配置 不要直接修改"
        post("/api/agent/ack",{"device_id":d["device_id"],"message_id":m["id"],"status":"paste_requested"},d["token"])
        page.get_by_text("已发送粘贴按键，请检查电脑当前窗口。").wait_for()
        ubuntu=creds[0]
        modes=["clipboard","normal","terminal"]
        def poll(device):
            return post("/api/agent/poll",{"device_id":device["device_id"],"modes":modes,"auto_enter":True},device["token"])["message"]
        page.get_by_role("button",name=re.compile("Windows 电脑 1.*Windows.*在线")).click()
        expect(auto).to_be_disabled()
        expect(auto_enter).to_be_disabled()
        page.get_by_text("请先在电脑接收端允许自动粘贴。").first.wait_for()
        page.get_by_role("button",name=re.compile("Windows 电脑 2.*Windows.*在线")).click()
        mode("normal").check()
        auto.check()
        page.reload()
        expect(auto).to_be_checked()
        with page.expect_response(lambda response: response.url.endswith("/api/send") and response.ok,timeout=6000):
            textarea.fill("说完后自动输入到 Windows")
        windows_message=poll(d)
        assert windows_message["mode"]=="normal" and windows_message["text"]=="说完后自动输入到 Windows"
        assert poll(ubuntu) is None
        post("/api/agent/ack",{"device_id":d["device_id"],"message_id":windows_message["id"],"status":"paste_requested"},d["token"])
        page.get_by_text("已请求自动粘贴，请在电脑输入框确认文字后按回车。").wait_for()
        assert textarea.input_value()==""
        poll(ubuntu)
        page.get_by_role("button",name=re.compile("Ubuntu Desktop.*Ubuntu.*在线")).click()
        assert auto.is_checked() and mode("normal").is_checked()
        assert page.get_by_role("group",name="输入方式").get_by_role("radio").count()==3
        mode("normal").press("ArrowRight")
        assert mode("terminal").is_checked()
        page.reload()
        auto.wait_for(state="visible")
        assert auto.is_checked() and mode("terminal").is_checked()
        auto.uncheck()
        page.reload()
        auto.wait_for(state="visible")
        assert not auto.is_checked() and mode("terminal").is_checked()
        auto.check()
        mode("clipboard").check()
        assert not auto.is_checked()
        mode("terminal").check()
        assert auto.is_checked()

        auto_enter.check()
        expect(auto).not_to_be_checked()
        expect(page.locator("#send")).to_have_text("发送并回车到 Ubuntu Desktop")
        textarea.fill("点发送后自动回车")
        page.locator("#send").click();page.wait_for_timeout(350)
        enter_msg=poll(ubuntu)
        assert enter_msg["submit"] is True and enter_msg["text"]=="点发送后自动回车"
        post("/api/agent/ack",{"device_id":ubuntu["device_id"],"message_id":enter_msg["id"],"status":"submit_requested"},ubuntu["token"])
        page.get_by_text("已发送粘贴并自动回车，请查看电脑当前窗口。").wait_for()
        assert textarea.input_value()==""
        page.reload()
        expect(auto_enter).to_be_checked()
        expect(auto).not_to_be_checked()
        auto.check()
        expect(auto_enter).not_to_be_checked()
        poll(d)
        with relay.lock:
            relay.seen[ubuntu["device_id"]]=0
        page.reload()
        page.get_by_role("button",name=re.compile("Ubuntu Desktop.*Ubuntu.*离线")).wait_for()
        assert page.locator("#devices").get_by_role("button",name=re.compile("Ubuntu Desktop")).get_attribute("aria-pressed")=="true"
        assert auto.is_disabled() and not auto.is_checked()
        textarea.fill("原来的草稿")
        poll(ubuntu)
        expect(auto).to_be_checked()
        page.wait_for_timeout(2200)
        assert poll(ubuntu) is None and poll(d) is None
        textarea.fill("切到后台时保留草稿")
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        page.wait_for_timeout(2200)
        assert poll(ubuntu) is None and auto.is_checked()
        assert textarea.input_value()=="切到后台时保留草稿"
        page.locator("#clear").click()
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
        page.get_by_text("已请求自动粘贴，请在电脑输入框确认文字后按回车。").wait_for()
        assert textarea.input_value()==""
        assert auto.is_checked()
        poll(d)
        textarea.fill("切换设备时保留草稿")
        page.get_by_role("button",name=re.compile("Windows 电脑 2.*Windows.*在线")).click()
        page.wait_for_timeout(2200)
        assert poll(ubuntu) is None and poll(d) is None
        assert auto.is_checked() and textarea.input_value()=="切换设备时保留草稿"
        page.get_by_role("button",name=re.compile("Ubuntu Desktop.*Ubuntu.*在线")).click()
        theme.check()
        page.close()
        page=phone_context.new_page()
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.goto(base)
        expect(page.locator("#auto-send")).to_be_checked()
        expect(page.locator('#mode input[value="terminal"]')).to_be_checked()
        expect(page.get_by_role("switch",name="暗色模式")).to_be_checked()
        expect(page.locator("html")).to_have_attribute("data-theme","dark")
        assert not errors,errors
        print("PASS: Windows and Ubuntu auto-input, clipboard-only guard, saved settings, password length, themes, and send cancellation")
        browser.close()
    http.shutdown();http.server_close()
