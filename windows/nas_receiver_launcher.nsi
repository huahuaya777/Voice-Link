Unicode true
Target amd64-unicode
!include "FileFunc.nsh"

Name "VoiceLink NAS 接收端"
OutFile "${OUTPUT}"
Icon "${ICON}"
RequestExecutionLevel user
SilentInstall silent
AutoCloseWindow true

Section
    ${GetParameters} $0
    StrCmp $0 "--minimized" 0 launch
    StrCpy $0 "-Minimized"
    Goto start
    launch:
    StrCpy $0 ""
    start:
    SetOutPath "$EXEDIR"
    nsExec::Exec '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -STA -ExecutionPolicy Bypass -File "$EXEDIR\VoiceLink-Windows-GUI.ps1" $0'
    Pop $1
    StrCmp $1 "0" done
    MessageBox MB_OK|MB_ICONSTOP "VoiceLink 接收端未能启动。请确认 Windows PowerShell 可用，再重新打开。" /SD IDOK
    done:
SectionEnd
