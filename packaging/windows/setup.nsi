; tabmancer's setup for Windows. Build it with packaging/windows/build.py, which hands over VERSION, UV (a uv.exe), ART
; (side.bmp, head.bmp, setup.ico from scripts/setup_art.py), LICENSES and OUT.
;
; It carries uv alone and lets it fetch the rest (a Python, Qt, tabmancer from PyPI) into $INSTDIR: tools, bin, python and
; cache. So the window's own update works as in any uv install, and nothing of a uv or a Python you have is touched.
; No administrator: it is yours alone. The PATH and the Start menu are winsetup.py's: a string here ends at 1024 letters.
;
; A tabmancer uv or pipx installed is found first (LookForOld), and a page asks: take its place, or go beside it. It is taken
; away last of all, by winsetup.moved, once this one is there and starts. One that runs from its source is never touched.
;
; Silent: tabmancer-setup.exe /S [/MOVE] [/D=C:\a\folder]. /MOVE takes the place of the old one; without it /S goes beside.
; It ends with 0 (done), 1 (nothing done: the old one runs from its source), 3 (nothing done: tabmancer is running), 4 (could
; not be fetched), 5 (does not start), 6 (done, but the old one is still there).
; For a try (tests): TABMANCER_SETUP_KEY, a registry key under HKEY_CURRENT_USER to use instead of your own (no old one is
; looked for then), TABMANCER_SHORTCUT_DIR for the shortcuts, TABMANCER_SETUP_FROM, what uv is asked for instead of the
; version on PyPI.

Unicode true
!include MUI2.nsh
!include nsDialogs.nsh
!include LogicLib.nsh
!include FileFunc.nsh
!include StrFunc.nsh
!include WinVer.nsh
!include x64.nsh

Name "tabmancer"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\tabmancer"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ManifestDPIAware true
BrandingText "tabmancer ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey ProductName "tabmancer"
VIAddVersionKey ProductVersion "${VERSION}"
VIAddVersionKey FileVersion "${VERSION}"
VIAddVersionKey FileDescription "tabmancer setup"
VIAddVersionKey LegalCopyright "Code: Apache-2.0. Robot: see LICENSE-ROBOT."

!define UNINSTALL "Software\Microsoft\Windows\CurrentVersion\Uninstall\tabmancer"
!define PYTHON "$INSTDIR\tools\tabmancer\Scripts\python.exe"
!define PBS_MARQUEE 0x08

!define MUI_ICON "${ART}\setup.ico"
!define MUI_UNICON "${ART}\setup.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${ART}\side.bmp"
!define MUI_WELCOMEFINISHPAGE_BITMAP_STRETCH AspectFitHeight
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "${ART}\side.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP_STRETCH AspectFitHeight
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "${ART}\head.bmp"
!define MUI_HEADERIMAGE_UNBITMAP "${ART}\head.bmp"
!define MUI_HEADERIMAGE_BITMAP_STRETCH AspectFitHeight
!define MUI_HEADERIMAGE_UNBITMAP_STRETCH AspectFitHeight
!define MUI_BGCOLOR 09090B
!define MUI_TEXTCOLOR E4E4E7
!define MUI_ABORTWARNING

!define MUI_WELCOMEPAGE_TITLE "tabmancer ${VERSION}"
!define MUI_WELCOMEPAGE_TEXT "All your coding agents in one window.$\r$\n$\r$\nThis puts tabmancer on this computer, for you alone. It fetches about 130 MB: tabmancer, a Python of its own and the window's parts (Qt).$\r$\n$\r$\nYour sessions stay where they are. You need Claude Code, Codex or Antigravity for there to be any."
!insertmacro MUI_PAGE_WELCOME
Page custom AskOld AskedOld
!insertmacro MUI_PAGE_INSTFILES
Var Said  ; the last page's words
!define MUI_FINISHPAGE_TITLE "tabmancer is here"
!define MUI_FINISHPAGE_TEXT "$Said"
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Open tabmancer"
!define MUI_FINISHPAGE_RUN_FUNCTION OpenIt
!define MUI_PAGE_CUSTOMFUNCTION_SHOW LightTick
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Var Key   ; where it writes in the registry: your own, or a try's
Var From  ; what uv installs
Var Uv    ; the environment of a tabmancer uv installed, "" for none
Var Pipx  ; the same of pipx's
Var Dev   ; one that runs from its source: left alone, whoever installed it
Var Move  ; 1: this one takes the place of $Uv and $Pipx
Var ToMove
Var ToStay
${Using:StrFunc} StrLoc

!macro SayIn NAME VALUE
  System::Call 'kernel32::SetEnvironmentVariable(t "${NAME}", t "${VALUE}")i.r0'
!macroend

; uv stays inside $INSTDIR: the same names as winsetup.env.
!macro UvInside
  !insertmacro SayIn UV_TOOL_DIR "$INSTDIR\tools"
  !insertmacro SayIn UV_TOOL_BIN_DIR "$INSTDIR\bin"
  !insertmacro SayIn UV_PYTHON_INSTALL_DIR "$INSTDIR\python"
  !insertmacro SayIn UV_CACHE_DIR "$INSTDIR\cache"
  !insertmacro SayIn UV_PYTHON_PREFERENCE "only-managed"
  !insertmacro SayIn UV_PYTHON_INSTALL_REGISTRY "0"
  !insertmacro SayIn PYTHONUTF8 "1"
!macroend

!macro FindKey
  ReadEnvStr $Key TABMANCER_SETUP_KEY
  ${If} $Key == ""
    StrCpy $Key "${UNINSTALL}"
  ${Else}
    StrCpy $Key "$Key\Uninstall"
  ${EndIf}
!macroend

; Whatever runs from here (the window, a session's `team listen`) runs one of these two, and Windows opens a program that runs
; for nobody to write in. (Renaming its folder says nothing: Windows allows that.) The same goes for one whose place this
; one takes.
!macro WaitTillClosed UN
Function ${UN}WaitTillClosed
  again:
  StrCpy $1 ""
  ${ForEach} $2 1 6 + 1
    StrCpy $3 "$INSTDIR\tools\tabmancer"
    ${If} $2 > 2
      StrCpy $3 $Uv
    ${EndIf}
    ${If} $2 > 4
      StrCpy $3 $Pipx
    ${EndIf}
    IntOp $4 $2 % 2
    ${If} $4 == 1
      StrCpy $3 "$3\Scripts\python.exe"
    ${Else}
      StrCpy $3 "$3\Scripts\pythonw.exe"
    ${EndIf}
    ${If} $2 > 2
    ${AndIf} $Move != 1
      ${Break}
    ${EndIf}
    ${If} ${FileExists} "$3"
      ClearErrors
      FileOpen $4 "$3" a
      ${If} ${Errors}
        StrCpy $1 "runs"
      ${Else}
        FileClose $4
      ${EndIf}
    ${EndIf}
  ${Next}
  ${If} $1 == "runs"
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "tabmancer is running.$\r$\n$\r$\nQuit it (right-click Tabmancer's head by the clock, then Quit tabmancer) and close your teams' tabs. Then press Retry." /SD IDCANCEL IDRETRY again
    SetErrorLevel 3
    Quit
  ${EndIf}
FunctionEnd
!macroend
!insertmacro WaitTillClosed ""
!insertmacro WaitTillClosed "un."

; $3: what uv or pipx noted of a tabmancer. $4: 1 when it runs from a folder of its source, or that cannot be told.
Function RunsFromSource
  StrCpy $4 ""
  ClearErrors
  FileOpen $5 "$3" r
  ${If} ${Errors}
    StrCpy $4 1
    Return
  ${EndIf}
  ${Do}
    ClearErrors
    FileRead $5 $6
    ${If} ${Errors}
      ${Break}
    ${EndIf}
    ${StrLoc} $7 "$6" "editable" ">"
    ${If} $7 != ""
      StrCpy $4 1
      ${Break}
    ${EndIf}
  ${Loop}
  FileClose $5
FunctionEnd

!macro OldIn INTO FOLDER NOTE
  ${If} ${INTO} == ""
  ${AndIf} "${FOLDER}" != "$INSTDIR\tools\tabmancer"
  ${AndIf} ${FileExists} "${FOLDER}\${NOTE}"
    StrCpy $3 "${FOLDER}\${NOTE}"
    Call RunsFromSource
    ${If} $4 == 1
      StrCpy $Dev "${FOLDER}"
    ${Else}
      StrCpy ${INTO} "${FOLDER}"
    ${EndIf}
  ${EndIf}
!macroend

; The places installs.environments looks in too.
Function LookForOld
  ReadEnvStr $0 UV_TOOL_DIR
  ${If} $0 != ""
    !insertmacro OldIn $Uv "$0\tabmancer" uv-receipt.toml
  ${EndIf}
  !insertmacro OldIn $Uv "$APPDATA\uv\tools\tabmancer" uv-receipt.toml
  !insertmacro OldIn $Uv "$APPDATA\uv\data\tools\tabmancer" uv-receipt.toml
  ReadEnvStr $0 PIPX_HOME
  ${If} $0 != ""
    !insertmacro OldIn $Pipx "$0\venvs\tabmancer" pipx_metadata.json
  ${EndIf}
  !insertmacro OldIn $Pipx "$PROFILE\.local\pipx\venvs\tabmancer" pipx_metadata.json
  !insertmacro OldIn $Pipx "$PROFILE\pipx\venvs\tabmancer" pipx_metadata.json
  !insertmacro OldIn $Pipx "$LOCALAPPDATA\pipx\pipx\venvs\tabmancer" pipx_metadata.json
  !insertmacro OldIn $Pipx "$LOCALAPPDATA\pipx\venvs\tabmancer" pipx_metadata.json
FunctionEnd

Function .onInit
  ${IfNot} ${AtLeastWin10}
  ${OrIfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "tabmancer needs Windows 10 or later, 64-bit." /SD IDOK
    SetErrorLevel 2
    Quit
  ${EndIf}
  !insertmacro FindKey
  ReadEnvStr $From TABMANCER_SETUP_FROM
  ${If} $From == ""
    StrCpy $From "tabmancer[desktop,terminal]>=${VERSION}"
  ${EndIf}
  StrCpy $Said "It is in the Start menu. It says when a newer version is out, and one press updates it."
  ${If} $Key == "${UNINSTALL}"
    Call LookForOld
  ${EndIf}
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} "$0" "/MOVE" $1
  ${IfNot} ${Errors}
    ${If} "$Uv$Pipx" != ""
      StrCpy $Move 1
    ${ElseIf} $Dev != ""
    ${AndIf} ${Silent}
      SetErrorLevel 1
      Quit
    ${EndIf}
  ${EndIf}
FunctionEnd

!include "${__FILEDIR__}\old.nsh"

Section "tabmancer"
  Call WaitTillClosed
  SetOutPath "$INSTDIR"
  SetOverwrite on
  File "/oname=uv.exe" "${UV}"
  File "${ART}\setup.ico"
  File /r "${LICENSES}"
  !insertmacro UvInside

  ${IfNot} ${Silent}
    FindWindow $1 "#32770" "" $HWNDPARENT
    GetDlgItem $1 $1 1004
    System::Call 'user32::GetWindowLong(p r1, i -16)i.r2'
    IntOp $2 $2 | ${PBS_MARQUEE}
    System::Call 'user32::SetWindowLong(p r1, i -16, i r2)i'
    SendMessage $1 ${PBM_SETMARQUEE} 1 30
  ${EndIf}
  DetailPrint "Fetching tabmancer. This can take a few minutes."
  nsExec::ExecToLog '"$INSTDIR\uv.exe" tool install --force --python 3.13 "$From"'
  Pop $0
  ${If} $0 != 0
  ${AndIf} ${FileExists} "$INSTDIR\tools\*.*"
    DetailPrint "An earlier one is in the way: taking it out and trying once more."  ; cut short once, uv does not get over it
    RMDir /r "$INSTDIR\tools"
    RMDir /r "$INSTDIR\bin"
    RMDir /r "$INSTDIR\python"
    nsExec::ExecToLog '"$INSTDIR\uv.exe" tool install --force --python 3.13 "$From"'
    Pop $0
  ${EndIf}
  ${IfNot} ${Silent}
    SendMessage $1 ${PBM_SETMARQUEE} 0 0
    IntOp $2 $2 ^ ${PBS_MARQUEE}
    System::Call 'user32::SetWindowLong(p r1, i -16, i r2)i'
  ${EndIf}
  ${If} $0 != 0
    SetDetailsView show
    DetailPrint "It did not work: the lines above say why."
    MessageBox MB_OK|MB_ICONSTOP "tabmancer could not be fetched. Are you online?$\r$\n$\r$\nThe list behind this says what went wrong. You can start this setup again at any time." /SD IDOK
    SetErrorLevel 4
    Abort
  ${EndIf}

  DetailPrint "Putting it in the Start menu..."
  nsExec::ExecToLog '"${PYTHON}" -m tabmancer.winsetup made'
  Pop $0
  ${If} $0 != 0
    SetDetailsView show
    MessageBox MB_OK|MB_ICONSTOP "tabmancer is there, but it does not start. The list behind this says why." /SD IDOK
    SetErrorLevel 5
    Abort
  ${EndIf}

  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "$Key" "DisplayName" "tabmancer"
  WriteRegStr HKCU "$Key" "DisplayIcon" "$INSTDIR\setup.ico"
  WriteRegStr HKCU "$Key" "Publisher" "tabmancer (open source)"
  WriteRegStr HKCU "$Key" "URLInfoAbout" "https://github.com/SinanTufekci/tabmancer"
  WriteRegStr HKCU "$Key" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "$Key" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "$Key" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "$Key" "NoModify" 1
  WriteRegDWORD HKCU "$Key" "NoRepair" 1
  WriteRegDWORD HKCU "$Key" "EstimatedSize" 350000

  ${If} $Move == 1
    DetailPrint "Taking the place of the old one..."
    again:
    nsExec::ExecToLog '"${PYTHON}" -m tabmancer.winsetup moved "$Uv" "$Pipx"'
    Pop $0
    ${If} $0 == 3
      MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "The new tabmancer is here, but the old one is running again.$\r$\n$\r$\nQuit it (right-click Tabmancer's head by the clock, then Quit tabmancer) and close your teams' tabs. Then press Retry." /SD IDCANCEL IDRETRY again
    ${EndIf}
    ${If} $0 == 0
    ${OrIf} $0 == 10
      StrCpy $Said "It took the place of the old one. Your settings, your teams and your sessions are as they were, and your shortcuts open this one.$\r$\n$\r$\nIn a new terminal, the command tabmancer is this one too."
      ${If} $0 == 10
        StrCpy $Said "$Said$\r$\n$\r$\nCodex asks once more about tabmancer's two hooks: type /hooks in it and say yes."
      ${EndIf}
    ${Else}
      SetDetailsView show
      StrCpy $Said "It is in the Start menu. The old one is still there as well: start this setup again to try once more."
      MessageBox MB_OK|MB_ICONEXCLAMATION "The new tabmancer is here, but the old one could not be taken away, so you have both. Both work.$\r$\n$\r$\nThe list behind this says why. Start this setup again to try once more." /SD IDOK
      SetErrorLevel 6
    ${EndIf}
  ${EndIf}
SectionEnd

; Windows' own look for a tick box has no say in the colour of its words: black on this ground.
Function LightTick
  System::Call 'uxtheme::SetWindowTheme(p $mui.FinishPage.Run, w " ", w " ")'
  SetCtlColors $mui.FinishPage.Run ${MUI_TEXTCOLOR} ${MUI_BGCOLOR}
FunctionEnd

; By way of the desktop, which has the new PATH already; this setup and what it starts have the old one.
Function OpenIt
  Exec '"$WINDIR\explorer.exe" "$SMPROGRAMS\tabmancer.lnk"'
FunctionEnd

Function un.onInit
  !insertmacro FindKey
FunctionEnd

Section "Uninstall"
  Call un.WaitTillClosed
  DetailPrint "Taking it off your PATH and out of the Start menu..."
  nsExec::ExecToLog '"${PYTHON}" -m tabmancer.winsetup leaving'
  Pop $0
  ; By name: were anything of yours in this folder, it would stay.
  RMDir /r "$INSTDIR\tools"
  RMDir /r "$INSTDIR\bin"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\cache"
  RMDir /r "$INSTDIR\licenses"
  Delete "$INSTDIR\uv.exe"
  Delete "$INSTDIR\setup.ico"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "$Key"
  DetailPrint "Gone. Your sessions, your teams and tabmancer's settings ($APPDATA\tabmancer) are still there."
  SetDetailsView show
SectionEnd
