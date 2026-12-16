Unicode True
Name "SERMAX AUTOGESTÃO"
OutFile "SERMAX-AUTOGESTAO-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\SERMAX AUTOGESTAO"
RequestExecutionLevel user
SetCompressor /SOLID lzma
Page directory
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles
Section "Instalar"
  SetOutPath "$INSTDIR"
  File /r "dist\SERMAX-AUTOGESTAO\*"
  CreateDirectory "$SMPROGRAMS\SERMAX AUTOGESTAO"
  CreateShortcut "$SMPROGRAMS\SERMAX AUTOGESTAO\SERMAX AUTOGESTÃO.lnk" "$INSTDIR\SERMAX-AUTOGESTAO.exe"
  CreateShortcut "$DESKTOP\SERMAX AUTOGESTÃO.lnk" "$INSTDIR\SERMAX-AUTOGESTAO.exe"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
SectionEnd
Section "Uninstall"
  Delete "$SMPROGRAMS\SERMAX AUTOGESTAO\SERMAX AUTOGESTÃO.lnk"
  RMDir "$SMPROGRAMS\SERMAX AUTOGESTAO"
  Delete "$DESKTOP\SERMAX AUTOGESTÃO.lnk"
  RMDir /r "$INSTDIR"
  ; Preserva banco e segredo em %LOCALAPPDATA%.
SectionEnd
