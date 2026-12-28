; Der Installer der App. bauen.py ruft ihn auf und gibt NAME, VERSION, VIER (Version mit vier Stellen), QUELLE, BILD und ZIEL mit.
; Unsichtbar mit /S, so spielt die App auch Updates ein. /NEUSTART öffnet sie danach wieder.
Unicode true
ManifestDPIAware true
RequestExecutionLevel user  ; nur für diesen Benutzer, darum ohne Administrator
SetCompressor /SOLID lzma

!define REG "Software\Microsoft\Windows\CurrentVersion\Uninstall\${NAME}"
!define WEBVIEW "Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "Sections.nsh"

Name "${NAME}"
OutFile "${ZIEL}"
InstallDir "$LOCALAPPDATA\Programs\${NAME}"
InstallDirRegKey HKCU "${REG}" "InstallLocation"
BrandingText "${NAME} ${VERSION}"
VIProductVersion "${VIER}"
VIAddVersionKey "ProductName" "${NAME}"
VIAddVersionKey "FileDescription" "${NAME} Installer"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "GPL-3.0"

!define MUI_ICON "symbol.ico"
!define MUI_UNICON "symbol.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${BILD}"
!define MUI_WELCOMEPAGE_TEXT "$(WILLKOMMEN)"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${NAME}.exe"
!define MUI_FINISHPAGE_SHOWREADME ""
!define MUI_FINISHPAGE_SHOWREADME_TEXT "$(DESKTOPSYMBOL)"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION desktopsymbol
!insertmacro MUI_PAGE_WELCOME
!define MUI_PAGE_HEADER_TEXT "$(DATENSCHUTZ)"
!define MUI_PAGE_HEADER_SUBTEXT "$(DATENSCHUTZ_KURZ)"
!define MUI_LICENSEPAGE_TEXT_TOP " "
!define MUI_LICENSEPAGE_TEXT_BOTTOM "$(DATENSCHUTZ_UNTEN)"
!define MUI_LICENSEPAGE_BUTTON "$(WEITER)"
!insertmacro MUI_PAGE_LICENSE "$(DATENSCHUTZ_TEXT)"
!define MUI_PAGE_HEADER_TEXT "$(AUSWAHL)"
!define MUI_PAGE_HEADER_SUBTEXT "$(AUSWAHL_KURZ)"
!define MUI_COMPONENTSPAGE_TEXT_TOP "$(AUSWAHL_TEXT)"
!define MUI_COMPONENTSPAGE_TEXT_COMPLIST " "
!define MUI_COMPONENTSPAGE_NODESC
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"  ; auch für alle, deren Windows weder deutsch noch englisch ist
!insertmacro MUI_LANGUAGE "German"

LicenseLangString DATENSCHUTZ_TEXT ${LANG_GERMAN} "${DATENSCHUTZ_DE}"  ; bauen.py macht beide aus PRIVACY.de.md und PRIVACY.md
LicenseLangString DATENSCHUTZ_TEXT ${LANG_ENGLISH} "${DATENSCHUTZ_EN}"
LangString DATENSCHUTZ ${LANG_GERMAN} "Datenschutz"
LangString DATENSCHUTZ ${LANG_ENGLISH} "Privacy"
LangString DATENSCHUTZ_KURZ ${LANG_GERMAN} "Was die App ins Internet schickt und was nicht."
LangString DATENSCHUTZ_KURZ ${LANG_ENGLISH} "What the app sends to the internet and what it doesn't."
LangString DATENSCHUTZ_UNTEN ${LANG_GERMAN} "Auf der nächsten Seite kannst du das Mitzählen abschalten."
LangString DATENSCHUTZ_UNTEN ${LANG_ENGLISH} "You can turn off being counted on the next page."
LangString WEITER ${LANG_GERMAN} "&Weiter >"
LangString WEITER ${LANG_ENGLISH} "&Next >"
LangString AUSWAHL ${LANG_GERMAN} "Deine Wahl"
LangString AUSWAHL ${LANG_ENGLISH} "Your choice"
LangString AUSWAHL_KURZ ${LANG_GERMAN} "Das kannst du später in den Einstellungen der App ändern."
LangString AUSWAHL_KURZ ${LANG_ENGLISH} "You can change this later in the app's settings."
LangString AUSWAHL_TEXT ${LANG_GERMAN} "Mit Haken meldet sich die App einmal in der Minute beim Server, damit sie zeigen kann, wie viele Nutzer online sind. Ohne Haken lässt sie das. Läufe teilt sie erst, wenn du es in der App einschaltest."
LangString AUSWAHL_TEXT ${LANG_ENGLISH} "If ticked, the app checks in with its server once a minute so it can show how many users are online. If not, it doesn't. It only shares runs once you turn that on in the app."
LangString ZÄHLEN ${LANG_GERMAN} "Als Nutzer mitzählen"
LangString ZÄHLEN ${LANG_ENGLISH} "Count me as a user"
LangString WILLKOMMEN ${LANG_GERMAN} "Zeigt dir in The First Descendant, welche Karte am besten zu dir passt.$\r$\n$\r$\nWichtig: Der Support von Nexon hat die App noch nicht freigegeben. Im schlimmsten Fall wird dein Konto gebannt. Bis zu einer Freigabe nutzt du sie auf eigenes Risiko, am besten nur ab und zu und nicht dauerhaft.$\r$\n$\r$\nKlick auf Weiter. Updates kommen danach von selbst."
LangString WILLKOMMEN ${LANG_ENGLISH} "Shows you which card fits you best in The First Descendant.$\r$\n$\r$\nImportant: Nexon support has not approved the app yet. In the worst case, your account gets banned. Until it is approved, you use it at your own risk, and it is best to use it only now and then, not all the time.$\r$\n$\r$\nClick Next. After the installation, updates arrive by themselves."
LangString DESKTOPSYMBOL ${LANG_GERMAN} "Symbol auf dem Desktop anlegen"
LangString DESKTOPSYMBOL ${LANG_ENGLISH} "Create a desktop icon"
LangString LÄUFT ${LANG_GERMAN} "${NAME} ist noch offen. Schließ die App und klick dann auf OK."
LangString LÄUFT ${LANG_ENGLISH} "${NAME} is still open. Close the app, then click OK."
LangString GESCHEITERT ${LANG_GERMAN} "Das hat nicht geklappt, vielleicht hält ein anderes Programm die Dateien fest. Starte den PC neu und versuch es noch einmal."
LangString GESCHEITERT ${LANG_ENGLISH} "That didn't work. Another program may be using the files. Restart your PC and try again."
LangString DATEN ${LANG_GERMAN} "Ich übernehme deine Läufe, Aufnahmen und Einstellungen aus der bisherigen App ..."
LangString DATEN ${LANG_ENGLISH} "Copying your runs, recordings and settings from the previous app ..."
LangString OHNEWEBVIEW ${LANG_GERMAN} "Der App fehlt noch Microsoft Edge WebView2, es zeigt ihr Fenster an. Jetzt bei Microsoft herunterladen?"
LangString OHNEWEBVIEW ${LANG_ENGLISH} "The app also needs Microsoft Edge WebView2 to show its window. Download it from Microsoft now?"
LangString DATENWEG ${LANG_GERMAN} "Auch deine Läufe, Videos, Einstellungen und Stimmen löschen? Das lässt sich nicht rückgängig machen."
LangString DATENWEG ${LANG_ENGLISH} "Also delete your runs, videos, settings and voices? This can't be undone."

!macro GEMEINSAM un
; $0 ist 1, solange die App offen ist. Sie hält eine Sperre mit ihrem Namen
Function ${un}offen
  System::Call 'kernel32::OpenMutexW(i 0x100000, i 0, w "${NAME}") p .r0'
  ${If} $0 P<> 0
    System::Call 'kernel32::CloseHandle(p r0)'
    StrCpy $0 1
  ${EndIf}
FunctionEnd

; Wartet, bis die App zu ist, unsichtbar höchstens eine Minute. Danach ist $0 0, oder 1, wenn sie offen blieb
Function ${un}warten
  StrCpy $1 0
  ${Do}
    Call ${un}offen
    ${If} $0 = 0
    ${OrIf} $1 = 240
      ${ExitDo}
    ${EndIf}
    ${If} ${Silent}
      IntOp $1 $1 + 1
      Sleep 250
    ${ElseIf} ${Cmd} `MessageBox MB_OKCANCEL|MB_ICONINFORMATION "$(LÄUFT)" IDCANCEL`
      ${ExitDo}
    ${EndIf}
  ${Loop}
FunctionEnd
!macroend
!insertmacro GEMEINSAM ""
!insertmacro GEMEINSAM "un."

Function .onInit
  System::Call 'kernel32::CreateMutexW(p 0, i 0, w "${NAME} Installer") p .r0 ?e'
  Pop $0
  ${If} $0 = 183  ; ein anderer Installer ist schon dabei
    Quit
  ${EndIf}
  ${IfNot} ${Silent}
    ReadRegStr $0 HKLM "SOFTWARE\WOW6432Node\${WEBVIEW}" "pv"
    ReadRegStr $1 HKCU "Software\${WEBVIEW}" "pv"
    ${If} "$0$1" == ""
    ${AndIf} ${Cmd} `MessageBox MB_YESNO|MB_ICONINFORMATION "$(OHNEWEBVIEW)" IDYES`
      ExecShell "open" "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
    ${EndIf}
  ${EndIf}
FunctionEnd

Function desktopsymbol
  CreateShortcut "$DESKTOP\${NAME}.lnk" "$INSTDIR\${NAME}.exe"
FunctionEnd

; Die alte Version bleibt ganz, bis die neue fertig daneben liegt. $0 ist 1, wenn der Tausch geklappt hat
Function tauschen
  StrCpy $1 0
  ${Do}
    ClearErrors
    CreateDirectory "$INSTDIR\alt"
    ${If} ${FileExists} "$INSTDIR\_internal\*"
      Rename "$INSTDIR\_internal" "$INSTDIR\alt\_internal"  ; scheitert im Ganzen, solange darin noch etwas offen ist
      IfErrors zurück  ; nach jedem Schritt, denn die Abfrage löscht den Fehler
    ${EndIf}
    ${If} ${FileExists} "$INSTDIR\${NAME}.exe"  ; einzeln, vielleicht hat ein Virenscanner sie entfernt
      Rename "$INSTDIR\${NAME}.exe" "$INSTDIR\alt\${NAME}.exe"
      IfErrors zurück
    ${EndIf}
    Rename "$INSTDIR\neu\_internal" "$INSTDIR\_internal"
    IfErrors zurück
    Rename "$INSTDIR\neu\${NAME}.exe" "$INSTDIR\${NAME}.exe"
    IfErrors zurück
    StrCpy $0 1
    Return

    zurück:  ; auf Anfang. Was gar nicht umgezogen war, bleibt dabei stehen, denn sein Ziel gibt es schon
    Rename "$INSTDIR\_internal" "$INSTDIR\neu\_internal"
    Rename "$INSTDIR\alt\_internal" "$INSTDIR\_internal"
    Rename "$INSTDIR\alt\${NAME}.exe" "$INSTDIR\${NAME}.exe"
    IntOp $1 $1 + 1
    Sleep 500  ; ein Virenscanner liest die neuen Dateien vielleicht gerade noch
  ${LoopUntil} $1 = 20
  StrCpy $0 0
FunctionEnd

Function neustart
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/NEUSTART" $1
  ${IfNot} ${Errors}
    Exec '"$INSTDIR\${NAME}.exe"'
  ${EndIf}
FunctionEnd

Function aufgeben
  RMDir /r "$INSTDIR\neu"
  ${If} ${FileExists} "$INSTDIR\${NAME}.exe"
  ${AndIf} ${FileExists} "$INSTDIR\_internal\*"  ; sonst liegt in "alt" noch ein Teil der alten Version
    RMDir /r "$INSTDIR\alt"
  ${EndIf}
  RMDir "$INSTDIR"  ; nur, wenn er leer ist
  Call offen
  ${If} $0 = 0
    MessageBox MB_OK|MB_ICONEXCLAMATION "$(GESCHEITERT)" /SD IDOK
    Call neustart  ; dann eben noch einmal die alte Version
  ${EndIf}
  SetErrorLevel 2
  Quit
FunctionEnd

!macro ÜBERNEHMEN was
  ${If} ${FileExists} "$EXEDIR\${was}"
    CopyFiles /SILENT "$EXEDIR\${was}" "$LOCALAPPDATA\${NAME}"
  ${EndIf}
!macroend

Section "$(ZÄHLEN)" MITZÄHLEN  ; nur zum Abwählen, siehe unten
SectionEnd

Section "-"
  Call warten
  ${If} $0 = 1
    Call aufgeben
  ${EndIf}
  RMDir /r "$INSTDIR\neu"
  RMDir /r "$INSTDIR\alt"
  ClearErrors
  SetOutPath "$INSTDIR\neu"
  File /r "${QUELLE}\*"
  ${If} ${Errors}
    SetOutPath "$TEMP"
    Call aufgeben
  ${EndIf}
  SetOutPath "$INSTDIR"  ; sonst hielte er den Ordner "neu" selbst fest
  Call warten  ; vielleicht ist die App inzwischen wieder offen
  ${If} $0 = 0
    Call tauschen
    ${If} $0 = 0
      Call aufgeben
    ${EndIf}
  ${Else}
    Call aufgeben
  ${EndIf}
  RMDir /r "$INSTDIR\neu"
  RMDir /r "$INSTDIR\alt"

  ; Liegt der Installer im Ordner der früheren App, die noch Python brauchte, gehen deren Daten mit. Das Original bleibt
  ${If} ${FileExists} "$EXEDIR\einstellungen.json"
  ${AndIfNot} ${FileExists} "$LOCALAPPDATA\${NAME}\einstellungen.json"
    DetailPrint "$(DATEN)"
    CreateDirectory "$LOCALAPPDATA\${NAME}"
    !insertmacro ÜBERNEHMEN "läufe.jsonl"
    !insertmacro ÜBERNEHMEN "laeufe.jsonl"  ; so hieß sie bis Version 2.0, die App benennt sie um
    !insertmacro ÜBERNEHMEN "schaden.jsonl"
    !insertmacro ÜBERNEHMEN "sicherungen"
    !insertmacro ÜBERNEHMEN "wissen"
    !insertmacro ÜBERNEHMEN "bilder"
    !insertmacro ÜBERNEHMEN "stimmen"
    !insertmacro ÜBERNEHMEN "aufnahmen"
    !insertmacro ÜBERNEHMEN "einstellungen.json"  ; zuletzt: Bricht es vorher ab, fängt der nächste Versuch von vorn an
  ${EndIf}

  ${IfNot} ${SectionIsSelected} ${MITZÄHLEN}  ; die App liest das beim nächsten Start und löscht die Datei
    CreateDirectory "$LOCALAPPDATA\${NAME}"
    FileOpen $0 "$LOCALAPPDATA\${NAME}\nicht_zaehlen.txt" w
    FileClose $0
  ${EndIf}

  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\${NAME}.lnk" "$INSTDIR\${NAME}.exe"
  WriteRegStr HKCU "${REG}" "DisplayName" "${NAME}"
  WriteRegStr HKCU "${REG}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${REG}" "DisplayIcon" "$INSTDIR\${NAME}.exe"
  WriteRegStr HKCU "${REG}" "Publisher" "${NAME}"
  WriteRegStr HKCU "${REG}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${REG}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${REG}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${REG}" "NoModify" 1
  WriteRegDWORD HKCU "${REG}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKCU "${REG}" "EstimatedSize" $0
SectionEnd

Function .onInstSuccess
  Call neustart
FunctionEnd

Section "Uninstall"
  Call un.warten
  ${If} $0 = 1
    SetErrorLevel 2
    Quit
  ${EndIf}
  RMDir /r "$LOCALAPPDATA\${NAME}\update"
  ${If} ${FileExists} "$LOCALAPPDATA\${NAME}\*"
  ${AndIf} ${Cmd} `MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "$(DATENWEG)" /SD IDNO IDYES`
    RMDir /r "$LOCALAPPDATA\${NAME}"
  ${EndIf}
  ; Nur, was der Installer angelegt hat: Im Ordner könnte noch etwas anderes liegen
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\neu"
  RMDir /r "$INSTDIR\alt"
  Delete "$INSTDIR\${NAME}.exe"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\${NAME}.lnk"
  Delete "$DESKTOP\${NAME}.lnk"
  DeleteRegKey HKCU "${REG}"
SectionEnd
