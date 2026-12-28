Unicode true
Target amd64-unicode
!include "MUI2.nsh"
!include "Sections.nsh"
!include "WinVer.nsh"

!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\VoiceLinkNasReceiver"
!define RECEIVER "$INSTDIR\VoiceLink-NAS-Receiver.exe"
!define SHORTCUT "VoiceLink NAS 接收端.lnk"
!define MUI_ICON "${STAGING}/voicelink.ico"
!define MUI_UNICON "${STAGING}/voicelink.ico"

Name "VoiceLink NAS 接收端"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\VoiceLink-NAS-Receiver"
RequestExecutionLevel user
ShowInstDetails nevershow

!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"

Section "VoiceLink NAS 接收端"
    SectionIn RO
    IfFileExists "${RECEIVER}" 0 copy_files
        ClearErrors
        FileOpen $0 "${RECEIVER}" a
        IfErrors running
        FileClose $0
        Goto copy_files
    running:
        MessageBox MB_OK|MB_ICONSTOP "请先关闭正在运行的 VoiceLink NAS 接收端，再运行安装包。" /SD IDOK
        Abort
    copy_files:
    SetOutPath "$INSTDIR"
    File "${STAGING}/VoiceLink-NAS-Receiver.exe"
    File "${STAGING}/VoiceLink-Windows-GUI.ps1"
    File "${STAGING}/VoiceLink-Windows.ps1"
    File "${STAGING}/voicelink.ico"
    CreateShortCut "$DESKTOP\${SHORTCUT}" "${RECEIVER}" "" "$INSTDIR\voicelink.ico"
    CreateShortCut "$SMPROGRAMS\${SHORTCUT}" "${RECEIVER}" "" "$INSTDIR\voicelink.ico"
    Delete "$SMSTARTUP\${SHORTCUT}"
    WriteUninstaller "$INSTDIR\Uninstall.exe"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "VoiceLink NAS 接收端"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\voicelink.ico"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
    WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
SectionEnd

Section /o "登录 Windows 后最小化启动" AutoStart
    CreateShortCut "$SMSTARTUP\${SHORTCUT}" "${RECEIVER}" "--minimized" "$INSTDIR\voicelink.ico"
SectionEnd

Function .onInit
    ${Unless} ${AtLeastWin10}
        MessageBox MB_OK|MB_ICONSTOP "此安装包需要 Windows 10 或更新版本。" /SD IDOK
        Abort
    ${EndUnless}
    IfFileExists "$SMSTARTUP\${SHORTCUT}" 0 done
    !insertmacro SelectSection ${AutoStart}
    done:
FunctionEnd

Function .onInstSuccess
    IfSilent done
    Exec '"${RECEIVER}"'
    done:
FunctionEnd

Section "Uninstall"
    Delete "$SMSTARTUP\${SHORTCUT}"
    Delete "$DESKTOP\${SHORTCUT}"
    Delete "$SMPROGRAMS\${SHORTCUT}"
    DeleteRegKey HKCU "${UNINSTALL_KEY}"
    Delete /REBOOTOK "${RECEIVER}"
    Delete "$INSTDIR\VoiceLink-Windows-GUI.ps1"
    Delete "$INSTDIR\VoiceLink-Windows.ps1"
    Delete "$INSTDIR\voicelink.ico"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir /REBOOTOK "$INSTDIR"
SectionEnd
