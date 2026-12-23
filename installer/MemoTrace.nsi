; ============================================================================
;  MemoTrace 安装脚本 (NSIS)
;
;  构建:
;      makensis installer\MemoTrace.nsi
;  产物:
;      installer\Output\MemoTrace-Setup-<ver>.exe
;
;  说明:
;    - 默认按【当前用户】安装到 %LOCALAPPDATA%\MemoTrace，无需管理员。
;    - 主程序需要管理员权限（读取微信进程内存以提取数据库密钥），
;      故快捷方式通过 ShellExecute 以 RunAs 方式启动。
; ============================================================================

Unicode true

!include "MUI2.nsh"
!include "FileFunc.nsh"

; ---------------------------------------------------------------- 基本信息
!define APP_NAME        "MemoTrace"
!define APP_PUBLISHER   "zhangzhenxi11"
!define APP_URL         "https://github.com/zhangzhenxi11/MemoTrace"
!define APP_EXE         "MemoTrace.exe"
!define APP_REGKEY      "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}"

!define APP_VERSION     "1.0.0"
!define APP_VERSION_NUM "1.0.0.0"

Name "${APP_NAME}"
BrandingText "${APP_NAME} ${APP_VERSION}"
OutFile "Output\${APP_NAME}-Setup-${APP_VERSION}.exe"
InstallDir "$LOCALAPPDATA\${APP_NAME}"
InstallDirRegKey HKCU "Software\${APP_NAME}" "InstallDir"
RequestExecutionLevel user          ; 安装本身不需要提权
ShowInstDetails show
ShowUninstDetails show

VIProductVersion "${APP_VERSION_NUM}"
VIAddVersionKey "ProductName"     "${APP_NAME}"
VIAddVersionKey "FileDescription" "${APP_NAME} 安装程序"
VIAddVersionKey "CompanyName"     "${APP_PUBLISHER}"
VIAddVersionKey "LegalCopyright"  "MIT License"
VIAddVersionKey "FileVersion"     "${APP_VERSION}"
VIAddVersionKey "ProductVersion"  "${APP_VERSION}"

; ---------------------------------------------------------------- 界面
!define MUI_ABORTWARNING
!define MUI_ICON   "${NSISDIR}\Contrib\Graphics\Icons\modern-install.ico"
!define MUI_UNICON "${NSISDIR}\Contrib\Graphics\Icons\modern-uninstall.ico"

!define MUI_WELCOMEPAGE_TITLE "欢迎安装 ${APP_NAME}"
!define MUI_WELCOMEPAGE_TEXT  "本程序将把 ${APP_NAME} 安装到您的电脑。$\r$\n$\r$\n${APP_NAME} 可导出并分析本机微信聊天记录：$\r$\n  - 首次运行会读取微信数据库并解密（需要管理员权限）$\r$\n  - 之后在图形界面中选择联系人与导出格式$\r$\n$\r$\n点击“下一步”继续。"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "立即启动 ${APP_NAME}"
!define MUI_FINISHPAGE_LINK "项目主页"
!define MUI_FINISHPAGE_LINK_LOCATION "${APP_URL}"
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"

; ================================================================ 安装
Section "主程序" SEC_MAIN
    SectionIn RO

    SetOutPath "$INSTDIR"

    ; 主程序（由 PyInstaller 生成，单文件自包含）
    File "..\dist\${APP_EXE}"

    ; 说明文档
    File "/oname=README.md" "..\README-Merged.md"
    File "/oname=LICENSE"   "..\LICENSE"

    ; 安装信息写入注册表（供卸载程序使用）
    WriteRegStr HKCU "Software\${APP_NAME}" "InstallDir" "$INSTDIR"
    WriteRegStr HKCU "Software\${APP_NAME}" "Version"    "${APP_VERSION}"

    ; 控制面板“卸载程序”条目
    WriteRegStr   HKCU "${APP_REGKEY}" "DisplayName"     "${APP_NAME}"
    WriteRegStr   HKCU "${APP_REGKEY}" "DisplayVersion"  "${APP_VERSION}"
    WriteRegStr   HKCU "${APP_REGKEY}" "Publisher"       "${APP_PUBLISHER}"
    WriteRegStr   HKCU "${APP_REGKEY}" "URLInfoAbout"    "${APP_URL}"
    WriteRegStr   HKCU "${APP_REGKEY}" "DisplayIcon"     "$INSTDIR\${APP_EXE}"
    WriteRegStr   HKCU "${APP_REGKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegStr   HKCU "${APP_REGKEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
    WriteRegDWORD HKCU "${APP_REGKEY}" "NoModify" 1
    WriteRegDWORD HKCU "${APP_REGKEY}" "NoRepair" 1

    ; 估算安装体积
    ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
    IntFmt $0 "0x%08X" $0
    WriteRegDWORD HKCU "${APP_REGKEY}" "EstimatedSize" "$0"

    ; 卸载程序
    WriteUninstaller "$INSTDIR\Uninstall.exe"

    ; ---------------- 快捷方式 ----------------
    ; 开始菜单
    CreateDirectory "$SMPROGRAMS\${APP_NAME}"
    CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" \
        "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0 SW_SHOWNORMAL "" "以管理员身份运行 ${APP_NAME}"
    CreateShortCut "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk" \
        "$INSTDIR\Uninstall.exe"

    ; 桌面
    CreateShortCut "$DESKTOP\${APP_NAME}.lnk" \
        "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0 SW_SHOWNORMAL "" "以管理员身份运行 ${APP_NAME}"
SectionEnd

; ================================================================ 卸载
Section "Uninstall"
    ; 删除安装目录内的文件
    Delete "$INSTDIR\${APP_EXE}"
    Delete "$INSTDIR\README.md"
    Delete "$INSTDIR\LICENSE"
    Delete "$INSTDIR\Uninstall.exe"

    ; 删除快捷方式
    Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk"
    Delete "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk"
    RMDir  "$SMPROGRAMS\${APP_NAME}"
    Delete "$DESKTOP\${APP_NAME}.lnk"

    ; 注册表
    DeleteRegKey HKCU "${APP_REGKEY}"
    DeleteRegKey HKCU "Software\${APP_NAME}"

    ; 若目录中仍有用户数据（decrypted / data / all_keys.json）则保留，
    ; 仅当目录为空时移除。
    RMDir "$INSTDIR"

    ; 询问是否保留用户数据
    MessageBox MB_YESNO|MB_ICONQUESTION \
        "是否同时删除程序生成的数据？$\r$\n$\r$\n位置：$LOCALAPPDATA\${APP_NAME}$\r$\n（包含解密后的聊天数据库与导出结果）$\r$\n$\r$\n选择“否”将保留这些数据。" \
        IDYES delete_data IDNO done
    delete_data:
        RMDir /r "$LOCALAPPDATA\${APP_NAME}\decrypted"
        RMDir /r "$LOCALAPPDATA\${APP_NAME}\data"
        Delete "$LOCALAPPDATA\${APP_NAME}\all_keys.json"
        RMDir  "$LOCALAPPDATA\${APP_NAME}"
    done:
SectionEnd

; ================================================================ 函数
Function .onInit
    ; 允许静默安装时指定目录： MemoTrace-Setup.exe /S /D=C:\path
    ; （NSIS 原生支持 /D，无需额外处理）
FunctionEnd
