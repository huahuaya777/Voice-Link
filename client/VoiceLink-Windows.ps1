# VoiceLink V1.0 receiver for Windows 10/11, Windows PowerShell 5.1.
# Run in the interactive user session, without elevation.
param([switch]$Reset)
$ErrorActionPreference = 'Stop'
$mutex = [System.Threading.Mutex]::new($false, ('Local\VoiceLinkReceiver-' + $env:USERNAME))
try { $acquired = $mutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $acquired = $true }
if (-not $acquired) { Write-Warning 'VoiceLink is already running. Close it first.'; exit 1 }
if ([Threading.Thread]::CurrentThread.GetApartmentState() -ne 'STA') { throw 'Start this script using Start-Windows.cmd (STA required).' }
Add-Type -AssemblyName System.Windows.Forms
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
}
'@
$ConfigDir = Join-Path $env:LOCALAPPDATA 'VoiceLink'
$ConfigFile = Join-Path $ConfigDir 'agent.json'
if ($Reset -and (Test-Path $ConfigFile)) { Remove-Item -LiteralPath $ConfigFile -Force }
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
if (-not (Test-Path $ConfigFile)) {
    Write-Host 'VoiceLink first-time setup'
    $server=Validate-Server (Read-Host 'Server URL (e.g. http://192.0.2.10:8788)')
    if ($server.StartsWith('http://')) {
        Write-Warning 'HTTP is unencrypted. Use only on a trusted private LAN.'
        if ((Read-Host 'Continue? [y/N]') -ne 'y') { exit }
    }
    $code=(Read-Host 'One-time pairing code').Trim()
    $name=(Read-Host "Computer name (default: $env:COMPUTERNAME)").Trim()
    if (-not $name) { $name=$env:COMPUTERNAME }
    $allow=((Read-Host 'Allow automatic paste from your phone? [y/N]') -eq 'y')
    $reg=Call-Api $server '/api/pair' @{code=$code;name=$name;platform='Windows'}
    New-Item -ItemType Directory -Path $ConfigDir -Force | Out-Null
    @{server=$server;device_id=$reg.device_id;token=$reg.token;allow_paste=$allow}|ConvertTo-Json|Set-Content -LiteralPath $ConfigFile -Encoding UTF8
}
$conf=Get-Content -LiteralPath $ConfigFile -Raw -Encoding UTF8|ConvertFrom-Json
$server=Validate-Server $conf.server
$modes=@('clipboard')
if ($conf.allow_paste -eq $true) {$modes+=@('normal','terminal')}
Write-Host "VoiceLink connected to $server; modes: $($modes -join ', ')"
Write-Host 'Minimize this window while working. Close it or press Ctrl+C to disconnect.'
$previousError=$false
while ($true) {
    try {
        $answer=Call-Api $server '/api/agent/poll' @{device_id=$conf.device_id;modes=$modes} $conf.token
        if ($previousError) {Write-Host 'Connection restored.'}
        $previousError=$false
        $m=$answer.message
        if ($null -ne $m) {
            $status='failed'; $detail=''
            try {
                if ($m.mode -notin $modes) {throw 'Selected mode is disabled.'}
                $focus=[VoiceLinkKeys]::GetForegroundWindow()
                Set-TextClipboard ([string]$m.text)
                $status='clipboard_ready'
                if ($m.mode -ne 'clipboard') {
                    if ($focus -ne [IntPtr]::Zero -and $focus -eq [VoiceLinkKeys]::GetForegroundWindow() -and [VoiceLinkKeys]::Paste($m.mode -eq 'terminal')) {
                        $status='paste_requested'
                    } else {$detail='Paste unavailable; text is on clipboard. Paste manually.'}
                }
            } catch {$detail='Clipboard or input operation failed.'; $status='failed'}
            Write-Host "Received: $status"
            try {Call-Api $server '/api/agent/ack' @{device_id=$conf.device_id;message_id=$m.id;status=$status;detail=$detail} $conf.token|Out-Null}
            catch {Write-Warning 'Acknowledgment failed; will not paste again.'}
        }
        Start-Sleep -Milliseconds 700
    } catch {
        if ($_.Exception.Response -and ([int]$_.Exception.Response.StatusCode -eq 401)) {
            Write-Warning 'Pairing revoked. Run Reset-Windows.cmd to pair again.'; exit 1
        }
        if (-not $previousError) {Write-Warning 'Connection interrupted. Retrying...'}
        $previousError=$true; Start-Sleep -Seconds 3
    }
}
