!cd "${__FILEDIR__}"
Unicode True
Name "SERMAX AUTOGESTÃO"
OutFile "..\dist\SERMAX-AUTOGESTAO-INSTALAR.exe"
InstallDir "$LOCALAPPDATA\Programs\SERMAX AUTOGESTAO"
RequestExecutionLevel user
SetCompressor /SOLID lzma

Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Section "Instalar"
  SetOutPath "$INSTDIR"
  File /r "..\dist\SERMAX-AUTOGESTAO-PORTATIL\*"
  CreateDirectory "$SMPROGRAMS\SERMAX AUTOGESTÃO"
  CreateShortcut "$SMPROGRAMS\SERMAX AUTOGESTÃO\SERMAX AUTOGESTÃO.lnk" "$INSTDIR\app\scripts\launch_windows.cmd"
  CreateShortcut "$DESKTOP\SERMAX AUTOGESTÃO.lnk" "$INSTDIR\app\scripts\launch_windows.cmd"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
SectionEnd

Section "Uninstall"
  Delete "$SMPROGRAMS\SERMAX AUTOGESTÃO\SERMAX AUTOGESTÃO.lnk"
  RMDir "$SMPROGRAMS\SERMAX AUTOGESTÃO"
  Delete "$DESKTOP\SERMAX AUTOGESTÃO.lnk"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir /r "$INSTDIR"
SectionEnd
