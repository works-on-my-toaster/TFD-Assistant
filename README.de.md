<div align="center">

<img src="vorschau/symbol.png" width="96" alt="">

# TFD Assistant

Sagt dir in The First Descendant, welche Karte am besten passt.

[<img src="vorschau/download.svg" alt="Download">](https://github.com/works-on-my-toaster/TFD-Assistant/releases/latest)

Windows 10, 11, Linux (Test) | [English](README.md)

</div>

> [!WARNING]
> **Noch nicht von Nexon freigegeben.** Der Support von Nexon hat die App bisher weder freigegeben noch bestätigt. Niemand kann
> garantieren, dass sie gegen keine Regel verstößt. Im schlimmsten Fall wird dein Konto gebannt. Bis zu einer Freigabe nutzt du
> sie auf eigenes Risiko, am besten nur ab und zu und nicht dauerhaft. Mehr dazu steht unter [Risiko](#risiko).

Kostenlose App für The First Descendant auf Windows 10 und 11. Sie liest in Trials die angebotenen Karten (Variable Codes) mit
der Texterkennung von Windows und zeigt, welche am besten passt. Sie läuft auf deinem PC, ohne Konto und ohne laufende Kosten.
Das ist ein Projekt von Spielern und gehört nicht zu Nexon.

- **Kartentipps im Spiel:** als Rahmen und Schild über den Karten oder per Stimme, auf Deutsch und Englisch.
- **Lernt mit:** Deine guten und schlechten Läufe verändern, wie die App Karten bewertet.
- **Arsenal und Top-Builds:** alle Waffen mit Nexons Werten und über 100 Builds von Spielern, jeweils mit Quelle.
- **Builds im Spiel:** „Im Spiel zeigen“ schreibt die Modulnamen auf die leeren Plätze, und Ancestors-Module bekommen ein Urteil: gut, mittel oder schlecht für deinen Build.
- **Fragen stellen:** Ein Chat beantwortet Fragen zu Builds, Waffen, Karten, Descendants und zum Spiel, auf Deutsch und Englisch, mit Quellen.
- **Schaden messen:** liest den Gesamtschaden aus deiner Aufnahme und zeigt den Verlauf (braucht ffmpeg, unter Windows auch eine AMD-Grafikkarte).
- **Läufe teilen, wenn du willst:** hilft bei Statistiken und besseren Tipps. Ausgeschaltet, bis du es selbst einschaltest.
- **Nutzer online:** zeigt, wie viele die App gerade offen haben.
- **Updates von selbst:** Neue Versionen kommen nebenher und installieren sich, wenn du die App schließt.

![Seite „Live“: Die App rät zur mittleren von drei Karten](vorschau/live.png)

| Top-Builds | Schaden |
|---|---|
| ![Seite „Top-Builds“: ein Build mit Waffen, Modulen und Quelle](vorschau/top-builds.png) | ![Seite „Schaden“: Gesamtschaden, Karten im Lauf und Verlauf](vorschau/schaden.png) |

Die Bilder zeigen Beispieldaten. Figuren, Waffen und Symbole gehören Nexon.

## Installieren

1. Lade unter [Releases](https://github.com/works-on-my-toaster/TFD-Assistant/releases/latest) die neueste `TFD-Assistant-….exe` herunter und öffne sie.
2. Die App ist nicht mit einem gekauften Zertifikat unterschrieben. Darum kann Windows melden: „Der Computer wurde durch Windows
   geschützt“. Weiter geht es mit „Weitere Informationen“ und „Trotzdem ausführen“. Lade die Datei nur von hier.
3. Beim ersten Start braucht die App Internet, um Nexons Spieldaten zu laden.

Du brauchst dafür kein Python und keine Administratorrechte. Zum Entfernen öffnest du in Windows „Einstellungen“, „Apps“ und dort
TFD Assistant. Deine Läufe, Videos und Einstellungen bleiben, wenn du nicht ausdrücklich etwas anderes wählst.

### Linux (Test)

> Die Linux-Version ist neu und bisher nur mit einem nachgestellten Spielfenster getestet, nicht mit dem echten Spiel unter Proton.
> Das [Risiko](#risiko) gilt hier genauso.

1. Lade von der [Download-Seite](https://github.com/works-on-my-toaster/TFD-Assistant/releases/latest) die Datei, die auf `-linux.tar.gz` endet, und entpack sie.
2. Öffne ein Terminal im Ordner `TFD-Assistant` und starte `./tfd-assistant.sh`. Danach steht die App auch im Startmenü.

Der erste Start lädt rund 400 MB (Python und Pakete von GitHub und PyPI) und braucht etwa 1,5 GB Platz. Am System ändert er nichts und
braucht kein `sudo`. Fehlt eine Bibliothek, nennt das Skript den Befehl dafür. Es läuft auf 64-Bit-PCs mit X11 oder Wayland mit XWayland.

- **Anders als unter Windows:** Es gibt keine Updates von selbst, kein „Läufe teilen“ und kein „Nutzer online“. Für eine neue Version
  lädst du das Paket neu, deine Daten bleiben.
- **Steam Deck:** Im Spielmodus erscheint das Overlay wahrscheinlich nicht. Nimm den Desktop-Modus.
- **Schwarze Kästen um die Effekt-Timer:** Unter reinem X11 muss der Compositor an sein.
- **Deine Daten** liegen in `~/.local/share/tfd-assistant`. Zum Entfernen löschst du diesen Ordner, den entpackten Ordner und
  `~/.local/share/applications/tfd-assistant.desktop`.

### Updates

Die App sieht beim Start und danach alle vier Stunden nach, ob es eine neue Version gibt. Sie lädt sie nebenher, während des Spiels
langsam, damit deine Leitung frei bleibt, und installiert sie, wenn du die App schließt. Unter „Einstellungen“ siehst du den Stand
und kannst auch sofort neu starten. Jede Version ist unterschrieben, eine veränderte installiert die App nicht. Über dich schickt
sie dabei nichts mit.

Der Server der App sieht wie bei jeder Internetverbindung deine IP-Adresse. Er nutzt sie nur kurz, um Missbrauch zu begrenzen,
und schreibt sie nicht auf.

## Benutzen

1. Spiel im randlosen Fenstermodus starten.
2. `TFD Assistant` im Startmenü öffnen.
3. Auf der Seite „Build“ Descendant, Hauptwaffe und Spielweise wählen, dann ins Spiel wechseln. Unter „Was dir wichtig
   ist“ kannst du markieren, was dir wichtig oder egal ist (etwa Skill 3, Krit, Magazin). Das merkt sich die App je Descendant und Spielweise.
4. Zeigt das Spiel am Ende „Mission Complete“, merkt die App, dass der Lauf vorbei ist, und fragt, wie er war. Im Spiel gleitet
   dafür oben rechts ein Kärtchen herein: Daumen hoch mit F9, Daumen runter mit F10. Später geht es auch in der App. Der nächste Lauf zählt in jedem Fall getrennt.
   Hat die App das Ende nicht gesehen, trennt sie in Trials, sobald die Runde wieder kleiner wird, sonst nach 20 Minuten ohne Karte.
   Du kannst einen Lauf auch selbst mit „Lauf war gut“ oder „Lauf war schlecht“ beenden.
   Verklickt? „Rückgängig“ holt den Lauf zurück, bis du die nächste Karte wählst. Eine falsch gemerkte Karte entfernst du mit
   zwei Klicks unter „Dieser Lauf“.

Solange im Spiel keine Kartenauswahl offen ist, zeigt „Live“ deine Erfolgsquote, deinen besten Schaden, die Karten aus deinen
guten Läufen, dein Loadout und eine Build-Idee für deinen Descendant. Auf der Seite „Hilfe“ steht in der App selbst, wie du
anfängst, was die Farben bedeuten und was du tun kannst, wenn kein Tipp kommt.

`Strg+K` oder „Suchen“ oben links durchsucht alles: Seiten, Descendants, Waffen, Module, Builds, Hilfe und Einstellungen. Die
Eingabetaste öffnet den ersten Treffer, mit den Pfeiltasten gehst du durch die Liste.

Ob du Trials oder Onslaught spielst, erkennt die App an der Kartenauswahl. Umstellen kannst du es
auch oben auf „Live“. In Onslaught lässt sich jede Karte zweimal austauschen: Die App zeigt, welche du behältst, und an den anderen,
wie oft es noch geht und welche du austauschst. Wie lange sie das rät, stellst du unter „Neu würfeln“ ein. 48 Karten kennt sie mit Namen
(geschätzte Punkte), die übrigen bewertet sie nach ihrem Text. Jeder Modus hat seinen eigenen Lauf.

Sicher geprüft ist die Erkennung nur mit englischem Spiel. „Sprache“ ändert nur die App. F7 bis F10 gelten nur, wenn das
Spiel oder die App vorn ist.

| Taste | Wirkung |
|---|---|
| **F7** | Aufnahme starten und beenden |
| **F8** | Jetzt bewerten |
| **F9** | Spielweise wechseln (Waffe/Skill), nach einem Lauf: er war gut |
| **F10** | Andere Karte genommen: drücken, bis die richtige angezeigt wird. Nach einem Lauf: er war schlecht |

Tipps kommen als Overlay oder per Stimme. Eine Stimme lädt die App, sobald du sie zum ersten Mal auswählst (Thorsten und LJSpeech
je 114 MB, die übrigen englischen zusammen 354 MB), danach geht sie ohne Internet. Sprache (Deutsch/Englisch), Stimme (Englisch
neun, Deutsch eine), Tempo und Lautstärke stellst du auf der Seite „Einstellungen“ ein. Nach jeder Änderung an der Stimme und mit „Stimme testen“ hörst du eine Probe.
Dort wählst du auch eines von fünf Designs: Visier (der Standard), Premiere, Kartentisch, Messgerät (hell) oder Anzeigetafel. Jedes hat eigene Karten, eine eigene Navigation und eigene Schriften. „Overlay testen“ zeigt ein Beispiel, auch ohne Spiel.
„Größe“ macht alles in der App kleiner oder größer. Das Fenster geht dort wieder auf, wo es zuletzt war.

Die Bilder kommen von Nexon. Nach dem ersten Start lädt die App sie nebenher auf den PC (etwa 1.300 Stück, rund 40 MB Download,
verkleinert auf etwa 12 MB), danach sind sie sofort da. Fehlt eines, steht dort der Anfangsbuchstabe.

### Läufe

Die Seite „Läufe“ zeigt deine letzten 100 Läufe und wie viele davon gut waren, insgesamt und je Descendant. Ein Klick auf einen
Descendant zeigt nur seine Läufe. „Was die App gelernt hat“ nennt die Karten, die wegen deiner Läufe mehr oder weniger Punkte
bekommen. Mit den Daumen neben jedem Lauf änderst du dein Urteil auch später noch. Läufe ohne Urteil stehen ganz oben.
Klick einen Lauf an, um seine Karten zu sehen oder ihn zu löschen.

### Läufe teilen

Unter „Einstellungen“ kannst du „Läufe teilen“ einschalten. Dann schickt die App deine Läufe und Schadenswerte verschlüsselt an ihren
Server. Er speichert sie und wertet sie automatisch aus, damit daraus später Statistiken und bessere Tipps werden. Das ist freiwillig
und aus, bis du es einschaltest. Ausschalten kannst du es dort jederzeit.

- **Mit dabei:** Datum, Descendant, Waffenart, Spielweise, Spielmodus, Karten, Loadout, Ergebnis, Dauer und Schaden, dazu die
  Version der App und eine zufällige Nummer. Mit ihr findet der Server deine Läufe wieder, wenn du sie löschen willst.
- **Nicht dabei:** dein Name, dein Konto, Uhrzeiten, Bilder und Videos.
- **Löschen:** Solange das Teilen an ist, gilt es auch auf dem Server, wenn du einen Lauf in der App löschst oder änderst. „Geteilte Läufe löschen“ entfernt dort
  alles auf einmal und schaltet das Teilen aus. Auf deinem PC bleiben die Läufe. Willst du die App entfernen, lösch deine geteilten
  Läufe vorher, denn danach kennt niemand mehr die Nummer dazu.

### Nutzer online

Bei der Installation oder unter „Einstellungen“ bei „Als Nutzer mitzählen“ schaltest du das ab. Dann meldet sich die App nicht und du siehst die Zahl nicht.

Links unten und unter „Einstellungen“ steht, wie viele die App gerade offen haben. Dafür meldet sich jede App einmal in der Minute
verschlüsselt beim Server, mit einer Zufallszahl. War die App länger als drei Minuten zu, bekommt sie eine neue. Der Server schreibt
sie nicht auf, vergisst sie nach wenigen Minuten und verrät nur die Gesamtzahl.

### Descendants

Jeder Descendant hat eine eigene Seite mit Rang, Werten auf Stufe 40, Fertigkeiten, Builds, eigenen Modulen, Videos und deinen
Läufen mit ihm. Du öffnest sie über die Suche, die Rangliste auf „Top-Builds“ oder „Details“ auf der Seite „Build“.

### Deine Daten

- Alles, was dir gehört, liegt in `%LOCALAPPDATA%\TFD Assistant` (so in die Adresszeile des Explorers eingeben). Updates ändern daran nichts.
- Einmal am Tag legt die App eine Sicherung deiner Einstellungen, Läufe und Schadenswerte in `sicherungen/` ab. Die letzten 14
  bleiben. Videos sind nicht dabei.
- Unter „Einstellungen“ holst du eine Sicherung zurück. Den Stand davor sichert die App vorher.
- „Läufe zurücksetzen“ löscht alle Läufe. Auch davor legt die App eine Sicherung an.
- Geht etwas nicht, kopiert „Problembericht“ Version, Einstellungen und die letzten Fehler in die Zwischenablage. Dein
  Windows-Name steht nicht darin. Alle Fehler stehen in `protokoll.txt`.

### Arsenal

Die Seite „Arsenal“ zeigt alle Waffen mit Nexons Werten auf Stufe 100, ohne Module. Du kannst suchen, filtern, sortieren
und bis zu drei Waffen vergleichen. Ein Klick auf eine Waffe zeigt Werte, Fähigkeit, Builds, Einstufungen, Änderungen und
Videos. Die Werte lädt die App höchstens einmal täglich neu. `Esc` oder `Alt+Links` geht zurück, `/` oder `Strg+F` springt in die Suche der Seite.

### Loadout

Auf der Seite „Build“ stellst du unter „Loadout“ je Descendant Module und drei Waffen samt Modulen zusammen. „Als Loadout
übernehmen“ bei einem Top-Build füllt es für dich und ersetzt das bisherige. Die App speichert es in deinen Einstellungen, ändert aber nichts im Spiel.

„Im Spiel zeigen“ hilft beim Einsetzen: Öffne im Spiel die Module des Descendants, dann stehen auf den leeren Plätzen die Namen aus
deinem Loadout. Ist ein Modul drin, verschwindet sein Name. Die App zeigt nur an, einsetzen musst du selbst. Hat ein Platz
durch Kristallisieren schon einen Sockel, kommt dort ein Modul hin, das dazu passt. Das geht auch für Waffen: mit dem Knopf bei jedem
Waffen-Build im Arsenal, oder du gibst den Waffen in deinem Loadout Module. Derselbe Knopf schaltet es wieder aus. Ausprobiert ist das
bisher nur mit dem englischen Spiel, die Seite einer Waffe sogar nur an einem Bild. Unter den Modulen steht außerdem, welche Zufallswerte auf
dem Ancestors-Modul für den Build gut, mittel oder schlecht sind, mit Quelle. Gehst du im Spiel mit der Maus auf so ein Modul, steht die
Bewertung daneben. In den Einstellungen kannst du das ausschalten.

Unter „Gespeichert“ legst du beliebig viele Builds mit eigenem Namen an. Jeder merkt sich Descendant, Spielweise, Waffenart und
Loadout. „Laden“ stellt alles wieder so ein, mit demselben Namen überschreibst du einen Build.

### Top-Builds

Die Seite „Top-Builds“ zeigt, was Spieler im Internet veröffentlicht haben: Builds, Einstufungen von Descendants und Waffen,
Patch-Änderungen, Wissenswertes und Videos, jeweils mit Datum und Quelle. Ältere und durch Patches überholte Builds sind
markiert. Nichts davon ist selbst getestet. Die Sammlung steht in `builds.json` (Stand 25.12.2026, Patch 1.4.12) und
aktualisiert sich nicht von selbst.

### Fragen

Auf der Seite „Fragen“ stellst du eine Frage in eigenen Worten, auf Deutsch oder Englisch. Der Chat antwortet in der Sprache, in der du
schreibst. Er kennt die Daten der App und dazu fast 500 allgemeine Antworten rund ums Spiel, etwa zu Einstieg, Modulen, Kolossen,
Trials, Handel und Technikproblemen. Die Quellen stehen rechts daneben. Er merkt sich auch, worum es gerade geht: Nach „Wie bekomme ich Ines?“ versteht er
„Wie stark ist sie?“ oder „Und Keelan?“.

- Er sucht fertige Antworten heraus und schreibt nichts selbst. Weiß er etwas nicht, sagt er das oder schlägt ähnliche Fragen vor.
- Auf Knopfdruck lädt die App dafür einmalig 123 MB von huggingface.co: ein kleines Sprachmodell, das nur Fragen deutet. Es braucht beim Benutzen
  etwa 200 MB Arbeitsspeicher. Ohne es findet der Chat allgemeine Antworten nur über ähnliche Wörter und schlägt sie als Knöpfe vor.
- Deine Fragen bleiben auf deinem PC. Die App schickt sie nirgendwohin und speichert sie nicht.
- Die allgemeinen Antworten stehen in `spielwissen.json` (Stand 27.12.2026). Sie stammen aus Patchnotizen, Guides und Fan-Seiten und
  können veraltet sein. Hat eine nur eine Quelle, steht das dabei.

### Effekt-Timer

Links unter der Bildmitte zeigt das Spiel deine laufenden Effekte als kleine Symbole. Die Seite „Timer“ stellt
sie dir groß ins Bild, mit einem Balken und den Sekunden bis zum Ende. Kurz vor Schluss wird die Kachel orange und blinkt.

- Neue Effekte kommen beim Spielen von selbst in die Liste. Ihren Namen liest die App mit, wenn das Spiel ihn einblendet. Du kannst ihn ändern.
- Ein Klick auf einen Effekt stellt ihn ins Bild, Ziehen verschiebt ihn. Größe und Beginn der Warnung stellst du für jeden einzeln ein.
- Das X löscht einen Effekt aus der Liste. Er bleibt weg, bis du ihn mit „Gelöschte zurückholen“ wieder holst.
- Die Sekunden misst die App an der Uhr auf dem Symbol. Dafür muss sie den Effekt ein paar Mal ablaufen sehen, vorher zeigt sie nur den Balken.
- Dafür liest sie zehnmal in der Sekunde nur diesen einen Fleck des Bildschirms, solange das Spiel vorn ist. Mit „Pause“ oder „Nur mit F8“ ist das aus.

### Schaden messen

Drück im Spiel F7, spiel deinen Lauf, lass den Ergebnisbildschirm ein paar Sekunden offen und drück noch einmal F7. Die
App liest den Gesamtschaden aus dem Video. Die Seite „Schaden“ zeigt jeden Lauf, ab drei Aufnahmen deinen Verlauf und den
Durchschnitt je Descendant, Waffe und Spielweise. Kann die App die Zahl nicht sicher lesen, steht dort „Nicht erkannt“. Dann sieh mit „Video ansehen“ nach und trag sie
selbst ein. Auch falsch gelesene Zahlen kannst du ändern. „Löschen“ entfernt nur den Eintrag, nicht das Video.

- Lass die App offen, bis der Schaden angezeigt wird, sonst bleibt er oft „Nicht erkannt“.
- Braucht ffmpeg ab Version 8.1 (`winget install Gyan.FFmpeg`) und eine AMD-Grafikkarte. Unter Linux reicht ffmpeg aus der Paketverwaltung.
- Aufgenommen wird nur das Spielfenster, ohne Ton, höchstens 2 Stunden. Der Chat im Spiel ist mit im Bild.
- Die Videos liegen in `aufnahmen/` (höchstens etwa 45 MB pro Minute). Die App löscht sie nicht. Die Zahlen stehen in `schaden.jsonl`.

### Was das Overlay zeigt

- **Grün:** Nimm diese Karte.
- **Gelb um den Reroll-Knopf:** Neu würfeln. Die beste Ersatzkarte steht im Fenster. Solange mehrere Würfe übrig sind,
  rät die App auch bei einer halbwegs guten Karte dazu. Wie oft, stellst du unter „Neu würfeln“ ein.
- **Gelb um eine Karte:** Keine gute Karte und keine Würfe übrig. Diese ist am wenigsten schlecht.
- **Rot:** Nicht nehmen. Der Nachteil steht auf dem Schild. Weniger Magazin zählt nicht bei Descendants, denen die Munition kaum ausgeht (Raven, Gley, Serena, Ajax, Monet).

Die übrigen Würfe liest die App an den grünen Punkten ab.

### So entstehen die Punkte

- Karten, die einen Wert festsetzen („fixed at 100%“), bekommen immer 0 Punkte.
- Karten für Fertigkeiten eines fremden Elements oder Typs zählen nicht für deinen Descendant, Karten für eine andere
  Munition oder Waffenart nicht für deine Hauptwaffe. Ausnahme: Karten wie „Fire Master“, die jede Fertigkeit stärken.
- Was du als wichtig markierst, bringt je Treffer 2 Punkte (höchstens 4), Nachteile daran kosten mehr. Was egal ist,
  zählt weder als Vorteil noch als Nachteil.
- Senkt eine Karte einen Wert, zählt das nicht als Pluspunkt. Bauen schon gewählte Karten auf diesem Wert auf, verliert
  sie deutlich Punkte.
- Als genommen zählt die Karte, die du anklickst, sonst die, auf der die Maus zuletzt stand, sonst die empfohlene. Auf Klicks achtet die App nur, solange eine Kartenauswahl offen ist. Karten mit gleichen Merkmalen
  (etwa Schwachpunkt) bekommen danach Pluspunkte.
- Nach einem guten oder schlechten Lauf zählen seine Karten bei demselben Descendant und derselben Spielweise mehr oder weniger,
  sobald es dort gute und schlechte Läufe zum Vergleich gibt.
  Einzelne Läufe löschst du auf der Seite „Läufe“, alle unter „Einstellungen“.
- Die Punkte stehen in `karten.json` (transzendente Karten) und `karten_module.json` (übrige Karten, geschätzt aus
  Nexons Daten zu gleichnamigen Modulen). Wer die App aus dem Quelltext startet, kann sie frei ändern.

Bei F8 speichert die App das Bild als `letztes_bild.png`, um die Erkennung nachzubessern. Was über dem Spiel liegt, etwa eine Benachrichtigung, ist mit im Bild. Es bleibt auf dem PC und wird
jedes Mal überschrieben.

## Aus dem Quelltext

- Starten: Python 3.12, `pip install -r requirements.txt`, dann `start.bat`. Die Daten liegen dann im selben Ordner. Updates, „Läufe teilen“ und
  „Nutzer online“ gibt es so nicht, denn aus dem Quelltext gestartet kennt die App keinen Server.
- Bauen: `pip install pyinstaller`, [NSIS 3](https://nsis.sourceforge.io) installieren, dann `python bauen.py`. Der Installer
  liegt danach in `fertig/`. Wer eigene Updates verteilen will, trägt seinen öffentlichen Schlüssel in `update.py` ein und nennt die Adresse
  in der Umgebungsvariable `UPDATE_ADRESSE`. „Läufe teilen“ und „Nutzer online“ brauchen dazu das Zertifikat eines passenden Servers in `UPDATE_ZERTIFIKAT`.
- Fragen im Chat: Nach jeder Änderung an den Fragen in `spielwissen.json` berechnet `python wissen_bauen.py` die Datei `spielwissen.npy` neu.
  Dafür muss das Sprachmodell geladen sein.
- Testen: `python -m unittest`

## Risiko

Der Support von Nexon hat die App bisher weder freigegeben noch bestätigt. Nexon bestraft „unauthorized programs“ mit permanentem
Bann und erklärt öffentlich nicht genau, was dazu zählt. Dieses Programm greift nicht auf das Spiel zu, aber eine Garantie gibt es
nicht. Bis zu einer Freigabe nutzt du es auf eigenes Risiko. Nutze es so lange am besten nur ab und zu und nicht dauerhaft.

Das Overlay ist an, bis du „Stimme“ oder „Nur App“ wählst. Am wenigsten macht die App mit „Nur App“ (nichts liegt über dem Spiel,
lies die Tipps etwa auf einem zweiten Bildschirm) und „Nur mit F8“ (Bildschirmfotos zur Kartenerkennung nur auf Tastendruck). Beides
steht unter „Einstellungen“. Die App versteckt sich nicht, und ein Schutz vor einem Bann ist das nicht.

## Datenschutz

Kein Konto, keine Werbung, kein Tracking. In der [Datenschutzerklärung](PRIVACY.de.md) steht, was die App an wen schickt und wie du es abschaltest.

## Signieren der Downloads

Die Downloads sind nicht signiert, darum kann Windows beim Öffnen des Installers warnen. Die SHA-256-Prüfsummen stehen auf der
[Download-Seite](https://github.com/works-on-my-toaster/TFD-Assistant/releases). Damit kannst du prüfen, ob deine Datei die echte ist.

## Lizenz

[GPL-3.0](LICENSE). Mitgeliefert werden unter anderem Piper und eSpeak NG (GPL-3.0), Kokoro-ONNX, pywebview, ONNX Runtime und SentencePiece. Das Sprachmodell
für den Chat ist [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) (MIT). Es wird nicht mitgeliefert, die App lädt es auf Knopfdruck von dort. Die
Lizenztexte liegen in der installierten App unter `_internal\lizenzen`, die der Schriften unter `_internal\schriften`. Spieldaten und Bilder gehören Nexon, die App lädt sie direkt von dort.

Data based on NEXON Open API.
