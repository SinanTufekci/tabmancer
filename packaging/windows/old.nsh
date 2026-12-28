; The page that asks what to do about a tabmancer that is here already ($Uv, $Pipx, $Dev). Nothing is ticked and Install
; stays grey till you tick one, so that no key pressed in passing takes anything away. Cancel leaves all as it is.

Function AskOld
  ${If} "$Uv$Pipx$Dev" == ""
    Abort
  ${EndIf}
  !insertmacro MUI_HEADER_TEXT "tabmancer is on this computer already" "It was installed from a terminal. What should become of it?"
  nsDialogs::Create 1018
  Pop $0
  StrCpy $ToMove ""
  StrCpy $1 0  ; how far down
  ${If} "$Uv$Pipx" != ""
    ${NSD_CreateRadioButton} 0 0 100% 12u "Take its place: the old one is taken away"
    Pop $ToMove
    ${NSD_OnClick} $ToMove TickedOld
    CreateFont $2 "$(^Font)" "$(^FontSize)" 700
    SendMessage $ToMove ${WM_SETFONT} $2 1
    ${NSD_CreateLabel} 12u 14u -12u 34u "Your settings, your teams and your sessions stay as they are. Shortcuts and hooks that open the old one will open this one. The old one goes last, once this one is here and starts; if anything fails, it stays."
    Pop $0
    ${NSD_CreateRadioButton} 0 56u 100% 12u "Keep it, and put a second one beside it"
    Pop $ToStay
    ${NSD_CreateLabel} 12u 70u -12u 26u "Both share your settings, teams and sessions. The command tabmancer goes on starting the old one."
    Pop $0
    StrCpy $1 104
  ${Else}
    ${NSD_CreateRadioButton} 0 0 100% 12u "Keep it, and put a second one beside it"
    Pop $ToStay
    ${NSD_CreateLabel} 12u 14u -12u 26u "Both share your settings, teams and sessions. The command tabmancer goes on starting the old one."
    Pop $0
    StrCpy $1 48
  ${EndIf}
  ${NSD_OnClick} $ToStay TickedOld
  CreateFont $2 "$(^Font)" "$(^FontSize)" 700
  SendMessage $ToStay ${WM_SETFONT} $2 1
  ${If} $Dev != ""
    ${NSD_CreateLabel} 0 $1u 100% 26u "The one in $Dev runs from a folder of its source: this setup never takes that one away."
    Pop $0
  ${EndIf}
  GetDlgItem $0 $HWNDPARENT 1
  SendMessage $0 ${WM_SETTEXT} 0 "STR:$(^InstallBtn)"
  ${If} $Move == 1  ; /MOVE, or back on this page
    ${NSD_Check} $ToMove
  ${Else}
    EnableWindow $0 0
  ${EndIf}
  nsDialogs::Show
FunctionEnd

Function TickedOld
  Pop $0
  GetDlgItem $0 $HWNDPARENT 1
  EnableWindow $0 1
FunctionEnd

Function AskedOld
  StrCpy $Move ""
  ${If} $ToMove != ""
    ${NSD_GetState} $ToMove $0
    ${If} $0 == ${BST_CHECKED}
      StrCpy $Move 1
    ${EndIf}
  ${EndIf}
FunctionEnd
