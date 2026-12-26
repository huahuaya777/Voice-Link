"use strict";
const $=id=>document.getElementById(id);
let devices=[], selected="", sending=false, loggedIn=false, generation=0;
const DICTATION_IDLE_MS=2000;
let autoTarget="", autoTimer=null, composing=false;
const stateLabels={queued:"正在等待接收端…",claimed:"接收端已取走文字…",clipboard_ready:"已写入电脑剪贴板，请在目标窗口粘贴。",paste_requested:"已发送粘贴按键，请检查电脑当前窗口。",failed:"接收失败",expired:"发送已过期；请检查电脑，不会自动重发。"};
function notice(id,msg,error=false){const e=$(id);e.textContent=msg;e.classList.toggle("error",error)}
async function api(path,data={}){const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data),credentials:"same-origin",cache:"no-store"});const b=await r.json();if(!r.ok){const err=new Error(b.error||"请求失败");err.code=r.status;throw err}return b}
function setLogged(user){
    loggedIn=Boolean(user);
    generation++;
    $("login").hidden=loggedIn;
    $("workspace").hidden=!loggedIn;
    $("logout").hidden=!loggedIn;
    $("account-summary").textContent=user?`账号 · ${user.username}`:"账号";
    $("users-panel").hidden=!user?.admin;
    if(!user){
        stopAuto();
        composing=false;
        devices=[];
        selected="";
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
function render(){const area=$("devices");area.replaceChildren();if(!devices.length){area.append(el("div","empty","还没有配对电脑。点击「添加设备」开始。"))}
if(!devices.some(d=>d.id===selected)){const remembered=localStorage.getItem("vl:lastDevice");selected=devices.find(d=>d.id===remembered&&d.online)?.id||devices.find(d=>d.online)?.id||""}
for(const d of devices){let b=el("button","device"+(selected===d.id?" selected":""));b.type="button";b.setAttribute("aria-pressed",String(selected===d.id));b.disabled=!d.online||sending;let block=el("div","device-copy");block.append(el("span","device-name",d.name),el("span","device-platform",d.platform));let st=el("span","device-state"+(d.online?" online":""));st.append(el("i","dot"),document.createTextNode(d.online?"在线":"离线"));b.append(el("span","device-icon"),block,st);b.onclick=()=>{selected=d.id;localStorage.setItem("vl:lastDevice",selected);render()};area.append(b)}
const admin=$("device-admin");admin.replaceChildren();for(const d of devices){let row=el("div","admin-row");let rename=el("button","quiet","重命名");rename.onclick=async()=>{let n=prompt("新的设备名称",d.name);if(n?.trim())try{await api("/api/rename",{device_id:d.id,name:n});await refresh()}catch(e){alert(e.message)}};let remove=el("button","quiet remove","移除");remove.onclick=async()=>{if(confirm("移除此设备并撤销它的连接凭证？"))try{await api("/api/remove",{device_id:d.id});await refresh()}catch(e){alert(e.message)}};row.append(el("span","",d.name),rename,remove);admin.append(row)}
const d=devices.find(x=>x.id===selected);for(const option of $("mode").options){option.disabled=!d?.modes.includes(option.value)}
if(!d?.modes.includes($("mode").value))$("mode").value="clipboard";update()}
function update(){const d=devices.find(x=>x.id===selected), mode=$("mode").value;
$("mode-hint").textContent=mode==="clipboard"?"发送后保留原始文字，由你在电脑上手动粘贴。":mode==="terminal"?"将换行与制表符转为空格，发送 Ctrl+Shift+V（不按回车）。":"将换行与制表符转为空格，发送 Ctrl+V（不按回车）。";
$("send").disabled=sending||!d?.online||!$("message").value.trim();$("send").textContent=sending?"正在发送…":d?"发送到 "+d.name:"发送到选中设备";$("mode").disabled=sending;$("message").readOnly=sending;$("clear").disabled=sending;
    const available=d?.platform==="Ubuntu"&&d.online&&d.modes.some(value=>value==="normal"||value==="terminal");
    if(autoTarget&&(!available||autoTarget!==selected||mode==="clipboard"))stopAuto();
    $("auto-send").disabled=sending||!available;
    if(autoTarget){
        $("auto-note").textContent=`文字停更约 2 秒后，粘贴到 ${d.name} 当前输入框。请在 Ubuntu 按回车提交。`;
    }else{
        $("auto-note").textContent=available?"先在 Ubuntu 把光标放到目标输入框，再开启。":"请选择在线、已启用自动输入的 Ubuntu。";
    }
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

function stopAuto(){
    cancelAutoTimer();
    autoTarget="";
    $("auto-send").checked=false;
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
    if($("auto-send").checked){
        const device=devices.find(d=>d.id===selected);
        if($("mode").value==="clipboard")$("mode").value=device.modes.includes("normal")?"normal":"terminal";
        autoTarget=selected;
    }else{
        stopAuto();
    }
    update();
};

$("message").addEventListener("input",event=>{
    updateCount();
    if(event.isComposing)cancelAutoTimer();
    else scheduleAuto();
});
$("message").addEventListener("compositionstart",()=>{composing=true;cancelAutoTimer()});
$("message").addEventListener("compositionend",()=>{composing=false;updateCount();scheduleAuto()});
$("mode").addEventListener("change",()=>{cancelAutoTimer();update()});
$("clear").onclick=()=>{cancelAutoTimer();$("message").value="";updateCount();notice("status","")};
$("send").onclick=()=>sendText(Boolean(autoTarget));

async function sendText(automatic){
    const device=devices.find(d=>d.id===selected);
    const mode=$("mode").value, text=$("message").value;
    if(sending||!device?.online||!device.modes.includes(mode)||!text.trim())return;
    if(automatic&&(autoTarget!==device.id||mode==="clipboard"))return;
    const gen=generation;
    let pasted=false;
    cancelAutoTimer();
    sending=true;
    render();
    notice("status","正在向服务器提交…");
    try{
        const sent=await api("/api/send",{device_id:device.id,mode,text});
        for(let i=0;i<28;i++){
            if(gen!==generation)return;
            const receipt=await api("/api/status",{message_id:sent.message_id});
            if(gen!==generation)return;
            const done=!["queued","claimed"].includes(receipt.status);
            pasted=receipt.status==="paste_requested";
            const note=pasted&&automatic?"已请求自动粘贴，请在 Ubuntu 输入框确认文字后按回车。":stateLabels[receipt.status]||receipt.status;
            const details=receipt.detail?" · "+receipt.detail:"";
            notice("status",note+details,["failed","expired"].includes(receipt.status));
            if(done){
                if(pasted&&automatic&&$("message").value===text){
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
                stopAuto();
                $("status").append(" · 自动发送已暂停");
            }
            sending=false;
            render();
        }
    }
}
(async()=>{try{const d=await api("/api/devices");setLogged(d.user);devices=d.devices;render()}catch{await showAuth()}setInterval(refresh,2000)})();
