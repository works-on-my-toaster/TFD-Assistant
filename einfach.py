"""TFD Assistant: liest die Karten in Trials per Texterkennung und zeigt die beste an.

Kostenlos und lokal. F8 = jetzt bewerten, F9 = Build wechseln, F10 = andere Karte genommen,
F7 = Aufnahme starten und beenden.
"""
import base64
import ctypes
import collections
import difflib
import functools
import gc
import http.client
import io
import json
import logging
import logging.handlers
import os
import platform
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter
import traceback
import wave
import webbrowser
import zipfile
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from pathlib import Path
from urllib.parse import urlsplit

import webview
from PIL import Image, ImageChops

WINDOWS = sys.platform == "win32"
if WINDOWS:
    import win32api
    import win32clipboard
    import win32con
    import win32event
    import win32gui
    import winerror
    import winsound
    from PIL import ImageGrab
else:
    import linux
    from linux import ImageGrab, win32api, win32con, win32event, win32gui, winerror, winsound

import aufnahme
import teilen
import update
import effekte
import ancestors
import einsetzen
import wissen
from overlay import Overlay, spielfenster

ORDNER, DATEN = Path(__file__).parent, wissen.DATEN  # was zum Programm gehört und was dem Spieler gehört
EINSTELLUNGEN = DATEN / "einstellungen.json"
LÄUFE = DATEN / "läufe.jsonl"
SCHÄDEN = DATEN / "schaden.jsonl"
VIDEOS = DATEN / "aufnahmen"
NICHT_ZÄHLEN = DATEN / "nicht_zaehlen.txt"  # legt der Installer an, wenn man dort das Mitzählen abwählt
SICHERUNGEN = DATEN / "sicherungen"
STIMMEN = DATEN / "stimmen"
MODELL = DATEN / "modell"  # hilft dem Chat, Fragen zu verstehen, siehe verstehen.py. Ohne es geht der Chat auch
MODELL_NETZ = "https://huggingface.co/intfloat/multilingual-e5-small/resolve/614241f622f53c4eeff9890bdc4f31cfecc418b3/onnx"
# Zu groß für den Installer. Datei in modell/, Adresse, Größe, Prüfsumme. modell.onnx zuletzt: Ist sie da, ist alles da
MODELLDATEIEN = [("woerter.model", f"{MODELL_NETZ}/sentencepiece.bpe.model", 5069051, "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865"),
                 ("modell.onnx", f"{MODELL_NETZ}/model_qint8_avx512_vnni.onnx", 118346824, "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88")]
PROTOKOLL = DATEN / "protokoll.txt"  # hier steht, was schiefging: Die App läuft ohne Konsole
VERSION = "2.11"
NACHSEHEN = 4 * 3600  # Sekunden zwischen zwei Fragen nach einer neuen Version
MELDEN = 60  # Sekunden zwischen zwei Fragen nach der Nutzerzahl. Wer sich zweimal nicht meldet, zählt nicht mehr
WARTEN = 600  # Sekunden bis zum nächsten Versuch, wenn der Server geteilte Läufe nicht angenommen hat
BEHALTEN = 14  # so viele Sicherungen bleiben
F7, F8, F9, F10 = range(4)
NEUER_LAUF_NACH = 1200  # Sekunden ohne gewählte Karte, danach gehört die nächste Auswahl zu einem neuen Lauf
STILE = ("waffe", "skill")
MODI = ("Trials", "Onslaught")
BUILDS = {"Waffe": "waffe", "Skill": "skill"}
AUSWAHL = re.compile(r"ariab\w*[\s-]*[co]\w{2,4}\b\D*(\d*)", re.IGNORECASE)  # mit Zahl der offenen Auswahlen
ARCHE = re.compile(r"ar[ceo]hea?[\s-]*param", re.IGNORECASE)  # Überschrift in Onslaught: "Select Arche Parameter"
PROZENT = re.compile(r"(?<=\d)(?:96|0/0|9['/]0|\(Yo)(?=\s|\[|$)")  # so liest Windows manchmal "%"
# "Critical Hit Damage is fixed at 100%": macht die Karte wertlos, egal was sonst darauf steht
FEST = re.compile(r"[\w'’ ]*\bfixed at\b\s*[\d.,]*\s*%?|(?:[\w -]*\bauf [\d.,]+\s*%?|[\w -]*)\s*\b(?:fixiert|festgelegt|festgesetzt)\b"
                  r"|fixes max [a-z]+ at [\d.,]+\s*%?|setzt max\. [a-z]+ auf [\d.,]+\s*%? fest", re.IGNORECASE)
KLAMMER = re.compile(r"\(\s*(cooldown|abklingzeit)", re.IGNORECASE)  # "(Cooldown 1s)" ist kein Bonus
# Schlüssel wie in den deutschen Nexon-Daten, Muster für deutsches und englisches Spiel
ELEMENTE = {"Feuer": r"\b(feuer(?!rate|kraft)|fire\b(?! rate))", "Kälte": r"\b(kälte|chill)", "Gift": r"\b(gift|toxic)",
            "Elektro": r"\b(elektro|electric)", "Attributlos": r"\b(attributlos|non-\s?attribute)"}
TYPEN = {"Fusion": r"\bfusion", "Tech": r"\btech\b", "Singulär": r"\bsingul[äa]r", "Dimension": r"\bdimension"}
MUNITION = {"Standard": r"standardmunition|general rounds", "Einschlag": r"einschlagmunition|impact rounds",
            "Hochleistungs": r"hochleistungsmunition|high-?\s?power rounds",
            "Spezial": r"spezialmunition|verbesserte munition|special rounds|enhanced ammo"}
WAFFENARTEN = {"Sturmgewehr": r"sturmgewehr|assault rifle", "Maschinenpistole": r"maschinenpistole|submachine gun",
               "Maschinengewehr": r"maschinengewehr|(?<!sub)machine gun", "Pistole": r"\bpistole|handgun",
               "Revolver": r"revolver|hand cannon", "Spähergewehr": r"spähergewehr|scout rifle",
               "Scharfschützengewehr": r"scharfschützen|sniper", "Schrotflinte": r"schrotflinte|shotgun",
               "Werfer/Kanone": r"\bwerfer|launcher", "Strahlengewehr": r"strahlengewehr|beam rifle",
               "Taktisches Gewehr": r"taktische[sn]? gewehr|tactical rifle"}
MERKMALE = {"Mehrfachtreffer": r"mehrfachtreffer|multi-?\s?hit", "Schwachpunkt": r"schwachpunkt|weak point",
            "Magazin": r"magazin|nachlade|reload", "Explosiv": r"explosi",
            "Schusswaffen-Krit": r"(?:firearm|(?<!melee )weapon) crit|schusswaffen-krit",
            "Krit": r"(?<!firearm )(?<!weapon )(?<!waffen-)\b(krit|crit)",
            "Abklingzeit": r"abklingzeit|cooldown", "MP": r"\bmp\b", "LP": r"\b(lp|hp)\b",
            "Schild": r"schild|shield", "VER": r"\b(ver|def)\b", "Nahkampf": r"nahkampf|melee",
            "Reichweite": r"wirkungsbereich|effect range"}
# Werte, die eine Karte auch senken kann. Bei WENIGER_IST_GUT ist es umgekehrt: Dort schadet ein höherer Wert.
WERTE = {"Schusswaffen-ANG": r"firearm (?:\(explosive\) )?atk|schusswaffen-ang\w*(?: \(explosion\))?",
         "Schusswaffen-Krit": r"firearm critical hit (?:rate|damage)|schusswaffen-krit\w*",
         "Schwachpunkt": r"weak point damage|schwachpunktschaden",
         "Feuerrate": r"fire rate|feuerrate", "Magazin": r"rounds per magazine|munition pro magazin",
         "Mehrfachtreffer": r"multi-?\s?hit (?:chance|damage)|mehrfachtreffer\w*",
         "Nachladen": r"reload time(?: modifier)?|nachladezeit(?:-modifikator)?",
         "Fertigkeitsstärke": r"\(power|skill (?:\d )?(?:power|modifier)(?: modifier| boost ratio)*|fertigkeitsstärke(?:-modifikator)?|fertigkeiten-modifikator",
         "Fertigkeiten-Krit": r"\(critical hit|(?<!firearm )(?<!weapon )(?:skill )?critical hit (?:rate|damage)|fertigkeiten-krit\w*",
         "Abklingzeit": r"skill cooldown|fertigkeiten-abklingzeit", "Kosten": r"skill cost|fertigkeitenkosten",
         "Reichweite": r"skill effect range|fertigkeiten-wirkungsbereich\w*|fertigkeitseffekt-reichweite",
         "Dauer": r"skill duration(?: up)?|fertigkeiten-?dauer\w*",
         "Schaden": r"outgoing (?:dmg|damage)(?: modifier)?|ausgeteilten sdn", "MP": r"max\.? mp", "LP": r"max\.? (?:hp|lp)",
         "Schild": r"max\.? (?:shield|schild)", "VER": r"\b(?:def|ver)\b"}
WENIGER_IST_GUT = {"Nachladen", "Abklingzeit", "Kosten"}
WICHTIG = {"waffe": {"Schusswaffen-ANG", "Schusswaffen-Krit", "Feuerrate", "Magazin", "Mehrfachtreffer", "Nachladen",
                     "Schwachpunkt", "Schaden"},
           "skill": {"Fertigkeitsstärke", "Fertigkeiten-Krit", "Abklingzeit", "Kosten", "Reichweite", "Dauer", "MP",
                     "Schaden"}}
ÜBERLEBEN = {"LP", "Schild", "VER"}  # zählen nur, wenn der Lauf darauf aufbaut
# Was der Spieler im Fenster als wichtig oder egal markieren kann: {Gruppe: {Name: (Werte, Deutsch, Englisch)}}
OPTIONEN = {
    "gruppe_fähigkeiten": {f"Skill {n}": ({f"Skill {n}"}, f"Skill {n}", f"Skill {n}") for n in "1234"}
                           | {"Passiv": ({"Passiv"}, "Passiv", "Passive")},
    "gruppe_skill": {
        "Stärke": ({"Fertigkeitsstärke"}, "Stärke", "Power"), "Krit": ({"Fertigkeiten-Krit"}, "Krit", "Crit"),
        "Abklingzeit": ({"Abklingzeit"}, "Abklingzeit", "Cooldown"), "MP": ({"MP", "Kosten"}, "MP und Kosten", "MP and cost"),
        "Reichweite": ({"Reichweite"}, "Reichweite", "Range"), "Dauer": ({"Dauer"}, "Dauer", "Duration")},
    "gruppe_waffe": {
        "Waffen-Krit": ({"Schusswaffen-Krit"}, "Krit", "Crit"), "Schwachpunkt": ({"Schwachpunkt"}, "Schwachpunkt", "Weak point"),
        "Feuerrate": ({"Feuerrate"}, "Feuerrate", "Fire rate"),
        "Mehrfachtreffer": ({"Mehrfachtreffer"}, "Mehrfachtreffer", "Multi-hit"),
        "Magazin": ({"Magazin", "Nachladen"}, "Magazin", "Magazine")},
    "gruppe_sonst": {
        "LP": ({"LP"}, "LP", "HP"), "Schild": ({"Schild"}, "Schild", "Shield"), "VER": ({"VER"}, "Verteidigung", "DEF"),
        "Nahkampf": ({"Nahkampf"}, "Nahkampf", "Melee"), "Tempo": ({"Tempo"}, "Lauftempo", "Movement Speed")}}
FÄHIGKEITEN = {f"Skill {n}": rf"(?:skill|fertigkeit) {n}\b(?! times)" for n in "1234"} | {
    "Passiv": r"passive skill|passive fertigkeit"}
WUNSCHWERTE = WERTE | FÄHIGKEITEN | {"Nahkampf": r"melee|nahkampf", "Tempo": r"(?:movement speed|bewegungstempo)(?!\s*[-–−])"}
MODULPLÄTZE, WAFFENMODULE = 13, 10  # zwölf Plätze und der für das Auslöser-Modul
PRESETNAME = 60  # so lang darf der Name eines gespeicherten Builds sein
WÜRFELN = ("Selten", "Normal", "Oft")
GRÖSSEN = ("90", "100", "120", "140")  # Prozent
ROLLEN = 2  # so oft lässt sich in Onslaught jede Karte austauschen, erst danach ist ihr Knopf grau
GEHT_AB = 4  # Punkte, ab denen eine Karte halbwegs gut ist
MUNITION_VON = {"Sturmgewehr": "Standard", "Maschinenpistole": "Standard", "Maschinengewehr": "Standard",
                "Pistole": "Standard", "Revolver": "Einschlag", "Spähergewehr": "Einschlag",
                "Scharfschützengewehr": "Hochleistungs", "Schrotflinte": "Hochleistungs",
                "Werfer/Kanone": "Hochleistungs", "Strahlengewehr": "Spezial", "Taktisches Gewehr": "Spezial"}

WAFFEN_EN = {"Sturmgewehr": "Assault Rifle", "Maschinenpistole": "Submachine Gun", "Maschinengewehr": "Machine Gun",
             "Pistole": "Handgun", "Revolver": "Hand Cannon", "Spähergewehr": "Scout Rifle",
             "Scharfschützengewehr": "Sniper Rifle", "Schrotflinte": "Shotgun", "Werfer/Kanone": "Launcher",
             "Strahlengewehr": "Beam Rifle", "Taktisches Gewehr": "Tactical Rifle"}
MUNITION_EN = {"Standard": "General Rounds", "Einschlag": "Impact Rounds",
               "Hochleistungs": "High-Power Rounds", "Spezial": "Special Rounds"}
OHNE_DATEN = """Beim ersten Start braucht die App Internet, um die Spieldaten von Nexon zu laden. Das hat nicht geklappt.
Prüf deine Verbindung und starte die App dann noch einmal.

The first start needs internet to load the game data from Nexon. That didn't work.
Check your connection, then start the app again.

"""
ABSTURZ = """Die App wurde wegen eines Fehlers beendet. Starte sie neu.
Was passiert ist, steht im Ordner der App in „protokoll.txt“.

The app closed because of an error. Start it again.
"protokoll.txt" in the app's folder says what happened.

"""
TEXTE = {  # Deutsch, Englisch
    "sprache": ("Sprache", "Language"),
    "held": ("Descendant", "Descendant"),
    "waffe": ("Hauptwaffe", "Main weapon"),
    "build": ("Build", "Build"),
    "stil": ("Spielweise", "Playstyle"),
    "seite_live": ("Live", "Live"),
    "seite_top": ("Top-Builds", "Top builds"),
    "top_stand": ("Von Spielern im Internet, gesammelt am {datum} (Patch {patch}). Nicht selbst getestet.",
                  "From players online, collected on {datum} (patch {patch}). Not tested by me."),
    "alle": ("Alle", "All"),
    "top_suche": ("Descendant, Waffe oder Modul", "Descendant, weapon or module"),
    "top_leer": ("Dafür habe ich keinen Build gefunden.", "I found no build for this."),
    "zweck_": ("Alles", "Everything"),
    "zweck_Bosse": ("Bosse", "Bosses"),
    "zweck_Farmen": ("Farmen", "Farming"),
    "zweck_Support": ("Unterstützung", "Support"),
    "zweck_Trials": ("Trials", "Trials"),
    "zweck_Onslaught": ("Onslaught", "Onslaught"),
    "Nahkampf": ("Nahkampfwaffe", "Melee weapon"),
    "deine_waffenart": ("deine Waffenart", "your weapon type"),
    "module": ("Module", "Modules"),
    "waffenmodule": ("Waffenmodule", "Weapon modules"),
    "reaktor": ("Reaktor", "Reactor"),
    "komponenten": ("Komponenten", "Components"),
    "quelle": ("Quelle im Browser öffnen", "Open source in browser"),
    "quelle_kurz": ("Quelle", "Source"),
    "alle_builds": ("Alle Builds zeigen", "Show all builds"),
    "rangliste": ("Rangliste der Descendants", "Descendant tier list"),
    "rangliste_hilfe": ("Nach Axeetech, 19.12.2026. Klein daneben: RankedMeta, dort haben nur 7 Leute abgestimmt.",
                        "From Axeetech, December 19, 2026. Small letter: RankedMeta, where only 7 people voted."),
    "waffen": ("Starke Waffen", "Strong weapons"),
    "waffen_hilfe": ("Zuerst die Plätze von KeenGamer (August 2026, vor den Buffs in 1.4.3 und 1.4.8). In Klammern steht, wie viele abgestimmt haben, oft nur 2 bis 11 Leute.",
                     "KeenGamer's ranks first (August 2026, before the buffs in 1.4.3 and 1.4.8). The number of votes is in brackets, often just 2 to 11."),
    "stimmen": ("Stimmen", "votes"),
    "platz": ("Platz {platz}", "Rank {platz}"),
    "keine_module": ("Keine Modulliste gefunden.", "No module list found."),
    "seite_arsenal": ("Arsenal", "Arsenal"),
    "arsenal_stand": ("Werte von Nexon auf Stufe 100, ohne Module. Mit dem kleinen Knopf auf jeder Karte vergleichst du bis zu drei Waffen.",
                      "Values from Nexon at level 100, without modules. The small button on each card compares up to three weapons."),
    "arsenal_suche": ("Waffe oder Fähigkeit", "Weapon or ability"),
    "arsenal_zahl": ("{da} von {alle} Waffen", "{da} of {alle} weapons"),
    "arsenal_leer": ("Keine Waffe passt dazu.", "No weapon matches."),
    "arsenal_fehlt": ("Die Waffendaten fehlen noch. Starte die App mit Internet neu.",
                      "Weapon data is missing. Restart the app with internet access."),
    "alle_arten": ("Alle Waffenarten", "All weapon types"),
    "alle_munition": ("Alle Munition", "All ammo"),
    "nur_builds": ("Mit Build", "With build"),
    "sortieren": ("Sortierung", "Sort by"),
    "sortiert_stufe": ("Seltenste zuerst", "Rarest first"),
    "zurück": ("Zurück", "Back"),
    "stufe_1": ("Normal", "Normal"),
    "stufe_2": ("Selten", "Rare"),
    "stufe_3": ("Ultimativ", "Ultimate"),
    "stufe_4": ("Transzendent", "Transcendent"),
    "wert_name": ("Name", "Name"),
    "wert_ang": ("ANG", "ATK"),
    "wert_ang_explosion": ("Explosions-ANG", "Explosive ATK"),
    "wert_ang_attribut": ("Attribut-ANG", "Attribute ATK"),
    "wert_feuerrate": ("Feuerrate", "Fire rate"),
    "wert_angriffstempo": ("Angriffstempo", "Attack speed"),
    "wert_krit": ("Krit-Rate", "Crit rate"),
    "wert_kritschaden": ("Krit-Schaden", "Crit damage"),
    "wert_schwachpunkt": ("Schwachpunkt", "Weak point"),
    "wert_magazin": ("Magazin", "Magazine"),
    "wert_nachladen": ("Nachladen", "Reload"),
    "wert_reichweite": ("Volle Wirkung bis", "Full damage up to"),
    "wert_status": ("Statuseffekt", "Status effect"),
    "Feuer": ("Feuer", "Fire"),
    "Kälte": ("Kälte", "Chill"),
    "Gift": ("Gift", "Toxic"),
    "Elektrizität": ("Elektrizität", "Electric"),
    "bestwert": ("bester Wert", "best value"),
    "vergleichen": ("Vergleichen", "Compare"),
    "vergleich_voll": ("Höchstens 3 Waffen", "3 weapons at most"),
    "vergleich_zwei": ("Wähle noch eine Waffe zum Vergleichen.", "Pick another weapon to compare."),
    "vergleich_art": ("ANG und Tempo sind nur innerhalb einer Waffenart vergleichbar und hier nicht bewertet.",
                      "ATK and speed only compare within one weapon type and aren't rated here."),
    "leeren": ("Leeren", "Clear"),
    "fähigkeit": ("Einzigartige Fähigkeit", "Unique ability"),
    "builds": ("Builds", "Builds"),
    "kein_waffenbuild": ("Für diese Waffe habe ich keinen belegten Build gefunden.", "I found no sourced build for this weapon."),
    "wertungen": ("Einstufungen", "Ratings"),
    "wissenswertes": ("Wissenswertes", "Good to know"),
    "genutzt_von": ("In Builds für", "In builds for"),
    "änderungen": ("Änderungen durch Patches", "Patch changes"),
    "videos": ("Videos", "Videos"),
    "videos_hilfe": ("Zum Anschauen. Builds daraus stehen nur hier, wenn die Module im Text belegt sind.",
                     "To watch. Builds from them are only listed when the modules are documented in text."),
    "veraltet": ("Veraltet", "Outdated"),
    "ausgemustert": ("Ausgemustert: droppt nicht mehr, nur noch per Handel zu bekommen.",
                     "Retired: no longer drops, only available by trading."),
    "nur_auszug": ("Nicht ganz gesichert", "Not fully verified"),
    "kern": ("Waffenkerne", "Weapon cores"),
    "substats": ("Zusatzwerte", "Substats"),
    "figuren": ("Descendants", "Descendants"),
    "richtung_buff": ("Verstärkt", "Buff"),
    "richtung_nerf": ("Abgeschwächt", "Nerf"),
    "richtung_neu": ("Neu", "New"),
    "richtung_fix": ("Korrektur", "Fix"),
    "richtung_weg": ("Ausgemustert", "Retired"),
    "ohne_datum": ("ohne Datum", "no date"),
    "berater": ("Kartenberater", "Card advisor"),
    "loadout": ("Loadout", "Loadout"),
    "loadout_hilfe": ("Dein Loadout für {held}. Wird automatisch gespeichert.", "Your loadout for {held}. Saved automatically."),
    "ancestors": ("Welche Werte auf dem Ancestors-Modul?", "Which stats on the Ancestors module?"),
    "ancestors_hilfe": ("{modul} hat bei jedem andere Zufallswerte. Vergleiche deine mit dieser Liste.",
                        "{modul} has different random stats for everyone. Compare yours with this list."),
    "ancestors_alle": ("Für dieses Modul-Set gibt es keine eigene Empfehlung. Das sind alle für {held}.",
                       "There is no recommendation for exactly these modules. These are all for {held}."),
    "ancestors_leer": ("Für {held} gibt es noch keine Empfehlung.", "There is no recommendation for {held} yet."),
    "ancestors_sonst": ("Was hier fehlt, bewertet die Quelle nicht. Am stärksten sind Module mit 2 guten Werten und 1 Minus, das nicht stört. "
                        "Blaue und lila Werte sind oft zu schwach.",
                        "Stats missing here are not rated by the source. The strongest modules have 2 good stats and 1 minus that does not hurt. "
                        "Blue and purple stats are often too weak."),
    "ancestors_zeigen": ("Alle Empfehlungen", "All recommendations"),
    "ancestors_gut": ("Gut", "Good"),
    "ancestors_mittel": ("Mittel", "Okay"),
    "ancestors_egal": ("Schlecht, als Minus aber egal", "Bad, but harmless as a minus"),
    "anc_kritrate": ("Fertigkeits-Krit-Rate", "Skill crit rate"),
    "anc_kritschaden": ("Fertigkeits-Krit-Schaden", "Skill crit damage"),
    "anc_abklingzeit": ("Abklingzeit", "Cooldown"),
    "anc_dauer": ("Fertigkeitsdauer", "Skill duration"),
    "anc_reichweite": ("Fertigkeitsreichweite", "Skill range"),
    "anc_kosten": ("Fertigkeitskosten", "Skill cost"),
    "anc_hp": ("Max. LP", "Max HP"),
    "anc_mp": ("Max. MP", "Max MP"),
    "anc_schild": ("Max. Schild", "Max shield"),
    "anc_def": ("VER", "DEF"),
    "anc_attributlos": ("Kraft Attributlos", "Non-Attribute power"),
    "anc_Fire": ("Kraft Feuer", "Fire power"),
    "anc_Chill": ("Kraft Kälte", "Chill power"),
    "anc_Electric": ("Kraft Elektro", "Electric power"),
    "anc_Toxic": ("Kraft Gift", "Toxic power"),
    "anc_Fusion": ("Kraft Fusion", "Fusion power"),
    "anc_Singular": ("Kraft Singulär", "Singular power"),
    "anc_Dimension": ("Kraft Dimension", "Dimension power"),
    "anc_Tech": ("Kraft Tech", "Tech power"),
    "anc_schlecht": ("Schlecht", "Bad"),
    "anc_gut": ("Gut", "Good"),
    "anc_gut_schwach": ("Gut, aber kleiner Wert", "Good, but low roll"),
    "anc_mittel": ("Mittel", "Okay"),
    "anc_mittel_schwach": ("Mittel, kleiner Wert", "Okay, low roll"),
    "anc_offen": ("Nicht empfohlen", "Not recommended"),
    "anc_minus_egal": ("Minus stört nicht", "Harmless minus"),
    "anc_minus_schlecht": ("Minus schadet", "Harmful minus"),
    "anc_minus_offen": ("Minus nicht bewertet", "Minus not rated"),
    "anc_für": ("für {build}", "for {build}"),
    "anc_ohne": ("Keine Empfehlung", "No recommendation"),
    "bewerten": ("Ancestors-Module im Spiel bewerten", "Rate Ancestors modules in the game"),
    "bewerten_hilfe": ("Gehst du im Spiel mit der Maus auf ein Ancestors-Modul, steht daneben, ob es für deinen Build gut, mittel oder schlecht ist.",
                       "Hover over an Ancestors module in the game to see whether it is good, okay or bad for your build."),
    "einsetz_an": ("Im Spiel zeigen", "Show in game"),
    "einsetz_aus": ("Nicht mehr im Spiel zeigen", "Stop showing in game"),
    "einsetz_hilfe": ("Öffne im Spiel die Module von {held}. Auf den leeren Plätzen stehen dann die Namen aus diesem Build, bis alle drin sind. "
                      "Einsetzen musst du sie selbst.",
                      "Open the modules of {held} in the game. The empty slots then show the names from this build until all are in. "
                      "You put them in yourself."),
    "einsetz_an_für": ("Im Spiel siehst du gerade die Module für {held}.", "The game currently shows the modules for {held}."),
    "einsetz_noch": ("Fehlende Module: {zahl}", "Missing modules: {zahl}"),
    "einsetz_voll": ("Kein freier Platz für: {namen}", "No free slot for: {namen}"),
    "einsetz_held": ("Dieser Build ist für {held}", "This build is for {held}"),
    "einsetz_fertig": ("Alle Module sind drin", "All modules are in"),
    "einsetz_gesperrt": ("Fertig, nur der Platz für das Auslöser-Modul ist noch gesperrt", "Done, only the trigger module slot is still locked"),
    "loadout_wahl": ("Wähle zuerst einen Descendant.", "Choose a Descendant first."),
    "loadout_nehmen": ("Als Loadout übernehmen", "Use as loadout"),
    "loadout_ersetzen": ("Vorhandenes Loadout ersetzen?", "Replace existing loadout?"),
    "loadout_fertig": ("Übernommen", "Applied"),
    "loadout_wo": ("Gespeichert für {held}. Du findest es unter „Build“ bei „Loadout“.", "Saved for {held}. Find it on the Build page under \"Loadout\"."),
    "gespeichert": ("Gespeichert", "Saved"),
    "preset_name": ("Name für den Build", "Name for this build"),
    "preset_beispiel": ("Zum Beispiel: Bossjagd", "For example: Boss hunt"),
    "preset_hilfe": ("Speichert {held} mit Spielweise, Waffenart und Loadout.", "Saves {held} with playstyle, weapon type and loadout."),
    "preset_neu": ("Build speichern", "Save build"),
    "preset_als": ("Als Build speichern", "Save as build"),
    "preset_ersetzen": ("Vorhandenen Build überschreiben?", "Overwrite existing build?"),
    "preset_liste": ("Gespeicherte Builds", "Saved builds"),
    "preset_leer": ("Noch keine Builds gespeichert. Stell unter „Loadout“ etwas zusammen und gib ihm hier einen Namen.",
                    "No builds saved yet. Put something together under \"Loadout\" and name it here."),
    "preset_laden": ("Laden", "Load"),
    "preset_geladen": ("„{name}“ geladen.", "\"{name}\" loaded."),
    "preset_da": ("„{name}“ gespeichert.", "\"{name}\" saved."),
    "preset_umbenennen": ("Umbenennen", "Rename"),
    "preset_vergeben": ("Diesen Namen gibt es schon.", "This name is already taken."),
    "abbrechen": ("Abbrechen", "Cancel"),
    "loadout_rest": ("Nicht übernommen: {namen}", "Not applied: {namen}"),
    "waffe_wählen": ("Waffe wählen", "Choose weapon"),
    "waffe_wechseln": ("Waffe wechseln", "Change weapon"),
    "modul_wählen": ("Modul hinzufügen", "Add module"),
    "modul_stand": ("{da} von {alle} Plätzen belegt", "{da} of {alle} slots used"),
    "modul_voll": ("Kein Platz mehr frei. Nimm erst ein Modul heraus.", "No slot left. Remove a module first."),
    "modul_auslöser": ("Der letzte Platz ist nur für ein Auslöser-Modul.", "The last slot only takes a trigger module."),
    "entfernen": ("Entfernen", "Remove"),
    "wirklich_entfernen": ("Wirklich entfernen?", "Really remove?"),
    "löschen": ("Löschen", "Delete"),
    "wirklich_löschen": ("Wirklich löschen?", "Really delete?"),
    "schließen": ("Schließen", "Close"),
    "modul_suche": ("Name oder Wirkung", "Name or effect"),
    "auslöser": ("Auslöser-Modul", "Trigger module"),
    "treffer_leer": ("Nichts gefunden.", "Nothing found."),
    "seite_fragen": ("Fragen", "Ask"),
    "frage_hilfe": ("Antwortet nur aus den Daten dieser App und erfindet nichts dazu. Du kannst Deutsch oder Englisch schreiben.",
                    "Answers only from this app's data and makes nothing up. You can write in German or English."),
    "frage_feld": ("Zum Beispiel: Welche Karte in Trials?", "For example: Which card in Trials?"),
    "fragen_los": ("Fragen", "Ask"),
    "frage_beispiele": ("Bester Build für Bunny\nWelche Karten soll ich in Trials nehmen?\nIst Donnerschlag gut?\nWas kann Gley?\nBeste Schrotflinte\nWas wurde generft?",
                        "Best build for Bunny\nWhich cards should I pick in Trials?\nIs Thunderclap good?\nWhat are Gley's skills?\nBest shotgun\nWhat got nerfed?"),
    "frage_builds": ("Passende Builds: {zahl}. Aktuelle zuerst; welcher der beste ist, steht nicht in den Daten.",
                     "Matching builds: {zahl}. Current ones first; the data doesn't say which one is best."),
    "frage_builds_andere": ("Genau dafür habe ich keinen Build. Andere, die es gibt: {zahl}.", "I have no build for exactly that. Others I do have: {zahl}."),
    "frage_rang": ("{name} hat Rang {stufe} bei Axeetech und {zweite} bei RankedMeta (nur 7 Stimmen).",
                   "{name} is tier {stufe} on Axeetech and {zweite} on RankedMeta (only 7 votes)."),
    "frage_rang_eins": ("{name} hat Rang {stufe} bei Axeetech.", "{name} is tier {stufe} on Axeetech."),
    "frage_ohne_rang": ("Für {name} habe ich keinen Rang.", "I have no tier for {name}."),
    "frage_mehr": ("Mehr zu {name}", "More about {name}"),
    "frage_keine_videos": ("Dazu habe ich kein Video.", "I have no video for this."),
    "frage_woher": ("Woher man das bekommt, steht nicht in meinen Daten.", "My data doesn't say where to get this."),
    "frage_kein_patch": ("Für diese Waffe ist keine Patch-Änderung eingetragen.", "No patch change is listed for this weapon."),
    "frage_werte": ("Werte auf Stufe 100, ohne Module", "Values at level 100, without modules"),
    "frage_ohne_wertung": ("Dafür habe ich keine Einstufung.", "I have no rating for this."),
    "frage_nur_für": ("Nur für: {namen}", "Only for: {namen}"),
    "frage_modul_builds": ("So viele der gesammelten Builds nutzen es: {zahl}", "Collected builds that use it: {zahl}"),
    "frage_nur_mit": ("Lohnt sich vor allem mit: {waffen}", "Mainly worth it with: {waffen}"),
    "frage_karte": ("{modus}: {waffe} von 10 Punkten für Waffen-Builds, {skill} von 10 für Skill-Builds.",
                    "{modus}: {waffe} out of 10 points for weapon builds, {skill} out of 10 for skill builds."),
    "frage_karten": ("Die Karten mit den meisten Punkten in {modus}, Spielweise {build}:", "The cards with the most points in {modus}, playstyle {build}:"),
    "frage_karten_hinweis": ("Die Punkte sind geschätzt. Im Spiel rechnet die App noch deinen Descendant, deine Waffe und deine Läufe ein.",
                             "The points are estimates. In the game, the app also factors in your Descendant, weapon and runs."),
    "frage_patch": ("Die neuesten Änderungen, die ich kenne:", "The latest changes I know of:"),
    "frage_element": ("Descendants mit diesem Element, der beste Rang zuerst:", "Descendants with this element, best tier first:"),
    "frage_beste_helden": ("Diese Descendants haben den höchsten Rang:", "These Descendants have the highest tier:"),
    "frage_beste_waffen": ("Diese Waffen sind am besten eingestuft:", "These weapons are rated highest:"),
    "frage_meist": ("In den Builds für {zweck} am häufigsten: {namen}.", "Most used in the builds for {zweck}: {namen}."),
    "frage_moment": ("Einen Moment …", "One moment …"),
    "frage_verstanden": ("So habe ich dich verstanden: {frage}", "I took that as: {frage}"),
    "quellen": ("Quellen", "Sources"),
    "frage_auch": ("Ähnliche Fragen:", "Similar questions:"),
    "frage_meintest_du": ("Genau weiß ich es nicht. Meintest du eine davon?", "I'm not sure. Did you mean one of these?"),
    "frage_unsicher": ("Nur eine Quelle, kann veraltet sein.", "Only one source, may be outdated."),
    "frage_vielleicht": ("Genau beantworten kann ich das nicht. Das hier könnte dazu passen:", "I can't answer that exactly. This might be related:"),
    "frage_unbekannt": ("Das weiß ich nicht. Ich kenne Descendants, Waffen, Module, Karten, Builds, Patches und viele allgemeine Antworten zum Spiel. Frag zum Beispiel:",
                        "I don't know that. I know Descendants, weapons, modules, cards, builds, patches and many general answers about the game. Try asking:"),
    "modell_titel": ("Der Chat kann dich noch besser verstehen", "The chat can understand you even better"),
    "modell_text": ("Dafür lädt die App einmalig 123 MB von huggingface.co: ein kleines Sprachmodell, das nur Fragen deutet. Es läuft auf deinem PC und braucht beim Benutzen etwa 200 MB Arbeitsspeicher. Ohne es findet der Chat nur Fragen mit ähnlichen Wörtern.",
                    "For this, the app downloads 123 MB once from huggingface.co: a small language model that only interprets questions. It runs on your PC and uses about 200 MB of memory. Without it, the chat only finds questions with similar words."),
    "modell_stand": ("Wird geladen: {prozent} % von 123 MB. Du kannst weiter fragen.", "Loading: {prozent}% of 123 MB. You can keep asking."),
    "modell_laden": ("Laden (123 MB)", "Download (123 MB)"),
    "modell_da": ("Fertig. Der Chat versteht dich jetzt besser.", "Done. The chat now understands you better."),
    "modell_fehler": ("Das Sprachmodell ließ sich nicht laden. ({fehler})", "The language model could not be loaded. ({fehler})"),
    "frage_nein": ("Okay. Schreib die Frage bitte noch einmal etwas anders oder genauer.", "Okay. Please ask again in other words or with more detail."),
    "frage_ok": ("Alles klar. Frag einfach weiter.", "Alright. Just keep asking."),
    "frage_mehr_zu": ("Mehr zu: {frage}", "More about: {frage}"),
    "frage_sprache": ("Ja, ich verstehe Deutsch und Englisch und antworte in der Sprache, in der du schreibst.",
                      "Yes, I understand German and English and answer in the language you write in."),
    "frage_hallo": ("Hallo! Frag mich etwas zu The First Descendant, zum Beispiel:", "Hello! Ask me something about The First Descendant, for example:"),
    "frage_danke": ("Gern geschehen!", "You're welcome!"),
    "frage_tschüss": ("Bis bald und viel Erfolg im Spiel!", "See you, and good luck in the game!"),
    "frage_gehts": ("Mir geht es gut, danke! Was möchtest du wissen?", "I'm fine, thanks! What would you like to know?"),
    "frage_wer": ("Ich bin der Fragen-Chat dieser App. Ich suche Antworten in ihren Daten, frei plaudern kann ich nicht. Frag zum Beispiel:",
                  "I'm this app's question chat. I look up answers in its data and can't chat freely. Try asking:"),
    "frage_kann": ("Ich kenne Descendants, Waffen, Module, Karten, Builds und Patches, beantworte viele allgemeine Fragen zum Spiel und erkläre Begriffe. Kleine Rechnungen gehen auch. Frag zum Beispiel:",
                   "I know Descendants, weapons, modules, cards, builds and patches, answer many general questions about the game and explain terms. Simple sums work too. Try asking:"),
    "frage_durch_null": ("Durch null kann man nicht teilen.", "You can't divide by zero."),
    "frage_version": ("Diese App hat die Version {version}.", "This app is version {version}."),
    "frage_patchstand": ("Meine Builds und Einstufungen sind vom {datum}, das war Patch {patch}. Ob es seitdem einen neueren gibt, weiß ich nicht.",
                         "My builds and ratings are from {datum}, which was patch {patch}. I don't know if there has been a newer one since."),
    "frage_anzahl": ("{was}, so viele kenne ich: {zahl}", "{was}, how many I know: {zahl}"),
    "frage_elemente": ("Elemente: {elemente}. Fertigkeitstypen: {typen}.", "Elements: {elemente}. Skill types: {typen}."),
    "begriff_trials": ("Trials ist ein Spielmodus mit mehreren Runden. Zwischendurch wählst du Karten, die dich für diesen Lauf stärker machen. Leg dich früh fest: Waffe oder Skill. Trials gibt es ab dem Schwierigkeitsgrad Schwer.",
                       "Trials is a game mode with several rounds. Along the way you pick cards that make you stronger for that run. Commit early to weapon or skill. Trials is available from Hard difficulty."),
    "begriff_onslaught": ("Onslaught ist ein Spielmodus mit Gegnerwellen und einem Koloss. Du schützt dabei die Energie vor den Gegnern und wählst Karten, die Arche-Parameter heißen.",
                          "Onslaught is a game mode with waves of enemies and a Colossus. You protect the energy from the enemies and pick cards called Arche Parameters."),
    "begriff_arche": ("Arche-Parameter sind die Karten, die du in Onslaught auswählst. Sie machen dich für diesen Lauf stärker.", "Arche Parameters are the cards you pick in Onslaught. They make you stronger for that run."),
    "begriff_descendant": ("Descendants sind die Figuren, die du spielst. Jeder hat vier Fertigkeiten und eine passive.", "Descendants are the characters you play. Each has four skills and one passive."),
    "begriff_ultimate": ("Ein Ultimate Descendant ist die stärkere Ausgabe einer Figur, zum Beispiel Ultimate Bunny. Bei Waffen ist „Ultimativ“ die zweithöchste Seltenheit.",
                         "An Ultimate Descendant is the stronger version of a character, for example Ultimate Bunny. For weapons, Ultimate is the second-highest rarity."),
    "begriff_transzendent": ("Transzendent ist die höchste Seltenheit bei Waffen. Diese Waffen findest du mit einer Qualität von 1 bis 400.", "Transcendent is the highest weapon rarity. These weapons drop with a quality from 1 to 400."),
    "begriff_reaktor": ("Der Reaktor bestimmt vor allem, wie stark deine Fertigkeiten sind. Am besten passt er zu Element und Typ der Fertigkeiten, die du nutzt.",
                        "The reactor mainly decides how strong your skills are. It works best when it matches the element and type of the skills you use."),
    "begriff_komponenten": ("Komponenten sind vier Ausrüstungsteile: Hilfsenergie, Sensor, Speicher und Prozessor. Sie geben vor allem Werte zum Überleben. Mit 2 oder 4 Teilen desselben Sets gibt es einen Bonus.",
                            "Components are four pieces of gear: Auxiliary Power, Sensor, Memory and Processor. They mostly add survival stats. Wearing 2 or 4 pieces of the same set gives a bonus."),
    "begriff_auslöser": ("Ein Auslöser-Modul hat bei Descendants einen eigenen Platz. Dort passt kein anderes Modul hinein.", "A trigger module has its own slot on Descendants. No other module fits there."),
    "begriff_modul": ("Module steckst du in Descendants und Waffen. Sie erhöhen Werte oder verändern Fertigkeiten.", "You put modules into Descendants and weapons. They raise stats or change skills."),
    "begriff_build": ("Ein Build ist die Zusammenstellung aus Descendant, Waffen, Modulen, Reaktor und Komponenten.", "A build is the combination of Descendant, weapons, modules, reactor and components."),
    "begriff_loadout": ("Dein Loadout ist die Ausrüstung, die du gerade trägst. In dieser App stellst du es unter „Build“ zusammen.", "Your loadout is the gear you have equipped. In this app you put it together on the Build page."),
    "begriff_koloss": ("Ein Koloss ist ein riesiger Boss mit viel Leben.", "A Colossus is a giant boss with a lot of health."),
    "begriff_munition": ("Es gibt vier Arten Munition. Standard: Sturmgewehr, Maschinenpistole, Maschinengewehr, Pistole. Einschlag: Revolver, Spähergewehr. Hochleistung: Scharfschützengewehr, Schrotflinte, Werfer. Verbessert: Strahlengewehr, Taktisches Gewehr.",
                         "There are four kinds of ammo. General: assault rifle, submachine gun, machine gun, handgun. Impact: hand cannon, scout rifle. High-Power: sniper rifle, shotgun, launcher. Special: beam rifle, tactical rifle."),
    "begriff_elemente": ("Die Elemente sind Feuer, Kälte, Gift und Elektro. Fertigkeiten ohne Element heißen attributlos.", "The elements are Fire, Chill, Toxic and Electric. Skills without an element are called Non-Attribute."),
    "begriff_typen": ("Fertigkeiten haben einen von vier Typen: Fusion, Singulär, Dimension oder Tech. Manche Module und Reaktoren stärken nur einen davon.",
                      "Skills have one of four types: Fusion, Singular, Dimension or Tech. Some modules and reactors only boost one of them."),
    "begriff_krit": ("Ein kritischer Treffer macht mehr Schaden. Die Krit-Rate sagt, wie oft das passiert, der Krit-Schaden, wie viel mehr es ist.", "A critical hit deals more damage. Crit rate is how often it happens, crit damage is how much more it deals."),
    "begriff_mehrfachtreffer": ("Mit Mehrfachtreffer kann ein Schuss zusätzlich noch einmal Schaden machen. Es gibt dafür eine Chance und einen Schadenswert.", "Multi-hit lets a shot deal damage an extra time. It has a chance and a damage value."),
    "begriff_schwachpunkt": ("Schwachpunkte sind Stellen am Gegner, an denen deine Waffe mehr Schaden macht.", "Weak points are spots on an enemy where your weapon deals more damage."),
    "begriff_abklingzeit": ("Die Abklingzeit sagt, wie lange du warten musst, bis du eine Fertigkeit wieder einsetzen kannst.", "The cooldown is how long you have to wait before you can use a skill again."),
    "begriff_mp": ("MP brauchst du, um Fertigkeiten einzusetzen.", "You need MP to use skills."),
    "begriff_def": ("VER ist deine Verteidigung. Je höher sie ist, desto weniger Schaden nimmst du.", "DEF is your defense. The higher it is, the less damage you take."),
    "begriff_dps": ("DPS heißt Schaden pro Sekunde.", "DPS means damage per second."),
    "begriff_aoe": ("AoE heißt Flächenschaden: Du triffst mehrere Gegner auf einmal.", "AoE means area damage: you hit several enemies at once."),
    "begriff_meta": ("Meta heißt, was viele Spieler gerade für am stärksten halten.", "Meta means what many players currently consider the strongest."),
    "begriff_nerf": ("Ein Nerf ist eine Änderung, die etwas schwächer macht.", "A nerf is a change that makes something weaker."),
    "begriff_buff": ("Ein Buff macht etwas stärker, durch einen Patch oder für kurze Zeit im Kampf.", "A buff makes something stronger, through a patch or for a short time in combat."),
    "begriff_farmen": ("Farmen heißt, dasselbe oft zu wiederholen, um Material oder Beute zu sammeln.", "Farming means repeating the same thing to collect materials or loot."),
    "begriff_mobbing": ("Mobbing heißt hier, viele kleine Gegner schnell zu besiegen.", "Mobbing here means defeating many small enemies quickly."),
    "begriff_pvp": ("PvP heißt Spieler gegen Spieler. In The First Descendant geht das in Colosseum-A: Dort kämpfen Descendants gegen einen Koloss, den ein Spieler steuert.",
                    "PvP means player versus player. In The First Descendant that is Colosseum-A, where Descendants fight a Colossus controlled by a player."),
    "seite_läufe": ("Läufe", "Runs"),
    "seite_einstellungen": ("Einstellungen", "Settings"),
    "seite_hilfe": ("Hilfe", "Help"),
    "suchen": ("Suchen", "Search"),
    "suchen_hilfe": ("Seite, Descendant, Waffe, Modul oder Build", "Page, Descendant, weapon, module or build"),
    "suchen_mehr": ("Zeigt die besten {zahl} Treffer. Tipp mehr, um sie einzugrenzen.", "Showing the best {zahl} matches. Type more to narrow them down."),
    "art_seite": ("Seite", "Page"),
    "art_held": ("Descendant", "Descendant"),
    "art_waffe": ("Waffe", "Weapon"),
    "art_modul": ("Modul", "Module"),
    "art_build": ("Build", "Build"),
    "art_hilfe": ("Hilfe", "Help"),
    "strg": ("Strg", "Ctrl"),
    "wechseln_figur": ("Wechseln", "Change"),
    "zuklappen": ("Zuklappen", "Collapse"),
    "details": ("Details", "Details"),
    "figur_wählen": ("Diesen Descendant spielen", "Play this Descendant"),
    "figur_gewählt": ("Dein Descendant", "Your Descendant"),
    "rang": ("Rang {stufe}", "Tier {stufe}"),
    "wert_lp": ("Max. LP", "Max HP"),
    "wert_schild": ("Max. Schild", "Max shield"),
    "wert_mp": ("Max. MP", "Max MP"),
    "wert_ver": ("VER", "DEF"),
    "werte_stufe": ("Werte auf Stufe {stufe}, ohne Module", "Values at level {stufe}, without modules"),
    "fertigkeiten": ("Fertigkeiten", "Skills"),
    "passiv": ("Passiv", "Passive"),
    "eigene_module": ("Module nur für diesen Descendant", "Modules only for this Descendant"),
    "deine_läufe": ("Deine letzten Läufe", "Your recent runs"),
    "kein_figurbuild": ("Für diesen Descendant habe ich keinen belegten Build gefunden.", "I found no sourced build for this Descendant."),
    "suche": ("Descendant suchen", "Search Descendants"),
    "sprecher": ("Sprecher", "Speaker"),
    "gut": ("Gut", "Good"),
    "schlecht": ("Schlecht", "Bad"),
    "bilanz": ("Gute Läufe: {gut} von {zahl}", "Good runs: {gut} of {zahl}"),
    "folge": ("Deine letzten Läufe, der neueste rechts", "Your last runs, the newest on the right"),
    "alle_läufe": ("Alle Läufe", "All runs"),
    "letzte_läufe": ("Deine letzten {zahl} Läufe", "Your last {zahl} runs"),
    "zu_live": ("Zur Seite „Live“", "Go to Live"),
    "gruppe_tipps": ("Tipps im Spiel", "Tips in the game"),
    "gruppe_aussehen": ("Aussehen", "Appearance"),
    "gruppe_daten": ("Deine Daten", "Your data"),
    "gruppe_app": ("Über die App", "About the app"),
    "ausprobieren": ("Ausprobieren", "Try it"),
    "sprache_hilfe": ("Ändert nur die App, nicht das Spiel.", "Only changes the app, not the game."),
    "größe_hilfe": ("Macht alles in der App kleiner oder größer.", "Makes everything in the app smaller or larger."),
    "sichern": ("Automatische Sicherung", "Automatic backup"),
    "sichern_hilfe": ("Einmal am Tag sichert die App Einstellungen, Läufe und Aufnahmen (ohne Videos). Die letzten 14 Sicherungen bleiben.",
                      "Once a day the app backs up settings, runs and recordings (without videos). The last 14 backups are kept."),
    "sichern_jetzt": ("Jetzt sichern", "Back up now"),
    "sichern_fertig": ("Gesichert.", "Backed up."),
    "sicherungen": ("Sicherungen", "Backups"),
    "sicherungen_leer": ("Noch keine Sicherung.", "No backup yet."),
    "ordner_öffnen": ("Ordner öffnen", "Open folder"),
    "zurückholen": ("Zurückholen", "Restore"),
    "wirklich_zurückholen": ("Wirklich zurückholen?", "Really restore?"),
    "zurückholen_fertig": ("Zurückgeholt. Der Stand von eben ist auch gesichert.", "Restored. The state from just now is backed up too."),
    "läufe_zahl": ("Läufe: {zahl}", "Runs: {zahl}"),
    "aufnahmen_zahl": ("Aufnahmen: {zahl}", "Recordings: {zahl}"),
    "läufe_löschen": ("Läufe zurücksetzen", "Reset runs"),
    "läufe_löschen_hilfe": ("Löscht alle Läufe. Die App lernt dann von vorn, welche Karten dir helfen. Vorher legt sie eine Sicherung an.",
                              "Deletes all runs. The app then starts learning from scratch which cards help you. It makes a backup first."),
    "läufe_löschen_fertig": ("Alle Läufe gelöscht. In der neuesten Sicherung sind sie noch da.", "All runs deleted. The newest backup still has them."),
    "zurücksetzen": ("Zurücksetzen", "Reset"),
    "teilen": ("Läufe teilen", "Share runs"),
    "teilen_hilfe": (
        "Schickt deine Läufe und Schadenswerte an den Server der App, für Statistiken und bessere Tipps. Mit dabei sind Datum, "
        "Descendant, Waffenart, Spielweise, Spielmodus, Karten, Loadout, Ergebnis, Dauer und Schaden, dazu die Version der App und "
        "eine zufällige Nummer. Nicht dabei sind dein Name, dein Konto, Uhrzeiten, Bilder und Videos. Solange das Teilen an ist, "
        "verschwindet ein Lauf auch dort, wenn du ihn hier löschst.",
        "Sends your runs and damage values to the app's server, for statistics and better tips. This includes date, Descendant, "
        "weapon type, playstyle, game mode, cards, loadout, result, duration and damage, plus the app's version and a random number. "
        "It does not include your name, your account, times of day, images or videos. While sharing is on, a run you delete here "
        "disappears there too."),
    "teilen_unterwegs": ("Wird übertragen …", "Syncing …"),
    "teilen_da": ("Von dir auf dem Server: {zahl}", "Yours on the server: {zahl}"),
    "teilen_fehler": ("Der Server antwortet gerade nicht. Die App versucht es später noch einmal.",
                      "The server isn't responding right now. The app will try again later."),
    "teilen_löscht": ("Wird gelöscht, sobald der Server antwortet.", "Will be deleted as soon as the server responds."),
    "teilen_löschen": ("Geteilte Läufe löschen", "Delete shared runs"),
    "teilen_löschen_hilfe": ("Löscht alles, was du geteilt hast, vom Server und schaltet das Teilen aus. Auf deinem PC bleibt alles da.",
                             "Deletes everything you shared from the server and turns sharing off. Everything stays on your PC."),
    "teilen_gelöscht": ("Geteilte Läufe vom Server gelöscht.", "Shared runs deleted from the server."),
    "Aus": ("Aus", "Off"),
    "An": ("An", "On"),
    "zählen": ("Als Nutzer mitzählen", "Count me as a user"),
    "online": ("Nutzer online: {zahl}", "Users online: {zahl}"),
    "online_hilfe": ("Die App zeigt, wie viele sie gerade offen haben. Dafür meldet sie sich einmal in der Minute beim Server, mit einer Zufallszahl statt eines Namens. Ist es aus, siehst du die Zahl nicht.",
                     "The app shows how many people have it open right now. For this, it checks in with the server once a minute, using a random number instead of a name. When this is off, you don't see the number."),
    "version": ("Version {version}", "Version {version}"),
    "version_hilfe": ("Builds vom {stand}, Patch {patch}. Werte und Bilder lädt die App selbst von Nexon. Data based on NEXON Open API.",
                      "Builds from {stand}, patch {patch}. The app loads stats and images from Nexon by itself. Data based on NEXON Open API."),
    "update_sucht": ("Ich suche nach Updates …", "Looking for updates …"),
    "update_aktuell": ("Du hast die neueste Version.", "You have the latest version."),
    "update_lädt": ("Version {version} wird geladen: {prozent} %", "Loading version {version}: {prozent}%"),
    "update_bereit": ("Version {version} ist bereit. Sie installiert sich, wenn du die App schließt.",
                      "Version {version} is ready. It installs itself when you close the app."),
    "update_fehler": ("Der Update-Server antwortet gerade nicht. Die App versucht es später noch einmal.",
                      "The update server isn't responding right now. The app will try again later."),
    "update_suchen": ("Nach Updates suchen", "Check for updates"),
    "update_neustart": ("Jetzt neu starten", "Restart now"),
    "update_da": ("Version {version} ist bereit", "Version {version} is ready"),
    "update_da_text": ("Sie installiert sich, wenn du die App schließt. Oder jetzt gleich, das dauert ein paar Sekunden.",
                       "It installs itself when you close the app. Or right now, which takes a few seconds."),
    "neu_titel": ("Neu in Version {version}", "New in version {version}"),
    "neu_text": (
        "„Im Spiel zeigen“: Wähle einen Build, dann stehen im Spiel auf den leeren Plätzen die Namen der Module, auch bei Waffen. Kristallisierte Plätze bekommen ein passendes Modul\n"
        "Gehst du im Spiel mit der Maus auf ein Ancestors-Modul, steht daneben, ob es für deinen Build gut, mittel oder schlecht ist\n"
        "Bei den Builds steht, welche Werte auf dem Ancestors-Modul gut sind\n"
        "Graue Knöpfe und Schalter heben sich besser vom Hintergrund ab",
        "\"Show in game\": pick a build and the empty slots in the game show the module names, for weapons too. Crystallized slots get a module that fits\n"
        "Hover over an Ancestors module in the game to see whether it is good, okay or bad for your build\n"
        "Builds show which stats are good on the Ancestors module\n"
        "Gray buttons and switches stand out better from the background"),
    "bericht": ("Problembericht", "Problem report"),
    "bericht_hilfe": ("Geht etwas nicht? Der Bericht enthält Version, Einstellungen und die letzten Fehler, aber nicht deinen Namen.",
                      "Something not working? The report contains the version, settings and recent errors, but not your name."),
    "bericht_kopieren": ("Kopieren", "Copy"),
    "bericht_kopiert": ("Kopiert. Mit Strg + V fügst du ihn ein.", "Copied. Paste it with Ctrl + V."),
    "art_einstellung": ("Einstellung", "Setting"),
    "spiel_da": ("Spiel erkannt", "Game detected"),
    "nach_figur": ("Nach Descendant", "By Descendant"),
    "nach_figur_hilfe": ("Klick auf eine Zeile, um nur diese Läufe zu sehen.", "Click a row to see only those runs."),
    "gelernt": ("Was die App gelernt hat", "What the app has learned"),
    "gelernt_hilfe": ("So viele Punkte bekommen diese Karten mehr oder weniger: {wer}", "How many points these cards gain or lose: {wer}"),
    "gelernt_leer": ("Für {wer} noch nichts. Dafür braucht es gute und schlechte Läufe mit dieser Auswahl.",
                     "Nothing yet for {wer}. It takes both good and bad runs with this selection."),
    "karten_je_lauf": ("Karten je Lauf", "Cards per run"),
    "verlauf": ("Dein Verlauf", "Your progress"),
    "verlauf_leer": ("Ab drei Aufnahmen mit erkanntem Schaden siehst du hier, ob du besser wirst.",
                     "After three recordings with recognized damage, this shows whether you're getting better."),
    "im_schnitt": ("Schnitt: {wert}", "Average: {wert}"),
    "schaden_bester": ("Bester Schaden", "Best damage"),
    "gute_karten": ("Karten aus deinen guten Läufen", "Cards from your good runs"),
    "gute_karten_leer": ("Ab zwei guten Läufen siehst du hier, welche Karten oft dabei waren.",
                         "After two good runs, this shows which cards were often part of them."),
    "dein_loadout": ("Dein Loadout", "Your loadout"),
    "build_idee": ("Build-Idee", "Build idea"),
    "so_gehts": ("So geht es im Spiel", "How it works in the game"),
    "so_1": ("Auswahl öffnen", "Open a selection"),
    "so_1_text": ("Öffne im Spiel eine Kartenauswahl.", "Open a card selection in the game."),
    "so_2": ("Karte nehmen", "Take the card"),
    "so_2_text": ("Die App sagt dir, welche Karte am besten passt und warum.", "The app tells you which card fits best and why."),
    "so_3": ("Lauf bewerten", "Rate the run"),
    "so_3_text": ("Sag danach, ob er gut oder schlecht war. Daraus lernt die App.",
                  "Say afterwards whether it was good or bad. The app learns from it."),
    "läufe_leer": ("Noch keine Läufe. Drück nach einem Lauf auf der Seite „Live“ auf „Lauf war gut“ oder „Lauf war schlecht“.",
                    "No runs yet. After a run, press \"Good run\" or \"Bad run\" on the Live page."),
    "läufe_hilfe": ("Aus guten und schlechten Läufen lernt die App, welche Karten sie empfiehlt. Mit den Daumen änderst du dein Urteil jederzeit.",
                     "The app learns from good and bad runs which cards to recommend. Use the thumbs to change your verdict at any time."),
    "karten": ("Karten", "Cards"),
    "noch_offen": ("Noch nicht bewertet", "Not rated yet"),
    "ausgabe": ("Tipps", "Tips"),
    "ausgabe_Overlay": ("Rahmen und Schilder direkt über dem Spiel.", "Frames and labels right on top of the game."),
    "ausgabe_Stimme": ("Eine Stimme liest dir den Tipp vor.", "A voice reads the tip to you."),
    "ausgabe_Fenster": ("Tipps stehen nur hier in der App.", "Tips only show up here in the app."),
    "erkennung_Auto": ("Die App schaut im Spiel von selbst nach Karten.", "The app looks for cards in the game by itself."),
    "erkennung_F8": ("Die App schaut nur nach, wenn du F8 drückst.", "The app only looks when you press F8."),
    "größe": ("Größe", "Size"),
    "größe_90": ("Klein", "Small"),
    "größe_100": ("Normal", "Normal"),
    "größe_120": ("Groß", "Large"),
    "größe_140": ("Sehr groß", "Very large"),
    "thema": ("Design", "Design"),
    "Visier": ("Visier", "Reticle"),
    "Premiere": ("Premiere", "Premiere"),
    "Kartentisch": ("Kartentisch", "Card table"),
    "Messgerät": ("Messgerät (hell)", "Gauge (light)"),
    "Anzeigetafel": ("Anzeigetafel", "Scoreboard"),
    "karte_nr": ("Karte {platz}", "Card {platz}"),
    "karte_nimm": ("Nimm Karte {platz}", "Take card {platz}"),
    "optionen": ("Was dir wichtig ist (optional)", "What matters to you (optional)"),
    "optionen_hilfe": ("Jeder Klick auf einen Wert schaltet weiter:", "Each click on a stat moves to the next state:"),
    "aus": ("aus", "off"),
    "alles_aus": ("Alles ausschalten", "Turn everything off"),
    "wichtig": ("wichtig", "important"),
    "egal": ("egal", "doesn't matter"),
    "gruppe_fähigkeiten": ("Wichtige Fähigkeiten", "Skills you rely on"),
    "gruppe_skill": ("Skill-Werte", "Skill stats"),
    "gruppe_waffe": ("Waffen-Werte", "Weapon stats"),
    "gruppe_sonst": ("Überleben und mehr", "Survival and more"),
    "mut": ("Neu würfeln", "Reroll"),
    "Selten": ("Selten", "Rarely"),
    "Normal": ("Normal", "Normal"),
    "Oft": ("Oft", "Often"),
    "Waffe": ("Waffe", "Weapon"),
    "Skill": ("Skill", "Skill"),
    "Overlay": ("Overlay", "Overlay"),
    "Stimme": ("Stimme", "Voice"),
    "Fenster": ("Nur App", "App only"),
    "erkennung": ("Bildschirm lesen", "Read the screen"),
    "Auto": ("Automatisch", "Automatic"),
    "F8": ("Nur mit F8", "Only with F8"),
    "zurückhaltend": ("Am wenigsten macht die App mit „Nur App“ und „Nur mit F8“. Das ist kein Schutz vor einem Bann.",
                       "The app does the least with \"App only\" and \"Only with F8\". This does not protect you from a ban."),
    "aktiv_f8": ("Wartet auf F8", "Waiting for F8"),
    "bereit_f8": ("Alles bereit. Öffne im Spiel eine Kartenauswahl und drück F8.",
                  "All set. Open a card selection in the game and press F8."),
    "stimme": ("Stimme", "Voice"),
    "tempo": ("Tempo", "Speed"),
    "laut": ("Lautstärke", "Volume"),
    "aktiv": ("Wartet auf eine Kartenauswahl", "Waiting for a card selection"),
    "erkannt": ("Auswahl erkannt", "Selection found"),
    "pausiert": ("Pausiert", "Paused"),
    "modus": ("Spielmodus", "Game mode"),
    "tauschen": ("Tausche Karte {platz} von links aus (Taste R): {name}", "Refresh card {platz} from the left (R key): {name}"),
    "behalten": (". Karte {platz} behalten: {name}", ". Keep card {platz}: {name}"),
    "schild_behalten": ("✔ Behalten", "✔ Keep this"),
    "schild_tauschen": ("↻ Diese austauschen", "↻ Refresh this one"),
    "grund_tauschen": ("Noch {würfe} frei", "{würfe} left"),
    "schild_noch": ("↻ Noch {würfe}", "↻ {würfe} left"),
    "seite_schaden": ("Schaden", "Damage"),
    "aufnahme_an": ("Aufnahme starten", "Start recording"),
    "aufnahme_aus": ("Aufnahme beenden", "Stop recording"),
    "wertet_aus": ("Video wird ausgewertet", "Analyzing video"),
    "aufnahme_läuft": ("Aufnahme läuft. Lass am Ende den Ergebnisbildschirm offen und drück F7.",
                        "Recording. At the end, keep the result screen open and press F7."),
    "aufnahme_fertig": ("Aufnahme beendet. Ich suche deinen Schaden im Video.", "Recording stopped. Looking for your damage in the video."),
    "aufnahme_kaputt": ("Die Aufnahme hat nicht geklappt. Sie braucht ffmpeg ab 8.1 und eine AMD-Grafikkarte. {grund}",
                        "Recording failed. It needs ffmpeg 8.1 or newer and an AMD graphics card. {grund}"),
    "kein_ffmpeg": ("Für Aufnahmen fehlt das Programm ffmpeg. Wie du es installierst, steht auf der Seite „Hilfe“.",
                    "Recording needs the program ffmpeg. The Help page explains how to install it."),
    "kein_spiel": ("Das Spiel läuft nicht. Starte es und drück dann F7.", "The game isn't running. Start it, then press F7."),
    "schaden_da": ("Schaden in diesem Lauf: {schaden}", "Damage this run: {schaden}"),
    "schaden_weg": ("Das Video ist gespeichert, aber den Schaden konnte ich nicht sicher lesen.",
                    "The video is saved, but I couldn't read the damage reliably."),
    "nicht_erkannt": ("Nicht erkannt", "Not recognized"),
    "schaden_zahl": ("Schaden vom Ergebnisbildschirm", "Damage from the result screen"),
    "schaden_ziffern": ("Nur Ziffern, zum Beispiel 50829685008", "Digits only, for example 50829685008"),
    "schaden_ändern": ("Schaden ändern", "Change damage"),
    "speichern": ("Speichern", "Save"),
    "video_ansehen": ("Video ansehen", "Watch video"),
    "video_fehlt": ("Dieses Video ist nicht mehr da.", "This video is no longer there."),
    "video_bleibt": ("Das Video bleibt im Ordner.", "The video stays in the folder."),
    "gesamtschaden": ("Gesamtschaden", "Total damage"),
    "pro_minute": ("Pro Minute", "Per minute"),
    "gegen_schnitt": ("Gegen deinen Schnitt", "Compared to your average"),
    "karten_im_lauf": ("Deine Karten im Lauf", "Your cards in this run"),
    "dauer": ("Dauer", "Duration"),
    "vergleich": ("Durchschnitt", "Average"),
    "vergleich_leer": ("Hier gibt es noch keinen Lauf mit erkanntem Schaden.", "No run with recognized damage here yet."),
    "figur": ("Descendant", "Descendant"),
    "waffe_kurz": ("Waffe", "Weapon"),
    "bester": ("bester", "best"),
    "ein_lauf": ("Lauf", "run"),
    "viele_läufe": ("Läufe", "runs"),
    "aufnahmen": ("Alle Aufnahmen", "All recordings"),
    "ordner": ("Videos öffnen", "Open videos"),
    "schaden_leer": ("Noch keine Aufnahme. Drück im Spiel F7, spiel deinen Lauf, lass den Ergebnisbildschirm ein paar Sekunden "
                     "offen und drück noch einmal F7.",
                     "No recordings yet. Press F7 in the game, play your run, keep the result screen open for a few seconds "
                     "and press F7 again."),
    "taste_f7": ("Aufnahme", "Record"),
    "taste_f8": ("Jetzt bewerten", "Rate now"),
    "taste_f9": ("Spielweise wechseln", "Switch playstyle"),
    "taste_f10": ("Andere Karte genommen", "Took another card"),
    "wählen": ("Bitte wählen", "Please choose"),
    "schritt_held": ("Schritt 1 von 3: Wähle deinen Descendant.", "Step 1 of 3: Choose your Descendant."),
    "schritt_waffe": ("Schritt 2 von 3: Wähle deine Hauptwaffe.", "Step 2 of 3: Choose your main weapon."),
    "schritt_spiel": ("Schritt 3 von 3: Starte das Spiel.", "Step 3 of 3: Start the game."),
    "bereit": ("Alles bereit. Öffne im Spiel eine Kartenauswahl.", "All set. Open a card selection in the game."),
    "bereit_pause": ("Pausiert. Drück auf „Weiter“, dann achte ich wieder auf Karten.",
                     "Paused. Press \"Resume\" and I'll look for cards again."),
    "verstanden": ("Verstanden", "Got it"),
    "wechseln": ("Zu „{build}“ wechseln (F9)", "Switch to \"{build}\" (F9)"),
    "waffe_ändern": ("Auf der Seite „Build“ ändern", "Change on the Build page"),
    "build_Waffe": ("Karten, die Schusswaffen stärken, bekommen mehr Punkte.", "Cards that boost firearms get more points."),
    "build_Skill": ("Karten, die Fertigkeiten stärken, bekommen mehr Punkte.", "Cards that boost skills get more points."),
    "auswählen": ("Auswählen", "Choose"),
    "spiel_fehlt": ("Spiel nicht gefunden", "Game not found"),
    "rückgängig": ("Rückgängig", "Undo"),
    "lauf_gespeichert": ("Lauf gespeichert. Die nächste Karte beginnt einen neuen Lauf.",
                         "Run saved. The next card starts a new run."),
    "mut_Selten": ("Nimmt meist die beste Karte und würfelt nur, wenn nichts Brauchbares dabei ist.",
                   "Mostly takes the best card and only rerolls when nothing useful is there."),
    "mut_Normal": ("Würfelt auch bei mittelmäßigen Karten neu.", "Also rerolls when the cards are just average."),
    "mut_Oft": ("Würfelt selbst bei guten Karten weiter, um eine noch bessere zu finden.",
                "Keeps rerolling even good cards to find a better one."),
    "probe": ("Overlay testen", "Test overlay"),
    "stimmprobe": ("Stimme testen", "Test voice"),
    "stimme_lädt": ("{name} wird geladen: {prozent} % von {mb} MB. Danach stellt die App von selbst um.",
                     "Loading {name}: {prozent}% of {mb} MB. The app switches over by itself afterwards."),
    "stimme_fehler": ("Die Stimme ließ sich nicht laden. ({fehler})", "The voice could not be loaded. ({fehler})"),
    "probe_hilfe": ("Zeigt 4 Sekunden lang, wie die Tipps im Spiel aussehen.", "Shows for 4 seconds what the tips look like in the game."),
    "pause": ("Pause", "Pause"),
    "weiter": ("Weiter", "Resume"),
    "nimm": ("Nimm Karte {platz} von links: {name}", "Take card {platz} from the left: {name}"),
    "würfeln": ("Neu würfeln, noch {würfe} übrig. Sonst Karte {platz} von links: {name}",
                 "Reroll, {würfe} left. Otherwise card {platz} from the left: {name}"),
    "zocken": ("Neu würfeln, noch {würfe} übrig. Da ist mehr drin als Karte {platz} von links: {name}",
               "Reroll, {würfe} left. You can do better than card {platz} from the left: {name}"),
    "notfalls": ("Keine gute Karte. Am wenigsten schlecht ist Karte {platz} von links: {name}",
                 "No good card. The least bad is card {platz} from the left: {name}"),
    "schild_nimm": ("✔ Nimm diese", "✔ Take this"),
    "schild_notfalls": ("⚠ Am wenigsten schlecht", "⚠ Least bad"),
    "schild_schlecht": ("✖ Nicht nehmen", "✖ Don't take"),
    "schild_würfeln": ("↻ Neu würfeln (noch {würfe})", "↻ Reroll ({würfe} left)"),
    "grund_gut": ("Gut: {was}", "Good: {was}"),
    "grund_beste": ("Beste Karte für {build}", "Best card for {build}"),
    "grund_schwach": ("Nichts Gutes dabei", "Nothing good here"),
    "grund_zocken": ("Karte {platz} geht, aber da ist mehr drin", "Card {platz} is okay, but try for better"),
    "ohne_wahl": ("Ungenau: Seite „Build“ ausfüllen", "Not exact: fill in the Build page"),
    "ocr_kaputt": ("Die Texterkennung antwortet nicht. Ich versuche es in 30 Sekunden wieder. ({fehler})",
                   "Text recognition isn't responding. I'll try again in 30 seconds. ({fehler})"),
    "keine_auswahl": ("Keine Kartenauswahl offen. Öffne sie im Spiel und drück F8.",
                      "No card selection is open. Open it in the game and press F8."),
    "lauf": ("Dieser Lauf", "This run"),
    "lauf_leer": ("Gewählte Karten erscheinen hier. Sag nach dem Lauf, ob er gut oder schlecht war: Daraus lernt die App.",
                  "Cards you pick show up here. After the run, say whether it was good or bad: the app learns from it."),
    "lauf_hilfe": ("Falsche Karte dabei? Klick sie an, um sie zu entfernen. Sag nach dem Lauf, ob er gut oder schlecht war: Daraus lernt die App.",
                   "Is a card wrong? Click it to remove it. After the run, say whether it was good or bad: the app learns from it."),
    "lauf_frage": ("Der Lauf ist vorbei. War er gut oder schlecht?", "The run is over. Was it good or bad?"),
    "lauf_frage_tasten": ("Wie war der Lauf? Drück F9 für gut oder F10 für schlecht. Du kannst auch später in der App antworten.",
                          "How was the run? Press F9 for good or F10 for bad. You can also answer later in the app."),
    "frage_titel": ("War der Lauf gut?", "Was the run good?"),
    "ja": ("Ja", "Yes"),
    "nein": ("Nein", "No"),
    "lauf_war_gut": ("Gespeichert: Der Lauf war gut.", "Saved: the run was good."),
    "lauf_war_schlecht": ("Gespeichert: Der Lauf war schlecht.", "Saved: the run was bad."),
    "effekte": ("Effekt-Timer", "Effect timers"),
    "effekte_hilfe": ("Zeigt dir im Spiel groß an, wann ein Effekt endet.", "Shows you large in the game when an effect ends."),
    "seite_effekte": ("Timer", "Timers"),
    "effekte_schritt_1": ("Spielen", "Play"),
    "effekte_schritt_1_text": ("Lass die App offen und spiel kurz. Deine Effekte kommen von selbst hierher.",
                               "Keep the app open and play a little. Your effects show up here by themselves."),
    "effekte_schritt_2": ("Aussuchen", "Pick"),
    "effekte_schritt_2_text": ("Klick die Effekte an, die du im Blick behalten willst.", "Click the effects you want to keep an eye on."),
    "effekte_schritt_3": ("Hinschieben", "Place"),
    "effekte_schritt_3_text": ("Zieh sie auf dem kleinen Bildschirm dorthin, wo sie im Spiel stehen sollen.",
                               "Drag them on the small screen to where they should be in the game."),
    "effekte_keiner": ("Klick unten einen Effekt an, dann erscheint er hier.", "Click an effect below and it appears here."),
    "effekte_wahl": ("Klick auf einen Effekt, um ihn im Spiel zu zeigen oder wieder auszublenden.",
                     "Click an effect to show it in the game or hide it again."),
    "effekte_zurück": ("Gelöschte zurückholen ({zahl})", "Restore deleted ({zahl})"),
    "effekt_löschen": ("{name} löschen", "Delete {name}"),
    "effekte_f8": ("Die Timer brauchen die automatische Erkennung. In den Einstellungen steht sie auf „Nur mit F8“.",
                   "The timers need automatic detection. In the settings it is set to \"Only with F8\"."),
    "effekte_alle": ("Deine Effekte", "Your effects"),
    "effekt": ("Effekt", "Effect"),
    "effekt_ohne": ("Effekt {nummer}", "Effect {nummer}"),
    "effekt_dauer": ("{zahl} s", "{zahl} s"),
    "effekt_lernt": ("Dauer noch unbekannt", "Duration not known yet"),
    "effekt_ziehen": ("Ziehen oder mit den Pfeiltasten verschieben", "Drag, or move with the arrow keys"),
    "effekt_größe": ("Größe", "Size"),
    "effekt_warnen": ("Warnen ab", "Warn from"),
    "effekt_aus": ("Nicht mehr anzeigen", "Stop showing"),
    "name": ("Name", "Name"),
    "zone_karte": ("Karte", "Map"), "zone_symbole": ("Symbole", "Icons"), "zone_skills": ("Skills", "Skills"),
    "zone_waffen": ("Waffen", "Weapons"), "zone_auftrag": ("Fortschritt", "Progress"),
    "fertig_titel": ("Wie war der Lauf?", "How was the run?"),
    "fertig_karten": ("{zahl} Karten", "{zahl} cards"),
    "fertig_mehr": ("Danach noch offen: {zahl}", "Still open after this: {zahl}"),
    "fertig_weg": ("Nicht werten", "Don't count"),
    "lauf_gut": ("Lauf war gut", "Good run"),
    "lauf_schlecht": ("Lauf war schlecht", "Bad run"),
    "gemerkt": ("Gemerkt: {name}. Falsche Karte? Drück F10.", "Noted: {name}. Wrong card? Press F10."),
    "knapp": (", aber knapp", ", but it's close"),
    "punkte": ("Punkte: {punkte:g}", "Points: {punkte:g}"),
    "schwächt": ("Nachteil: {was}", "Drawback: {was}"),
    "nicht_vorn": ("Das Spiel ist nicht im Vordergrund. Wechsle ins Spiel und drück F8.",
                   "The game is not in the foreground. Switch to the game and press F8."),
    "keine_karten": ("Karten nicht lesbar. Drück F8 für einen neuen Versuch.", "Can't read the cards. Press F8 to try again."),
    "belegt": ("Schon belegt: {taste}. Beende das Programm, das die Taste benutzt, und starte die App neu.",
               "Already taken: {taste}. Close the program that uses the key and restart the app."),
    "kein_bild": ("Das Bildschirmfoto hat nicht geklappt.", "The screenshot failed."),
    "stimme_kaputt": ("Die Stimme geht nicht, Tipps kommen als Overlay. ({fehler})",
                      "The voice does not work, tips are shown as overlay. ({fehler})"),
    "nicht_gespeichert": ("Speichern hat nicht geklappt: {fehler}", "Saving failed: {fehler}"),
    "patzer": ("Da ging etwas schief. Die App macht weiter. Passiert es öfter, kopier unter „Einstellungen“ den Problembericht.",
               "Something went wrong. The app keeps running. If it happens often, copy the problem report under \"Settings\"."),
    "wahl_kaputt": ("Die Einstellungen waren beschädigt. Hol sie unter „Einstellungen“ aus einer Sicherung zurück oder wähle neu. Die alte Datei heißt jetzt {datei}.",
                    "The settings were damaged. Restore them from a backup under \"Settings\" or choose again. The old file is now called {datei}."),
    "läufe_kaputt": ("{datei}: {zahl} unlesbare Zeile(n) übersprungen.", "{datei}: skipped {zahl} unreadable line(s)."),
    "hilfe_start": ("Wie lege ich los?", "How do I get started?"),
    "hilfe_start_text": (
        "1. Wähle auf der Seite „Build“ deinen Descendant und deine Hauptwaffe.\n"
        "2. Starte das Spiel im randlosen Fenstermodus, sonst siehst du die Tipps vielleicht nicht.\n"
        "3. Öffne im Spiel eine Kartenauswahl. Der Tipp kommt von selbst, mit „Nur mit F8“ erst auf Tastendruck.",
        "1. On the Build page, choose your Descendant and main weapon.\n"
        "2. Start the game in borderless window mode, otherwise you may not see the tips.\n"
        "3. Open a card selection in the game. The tip appears by itself, or when you press F8 if you chose \"Only with F8\"."),
    "hilfe_farben": ("Was bedeuten die Farben im Spiel?", "What do the colors in the game mean?"),
    "hilfe_farben_text": (
        "Grün: Nimm diese Karte.\n"
        "Gelb um einen Knopf: Würfle neu oder tausche diese Karte aus.\n"
        "Gelb um eine ganze Karte: Es ist keine gute dabei. Diese ist am wenigsten schlecht.\n"
        "Rot: Nicht nehmen. Der Grund steht auf dem Schild.",
        "Green: Take this card.\n"
        "Yellow around a button: Reroll, or refresh this card.\n"
        "Yellow around a whole card: There is no good card. This one is the least bad.\n"
        "Red: Don't take it. The label says why."),
    "hilfe_kein_tipp": ("Es kommt kein Tipp. Was kann ich tun?", "No tip shows up. What can I do?"),
    "hilfe_kein_tipp_text": (
        "• Drück im Spiel F8, während die Kartenauswahl offen ist. Auf der Seite „Live“ steht dann, woran es liegt.\n"
        "• Stell das Spiel auf randloses Fenster und auf Englisch. Nur damit ist das Lesen der Karten sicher geprüft.\n"
        "• Achte darauf, dass nichts über den Karten liegt und die App nicht pausiert ist.",
        "• Press F8 in the game while the card selection is open. The Live page then says what is wrong.\n"
        "• Set the game to borderless window and to English. Reading the cards is only tested that way.\n"
        "• Make sure nothing covers the cards and the app is not paused."),
    "hilfe_falsch": ("Die App hat sich eine falsche Karte gemerkt", "The app noted the wrong card"),
    "hilfe_falsch_text": (
        "Drück im Spiel F10, bis die richtige Karte genannt wird. Oder klick auf der Seite „Live“ unter „Dieser Lauf“ auf die "
        "falsche Karte und entferne sie.",
        "Press F10 in the game until the right card is named. Or click the wrong card under \"This run\" on the Live page and "
        "remove it."),
    "hilfe_lauf": ("Was bringen „Lauf war gut“ und „Lauf war schlecht“?", "What do \"Good run\" and \"Bad run\" do?"),
    "hilfe_lauf_text": (
        "Zeigt das Spiel „Mission Complete“, merkt die App, dass der Lauf vorbei ist, und fragt dich, wie er war. Drück dann F9 für gut "
        "oder F10 für schlecht, oder antworte später auf der Seite „Live“. Die nächste Runde zählt schon als neuer Lauf.\n"
        "Du kannst einen Lauf auch selbst beenden. Sobald es für denselben Descendant und dieselbe Spielweise gute und "
        "schlechte Läufe gibt, zählen deren Karten mehr oder weniger.\n"
        "Verklickt? Auf der Seite „Läufe“ kannst du das Urteil ändern oder den Lauf löschen.",
        "When the game shows \"Mission Complete\", the app notices that the run is over and asks how it was. Press F9 for good or F10 "
        "for bad, or answer later on the Live page. What you play next already counts as a new run.\n"
        "You can also end a run yourself. Once there are good and bad runs for the same Descendant and playstyle, "
        "their cards count more or less.\n"
        "Wrong click? On the Runs page you can change the verdict or delete the run."),
    "hilfe_punkte": ("Wie entstehen die Punkte?", "Where do the points come from?"),
    "hilfe_punkte_text": (
        "Eine Karte bekommt Punkte, wenn sie zu deinem Descendant, deiner Hauptwaffe, deiner Spielweise und den schon gewählten "
        "Karten passt. Was du unter „Was dir wichtig ist“ markierst, zählt mehr. Nachteile kosten Punkte. Je voller der Ring, "
        "desto besser die Karte.",
        "A card gets points when it fits your Descendant, main weapon, playstyle and the cards you already picked. What you mark "
        "under \"What matters to you\" counts more. Drawbacks cost points. The fuller the ring, the better the card."),
    "hilfe_schaden": ("Wie messe ich meinen Schaden?", "How do I measure my damage?"),
    "hilfe_schaden_text": (
        "Drück im Spiel F7, spiel deinen Lauf, lass den Ergebnisbildschirm ein paar Sekunden offen und drück noch einmal F7. Die "
        "App liest den Schaden aus dem Video. Steht dort „Nicht erkannt“, sieh im Video nach und trag die Zahl auf der Seite "
        "„Schaden“ selbst ein.\n\n"
        "Dafür braucht der PC eine AMD-Grafikkarte und das Programm ffmpeg ab Version 8.1. So installierst du es: Öffne das "
        "Startmenü, tippe „Terminal“ und drück Enter. Tippe dann winget install Gyan.FFmpeg und drück wieder Enter. Danach die "
        "App neu starten.",
        "Press F7 in the game, play your run, keep the result screen open for a few seconds and press F7 again. The app reads "
        "the damage from the video. If it says \"Not recognized\", check the video and enter the number yourself on the Damage "
        "page.\n\n"
        "Your PC needs an AMD graphics card and the program ffmpeg, version 8.1 or newer. To install it, open the Start menu, "
        "type \"Terminal\" and press Enter. Then type winget install Gyan.FFmpeg and press Enter again. Restart the app "
        "afterwards."),
    "hilfe_timer": ("Wie funktionieren die Timer?", "How do the timers work?"),
    "hilfe_timer_text": (
        "Auf der Seite „Timer“ suchst du dir Effekte aus, die im Spiel groß mit den Sekunden bis zum Ende stehen sollen.\n"
        "Nur ein Balken, keine Sekunden? Die App muss den Effekt erst ein paar Mal ablaufen sehen, um seine Dauer zu messen.\n"
        "Leg die Kacheln nicht über die kleinen Symbole links unter der Bildmitte: Dort liest die App die Effekte ab.\n"
        "Gelöschte Effekte bleiben weg, bis du sie zurückholst.",
        "On the Timers page you pick effects that should be shown large in the game, with the seconds until they end.\n"
        "Only a bar, no seconds? The app has to see the effect run out a few times first to measure how long it lasts.\n"
        "Do not put the tiles over the small icons left below the middle of the screen: that is where the app reads the effects.\n"
        "Deleted effects stay away until you restore them."),
    "hilfe_tasten": ("Welche Tasten gibt es?", "Which keys are there?"),
    "hilfe_tasten_text": (
        "F7: Aufnahme starten und beenden\nF8: Karten jetzt bewerten\nF9: Spielweise wechseln\nF10: Andere Karte genommen\nNach einem Lauf, solange die Frage da steht: F9 = gut, F10 = schlecht\n"
        "Strg + K: Alles durchsuchen\n/ oder Strg + F: Auf der Seite suchen\nEsc oder Alt + Pfeil links: Zurück\n\n"
        "F7 bis F10 gelten nur, wenn das Spiel oder die App vorn ist.",
        "F7: Start and stop recording\nF8: Rate the cards now\nF9: Switch playstyle\nF10: Took another card\nAfter a run, while the question is shown: F9 = good, F10 = bad\n"
        "Ctrl + K: Search everything\n/ or Ctrl + F: Search this page\nEsc or Alt + Left arrow: Back\n\n"
        "F7 to F10 only work while the game or the app is in front."),
    "risiko": ("Noch nicht von Nexon freigegeben", "Not approved by Nexon yet"),
    "risiko_text": (
        "Der Support von Nexon hat die App bisher weder freigegeben noch bestätigt. Niemand kann garantieren, dass sie gegen keine "
        "Regel verstößt. Im schlimmsten Fall wird dein Konto gebannt. Bis zu einer Freigabe nutzt du die App auf eigenes Risiko, "
        "am besten nur ab und zu und nicht dauerhaft.",
        "Nexon support has neither approved nor confirmed the app so far. Nobody can guarantee that it does not break any rules. "
        "In the worst case, your account gets banned. Until it is approved, you use the app at your own risk, and it is best to "
        "use it only now and then, not all the time."),
    "hilfe_bann": ("Kann ich dafür gebannt werden?", "Can I get banned for this?"),
    "hilfe_bann_text": (
        "Das kann dir hier niemand sicher sagen. Der Support von Nexon hat die App bisher weder freigegeben noch bestätigt. Nexon "
        "bestraft „unauthorized programs“ mit einem dauerhaften Bann und erklärt nicht genau, was dazu zählt. Die App liest nur "
        "den Bildschirm und greift nicht auf das Spiel zu, aber eine Garantie ist das nicht.\n"
        "Bis zu einer Freigabe nutzt du die App auf eigenes Risiko. Nutze sie so lange am besten nur ab und zu und nicht dauerhaft.\n"
        "Am wenigsten macht die App mit „Nur App“ und „Nur mit F8“ unter „Einstellungen“. Vor einem Bann schützt auch das nicht.",
        "Nobody here can say for sure. Nexon support has neither approved nor confirmed the app so far. Nexon punishes "
        "\"unauthorized programs\" with a permanent ban and does not say exactly what counts. The app only reads the screen and "
        "does not access the game, but that is no guarantee.\n"
        "Until it is approved, you use the app at your own risk. Until then, it is best to use it only now and then, not all the time.\n"
        "The app does the least with \"App only\" and \"Only with F8\" under \"Settings\". That does not protect you from a ban "
        "either."),
}
if not WINDOWS:  # nur dort, wo es unter Linux anders ist
    TEXTE["aufnahme_kaputt"] = ("Die Aufnahme hat nicht geklappt. {grund}", "Recording failed. {grund}")
    TEXTE["hilfe_schaden_text"] = tuple(re.sub(r"(Dafür braucht der PC|Your PC needs an AMD).*", neu, alt, flags=re.DOTALL) for alt, neu in zip(TEXTE["hilfe_schaden_text"], (
        "Dafür braucht der PC das Programm ffmpeg. Du bekommst es über die Paketverwaltung deines Linux. Danach die App neu starten.",
        "Your PC needs the program ffmpeg. You get it from the package manager of your Linux. Restart the app afterwards.")))
STIMMEN_EN = {"Heart": "Heart (US, female)", "Bella": "Bella (US, female)", "Nicole": "Nicole (US, female)",
              "LJSpeech": "LJSpeech (US, female)", "Emma": "Emma (UK, female)", "Michael": "Michael (US, male)",
              "Fenrir": "Fenrir (US, male)", "Puck": "Puck (US, male)", "George": "George (UK, male)"}


class OcrFehler(RuntimeError):
    """Die Texterkennung ging auch nach einem Neustart nicht."""


# Nur das englische Spiel ist geprüft, die deutschen Wörter sind geraten
ENDE = re.compile(r"\bmission\s*(?:complete|failed|abgeschlossen|fehlgeschlagen|gescheitert)|restart\s*mission|view\s*result|mission\s+neu\s*starten"
                  r"|mission\s*(?:successful|erfolgreich)|zone\s*\d+\s*(?:complete|abgeschlossen)",
                  re.IGNORECASE)


class Texterkennung:
    """Hält ocr.ps1 offen, damit nicht jedes Bild eine neue PowerShell startet."""
    FRIST = 20  # Sekunden für ein Bild, samt Start der PowerShell

    def __init__(self, nebenher=False):
        self.vorrang = subprocess.BELOW_NORMAL_PRIORITY_CLASS if nebenher else 0
        self.starten()

    def starten(self):
        self.prozess = subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ORDNER / "ocr.ps1")] if WINDOWS
            else [sys.executable, str(ORDNER / "ocr_linux.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW | self.vorrang)

    def lesen(self, bild):
        puffer = io.BytesIO()
        bild.convert("RGB").save(puffer, "JPEG", quality=95, subsampling=0)  # volle Farbe, sonst verschwimmt die grüne Schrift
        zeile = base64.b64encode(puffer.getvalue()) + b"\n"
        try:
            return self.anfragen(zeile)
        except (OSError, RuntimeError):  # abgestürzt oder hängt: einmal neu starten, dann erst aufgeben
            self.schließen()
            try:
                self.starten()
                return self.anfragen(zeile)
            except (OSError, RuntimeError) as fehler:
                keine_sprache = self.prozess.poll() == 3  # siehe ocr.ps1
                raise OcrFehler("Windows: keine Sprache mit Texterkennung / no OCR language" if keine_sprache else fehler) from fehler

    def anfragen(self, zeile):
        wache = threading.Timer(self.FRIST, self.prozess.kill)  # beendet auch ein hängendes readline
        wache.start()
        try:
            self.prozess.stdin.write(zeile)
            self.prozess.stdin.flush()
            antwort = self.prozess.stdout.readline()
        finally:
            wache.cancel()
        if not antwort.endswith(b"\n"):
            raise RuntimeError("Die Texterkennung ist abgestürzt oder antwortet nicht.")
        return json.loads(antwort)

    def schließen(self):
        try:
            self.prozess.stdin.close()
            self.prozess.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            self.prozess.kill()


PIPER_NETZ = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0"
KOKORO_NETZ = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"


class Stimme:
    """Spricht mit den Stimmen aus stimmen/ in einem eigenen Thread, damit das Fenster nicht stockt."""
    PIPER = {"Thorsten": "de_DE-thorsten-high.onnx", "LJSpeech": "en_US-ljspeech-high.onnx"}
    KOKORO = {"Heart": "af_heart", "Bella": "af_bella", "Nicole": "af_nicole", "Emma": "bf_emma",
              "Michael": "am_michael", "Fenrir": "am_fenrir", "Puck": "am_puck", "George": "bm_george"}
    # Zu groß für den Installer. Datei in stimmen/, Adresse, Größe, Prüfsumme
    DATEIEN = {
        "Thorsten": [("de_DE-thorsten-high.onnx", f"{PIPER_NETZ}/de/de_DE/thorsten/high/de_DE-thorsten-high.onnx", 113895201,
                      "9df1c43c61149ef9b39e618e2b861fbe41e1fcea9390b2dac62e8761573ea4f1"),
                     ("de_DE-thorsten-high.onnx.json", f"{PIPER_NETZ}/de/de_DE/thorsten/high/de_DE-thorsten-high.onnx.json", 4875,
                      "6de734444e4c3f9e33b7ebe2746dbc19b71e85f613e79c65acf623200b99a76a")],
        "LJSpeech": [("en_US-ljspeech-high.onnx", f"{PIPER_NETZ}/en/en_US/ljspeech/high/en_US-ljspeech-high.onnx", 114199011,
                      "5d4f08ba6a2a48c44592eed3ce56bf85e9de3dd4e20df90541ae68a8310c029a"),
                     ("en_US-ljspeech-high.onnx.json", f"{PIPER_NETZ}/en/en_US/ljspeech/high/en_US-ljspeech-high.onnx.json", 4970,
                      "7e1f4634af596d83cca997fb7a931ba80b70f8a316a2655ee69c55365e0ace14")],
        "Kokoro": [("kokoro/kokoro-v1.0.onnx", f"{KOKORO_NETZ}/kokoro-v1.0.onnx", 325532387,
                    "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5"),
                   ("kokoro/voices-v1.0.bin", f"{KOKORO_NETZ}/voices-v1.0.bin", 28214398,
                    "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d")]}

    def __init__(self):
        self.aufträge, self.fehler = queue.SimpleQueue(), queue.SimpleQueue()
        self.geladen = {}
        threading.Thread(target=self.arbeiten, daemon=True).start()

    def fehlt(self, name):
        """Die Dateien, die noch nicht auf dem PC sind."""
        return [d for d in self.DATEIEN["Kokoro" if name in self.KOKORO else name] if not (STIMMEN / d[0]).exists()]

    def sprechen(self, name, text="", tempo=1, laut=1):
        """Ein neuer Tipp unterbricht den alten. Ohne Text wird die Stimme nur vorgeladen."""
        self.aufträge.put((name, text, tempo, laut))

    def arbeiten(self):
        while True:
            name, text, tempo, laut = self.aufträge.get()
            while not self.aufträge.empty():  # Überholtes nicht mehr vorlesen
                name, neu, tempo, laut = self.aufträge.get()
                text = neu or text
            try:
                self.laden(name)
                if text:
                    ton = self.erzeugen(name, text, tempo, laut)
                    winsound.PlaySound(None, 0)  # gibt auch die Datei wieder frei
                    datei = STIMMEN / "tipp.wav"
                    datei.write_bytes(ton)
                    winsound.PlaySound(str(datei), winsound.SND_FILENAME | winsound.SND_ASYNC)
            except Exception as fehler:
                self.fehler.put(fehler)

    def laden(self, name):
        modell = "Kokoro" if name in self.KOKORO else name  # alle Kokoro-Stimmen teilen sich ein Modell
        if modell not in self.geladen:
            if modell == "Kokoro":  # Importe erst hier: Sie dauern, und meist wird nur eins von beiden gebraucht
                from kokoro_onnx import Kokoro
                ordner = STIMMEN / "kokoro"
                self.geladen[modell] = Kokoro(str(ordner / "kokoro-v1.0.onnx"), str(ordner / "voices-v1.0.bin"))
            else:
                from piper_tts import PiperVoice
                self.geladen[modell] = PiperVoice.load(STIMMEN / self.PIPER[name])
            self.erzeugen(name, "Test")  # der erste Satz dauert sonst viel länger
        return self.geladen[modell]

    def erzeugen(self, name, text, tempo=1, laut=1):
        stimme, puffer = self.laden(name), io.BytesIO()
        with wave.open(puffer, "wb") as ton:
            if name in self.KOKORO:
                kennung = self.KOKORO[name]
                werte, rate = stimme.create(text, voice=kennung, speed=tempo,
                                            lang="en-gb" if kennung[0] == "b" else "en-us")
                ton.setnchannels(1)
                ton.setsampwidth(2)
                ton.setframerate(rate)  # auf volle Lautstärke gebracht wie bei Piper
                ton.writeframes((werte / max(abs(werte).max(), 0.01) * laut * 32767).astype("<i2").tobytes())
            else:
                from piper_tts import SynthesisConfig
                stimme.synthesize_wav(text, ton, SynthesisConfig(
                    length_scale=stimme.config.length_scale / tempo, volume=laut))
        return puffer.getvalue()


def ist_name(bild, zeile):
    """Kartennamen sind in der Farbe der Seltenheit geschrieben, Beschreibungen weiß mit grünen Zahlen."""
    teil = bild.crop([round(zeile[k]) for k in ("links", "oben", "rechts", "unten")])
    schrift = [(r, g, b) for _, (r, g, b) in teil.getcolors(teil.width * teil.height) or () if max(r, g, b) > 150]
    bunt = sum(min(f) < 0.7 * max(f) and f[1] < max(f) for f in schrift)
    return bunt > 0.6 * len(schrift) > 0


KLAMMERN = ("General Rounds", "Impact Rounds", "Special Rounds", "High-Power Rounds", "Critical Hit", "No Critical Hit", "Multi-Hit",
            "Firearm and Explosive ATK", "Power", "Critical", "Non-Attribute", "Fire", "Chill", "Electric", "Toxic")


def ganzer_name(name):
    """Ergänzt eine abgeschnittene oder verlesene Klammer: "Better Insight (General" oder "Annihilation Bullet (Multi- Hit)"."""
    name = re.sub(r"(?i)\bmu\s?[il]\s?ti\s*-\s*", "Multi-", name).replace("Tri gger", "Trigger")
    teile = re.fullmatch(r"([^()]+?)\s*\(([^()]{2,})\)?", name)
    if not teile:
        return name
    vorn, innen = teile[1], teile[2].strip()
    if name == "Annihilation Bullet (Critical":  # nur bei den Fähigkeiten gibt es auch "(Critical)"
        innen = "Critical Hit"
    passend = [innen] if innen in KLAMMERN else [k for k in KLAMMERN if re.match(re.escape(innen) + r"(?:\b|(?<=-))", k) and not k.startswith(innen + "-")]
    passend = passend if len(passend) == 1 else difflib.get_close_matches(innen, KLAMMERN, 1, 0.8)
    return f"{vorn} ({passend[0]})" if passend else name


def blöcke(zeilen, höhe):
    """Fasst Textzeilen, die untereinander stehen, zu Blöcken zusammen (eine Karte = ein Block)."""
    fertig, lücke = [], höhe * 0.035  # Wörter einer Zeile liest Windows manchmal getrennt
    for z in sorted(zeilen, key=lambda z: z["oben"]):
        for b in fertig:
            if (z["links"] < b["rechts"] + lücke and z["rechts"] > b["links"] - lücke
                    and z["oben"] - b["unten"] < höhe * 0.07):
                if abs(z["oben"] - b["zeile"]["oben"]) < höhe * 0.008:  # dieselbe Zeile, von links nach rechts
                    links_davon = z["links"] < b["zeile"]["links"]
                    b["texte"][-1] = " ".join((z["text"], b["texte"][-1]) if links_davon else (b["texte"][-1], z["text"]))
                elif z.get("name") and b["zeile"].get("name"):  # langer Name über mehrere Zeilen
                    b["texte"][-1] += ("" if b["texte"][-1].endswith("-") else " ") + z["text"]
                else:
                    b["texte"].append(z["text"])
                b["zeile"] = z
                b["links"], b["rechts"] = min(b["links"], z["links"]), max(b["rechts"], z["rechts"])
                b["unten"] = max(b["unten"], z["unten"])
                break
        else:
            fertig.append({**{k: z[k] for k in ("links", "rechts", "oben", "unten")}, "texte": [z["text"]],
                           "zeile": z})
    return fertig


def passung(text, eigene, stil):
    """Karten für ein Element, eine Munition usw.: 3 = passt zu Auswahl und Build, -9 = bringt dem Spieler nichts."""
    # Die Module "Fire Master", "Fusion Master" usw. stärken zusätzlich jede Fertigkeit, auch die fremder Elemente.
    fremd = 0 if re.search("base skill power|basis-fertigkeitsstärke", text, re.IGNORECASE) else -9
    nahkampf = re.search("melee|nahkampf", text, re.IGNORECASE) and not re.search("firearm|schusswaffen", text, re.IGNORECASE)
    gruppen = [MUNITION, WAFFENARTEN]
    if re.search("skill|fertigkeit", text, re.IGNORECASE):
        gruppen += [ELEMENTE, TYPEN]
    punkte = 0
    for gruppe in gruppen:
        genannt = {name for name, muster in gruppe.items() if re.search(muster, text, re.IGNORECASE)}
        if genannt and eigene & set(gruppe):  # ohne Auswahl des Spielers zählt die Gruppe nicht
            waffe = gruppe is MUNITION or gruppe is WAFFENARTEN
            if not genannt & eigene or waffe and nahkampf:
                punkte += -9 if waffe else fremd
            elif waffe == (stil == "waffe"):
                punkte += 3
    return punkte


def liste_laden():
    """Kartenpunkte: karten.json von Hand, dazu die Schätzwerte aus karten_module.json."""
    def laden(name):
        try:
            return json.loads((ORDNER / name).read_text(encoding="utf-8"))
        except ValueError as fehler:
            raise ValueError(f"{name} ist beschädigt: {fehler}") from fehler
    return laden("karten.json") | {"module": laden("karten_module.json")["namen"]}


@functools.lru_cache(1000)  # dieselben Karten werden bei offener Auswahl mehrmals pro Sekunde gelesen
def ähnlich(text, namen):
    """Der Name aus namen, der text bis auf kleine Lesefehler entspricht, sonst None."""
    def falten(name):  # was Windows leicht verwechselt, gilt als gleich
        return name.lower().replace("rn", "m").replace("i", "l")
    klein = {falten(n): n for n in namen}
    treffer = difflib.get_close_matches(falten(text), klein, 1, 0.85)
    # "Piercing Support Ammo" ist nicht "Multi-Piercing Support Ammo": Ein ganzes Wort mehr ist kein Lesefehler
    return klein[treffer[0]] if treffer and abs(len(treffer[0]) - len(text)) <= 3 else None


def nachteile(text):
    """Werte, die eine Karte verschlechtert: {Wert: (Prozent, Textstelle)}."""
    schlecht = {}
    for wert, muster in WERTE.items():
        for t in re.finditer(rf"(?P<vor>.{{0,25}}?)(?P<stelle>(?:{muster})\s*(?:by\s+)?(?P<minus>[-–−])?\s*\+?\s*(?P<zahl>\d[\d.,]*)\s*%)",
                             text, re.IGNORECASE):
            if re.search(r"target|enem|gegner|\bziel", re.split("[.,;:]", t["vor"])[-1], re.IGNORECASE):
                continue  # schwächt den Gegner
            gesenkt = re.search(r"(?:decreas|reduc|lower)\w*\s+$", t["vor"], re.IGNORECASE)
            if gesenkt and re.search(rf"increases (?:{muster}) by", text, re.IGNORECASE):
                continue  # "Conditional Defense" erhöht den Wert und nimmt nur einen Teil wieder weg
            # Beim "Nachladezeit-Modifikator" ist mehr besser, anders als bei der Nachladezeit selbst.
            weniger_ist_gut = wert in WENIGER_IST_GUT and "modifi" not in t["stelle"].lower()
            if bool(t["minus"] or gesenkt) != weniger_ist_gut:
                zahl = re.sub(r"[.,](?=\d{3})", "", t["zahl"]).replace(",", ".")  # 1,200 und 12,5
                zahl = float(re.match(r"\d+(?:\.\d+)?", zahl)[0])  # verlesen auch "12.,5"
                schlecht[wert] = max(schlecht.get(wert, (0, "")), (zahl, t["stelle"]))
        fest = re.search(rf"(?:{muster}) (?:is )?fixed at [\d.,]+\s*%?", text, re.IGNORECASE)
        if fest:  # "Critical Hit Damage is fixed at 100%": Alles, was den Wert erhöht, ist damit wertlos
            schlecht[wert] = 100, fest[0]
    for wert, muster in (("Schild", "(?:shield|schild)"), ("LP", "(?:hp|lp)"), ("MP", "mp")):
        if eins := re.search(rf"fixes max {muster} at 1\b|setzt max\. {muster} auf 1 fest", text, re.IGNORECASE):
            schlecht[wert] = 100, eins[0]
        verbrauch = re.search(rf"consumes?(?: all| [-\d.,]+%?(?:\[.\])?)?(?: of)?(?: max| energy)* {muster}\b|"
                              r"verbrauch(?:t|en)(?: bei einem fertigkeitsangriff den gesamten)?"
                              rf"(?: [\d.,]+\s*%(?:\[.\])? der max\.)? {muster}\b", text, re.IGNORECASE)
        if verbrauch:  # nur ein leichter Nachteil, denn der Höchstwert bleibt
            schlecht.setdefault(wert, (20, verbrauch[0]))
    return schlecht


def ohne_nachteile(text):
    """Damit "Skill Power -50%" weder als Pluspunkt noch als Kombi zählt."""
    rest = text
    for _, stelle in nachteile(text).values():
        rest = rest.replace(stelle, "")
    return text if rest == text else ohne_nachteile(rest)  # derselbe Wert kann mehrmals sinken


def stärken(text):
    """Werte, die eine Karte erhöht oder auf denen sie aufbaut."""
    return sorted(w for w, muster in WERTE.items() if re.search(muster, text, re.IGNORECASE) and w not in nachteile(text))


def pluspunkt(text, stil):
    """Der erste für den Build wichtige Wert in den Worten der Karte, damit man ihn dort wiederfindet."""
    stellen = [re.search(WERTE[w], text, re.IGNORECASE) for w in stärken(text) if w in WICHTIG[stil]]
    return min(stellen, key=lambda s: s.start())[0].strip("( ") if stellen else ""


def wunsch_treffer(text, wunsch):
    """(Zahl der wichtigen Werte auf der Karte, bringt sie nur Egales?, Textstelle des ersten wichtigen)."""
    schlecht, text = nachteile(text), ohne_nachteile(text)
    drauf = {w: t for w, muster in WUNSCHWERTE.items() if w not in schlecht and (t := re.search(muster, text, re.IGNORECASE))}
    stellen, egal = [], set()
    for gruppe in OPTIONEN.values():
        for name, (werte, *_) in gruppe.items():
            treffer = [drauf[w] for w in werte if w in drauf]
            if wunsch.get(name) == 1:
                stellen += treffer[:1]
            elif wunsch.get(name) == -1:
                egal |= werte
    # "Skill 3 Enhancement (Power)" hilft nur Skill 3. Ist der egal, hilft auch die Stärke nichts.
    nur_egal = any(teil and teil <= egal for teil in (set(drauf), set(drauf) & set(FÄHIGKEITEN)))
    return len(stellen), nur_egal, min(stellen, key=lambda t: t.start())[0].strip("( ") if stellen else ""


def abzug(text, stil, lauf, bekannt, eigene=frozenset(), wunsch={}):
    """(Minuspunkte, geschwächte Werte des Laufs). Je mehr gewählte Karten auf einem Wert aufbauen, desto mehr."""
    summe, schwächt = 0, []
    wichtig, egal = ({w for gruppe in OPTIONEN.values() for name, (werte, *_) in gruppe.items() if wunsch.get(name) == zeichen
                      for w in werte} for zeichen in (1, -1))
    for wert, (prozent, stelle) in nachteile(text).items():
        if prozent < 15 or wert in egal or wert not in WICHTIG[stil] | ÜBERLEBEN | wichtig:
            continue
        if wert == "Magazin" and ("Magazin egal" in eigene and wert not in wichtig or any(k["name"] == "Infinite Magazine" for k in lauf)):
            continue  # Munition geht ohnehin nicht aus
        betroffen = min(3, sum(wert in k.get("stärken", ()) or wert in stärken(k["name"]) for k in lauf)
                        + 2 * (wert in wichtig))
        if betroffen:
            schwächt.append(stelle)
        # Bei bekannten Karten steckt der Nachteil selbst schon in den Punkten.
        summe += (1 if prozent < 40 else 2) * (betroffen + (not bekannt and wert not in ÜBERLEBEN))
    return summe, schwächt


def bewerten(texte, stil, liste, eigene=frozenset()):
    """(Punkte, Name) eines Textblocks. Der Name darf kleine Lesefehler haben."""
    spalte = STILE.index(stil)
    for text in texte:
        name = ähnlich(text, tuple(liste["namen"]))
        if name:
            punkte = liste["namen"][name][spalte]
            regel = liste["nur_mit_waffe"].get(name)
            if regel and stil == "waffe" and eigene & set(WAFFENARTEN):
                punkte = punkte + 2 if eigene & set(regel["waffen"]) else regel["sonst"]
            return punkte, name
    alles = KLAMMER.sub("", " ".join(texte))
    # "Better Insight (General Rounds)" steht je nach Munition mit oder ohne Klammer in der Liste.
    module = tuple(liste["module"])
    modul = ähnlich(texte[0], module) or ähnlich(re.sub(r"\s*\(.*", "", texte[0]), module)
    if modul:
        punkte = liste["module"][modul][spalte]
        # Diese Module gibt es unter gleichem Namen für Schuss- und Nahkampfwaffen. In der Liste steht mal das eine, mal
        # das andere: Ist die Karte lesbar und nicht für Nahkampf, gelten die Punkte ohne Klammer.
        if modul.endswith((" Rounds)", "munition)")) and not re.search("melee|nahkampf", alles, re.IGNORECASE) \
                and re.search(r"firearm|schusswaffen|weak point|schwachpunkt|\batk\b|-ang\b", alles, re.IGNORECASE):
            punkte = liste["module"].get(modul.split(" (")[0], [punkte] * 2)[spalte]
        # Bringt die Karte dem Build nichts, hilft auch die passende Munition nicht.
        return max(0, punkte + passung(alles, eigene, stil)) if punkte else 0, texte[0] if "(" in texte[0] else modul
    alles = ohne_nachteile(alles)
    # "When using a skill, Firearm ATK +40%": Die Bedingung selbst ist kein Bonus.
    bonus = re.sub(r"\b(?:when|upon|bei|beim|wenn)\b[^,:.%]*[,:]", "", alles, flags=re.IGNORECASE)
    punkte = sum(p[spalte] for wort, p in liste["wörter"].items()
                 # Kürzel nur als ganzes Wort: "VER" steckt auch in "verursacht", "DEF" in "defeating".
                 if re.search(r"\b" + re.escape(wort) + r"\b" * wort.isupper(), bonus, re.IGNORECASE))
    if not punkte and stil == "skill":
        return 0, texte[0]  # passende Munition macht aus einer Waffenkarte keine Skillkarte
    return max(0, min(punkte, 7) + passung(alles, eigene, stil)), texte[0]


def merkmale(texte):
    text = KLAMMER.sub("", " ".join(texte))
    return sorted(name for name, muster in MERKMALE.items() if re.search(muster, text, re.IGNORECASE))


def erfahrung(läufe):
    """{Karte: -2 bis 2 Punkte aus alten Läufen}. Es zählt der Abstand zum Schnitt aller Läufe: Gingen alle schlecht
    aus, lag es nicht an einer Karte."""
    schnitt, mit, punkte = sum(alt["gut"] for alt in läufe) / max(1, len(läufe)), {}, {}
    for alt in läufe:
        for name in {ganzer_name(k) for k in alt["karten"]}:  # bis Version 2.6 fehlte langen Namen oft die zweite Zeile
            mit.setdefault(name, []).append(alt["gut"])
    for name, urteile in mit.items():
        grenze = min(2, len(urteile))  # ein einzelner Lauf zählt höchstens einen Punkt
        quote = (sum(urteile) - schnitt * len(urteile)) / (len(urteile) + 2)  # +2: Wenige Läufe sagen noch wenig
        punkte[name] = max(-grenze, min(round(4 * quote), grenze))
    return punkte


def zusatz(karte, lauf, läufe):
    """Pluspunkte für Kombis mit schon gewählten Karten (bis 2), dazu die Erfahrung aus alten Läufen (bis +-2)."""
    eigene = set(karte["merkmale"])
    if any(k["name"] == "Infinite Magazine" for k in lauf):
        eigene.discard("Magazin")  # Mit unendlicher Munition bringt das nichts mehr
    kombi = sum(bool(eigene & set(k["merkmale"])) for k in lauf)
    return min(kombi, 2) + erfahrung(läufe).get(karte["name"], 0)


def ausschnitt(bild, links, oben, rechts, unten):
    """Bildteil in Pixeln eines 1920x1080-Bilds. Waagerecht ab der Mitte gerechnet, damit Breitbild passt."""
    f, mitte = bild.height / 1080, bild.width / 2
    return bild.crop([round(v) for v in (mitte + (links - 960) * f, oben * f, mitte + (rechts - 960) * f, unten * f)])


def nur_weiß(bild):
    """Weiße Schrift schwarz auf weiß. Helles hinter der Überschrift, etwa Schnee, stört Windows sonst beim Lesen."""
    r, g, b = bild.convert("RGB").split()
    hell = ImageChops.darker(ImageChops.darker(r, g), b)
    grenze = hell.getextrema()[1] * 0.84  # am Hellsten gemessen, denn die Helligkeit ist im Spiel einstellbar
    return hell.point([255 if wert <= grenze else 0 for wert in range(256)])


def kopf(bild, onslaught):
    """Der Streifen mit der Überschrift. In Onslaught steht sie etwas höher."""
    return ausschnitt(bild, 576, 110, 1344, 165) if onslaught else ausschnitt(bild, 576, 140, 1344, 200)


def kopf_helligkeit(bild, onslaught=False):
    """Hellste Stelle der Überschrift. Sie ändert sich nur, während die Auswahl ein- oder ausblendet."""
    return kopf(bild, onslaught).convert("L").getextrema()[1]


def offene_auswahlen(zeilen):
    """Die Zahl aus "Select Variable Code: 1". 0 heißt auch: Text gefunden, Zahl unlesbar. None: kein Text."""
    treffer = next(filter(None, (AUSWAHL.search(z["text"]) for z in zeilen)), None)
    return int(treffer[1] or 0) if treffer else None


def kopf_lesen(bild, ocr, onslaught=False):
    """offene_auswahlen der Überschrift. Mehrere Fassungen, weil Windows je nach Hintergrund eine andere besser liest.
    In Onslaught steht dort keine Zahl, eine offene Auswahl zählt als 1."""
    streifen, offen = kopf(bild, onslaught), None
    groß = streifen.resize((streifen.width * 2, streifen.height * 2), Image.BICUBIC)
    for fassung in (nur_weiß(streifen), streifen, nur_weiß(groß)):
        zeilen = ocr.lesen(fassung)
        gelesen = (1 if any(ARCHE.search(z["text"]) for z in zeilen) else None) if onslaught else offene_auswahlen(zeilen)
        if gelesen:
            return gelesen
        offen = gelesen if offen is None else offen
    return offen


def lagen(bild, bereich):
    """(Bild, Bereich) des Spielbilds: ohne die Balken, die bei 16:10 oben und unten stehen können, und ganz."""
    links, oben, rechts, unten = bereich
    balken = max(0, round((bild.height - bild.width * 9 / 16) / 2))
    ohne = bild.crop((0, balken, bild.width, bild.height - balken)), (links, oben + balken, rechts, unten - balken)
    return [ohne, (bild, bereich)] if balken else [(bild, bereich)]


def rest_lesen(bild, ocr):
    """offene_auswahlen rechts am Rand. Breitbild: am Bildrand oder am Rand der 16:9-Mitte."""
    f, offen = bild.height / 1080, None
    for rechts in sorted({bild.width, min(bild.width, round(bild.width / 2 + 960 * f))}, reverse=True):
        rand = bild.crop([round(v) for v in (rechts - 380 * f, 570 * f, rechts - 80 * f, 620 * f)])
        for größe in ((300, 50), (450, 75)):  # die blasse Schrift liest Windows nur in dieser Größe verlässlich
            noch = offene_auswahlen(ocr.lesen(rand.resize(größe, Image.BICUBIC)))
            if noch:
                return noch
            offen = noch if offen is None else offen  # 0 kann auch "Zahl unlesbar" heißen: weiter versuchen
    return offen


def am_rand(bild, oben, unten, breit, ab=20):
    """Streifen am rechten Rand, einmal vom Bild und bei Breitbild auch von der 16:9-Mitte."""
    f = bild.height / 1080
    return [bild.crop([round(v) for v in (rechts - breit * f, oben * f, rechts - ab * f, unten * f)])
            for rechts in sorted({bild.width, min(bild.width, round(bild.width / 2 + 960 * f))}, reverse=True)]


def lauf_vorbei(bild, ocr):
    """Ob das Spiel das Ende zeigt: das Banner, danach 20 Sekunden das Menü rechts unten oder den Ergebnisbildschirm.
    Der hat zwei Stellen, Titel und Leiste: Banner und Menü sind nach 3 Sekunden weg, wenn man ihn gleich öffnet."""
    streifen = [ausschnitt(bild, 640, 155, 1280, 240), *am_rand(bild, 815, 975, 360),
                ausschnitt(bild, 460, 70, 1460, 140), *am_rand(bild, 1020, 1080, 900)]  # flacher liest Windows die Leiste nicht
    return any(ENDE.search(z["text"]) for s in streifen for z in ocr.lesen(s))


def runde_lesen(bild, ocr):
    """Die Runde aus "Simulation Progress" rechts. None, wenn sie unlesbar ist."""
    for streifen in am_rand(bild, 470, 550, 380):
        zeilen = ocr.lesen(streifen.resize((streifen.width * 2, streifen.height * 2), Image.BICUBIC))
        for z in zeilen:
            if re.search(r"\b(?:round|runde)\b", z["text"], re.IGNORECASE):
                mitte = (z["oben"] + z["unten"]) / 2
                zahl = {a["text"].strip() for a in zeilen if a["oben"] < mitte < a["unten"]} & set("123456789")
                if len(zahl) == 1:
                    return int(zahl.pop())
    return None


def würfe_übrig(bild):
    """Zählt die grünen Punkte unter dem Reroll-Knopf."""
    pixel = ausschnitt(bild, 900, 938, 1020, 958).resize((120, 20), Image.BOX).convert("RGB").load()

    def punkt(x):  # Um jeden Punkt liegt ein dunkler Ring, anders als bei grünem Boden oder dem Mauszeiger
        kern = [pixel[x + i, 10 + j] for i in range(-2, 2) for j in (-2, 1)]
        ring = [min(pixel[x + i * weit, 10 + j * weit][1] for weit in (5, 6, 7))
                for i, j in ((-1, 0), (1, 0), (0, -1), (0, 1))]
        return (all(g > 40 and r < 0.5 * g and b < 0.92 * g for r, g, b in kern)
                and max(ring) < 0.75 * min(g for _, g, _ in kern))
    grün = [punkt(x) for x in range(7, 113)]
    # Die Punkte liegen 20 Pixel auseinander: Lücken darunter sind Flackern im selben Punkt.
    return sum(jetzt and not any(grün[max(0, i - 8):i]) for i, jetzt in enumerate(grün))


def beste_karte(bild, ocr, stil, liste, eigene=frozenset(), lauf=(), läufe=(), wunsch={}):
    """Liest und bewertet die Karten einer offenen Auswahl: beste zuerst, leer, wenn sie unlesbar sind."""
    # Nur der Textstreifen: Mit den Kartenrahmen im Bild liest Windows gar nichts.
    streifen = ausschnitt(bild, 460, 560, 1460, 790)
    karten = []
    # Ganz oben steht immer der Name. Seine blasse Farbe allein reicht nicht: Dann fehlte oft die zweite Zeile.
    zeilen = [z | {"name": (z["oben"] + z["unten"]) / 2 < 55 * bild.height / 1080 or ist_name(streifen, z),
                   "text": PROZENT.sub("%", z["text"]).replace("Mu Iti", "Multi")}
              for z in ocr.lesen(streifen)]
    for b in blöcke(zeilen, bild.height):
        if not re.search(r"[^\W\d_]{3}", " ".join(b["texte"])):
            continue
        b["texte"][0] = ganzer_name(b["texte"][0])
        punkte, name = bewerten(b["texte"], stil, liste, eigene)
        text = " ".join(b["texte"])
        minus, schwächt = abzug(text, stil, lauf, name in liste["namen"] or name in liste["module"], eigene, wunsch)
        karte = {"name": name, "merkmale": merkmale([ohne_nachteile(text)]), "stärken": stärken(text), "schwächt": schwächt,
                 "gut": pluspunkt(text, stil),
                 "mitte": (b["links"] + b["rechts"]) / 2 + (bild.width - streifen.width) / 2}
        if karte["stärken"] and set(karte["stärken"]) <= {"Magazin", "Nachladen"} and any(
                k["name"] == "Infinite Magazine" for k in lauf):
            punkte = 0  # Mit unendlicher Munition bringt das nichts mehr
        wichtig, nur_egal, stelle = wunsch_treffer(text, wunsch)
        if nur_egal:
            punkte = min(punkte, 1)
        elif wichtig and passung(text, eigene, stil) >= 0:  # Karten für fremde Elemente oder Waffen bleiben wertlos
            punkte, karte["gut"] = punkte + 2 * min(wichtig, 2), stelle
        if fest := FEST.search(text):
            punkte, karte["schwächt"] = 0, [fest[0].strip().removeprefix("but ")]
        # Schwache Karten bleiben schwach, auch wenn sie zu einer Kombi passen: höchstens die Hälfte dazu.
        karte["punkte"] = max(0, punkte + (min(zusatz(karte, lauf, läufe), punkte // 2) if punkte > 1 else 0) - minus)
        karten.append(karte)
    if len(karten) < 2:
        return []
    # Karten stehen mittig in festem Abstand. So stimmt der Platz auch, wenn eine dazwischen unlesbar ist.
    rand = max(abs(k["mitte"] - bild.width / 2) for k in karten)
    for karte in karten:
        karte["platz"] = round((karte["mitte"] - bild.width / 2 + rand) / (340 * bild.height / 1080)) + 1
    return sorted(karten, key=lambda k: (-k["punkte"], bool(k["schwächt"])))


def tauschbar(bild, karten):
    """Karten, unter denen in Onslaught der Knopf zum Austauschen noch frei ist: Das Symbol ist weiß, nach dem Benutzen grau."""
    def knopf(karte):
        x = 960 + round((karte["mitte"] - bild.width / 2) / (170 * bild.height / 1080)) * 170
        stufen = ausschnitt(bild, x - 20, 861, x + 20, 901).convert("L").histogram()
        return 0.04 < sum(stufen[200:]) / sum(stufen) < 0.3
    return [k for k in karten if knopf(k)]


def gleiche_namen(a, b):
    """Dieselben Karten, bis auf kleine Lesefehler?"""
    return len(a) == len(b) and all(difflib.SequenceMatcher(None, x, y).ratio() > 0.8 for x, y in zip(a, b))


def andere(name, vorher, liste):
    """Eine andere Karte, nicht nur ein Lesefehler? Bekannte Namen sind genau: "Enhanced Skill" ist nicht "Enhanced Shield"."""
    return name != vorher and (name in liste["namen"] and vorher in liste["namen"] or not gleiche_namen([name], [vorher]))


def karten_bekannt(bild, ocr, liste):
    """Stehen da mindestens zwei Karten, deren Namen in der Liste sind?"""
    return bekannt(beste_karte(bild, ocr, "waffe", liste), liste)


def bekannt(karten, liste):
    return sum(k["name"] in liste["namen"] or k["name"] in liste["module"] for k in karten) >= 2


def tasten_erlaubt():
    """Nur im Spiel und in der App selbst: Andere Programme brauchen F7 bis F10 auch."""
    if spielfenster():
        return True
    if not WINDOWS:
        return linux.tasten_erlaubt()
    prozess = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(win32gui.GetForegroundWindow(), ctypes.byref(prozess))
    return prozess.value == os.getpid()


def hotkeys_starten(gedrückt, melden):
    """Eigener Thread, denn das Fenster verwirft Tastennachrichten, die es nicht kennt."""
    if not WINDOWS:
        return linux.hotkeys_starten(gedrückt, melden, tasten_erlaubt)

    def lauschen():
        user32, an, gemeldet, nachricht = ctypes.windll.user32, False, [], wintypes.MSG()
        user32.SetTimer(None, 0, 250, None)  # weckt GetMessageW, um das Fenster vorn zu prüfen
        while True:
            if tasten_erlaubt() != an:
                an, belegt = not an, []
                for nummer, taste in ((F7, win32con.VK_F7), (F8, win32con.VK_F8), (F9, win32con.VK_F9), (F10, win32con.VK_F10)):
                    if not an:
                        user32.UnregisterHotKey(None, nummer)
                    elif not user32.RegisterHotKey(None, nummer, 0x4000, taste):  # 0x4000: keine Wiederholung
                        belegt.append(f"F{7 + nummer}")
                if belegt and belegt != gemeldet:
                    melden.put(("belegt", {"taste": ", ".join(belegt)}))
                    gemeldet = belegt
            if user32.GetMessageW(ctypes.byref(nachricht), None, 0, 0) <= 0:
                break
            if nachricht.message == win32con.WM_HOTKEY:
                gedrückt.put(nachricht.wParam)

    threading.Thread(target=lauschen, daemon=True).start()


class Klicks(threading.Thread):
    """Merkt sich die letzten Klicks auf Karten, mit dem Bild von genau da. Die Lesung sieht nur zweimal in der Sekunde hin,
    und gewählt ist oft schon eine Zehntelsekunde, nachdem die Maus auf der Karte ankam."""

    def __init__(self, offen):
        super().__init__(daemon=True)
        self.offen, self.letzte, self.ende = offen, collections.deque(maxlen=8), threading.Event()  # offen(): ob gerade eine Auswahl zu sehen ist

    def run(self):
        vorher = True
        while not self.ende.wait(0.01 if self.offen() else 0.1):
            try:
                if not self.offen():  # sonst wäre jeder Schuss im Spiel ein Klick
                    vorher = True
                    continue
                taste = win32con.VK_RBUTTON if win32api.GetSystemMetrics(win32con.SM_SWAPBUTTON) else win32con.VK_LBUTTON
                gedrückt = win32api.GetAsyncKeyState(taste) < 0
                if gedrückt and not vorher:
                    self.merken()
                vorher = gedrückt
            except (OSError, win32api.error):  # Sperrbildschirm oder UAC-Abfrage
                vorher = True

    def merken(self):
        bereich, maus = spielfenster(), win32api.GetCursorPos()
        if bereich and auf_karten(maus, bereich):
            self.letzte.append((maus, bereich, ImageGrab.grab(bereich, all_screens=True)))


def auf_karten(maus, bereich):
    """Ob die Maus auf der Höhe der Karten steht, nicht etwa auf dem Reroll-Knopf."""
    links, oben, rechts, unten = bereich
    balken = max(0, ((unten - oben) - (rechts - links) * 9 / 16) / 2)
    f = (unten - oben - 2 * balken) / 1080
    return 285 * f < maus[1] - oben - balken < 795 * f


def videoplatz():
    """Wie viele Bytes die Aufnahmen belegen."""
    try:
        return sum(video.stat().st_size for video in VIDEOS.glob("*.mkv"))
    except OSError:  # gerade gelöscht oder verschoben
        return 0


SICHERUNG = "????-??-?? ??-??-??.zip"
ALTE_NAMEN = {"groesse": "größe", "staerken": "stärken", "laeufe.jsonl": "läufe.jsonl"}  # so hieß das bis Version 2.0


def neue_namen(alt):
    return {ALTE_NAMEN.get(name, name): wert for name, wert in alt.items()}


def sicherung_lesen(pfad):
    """{Dateiname: Inhalt}"""
    with zipfile.ZipFile(pfad) as archiv:
        return neue_namen({name: archiv.read(name) for name in archiv.namelist()})


def sicherungen_lesen():
    """Neueste zuerst, mit der Zahl der Läufe und Aufnahmen darin."""
    liste = []
    for pfad in sorted(SICHERUNGEN.glob(SICHERUNG), reverse=True):
        try:
            zeilen = {name: inhalt.count(b"\n") for name, inhalt in sicherung_lesen(pfad).items()}
        except Exception:  # eine kaputte Sicherung darf den Start nicht verhindern
            logging.exception("Sicherung %s", pfad.name)
            continue
        liste.append({"name": pfad.stem, "läufe": zeilen.get(LÄUFE.name, 0), "aufnahmen": zeilen.get(SCHÄDEN.name, 0)})
    return liste


def absturz_melden(fehler):
    """Erst wenn das Spiel nicht mehr vorn ist: Eine Meldung mitten im Kampf wäre schlimmer als die fehlende App."""
    while spielfenster():
        time.sleep(1)
    win32api.MessageBox(0, f"{ABSTURZ}{type(fehler).__name__}: {fehler}"[:1500], "TFD Assistant", win32con.MB_ICONERROR)


class Brücke:
    """Was das Fenster aufrufen darf. pywebview ruft aus eigenen Threads, gearbeitet wird nur in App.arbeiten."""

    def __init__(self, befehle):
        self._befehle = befehle

    def senden(self, name, werte):
        self._befehle.put((name, werte))


# Farbe der Titelleiste je Design, gleich --grund in designs.css. Das erste gilt, solange niemand ein anderes wählt.
THEMEN = {"Visier": "#0b1013", "Premiere": "#17141f", "Kartentisch": "#0a3430", "Messgerät": "#d3d5d3", "Anzeigetafel": "#0a1a66"}


def seite_laden(thema):
    """fenster.html mit designs.css und den Schriften darin. Das Fenster bekommt nur Text und fände keine Dateien daneben."""
    def schrift(treffer):
        return f"url(data:font/woff2;base64,{base64.b64encode((ORDNER / treffer[1]).read_bytes()).decode()})"
    css = re.sub(r"url\((schriften/[^)]+)\)", schrift, (ORDNER / "designs.css").read_text(encoding="utf-8"))
    return ((ORDNER / "fenster.html").read_text(encoding="utf-8")
            .replace('<link rel="stylesheet" href="designs.css">', f"<style>{css}</style>")
            .replace('<html lang="de">', f'<html lang="de" data-thema="{thema}">'))  # sonst blitzt beim Start das falsche Design auf


def seite_ablegen(thema):
    """Unter Linux bekommt das Fenster eine Datei: Neben ihr findet es den Bilderordner, und für Text wäre die Seite zu groß."""
    wissen.BILDER.mkdir(exist_ok=True)
    datei = DATEN / "seite.html"
    datei.write_text(seite_laden(thema).replace("https://bilder.example/", "bilder/"), encoding="utf-8")
    return datei.as_uri()


class App:
    """Der Stand der App. fenster.html zeigt ihn an und schickt Klicks über die Brücke zurück."""

    def __init__(self):
        self.liste = liste_laden()
        self.top = json.loads((ORDNER / "builds.json").read_text(encoding="utf-8"))  # Seite "Top-Builds"
        # Unbekannte Onslaught-Karten zählen nach ihrem Text: Gleichnamige Module wirken dort anders.
        self.liste_onslaught = self.liste | {"namen": self.liste["onslaught"], "module": {}}
        self.tasten, self.meldungen, self.befehle = queue.SimpleQueue(), queue.SimpleQueue(), queue.SimpleQueue()
        self.anzeige = None  # die Effekt-Timer im Spiel, sobald arbeiten() läuft
        self.laden()
        if NICHT_ZÄHLEN.exists():
            self.wahl["zählen"] = "Aus"
            self.wahl_speichern()
            try:
                NICHT_ZÄHLEN.unlink()
            except OSError:  # dann eben beim nächsten Start
                pass
        self.sicherungen = sicherungen_lesen()
        self.patzer = []  # wann zuletzt etwas schiefging
        self.aufnahme, self.ausstehend = None, None  # ausstehend: Eintrag, dessen Video gerade ausgewertet wird
        self.ausgewertet = queue.SimpleQueue()
        self.denker, self.versteher, self.spielwissen = ThreadPoolExecutor(1), None, None  # das Laden dauert über eine Sekunde
        self.angebot = []  # zuletzt gezeigte Karten, die angenommene Wahl zuerst
        self.genommen = []  # die Auswahl, aus der die letzte Karte im Lauf stammt, die gezählte Karte zuerst
        self.gezählt, self.auf = True, False  # auf: Im letzten Bild war eine Auswahl offen
        self.marken, self.gelesen = None, []  # was das Overlay umrahmt, Kartennamen im letzten Bild
        self.gesehen = self.lesbar = self.zurück = 0  # zurück: zuletzt war ein anderes Fenster vorn; wann zuletzt eine Auswahl offen und Karten lesbar und ruhig waren
        self.hell = 0  # Helligkeit der Überschrift im letzten Bild
        self.offen = 0  # Zahl in der Überschrift der letzten Auswahl
        self.lage = 0  # welche der lagen() zuletzt gepasst hat
        self.klicks = Klicks(lambda: self.auf and time.monotonic() - self.gesehen < 2 and not self.nur_f8())
        self.pause, self.letzter, self.nächstes = False, None, 0
        self.runde, self.runden, self.bis_hier = 0, [], 0  # höchste sicher gelesene Runde, die letzten Lesungen, Karten im Lauf bei der letzten sicheren
        self.gerollt = set()  # Onslaught: Plätze, deren Karte in dieser Auswahl schon einmal ausgetauscht wurde
        self.einsetzen, self.hilfe = None, None  # was im Spiel stehen soll (siehe einsetzen_für), und einsetzen.Hilfe dazu
        self.ancestors = ancestors.Rat(self.top["ancestors"]["figuren"])
        self.eingesetzt = set()  # die Seiten davon, auf denen schon alles drin ist
        self.einsetzblick, self.modulseite, self.einsetzbild = 0, False, None  # wann sie wieder hinsieht, ob die Seite offen ist, was dort gerade steht
        self.modussuche = 0  # wann sie wieder nach einer Auswahl im anderen Spielmodus sieht
        self.endesuche = self.frage_bis = 0  # wann sie wieder nach dem Laufende sieht, bis wann F9 und F10 den Lauf bewerten
        self.läuft, self.spielsuche = False, 0  # ob es ein Fenster des Spiels gibt, wann die App wieder nachsieht
        self.tipp = self.bereit()
        self.karten, self.beste = [], None
        self.geladen, self.ende, self.ocr = False, threading.Event(), None
        self.stimme = Stimme()
        self.stimme_lädt, self.stimmwunsch = None, None  # was gerade lädt, und der Befehl, der darauf wartet
        self.modell_lädt = None  # Prozent
        self.update, self.suchen = None, threading.Event()  # Stand für die Seite, nur in der installierten App
        self.installer, self.neustart, self.absturz = None, False, False  # ein geprüftes Update, das beim Schließen drankommt
        self.anstoß, self.später, self.klappt = threading.Event(), 0, True  # für beim_server_melden
        self.verbindung = {"aktive": None, "stand": "löscht" if self.wahl["teilen"] == "Weg" else None,
                           "geteilt": teilen.anzahl()} if teilen.möglich() else None
        self.fenster = webview.create_window(
            "TFD Assistant", **({"html": seite_laden(self.wahl["thema"])} if WINDOWS else {"url": seite_ablegen(self.wahl["thema"])}),
            js_api=Brücke(self.befehle), width=1080, height=760, min_size=(400, 520), background_color=THEMEN[self.wahl["thema"]])
        self.fenster.events.before_show += self.bilder_anbinden
        self.fenster.events.shown += self.rahmen_färben
        self.fenster.events.shown += self.fenster_hinstellen
        self.fenster.events.closing += self.schließen

    def laden(self):
        """Einstellungen, Läufe und Aufnahmen aus den Dateien, beim Start und nach dem Zurückholen einer Sicherung."""
        self.beendet = None  # der zuletzt beendete Lauf und seine Karten, solange er sich zurückholen lässt
        self.wahl = {"sprache": "Deutsch", "held": None, "waffe": None, "build": "Waffe", "ausgabe": "Overlay", "erkennung": "Auto", "thema": next(iter(THEMEN)), "größe": "100",
                     "modus": "Trials", "mut": "Normal", "wunsch": {},  # wunsch: je Descendant und Build {Name aus OPTIONEN: 1 wichtig, -1 egal}
                     "stimme_Deutsch": "Thorsten", "stimme_English": "Heart", "tempo": 1, "laut": 1, "lauf": [], "version": VERSION,
                     "fertig": [],  # beendete Läufe ohne Urteil: {"lauf": Eintrag für läufe.jsonl, "karten": wie in "lauf"}
                     "effekte": [],  # siehe effekte.Effekt.eintrag, platz: None oder {"x", "y" in Prozent des Bilds, "größe", "warnen" in Sekunden}
                     "teilen": "Aus",  # "Weg": Der Server soll die geteilten Läufe noch löschen
                     "bewerten": "An",  # Ancestors-Module im Spiel, siehe ancestors.py
                     "zählen": "An",  # ob sich die App für „Nutzer online“ beim Server meldet
                     "risiko": False,  # ob der Hinweis zum Risiko bestätigt ist
                     "zuletzt": time.time()}  # wann die letzte Karte gewählt wurde
        if EINSTELLUNGEN.exists():
            try:
                gespeichert = json.loads(EINSTELLUNGEN.read_text(encoding="utf-8-sig"), object_hook=neue_namen)
                self.wahl |= {"version": None} | {k: v for k, v in gespeichert.items() if v is not None}
            except (ValueError, AttributeError):
                defekt = EINSTELLUNGEN.with_suffix(".defekt.json")
                EINSTELLUNGEN.replace(defekt)
                self.meldungen.put(("wahl_kaputt", {"datei": defekt.name}))
        if self.wahl["thema"] not in THEMEN:
            self.wahl["thema"] = next(iter(THEMEN))  # auch, wer noch ein Farbthema von früher hat
        if self.wahl["größe"] not in GRÖSSEN:
            self.wahl["größe"] = "100"
        self.wahl["effekte"] = [e for e in self.wahl["effekte"] if effekte.brauchbar(e)]
        if self.anzeige:
            self.anzeige.einstellen(self.wahl["effekte"])
        if (alt := LÄUFE.with_name("laeufe.jsonl")).exists() and not LÄUFE.exists():
            alt.replace(LÄUFE)
        self.läufe, kaputt = wissen.zeilen_lesen(LÄUFE, {"held", "build", "gut", "karten"})
        if kaputt:
            self.meldungen.put(("läufe_kaputt", {"datei": LÄUFE.name, "zahl": kaputt}))
        self.schäden, kaputt = wissen.zeilen_lesen(SCHÄDEN, {"held", "waffe", "build", "modus", "dauer", "schaden", "karten", "zeit"})
        if kaputt:
            self.meldungen.put(("läufe_kaputt", {"datei": SCHÄDEN.name, "zahl": kaputt}))

    def sichern(self, sofort=True):
        """Packt Einstellungen, Läufe und Aufnahmen (ohne Videos) in eine Datei. Von selbst höchstens einmal am Tag."""
        da = [p for p in (EINSTELLUNGEN, LÄUFE, SCHÄDEN) if p.exists()]
        if not da or not sofort and any(s["name"].startswith(time.strftime("%Y-%m-%d")) for s in self.sicherungen):
            return
        SICHERUNGEN.mkdir(exist_ok=True)
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as archiv:
            for pfad in da:
                archiv.write(pfad, pfad.name)
        while (ziel := SICHERUNGEN / time.strftime("%Y-%m-%d %H-%M-%S.zip")).exists():  # nie eine überschreiben
            time.sleep(0.1)
        wissen.schreiben(ziel, puffer.getvalue())
        for alt in sorted(SICHERUNGEN.glob(SICHERUNG))[:-BEHALTEN]:
            alt.unlink()
        self.sicherungen = sicherungen_lesen()
        self.anzeigen()

    def zurückholen(self, name):
        """Der Stand von damals. Der jetzige wird vorher selbst gesichert, so geht dabei nichts verloren."""
        if name not in [s["name"] for s in self.sicherungen]:
            raise FileNotFoundError(name)
        archiv = sicherung_lesen(SICHERUNGEN / f"{name}.zip")
        damals = {p: archiv[p.name] for p in (EINSTELLUNGEN, LÄUFE, SCHÄDEN) if p.name in archiv}
        self.sichern()
        einwilligung = {name: self.wahl[name] for name in ("teilen", "zählen")}
        for pfad, daten in ({LÄUFE: b"", SCHÄDEN: b""} | damals).items():  # was es damals nicht gab, ist wieder leer
            wissen.schreiben(pfad, daten)
        self.laden()
        self.wahl |= einwilligung  # es gilt, was man zuletzt wollte, nicht was damals galt
        self.angebot, self.genommen, self.gezählt = [], [], True
        self.tipp, self.karten, self.beste = self.bereit(), [], None
        self.auswahl_anwenden()
        self.rahmen_färben()
        self.vergrößern()

    def läufe_löschen(self):
        self.sichern()
        wissen.schreiben(LÄUFE, b"")
        self.läufe, self.beendet, self.wahl["fertig"] = [], None, []
        self.wahl_speichern()
        self.anzeigen()

    def bericht(self):
        """Was man braucht, um einen Fehler zu finden. Der Name aus Pfaden wie C:\\Users\\Name und der Update-Server bleiben draußen."""
        protokoll = PROTOKOLL.read_text(encoding="utf-8", errors="replace").splitlines()[-100:] if PROTOKOLL.exists() else []
        wahl = {k: self.wahl.get(k) for k in ("sprache", "held", "waffe", "build", "modus", "ausgabe", "erkennung", "mut", "thema", "größe")}
        text = "\n".join([
            f"TFD Assistant {VERSION}, {platform.platform()}, Python {platform.python_version()}",
            f"{win32api.GetSystemMetrics(0)} x {win32api.GetSystemMetrics(1)}, {self.text('läufe_zahl', zahl=len(self.läufe))}, "
            f"{self.text('aufnahmen_zahl', zahl=len(self.schäden))}, {self.text('spiel_da' if self.läuft else 'spiel_fehlt')}",
            json.dumps(wahl, ensure_ascii=False), "", *protokoll])
        if update.ADRESSE:
            text = text.replace(urlsplit(update.ADRESSE).hostname, "...")
        return re.sub(r"(Users[\\/]+|/home/)[^\\/\n]+", r"\1...", text)

    def bericht_kopieren(self):
        if not WINDOWS:
            self.overlay.tk.clipboard_clear()
            self.overlay.tk.clipboard_append(self.bericht())
            self.einblenden("bericht_kopiert")
            return
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(self.bericht(), win32con.CF_UNICODETEXT)
        finally:
            win32clipboard.CloseClipboard()
        self.einblenden("bericht_kopiert")

    def einblenden(self, schlüssel, **werte):
        """Kurze Bestätigung unten im Fenster der App, nie über dem Spiel."""
        if not self.ende.is_set():  # ein geschlossenes Fenster antwortet nie
            self.fenster.run_js(f"einblenden({json.dumps(self.text(schlüssel, **werte))})")

    def rahmen_färben(self):
        """Titelleiste in der Farbe des Fensters (Windows 11) und eigenes Symbol."""
        if not WINDOWS:
            return
        fenster = self.fenster.native.Handle.ToInt32()
        farbe = win32api.RGB(*bytes.fromhex(THEMEN[self.wahl["thema"]][1:]))
        for eigenschaft, wert in ((20, self.wahl["thema"] != "Messgerät"), (35, farbe)):  # dunkler Modus, Farbe
            ctypes.windll.dwmapi.DwmSetWindowAttribute(fenster, eigenschaft, ctypes.byref(ctypes.c_int(wert)), 4)
        for art, größe in ((win32con.ICON_SMALL, 16), (win32con.ICON_BIG, 32)):
            symbol = win32gui.LoadImage(0, str(ORDNER / "symbol.ico"), win32con.IMAGE_ICON, größe, größe,
                                        win32con.LR_LOADFROMFILE)
            win32gui.PostMessage(fenster, win32con.WM_SETICON, art, symbol)

    def fenster_hinstellen(self):
        """Dahin, wo es beim letzten Mal war. Gibt es den Bildschirm nicht mehr, rückt Windows es selbst zurecht."""
        if WINDOWS and (lage := self.wahl.get("fenster")):
            win32gui.SetWindowPlacement(self.fenster.native.Handle.ToInt32(), (*lage[:2], *map(tuple, lage[2:])))

    def schließen(self):
        if not WINDOWS:
            self.ende.set()
            return
        try:
            _, zustand, *rest = win32gui.GetWindowPlacement(self.fenster.native.Handle.ToInt32())
            groß = zustand == win32con.SW_SHOWMAXIMIZED  # minimiert soll es nicht wieder aufgehen
            self.wahl["fenster"] = [0, win32con.SW_SHOWMAXIMIZED if groß else win32con.SW_SHOWNORMAL, *rest]
        finally:
            self.ende.set()

    def vergrößern(self):
        if not WINDOWS:
            self.fenster.run_js(f"document.documentElement.style.zoom = {int(self.wahl['größe']) / 100}")
            return
        from System import Action  # gibt es erst, wenn pywebview .NET geladen hat
        form = self.fenster.native
        form.Invoke(Action(lambda: setattr(form.webview, "ZoomFactor", int(self.wahl["größe"]) / 100)))

    def bilder_anbinden(self):
        """https://bilder.example/ ist für die Seite der Bilderordner auf dem PC, einen solchen Server gibt es nicht.
        Das gilt nur für Seiten, die danach geladen werden. Darum hängt es sich direkt vor das Laden."""
        if not WINDOWS:  # dort steht der Ordner schon in der Seite, siehe seite_ablegen
            return
        from Microsoft.Web.WebView2.Core import CoreWebView2HostResourceAccessKind
        wissen.BILDER.mkdir(exist_ok=True)
        browser = self.fenster.native.browser
        laden = browser.load_html

        def mit_bildern(*seite):
            browser.webview.CoreWebView2.SetVirtualHostNameToFolderMapping(
                "bilder.example", str(wissen.BILDER), CoreWebView2HostResourceAccessKind.Allow)
            laden(*seite)
        browser.load_html = mit_bildern

    def arbeiten(self):
        """Läuft in einem eigenen Thread, denn der Hauptthread gehört dem Fenster."""
        try:
            self.overlay = Overlay()
            self.ocr = Texterkennung()
            self.anzeige = effekte.Anzeige(lambda name, werte: self.befehle.put((name, werte)))
            self.anzeige.einstellen(self.wahl["effekte"])
            self.anzeige.start()
            self.klicks.start()
            self.auswahl_anwenden()
            try:
                self.sichern(sofort=False)
            except OSError:  # etwa eine volle Festplatte: Die App läuft auch ohne
                logging.exception("Tägliche Sicherung")
            while not self.ende.wait(0.05):
                try:
                    self.takt()
                except OcrFehler as fehler:  # vielleicht ist der PC nur ausgelastet
                    self.nächstes = time.monotonic() + 30
                    self.tipp, self.karten, self.beste = self.text("ocr_kaputt", fehler=fehler), [], None
                    self.anzeigen()
                except Exception:  # ein einzelner Fehler soll die App nicht mitten im Lauf beenden
                    logging.exception("Unerwarteter Fehler")
                    self.patzer = [t for t in self.patzer if t > time.monotonic() - 60] + [time.monotonic()]
                    if len(self.patzer) > 3:
                        raise
                    self.nächstes = time.monotonic() + 2
                    self.meldungen.put(("patzer", {}))
                self.overlay.pflegen()
            while not self.befehle.empty():  # "Lauf war gut" kurz vor dem Schließen zählt noch
                self.befehl(*self.befehle.get())
            self.wahl_speichern()  # wo das Fenster zuletzt war
            if self.aufnahme and self.aufnahme.stoppen():  # beim Schließen bleibt keine Zeit zum Auswerten
                self.schaden_speichern(self.schaden_eintrag())
            elif self.ausstehend:
                try:
                    geklappt, schaden = self.ausgewertet.get(timeout=30)  # meist ist die Auswertung schnell fertig
                except queue.Empty:
                    geklappt, schaden = True, None
                if geklappt:
                    self.schaden_speichern(self.ausstehend | {"schaden": schaden})
            self.overlay.tk.destroy()
        except Exception as fehler:
            logging.exception("Die App musste aufgeben")
            if self.aufnahme and self.aufnahme.stoppen():  # ffmpeg liefe sonst unsichtbar weiter
                self.schaden_speichern(self.schaden_eintrag())
            if not self.ende.is_set():
                try:
                    self.overlay.tk.destroy()  # sonst bliebe ein Rahmen über dem Spiel stehen
                except Exception:  # vielleicht war gerade das Overlay schuld
                    logging.exception("Overlay")
                self.absturz = True
                absturz_melden(fehler)
                self.fenster.destroy()
        finally:
            if self.anzeige:
                self.anzeige.ende.set()
            self.klicks.ende.set()
            if self.ocr:
                self.ocr.schließen()
            self.overlay = None
            gc.collect()  # hier, wo es entstand: Räumt ein anderer Thread ein Tk-Fenster weg, beendet Tcl die ganze App

    def text(self, schlüssel, **werte):
        return TEXTE[schlüssel][self.wahl["sprache"] == "English"].format(**werte)

    def bereit(self):
        """Was als Nächstes zu tun ist, solange es keinen Rat gibt."""
        self.schritt = self.text("schritt_held" if not self.wahl["held"] else "schritt_waffe" if not self.wahl["waffe"]
                                 else "bereit_pause" if self.pause else "schritt_spiel" if not self.läuft
                                 else "bereit_f8" if self.wahl["erkennung"] == "F8" else "bereit")
        return self.schritt

    def nur_f8(self):
        """Die App macht von selbst keine Bildschirmfotos."""
        return self.pause or self.wahl.get("erkennung") == "F8"

    def spiel_prüfen(self):
        self.spielsuche = time.monotonic() + 2
        if self.läuft != bool(aufnahme.spiel_suchen()):
            self.läuft = not self.läuft
            if self.tipp in (self.schritt, self.text("kein_spiel")):  # einen Rat oder eine Meldung nicht überschreiben
                self.tipp = self.bereit()
            self.anzeigen()

    def namen(self, englisch):
        return {"held": [(n, n.replace("Ultimate-", "Ultimate ") if englisch else n) for n in wissen.descendant_namen()],
                "waffe": [(w, WAFFEN_EN[w], MUNITION_EN[m]) if englisch else (w, w, f"{m}munition") for w, m in MUNITION_VON.items()]}

    def felder(self):
        """Auswahlmöglichkeiten je Feld: [gespeicherter Wert, Beschriftung]."""
        englisch = self.wahl["sprache"] == "English"
        return {
            **self.namen(englisch), "bilder": wissen.bilder(),
            "build": [(b, self.text(b)) for b in BUILDS],
            "ausgabe": [(a, self.text(a)) for a in ("Overlay", "Stimme", "Fenster")],
            "erkennung": [(e, self.text(e)) for e in ("Auto", "F8")],
            **{name: [(t, self.text(t)) for t in ("Aus", "An")] for name in ("teilen", "zählen", "bewerten")},
            "thema": [(t, self.text(t)) for t in THEMEN],
            "größe": [(g, self.text(f"größe_{g}")) for g in GRÖSSEN],
            "modus": [(m, m) for m in MODI],
            "mut": [(m, self.text(m)) for m in WÜRFELN],
            "optionen": [(self.text(gruppe), [(name, texte[englisch]) for name, (_, *texte) in optionen.items()])
                         for gruppe, optionen in OPTIONEN.items()],
            "stimme": list(STIMMEN_EN.items()) if englisch else [("Thorsten", "Thorsten")],
            "sprache": [(s, s) for s in ("Deutsch", "English")]}

    def anzeigen(self):
        """Schickt den ganzen Stand ans Fenster, sobald es geladen ist."""
        if not self.geladen or self.ende.is_set():  # ein geschlossenes Fenster antwortet nie
            return
        spalte = self.wahl["sprache"] == "English"
        stand = {
            "sprache": "en" if spalte else "de", "t": {k: v[spalte] for k, v in TEXTE.items()}, "felder": self.felder(),
            "wahl": self.wahl | {"stimme": self.wahl[self.stimmfeld()], "lauf": None, "wunsch": self.wunsch(),
                                 "teilen": "An" if self.wahl["teilen"] == "An" else "Aus"},
            "tipp": self.tipp, "beste": self.beste, "pause": self.pause,
            "schritt": (schritt := self.bereit()), "meldung": self.tipp != schritt and not self.karten, "videos": videoplatz(),
            "einsetzen": self.einsetzen, "offen": not self.gezählt, "läuft": self.läuft, "rückgängig": self.rückholbar(),
            "karten": [{k: c[k] for k in ("platz", "name", "punkte")} | {
                           "anzeige": self.text("punkte", **c), "schlecht": bool(c["schwächt"]),
                           "grund": self.text("schwächt", was=c["schwächt"][0]) if c["schwächt"]
                           else self.text("grund_gut", was=c["gut"]) if c["gut"] and c["punkte"] >= GEHT_AB else ""}
                       for c in sorted(self.karten, key=lambda c: c["platz"])],
            "läufe": self.läufe[:-101:-1],  # die letzten 100, neueste zuerst
            "gelernt": sorted(((n, p) for n, p in erfahrung(self.passende()).items() if p), key=lambda np: (-np[1], np[0])),
            "lauf": [k["name"] for k in self.wahl["lauf"]], "fertig": self.wahl["fertig"], "schäden": self.schäden[::-1],
            "sicherungen": self.sicherungen, "version": VERSION, "läufe_zahl": len(self.läufe),
            "stimme_lädt": self.stimme_lädt, "modell": {"fehlt": not (MODELL / "modell.onnx").exists(), "prozent": self.modell_lädt}, "update": self.update, "verbindung": self.verbindung,
            "farbton": wissen.farbton(self.wahl["held"]), "aufnahme": self.aufnahme and self.aufnahme.beginn, "wertet": bool(self.ausstehend)}
        self.fenster.run_js(f"zeigen({json.dumps(stand)})")

    def stimmfeld(self):
        return f"stimme_{self.wahl['sprache']}"

    def wunsch(self):
        """Was im Fenster für diesen Descendant und Build als wichtig (1) oder egal (-1) markiert ist."""
        return self.wahl.get("wunsch", {}).get(f"{self.wahl['held']}|{self.wahl['build']}", {})

    def wünschen(self, name):
        """Ein Klick schaltet weiter: nichts, wichtig, egal. Ohne Namen ist alles wieder aus."""
        neu = self.wunsch() | {name: {0: 1, 1: -1, -1: 0}[self.wunsch().get(name, 0)]} if name else {}
        self.wahl["wunsch"][f"{self.wahl['held']}|{self.wahl['build']}"] = neu
        self.auswahl_anwenden()

    def wählen(self, name, wert):
        if name in ("ausgabe", "stimme"):
            self.stimmwunsch = None  # überholt
            sprecher = wert if name == "stimme" else self.wahl[self.stimmfeld()]
            if (name == "stimme" or wert == "Stimme") and not self.stimme_da(sprecher, "wählen", [name, wert]):
                return
        if name == "modus" and wert != self.wahl["modus"]:  # jeder Modus behält seinen angefangenen Lauf
            for feld, leer in (("lauf", []), ("zuletzt", 0)):
                self.wahl[f"{feld}_{self.wahl['modus']}"] = self.wahl[feld]
                self.wahl[feld] = self.wahl.pop(f"{feld}_{wert}", leer)
            self.gezählt, self.angebot, self.genommen, self.offen = True, [], [], 0
            self.runde, self.runden, self.bis_hier = 0, [], 0
        self.wahl[self.stimmfeld() if name == "stimme" else name] = wert
        if name == "teilen" and self.verbindung:
            self.verbindung |= {"stand": {"An": "unterwegs", "Weg": "löscht"}.get(wert)}
            self.später = 0  # wer selbst klickt, wartet nicht
            self.anstoß.set()
        if name == "zählen" and self.verbindung:
            self.verbindung |= {"aktive": None}  # bis der Server antwortet
            self.anstoß.set()
        if name in ("sprache", "modus", "held", "waffe", "build"):  # der alte Rat gilt nicht mehr
            self.tipp, self.karten, self.beste = self.bereit(), [], None
        elif name == "erkennung" and self.tipp == self.schritt:
            self.tipp = self.bereit()
        if name == "sprache" and self.wahl["ausgabe"] == "Stimme" and self.stimme.fehlt(self.wahl[self.stimmfeld()]):
            self.wahl["ausgabe"] = "Overlay"  # bis die Stimme für diese Sprache da ist
            self.befehle.put(("wählen", ["ausgabe", "Stimme"]))
        self.auswahl_anwenden()
        if name == "thema":
            self.rahmen_färben()
        if name == "größe":
            self.vergrößern()
        if name in ("stimme", "tempo", "laut") and not self.stimme.fehlt(self.wahl[self.stimmfeld()]):  # den angezeigten Text zur Probe
            self.vorlesen(self.tipp)

    def stimme_da(self, sprecher, *befehl):
        """Ob es die Stimme schon auf dem PC gibt. Sonst lädt die App sie und führt den Befehl danach noch einmal aus."""
        if not (fehlt := self.stimme.fehlt(sprecher)):
            return True
        self.stimmwunsch = befehl
        if not self.stimme_lädt:  # sonst ist sie nach der laufenden dran
            self.stimme_lädt = {"name": sprecher, "mb": round(sum(d[2] for d in fehlt) / 1e6), "prozent": 0}
            threading.Thread(target=self.dateien_laden, args=(fehlt, STIMMEN, "stimme"), daemon=True).start()
        self.anzeigen()
        return False

    def dateien_laden(self, dateien, ordner, was):
        """Läuft in einem eigenen Thread."""
        gesamt, fertig, fehler = sum(d[2] for d in dateien), 0, None
        try:
            for name, adresse, größe, summe in dateien:
                update.laden(adresse, ordner / name, größe, summe, gebremst=lambda: self.läuft,
                             melden=lambda da: self.befehle.put((f"{was}_lädt", [(fertig + da) * 100 // gesamt])))
                fertig += größe
        except (OSError, ValueError, http.client.HTTPException) as grund:
            logging.warning("%s nicht geladen: %s", was, fehler := f"{type(grund).__name__}: {grund}")
        self.befehle.put((f"{was}_fertig", [fehler]))

    def auswahl_anwenden(self):
        held, waffe = self.wahl["held"], self.wahl["waffe"]
        self.eigene = wissen.eigenschaften(held) if held in wissen.descendant_namen() else set()
        if waffe in MUNITION_VON:
            self.eigene |= {waffe, MUNITION_VON[waffe]}
        self.letzter = None  # dieselbe Auswahl darf neu bewertet werden
        if self.wahl["ausgabe"] == "Stimme":
            self.stimme.sprechen(self.wahl[self.stimmfeld()])
        self.wahl_speichern()
        self.anzeigen()

    def wahl_speichern(self):
        try:
            wissen.schreiben(EINSTELLUNGEN, json.dumps(self.wahl, ensure_ascii=False).encode("utf-8"))
        except OSError as fehler:  # etwa vom Virenscanner gesperrt: die nächste Änderung speichert wieder alles
            self.meldungen.put(("nicht_gespeichert", {"fehler": fehler}))

    def loadout(self, held):
        return self.wahl.get("loadouts", {}).get(held)

    def loadout_merken(self, held, loadout):
        """Ein Loadout je Descendant. Unbekannte Namen fallen weg, die Zahl der Plätze ist begrenzt."""
        if held not in wissen.descendant_namen():
            return
        waffen, module = {w["name"] for w in wissen.waffen()}, {m["name"] for m in wissen.modulliste()}

        def namen(liste, plätze):
            return [n for n in dict.fromkeys(liste) if n in module][:plätze]

        self.wahl["loadouts"] = self.wahl.get("loadouts", {}) | {held: {
            "module": namen(loadout["module"], MODULPLÄTZE),
            "waffen": [{"name": w["name"], "module": namen(w["module"], WAFFENMODULE)} if w and w["name"] in waffen else None
                       for w in loadout["waffen"][:3]]}}
        self.wahl_speichern()
        self.anzeigen()

    def preset(self, name):
        """Der gespeicherte Build mit diesem Namen, Groß und Klein ist egal."""
        return next((p for p in self.wahl.get("presets", []) if p["name"].casefold() == name.casefold()), None)

    def presets_merken(self, presets):
        self.wahl["presets"] = presets
        self.wahl_speichern()
        self.anzeigen()

    def preset_speichern(self, name):
        """Was auf der Seite „Build“ gerade eingestellt ist, unter einem Namen. Denselben Namen gibt es nur einmal."""
        name, held = " ".join(name.split())[:PRESETNAME], self.wahl["held"]
        if not name or held not in wissen.descendant_namen():
            return
        neu = {"name": name, "held": held, "build": self.wahl["build"], "waffe": self.wahl["waffe"]} | (
            self.loadout(held) or {"module": [], "waffen": [None, None, None]})
        alt, presets = self.preset(name), self.wahl.get("presets", [])
        self.presets_merken([neu if p is alt else p for p in presets] if alt else [*presets, neu])

    def preset_laden(self, name):
        if (p := self.preset(name)) and p["held"] in wissen.descendant_namen():
            self.wahl |= {"build": p["build"], "waffe": p["waffe"]}
            self.loadout_merken(p["held"], p)
            self.wählen("held", p["held"])

    def preset_umbenennen(self, alt, neu):
        neu, p = " ".join(neu.split())[:PRESETNAME], self.preset(alt)
        if p and neu and self.preset(neu) in (None, p):
            self.presets_merken([x | {"name": neu} if x is p else x for x in self.wahl["presets"]])

    def preset_löschen(self, name):
        weg = self.preset(name)
        self.presets_merken([p for p in self.wahl.get("presets", []) if p is not weg])

    def vorlesen(self, text):
        self.stimme.sprechen(self.wahl[self.stimmfeld()], text, self.wahl["tempo"], self.wahl["laut"])

    def passende(self):
        """Die Läufe, aus denen die App für die jetzige Auswahl lernt."""
        return [a for a in self.läufe if (a["held"], a["build"], a.get("modus", "Trials") == "Onslaught")
                == (self.wahl["held"], self.wahl["build"], self.wahl["modus"] == "Onslaught")]

    def karte_zählen(self):
        """Eine Karte wurde genommen: die angeklickte, sonst die unter der Maus, sonst nimmt die App die empfohlene an."""
        self.angebot = self.angeklickt() or self.angebot
        self.gezählt, self.genommen, self.wahl["zuletzt"] = True, self.angebot, time.time()
        if self.aufnahme:
            self.aufnahme.karten.append([round(time.time() - self.aufnahme.beginn), self.genommen[0]["name"]])
        self.genommene_eintragen()

    def angeklickt(self):
        """Die Karten im Moment des letzten Klicks, die angeklickte zuerst. None, wenn keiner auf einer Karte war."""
        klicks = [self.klicks.letzte.pop() for _ in range(len(self.klicks.letzte))]  # der neueste zuerst
        onslaught = self.wahl.get("modus") == "Onslaught"
        for maus, bereich, bild in klicks:
            möglich = lagen(bild, bereich)
            bild, bereich = möglich[min(self.lage, len(möglich) - 1)]
            if kopf_lesen(bild, self.ocr, onslaught) is None:
                continue  # schon wieder im Spiel: Das war ein Schuss
            karten = beste_karte(bild, self.ocr, BUILDS[self.wahl["build"]], self.liste_onslaught if onslaught else self.liste,
                                 self.eigene, self.wahl["lauf"], self.passende(), self.wunsch())
            for auswahl in (karten, self.angebot):  # unter der Maus leuchtet die Karte auf und ist dann nicht immer lesbar
                sortiert = self.unter_maus_zuerst(auswahl, maus, bereich, bild)
                if sortiert and self.unter_maus(sortiert[0], maus, bereich, bild):
                    return sortiert
        return None

    def genommene_eintragen(self):
        self.beendet = None
        self.wahl["lauf"].append({k: self.genommen[0][k] for k in ("name", "merkmale", "stärken")} | {"held": self.wahl["held"]})
        self.auswahl_anwenden()

    def andere_karte(self):
        """F10: Es war nicht die angenommene Karte, sondern die nächste (mehrmals drücken geht)."""
        if not self.gezählt:
            self.auswerten(False)  # vielleicht ist die Auswahl gerade erst zugegangen
        if not self.gezählt and not self.auf:  # Auswahl zu, aber der Rand ist noch nicht lesbar
            self.karte_zählen()
        if not self.genommen:
            return
        self.genommen.append(self.genommen.pop(0))
        self.wahl["lauf"].pop()
        if self.aufnahme and self.aufnahme.karten:
            self.aufnahme.karten[-1][1] = self.genommen[0]["name"]
        self.genommene_eintragen()
        self.ausgeben(self.text("gemerkt", name=self.genommen[0]["name"]))
        self.nächstes = time.monotonic() + 2  # erst lesen lassen, dann kommt der Rat zur nächsten Auswahl

    def lauf_eintrag(self, karten, gut):
        held = karten[-1].get("held") or self.wahl["held"]  # gespielt hat ihn die Figur bei der letzten Karte, auch wenn jetzt schon die nächste gewählt ist
        return {"held": held, "waffe": self.wahl["waffe"], "build": self.wahl["build"], "modus": self.wahl["modus"], "gut": gut,
                "karten": [k["name"] for k in karten], "loadout": self.loadout(held), "zeit": time.strftime("%Y-%m-%d %H:%M")}

    def lauf_speichern(self, lauf, karten, eintrag=None):
        try:
            wissen.zeile_anhängen(LÄUFE, lauf)
        except OSError as fehler:  # der Lauf bleibt stehen, ein neuer Klick versucht es wieder
            self.meldungen.put(("nicht_gespeichert", {"fehler": fehler}))
            return False
        self.läufe.append(lauf)
        self.beendet = lauf, karten, eintrag
        return True

    def lauf_beenden(self, gut):
        karten = self.wahl["lauf"]
        if not karten or self.lauf_speichern(self.lauf_eintrag(karten, gut), karten):
            self.neuer_lauf()

    def lauf_fertig(self, bis=None):
        """Der Lauf ist vorbei, das Urteil fehlt noch. bis: So viele Karten gehören dazu, die übrigen schon zum nächsten Lauf."""
        karten, rest = self.wahl["lauf"][:bis], self.wahl["lauf"][len(self.wahl["lauf"][:bis]):]
        self.runde, self.runden, self.bis_hier = 0, [], 0
        if not karten:
            return
        self.wahl["fertig"] = [*self.wahl["fertig"], {"lauf": self.lauf_eintrag(karten, None), "karten": karten}][-20:]
        self.beendet = None
        if rest:
            self.wahl["lauf"] = rest
            self.auswahl_anwenden()
        else:
            self.neuer_lauf()
        if not self.auf:  # sonst liegt gerade ein Kartenrat über dem Spiel
            if self.wahl["ausgabe"] == "Overlay":
                self.tipp, self.karten, self.beste = self.text("lauf_frage"), [], None
                self.anzeigen()
                self.overlay.fragen(self.text("frage_titel"), [("👍", self.text("ja"), "F9", "#3ee08f"), ("👎", self.text("nein"), "F10", "#ff5c5c")], 20)
            else:
                self.hinweis("lauf_frage_tasten" if self.wahl["ausgabe"] == "Stimme" else "lauf_frage")
            if self.wahl["ausgabe"] != "Fenster":
                self.frage_bis = time.monotonic() + 20

    def frage_schließen(self):
        self.frage_bis = 0
        self.overlay.frage_weg()

    def fertig_werten(self, eintrag, gut):
        """Das Urteil zu einem Lauf, dessen Ende die App selbst bemerkt hat. None: Er zählt nicht."""
        self.frage_bis = 0  # das Kärtchen im Spiel schließt, wer hierher ruft
        if eintrag not in self.wahl["fertig"]:  # doppelt geklickt
            return
        if gut is not None and not self.lauf_speichern(eintrag["lauf"] | {"gut": gut}, eintrag["karten"], eintrag):
            return
        self.wahl["fertig"].remove(eintrag)
        if not self.karten:
            self.tipp = self.bereit()
        self.auswahl_anwenden()

    def ende_suchen(self, bild):
        """Bemerkt, dass der Lauf vorbei ist: am Schlussbild oder, falls das niemand sah, an einer kleineren Runde."""
        if lauf_vorbei(bild, self.ocr):
            self.lauf_fertig()
        elif self.wahl["modus"] == "Trials" and (runde := runde_lesen(bild, self.ocr)):
            self.runden = [*self.runden, runde][-3:]
            if self.runden != [runde] * 3:  # eine einzelne Zahl kann verlesen sein
                return
            if runde < self.runde:
                self.lauf_fertig(self.bis_hier)
            self.runde, self.bis_hier = runde, len(self.wahl["lauf"])

    def karte_weg(self, stelle, name):
        """Eine falsch gemerkte Karte aus dem Lauf nehmen."""
        lauf = self.wahl["lauf"]
        if stelle < len(lauf) and lauf[stelle]["name"] == name:  # inzwischen kann eine dazugekommen sein
            lauf.pop(stelle)
            self.genommen = []  # F10 würde sonst die falsche Karte ersetzen
            self.auswahl_anwenden()

    def eintrag_ändern(self, art, alt, *wert):
        """Ein Lauf bekommt ein anderes Urteil, eine Aufnahme einen anderen Schaden. Ohne Wert wird der Eintrag gelöscht."""
        datei, liste, feld = (LÄUFE, self.läufe, "gut") if art == "lauf" else (SCHÄDEN, self.schäden, "schaden")
        if alt not in liste:
            return
        stelle, neu = liste.index(alt), [alt | {feld: w} for w in wert]
        try:
            wissen.zeile_ersetzen(datei, alt, neu)
        except OSError as fehler:
            self.meldungen.put(("nicht_gespeichert", {"fehler": fehler}))
            return
        liste[stelle:stelle + 1] = neu
        if art == "lauf":
            self.beendet = None  # "Rückgängig" fände die Zeile nicht mehr
        self.anzeigen()

    def video_öffnen(self, name):
        pfad = VIDEOS / name
        if name in {s.get("video") for s in self.schäden} and pfad.exists():
            try:
                os.startfile(pfad)
            except OSError:  # kein Programm für .mkv
                os.startfile(VIDEOS)
        else:
            self.hinweis("video_fehlt")

    def rückholbar(self):
        return bool(self.beendet and (self.beendet[2] or not self.wahl["lauf"] and self.beendet[0]["modus"] == self.wahl["modus"]))

    def lauf_zurückholen(self):
        """Der Klick auf "Lauf war gut" oder "schlecht" war ein Versehen."""
        if not self.rückholbar():
            return
        lauf, karten, eintrag = self.beendet
        try:
            zeile = json.dumps(lauf, ensure_ascii=False).encode("utf-8") + b"\n"
            wissen.schreiben(LÄUFE, LÄUFE.read_bytes().removesuffix(zeile))
        except OSError as fehler:  # der Lauf bleibt beendet, ein neuer Klick versucht es wieder
            self.meldungen.put(("nicht_gespeichert", {"fehler": fehler}))
            return
        self.läufe.pop()
        if eintrag:
            self.wahl["fertig"].append(eintrag)
        else:
            self.wahl["lauf"] = karten
        self.beendet = None
        self.auswahl_anwenden()

    def overlay_probe(self):
        """Zeigt das echte Overlay mit erfundenen Karten auf dem Hauptbildschirm."""
        breite, höhe = win32api.GetSystemMetrics(0), win32api.GetSystemMetrics(1)
        karten = [{"platz": platz, "mitte": breite / 2 + (platz - 2) * 340 * höhe / 1080, "punkte": punkte, "gut": gut, "schwächt": schwächt}
                  for platz, punkte, gut, schwächt in ((2, 9, self.text("wert_krit"), []), (1, 4, "", []),
                                                        (3, 0, "", [self.text("wert_magazin")]))]
        self.overlay.umrahmen(*self.markierungen(karten, 0, "", (0, 0, breite, höhe), Image.new("1", (breite, höhe))))
        self.overlay.ende = time.monotonic() + 4
        self.nächstes = max(self.nächstes, self.overlay.ende)  # sonst blendet der nächste Blick aufs Spiel es aus

    def neuer_lauf(self):
        self.wahl["lauf"], self.angebot, self.genommen, self.gezählt = [], [], [], True
        self.runde, self.runden, self.bis_hier = 0, [], 0
        self.auswahl_anwenden()

    def aufnehmen(self):
        """F7 oder Knopf: Aufnahme starten oder beenden."""
        if self.aufnahme:
            self.aufnahme_beenden()
        elif self.ausstehend:
            self.hinweis("wertet_aus")
        elif not aufnahme.shutil.which("ffmpeg"):
            self.hinweis("kein_ffmpeg")
        elif not (fenster := aufnahme.spiel_suchen()):
            self.hinweis("kein_spiel")
        else:
            try:
                self.aufnahme = aufnahme.Aufnahme(fenster, VIDEOS / time.strftime("%Y-%m-%d %H-%M-%S.mkv"))
                self.hinweis("aufnahme_läuft")
            except OSError as fehler:
                self.hinweis("aufnahme_kaputt", grund=fehler)

    def schaden_eintrag(self):
        a = self.aufnahme
        return {k: self.wahl[k] for k in ("held", "waffe", "build", "modus")} | {
            "dauer": round(time.time() - a.beginn), "schaden": None, "karten": a.karten, "loadout": self.loadout(self.wahl["held"]), "video": a.pfad.name,
            "zeit": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(a.beginn))}

    def aufnahme_beenden(self):
        """Das Auswerten dauert, darum läuft es nebenher. Das Ergebnis holt takt() ab."""
        fertig, self.ausstehend, self.aufnahme = self.aufnahme, self.schaden_eintrag(), None

        def auswerten():
            ergebnis, ocr = (False, ""), None
            try:
                if fertig.stoppen():
                    ergebnis = True, None
                    ocr = Texterkennung(nebenher=True)
                    ergebnis = True, aufnahme.auswerten(fertig.pfad, ocr)
                else:
                    ergebnis = False, fertig.grund
            except Exception:  # das Video bleibt, der Schaden gilt als nicht erkannt
                logging.exception("Schaden nicht ausgewertet")
            finally:
                self.ausgewertet.put(ergebnis)
                if ocr:
                    ocr.schließen()

        threading.Thread(target=auswerten, daemon=True).start()
        self.hinweis("aufnahme_fertig")

    def schaden_speichern(self, eintrag):
        try:
            wissen.zeile_anhängen(SCHÄDEN, eintrag)
        except OSError as fehler:
            self.meldungen.put(("nicht_gespeichert", {"fehler": fehler}))
        self.schäden.append(eintrag)

    def hinweis(self, schlüssel, **werte):
        """Kurze Meldung, ohne die angezeigten Karten zu verwerfen."""
        text = self.text(schlüssel, **werte)
        if not self.auf or self.nur_f8() or not spielfenster():
            self.tipp, self.karten, self.beste = text, [], None
        self.letzter = None  # eine offene Auswahl wird danach wieder umrahmt
        self.anzeigen()
        self.ansagen(text)
        self.nächstes = max(self.nächstes, time.monotonic() + 3)  # erst lesen lassen, dann kommt der Kartenrat wieder

    def ansagen(self, text):
        if self.wahl["ausgabe"] == "Overlay":
            self.overlay.zeigen(text)
        elif self.wahl["ausgabe"] == "Stimme":
            self.vorlesen(text)

    def ausgeben(self, text, karten=(), beste=None):
        self.tipp, self.karten, self.beste = text, karten, beste
        self.anzeigen()
        if self.wahl["ausgabe"] == "Overlay":
            self.overlay_zeigen()
        elif self.wahl["ausgabe"] == "Stimme":
            self.vorlesen(text)

    def overlay_zeigen(self):
        if self.karten:
            self.overlay.umrahmen(*self.marken)
        else:
            self.overlay.zeigen(self.tipp)

    def befehl(self, name, werte):
        if name == "wählen":
            self.wählen(*werte)
        elif name == "wunsch":
            self.wünschen(*werte)
        elif name == "lauf":
            self.lauf_beenden(*werte)
        elif name == "effekt_neu":  # von effekte.Anzeige, die nächsten beiden auch
            self.wahl["effekte"].append(werte[0])
            self.effekte_geändert()
        elif name == "effekt_dauer":
            self.effekte_ändern(werte[0], dauer=werte[1])
        elif name == "effekt_platz":
            self.effekte_ändern(werte[0], platz=werte[1] and effekte.platz_prüfen(werte[1]))
        elif name == "effekt_name":
            self.effekte_ändern(werte[0], name=str(werte[1]).strip()[:40])
        elif name == "effekt_weg":
            self.effekte_ändern(werte[0], weg=True, platz=None)  # sie bleibt bekannt, sonst käme sie beim nächsten Auftauchen wieder
        elif name == "effekte_zurück":
            for e in self.wahl["effekte"]:
                e.pop("weg", None)
            self.effekte_geändert()
        elif name == "fertig_werten":
            self.frage_schließen()
            self.fertig_werten(*werte)
        elif name == "rückgängig":
            self.lauf_zurückholen()
        elif name == "karte_weg":
            self.karte_weg(*werte)
        elif name == "eintrag":
            self.eintrag_ändern(*werte)
        elif name == "video":
            self.video_öffnen(*werte)
        elif name == "gelesen":
            if not self.karten:
                self.tipp = self.bereit()
                self.anzeigen()
        elif name == "probe":
            self.overlay_probe()
        elif name == "stimmprobe":
            if self.stimme_da(self.wahl[self.stimmfeld()], "stimmprobe", []):
                self.vorlesen(self.tipp)
        elif name == "modell_laden":
            if self.modell_lädt is None and not (MODELL / "modell.onnx").exists():
                self.modell_lädt = 0
                fehlt = [d for d in MODELLDATEIEN if not (MODELL / d[0]).exists()]
                threading.Thread(target=self.dateien_laden, args=(fehlt, MODELL, "modell"), daemon=True).start()
                self.anzeigen()
        elif name == "modell_lädt":
            self.modell_lädt = werte[0]
            self.anzeigen()
        elif name == "modell_fertig":
            self.modell_lädt = None
            self.einblenden("modell_fehler", fehler=werte[0]) if werte[0] else self.einblenden("modell_da")
            self.anzeigen()
        elif name == "stimme_lädt":
            self.stimme_lädt["prozent"] = werte[0]
            self.anzeigen()
        elif name == "stimme_fertig":
            wunsch, self.stimme_lädt, self.stimmwunsch = self.stimmwunsch, None, None
            if werte[0]:
                self.einblenden("stimme_fehler", fehler=werte[0])
            elif wunsch:
                self.befehl(*wunsch)
            self.anzeigen()
        elif name == "update":  # von aktuell_halten
            self.update = dict(zip(("stand", "version", "prozent"), werte))
            self.anzeigen()
        elif name == "update_suchen":
            self.suchen.set()
        elif name == "verbunden":  # von beim_server_melden
            if self.verbindung != (neu := dict(zip(("aktive", "stand", "geteilt"), werte))):
                self.verbindung = neu
                self.anzeigen()
        elif name == "teilen_löschen":
            self.wählen("teilen", "Weg")
        elif name == "teilen_gelöscht":
            if self.wahl["teilen"] == "Weg":
                self.wählen("teilen", "Aus")
            self.einblenden("teilen_gelöscht")
        elif name == "neustart":
            self.neustart = True
            self.fenster.destroy()
        elif name == "einsetzen":
            self.einsetzen_für(*werte)
        elif name == "loadout":
            self.loadout_merken(*werte)
        elif name in ("preset_speichern", "preset_laden", "preset_umbenennen", "preset_löschen"):
            getattr(self, name)(*werte)
        elif name == "aufnahme":
            self.aufnehmen()
        elif name == "ordner":
            ordner = SICHERUNGEN if werte else VIDEOS
            ordner.mkdir(exist_ok=True)
            os.startfile(ordner)
        elif name in ("sichern", "zurückholen", "läufe_löschen"):
            try:
                getattr(self, name)(*werte)
                self.einblenden(f"{name}_fertig")
            except OSError as fehler:
                self.meldungen.put(("nicht_gespeichert", {"fehler": fehler}))
        elif name == "bericht":
            self.bericht_kopieren()
        elif name == "fehler":
            logging.error("Im Fenster: %s", str(werte[0])[:500])
        elif name == "pause":
            self.pause = not self.pause
            if self.tipp == self.schritt:
                self.tipp = self.bereit()
            self.anzeigen()
        elif name == "quelle":
            # nur Adressen aus der eigenen Datei, auch verschachtelte (Einstufungen, überholte Builds)
            if werte[0].startswith("https://") and (json.dumps(werte[0]) in json.dumps(self.top)
                                                      or self.spielwissen and any(werte[0] in e["quelle"] for e in self.spielwissen.einträge)):
                webbrowser.open(werte[0])
        elif name == "deuten":
            self.denker.submit(self.deuten, *werte)
        elif name == "gedeutet":
            self.fenster.run_js(f"gedeutet({', '.join(map(json.dumps, werte))})")
        elif name == "daten":  # daten_pflegen hat neue geholt
            wissen.descendant_namen.cache_clear()
            wissen.bilder.cache_clear()
            if self.geladen:  # sonst kommen sie gleich mit "bereit"
                self.anzeigen()
                self.daten_schicken()
        else:  # "bereit": die Seite ist geladen
            self.geladen = True
            self.vergrößern()
            self.anzeigen()
            self.daten_schicken()

    def deuten(self, nummer, frage, sprache, ohne=(), streng=False):
        """Läuft im eigenen Thread. Antwortet immer, sonst wartet der Chat ewig. sprache: ob die Frage englisch ist, egal wie die App steht"""
        gemeint, sicher, einträge, vektor, thema = None, False, [], None, None
        frage = re.sub(r"\btra(il|li)s?\b", "Trials", frage, flags=re.I)
        try:
            import verstehen
            if not self.spielwissen:
                self.spielwissen = verstehen.Spielwissen(ORDNER / "spielwissen.json", {re.sub("^Ultimate-", "", h["name"]).lower() for h in wissen.helden()},
                                                         time.strftime("%Y-%m-%d"))
            if (MODELL / "modell.onnx").exists():
                try:
                    if not self.versteher:
                        self.versteher = verstehen.Verstehen(MODELL)
                        self.spielwissen.vektoren_laden(ORDNER / "spielwissen.npy")
                    vektor = self.versteher.vektor(frage)
                    if treffer := self.versteher.deuten(frage, vektor):
                        gemeint = treffer[sprache]
                except Exception:  # ein beschädigtes Modell darf nur das bessere Verstehen kosten
                    logging.exception("Frage nicht gedeutet")
            sicher, einträge = self.spielwissen.suchen(frage, vektor, ohne, streng)
            thema = self.spielwissen.genanntes_thema(frage)
        except Exception:
            logging.exception("Spielwissen nicht gelesen")
        self.befehle.put(("gedeutet", [nummer, gemeint, sicher, [
            {"frage": e["fragen"][sprache][0], "antwort": e["antwort"][sprache], "quelle": e["quelle"], "stand": e["stand"], "sicher": e["sicher"],
             "thema": self.spielwissen.thema(e, sprache)} for e in einträge], thema]))

    def daten_schicken(self):
        punkte = {"Trials": self.liste["namen"], "Onslaught": self.liste["onslaught"], "nur": self.liste["nur_mit_waffe"]}
        texte = {kürzel: {"t": {k: v[spalte] for k, v in TEXTE.items()}} | self.namen(spalte) for spalte, kürzel in enumerate(("de", "en"))}  # der Chat kann beides
        daten = (self.top, wissen.waffen(), wissen.modulliste(), wissen.helden(), punkte, texte)
        self.fenster.run_js(f"topLaden({', '.join(map(json.dumps, daten))})")

    def takt(self):
        sofort = False
        while not self.befehle.empty():
            self.befehl(*self.befehle.get())
        while not self.tasten.empty():
            taste = self.tasten.get()
            if taste == F8:
                sofort = True
            elif taste == F7:
                self.aufnehmen()
            elif taste in (F9, F10) and time.monotonic() < self.frage_bis and self.wahl["fertig"]:
                self.fertig_werten(self.wahl["fertig"][-1], taste == F9)
                if self.wahl["ausgabe"] == "Overlay":
                    self.overlay.beantwortet(taste == F10)
                else:
                    self.hinweis("lauf_war_gut" if taste == F9 else "lauf_war_schlecht")
            elif taste == F10:
                self.andere_karte()
            else:
                self.wählen("build", "Skill" if self.wahl["build"] == "Waffe" else "Waffe")
                self.ansagen(f"{self.text('stil')}: {self.text(self.wahl['build'])}")
        if self.aufnahme and not self.aufnahme.läuft():  # Spiel zu, Höchstdauer erreicht oder Fehler
            self.aufnahme_beenden()
        if not self.ausgewertet.empty():
            geklappt, schaden = self.ausgewertet.get()
            eintrag, self.ausstehend = self.ausstehend | {"schaden": schaden}, None
            if geklappt:
                self.schaden_speichern(eintrag)
            punkt = "," if self.wahl["sprache"] == "English" else "."
            self.hinweis("aufnahme_kaputt" if not geklappt else "schaden_da" if schaden is not None else "schaden_weg",
                         grund=schaden, schaden=f"{schaden:,}".replace(",", punkt) if geklappt and schaden is not None else "")
        if not self.stimme.fehler.empty():
            fehler = self.stimme.fehler.get()
            self.wahl["ausgabe"] = "Overlay"
            self.auswahl_anwenden()
            self.ausgeben(self.text("stimme_kaputt", fehler=f"{type(fehler).__name__}: {fehler}"))
        meldungen = []
        while not self.meldungen.empty():
            schlüssel, werte = self.meldungen.get()
            meldungen.append(self.text(schlüssel, **werte))
        if meldungen:
            self.tipp = " ".join(meldungen)
            self.anzeigen()
        if self.anzeige:
            self.anzeige.aktiv = not self.nur_f8()
        if time.monotonic() >= self.spielsuche:
            self.spiel_prüfen()
        if (self.einsetzen or self.modulseite) and time.monotonic() >= self.einsetzblick:
            self.einsetzblick = time.monotonic() + 0.4
            self.modulseite = self.einsetzen_zeigen()
        if sofort or (not self.nur_f8() and not self.modulseite and time.monotonic() >= self.nächstes):
            self.nächstes = time.monotonic() + 0.8
            self.auswerten(sofort)

    def einsetzen_für(self, ziel):
        """Blendet im Spiel Module ein. ziel: ein Descendant (sein Loadout samt Waffen), {"waffe": Name, "module": [Namen]} oder None (nicht mehr)."""
        self.einsetzen, self.eingesetzt = ziel, set()
        if not any(self.einsetzen_seiten()):
            self.einsetzen = None
        self.hilfe = einsetzen.Hilfe() if self.einsetzen else None
        self.modulseite, self.einsetzblick = False, 0
        self.einsetzen_weg()
        self.anzeigen()

    def einsetzen_seiten(self):
        """(Module für den Descendant, {Waffe: Module}), so wie sie jetzt im Loadout stehen."""
        if isinstance(self.einsetzen, dict):
            return [], {self.einsetzen["waffe"]: self.einsetzen["module"]}
        l = self.einsetzen and self.loadout(self.einsetzen) or {"module": [], "waffen": []}
        return l["module"], {w["name"]: w["module"] for w in l["waffen"] if w and w["module"]}

    def einsetzen_weg(self):
        if self.einsetzbild:
            self.overlay.weg()
            self.einsetzbild = None

    def einsetzen_zeigen(self):
        """Schreibt die fehlenden Module auf die leeren Plätze und neben ein Ancestors-Modul, wie gut es ist. Ob im Spiel gerade so eine Seite offen ist."""
        module, waffen = self.einsetzen_seiten()
        seiten = [self.einsetzen] * bool(module) + [*waffen]
        if self.einsetzen and not seiten:  # inzwischen geleert
            self.einsetzen_für(None)
            return False
        hilfe, bereich = self.hilfe, spielfenster()
        try:
            möglich = lagen(ImageGrab.grab(bereich, all_screens=True), bereich) if bereich else []
        except OSError:  # etwa bei Sperrbildschirm oder UAC-Abfrage
            möglich = []
        for bild, (links, oben, _, _) in möglich:
            passend = einsetzen.einpassen(bild)
            seite = bool(hilfe) and hilfe.sehen(passend, self.ocr, module, waffen)
            schilder = self.ancestors_schilder(passend, links, bild) if self.wahl["bewerten"] == "An" else []
            if seite or schilder:
                break
        else:
            if hilfe:
                hilfe.zu()
            self.einsetzen_weg()
            # ohne Infofenster bleibt sie auf der Modulseite wach, dort geht gleich das nächste auf
            return self.wahl["bewerten"] == "An" and any(einsetzen.reiter_offen(einsetzen.einpassen(b)) for b, _ in möglich)
        ziele, satz, fertig = self.einsetz_stand(module, waffen, seiten) if seite else ({}, "", False)
        f = bild.height / 1080
        neu = ziele, satz, schilder, f, links, oben
        if neu != self.einsetzbild or not self.overlay.rahmen.winfo_viewable():
            x, y = hilfe and hilfe.versatz or (0, 0)
            schilder = [(a - x, b - y, *rest) for a, b, *rest in schilder]
            self.overlay.einblenden(*einsetzen.bild_malen(ziele, satz, f, links + bild.width / 2 + x * f, oben + y * f, schilder))
            self.einsetzbild = neu
        self.overlay.ende = time.monotonic() + 2
        if fertig:  # der Satz bleibt noch kurz stehen
            self.einsetzen, self.hilfe, self.einsetzbild = None, None, None
            self.overlay.ende = self.nächstes = time.monotonic() + 4
            self.anzeigen()
        return not fertig

    def ancestors_schilder(self, bild, links, ganz):
        """Die Bewertung für jedes offene Infofenster eines Ancestors-Moduls. Der Build: was gerade gezeigt wird, sonst das Loadout."""
        if not (da := self.ancestors.lesen(bild, self.ocr)):
            return []
        try:
            maus = (win32api.GetCursorPos()[0] - links - ganz.width / 2) * 1080 / ganz.height + 960
        except win32api.error:  # Sperrbildschirm oder UAC-Abfrage
            maus = None
        held = da[0][2]
        module = self.einsetzen_seiten()[0] if self.einsetzen else []
        if not module:
            module = next((l["module"] for h in (self.wahl["held"], held, "Ultimate-" + held)
                           if h and einsetzen.gleicher_held(h, held) and (l := self.loadout(h)) and l["module"]), [])
        return self.ancestors.schilder(da, module, self.text, self.wahl["sprache"], maus)

    def einsetz_stand(self, module, waffen, seiten):
        """(Namen auf den Plätzen, Satz darunter, ob alles fertig ist)"""
        hilfe = self.hilfe
        ziele, fertig = hilfe.sichtbar, False
        voll = [m for m in hilfe.fehlt if m not in hilfe.ziele.values()]
        seite = hilfe.waffe if hilfe.waffe in waffen else self.einsetzen if hilfe.held and module and einsetzen.gleicher_held(hilfe.held, self.einsetzen) else None
        if hilfe.fehlt:
            self.eingesetzt.discard(seite)
        if not seite:
            ziele, satz = {}, self.text("einsetz_held", held=", ".join(seiten))
        elif not hilfe.fehlt:
            self.eingesetzt.add(seite)
            fertig, satz = self.eingesetzt >= {*seiten}, self.text("einsetz_gesperrt" if hilfe.gesperrt and any(hilfe.art(m) == "Trigger" for m in module) else "einsetz_fertig")
        elif voll and not hilfe.verdeckt:
            satz = self.text("einsetz_voll", namen=", ".join(voll))
        else:
            satz = self.text("einsetz_noch", zahl=len(hilfe.fehlt))
        return ziele, satz, fertig

    def auswerten(self, sofort):
        bereich = spielfenster()
        if not bereich:
            self.zurück = time.monotonic()
            self.frage_schließen()  # in der App steht sie weiter
            if self.overlay.rahmen.winfo_viewable():  # nicht über anderen Programmen stehen bleiben
                self.overlay.weg()
            if sofort:
                self.ausgeben(self.text("nicht_vorn"))
            return
        onslaught = self.wahl.get("modus") == "Onslaught"
        liste = self.liste_onslaught if onslaught else self.liste
        try:
            bild = ImageGrab.grab(bereich, all_screens=True)
        except OSError:  # etwa bei Sperrbildschirm oder UAC-Abfrage
            if sofort:
                self.ausgeben(self.text("kein_bild"))
            return
        try:
            maus = win32api.GetCursorPos()  # gleich zum Bild: Nach dem Lesen kann die Karte schon genommen sein
        except win32api.error:  # Sperrbildschirm oder UAC-Abfrage: dann gilt die empfohlene Karte
            maus = None
        if sofort:  # zum Nachsehen und Nachbessern
            try:
                bild.save(DATEN / "letztes_bild.png")
            except OSError as fehler:  # bewerten geht trotzdem
                self.meldungen.put(("nicht_gespeichert", {"fehler": fehler}))
        möglich = lagen(bild, bereich)
        if self.wahl["bewerten"] == "An" and not self.auf:
            passend = einsetzen.einpassen(möglich[0][0])
            if einsetzen.reiter_offen(passend) or ancestors.fenster_finden(passend):
                self.modulseite, self.einsetzblick = True, 0  # ab jetzt sieht takt öfter hin
                if not sofort:
                    return
        self.lage = min(self.lage, len(möglich) - 1)  # das Fenster kann seine Form geändert haben
        for lage in sorted(range(len(möglich)), key=lambda i: i != self.lage):  # die letzte zuerst
            offen = kopf_lesen(möglich[lage][0], self.ocr, onslaught)
            if offen is not None:
                self.lage = lage
                break
        if offen is None and (sofort or time.monotonic() >= self.modussuche):
            self.modussuche = time.monotonic() + 2  # selten, denn jedes Lesen kostet Zeit
            for lage, (ganz, _) in enumerate(möglich):
                if (offen := kopf_lesen(ganz, self.ocr, not onslaught)) is not None:
                    self.lage, onslaught = lage, not onslaught
                    liste = self.liste_onslaught if onslaught else self.liste
                    self.wählen("modus", MODI[onslaught])
                    break
        bild, bereich = möglich[self.lage]
        if offen is None and (sofort or not self.gezählt) and karten_bekannt(bild, self.ocr, liste):
            offen = 0  # Überschrift unlesbar, aber die Karten sind da
        self.auf = offen is not None
        if offen is None:
            self.lesbar = time.monotonic()  # die Frist beginnt mit der nächsten Auswahl
            if self.overlay.rahmen.winfo_viewable():
                self.overlay.weg()
            if sofort:
                self.ausgeben(self.text("keine_auswahl"))
            if not self.gezählt:
                if not onslaught:
                    self.auswahl_zu(bild)
                elif time.monotonic() - max(self.gesehen, self.zurück) > 1.5:  # ohne Wahl geht sie dort nicht zu; kurz weg ist sie nur beim Blenden
                    self.letzter = None
                    self.karte_zählen()
            self.effekte_benennen(bild)
            if self.wahl["lauf"] and (sofort or time.monotonic() >= self.endesuche):
                self.endesuche = time.monotonic() + 2
                self.ende_suchen(bild)
            if time.monotonic() - self.gesehen < 3:  # beim Würfeln ist die Überschrift kurz weg
                self.nächstes = time.monotonic() + 0.2
            return
        if time.monotonic() - self.gesehen > 3:  # App gerade gestartet, Pause oder anderes Fenster: Frist neu beginnen
            self.lesbar = time.monotonic()
        self.gesehen = time.monotonic()
        self.frage_schließen()  # die nächste Kartenauswahl geht vor
        self.nächstes = time.monotonic() + 0.4  # bei offener Auswahl öfter hinsehen, wegen Maus und Würfen
        if not self.gezählt and 0 < offen < self.offen:  # gleich die nächste Auswahl, ohne Pause
            self.karte_zählen()
        if self.wahl["lauf"] and time.time() - self.wahl["zuletzt"] > NEUER_LAUF_NACH:
            self.lauf_fertig()  # das Ende hat niemand gesehen: Alte Karten sollen nicht mehr mitzählen
        karten = beste_karte(bild, self.ocr, BUILDS[self.wahl["build"]], liste, self.eigene,
                             self.wahl["lauf"], self.passende(), self.wunsch())
        namen = [k["name"] for k in sorted(karten, key=lambda k: k["platz"])]
        hell = kopf_helligkeit(bild, onslaught)
        ruhig = gleiche_namen(namen, self.gelesen) and abs(hell - self.hell) <= 3
        self.gelesen, self.hell = namen, hell
        if karten and ruhig:
            self.lesbar = time.monotonic()
        verdeckt = (onslaught and ruhig and self.gezählt and self.genommen and self.wahl["lauf"]
                    and gleiche_namen(namen, [k["name"] for k in sorted(self.genommen, key=lambda k: k["platz"])]))
        if verdeckt:
            # Dieselben drei Karten sind wieder da: Die Auswahl war nur verdeckt, etwa vom Menü.
            self.wahl["lauf"].pop()
            if self.aufnahme and self.aufnahme.karten:
                self.aufnahme.karten.pop()
            self.genommen = []
            self.auswahl_anwenden()
        gewechselt = self.gezählt or not set(namen) & {k["name"] for k in self.angebot}
        geurteilt = ruhig or sofort or time.monotonic() - self.lesbar >= 3
        if onslaught and not self.gezählt and gewechselt and len(karten) == 3 and ruhig:
            self.karte_zählen()  # Austauschen ändert nur eine Karte: Drei neue sind schon die nächste Auswahl
        if karten and geurteilt or gewechselt and not onslaught and bekannt(karten, liste):
            # Neue Karten gelten sofort, sonst zählt bei einer schnellen Wahl eine von vor dem Würfeln.
            # Zahl unlesbar: Bei derselben Auswahl gilt die alte weiter.
            if self.gezählt and not verdeckt:
                self.gerollt = set()
            elif not self.gezählt and len(karten) == len(self.angebot) == 3:
                vorher = {k["platz"]: k["name"] for k in self.angebot}
                self.gerollt |= {k["platz"] for k in karten if andere(k["name"], vorher.get(k["platz"], k["name"]), liste)}
            self.offen, self.gezählt = offen or (1 if self.gezählt else self.offen), False
            self.angebot = self.unter_maus_zuerst(karten, maus, bereich, bild)
        if not sofort and not (karten and ruhig) and time.monotonic() - self.lesbar < 3:
            # Karten blenden ein oder werden gewürfelt: Ein alter Rahmen gilt nicht mehr, und geurteilt wird erst,
            # wenn sie stillstehen. Nach 3 Sekunden urteilt sie trotzdem.
            if self.overlay.rahmen.winfo_viewable():
                self.overlay.weg()
            self.nächstes = time.monotonic() + 0.1
            return
        if karten:
            k = karten[0]
            # In Onslaught hat jede Karte ihren eigenen Knopf. Die beste gibt man nur her, wenn sie auch nichts taugt.
            # Darum kostet Austauschen nichts, und es lohnt sich auch neben einer guten Karte.
            frei = tauschbar(bild, karten) if onslaught else []
            tausch = [c for c in frei if c is not k or k["punkte"] <= 1]
            noch = {c["platz"]: ROLLEN - (c["platz"] in self.gerollt) for c in tausch}
            würfe = sum(noch.values()) if onslaught else würfe_übrig(bild)
            vorher = self.marken
            knapp = self.text("knapp") if (karten[1]["punkte"], karten[1]["schwächt"]) == (k["punkte"], k["schwächt"]) else ""
            # Mit mehreren Würfen lohnt es sich, auch eine halbwegs gute Karte liegen zu lassen.
            mut = self.wahl.get("mut", "Normal")
            grenze = liste["austauschen_bis"][mut] if onslaught else liste["neu_würfeln_bis"][mut][würfe > 1]
            rat = "würfeln" if würfe and k["punkte"] <= grenze else "nimm"
            if rat == "nimm":
                satz = "notfalls" if k["punkte"] <= 1 else rat  # wie das Schild im Overlay
            else:
                satz = "zocken" if k["punkte"] >= GEHT_AB else rat
            if tausch and rat == "würfeln":
                satz, k = "tauschen", tausch[-1]
            tipp = self.text(satz, würfe=würfe, **k) + (knapp if satz not in ("zocken", "tauschen") else "")
            if k is not karten[0] and karten[0]["punkte"] > 1:
                tipp += self.text("behalten", **karten[0])
            if not (self.wahl.get("held") and self.wahl.get("waffe")):
                tipp += f". {self.text('ohne_wahl')}"
            beste = k["platz"] if rat == "nimm" else None
            self.marken = self.markierungen(karten, würfe if rat == "würfeln" else 0, knapp, bereich, bild,
                                           k if satz == "tauschen" else None, noch)
        else:
            tipp, beste = self.text("keine_karten"), None
        if sofort or tipp != self.letzter:
            self.ausgeben(tipp, karten, beste)
        elif karten != self.karten:  # gleicher Rat, aber andere Karten daneben
            self.karten = karten
            self.anzeigen()
        self.letzter = tipp
        if self.wahl["ausgabe"] == "Overlay":  # stehen lassen, solange die Auswahl offen ist
            if not self.overlay.ende or karten and self.marken != vorher:
                self.overlay_zeigen()
            self.overlay.ende = time.monotonic() + (8 if self.nur_f8() else 2)  # ohne automatisches Lesen verlängert das nächste Bild nichts

    def markierungen(self, karten, würfe, knapp, bereich, bild, tausch=None, noch={}):
        """Was das Overlay umrahmt: die beste Karte oder, wenn würfe > 0, den Reroll-Knopf. Rot: Schadet dem Lauf."""
        f, mitte = bild.height / 1080, bild.width / 2

        def marke(x, halb, oben, unten, text, farbe):
            return ((bereich[0] + x - halb * f, bereich[1] + oben * f, bereich[0] + x + halb * f,
                     bereich[1] + unten * f), text, farbe)

        def um_karte(karte, text, farbe, halb=163, oben=277, unten=802):
            raster = 170 * f  # Karten stehen in festem Abstand
            return marke(mitte + round((karte["mitte"] - mitte) / raster) * raster, halb, oben, unten, text, farbe)
        beste, schwach = karten[0], self.text("grund_schwach")
        if tausch:
            grund = self.text("grund_tauschen", würfe=noch[tausch["platz"]])
            marken = [um_karte(tausch, f"{self.text('schild_tauschen')}\n{grund}", "#ffc83d", 157, 844, 916)]
            if tausch is not beste and beste["punkte"] > 1:
                was = self.text("grund_gut", was=beste["gut"]) if beste["gut"] else self.text("grund_beste", build=self.text(self.wahl["build"]))
                marken.append(um_karte(beste, f"{self.text('schild_behalten')}\n{was}", "#3ee08f"))
        elif würfe:
            if beste["punkte"] >= GEHT_AB:
                schwach = self.text("grund_zocken", platz=beste["platz"])
            marken = [marke(mitte, 157, 870, 934, f"{self.text('schild_würfeln', würfe=würfe)}\n{schwach}",
                            "#ffc83d")]
        elif beste["punkte"] <= 1:
            marken = [um_karte(beste, f"{self.text('schild_notfalls')}\n{(beste['schwächt'] or [schwach])[0]}", "#ffc83d")]
        else:
            grund = (self.text("grund_gut", was=beste["gut"]) if beste["gut"]
                     else self.text("grund_beste", build=self.text(self.wahl["build"])))
            marken = [um_karte(beste, f"{self.text('schild_nimm')}{knapp}\n{grund}", "#3ee08f")]
        marken += [um_karte(k, f"{self.text('schild_schlecht')}\n{k['schwächt'][0]}", "#ff5c5c")
                   for k in karten if k["schwächt"] and (
                       k is not beste or würfe and beste["punkte"] < (2 if tausch else GEHT_AB))]
        marken += [um_karte(k, self.text("schild_noch", würfe=noch[k["platz"]]), "#c9d3d8", 66, 844, 916)
                   for k in karten if noch and k["platz"] in noch and k is not tausch]  # jeder Knopf zeigt seine eigenen Würfe
        if not (self.wahl.get("held") and self.wahl.get("waffe")):  # Element und Munition zählen dann nicht mit
            ort, text, farbe = marken[0]
            marken[0] = ort, f"{text.partition(chr(10))[0]}\n{self.text('ohne_wahl')}", farbe
        return marken, f

    def unter_maus_zuerst(self, karten, maus, bereich, bild):
        if not maus:
            return karten
        return sorted(karten, key=lambda k: not self.unter_maus(k, maus, bereich, bild))

    def unter_maus(self, karte, maus, bereich, bild):
        x, y, f = maus[0] - bereich[0], maus[1] - bereich[1], bild.height / 1080
        return abs(karte["mitte"] - x) < 155 * f and 285 * f < y < 795 * f

    def effekte_ändern(self, nummer, **neu):
        for e in self.wahl["effekte"]:
            if e["nummer"] == nummer:
                e |= neu
        self.effekte_geändert()

    def effekte_geändert(self):
        if self.anzeige:
            self.anzeige.einstellen(self.wahl["effekte"])
        self.wahl_speichern()
        self.anzeigen()

    def effekte_benennen(self, bild):
        """Liest den Namen, der beim Auftauchen eines neuen Effekts kurz im Spiel steht."""
        jetzt = time.monotonic()
        if not self.anzeige or not self.anzeige.sammlung.namenlos(jetzt):
            return
        streifen = ausschnitt(bild, *self.anzeige.sammlung.namen_ort())
        maße = effekte.NAMEN[2] - effekte.NAMEN[0], effekte.NAMEN[3] - effekte.NAMEN[1]
        zeilen = self.ocr.lesen(streifen.resize((maße[0] * 2, maße[1] * 2), Image.BICUBIC))
        zeilen = [z | {k: z[k] / 2 for k in ("links", "rechts", "oben", "unten")} for z in zeilen]
        for nummer, name in self.anzeige.sammlung.benennen(streifen.convert("RGB").resize(maße, Image.BICUBIC), zeilen, jetzt).items():
            bekannt = difflib.get_close_matches(name, [m["name"] for m in wissen.modulliste()], 1, 0.75)  # etwa "POWer Resonance"
            self.effekte_ändern(nummer, name=(bekannt or [name])[0])

    def auswahl_zu(self, bild):
        """Rechts am Rand steht, wie viele Auswahlen noch offen sind: weniger heißt, eine Karte wurde genommen."""
        noch = rest_lesen(bild, self.ocr)
        if noch is None:
            return  # anderes Menü offen, etwa "Owned List": später noch einmal hinsehen
        self.letzter = None
        if noch < self.offen:
            self.karte_zählen()
        else:
            self.gezählt, self.angebot = True, []  # mit Esc zurück, ohne zu wählen; F10 berichtigt weiter die vorige
            self.klicks.letzte.clear()
            self.anzeigen()


def nach_vorn():
    """Holt das Fenster der schon laufenden App nach vorn. Ein Ordner mit demselben Namen zählt nicht."""
    gefunden = []

    def merken(fenster, _):
        if win32gui.GetWindowText(fenster) == "TFD Assistant" and win32gui.GetClassName(fenster).startswith("WindowsForms"):
            gefunden.append(fenster)
    try:
        win32gui.EnumWindows(merken, None)
        for fenster in gefunden:
            if win32gui.IsIconic(fenster):
                win32gui.ShowWindow(fenster, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(fenster)
    except win32gui.error:  # Windows erlaubt es nicht immer
        return False
    return bool(gefunden)


def erster_start():
    """Lädt Nexons Daten. Das dauert ein paar Sekunden, darum sagt ein kleines Fenster, was gerade passiert."""
    with ThreadPoolExecutor(1) as helfer:
        laden = helfer.submit(lambda: (wissen.spieldaten_aktualisieren(), wissen.waffen_aktualisieren()))
        fenster = tkinter.Tk()
        fenster.title("TFD Assistant")
        if WINDOWS:
            fenster.iconbitmap(ORDNER / "symbol.ico")
        fenster.configure(bg="#0b1013")
        tkinter.Label(fenster, text="Erster Start: Ich lade die Spieldaten von Nexon …\nFirst start: loading game data from Nexon …",
                      font=("Segoe UI", 12), bg="#0b1013", fg="#e9f1f3", padx=40, pady=32).pack()
        fenster.eval("tk::PlaceWindow . center")

        def warten():
            fenster.destroy() if laden.done() else fenster.after(100, warten)
        fenster.after(100, warten)
        fenster.mainloop()
        laden.result()  # reicht einen Fehler weiter


def daten_pflegen(app):
    """Läuft nebenher: erst frische Spieldaten, dann die Bilder dazu."""
    wissen.spieldaten_aktualisieren()
    if wissen.waffen_aktualisieren():
        app.befehle.put(("daten", []))
    wissen.bilder_laden()


def aktuell_halten(app):
    """Läuft nebenher: fragt beim Start und dann alle paar Stunden nach einer neuen Version und holt sie."""
    da = VERSION  # die neueste, die schon auf dem PC ist

    def melden(*stand):
        app.befehle.put(("update", stand))
    while True:
        stand = "aktuell"
        if not app.installer:
            melden("sucht")
        try:
            if neu := update.nachsehen(da):
                version, größe = neu["version"], neu["größe"]
                melden("lädt", version, 0)
                app.installer = update.holen(neu, lambda b: melden("lädt", version, b * 100 // größe), lambda: app.läuft)
                da = version
            elif not app.installer:
                update.aufräumen()
        except Exception as fehler:  # auch Unsinn vom Server: Die Suche geht weiter
            logging.warning("Update: %s: %s", type(fehler).__name__, fehler)
            stand = "fehler"
        melden("bereit" if app.installer else stand, da)
        app.suchen.wait(NACHSEHEN)
        app.suchen.clear()


@functools.lru_cache(2000)
def englischer_name(karte):
    """Deutsche und englische Spieler meinen dieselbe Karte. Was Nexons Daten nicht kennen, bleibt so, wie es im Spiel steht."""
    englisch, (grund, _, munition) = {m["de"]: m["name"] for m in wissen.modulliste()}, karte.partition(" (")
    zusatz = MUNITION_EN.get(munition.removesuffix("munition)"))
    return englisch.get(karte) or (f"{englisch[grund]} ({zusatz})" if zusatz and grund in englisch else karte)


def beim_server_melden(app):
    """Eine Runde: Wie viele haben die App gerade offen? Wer seine Läufe teilt, dessen Läufe stehen danach dort genau so wie hier."""
    teilt, löscht, aktive = app.wahl["teilen"] == "An", app.wahl["teilen"] == "Weg", None
    stand = "fehler" if teilt else "löscht" if löscht else None  # gilt, bis es geklappt hat
    try:
        if app.wahl["zählen"] == "An":
            aktive = teilen.aktive()
        if (teilt or löscht) and time.monotonic() >= app.später:
            if löscht:
                teilen.löschen(VERSION)
                app.befehle.put(("teilen_gelöscht", []))
            else:
                teilen.abgleichen([*app.läufe, *app.schäden], VERSION, englischer_name, lambda: app.wahl["teilen"] == "An")
            stand = "da" if teilt else None
        app.klappt = True
    except Exception as fehler:  # auch Unsinn vom Server: In einer Minute geht es weiter
        if app.klappt:  # sonst stünde es ohne Internet jede Minute im Protokoll
            logging.warning("Server: %s: %s", type(fehler).__name__, fehler)
        app.klappt, app.später = False, time.monotonic() + WARTEN
    app.befehle.put(("verbunden", [aktive, stand, teilen.anzahl()]))


def verbunden_bleiben(app):
    """Läuft nebenher, solange die App offen ist."""
    while True:
        beim_server_melden(app)
        if app.anstoß.wait(MELDEN):  # jemand hat das Teilen umgestellt
            app.anstoß.clear()


def main():
    sperre = win32event.CreateMutex(None, False, "TFD Assistant")  # gilt, solange dieser Prozess lebt
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:  # zwei würden sich die Dateien überschreiben
        if not nach_vorn():
            win32api.MessageBox(0, "Der TFD Assistant läuft schon.\nTFD Assistant is already running.", "TFD Assistant",
                                win32con.MB_ICONINFORMATION)
        return
    if WINDOWS:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # sonst stimmt der Ausschnitt bei Skalierung nicht
    logging.info("Start, Version %s", VERSION)
    if not wissen._brauchbar():  # sonst geht das Fenster mit den alten Daten sofort auf
        try:
            erster_start()
        except Exception as fehler:
            win32api.MessageBox(0, f"{OHNE_DATEN}({fehler})", "TFD Assistant", win32con.MB_ICONWARNING)
            return
        gc.collect()  # das Ladefenster, bevor es andere Threads gibt (siehe arbeiten)
    app = App()
    threading.Thread(target=daten_pflegen, args=(app,), daemon=True).start()
    if update.ADRESSE:
        threading.Thread(target=aktuell_halten, args=(app,), daemon=True).start()
    if teilen.möglich():
        threading.Thread(target=verbunden_bleiben, args=(app,), daemon=True).start()
    hotkeys_starten(app.tasten, app.meldungen)
    arbeiter = threading.Thread(target=app.arbeiten, daemon=True)
    arbeiter.start()
    try:
        webview.start() if WINDOWS else webview.start(gui="qt", icon=str(ORDNER / "symbol.ico"))  # bis das Fenster zu ist
    finally:
        app.ende.set()
        arbeiter.join(45 if app.ausstehend else 10)
        if arbeiter.is_alive() and app.aufnahme:
            app.aufnahme.prozess.kill()
        if arbeiter.is_alive() and app.ocr:  # hängt: Prozess trotzdem beenden, sonst bleiben die Tasten belegt
            app.ocr.prozess.kill()
    if app.absturz and not app.installer:
        app.installer, app.neustart = update.nachholen(VERSION), True
    if app.installer and not win32api.GetSystemMetrics(0x2000):  # SM_SHUTTINGDOWN: Windows bräche es mittendrin ab
        update.einspielen(app.installer, app.neustart)


def protokollieren():
    """Schreibt mit, was schiefgeht, auch in den Threads nebenher."""
    DATEN.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=[
        logging.handlers.RotatingFileHandler(PROTOKOLL, maxBytes=300_000, backupCount=1, encoding="utf-8")])
    logging.captureWarnings(True)
    logging.getLogger("phonemizer").setLevel(logging.ERROR)  # warnt sonst bei jedem gesprochenen Satz
    threading.excepthook = lambda a: logging.error("Fehler nebenher", exc_info=(a.exc_type, a.exc_value, a.exc_traceback))


def prüfen():
    """Für bauen.py: Was in der fertigen App fehlt, fiele sonst erst bei den Leuten auf."""
    import webview.platforms.winforms  # noqa: F401, lädt .NET und WebView2
    from kokoro_onnx import Kokoro  # noqa: F401
    from kokoro_onnx.tokenizer import Tokenizer
    from piper_tts import PiperVoice  # noqa: F401
    from piper_tts.phonemize_espeak import EspeakPhonemizer
    dateien = [ORDNER / name for name in ("fenster.html", "designs.css", "builds.json", "symbol.ico", "ocr.ps1")]
    if not (Tokenizer().phonemize("Test", "en-us") and EspeakPhonemizer().phonemize("de", "Test") and liste_laden()
            and all(d.stat().st_size for d in dateien) and tkinter.Tcl().eval("info patchlevel")):
        raise RuntimeError("Stimmen, Kartenliste oder Fensterteile sind unvollständig")
    seite_laden(next(iter(THEMEN)))  # mit allen Schriften
    import onnxruntime  # noqa: F401
    import sentencepiece  # noqa: F401
    import verstehen
    verstehen.Spielwissen(ORDNER / "spielwissen.json", (), "").vektoren_laden(ORDNER / "spielwissen.npy")  # wirft, wenn beide nicht zusammenpassen
    if teilen.möglich():
        teilen.vertrauen()  # ein unlesbares Zertifikat fiele sonst niemandem auf
    leser = Texterkennung()
    leser.lesen(Image.new("RGB", (200, 60), "white"))
    leser.schließen()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prüfen":
        try:
            prüfen()
        except Exception:
            Path(sys.argv[2]).write_text(traceback.format_exc(), encoding="utf-8")
            sys.exit(1)
        sys.exit()
    protokollieren()
    try:
        main()
    except Exception as fehler:
        logging.exception("Start fehlgeschlagen")
        absturz_melden(fehler)
        if installer := update.nachholen(VERSION):
            update.einspielen(installer, neustart=True)
        sys.exit(1)
