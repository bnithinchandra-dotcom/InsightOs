!define APPNAME "InsightOS"
!define APPID "InsightOS"
!define APPVERSION "0.1.0"

Name "${APPNAME}"
OutFile "..\..\dist\InsightOS-Setup-${APPVERSION}.exe"
InstallDir "$LOCALAPPDATA\${APPNAME}"
RequestExecutionLevel user

Page directory
Page components
Page instfiles

Section "Application files"
  SetOutPath "$INSTDIR"
  File /r "..\..\dist\InsightOS-Backend\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateDirectory "$LOCALAPPDATA\${APPNAME}\Data"
  CreateDirectory "$LOCALAPPDATA\${APPNAME}\Data\Uploads"
  CreateDirectory "$LOCALAPPDATA\${APPNAME}\Data\Logs"
  CreateDirectory "$LOCALAPPDATA\${APPNAME}\Data\Temporary"
  CreateShortcut "$SMPROGRAMS\${APPNAME}.lnk" "$INSTDIR\InsightOS-Backend.exe"
SectionEnd

Section "Uninstall"
  SectionIn RO
  Delete "$SMPROGRAMS\${APPNAME}.lnk"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir /r "$INSTDIR"
SectionEnd

Section /o "Complete uninstall (explicit confirmation)"
  MessageBox MB_YESNO|MB_ICONEXCLAMATION "Remove InsightOS-owned datasets, database data, models and settings?" /SD IDNO IDYES complete_uninstall IDNO skip_complete
complete_uninstall:
  RMDir /r "$LOCALAPPDATA\${APPNAME}\Data"
skip_complete:
SectionEnd
