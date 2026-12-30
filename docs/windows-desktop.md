# 在 Windows 电脑直接安装 VoiceLink

Windows 安装版包含 VoiceLink 服务、运行时和 Windows 接收端。服务在当前 Windows 用户的会话中后台运行，手机和电脑连接同一可信局域网即可使用。希望服务在电脑关机后也可访问时，可把服务部署在常开的 NAS、LXC 或虚拟机上，使用 [Docker Compose](../README.md#docker-compose-部署)。

- **下载安装包**：[VoiceLink-1.4.0-Windows-Standalone-Setup-x64.exe](https://github.com/huahuaya777/Voice-Link/releases/download/v1.4.0/VoiceLink-1.4.0-Windows-Standalone-Setup-x64.exe)（汇总在 [v1.4.0 Release](https://github.com/huahuaya777/Voice-Link/releases/tag/v1.4.0)，未签名预览版，内置 `1.4.0` 服务端、图形接收端与 VoiceLink 图标，支持按需自动回车）。

## 第一次使用

1. 在 Windows 10/11 x64 电脑双击安装包。安装时可以选择登录 Windows 后自动启动，默认选中。
2. 安装后浏览器打开 **VoiceLink 连接面板**，显示手机要打开的 `http://电脑局域网IP:端口/` 和一次性初始化码。手机与电脑连接同一可信局域网。Windows 防火墙如弹出提示，只允许此应用通过专用网络。
3. 打开输入页，按连接面板提供的初始化码创建管理员。电脑和手机用同一账号。
4. 在 Windows 开始菜单打开 **VoiceLink 接收端**。首次使用时，在输入页点「添加设备」，把一次性配对码填到接收端。勾选「允许手机自动粘贴」后，可在手机端按需选择「说完自动输入到电脑」（停顿自动粘贴不回车）或「发送后自动回车」（点发送粘贴后自动按回车）。

升级时直接运行新版安装包。现有账号和设备配对继续保存在 `%LOCALAPPDATA%\VoiceLink\Desktop`。已经配对的接收端也可以在图形窗口修改「允许手机自动粘贴」。

连接面板关闭后服务会继续运行。配对成功后，接收端会在服务下次启动时一起在后台启动到系统托盘。接收端窗口点关闭（×）或最小化会缩小到托盘并在后台继续接收，左键点击托盘图标可恢复窗口，右击托盘图标可退出接收端。想同时停止服务和接收端时，使用开始菜单的 **停止 VoiceLink**。重新查看地址时双击桌面 **VoiceLink** 快捷方式。默认端口是 8788，被占用时会尝试 8789–8798，实际地址以面板为准。

## 连接不上时

- 检查手机和电脑是否在同一可互相访问的 Wi-Fi 或有线局域网，避免使用隔离客户端的访客网络。
- 用开始菜单重新打开 **VoiceLink**，核对最新的手机地址。手机应填写面板里的局域网地址。
- 如果 Windows 防火墙拦截连接，可在 Windows 安全中心允许安装目录下的 `runtime\pythonw.exe` 访问专用网络。[Windows 防火墙说明](https://support.microsoft.com/en-us/windows/security/firewall/risks-of-allowing-apps-through-windows-firewall)
- 账号、设备和日志在 `%LOCALAPPDATA%\VoiceLink\Desktop`。升级和卸载会保留此目录。需要重新配对此电脑时，先用开始菜单停止 VoiceLink，再移开该目录下的 `receiver\agent.json`，重新打开接收端配对。

## 从源码生成安装包

在构建机准备 Python 和支持 `amd64-unicode` 目标的 NSIS，然后从仓库根目录执行下面的命令。构建脚本从 Python 官方获取经过 SHA-256 校验的 Windows x64 运行时。目标电脑双击安装时直接解包运行。[Python 发布与校验信息](https://www.python.org/downloads/release/python-31411/)

```bash
python windows/build_setup.py dist/VoiceLink-Windows-Setup-Preview-2-x64.exe
```
