# VoiceLink V1.0 receiver for Windows 10/11, Windows PowerShell 5.1.
# Run in the interactive user session, without elevation.
param(
    [switch]$Reset,
    [string]$ConfigDirectory,
    [string]$LocalUrl,
    [hashtable]$Pairing,
    [bool]$AutoPaste,
    [System.Collections.Concurrent.ConcurrentQueue[object]]$StatusQueue,
    [System.Threading.ManualResetEvent]$StopSignal
)
$ErrorActionPreference = 'Stop'
$updatePaste = $PSBoundParameters.ContainsKey('AutoPaste')
if ($LocalUrl -and $LocalUrl -notmatch '^http://127\.0\.0\.1:[0-9]+$') {throw 'Local server must use the loopback address.'}
if ([Threading.Thread]::CurrentThread.GetApartmentState() -ne 'STA') { throw 'Start this script using Start-Windows.cmd (STA required).' }
Add-Type -AssemblyName System.Windows.Forms
if (-not ('VoiceLinkKeys' -as [type])) {
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class VoiceLinkKeys {
    [StructLayout(LayoutKind.Sequential)] struct MouseInput {
        public int dx,dy; public uint data,flags,time; public UIntPtr extra;
    }
    [StructLayout(LayoutKind.Sequential)] struct KeyInput {
        public ushort vk,scan; public uint flags,time; public UIntPtr extra;
    }
    [StructLayout(LayoutKind.Explicit)] struct InputUnion {
        [FieldOffset(0)] public MouseInput mouse;
        [FieldOffset(0)] public KeyInput key;
    }
    [StructLayout(LayoutKind.Sequential)] struct Input {
        public uint type; public InputUnion data;
    }
    [DllImport("user32.dll",SetLastError=true)] static extern uint SendInput(uint count, Input[] inputs,int size);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
    static Input Key(ushort vk,bool up) {
        Input i = new Input(); i.type=1; i.data.key.vk=vk; i.data.key.flags=up?2u:0u; return i;
    }
    public static bool Paste(bool terminal) {
        foreach(int key in new int[]{0x10,0x11,0x12,0x5B,0x5C})
            if((GetAsyncKeyState(key)&0x8000)!=0) return false;
        Input[] keys = terminal ?
            new Input[]{Key(0x11,false),Key(0x10,false),Key(0x56,false),Key(0x56,true),Key(0x10,true),Key(0x11,true)} :
            new Input[]{Key(0x11,false),Key(0x56,false),Key(0x56,true),Key(0x11,true)};
        uint n=SendInput((uint)keys.Length,keys,Marshal.SizeOf(typeof(Input)));
        if(n!=(uint)keys.Length && n>0) {
            Input[] release=new Input[]{Key(0x56,true),Key(0x10,true),Key(0x11,true)};
            SendInput((uint)release.Length,release,Marshal.SizeOf(typeof(Input)));
        }
        return n==(uint)keys.Length;
    }
    public static bool Enter() {
        foreach(int key in new int[]{0x10,0x11,0x12,0x5B,0x5C})
            if((GetAsyncKeyState(key)&0x8000)!=0) return false;
        Input[] keys = new Input[]{Key(0x0D,false),Key(0x0D,true)};
        uint n=SendInput((uint)keys.Length,keys,Marshal.SizeOf(typeof(Input)));
        if(n==1) {
            Input[] release=new Input[]{Key(0x0D,true)};
            SendInput((uint)release.Length,release,Marshal.SizeOf(typeof(Input)));
        }
        return n==(uint)keys.Length;
    }
}
'@
}
$ConfigDir = if ($ConfigDirectory) {$ConfigDirectory} else {Join-Path $env:LOCALAPPDATA 'VoiceLink'}
$ConfigFile = Join-Path $ConfigDir 'agent.json'
function Validate-Server([string]$Value) {
    $Value=$Value.Trim().TrimEnd('/')
    $u=$null
    if (-not [Uri]::TryCreate($Value,[UriKind]::Absolute,[ref]$u) -or $u.Scheme -notin @('http','https') -or $u.AbsolutePath -ne '/' -or $u.Query -or $u.Fragment -or $u.UserInfo) { throw 'Use a server URL like http://192.0.2.10:8788' }
    return $Value
}
function Call-Api([string]$Base,[string]$Path,[hashtable]$Body,[string]$Token='') {
    $headers=@{Accept='application/json'}
    if ($Token) {$headers.Authorization='Bearer '+$Token}
    $bytes=[Text.Encoding]::UTF8.GetBytes(($Body|ConvertTo-Json -Depth 5 -Compress))
    Invoke-RestMethod -Uri ($Base+$Path) -Method Post -Headers $headers -ContentType 'application/json; charset=utf-8' -Body $bytes -TimeoutSec 6 -ErrorAction Stop
}
function Set-TextClipboard([string]$Text) {
    for ($i=0;$i -lt 12;$i++) {
        try { [Windows.Forms.Clipboard]::SetText($Text,[Windows.Forms.TextDataFormat]::UnicodeText); return }
        catch { Start-Sleep -Milliseconds 100 }
    }
    throw 'Clipboard is busy or unavailable.'
}
function Read-Pairing {
    Write-Host 'VoiceLink first-time setup'
    $server = if ($LocalUrl) {Validate-Server $LocalUrl} else {Validate-Server (Read-Host 'Server URL (e.g. http://192.0.2.10:8788)')}
    if (-not $LocalUrl -and $server.StartsWith('http://')) {
        Write-Warning 'HTTP is unencrypted. Use only on a trusted private LAN.'
        if ((Read-Host 'Continue? [y/N]') -ne 'y') { return }
    }
    $code=(Read-Host 'One-time pairing code').Trim()
    $name=(Read-Host "Computer name (default: $env:COMPUTERNAME)").Trim()
    if (-not $name) { $name=$env:COMPUTERNAME }
    $allow=((Read-Host 'Allow automatic paste from your phone? [y/N]') -eq 'y')
    return @{server=$server; code=$code; name=$name; allow_paste=$allow}
}

function Write-ReceiverConfig($Data) {
    New-Item -ItemType Directory -Path $ConfigDir -Force | Out-Null
    $temp = Join-Path $ConfigDir ('agent-' + [Guid]::NewGuid() + '.tmp')
    try {
        $Data | ConvertTo-Json | Set-Content -LiteralPath $temp -Encoding UTF8
        if ([IO.File]::Exists($ConfigFile)) {
            [IO.File]::Replace($temp, $ConfigFile, [NullString]::Value)
        } else {
            [IO.File]::Move($temp, $ConfigFile)
        }
    } finally {
        [IO.File]::Delete($temp)
    }
}

function Save-Pairing([hashtable]$Values) {
    $server = if ($LocalUrl) {Validate-Server $LocalUrl} else {Validate-Server $Values.server}
    if (-not $Values.code) { throw 'Enter the pairing code shown on the phone.' }
    $reg=Call-Api $server '/api/pair' @{code=$Values.code;name=$Values.name;platform='Windows'}
    Write-ReceiverConfig @{server=$server;device_id=$reg.device_id;token=$reg.token;allow_paste=$Values.allow_paste}
}

function Publish-State([string]$State, [string]$Address = '', [bool]$AutoPaste = $false) {
    if ($null -ne $StatusQueue) {
        $StatusQueue.Enqueue(@{state=$State; server=$Address; auto=$AutoPaste})
        return
    }
    switch ($State) {
        'connecting' { Write-Host "Connecting to $Address. Minimize this window to keep receiving." }
        'online' { Write-Host "VoiceLink connected to $Address." }
        'reconnecting' { Write-Warning 'Connection interrupted. Retrying...' }
        'revoked' { Write-Warning 'Pairing revoked. Run Reset-Windows.cmd to pair again.' }
    }
}

function Wait-Receiver([int]$Milliseconds) {
    if ($null -eq $StopSignal) {
        Start-Sleep -Milliseconds $Milliseconds
        return $false
    }
    return $StopSignal.WaitOne($Milliseconds)
}

function Receive-Text($Conf, [string]$Server) {
    $modes=@('clipboard')
    $automatic = $Conf.allow_paste -eq $true
    if ($automatic) {$modes+=@('normal','terminal')}
    Publish-State 'connecting' $Server $automatic
    $previous = 'connecting'
    while ($null -eq $StopSignal -or -not $StopSignal.WaitOne(0)) {
        $delay = 700
        try {
            $answer=Call-Api $Server '/api/agent/poll' @{device_id=$Conf.device_id;modes=$modes;auto_enter=$automatic} $Conf.token
        } catch {
            if ($_.Exception.Response -and ([int]$_.Exception.Response.StatusCode -eq 401)) {
                Publish-State 'revoked' $Server $automatic
                return $false
            }
            if ($previous -ne 'reconnecting') { Publish-State 'reconnecting' $Server $automatic }
            $previous = 'reconnecting'
            if (Wait-Receiver 3000) { break }
            continue
        }
        if ($null -ne $StopSignal -and $StopSignal.WaitOne(0)) { break }
        if ($previous -ne 'online') { Publish-State 'online' $Server $automatic }
        $previous = 'online'
        $m=$answer.message
        if ($null -eq $m) {
            if (Wait-Receiver $delay) { break }
            continue
        }
        $status='failed'; $detail=''
        try {
            if ($m.mode -notin $modes) {throw 'Selected mode is disabled.'}
            $focus=[VoiceLinkKeys]::GetForegroundWindow()
            Set-TextClipboard ([string]$m.text)
            $status='clipboard_ready'
            if ($m.mode -ne 'clipboard') {
                if ($focus -ne [IntPtr]::Zero -and $focus -eq [VoiceLinkKeys]::GetForegroundWindow() -and [VoiceLinkKeys]::Paste($m.mode -eq 'terminal')) {
                    $status='paste_requested'
                    if ($m.submit -eq $true) {
                        Start-Sleep -Milliseconds 80
                        if ($focus -eq [VoiceLinkKeys]::GetForegroundWindow() -and [VoiceLinkKeys]::Enter()) {
                            $status='submit_requested'
                        } else {$detail='Enter unavailable; press Enter manually.'}
                    }
                } else {$detail='Paste unavailable; text is on clipboard. Paste manually.'}
            }
        } catch {$detail='Clipboard or input operation failed.'; $status='failed'}
        if ($null -eq $StatusQueue) { Write-Host "Received: $status" }
        try {Call-Api $Server '/api/agent/ack' @{device_id=$Conf.device_id;message_id=$m.id;status=$status;detail=$detail} $Conf.token|Out-Null}
        catch {Write-Warning 'Acknowledgment failed; will not paste again.'}
        if (Wait-Receiver $delay) { break }
    }
    return $true
}

$mutexName = if ($ConfigDirectory) {'Local\VoiceLinkDesktopReceiver-'} else {'Local\VoiceLinkReceiver-'}
$mutex = [Threading.Mutex]::new($false, ($mutexName + $env:USERNAME))
try { $acquired = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $acquired = $true }
if (-not $acquired) {
    $mutex.Dispose()
    Publish-State 'busy'
    if ($null -eq $StatusQueue) { throw 'VoiceLink is already running. Close it first.' }
    return
}
try {
    if ($Reset -and (Test-Path $ConfigFile)) { Remove-Item -LiteralPath $ConfigFile -Force }
    if ($null -eq $Pairing -and -not (Test-Path -LiteralPath $ConfigFile)) {
        if ($null -ne $StatusQueue) {
            Publish-State 'pair_required'
            return
        }
        $Pairing = Read-Pairing
        if ($null -eq $Pairing) { return }
    }
    if ($null -ne $Pairing) {
        try { Save-Pairing $Pairing }
        catch {
            if ($null -eq $StatusQueue) { throw }
            Publish-State 'pair_failed' $Pairing.server
            return
        }
    }
    $conf=Get-Content -LiteralPath $ConfigFile -Raw -Encoding UTF8|ConvertFrom-Json
    if ($updatePaste) {
        $conf | Add-Member -NotePropertyName allow_paste -NotePropertyValue $AutoPaste -Force
        Write-ReceiverConfig $conf
    }
    $server = if ($LocalUrl) {Validate-Server $LocalUrl} else {Validate-Server $conf.server}
    $healthy = Receive-Text $conf $server
    if (-not $healthy -and $null -eq $StatusQueue) { exit 1 }
} finally {
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}
