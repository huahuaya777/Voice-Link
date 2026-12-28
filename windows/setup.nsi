Unicode true
Target amd64-unicode
!include "MUI2.nsh"
!include "Sections.nsh"
!include "WinVer.nsh"
!include "x64.nsh"

!define APP_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\VoiceLinkDesktop"
!define PYTHONW "$INSTDIR\runtime\pythonw.exe"
!define DESKTOP_SCRIPT "$INSTDIR\windows\desktop.py"
!define APP_ICON "$INSTDIR\client\voicelink.ico"
!define MUI_ICON "${STAGING}/client/voicelink.ico"
!define MUI_UNICON "${STAGING}/client/voicelink.ico"

Name "VoiceLink"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\VoiceLink"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ShowInstDetails nevershow

!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"

Section "VoiceLink 服务和接收端"
    SectionIn RO
    IfFileExists "${PYTHONW}" 0 copy_files
        ExecWait '"${PYTHONW}" "${DESKTOP_SCRIPT}" stop' $0
        StrCmp $0 "0" copy_files
        MessageBox MB_OK|MB_ICONSTOP "正在运行的 VoiceLink 未能停止，请先关闭它再重试。" /SD IDOK
        Abort
    copy_files:
    SetOutPath "$INSTDIR\runtime"
    File /r "${STAGING}/runtime/*"
    SetOutPath "$INSTDIR\server"
    File /r "${STAGING}/server/*"
    SetOutPath "$INSTDIR\client"
    File "${STAGING}/client/VoiceLink-Windows.ps1"
    File "${STAGING}/client/VoiceLink-Windows-GUI.ps1"
    File "${STAGING}/client/voicelink.ico"
    SetOutPath "$INSTDIR\windows"
    File "${STAGING}/windows/desktop.py"

    CreateDirectory "$SMPROGRAMS\VoiceLink"
    CreateShortCut "$DESKTOP\VoiceLink.lnk" "${PYTHONW}" '"${DESKTOP_SCRIPT}" open' "${APP_ICON}"
    CreateShortCut "$SMPROGRAMS\VoiceLink\VoiceLink.lnk" "${PYTHONW}" '"${DESKTOP_SCRIPT}" open' "${APP_ICON}"
    CreateShortCut "$SMPROGRAMS\VoiceLink\VoiceLink 接收端.lnk" "${PYTHONW}" '"${DESKTOP_SCRIPT}" receive' "${APP_ICON}"
    CreateShortCut "$SMPROGRAMS\VoiceLink\停止 VoiceLink.lnk" "${PYTHONW}" '"${DESKTOP_SCRIPT}" stop' "${APP_ICON}"
    Delete "$SMSTARTUP\VoiceLink.lnk"

    WriteUninstaller "$INSTDIR\Uninstall.exe"
    WriteRegStr HKCU "${APP_KEY}" "DisplayName" "VoiceLink"
    WriteRegStr HKCU "${APP_KEY}" "DisplayVersion" "${APP_VERSION}"
    WriteRegStr HKCU "${APP_KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${APP_KEY}" "DisplayIcon" "${APP_ICON}"
    WriteRegStr HKCU "${APP_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegDWORD HKCU "${APP_KEY}" "NoModify" 1
    WriteRegDWORD HKCU "${APP_KEY}" "NoRepair" 1
SectionEnd

Section "登录 Windows 后在后台自动启动" AutoStart
    CreateShortCut "$SMSTARTUP\VoiceLink.lnk" "${PYTHONW}" '"${DESKTOP_SCRIPT}" background' "${APP_ICON}"
SectionEnd

Function .onInit
    ${Unless} ${AtLeastWin10}
        MessageBox MB_OK|MB_ICONSTOP "此安装包需要 Windows 10 或更新版本。" /SD IDOK
        Abort
    ${EndUnless}
    IfFileExists "${PYTHONW}" 0 done
    IfFileExists "$SMSTARTUP\VoiceLink.lnk" done
    !insertmacro UnselectSection ${AutoStart}
    done:
FunctionEnd

Function .onInstSuccess
    IfSilent done
    Exec '"${PYTHONW}" "${DESKTOP_SCRIPT}" open'
    done:
FunctionEnd

Section "Uninstall"
    IfFileExists "${PYTHONW}" 0 delete_files
        ExecWait '"${PYTHONW}" "${DESKTOP_SCRIPT}" stop' $0
        StrCmp $0 "0" delete_files
        MessageBox MB_OK|MB_ICONSTOP "VoiceLink 未能停止，请先关闭它再卸载。" /SD IDOK
        Abort
    delete_files:
    Delete "$SMSTARTUP\VoiceLink.lnk"
    Delete "$DESKTOP\VoiceLink.lnk"
    Delete "$SMPROGRAMS\VoiceLink\VoiceLink.lnk"
    Delete "$SMPROGRAMS\VoiceLink\VoiceLink 接收端.lnk"
    Delete "$SMPROGRAMS\VoiceLink\停止 VoiceLink.lnk"
    RMDir "$SMPROGRAMS\VoiceLink"
    DeleteRegKey HKCU "${APP_KEY}"
    RMDir /r "$INSTDIR\runtime"
    RMDir /r "$INSTDIR\server"
    RMDir /r "$INSTDIR\client"
    RMDir /r "$INSTDIR\windows"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir "$INSTDIR"
SectionEnd
