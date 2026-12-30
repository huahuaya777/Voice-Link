<p align="center">
  <img src="docs/images/cover.webp" alt="VoiceLink 封面，手机与电脑之间连接一条绿色语音波形" width="100%">
</p>

<h1 align="center">Voice Link</h1>
<p align="center"><strong>用手机口述，把文字输入到选中的 Windows 或 Ubuntu 电脑。</strong></p>
<p align="center">局域网自托管 · NAS 部署 / Windows 自部署 · Windows &amp; Ubuntu 自动输入 · 白色与黑色主题</p>

<p align="center">
  <a href="https://github.com/huahuaya777/Voice-Link/releases/latest"><img alt="GitHub Release" src="https://img.shields.io/github/v/release/huahuaya777/Voice-Link?display_name=tag&style=flat-square&color=356857"></a>
  <a href="https://hub.docker.com/r/huahua777/voicelink/tags"><img alt="Docker Hub 镜像" src="https://img.shields.io/badge/Docker_Hub-1.4.0%20%7C%20linux%2Famd64-2463A0?style=flat-square&logo=docker&logoColor=white"></a>
  <a href="https://github.com/huahuaya777/Voice-Link/releases/tag/v1.4.0"><img alt="Windows 自部署" src="https://img.shields.io/badge/Windows_%E8%87%AA%E9%83%A8%E7%BD%B2-v1.4.0-2D6A4F?style=flat-square"></a>
  <a href="#平台与输入方式"><img alt="Ubuntu 和 Windows" src="https://img.shields.io/badge/接收端-Ubuntu%20%7C%20Windows-495D55?style=flat-square"></a>
</p>

<p align="center">
  <a href="#下载入口总览v140">下载表格</a> ·
  <a href="#140-发送后自动回车">自动回车</a> ·
  <a href="#130-新版输入界面">新版界面</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#电脑接收端">电脑接收端</a> ·
  <a href="#说完自动输入到电脑">说完自动输入</a> ·
  <a href="#常见问题">常见问题</a>
</p>

## VoiceLink 解决什么问题

Voice Link 是一个自托管的跨设备语音输入工具。用手机浏览器打开网页，通过习惯的手机输入法口述，就能把文字送到选中的 Ubuntu 或 Windows。电脑可以收到剪贴板内容，也可以将文字粘贴到当前输入框。确认文字后，由你在电脑上按回车或点发送。

- **给 AI 工具输入长提示词**。把光标放在编辑器或终端，手机口述，确认文字后再提交。
- **将手机上的中文输入送到桌面**。手机负责识别，电脑继续使用原来的应用和窗口。
- **在多台电脑间选择目标**。设备列表显示在线状态，每次只投递到选中的一台。
- **给不同用户使用**。管理员可以添加用户、重置用户密码和控制自主注册。每个用户管理自己配对的设备。

## 下载入口总览（v1.4.0）

所有当前版本的安装包与镜像已统一汇总在 **[v1.4.0 Release（Latest）](https://github.com/huahuaya777/Voice-Link/releases/tag/v1.4.0)**，点击表格中的文件名即可直接下载：

| 部署方式 | 软件 / 镜像 | 适用系统 | 用途说明 | 点击下载 |
| --- | --- | --- | --- | --- |
| **1. NAS 部署** | **Docker 在线镜像** | `linux/amd64`（NAS / PVE LXC） | 电脑关机也能保持服务在线，多台电脑共用 | [Docker Hub 标签页](https://hub.docker.com/r/huahua777/voicelink/tags)（`:1.4.0` / `:latest`） |
| **1. NAS 部署** | **Docker 离线镜像** | `linux/amd64`（NAS / PVE LXC） | 无法直连 Docker Hub 时用 `docker load` 导入 | [voicelink-1.4.0-linux-amd64.tar](https://github.com/huahuaya777/Voice-Link/releases/download/v1.4.0/voicelink-1.4.0-linux-amd64.tar) |
| **1. NAS 部署** | **Windows 桌面接收端** | Windows 10/11 x64 | 连接已有 NAS 服务；支持托盘、自动粘贴与按需自动回车（未签名预览） | [VoiceLink-1.4.0-NAS-Client-Windows-Setup-x64.exe](https://github.com/huahuaya777/Voice-Link/releases/download/v1.4.0/VoiceLink-1.4.0-NAS-Client-Windows-Setup-x64.exe) |
| **1. NAS 部署** | **Ubuntu 桌面接收端** | Ubuntu（Wayland / X11） | 连接已有 NAS 服务；原生 GTK4 窗口、全套图标、自动粘贴与按需自动回车 | [VoiceLink-1.4.0-NAS-Client-Ubuntu-Desktop.zip](https://github.com/huahuaya777/Voice-Link/releases/download/v1.4.0/VoiceLink-1.4.0-NAS-Client-Ubuntu-Desktop.zip) |
| **2. Windows 自部署** | **Windows 一体安装包** | Windows 10/11 x64 | **免 NAS / 免 Docker**，内置 `1.4.0` 服务端 + 接收端（未签名预览） | [VoiceLink-1.4.0-Windows-Standalone-Setup-x64.exe](https://github.com/huahuaya777/Voice-Link/releases/download/v1.4.0/VoiceLink-1.4.0-Windows-Standalone-Setup-x64.exe) |

> **如何二选一？** 有 NAS、PVE LXC 或常开服务器选 **1. NAS 部署**（服务端 + 对应系统桌面接收端）；只有一台 Windows 电脑不想折腾 Docker，直接下 **2. Windows 自部署** 的单个安装包即可。

## 1.4.0 发送后自动回车

手机端新增「**发送后自动回车**」开关（默认关闭），与原有「**说完自动输入到电脑**」**互斥**：

- 开启「**说完自动输入到电脑**」：文字稳定约 2 秒后自动发送并粘贴到当前输入框，**不自动回车**。
- 开启「**发送后自动回车**」：手机端手动点击「发送并回车到 <设备名>」后，电脑端粘贴完成再自动延迟 80ms 按下 `Enter`（X11 和 Windows 会再次校验活动窗口焦点未变化）。
- 两个开关也可同时关闭，仅手动发送文字到剪贴板或输入框。
- 向后兼容：需要 `1.4.0` 或更新版服务端与接收端（且电脑端已允许自动粘贴）；旧版接收端不会收到自动回车指令。
- Docker Hub 已发布 `huahua777/voicelink:1.4.0` 与 `latest`（`linux/amd64`），摘要为 `sha256:a940a17f260d10f3d7ab6bcaac8b1ed8fb64b0439423909aadab73e14bd71f10`。

## 1.3.1 服务更新

Windows 和 Ubuntu 都支持「说完自动输入到电脑」。选中在线且允许自动粘贴的电脑后，手机文字稳定约 2 秒就会发出。在电脑上确认后按回车提交。

- Docker Hub 已发布 `huahua777/voicelink:1.3.1` 与 `latest`（`linux/amd64`），摘要为 `sha256:120e58593378473aab87d7efe22dde95db11347a67326236abf5c0eddf709879`。
- Windows 两个安装包均已修复嵌入图标（替换原 NSIS 默认图标为 VoiceLink 波形图标）；Ubuntu 桌面端补齐 `48/128/256` PNG + SVG 全套图标与 `StartupWMClass`。
- 新密码长度为 6–128 个字符，升级沿用原账号、配对和数据卷。

## 1.3.0 新版输入界面

- **白色亮色与黑色暗色**。用右上角的开关切换，浏览器会记住选择。首次打开跟随系统的外观设置。
- **三种输入方式直接点选**。剪贴板、普通窗口、终端并排显示，网页会按设备记住所选方式。
- **Ubuntu 自动输入默认开启**。选中在线且支持自动粘贴的 Ubuntu 后，文字稳定约 2 秒会自动发送。手动关闭的设置也会保留，重新打开同一浏览器和账号时可恢复。

<p align="center">
  <img src="docs/images/mobile-workspace.webp" alt="Voice Link 白色手机页面，剪贴板、普通窗口、终端并排显示" width="315">
  &nbsp;
  <img src="docs/images/mobile-dark.webp" alt="Voice Link 黑色手机页面，右上角主题开关已打开" width="315">
</p>
<p align="center"><sub>Voice Link 1.3.0 手机页面，左侧亮色，右侧暗色。设备名称为演示数据。</sub></p>

## 工作流程

```mermaid
flowchart LR
    A[手机输入法<br/>语音转文字] --> B[VoiceLink 手机网页<br/>选择接收电脑]
    B -->|局域网传输文字| C[自托管 VoiceLink 服务]
    C -->|设备轮询| D[Ubuntu 接收端]
    C -->|设备轮询| E[Windows 接收端]
    D --> F[剪贴板或当前输入框]
    E --> F
```

手机打开网页后，用小米输入法等支持语音的系统输入法口述。手机输入法管理麦克风权限，VoiceLink 网页接收转写后的文本。电脑接收端主动发起连接，只需能够访问服务端口。

## 平台与输入方式

| 使用端 | 当前能力 | 依赖或条件 |
| --- | --- | --- |
| 手机网页 | 文字编辑、设备选择、三档输入方式、主题切换和配对 | 手机浏览器，以及支持语音输入的手机输入法 |
| Ubuntu Wayland | 剪贴板、普通窗口或终端自动粘贴 | Python 3、`wl-clipboard`。自动粘贴需要 `python3-gi` 和支持键盘授权的桌面门户 |
| Ubuntu X11 | 剪贴板、普通窗口或终端自动粘贴 | Python 3、`xclip`。自动粘贴需要 `xdotool` |
| Windows 10/11 | 剪贴板、普通窗口或终端自动粘贴 | Windows PowerShell 5.1。在普通桌面用户会话中启动 |
| 说完自动输入 | 手机输入稳定约 2 秒后发送并粘贴，不自动回车 | 使用 1.3.1 或更新版服务，选中在线且允许自动粘贴的电脑 |
| 发送后自动回车 | 手动点发送粘贴后延迟 80ms 自动按 `Enter`（与说完自动输入互斥） | 使用 1.4.0 或更新版服务与接收端，且电脑端已允许自动粘贴 |
| Docker 服务 | 网页、账号管理、设备配对和文本转发 | Docker Compose。Docker Hub 预构建镜像为 `linux/amd64` |

| 网页输入方式 | 电脑端行为 |
| --- | --- |
| 剪贴板 | 保留换行。收到后在需要的窗口手动粘贴。 |
| 普通窗口自动粘贴 | 将换行和制表符转为空格，触发 `Ctrl+V`。 |
| 终端自动粘贴 | 将换行和制表符转为空格，触发 `Ctrl+Shift+V`。 |

## 快速开始

| 部署方式 | 适用场景 | 如何开始 |
| --- | --- | --- |
| **1. NAS 部署（Docker Compose）** | 希望在 NAS、LXC、虚拟机或常开的服务器上持续运行 | 按下面的步骤部署服务，再在电脑上安装接收端。 |
| **2. Windows 自部署（预览）** | 直接用自己的 Windows 10/11 电脑接收文字，服务也在这台电脑运行 | 下载并双击 [VoiceLink-1.4.0-Windows-Standalone-Setup-x64.exe](https://github.com/huahuaya777/Voice-Link/releases/download/v1.4.0/VoiceLink-1.4.0-Windows-Standalone-Setup-x64.exe)，打开连接面板，按提示用手机访问局域网地址。见 [Windows 安装指南](docs/windows-desktop.md)。 |

### Windows 自部署（预览版）

不想折腾 Docker 或没有 NAS 时，在一台 Windows 10/11 x64 电脑上直接安装即可使用：

1. 下载 [VoiceLink-1.4.0-Windows-Standalone-Setup-x64.exe](https://github.com/huahuaya777/Voice-Link/releases/download/v1.4.0/VoiceLink-1.4.0-Windows-Standalone-Setup-x64.exe)（内置 `1.4.0` 服务、图形接收端与 VoiceLink 图标，目前为未签名预览版）。
2. 双击安装，完成后浏览器会自动打开 **VoiceLink 连接面板**，显示手机要打开的 `http://电脑局域网IP:端口/` 和一次性初始化码。
3. 手机与电脑在同一局域网下打开该地址，创建管理员账号。
4. 从开始菜单打开 **VoiceLink 接收端**，填入「添加设备」生成的一次性配对码，并勾选「允许手机自动粘贴」。

完整说明、防火墙提示、升级方式与源码构建见 [docs/windows-desktop.md](docs/windows-desktop.md)。

### Docker Compose 部署

#### 1. 部署服务

在要运行 Docker 的电脑、NAS 或虚拟机中执行。支持 Docker 的 Proxmox LXC 也可以作为部署位置。

```bash
git clone https://github.com/huahuaya777/Voice-Link.git
cd Voice-Link
cp .env.example .env
```

把 `.env` 的 `VOICELINK_BIND` 改为**服务器的实际局域网 IP 地址**。`127.0.0.1` 只用于本机测试。默认端口是 `8788`，可用 `VOICELINK_PORT` 调整。

```bash
docker compose pull
docker compose up -d
docker compose ps
```

用浏览器打开 `http://<服务器局域网IP>:8788/health`，成功时返回 `{"ok": true, "version": "1.4.0"}`。手机和电脑需要能访问这个地址。初次验证可先用电脑浏览器访问，再在同一可信局域网内用手机打开。

#### 2. 创建管理员

在部署目录用下面的命令查看一次性初始化码。

```bash
docker compose exec voicelink cat /data/setup-code
```

手机访问 `http://<服务器局域网IP>:8788/`，选择「创建管理员」，填写初始化码、用户名和自选密码。用户名支持 3–32 位英文字母、数字、点、下划线或连字符，需要以英文字母或数字开头。新密码长度为 6–128 个字符。

初始化码只用于创建首个管理员。也可以在首次部署前，用 `.env` 的 `VOICELINK_SETUP_CODE` 设置 16–128 字符的初始化码。请在本机保管初始化码和密码。

#### 3. 配对电脑

1. 手机上登录 VoiceLink，点「添加设备」拿到一次性配对码。配对码仅能使用一次，5 分钟有效。
2. 在电脑启动接收端，输入服务器地址、配对码和设备名称。
3. 等手机网页显示设备在线，先选择「剪贴板」，发送一条短句测试，再开启自动粘贴。

配对信息由接收端保存在本机。再次启动可沿用配对。如果设备被移除或配对凭据失效，用接收端的重置功能重新配对。

## 电脑接收端

- 全部最新桌面端安装包已统一放在 **[v1.4.0 Release](https://github.com/huahuaya777/Voice-Link/releases/tag/v1.4.0)**：
  - Windows 自部署（内置服务 + 接收端）：[VoiceLink-1.4.0-Windows-Standalone-Setup-x64.exe](https://github.com/huahuaya777/Voice-Link/releases/download/v1.4.0/VoiceLink-1.4.0-Windows-Standalone-Setup-x64.exe)
  - Windows NAS 桌面接收端（连接已有 NAS）：[VoiceLink-1.4.0-NAS-Client-Windows-Setup-x64.exe](https://github.com/huahuaya777/Voice-Link/releases/download/v1.4.0/VoiceLink-1.4.0-NAS-Client-Windows-Setup-x64.exe)
  - Ubuntu NAS 桌面接收端（连接已有 NAS）：[VoiceLink-1.4.0-NAS-Client-Ubuntu-Desktop.zip](https://github.com/huahuaya777/Voice-Link/releases/download/v1.4.0/VoiceLink-1.4.0-NAS-Client-Ubuntu-Desktop.zip)
- 早期终端版接收端 ZIP：[v1.3.0 发布页](https://github.com/huahuaya777/Voice-Link/releases/tag/v1.3.0)，也可直接使用仓库 [client](client/) 目录。

### Ubuntu

[下载 Ubuntu 桌面接收端（含全套 VoiceLink 图标）](https://github.com/huahuaya777/Voice-Link/releases/download/v1.4.0/VoiceLink-1.4.0-NAS-Client-Ubuntu-Desktop.zip) · [查看 v1.4.0 发布页](https://github.com/huahuaya777/Voice-Link/releases/tag/v1.4.0)

图形接收端从桌面或应用菜单打开「VoiceLink 接收端」。窗口显示 NAS 地址和连接状态，最小化后继续接收文字。已有配对会自动恢复。首次配对时，在手机网页点击「添加设备」，将一次性配对码填到接收端。

在图形接收端解压目录执行安装。若从仓库安装，先进入 `client` 目录。

```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1
/usr/bin/python3 install-ubuntu.py
```

按桌面会话类型安装剪贴板和自动粘贴依赖。以下命令也适用于只运行终端版接收端的情况。

在 Ubuntu 图形桌面的终端用以下命令查看会话类型。

```bash
echo "$XDG_SESSION_TYPE"
```

按会话类型选择对应的安装命令。

```bash
# Wayland
sudo apt install python3 python3-gi wl-clipboard

# X11
sudo apt install python3 xclip xdotool
```

在解压后的目录运行接收端。使用仓库源码时，先进入 `client` 目录。

```bash
bash start-ubuntu.sh --direct-input
```

Wayland 会通过桌面系统请求键盘授权。授权成功后，手机网页才会提供自动粘贴选项。只需要手动粘贴时，可直接运行 `bash start-ubuntu.sh`；接收端应以当前登录桌面的普通用户运行。

重新配对请先退出旧进程，然后运行 `bash start-ubuntu.sh --reset`。旧设备记录可在手机网页的「设备管理」移除。

### Windows

[下载 Windows NAS 桌面接收端（Windows 10/11 x64，含 VoiceLink 图标）](https://github.com/huahuaya777/Voice-Link/releases/download/v1.4.0/VoiceLink-1.4.0-NAS-Client-Windows-Setup-x64.exe) · [查看 v1.4.0 发布页](https://github.com/huahuaya777/Voice-Link/releases/tag/v1.4.0)

用于 NAS 或 Docker Compose 部署时，安装 **VoiceLink NAS 接收端**，再双击桌面图标。窗口会显示 NAS 服务地址和连接状态，**点关闭（×）或最小化会缩小到系统托盘**并在后台继续接收文字；双击/左键托盘图标恢复窗口，**右击托盘图标可完全退出**。已有 Windows 配对会自动恢复。首次使用时，在手机网页点「添加设备」，将配对码和 NAS 地址填入窗口。安装时可勾选登录 Windows 后最小化启动到托盘。

在图形窗口勾选「允许手机自动粘贴」即可启用普通窗口或终端输入。已有配对可以在窗口里修改此设置。Preview 2 新增 VoiceLink 图标和可随时修改的自动粘贴开关（安装包目前未签名）。升级前请退出正在运行的旧接收端，再打开安装包。

如果你使用的是 **Windows 自部署版**，则无需另行安装 NAS 接收端——直接从开始菜单启动自带的「VoiceLink 接收端」，服务地址会自动填入。已有 Windows 接收端 ZIP 的用户仍可通过 `Start-Windows.cmd` 启动终端版。

## 说完自动输入到电脑

1. 在 Windows 接收端勾选「允许手机自动粘贴」。在 Ubuntu 启动图形接收端，Wayland 弹出系统授权时允许使用键盘。
2. 在电脑上把光标放进目标应用的输入框。
3. 在手机网页选中这台在线电脑。普通输入框点「普通窗口」，终端点「终端」。
4. 确认「说完自动输入到电脑」已打开，再用手机输入法口述。
5. 文字稳定约 2 秒后，网页会发送并请求粘贴。看到文字出现在电脑后，再按回车提交。

该模式根据文本是否继续变化判断发送时机。连续口述中较长的停顿可能提前发送一段文字。切换目标、切换输入方式或将网页切到后台都会取消等待中的自动发送。切换到剪贴板时会暂停自动输入，返回自动粘贴模式时会按已保存的开关设置恢复。

### Ubuntu 登录自启

先完成首次配对，再启用图形接收端的登录后台启动。

```bash
/usr/bin/python3 install-ubuntu.py --autostart
```

登录后，接收端在后台启动。双击桌面图标可以打开同一个窗口。GNOME Wayland 需要键盘权限时，Ubuntu 会显示系统「分享」窗口。

## 账号、设备和数据

- **自主注册**。初始关闭。管理员可在「用户管理」开启、关闭，或直接添加用户。
- **密码管理**。用户在「账号」填写当前密码和新密码，即可修改自己的密码。管理员可在「用户管理」重置普通用户密码。新密码至少 6 个字符，修改或重置密码会撤销相关旧会话和未使用的配对码。
- **设备管理**。可查看在线状态、重命名或移除自己的设备，移除会撤销该设备的连接凭据。
- **本地数据卷**。账号、密码哈希与设备记录保存在 `voicelink_data` 卷。待发送文字在内存中短暂排队，投递或到期后清除。
- **访问范围**。HTTP 适用于可信局域网环境，传输未加密。需要跨网络访问时，使用受控 VPN 或配置 HTTPS，避免直接把控制端口开放到公网。

<details>
<summary>查看用户管理界面</summary>
<img src="docs/images/user-management.webp" alt="Voice Link 1.3.0 用户管理，开放自主注册、添加用户和重置密码" width="570">
</details>

## 升级

在原部署目录修改镜像标签或 `.env` 中的 `VOICELINK_IMAGE`，然后在同一个目录升级，以沿用现有数据卷。

```bash
docker compose pull && docker compose up -d
```

`1.4.0` 固定到该版本，`latest` 已指向 `1.4.0`（`sha256:a940a17f260d10f3d7ab6bcaac8b1ed8fb64b0439423909aadab73e14bd71f10`）。按需自动回车需要 `1.4.0` 或更新版服务与接收端（且电脑端已允许自动粘贴）。原账号和设备配对会保留在原数据卷。

使用 [GitHub 的 1.4.0 离线镜像](https://github.com/huahuaya777/Voice-Link/releases/download/v1.4.0/voicelink-1.4.0-linux-amd64.tar)时，在 NAS 或 LXC 上执行 `docker load -i voicelink-1.4.0-linux-amd64.tar`，将原 Compose 的镜像改为 `huahua777/voicelink:1.4.0`，然后在原部署目录运行 `docker compose up -d --pull never`。

Windows 自部署版升级时，直接运行新版安装包即可覆盖升级，现有账号和设备配对保留在 `%LOCALAPPDATA%\VoiceLink\Desktop`。

## 常见问题

| 遇到的情况 | 检查方式 |
| --- | --- |
| 手机打不开页面 | 先检查服务 `/health`。确认监听地址写的是服务器 LAN IP，且手机能访问该 IP 的映射端口。 |
| 网页显示电脑离线 | 检查电脑接收端是否在图形会话中运行，以及是否填了正确的服务地址。 |
| 配对码提示无效 | 确认配对码仍在有效期内且未使用。必要时重新生成。 |
| Ubuntu 的免点发送开关不可用 | 用 `--direct-input` 启动新版接收端，允许 Wayland 键盘权限，再确认所选 Ubuntu 在线。 |
| 手机显示发送了粘贴按键，电脑未显示文字 | 确认目标窗口焦点、粘贴快捷键与输入方式。必要时使用剪贴板手动粘贴。 |
| 初始化码文件找不到 | 已创建管理员时，初始化码可失效并清除。使用现有账号登录。 |

## 源码与验证

```text
server/   Python HTTP 服务、账号管理、手机网页
client/   Windows PowerShell 与 Ubuntu Python 接收端
tests/    服务端集成测试、Ubuntu 适配测试、浏览器冒烟测试
```

需要在其他架构上部署时，可以用源码构建服务端镜像。

```bash
docker build -t voicelink:local ./server
VOICELINK_IMAGE=voicelink:local docker compose up -d
```

用以下命令运行 Python 3.12 集成测试与前端语法检查。

```bash
python3 -m unittest discover -s tests -v
node --check server/web/app.js
```

`tests/smoke_web.py` 使用 Playwright 和 Chromium 验证手机网页的账号、配对、发送及自动输入流程。真实桌面的粘贴行为取决于桌面权限、目标窗口和应用的快捷键设置。服务端预留了本地语音识别接口，当前版本使用手机输入法提供的文字。
