Unicode true
!include "MUI2.nsh"
!include "x64.nsh"

!ifndef SetupName
    !define SetupName "EvaDestroyer-Instalador"
!endif

!ifdef LocalTest
    !define AppTitle "EvaDestroyer - Prueba local"
    !define AppDirectory "EvaDestroyer-PruebaLocal"
    !define UninstallId "EvaDestroyer-PruebaLocal"
!else
    !define AppTitle "EvaDestroyer"
    !define AppDirectory "EvaDestroyer"
    !define UninstallId "AulaChispa"
!endif

!define UninstallKey "Software\Microsoft\Windows\CurrentVersion\Uninstall\${UninstallId}"
Name "${AppTitle}"
OutFile "${__FILEDIR__}\dist\${SetupName}.exe"
InstallDir "$LOCALAPPDATA\Programs\${AppDirectory}"
InstallDirRegKey HKCU "${UninstallKey}" "InstallLocation"
RequestExecutionLevel user
SetCompressor zlib

!define MUI_FINISHPAGE_RUN "$INSTDIR\EvaDestroyer.exe"
!define MUI_ICON "${__FILEDIR__}\assets\EvaDestroyer.ico"
!define MUI_UNICON "${__FILEDIR__}\assets\EvaDestroyer.ico"
!define MUI_FINISHPAGE_RUN_TEXT "Iniciar EvaDestroyer"
!define MUI_FINISHPAGE_RUN_PARAMETERS "--background"
!define MUI_FINISHPAGE_TEXT "EvaDestroyer se iniciará en la bandeja al entrar a Windows. Puedes abrir el panel o salir desde su icono junto al reloj."
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Spanish"

Function .onInit
    ${IfNot} ${RunningX64}
        MessageBox MB_ICONSTOP "EvaDestroyer requiere Windows de 64 bits."
        Abort
    ${EndIf}
FunctionEnd

!macro StopRunning
    ${If} ${FileExists} "$INSTDIR\EvaDestroyer.exe"
        ClearErrors
        ExecWait '"$INSTDIR\EvaDestroyer.exe" --shutdown' $0
        ${If} ${Errors}
        ${OrIf} $0 != 0
            MessageBox MB_ICONSTOP "Cierra EvaDestroyer desde el icono junto al reloj y vuelve a intentarlo."
            Abort
        ${EndIf}
        Sleep 750
    ${EndIf}
!macroend

Section "${AppTitle}"
    SetShellVarContext current
    !insertmacro StopRunning
    SetOutPath "$INSTDIR"
    !ifdef AppBinary
        File /oname=EvaDestroyer.exe "${__FILEDIR__}\dist\${AppBinary}"
    !else
        File /r "${__FILEDIR__}\dist\EvaDestroyer\*"
    !endif
    WriteUninstaller "$INSTDIR\Desinstalar.exe"
    CreateShortcut "$SMPROGRAMS\${AppTitle}.lnk" "$INSTDIR\EvaDestroyer.exe"
    CreateShortcut "$SMSTARTUP\${AppTitle}.lnk" "$INSTDIR\EvaDestroyer.exe" "--background"
    WriteRegStr HKCU "${UninstallKey}" "DisplayName" "${AppTitle}"
    WriteRegStr HKCU "${UninstallKey}" "DisplayVersion" "1.3.3"
    WriteRegStr HKCU "${UninstallKey}" "DisplayIcon" "$INSTDIR\EvaDestroyer.exe"
    WriteRegStr HKCU "${UninstallKey}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${UninstallKey}" "UninstallString" '"$INSTDIR\Desinstalar.exe"'
    WriteRegDWORD HKCU "${UninstallKey}" "NoModify" 1
    WriteRegDWORD HKCU "${UninstallKey}" "NoRepair" 1
SectionEnd

Section "Uninstall"
    SetShellVarContext current
    !insertmacro StopRunning
    Delete "$SMSTARTUP\${AppTitle}.lnk"
    Delete "$SMPROGRAMS\${AppTitle}.lnk"
    Delete "$INSTDIR\EvaDestroyer.exe"
    !ifndef AppBinary
        RMDir /r "$INSTDIR\EvaDestroyer-runtime"
    !endif
    Delete "$INSTDIR\Desinstalar.exe"
    RMDir "$INSTDIR"
    DeleteRegKey HKCU "${UninstallKey}"
SectionEnd
