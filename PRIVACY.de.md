# Datenschutzerklärung

[English](PRIVACY.md)

Stand 28.12.2026. Sie gilt für den TFD Assistant als installierte Windows-App. Die Linux-Version und die App aus dem Quelltext melden
sich nie beim Server der App: Für sie gilt nur der Abschnitt „Andere Dienste“.

## Kurz gesagt

- Kein Konto, kein Name, keine Werbung, kein Tracking.
- Der Server der App zählt, wie viele Leute die App offen haben. Das kannst du bei der Installation und später in den Einstellungen abschalten.
- Deine Läufe werden nur verschickt, wenn du „Läufe teilen“ selbst einschaltest. Am Anfang ist es aus.
- Bildschirmfotos, Videos, Stimmen und deine Fragen im Chat bleiben auf deinem PC.

## Verantwortlich

- Name: Rami Ghanim
- Anschrift: Friedrichstr. 46, 76646 Bruchsal, Deutschland
- E-Mail: haku0x@hostnest.de

## Nutzer zählen („Nutzer online“)

Solange die App offen ist, meldet sie sich einmal in der Minute verschlüsselt mit einer Zufallszahl beim Server der App. War die App
länger als drei Minuten zu, bekommt sie eine neue Zahl. Der Server behält die Zahl und deine IP-Adresse nur im Arbeitsspeicher, um zu
zählen und Missbrauch zu begrenzen, vergisst sie wenige Minuten nach der letzten Meldung und schreibt sie nicht auf. Angezeigt wird nur
die Gesamtzahl.

Abschalten: bei der Installation den Haken bei „Als Nutzer mitzählen“ entfernen, oder später unter „Einstellungen“ bei „Als Nutzer
mitzählen“ auf „Aus“ stellen.

## Läufe teilen (freiwillig)

Nur wenn du unter „Einstellungen“ „Läufe teilen“ einschaltest, schickt die App deine Läufe und Schadenswerte verschlüsselt an ihren Server.

- Dabei sind: Datum, Descendant, Waffenart, Spielweise, Spielmodus, Karten, Loadout, Ergebnis, Dauer, Schaden, die Version der App und
  eine Zufallszahl, die zu deiner Installation gehört.
- Nicht dabei sind: dein Name, dein Spielkonto, Uhrzeiten, Bilder und Videos.
- Zweck: Statistiken und bessere Tipps.
- Gespeichert wird, bis du löschst. „Geteilte Läufe löschen“ unter „Einstellungen“ entfernt alles vom Server und schaltet das Teilen aus.
  Die Sicherungskopie auf dem Server zieht innerhalb von etwa einer Stunde nach.
- Für den laufenden Tag merkt sich der Server im Arbeitsspeicher auch, wie viele Einträge von einer IP-Adresse kamen, um Missbrauch zu begrenzen.

Willst du die App entfernen, lösche vorher deine geteilten Läufe. Danach weiß niemand mehr, welche deine waren.

## Updates

Die installierte App fragt beim Start und dann alle vier Stunden beim Server der App nach einer neuen Version und lädt sie von dort. Über
dich schickt sie dabei nichts mit. Wie bei jeder Internetverbindung sieht der Server deine IP-Adresse. Er schreibt sie nicht auf. Updates
sind unterschrieben, veränderte nimmt die App nicht an.

## Wo der Server steht

Der Server ist bei SpexHosting (Felix Oldenbürger, Hamburg, https://spexhosting.de) gemietet. Nach Angaben des Anbieters stehen seine
Server in Frankfurt am Main. Der Anbieter leitet die Verbindungen weiter und kann dabei IP-Adressen verarbeiten, etwa zum Schutz vor Angriffen.

## Andere Dienste

Manches lädt die App direkt bei anderen. Diese sehen deine IP-Adresse, und es gelten deren eigene Datenschutzerklärungen:

- Nexon (open.api.nexon.com und die dort genannten Bildadressen): Spieldaten und Bilder, beim Start.
- Hugging Face (huggingface.co): das Sprachmodell für den Chat und einige Stimmen, erst wenn du sie anforderst.
- GitHub (github.com): weitere Stimmen, erst wenn du sie anforderst.
- Microsoft: nur, wenn Edge WebView2 fehlt und du dem Herunterladen bei der Installation zustimmst.
- Links zu Builds, Videos und Quellen öffnen sich in deinem Browser.

## Auf deinem PC

Einstellungen, Läufe, Aufnahmen und Sicherungen liegen in `%LOCALAPPDATA%\TFD Assistant`. Aufnahmen zeigen das Spielfenster samt Chat.
Nichts davon wird verschickt, außer Läufen, die du teilst. Beim Entfernen fragt die App, ob diese Daten mit gelöscht werden sollen.

## Deine Rechte

Rechtsgrundlage für das Teilen ist deine Einwilligung (Art. 6 Abs. 1 Buchst. a DSGVO), die du jederzeit durch Ausschalten widerrufen kannst. Für das
Zählen und die Updates ist es das berechtigte Interesse, die Nutzerzahl zu kennen und die App aktuell und sicher zu halten (Buchst. f).

Du hast das Recht auf Auskunft, Berichtigung, Löschung, Einschränkung, Datenübertragbarkeit und Widerspruch und kannst dich bei einer
Datenschutzbehörde beschweren. Weil der Server keine Namen kennt, lassen sich geteilte Läufe nur über die App selbst zuordnen und löschen.

## Fragen

Schreib an die E-Mail-Adresse oben. Fehler und Wünsche kannst du auch melden unter https://github.com/works-on-my-toaster/TFD-Assistant/issues. Dort ist alles öffentlich, also schreib nichts Privates hinein.
