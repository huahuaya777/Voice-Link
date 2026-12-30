# Native window for the NAS receiver. Use the installed VoiceLink shortcut.
param([switch]$Minimized, [string]$ConfigDirectory, [string]$LocalUrl)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()

$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$showName = if ($LocalUrl) {'Local\VoiceLinkDesktopShow'} else {"Local\VoiceLinkNasShow-$sid"}
$windowName = if ($LocalUrl) {'Local\VoiceLinkDesktopWindow'} else {"Local\VoiceLinkNasWindow-$sid"}
$showWindow = [Threading.EventWaitHandle]::new($false, 'AutoReset', $showName)
$uiMutex = [Threading.Mutex]::new($false, $windowName)
try { $ownsWindow = $uiMutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $ownsWindow = $true }
if (-not $ownsWindow) {
    if (-not $Minimized) { [void]$showWindow.Set() }
    $showWindow.Dispose()
    $uiMutex.Dispose()
    return
}

$script:worker = $null
$script:closing = $false
$script:exitRequested = $false
$script:startHidden = $false
$script:trayTipShown = $false
$script:pendingAutoPaste = $null
$configFolder = if ($ConfigDirectory) {$ConfigDirectory} else {Join-Path $env:LOCALAPPDATA 'VoiceLink'}
$configFile = Join-Path $configFolder 'agent.json'
$serverCaption = if ($LocalUrl) {'本机服务地址'} else {'NAS 服务地址'}
$connectTitle = if ($LocalUrl) {'连接本机服务'} else {'连接 NAS 服务'}
$receiverScript = Join-Path $PSScriptRoot 'VoiceLink-Windows.ps1'
$states = [System.Collections.Concurrent.ConcurrentQueue[object]]::new()
$stopSignal = [Threading.ManualResetEvent]::new($false)
$ink = [Drawing.ColorTranslator]::FromHtml('#202329')
$muted = [Drawing.ColorTranslator]::FromHtml('#535D69')
$online = [Drawing.ColorTranslator]::FromHtml('#246347')
$warning = [Drawing.ColorTranslator]::FromHtml('#90462B')

function New-Label([string]$Text, [int]$Size = 10) {
    $label = [Windows.Forms.Label]::new()
    $label.Text = $Text
    $label.Font = [Drawing.Font]::new('Segoe UI', $Size)
    $label.ForeColor = $ink
    $label.AutoSize = $true
    $label.MaximumSize = [Drawing.Size]::new(391, 0)
    return $label
}

function Set-TrayStatus([string]$Text) {
    if ($null -eq $trayIcon) { return }
    $summary = "VoiceLink - $Text"
    if ($summary.Length -gt 63) { $summary = $summary.Substring(0, 63) }
    $trayIcon.Text = $summary
    if ($null -ne $trayStatusItem) { $trayStatusItem.Text = "状态：$Text" }
}

function Show-Status([string]$Title, [string]$Message, [Drawing.Color]$Color = $ink) {
    $statusLabel.Text = $Title
    $statusLabel.ForeColor = $Color
    $hintLabel.Text = $Message
    $hintLabel.Visible = [bool]$Message
    Set-TrayStatus $Title
}

function Show-MainWindow {
    $script:startHidden = $false
    $form.Opacity = 1
    $form.ShowInTaskbar = $true
    $form.Show()
    $form.WindowState = 'Normal'
    $form.Activate()
}

function Hide-ToTray([bool]$ShowTip = $true) {
    if ($null -eq $trayIcon -or -not $trayIcon.Visible) { return }
    $form.ShowInTaskbar = $false
    $form.Hide()
    if ($ShowTip -and -not $script:trayTipShown) {
        $script:trayTipShown = $true
        $trayIcon.ShowBalloonTip(2500, 'VoiceLink 接收端', '已缩小到系统托盘，右击托盘图标可退出。', [Windows.Forms.ToolTipIcon]::Info)
    }
}

function Request-Exit {
    if ($script:closing) { return }
    $script:exitRequested = $true
    $script:closing = $true
    if ($null -ne $trayIcon) { $trayIcon.Visible = $false }
    $form.ShowInTaskbar = $false
    $form.Hide()
    if ($null -ne $script:worker) {
        [void]$stopSignal.Set()
    } else {
        $timer.Stop()
        $form.Close()
    }
}

function Show-Pairing([string]$Address, [string]$Message) {
    $addressPanel.Visible = $false
    $serverInput.Text = if ($LocalUrl) {$LocalUrl} else {$Address}
    $codeInput.Clear()
    $pairPanel.Visible = $true
    Show-Status $connectTitle $Message
    if ($form.Visible) {
        if ($LocalUrl) { [void]$codeInput.Focus() } else { [void]$serverInput.Focus() }
    }
}

function Start-Receiver($Values, $PastePreference = $null) {
    if ($null -ne $script:worker) { return }
    [void]$stopSignal.Reset()
    $runspace = [RunspaceFactory]::CreateRunspace()
    $runspace.ApartmentState = 'STA'
    $runspace.ThreadOptions = 'ReuseThread'
    $runspace.Open()
    $pipeline = [PowerShell]::Create()
    $pipeline.Runspace = $runspace
    [void]$pipeline.AddCommand($receiverScript).AddParameter('StatusQueue', $states).AddParameter('StopSignal', $stopSignal)
    if ($null -ne $Values) { [void]$pipeline.AddParameter('Pairing', $Values) }
    if ($ConfigDirectory) { [void]$pipeline.AddParameter('ConfigDirectory', $ConfigDirectory) }
    if ($LocalUrl) { [void]$pipeline.AddParameter('LocalUrl', $LocalUrl) }
    if ($null -ne $PastePreference) { [void]$pipeline.AddParameter('AutoPaste', $PastePreference) }
    $script:worker = @{pipeline=$pipeline; runspace=$runspace; result=$pipeline.BeginInvoke()}
}

$form = [Windows.Forms.Form]::new()
$form.Text = 'VoiceLink 接收端'
$iconPath = Join-Path $PSScriptRoot 'voicelink.ico'
if (Test-Path -LiteralPath $iconPath) { $form.Icon = [Drawing.Icon]::new($iconPath) }
$form.MinimizeBox = $true

$trayMenu = [Windows.Forms.ContextMenuStrip]::new()
$openMenuItem = [Windows.Forms.ToolStripMenuItem]::new('打开 VoiceLink')
$openMenuItem.Font = [Drawing.Font]::new($openMenuItem.Font, [Drawing.FontStyle]::Bold)
$openMenuItem.Add_Click({ Show-MainWindow })
$trayStatusItem = [Windows.Forms.ToolStripMenuItem]::new('状态：正在启动…')
$trayStatusItem.Enabled = $false
$exitMenuItem = [Windows.Forms.ToolStripMenuItem]::new('退出 VoiceLink')
$exitMenuItem.Add_Click({ Request-Exit })
[void]$trayMenu.Items.Add($openMenuItem)
[void]$trayMenu.Items.Add($trayStatusItem)
[void]$trayMenu.Items.Add([Windows.Forms.ToolStripSeparator]::new())
[void]$trayMenu.Items.Add($exitMenuItem)

$trayIcon = [Windows.Forms.NotifyIcon]::new()
$trayIcon.Icon = if ($null -ne $form.Icon) { $form.Icon } else { [Drawing.SystemIcons]::Application }
$trayIcon.Text = 'VoiceLink 接收端'
$trayIcon.ContextMenuStrip = $trayMenu
$trayIcon.Visible = $true
$trayIcon.Add_MouseClick({
    param($sender, $eventArgs)
    if ($eventArgs.Button -eq [Windows.Forms.MouseButtons]::Left) { Show-MainWindow }
})
$trayIcon.Add_DoubleClick({ Show-MainWindow })
$form.Font = [Drawing.Font]::new('Segoe UI', 10)
$form.ForeColor = $ink
$form.BackColor = [Drawing.ColorTranslator]::FromHtml('#F8F9FB')
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedSingle'
$form.MaximizeBox = $false
$form.AutoScaleMode = 'Dpi'
$form.AutoSize = $true
$form.AutoSizeMode = 'GrowAndShrink'

$layout = [Windows.Forms.FlowLayoutPanel]::new()
$layout.Dock = 'Fill'
$layout.FlowDirection = 'TopDown'
$layout.WrapContents = $false
$layout.AutoSize = $true
$layout.AutoSizeMode = 'GrowAndShrink'
$layout.Padding = [Windows.Forms.Padding]::new(21, 19, 21, 19)
$form.Controls.Add($layout)

$statusLabel = New-Label '正在启动…' 18
$statusLabel.Margin = [Windows.Forms.Padding]::new(3, 2, 3, 13)
$layout.Controls.Add($statusLabel)

$addressPanel = [Windows.Forms.Panel]::new()
$addressPanel.Size = [Drawing.Size]::new(394, 99)
$addressTitle = New-Label $serverCaption
$addressTitle.Location = [Drawing.Point]::new(0, 0)
$addressTitle.ForeColor = $muted
$addressBox = [Windows.Forms.TextBox]::new()
$addressBox.Location = [Drawing.Point]::new(0, 28)
$addressBox.Width = 320
$addressBox.ReadOnly = $true
$addressBox.BackColor = [Drawing.Color]::White
$copyButton = [Windows.Forms.Button]::new()
$copyButton.Text = '复制'
$copyButton.AccessibleName = '复制服务地址'
$copyButton.Location = [Drawing.Point]::new(326, 25)
$copyButton.Size = [Drawing.Size]::new(68, 31)
$copyButton.Add_Click({
    if ($addressBox.Text) {
        try { [Windows.Forms.Clipboard]::SetText($addressBox.Text) }
        catch { $addressBox.SelectAll(); [void]$addressBox.Focus() }
    }
})
$pasteSetting = [Windows.Forms.CheckBox]::new()
$pasteSetting.Text = '允许手机自动粘贴'
$pasteSetting.AutoSize = $true
$pasteSetting.Enabled = $false
$pasteSetting.Location = [Drawing.Point]::new(0, 66)
$pasteSetting.Add_Click({
    if ($null -eq $script:worker) { return }
    $script:pendingAutoPaste = $pasteSetting.Checked
    $pasteSetting.Enabled = $false
    Show-Status '正在更新设置…' ''
    [void]$stopSignal.Set()
})
$addressPanel.Controls.AddRange(@($addressTitle, $addressBox, $copyButton, $pasteSetting))
$layout.Controls.Add($addressPanel)

$pairPanel = [Windows.Forms.Panel]::new()
$pairPanel.Size = [Drawing.Size]::new(394, 166)
$serverTitle = New-Label "${serverCaption}（含端口）"
$serverTitle.Location = [Drawing.Point]::new(0, 1)
$serverInput = [Windows.Forms.TextBox]::new()
$serverInput.AccessibleName = "${serverCaption}（含端口）"
$serverInput.ReadOnly = [bool]$LocalUrl
$serverInput.Location = [Drawing.Point]::new(0, 26)
$serverInput.Width = 394
$codeTitle = New-Label '手机网页上的一次性配对码'
$codeTitle.Location = [Drawing.Point]::new(0, 59)
$codeInput = [Windows.Forms.TextBox]::new()
$codeInput.AccessibleName = '一次性配对码'
$codeInput.Location = [Drawing.Point]::new(0, 84)
$codeInput.Width = 394
$codeInput.UseSystemPasswordChar = $true
$autoPaste = [Windows.Forms.CheckBox]::new()
$autoPaste.Text = '允许手机触发自动粘贴'
$autoPaste.AutoSize = $true
$autoPaste.Location = [Drawing.Point]::new(0, 125)
$pairButton = [Windows.Forms.Button]::new()
$pairButton.Text = '配对并连接'
$pairButton.Location = [Drawing.Point]::new(291, 120)
$pairButton.Size = [Drawing.Size]::new(103, 32)
$pairButton.Add_Click({
    $address = $serverInput.Text.Trim()
    $code = $codeInput.Text.Trim()
    if (-not $address -or -not $code) {
        Show-Status $connectTitle '请填写服务地址和一次性配对码。' $warning
        return
    }
    $codeInput.Clear()
    $pairButton.Enabled = $false
    Show-Status '正在配对…' ''
    Start-Receiver @{server=$address;code=$code;name=$env:COMPUTERNAME;allow_paste=$autoPaste.Checked}
})
$pairPanel.Controls.AddRange(@($serverTitle, $serverInput, $codeTitle, $codeInput, $autoPaste, $pairButton))
$layout.Controls.Add($pairPanel)
$pairPanel.Visible = $false
$hintLabel = New-Label ''
$hintLabel.ForeColor = $muted
$layout.Controls.Add($hintLabel)

$timer = [Windows.Forms.Timer]::new()
$timer.Interval = 125
$timer.Add_Tick({
    if ($showWindow.WaitOne(0) -and -not $script:closing) {
        Show-MainWindow
    }
    $entry = $null
    while ($states.TryDequeue([ref]$entry)) {
        switch ($entry.state) {
            'connecting' {
                $pairPanel.Visible = $false
                $addressBox.Text = $entry.server
                $addressPanel.Visible = $true
                $pasteSetting.Checked = $entry.auto
                $pasteSetting.Enabled = $false
                Show-Status '正在连接…' ''
            }
            'online' {
                $detail = if ($entry.auto) {'自动输入已启用（支持自动粘贴与按需自动回车）。最小化后仍可接收。'} else {'剪贴板已启用。最小化后仍可接收。'}
                Show-Status '已连接' $detail $online
                $pasteSetting.Enabled = $null -eq $script:pendingAutoPaste
            }
            'reconnecting' { Show-Status '正在重连' '请检查 VoiceLink 服务和网络连接。' $warning }
            'busy' { Show-Status '接收端正在运行' '请退出之前的 VoiceLink 接收端，再打开这个图标。' $warning }
            'revoked' { Show-Pairing $entry.server '原配对已失效，请获取新的配对码。' }
            'pair_failed' { Show-Pairing $entry.server '配对失败，请核对地址和配对码。' }
            'pair_required' { Show-Pairing '' '在手机网页点「添加设备」获取配对码。HTTP 地址仅用于可信局域网。' }
        }
    }
    if ($null -ne $script:worker -and $script:worker.result.IsCompleted) {
        try { [void]$script:worker.pipeline.EndInvoke($script:worker.result) }
        catch { Show-Status '接收端未启动' '请核对已有配置，或关闭窗口后重新打开。' $warning }
        finally {
            $script:worker.pipeline.Dispose()
            $script:worker.runspace.Dispose()
            $script:worker = $null
            $pairButton.Enabled = $true
        }
        if (-not $script:closing -and $null -ne $script:pendingAutoPaste) {
            $preference = $script:pendingAutoPaste
            $script:pendingAutoPaste = $null
            Start-Receiver $null $preference
        }
    }
    if ($script:closing -and $null -eq $script:worker) {
        $timer.Stop()
        $form.Close()
    }
})
$form.Add_Shown({
    if ($script:startHidden) {
        $script:startHidden = $false
        Hide-ToTray $false
        $form.Opacity = 1
    }
})
$form.Add_Resize({
    if (-not $script:closing -and -not $script:startHidden -and $form.WindowState -eq 'Minimized') {
        Hide-ToTray $true
    }
})
$form.Add_FormClosing({
    param($sender, $eventArgs)
    if (-not $script:exitRequested -and $eventArgs.CloseReason -eq 'UserClosing') {
        $eventArgs.Cancel = $true
        Hide-ToTray $true
        return
    }
    if ($null -ne $script:worker -and $eventArgs.CloseReason -eq 'UserClosing') {
        $eventArgs.Cancel = $true
        $script:closing = $true
        $trayIcon.Visible = $false
        [void]$stopSignal.Set()
        $form.Hide()
    }
})

try {
    if (Test-Path -LiteralPath $configFile) {
        if ($Minimized) {
            $script:startHidden = $true
            $form.ShowInTaskbar = $false
            $form.Opacity = 0
        }
        Start-Receiver $null
    } else {
        Show-Pairing '' '在手机网页点「添加设备」获取配对码。HTTP 地址仅用于可信局域网。'
    }
    $timer.Start()
    [Windows.Forms.Application]::Run($form)
} finally {
    [void]$stopSignal.Set()
    $timer.Dispose()
    if ($null -ne $trayIcon) {
        $trayIcon.Visible = $false
        $trayIcon.Dispose()
    }
    if ($null -ne $trayMenu) { $trayMenu.Dispose() }
    $form.Dispose()
    $stopSignal.Dispose()
    $showWindow.Dispose()
    $uiMutex.ReleaseMutex()
    $uiMutex.Dispose()
}
