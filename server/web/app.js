"use strict";
const $=id=>document.getElementById(id);
let devices=[], selected="", sending=false, loggedIn=false, generation=0;
const DICTATION_IDLE_MS=2000;
const modeChoices=[...$("mode").querySelectorAll("input")];
function modeHint(mode,submit){
    if(mode==="clipboard")return "保留换行，发送后在电脑手动粘贴。";
    if(mode==="normal")return submit?"用 Ctrl+V 粘贴到当前输入框，随后自动按回车。":"用 Ctrl+V 粘贴到当前输入框，提交由你确认。";
    return submit?"用 Ctrl+Shift+V 粘贴到终端，随后自动按回车。":"用 Ctrl+Shift+V 粘贴到终端，回车由你确认。";
}
let autoTarget="", autoEnterTarget="", autoTimer=null, composing=false, autoPaused=false;
let preferenceKey="", preferences={device:"",auto:true,autoEnter:false,modes:{}}, lastDeviceRender="";
const stateLabels={queued:"正在等待接收端…",claimed:"接收端已取走文字…",clipboard_ready:"已写入电脑剪贴板，请在目标窗口粘贴。",paste_requested:"已发送粘贴按键，请检查电脑当前窗口。",submit_requested:"已发送粘贴并自动回车，请查看电脑当前窗口。",failed:"接收失败",expired:"发送已过期；请检查电脑，不会自动重发。"};
function notice(id,msg,error=false){const e=$(id);e.textContent=msg;e.classList.toggle("error",error)}
async function api(path,data={}){const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data),credentials:"same-origin",cache:"no-store"});const b=await r.json();if(!r.ok){const err=new Error(b.error||"请求失败");err.code=r.status;throw err}return b}

function readStorage(key){
    try{return localStorage.getItem(key)}catch{return null}
}

const systemTheme=matchMedia("(prefers-color-scheme: dark)");
let themeChoice=readStorage("vl:theme");

function applyTheme(){
    const dark=themeChoice==="dark"||(themeChoice!=="light"&&systemTheme.matches);
    const root=document.documentElement;
    root.dataset.theme=dark?"dark":"light";
    $("theme-switch").checked=dark;
    $("theme-name").textContent=dark?"暗色":"亮色";
    $("theme-color").content=getComputedStyle(root).getPropertyValue("--bg").trim();
}

$("theme-switch").onchange=()=>{
    themeChoice=$("theme-switch").checked?"dark":"light";
    try{localStorage.setItem("vl:theme",themeChoice)}catch{}
    applyTheme();
};
systemTheme.addEventListener?.("change",applyTheme);
applyTheme();

function loadPreferences(user){
    preferenceKey=user?`vl:input:${user.username}`:"";
    let saved;
    try{saved=preferenceKey?JSON.parse(readStorage(preferenceKey)):null}catch{}
    const modes=saved?.modes;
    const autoEnter=saved?.autoEnter===true;
    preferences={
        device:typeof saved?.device==="string"?saved.device:"",
        auto:autoEnter?false:saved?.auto!==false,
        autoEnter,
        modes:modes&&typeof modes==="object"?modes:{},
    };
    selected=preferences.device;
}

function savePreferences(){
    try{if(preferenceKey)localStorage.setItem(preferenceKey,JSON.stringify(preferences))}catch{}
}

function setLogged(user){
    loggedIn=Boolean(user);
    generation++;
    loadPreferences(user);
    cancelAutoTimer();
    autoTarget="";
    autoEnterTarget="";
    autoPaused=false;
    $("login").hidden=loggedIn;
    $("workspace").hidden=!loggedIn;
    $("logout").hidden=!loggedIn;
    $("account-summary").textContent=user?`账号 · ${user.username}`:"账号";
    $("users-panel").hidden=!user?.admin;
    if(!user){
        composing=false;
        devices=[];
        sending=false;
        $("message").value="";
        $("pair-code").textContent="";
        $("pair-panel").hidden=true;
        $("users-panel").open=false;
        $("account-panel").open=false;
        $("open-registration").disabled=true;
        $("reset-user-form").hidden=true;
        for(const id of ["password-form","add-user-form","reset-user-form"])$(id).reset();
        for(const id of ["status","account-notice","users-notice"])notice(id,"");
        updateCount();
    }
}
function el(tag,cls,text){let e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e}
function currentDevice(){return devices.find(device=>device.id===selected)}
function pasteMode(device){return device?.modes.find(mode=>mode==="normal"||mode==="terminal")}

function currentMode(device){
    const saved=preferences.modes[device?.id];
    if(device?.modes.includes(saved))return saved;
    return pasteMode(device)||"clipboard";
}

function selectDevice(id){
    if(id===selected)return;
    cancelAutoTimer();
    autoPaused=false;
    selected=id;
    preferences.device=id;
    savePreferences();
    render();
}

function renderDevices(){
    const area=$("devices");
    const focusedDevice=area.contains(document.activeElement)?document.activeElement.dataset.device:null;
    const admin=$("device-admin");
    area.replaceChildren();
    admin.replaceChildren();
    if(!devices.length)area.append(el("div","empty","还没有配对电脑。点击「添加设备」开始。"));
    for(const device of devices){
        const button=el("button","device"+(selected===device.id?" selected":""));
        button.type="button";
        button.dataset.device=device.id;
        button.setAttribute("aria-pressed",String(selected===device.id));
        button.disabled=!device.online||sending;
        const text=el("span","device-copy");
        text.append(el("span","device-name",device.name),el("span","device-platform",device.platform));
        const state=el("span","device-state"+(device.online?" online":""));
        state.append(el("i","dot"),document.createTextNode(device.online?"在线":"离线"));
        button.append(el("span","device-icon"),text,state);
        button.onclick=()=>selectDevice(device.id);
        area.append(button);
        if(device.id===focusedDevice&&!button.disabled)button.focus({preventScroll:true});

        const row=el("div","admin-row");
        const rename=el("button","quiet","重命名");
        rename.onclick=async()=>{
            const name=prompt("新的设备名称",device.name);
            if(!name?.trim())return;
            try{await api("/api/rename",{device_id:device.id,name});await refresh()}catch(error){alert(error.message)}
        };
        const remove=el("button","quiet remove","移除");
        remove.onclick=async()=>{
            if(!confirm("移除此设备并撤销它的连接凭据？"))return;
            try{await api("/api/remove",{device_id:device.id});await refresh()}catch(error){alert(error.message)}
        };
        row.append(el("span","",device.name),rename,remove);
        admin.append(row);
    }
}

function render(){
    if(!selected&&!preferences.device){
        const legacy=readStorage("vl:lastDevice");
        const first=devices.find(device=>device.id===legacy)||devices.find(device=>device.online);
        if(first){
            selected=first.id;
            preferences.device=selected;
            savePreferences();
        }
    }
    const signature=JSON.stringify([devices,selected,sending]);
    if(signature!==lastDeviceRender){
        lastDeviceRender=signature;
        renderDevices();
    }
    update();
}

function update(){
    const device=currentDevice(), mode=currentMode(device);
    for(const choice of modeChoices){
        choice.disabled=sending||!device?.modes.includes(choice.value);
        choice.checked=mode===choice.value;
    }
    $("mode-track").dataset.mode=mode;
    const available=device?.online&&Boolean(pasteMode(device));
    const enterAvailable=available&&Boolean(device?.auto_enter);
    const enterTarget=enterAvailable&&preferences.autoEnter&&mode!=="clipboard"?device.id:"";
    const target=available&&preferences.auto&&!preferences.autoEnter&&!autoPaused&&mode!=="clipboard"?device.id:"";
    if(autoTarget!==target){
        cancelAutoTimer();
        autoTarget=target;
    }
    autoEnterTarget=enterTarget;
    $("mode-hint").textContent=device?modeHint(mode,Boolean(enterTarget)):"选择接收设备后，查看可用的输入方式。";
    $("send").disabled=sending||!device?.online||!$("message").value.trim();
    $("send").textContent=sending?"正在发送…":device?(enterTarget?"发送并回车到 "+device.name:"发送到 "+device.name):"发送到选中设备";
    $("message").readOnly=sending;
    $("clear").disabled=sending||!$("message").value;

    $("auto-send").checked=Boolean(autoTarget);
    $("auto-send").disabled=sending||!available;
    let autoNote;
    if(autoTarget){
        autoNote="文字稳定约 2 秒后，自动粘贴到当前输入框，不自动回车。";
    }else if(!device?.online){
        autoNote="选中在线的电脑后可用。";
    }else if(!available){
        autoNote="请先在电脑接收端允许自动粘贴。";
    }else if(autoPaused){
        autoNote="上次自动发送已暂停，确认电脑状态后可重新打开。";
    }else if(preferences.autoEnter){
        autoNote="打开后改为说完自动粘贴，并关闭自动回车。";
    }else if(mode==="clipboard"){
        autoNote="打开开关可切到自动粘贴。";
    }else{
        autoNote="打开后，文字稳定约 2 秒会自动发到所选电脑。";
    }
    if($("auto-note").textContent!==autoNote)$("auto-note").textContent=autoNote;

    $("auto-enter").checked=Boolean(autoEnterTarget);
    $("auto-enter").disabled=sending||!enterAvailable;
    let enterNote;
    if(autoEnterTarget){
        enterNote="点发送粘贴后自动按回车，已关闭说完自动发送。";
    }else if(!device?.online){
        enterNote="选中在线的电脑后可用。";
    }else if(!available){
        enterNote="请先在电脑接收端允许自动粘贴。";
    }else if(!enterAvailable){
        enterNote="请将电脑接收端更新到 1.4.0 后可用。";
    }else if(mode==="clipboard"){
        enterNote="打开开关可切到自动粘贴并自动回车。";
    }else{
        enterNote="打开后，点发送会自动在电脑按回车（与说完自动输入互斥）。";
    }
    if($("auto-enter-note").textContent!==enterNote)$("auto-enter-note").textContent=enterNote;
}
function updateCount(){$("counter").textContent=[...$("message").value].length+" / 20000";update()}
async function showAuth(){
    setLogged(null);
    const gen=generation;
    try{
        const options=await api("/api/auth/options");
        if(gen!==generation)return;
        $("login-fields").hidden=options.setup_required&&!options.legacy_login;
        $("legacy-note").hidden=!options.legacy_login;
        $("setup-panel").hidden=!options.setup_required;
        $("setup-panel").open=options.setup_required&&!options.legacy_login;
        $("register-panel").hidden=!options.registration_open;
        if(options.legacy_login&&!$("username").value)$("username").value="admin";
    }catch(error){
        if(gen===generation)notice("login-error",error.message,true);
    }
}

async function refresh(){if(!loggedIn)return;const gen=generation;try{const b=await api("/api/devices");if(gen!==generation)return;devices=b.devices;render()}catch(e){if(gen!==generation)return;if(e.code===401)await showAuth();else{devices=devices.map(d=>({...d,online:false}));render();if(!sending)notice("status","连接服务器失败，正在等待重连",true)}}}

function bindForm(id,path,noticeId,onSuccess){
    $(id).onsubmit=async event=>{
        event.preventDefault();
        const form=event.currentTarget;
        const button=event.submitter||form.querySelector('button[type="submit"]');
        if(button.disabled)return;
        const values=Object.fromEntries(new FormData(form));
        if("confirmation" in values&&values.password!==values.confirmation){
            notice(noticeId,"两次输入的密码不一致",true);
            return;
        }
        delete values.confirmation;
        button.disabled=true;
        try{
            const result=await api(path,values);
            form.reset();
            await onSuccess(result);
        }catch(error){
            notice(noticeId,error.message,true);
            if(error.code===409&&path==="/api/setup")await showAuth();
        }finally{button.disabled=false}
    };
}

async function signedIn(result){
    notice("login-error","");
    setLogged(result.user);
    await refresh();
}

bindForm("login-form","/api/login","login-error",signedIn);
bindForm("setup-form","/api/setup","login-error",signedIn);
bindForm("register-form","/api/register","login-error",signedIn);
bindForm("password-form","/api/account/password","account-notice",()=>notice("account-notice","密码已修改，其他登录会话已退出。"));

async function refreshUsers(){
    const gen=generation;
    try{
        const result=await api("/api/admin/users");
        if(gen!==generation)return;
        $("open-registration").checked=result.registration_open;
        $("open-registration").disabled=false;
        const users=result.users.filter(user=>!user.admin);
        $("reset-username").replaceChildren(...users.map(user=>new Option(user.username,user.username)));
        $("reset-user-form").hidden=!users.length;
    }catch(error){
        if(gen===generation)notice("users-notice",error.message,true);
    }
}

$("users-panel").ontoggle=()=>{if($("users-panel").open&&!$("users-panel").hidden)refreshUsers()};
$("open-registration").onchange=async event=>{
    const control=event.currentTarget;
    const enabled=control.checked;
    control.disabled=true;
    try{
        await api("/api/admin/registration",{enabled});
        notice("users-notice",enabled?"已开放自主注册。":"已关闭自主注册。");
    }catch(error){
        control.checked=!enabled;
        notice("users-notice",error.message,true);
    }finally{control.disabled=false}
};
bindForm("add-user-form","/api/admin/users/add","users-notice",async(result)=>{
    notice("users-notice",`已添加用户 ${result.user.username}。`);
    await refreshUsers();
});
bindForm("reset-user-form","/api/admin/users/password","users-notice",()=>notice("users-notice","密码已重置，该用户需重新登录。"));

$("logout").onclick=async()=>{try{await api("/api/logout")}catch{}await showAuth()};
$("pair").onclick=async()=>{try{const a=await api("/api/pair-code");$("pair-code").textContent=a.code;$("pair-panel").hidden=false;notice("pair-note","有效时间：5 分钟")}catch(e){notice("status",e.message,true)}};
$("close-pair").onclick=()=>{$("pair-panel").hidden=true;$("pair-code").textContent=""};
$("copy-code").onclick=async()=>{try{await navigator.clipboard.writeText($("pair-code").textContent);notice("pair-note","配对码已复制")}catch{notice("pair-note","请长按配对码并手动复制（HTTP 页面可能无法自动复制）。")}};

function cancelAutoTimer(){
    clearTimeout(autoTimer);
    autoTimer=null;
}

function scheduleAuto(){
    cancelAutoTimer();
    if(!autoTarget||composing||sending||!$("message").value.trim())return;
    const target=autoTarget;
    autoTimer=setTimeout(()=>{
        autoTimer=null;
        if(!document.hidden&&autoTarget===target&&selected===target&&!composing)sendText(true);
    },DICTATION_IDLE_MS);
}

$("auto-send").onchange=()=>{
    const device=currentDevice(), automaticMode=pasteMode(device);
    preferences.auto=$("auto-send").checked;
    if(preferences.auto)preferences.autoEnter=false;
    autoPaused=false;
    if(preferences.auto&&currentMode(device)==="clipboard"&&automaticMode)preferences.modes[device.id]=automaticMode;
    savePreferences();
    update();
};

$("auto-enter").onchange=()=>{
    const device=currentDevice(), automaticMode=pasteMode(device);
    preferences.autoEnter=$("auto-enter").checked;
    if(preferences.autoEnter)preferences.auto=false;
    autoPaused=false;
    if(preferences.autoEnter&&currentMode(device)==="clipboard"&&automaticMode)preferences.modes[device.id]=automaticMode;
    savePreferences();
    update();
};

$("message").addEventListener("input",event=>{
    updateCount();
    if(event.isComposing)cancelAutoTimer();
    else scheduleAuto();
});
$("message").addEventListener("compositionstart",()=>{composing=true;cancelAutoTimer()});
$("message").addEventListener("compositionend",()=>{composing=false;updateCount();scheduleAuto()});
$("mode").addEventListener("change",event=>{
    if(!selected||!event.target.checked)return;
    cancelAutoTimer();
    preferences.modes[selected]=event.target.value;
    savePreferences();
    update();
});
document.addEventListener("visibilitychange",()=>{
    cancelAutoTimer();
    if(!document.hidden)refresh();
});
window.addEventListener("pagehide",cancelAutoTimer);
$("clear").onclick=()=>{cancelAutoTimer();$("message").value="";updateCount();notice("status","")};
$("send").onclick=()=>sendText(Boolean(autoTarget));

async function sendText(automatic){
    const device=currentDevice();
    const mode=currentMode(device), text=$("message").value;
    if(sending||!device?.online||!device.modes.includes(mode)||!text.trim())return;
    if(automatic&&(autoTarget!==device.id||mode==="clipboard"))return;
    const submit=Boolean(!automatic&&autoEnterTarget===device.id&&mode!=="clipboard");
    const gen=generation;
    let pasted=false, submitted=false;
    cancelAutoTimer();
    sending=true;
    render();
    notice("status","正在向服务器提交…");
    try{
        const sent=await api("/api/send",{device_id:device.id,mode,text,submit});
        for(let i=0;i<28;i++){
            if(gen!==generation)return;
            const receipt=await api("/api/status",{message_id:sent.message_id});
            if(gen!==generation)return;
            const done=!["queued","claimed"].includes(receipt.status);
            pasted=receipt.status==="paste_requested";
            submitted=receipt.status==="submit_requested";
            let note=stateLabels[receipt.status]||receipt.status;
            if(pasted&&automatic)note="已请求自动粘贴，请在电脑输入框确认文字后按回车。";
            else if(pasted&&submit)note="已发送粘贴按键，请手动按回车。";
            const details=receipt.detail?" · "+receipt.detail:"";
            notice("status",note+details,["failed","expired"].includes(receipt.status));
            if(done){
                if(((pasted&&automatic)||(submitted&&submit))&&$("message").value===text){
                    $("message").value="";
                    updateCount();
                }
                return;
            }
            await new Promise(resolve=>setTimeout(resolve,850));
        }
        notice("status","暂未收到确认；请检查电脑，不自动重发。",true);
    }catch(error){
        if(gen===generation)notice("status",error.message+"（如连接中断，请先检查电脑是否已接收）",true);
    }finally{
        if(gen===generation){
            if(automatic&&!pasted){
                autoPaused=true;
                $("status").append(" · 自动发送已暂停");
            }
            sending=false;
            render();
        }
    }
}
(async()=>{try{const d=await api("/api/devices");setLogged(d.user);devices=d.devices;render()}catch{await showAuth()}setInterval(refresh,2000)})();
