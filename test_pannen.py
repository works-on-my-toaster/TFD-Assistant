"""Start: python -m unittest test_pannen   (stellt Störungen nach; ohne Fenster, Ton, Tasten und Internet)"""
import gc
import http.client
import io
import json
import os
import queue
import subprocess
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import win32event
from PIL import Image, ImageDraw, ImageFont

import aufnahme
import einfach
import update
import wissen
from test_einfach import setUpModule  # holt die Spieldaten

BILD = Image.new("RGB", (200, 60), "white")
ZEILE = {"held": "Raven", "build": "Skill", "gut": True, "karten": ["Überladung"]}


class MitDateien(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ordner = Path(tmp.name)
        self.wahl, self.läufe = self.ordner / "einstellungen.json", self.ordner / "läufe.jsonl"
        for ziel, name, wert in ((einfach, "EINSTELLUNGEN", self.wahl), (einfach, "LÄUFE", self.läufe),
                                 (einfach, "SCHÄDEN", self.ordner / "schaden.jsonl"),
                                 (einfach, "VIDEOS", self.ordner / "aufnahmen"), (einfach, "NICHT_ZÄHLEN", self.ordner / "nicht_zaehlen.txt"),
                                 (einfach, "SICHERUNGEN", self.ordner / "sicherungen"), (einfach, "PROTOKOLL", self.ordner / "protokoll.txt"),
                                 (einfach, "webview", mock.MagicMock()), (einfach, "Overlay", mock.MagicMock()),
                                 (einfach.winsound, "PlaySound", mock.Mock())):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def app(self):
        app = einfach.App()
        app.overlay, app.nächstes, app.spielsuche = mock.MagicMock(), float("inf"), float("inf")  # takt() ohne Bildschirmfoto und Blick aufs Spiel
        return app


class Dateien(MitDateien):
    def test_beschädigte_einstellungen(self):
        for inhalt in (b'{"sprache": "English", "la', b"", b"\0" * 50, b"\xff\xfe", b"null"):
            with self.subTest(inhalt):
                self.wahl.write_bytes(inhalt)
                app = self.app()
                app.auswahl_anwenden()
                app.takt()
                self.assertIn("beschädigt", app.tipp)
                self.assertEqual((self.ordner / "einstellungen.defekt.json").read_bytes(), inhalt)
                self.assertEqual(json.loads(self.wahl.read_bytes())["build"], "Waffe")

    def test_altes_farbthema_wird_zum_neuen_standard(self):
        for alt in ("Nacht", "Clean", "Hell"):
            self.wahl.write_text(json.dumps({"held": "Raven", "thema": alt}), encoding="utf-8")
            app = self.app()
            self.assertEqual((app.wahl["thema"], app.wahl["held"]), ("Visier", "Raven"))

    def test_abbruch_beim_speichern_lässt_alte_einstellungen_stehen(self):
        app = self.app()
        app.auswahl_anwenden()
        echt = Path.open

        def halb(pfad, mode="r", *a, **k):  # öffnen (und damit leeren) klappt, schreiben nicht
            datei = echt(pfad, mode, *a, **k)
            if "w" in mode:
                datei.close()
                raise OSError(28, "Kein Speicherplatz")
            return datei
        app.wahl["held"] = "Raven"
        with mock.patch.object(Path, "open", halb):
            app.auswahl_anwenden()
        self.assertEqual(json.loads(self.wahl.read_bytes())["build"], "Waffe")
        app.takt()
        self.assertIn("Kein Speicherplatz", app.tipp)

    def test_halbe_zeile_in_läufe(self):
        gut = json.dumps(ZEILE).encode()
        self.läufe.write_bytes(gut + b'\r\nnull\n{"held": "Rav')
        vorher = self.läufe.read_bytes()
        app = self.app()
        self.assertEqual(app.läufe, [ZEILE])
        app.wahl["lauf"] = [{"name": "Hypernova", "merkmale": [], "stärken": []}]
        app.lauf_beenden(True)
        self.assertTrue(self.läufe.read_bytes().startswith(vorher))
        self.assertEqual([a["karten"] for a in self.app().läufe], [["Überladung"], ["Hypernova"]])

    def test_lauf_bleibt_wenn_die_datei_gesperrt_ist(self):
        app = self.app()
        self.läufe.mkdir()  # öffnen schlägt fehl wie bei einer gesperrten Datei
        app.wahl["lauf"] = [{"name": "Hypernova", "merkmale": [], "stärken": []}]
        app.lauf_beenden(True)
        self.assertEqual((len(app.wahl["lauf"]), app.läufe), (1, []))
        app.takt()
        self.assertIn("Speichern", app.tipp)

    def test_beendeten_lauf_zurückholen(self):
        alt = json.dumps(ZEILE).encode() + b"\n"
        self.läufe.write_bytes(alt)
        app, karten = self.app(), [{"name": "Hypernova", "merkmale": [], "stärken": []}]
        self.assertFalse(app.rückholbar())
        app.wahl["lauf"] = karten
        app.lauf_beenden(False)
        app.wählen("modus", "Onslaught")
        app.befehl("rückgängig", ())  # gehört nicht in den anderen Modus
        self.assertEqual((app.wahl["lauf"], len(app.läufe)), ([], 2))
        app.wählen("modus", "Trials")
        with mock.patch.object(wissen, "schreiben", side_effect=OSError("gesperrt")):
            app.lauf_zurückholen()
        self.assertEqual((app.wahl["lauf"], len(app.läufe)), ([], 2))
        app.befehl("rückgängig", ())
        self.assertEqual((app.wahl["lauf"], app.läufe, self.läufe.read_bytes()), (karten, [ZEILE], alt))
        app.lauf_beenden(True)
        app.angebot = karten
        app.karte_zählen()  # der nächste Lauf hat begonnen
        self.assertFalse(app.rückholbar())

    def test_einträge_berichtigen_und_löschen(self):
        kaputt, eintrag = b'{"held": "Rav\n', {"held": "Raven", "waffe": "Pistole", "build": "Skill", "modus": "Trials", "dauer": 9,
                                               "schaden": None, "karten": [], "zeit": "2026-12-25 22:21:59"}
        self.läufe.write_bytes(kaputt + json.dumps(ZEILE).encode() + b"\n")
        einfach.SCHÄDEN.write_bytes(json.dumps(eintrag).encode() + b"\n")
        app = self.app()
        app.befehl("eintrag", ["lauf", ZEILE, False])
        self.assertEqual((app.läufe, self.app().läufe), ([ZEILE | {"gut": False}],) * 2)
        app.befehl("eintrag", ["lauf", ZEILE])  # gibt es so nicht mehr
        self.assertEqual(len(app.läufe), 1)
        with mock.patch.object(wissen, "schreiben", side_effect=OSError("gesperrt")):
            app.befehl("eintrag", ["lauf", app.läufe[0]])
        self.assertEqual(len(app.läufe), 1)
        app.befehl("eintrag", ["lauf", app.läufe[0]])
        self.assertEqual((app.läufe, self.läufe.read_bytes()), ([], kaputt))
        app.befehl("eintrag", ["schaden", eintrag, 48123456789])
        self.assertEqual(self.app().schäden, [eintrag | {"schaden": 48123456789}])
        app.befehl("eintrag", ["schaden", app.schäden[0]])
        self.assertEqual((app.schäden, einfach.SCHÄDEN.read_bytes()), ([], b""))
        einfach.SCHÄDEN.unlink()
        app.schäden = [eintrag]  # ließ sich nach der Aufnahme nicht speichern
        app.befehl("eintrag", ["schaden", eintrag, 5])
        self.assertEqual(self.app().schäden, [eintrag | {"schaden": 5}])

    def test_alte_lesefehler_in_läufen(self):
        namen = ["Mu Iti-Piercing Trigger", "Skill Concentration (Non- Attribute)", "MP- Beschleuniger"]  # das letzte heißt wirklich so
        self.läufe.write_bytes(json.dumps(ZEILE | {"karten": namen}).encode() + b"\n")
        app = self.app()
        self.assertEqual(app.läufe[0]["karten"], ["Multi-Piercing Trigger", "Skill Concentration (Non-Attribute)", "MP- Beschleuniger"])
        app.befehl("eintrag", ["lauf", app.läufe[0]])
        self.assertEqual(self.läufe.read_bytes(), b"")

    def test_falsche_karte_entfernen(self):
        app = self.app()
        app.angebot = [{"name": n, "merkmale": [], "stärken": []} for n in ("Rampage", "Heyday")]
        app.karte_zählen()
        app.befehl("karte_weg", [0, "Heyday"])  # da steht inzwischen eine andere
        app.befehl("karte_weg", [5, "Rampage"])
        self.assertEqual(len(app.wahl["lauf"]), 1)
        app.befehl("karte_weg", [0, "Rampage"])
        app.andere_karte()  # F10 hat nichts mehr zu berichtigen
        self.assertEqual(app.wahl["lauf"], [])

    def test_wünsche_ausschalten(self):
        app = self.app()
        app.befehl("wunsch", ["Krit"])
        self.assertEqual(app.wunsch(), {"Krit": 1})
        app.befehl("wunsch", [None])
        self.assertEqual(app.wunsch(), {})

    def test_meldungen_veralten_nicht(self):
        app = self.app()
        app.wahl |= {"held": "Raven", "waffe": "Pistole"}
        app.tipp = app.bereit()
        app.befehl("pause", [])
        self.assertEqual(app.tipp, app.text("bereit_pause"))
        app.befehl("pause", [])
        self.assertEqual(app.tipp, app.text("schritt_spiel"))
        app.hinweis("kein_spiel")
        with mock.patch.object(aufnahme, "spiel_suchen", return_value=1):
            app.spiel_prüfen()
        self.assertEqual(app.tipp, app.text("bereit"))
        app.hinweis("video_fehlt")
        app.befehl("gelesen", [])
        self.assertEqual(app.tipp, app.text("bereit"))
        app.karten, app.tipp = [{}], "Nimm Karte 1"
        app.befehl("gelesen", [])
        self.assertEqual(app.tipp, "Nimm Karte 1")

    def test_f9_sagt_die_spielweise_an(self):
        app = self.app()
        app.tasten.put(einfach.F9)
        app.takt()
        app.overlay.zeigen.assert_called_once_with("Spielweise: Skill")
        self.assertEqual(app.tipp, app.text("schritt_held"))  # im Fenster steht die Spielweise auf ihrem Knopf

    def test_nur_eigene_videos(self):
        app = self.app()
        einfach.VIDEOS.mkdir()
        (einfach.VIDEOS / "a.mkv").write_bytes(b"12345")
        (self.ordner / "fremd.exe").touch()
        app.schäden = [{"video": "a.mkv"}, {"video": "weg.mkv"}]
        self.assertEqual(einfach.videoplatz(), 5)
        with mock.patch.object(einfach.os, "startfile") as start:
            for name in ("../fremd.exe", "weg.mkv"):
                app.befehl("video", [name])
                self.assertEqual(app.tipp, app.text("video_fehlt"))
            start.assert_not_called()
            app.befehl("video", ["a.mkv"])
            start.assert_called_once_with(einfach.VIDEOS / "a.mkv")

    def test_fensterplatz(self):
        app, platz = self.app(), ((-1, -1), (-1, -1), (200, 120, 1434, 897))
        for zustand, gemerkt in ((1, 1), (2, 1), (3, 3)):  # minimiert soll es nicht wieder aufgehen
            with mock.patch.object(einfach.win32gui, "GetWindowPlacement", return_value=(0, zustand, *platz)):
                app.schließen()
            app.wahl_speichern()
            with mock.patch.object(einfach.win32gui, "SetWindowPlacement") as setzen:
                self.app().fenster_hinstellen()
            self.assertEqual(setzen.call_args.args[1], (0, gemerkt, *platz))
        self.assertTrue(app.ende.is_set())
        with mock.patch.object(einfach.win32gui, "GetWindowPlacement", side_effect=OSError), self.assertRaises(OSError):
            app.ende.clear()
            app.schließen()
        self.assertTrue(app.ende.is_set())  # sonst bliebe der Arbeiter hängen

    def test_nächster_schritt(self):
        app = self.app()
        with mock.patch.object(aufnahme, "spiel_suchen", return_value=None) as spiel:
            for feld, wert, schritt in ((None, None, "schritt_held"), ("held", "Raven", "schritt_waffe"),
                                        ("waffe", "Pistole", "schritt_spiel")):
                if feld:
                    app.wählen(feld, wert)
                app.spiel_prüfen()
                self.assertEqual(app.tipp, app.text(schritt))
            spiel.return_value = 1
            app.spiel_prüfen()
            self.assertEqual(app.tipp, app.text("bereit"))
            app.tipp, spiel.return_value = "Nimm Karte 1", None
            app.spiel_prüfen()
            self.assertEqual((app.tipp, app.läuft), ("Nimm Karte 1", False))

    def test_nur_mit_f8_und_nur_in_der_app(self):
        app = self.app()
        app.wahl |= {"held": "Raven", "waffe": "Pistole"}
        app.läuft, app.spielsuche, app.nächstes, app.auswerten, app.vorlesen = True, float("inf"), 0, mock.Mock(), mock.Mock()
        app.tipp = app.bereit()
        app.wählen("erkennung", "F8")
        self.assertEqual(app.tipp, app.text("bereit_f8"))
        app.takt()
        app.auswerten.assert_not_called()  # kein Bildschirmfoto von selbst
        app.tasten.put(einfach.F8)
        app.takt()
        app.auswerten.assert_called_once_with(True)
        app.wählen("ausgabe", "Fenster")
        app.overlay.reset_mock()
        app.ausgeben("Nimm Karte 1")
        app.hinweis("aufnahme_fertig")
        app.overlay.zeigen.assert_not_called()
        app.vorlesen.assert_not_called()
        app.wählen("erkennung", "Auto")
        app.nächstes = 0
        app.takt()
        self.assertEqual(app.auswerten.call_count, 2)

    def test_overlay_probe(self):
        app = self.app()
        app.wahl |= {"held": "Raven", "waffe": "Pistole"}
        app.overlay_probe()
        marken, _ = app.overlay.umrahmen.call_args.args
        self.assertEqual([farbe for *_, farbe in marken], ["#3ee08f", "#ff5c5c"])

    def test_beschädigte_kartenliste_wird_genannt(self):
        (self.ordner / "karten.json").write_text('{"namen": {', encoding="utf-8")
        with mock.patch.object(einfach, "ORDNER", self.ordner), self.assertRaisesRegex(ValueError, "karten.json"):
            einfach.liste_laden()


class Ablauf(MitDateien):
    def test_stimme_kaputt(self):
        app = self.app()
        app.wahl["ausgabe"] = "Stimme"
        with mock.patch.object(einfach.Stimme, "laden", side_effect=FileNotFoundError("Modell fehlt")):
            for _ in range(2):  # der Thread überlebt den ersten Fehler
                app.vorlesen("Test")
                ende = time.monotonic() + 3
                while app.stimme.fehler.empty() and time.monotonic() < ende:
                    time.sleep(0.01)
                app.takt()
                self.assertIn("Modell fehlt", app.tipp)
        self.assertEqual(app.wahl["ausgabe"], "Overlay")

    def test_stimmdatei_fehlt_beim_start(self):
        for sprache in ("Deutsch", "English"):  # Piper und Kokoro
            with self.subTest(sprache), mock.patch.object(einfach, "STIMMEN", self.ordner):
                self.wahl.write_text(json.dumps({"ausgabe": "Stimme", "sprache": sprache}), encoding="utf-8")
                app = self.app()
                app.auswahl_anwenden()
                ende = time.monotonic() + 20
                while app.stimme.fehler.empty() and time.monotonic() < ende:
                    time.sleep(0.05)
                app.takt()
                self.assertIn("onnx", app.tipp)
                self.assertEqual(json.loads(self.wahl.read_bytes())["ausgabe"], "Overlay")

    def test_maus_und_bild_bei_uac_abfrage(self):
        app = self.app()
        with mock.patch.object(einfach.win32api, "GetCursorPos", side_effect=einfach.win32api.error(5, "GetCursorPos", "x")), \
                mock.patch.object(einfach, "spielfenster", return_value=(0, 0, 1920, 1080)), \
                mock.patch.object(einfach.ImageGrab, "grab", return_value=BILD), \
                mock.patch.object(einfach, "kopf_lesen", return_value=None):
            app.auswerten(False)
        self.assertEqual(app.unter_maus_zuerst([1, 2], None, (0, 0, 1920, 1080), BILD), [1, 2])
        with mock.patch.object(einfach, "spielfenster", return_value=(0, 0, 9, 9)), \
                mock.patch.object(einfach.ImageGrab, "grab", side_effect=OSError("screen grab failed")):
            app.auswerten(True)
        self.assertIn("Bildschirmfoto", app.tipp)

    def test_letztes_bild_nicht_speicherbar(self):
        app = self.app()
        with mock.patch.object(einfach, "spielfenster", return_value=(0, 0, 9, 9)), \
                mock.patch.object(einfach, "DATEN", self.ordner / "fehlt"), \
                mock.patch.object(einfach.ImageGrab, "grab", return_value=BILD), \
                mock.patch.object(einfach, "kopf_lesen", return_value=None), \
                mock.patch.object(einfach, "karten_bekannt", return_value=False):
            app.auswerten(True)
        self.assertIn("Keine Kartenauswahl", app.tipp)

    def test_belegte_tasten_werden_alle_genannt(self):
        app, user32 = self.app(), mock.Mock()
        user32.RegisterHotKey.return_value = user32.GetMessageW.return_value = 0
        with mock.patch.object(einfach.ctypes, "windll", mock.Mock(user32=user32)), \
                mock.patch.object(einfach, "spielfenster", return_value=(0, 0, 9, 9)):
            einfach.hotkeys_starten(app.tasten, app.meldungen)
            time.sleep(0.3)
        app.takt()
        for taste in ("F7", "F8", "F9", "F10"):
            self.assertIn(taste, app.tipp)

    def test_tasten_nur_im_spiel_und_in_der_app(self):
        user32, vorn = mock.Mock(), [True, False, False, True]
        user32.GetMessageW.side_effect = [1, 1, 1, 0]
        with mock.patch.object(einfach.ctypes, "windll", mock.Mock(user32=user32)), \
                mock.patch.object(einfach, "tasten_erlaubt", lambda: vorn.pop(0)):
            einfach.hotkeys_starten(queue.SimpleQueue(), queue.SimpleQueue())
            time.sleep(0.3)
        self.assertEqual((user32.RegisterHotKey.call_count, user32.UnregisterHotKey.call_count), (8, 4))

    def test_texterkennung_fällt_aus_und_kommt_wieder(self):
        app = self.app()
        aufrufe = []

        def takt():
            aufrufe.append(1)
            if len(aufrufe) == 1:
                raise einfach.OcrFehler("weg")
            app.ende.set()
        app.takt = takt
        with mock.patch.object(einfach, "Texterkennung"), mock.patch.object(einfach.win32api, "MessageBox") as box:
            app.arbeiten()
        self.assertEqual((len(aufrufe), box.called), (2, False))
        self.assertIn("antwortet nicht", app.tipp)

    def test_ein_einzelner_fehler_beendet_die_app_nicht(self):
        app, echt, aufrufe = self.app(), einfach.App.takt, []

        def takt():
            aufrufe.append(1)
            if len(aufrufe) == 1:
                raise ValueError("kaputt")
            echt(app)
            app.ende.set()
        app.takt = takt
        with mock.patch.object(einfach, "Texterkennung"), mock.patch.object(einfach.win32api, "MessageBox") as box, self.assertLogs(level="ERROR") as protokoll:
            app.arbeiten()
        self.assertEqual((len(aufrufe), box.called), (2, False))
        self.assertIn("ging etwas schief", app.tipp)
        self.assertIn("ValueError: kaputt", protokoll.output[0])

    def test_absturzmeldung_wartet_auf_das_ende_des_spiels(self):
        with mock.patch.object(einfach, "spielfenster", side_effect=[(0, 0, 9, 9), (0, 0, 9, 9), None]) as vorn, \
                mock.patch.object(einfach.time, "sleep"), mock.patch.object(einfach.win32api, "MessageBox") as box:
            einfach.absturz_melden(ValueError("kaputt"))
        self.assertEqual((vorn.call_count, box.call_count), (3, 1))
        self.assertIn("ValueError: kaputt", box.call_args.args[1])

    def test_absturz_beendet_die_aufnahme(self):
        app = self.app()
        app.takt = mock.Mock(side_effect=ValueError("kaputt"))
        app.aufnahme = mock.Mock(beginn=time.time(), karten=[], pfad=Path("a.mkv"))
        with mock.patch.object(einfach, "Texterkennung"), mock.patch.object(einfach.win32api, "MessageBox") as box:
            app.arbeiten()
        self.assertTrue(app.aufnahme.stoppen.called and einfach.SCHÄDEN.exists() and box.called)

    def test_lauf_gehört_zur_gespielten_figur(self):
        app = self.app()
        app.wählen("held", "Gley")
        app.angebot = [{"name": "Hypernova", "merkmale": [], "stärken": []}]
        app.karte_zählen()
        app.wählen("held", "Ajax")
        app.lauf_beenden(True)
        self.assertEqual(app.läufe[-1]["held"], "Gley")

    def test_alter_lauf_bleibt_nach_moduswechsel_alt(self):
        app = self.app()
        app.wahl |= {"lauf": [{"name": "X"}], "zuletzt": 5}
        app.wählen("modus", "Onslaught")
        app.wahl["zuletzt"] = 9
        app.wählen("modus", "Trials")
        self.assertEqual((app.wahl["zuletzt"], len(app.wahl["lauf"])), (5, 1))

    def test_top_builds(self):
        app = self.app()
        namen, helden = app.top["namen"], set(einfach.wissen.descendant_namen())
        for b in app.top["builds"]:
            with self.subTest(b["titel"]):
                self.assertIn(b["held"], helden)
                self.assertIn(b["stil"], einfach.BUILDS)
                self.assertTrue(b["module"] and time.strptime(b["datum"], "%Y-%m-%d"))
                self.assertTrue(all(f"zweck_{z}" in einfach.TEXTE for z in b["zweck"]))
        self.assertTrue(all(n[2] in {*einfach.WAFFEN_EN, "Nahkampf"} for n in namen.values() if len(n) > 2))
        with mock.patch.object(einfach.webbrowser, "open") as browser:
            app.befehl("quelle", ["file:///C:/Windows/notepad.exe"])
            self.assertFalse(browser.called)
            app.befehl("quelle", ["https://example.com/"])
            self.assertFalse(browser.called)
            for adresse in (app.top["builds"][0]["quelle"], app.top["waffen"][0]["wertungen"][0]["quelle"],
                            next(b["überholt"]["quelle"] for b in app.top["builds"] if "überholt" in b)):
                app.befehl("quelle", [adresse])
                self.assertEqual(browser.call_args[0][0], adresse)
        waffen, module = {w["name"] for w in wissen.waffen()}, {m["name"] for m in wissen.modulliste()}
        for b in app.top["waffen_builds"]:
            with self.subTest(b["quelle"]):
                self.assertIn(b["waffe"], waffen)
                self.assertLessEqual(set(b["module"]), module)
        for e in app.top["änderungen"] + app.top["fakten"] + app.top["videos"]:
            self.assertTrue(e["quelle"].startswith("https://"))

    def test_loadout(self):
        app = self.app()
        waffe, modul = wissen.waffen()[0]["name"], wissen.modulliste()[0]["name"]
        app.befehl("loadout", ["Raven", {"module": [modul, modul, "Gibt es nicht"], "waffen": [
            {"name": waffe, "module": [m["name"] for m in wissen.modulliste()]}, None, {"name": "Gibt es nicht", "module": []}]}])
        app.befehl("loadout", ["Niemand", {"module": [], "waffen": []}])
        gespeichert = json.loads(self.wahl.read_text(encoding="utf-8"))["loadouts"]
        self.assertEqual(list(gespeichert), ["Raven"])
        self.assertEqual(gespeichert["Raven"]["module"], [modul])
        self.assertEqual(gespeichert["Raven"]["waffen"][1:], [None, None])
        self.assertEqual(len(gespeichert["Raven"]["waffen"][0]["module"]), einfach.WAFFENMODULE)

    def test_gespeicherte_builds(self):
        app = self.app()
        modul, zweites = [m["name"] for m in wissen.modulliste()[:2]]
        gespeichert = lambda: json.loads(self.wahl.read_text(encoding="utf-8")).get("presets", [])
        app.befehl("preset_speichern", ["Ohne Descendant"])
        self.assertNotIn("presets", app.wahl)
        app.wahl |= {"held": "Raven", "build": "Skill", "waffe": "Pistole"}
        app.befehl("loadout", ["Raven", {"module": [modul], "waffen": [None, None, None]}])
        app.befehl("preset_speichern", ["  Bossjagd \n Raven "])
        app.befehl("preset_speichern", ["   "])
        self.assertEqual(gespeichert(), [{"name": "Bossjagd Raven", "held": "Raven", "build": "Skill", "waffe": "Pistole", "module": [modul], "waffen": [None, None, None]}])
        app.befehl("loadout", ["Raven", {"module": [zweites], "waffen": [None, None, None]}])
        self.assertEqual(gespeichert()[0]["module"], [modul], "das Loadout zu ändern ändert keinen gespeicherten Build")
        app.befehl("preset_speichern", ["Zweiter"])
        app.wahl |= {"held": "Gley", "build": "Waffe", "waffe": None}
        app.befehl("preset_laden", ["Bossjagd Raven"])
        self.assertEqual([app.wahl[f] for f in ("held", "build", "waffe")], ["Raven", "Skill", "Pistole"])
        self.assertEqual(app.loadout("Raven"), {"module": [modul], "waffen": [None, None, None]})
        app.befehl("preset_speichern", ["ZWEITER"])  # gleicher Name überschreibt
        self.assertEqual([(p["name"], p["module"]) for p in gespeichert()], [("Bossjagd Raven", [modul]), ("ZWEITER", [modul])])
        app.befehl("preset_umbenennen", ["ZWEITER", "bossjagd raven"])  # schon vergeben
        app.befehl("preset_umbenennen", ["ZWEITER", " "])
        app.befehl("preset_umbenennen", ["ZWEITER", "Zweiter"])
        app.befehl("preset_umbenennen", ["Gibt es nicht", "Neu"])
        self.assertEqual([p["name"] for p in gespeichert()], ["Bossjagd Raven", "Zweiter"])
        app.befehl("preset_löschen", ["Bossjagd Raven"])
        app.befehl("preset_laden", ["Bossjagd Raven"])
        self.assertEqual([p["name"] for p in self.app().wahl["presets"]], ["Zweiter"])

    def test_gelernt_nur_aus_läufen_mit_dieser_auswahl(self):
        def läufe(gut, schlecht, **dazu):
            return [ZEILE | {"gut": urteil, "karten": [karte]} | dazu for urteil, karte in ((True, gut), (False, schlecht)) * 2]
        zeilen = läufe("Heyday", "Snare Shot") + läufe("Snare Shot", "Heyday", held="Gley") * 9 \
            + läufe("Snare Shot", "Heyday", modus="Onslaught") * 9 + läufe("Snare Shot", "Heyday", build="Waffe") * 9
        self.läufe.write_text("".join(json.dumps(z) + "\n" for z in zeilen), encoding="utf-8")
        app = self.app()
        app.geladen = True
        app.wahl |= {"held": "Raven", "build": "Skill", "modus": "Trials"}
        app.anzeigen()
        stand = json.loads(app.fenster.run_js.call_args[0][0][len("zeigen("):-1])
        self.assertEqual(stand["gelernt"], [["Heyday", 1], ["Snare Shot", -1]])
        self.assertEqual((len(stand["läufe"]), stand["läufe_zahl"]), (100, 112))

    def test_neue_daten_kommen_ohne_neustart_an(self):
        app = self.app()
        app.geladen = True
        with mock.patch.object(wissen, "spieldaten_aktualisieren"), mock.patch.object(wissen, "bilder_laden") as bilder, \
                mock.patch.object(wissen, "waffen_aktualisieren", side_effect=(True, False)):
            einfach.daten_pflegen(app)
            einfach.daten_pflegen(app)
        self.assertEqual((app.befehle.qsize(), bilder.call_count), (1, 2))  # nur gemeldet, wenn es Neues gibt
        app.takt()
        self.assertTrue(app.fenster.run_js.call_args[0][0].startswith("topLaden("))

    def test_klick_kurz_vor_dem_schließen(self):
        app = self.app()
        app.wahl["lauf"] = [{"name": "Hypernova", "merkmale": [], "stärken": []}]
        app.befehle.put(("lauf", [True]))
        app.ende.set()
        with mock.patch.object(einfach, "Texterkennung"):
            app.arbeiten()
        self.assertTrue(self.läufe.exists())


class Schaden(MitDateien):
    def test_ablesen(self):
        z = lambda text, links, oben: {"text": text, "links": links, "oben": oben, "rechts": links + 200, "unten": oben + 30}
        for zeilen, soll in (
                ([z("Total Damage 1,234,567,890", 0, 0)], 1234567890),
                ([z("Total Damage", 0, 0), z("1.24B", 400, 2)], 1240000000),  # daneben
                ([z("Total Damage", 0, 0), z("98 765 432", 10, 45), z("Kills 5,000", 10, 300)], 98765432),  # darunter
                ([z("Gesamtschaden", 0, 0), z("1.234.567", 300, 0)], 1234567),
                ([z("Total Damage", 0, 0), z("1,000,000", 300, 0), z("2,000,000", 600, 0)], None),  # zwei Spieler: nicht raten
                ([z("Skill Critical Hit Damage +158%[x]", 0, 0), z("12,345", 0, 40)], None),
                ([z("Total Damage", 0, 0), z("DPS 1.2M", 0, 40)], None), ([z("Total Damage Taken 1.2M", 0, 0)], None),
                ([z("Total Damage", 0, 0), z("27s", 300, 0)], None)):
            with self.subTest(zeilen[0]["text"], soll=soll):
                self.assertEqual(aufnahme.schaden_lesen(zeilen), soll)

    def test_zahl_allein_in_der_zeile(self):
        """Windows liest "1,234,567" ohne Text daneben gar nicht."""
        ocr = einfach.Texterkennung()
        self.addCleanup(ocr.schließen)
        schrift = ImageFont.truetype("segoeui.ttf", 30)
        for texte, soll in (
                ([("Total Damage", 300, 340), ("1,234,567,890", 300, 400)], 1234567890),
                ([("Total Damage", 300, 340), ("98,765,432", 900, 340), ("Kills", 300, 390), ("5,120", 900, 390)], 98765432),
                ([("Total Damage", 300, 340), ("98,765,432", 560, 340)], 98765432),
                ([("Total Damage", 300, 340), ("1,234,567", 700, 340), ("7,654,321", 1000, 340)], None),
                ([("Total Damage", 300, 340), ("98,765,432", 560, 340), ("DPS 1.2M", 300, 390)], 98765432),
                ([("Total Damage", 300, 340), ("98,765,432", 300, 400), ("Max Hit 2.5M", 300, 450)], 98765432),
                ([("Total Damage", 300, 340), ("12:34", 700, 340)], None),
                ([("Total Damage", 300, 340), ("Mission complete", 300, 400)], None)):
            with self.subTest(texte):
                bild = Image.new("RGB", (1920, 1080), "#1b2230")
                for text, x, y in texte:
                    ImageDraw.Draw(bild).text((x, y), text, font=schrift, fill="white")
                self.assertEqual(aufnahme.bild_lesen(bild, ocr), soll)

    def test_von_f7_bis_zum_eintrag(self):
        for gelesen, meldung in ((1234567, "1.234.567"), (None, "nicht sicher lesen"), (RuntimeError("OCR"), "nicht sicher lesen")):
            with self.subTest(gelesen):
                app = self.app()
                laufend = mock.Mock(beginn=time.time() - 90, karten=[], pfad=Path("a.mkv"))
                with mock.patch.object(aufnahme, "spiel_suchen", return_value=1), mock.patch.object(aufnahme.shutil, "which", return_value="x"), \
                        mock.patch.object(aufnahme, "Aufnahme", return_value=laufend), mock.patch.object(einfach, "Texterkennung"), \
                        mock.patch.object(aufnahme, "auswerten", **{"side_effect" if isinstance(gelesen, Exception) else "return_value": gelesen}):
                    app.tasten.put(einfach.F7)
                    app.takt()
                    app.angebot = [{"name": n, "merkmale": [], "stärken": []} for n in ("Rampage", "Heyday")]
                    app.karte_zählen()
                    app.andere_karte()  # F10 berichtigt auch die Aufnahme
                    app.tasten.put(einfach.F7)
                    app.takt()
                    for _ in range(100):
                        app.takt()
                        if not app.ausstehend:
                            break
                        time.sleep(0.02)
                self.assertIn(meldung, app.tipp)
                eintrag = json.loads(einfach.SCHÄDEN.read_text(encoding="utf-8").splitlines()[-1])
                (sekunde, karte), = eintrag["karten"]
                self.assertEqual((eintrag["schaden"], karte), (gelesen if isinstance(gelesen, int) else None, "Heyday"))
                self.assertTrue(90 <= sekunde <= eintrag["dauer"] < 120, eintrag)  # Auf einem ausgelasteten PC vergeht nebenher Zeit

    def test_ohne_spiel_und_ohne_video(self):
        app = self.app()
        with mock.patch.object(aufnahme.shutil, "which", return_value="x"), mock.patch.object(aufnahme, "spiel_suchen", return_value=None):
            app.aufnehmen()
        self.assertIn("Das Spiel läuft nicht", app.tipp)
        app.aufnahme = mock.Mock(beginn=time.time(), karten=[], pfad=Path("a.mkv"), grund="kein Encoder", stoppen=mock.Mock(return_value=False), läuft=mock.Mock(return_value=False))
        app.takt()  # ffmpeg ist gleich wieder ausgegangen
        time.sleep(0.2)
        app.takt()
        self.assertIn("nicht geklappt", app.tipp)
        self.assertIn("kein Encoder", app.tipp)
        self.assertFalse(einfach.SCHÄDEN.exists() or app.schäden)

    def test_schließen_während_der_aufnahme(self):
        app = self.app()
        app.aufnahme = mock.Mock(beginn=time.time(), karten=[], pfad=Path("a.mkv"))
        app.ende.set()
        with mock.patch.object(einfach, "Texterkennung"):
            app.arbeiten()
        self.assertTrue(app.aufnahme.stoppen.called and einfach.SCHÄDEN.exists())


class Beenden(MitDateien):
    """main() ohne echtes Fenster. SPERRE: eine eigene, damit weder die laufende App noch ein zweiter Testlauf stört."""
    SPERRE = f"TFD Assistant Test {os.getpid()}"

    def starten(self, fenster_zu, arbeiten, vorn=False):
        echt = win32event.CreateMutex
        with mock.patch.object(einfach, "daten_pflegen"), \
                mock.patch.object(win32event, "CreateMutex", lambda a, b, name: echt(a, b, self.SPERRE)), \
                mock.patch.object(einfach, "nach_vorn", return_value=vorn), mock.patch.object(einfach, "hotkeys_starten"), mock.patch.object(einfach.App, "arbeiten", arbeiten), \
                mock.patch.object(einfach.win32api, "MessageBox") as box:
            einfach.webview.start = fenster_zu
            faden = threading.Thread(target=self.main, daemon=True)
            faden.start()
            faden.join(14)
            return faden.is_alive(), box

    def main(self):
        try:
            einfach.main()
        except RuntimeError:
            pass

    def test_arbeiter_hängt(self):  # etwa in run_js, wenn das Fenster genau dann zugeht
        hängt, _ = self.starten(lambda: None, lambda app: time.sleep(16))
        self.assertFalse(hängt)

    def test_fenster_startet_nicht(self):
        def scheitern():  # als fertige Ausnahme im Mock hielte sie über ihren Traceback die Sperre aus main() fest
            raise RuntimeError("WebView2 fehlt")
        apps = []

        def arbeiten(app):
            apps.append(app)
            app.ende.wait(10)
        self.starten(scheitern, arbeiten)
        self.assertTrue(apps[0].ende.is_set())

    def test_erster_start_ohne_internet(self):
        def scheitern():
            raise OSError("kein Netz")
        start = mock.Mock()
        with mock.patch.object(wissen, "_brauchbar", return_value=False), mock.patch.object(einfach, "erster_start", scheitern):
            _, box = self.starten(start, lambda app: None)
        self.assertEqual(start.call_count, 0)
        box.assert_called_once()
        self.assertIn("(kein Netz)", box.call_args.args[1])
        self.assertNotIn("Traceback", box.call_args.args[1])

    def test_fenster_räumt_weg_wer_es_gebaut_hat(self):
        """Räumt ein anderer Thread ein Tk-Fenster weg, beendet Tcl die ganze App."""
        weg, stand = [], []

        class Fenster:
            def __init__(self):
                self.selbst, self.tk = self, mock.Mock()  # verweist wie bei tkinter auf sich selbst: Nur gc räumt es weg

            def __del__(self):
                weg.append(threading.current_thread())
        gc.disable()
        self.addCleanup(gc.enable)
        with mock.patch.object(wissen, "_brauchbar", return_value=False), mock.patch.object(einfach, "erster_start", lambda: Fenster() and None):
            self.starten(lambda: None, lambda app: stand.extend(weg))
        self.assertEqual(len(stand), 1)  # das Ladefenster ist weg, bevor die Threads der App anfangen
        app = self.app()
        app.ende.set()
        with mock.patch.object(einfach, "Texterkennung"), mock.patch.object(einfach, "Overlay", Fenster):
            app.arbeiten()
        self.assertEqual(weg[1:], [threading.current_thread()])

    def test_update_beim_schließen(self):
        def enden(fährt_runter=0, **werte):
            def arbeiten(app):
                for name, wert in werte.items():
                    setattr(app, name, wert)
            with mock.patch.object(update, "einspielen") as einspielen, mock.patch.object(update, "nachholen", return_value="spät.exe"), \
                    mock.patch.object(einfach.win32api, "GetSystemMetrics", lambda nummer: fährt_runter):
                self.starten(lambda: time.sleep(0.2), arbeiten)
            return [a.args for a in einspielen.call_args_list]
        self.assertEqual(enden(), [])
        self.assertEqual(enden(installer="neu.exe"), [("neu.exe", False)])
        self.assertEqual(enden(installer="neu.exe", neustart=True), [("neu.exe", True)])
        self.assertEqual(enden(installer="neu.exe", fährt_runter=1), [])  # Windows bräche es mittendrin ab
        self.assertEqual(enden(absturz=True), [("spät.exe", True)])  # vielleicht ist der Fehler schon behoben

    def test_zweite_instanz(self):
        sperre = win32event.CreateMutex(None, False, self.SPERRE)
        start = mock.Mock()
        _, box = self.starten(start, lambda app: None)
        self.assertEqual((start.call_count, box.call_count), (0, 1))
        _, box = self.starten(start, lambda app: None, vorn=True)  # das offene Fenster kommt nach vorn, eine Meldung stört dann nur
        self.assertEqual((start.call_count, box.call_count), (0, 0))
        sperre.Close()


class Sicherungen(MitDateien):
    LAUF = b'{"held": "Raven", "build": "Skill", "gut": true, "karten": ["Heyday"]}\n'

    def zeit(self, *zeiten):
        """Jede Sicherung bekommt eine eigene Uhrzeit, sonst hießen sie im selben Augenblick gleich."""
        uhr = iter(zeiten)
        return mock.patch.object(einfach.time, "strftime", lambda form, *z: next(uhr) + ".zip" if form.endswith(".zip") else "2026-12-26")

    def test_einmal_am_tag_und_die_letzten_bleiben(self):
        app = self.app()
        app.sichern(sofort=False)
        self.assertEqual(app.sicherungen, [])  # ohne Daten gibt es nichts zu sichern
        self.läufe.write_bytes(self.LAUF * 2)
        with self.zeit("2026-12-26 08-00-00", "2026-12-26 09-00-00"):
            app.sichern(sofort=False)
            app.sichern(sofort=False)
            self.assertEqual(app.sicherungen, [{"name": "2026-12-26 08-00-00", "läufe": 2, "aufnahmen": 0}])
            app.befehl("sichern", [])
        eigene = einfach.SICHERUNGEN / "meine Kopie.zip"
        eigene.write_bytes(b"x")
        (einfach.SICHERUNGEN / "2026-12-25 08-00-00.zip").write_bytes(b"kaputt")
        self.assertEqual([s["name"][:13] for s in einfach.sicherungen_lesen()], ["2026-12-26 09", "2026-12-26 08"])
        with self.zeit(*(f"2027-01-{tag:02} 08-00-00" for tag in range(1, 21))):
            for _ in range(20):
                app.sichern()
        self.assertEqual((len(app.sicherungen), app.sicherungen[-1]["name"][:10], eigene.exists()), (einfach.BEHALTEN, "2027-01-07", True))

    def test_zurückholen(self):
        self.läufe.write_bytes(self.LAUF * 3)
        self.wahl.write_text('{"held": "Raven", "thema": "Premiere", "build": "Skill"}', encoding="utf-8")
        app = self.app()
        app.rahmen_färben = app.vergrößern = mock.Mock()
        with self.zeit("2026-12-20 08-00-00", "2026-12-26 10-00-00", "2026-12-26 11-00-00"):
            app.sichern()
            einfach.SCHÄDEN.write_text("später\n", encoding="utf-8")
            app.befehl("läufe_löschen", [])
            self.assertEqual((app.läufe, self.läufe.read_bytes(), app.sicherungen[0]["läufe"]), ([], b"", 3))
            app.wählen("held", "Gley")
            app.befehl("zurückholen", ["2026-12-20 08-00-00"])
        self.assertEqual((len(app.läufe), app.wahl["held"], app.wahl["thema"], self.läufe.read_bytes()), (3, "Raven", "Premiere", self.LAUF * 3))
        self.assertEqual([(s["name"][11:13], s["läufe"], s["aufnahmen"]) for s in app.sicherungen], [("11", 0, 1), ("10", 3, 1), ("08", 3, 0)])  # auch der Stand davor
        self.assertEqual(einfach.SCHÄDEN.read_bytes(), b"")  # damals gab es noch keine Aufnahmen
        app.befehl("zurückholen", ["../einstellungen"])
        app.takt()
        self.assertIn("Speichern hat nicht geklappt", app.tipp)

    def test_daten_aus_version_2_0(self):
        """Damals hießen die Datei mit den Läufen und zwei Angaben in den Einstellungen noch ohne Umlaut."""
        alt = self.ordner / "laeufe.jsonl"
        alt.write_bytes(self.LAUF * 3)
        self.wahl.write_text('{"groesse": "120", "lauf": [{"name": "A", "merkmale": [], "staerken": ["Krit"], "held": null}]}', encoding="utf-8")
        einfach.SICHERUNGEN.mkdir()
        with zipfile.ZipFile(einfach.SICHERUNGEN / "2026-12-20 08-00-00.zip", "w") as archiv:
            archiv.writestr("einstellungen.json", '{"groesse": "140"}')
            archiv.writestr("laeufe.jsonl", self.LAUF * 2)
        app = self.app()
        app.rahmen_färben = app.vergrößern = mock.Mock()
        self.assertEqual((app.wahl["größe"], app.wahl["lauf"][0]["stärken"], app.sicherungen[0]["läufe"]), ("120", ["Krit"], 2))
        self.assertEqual((len(app.läufe), self.läufe.read_bytes(), alt.exists()), (3, self.LAUF * 3, False))
        app.befehl("zurückholen", ["2026-12-20 08-00-00"])
        self.assertEqual((len(app.läufe), app.wahl["größe"]), (2, "140"))
        alt.write_bytes(self.LAUF)  # noch eine alte: Sie ersetzt die neue nie
        self.assertEqual((len(self.app().läufe), alt.exists()), (2, True))

    def test_zwei_in_derselben_sekunde(self):
        self.läufe.write_bytes(self.LAUF)
        app = self.app()
        with self.zeit("2026-12-26 08-00-00", "2026-12-26 08-00-00", "2026-12-26 08-00-01"):
            app.läufe_löschen()
            app.sichern()
        self.assertEqual([s["läufe"] for s in app.sicherungen], [0, 1])

    def test_ohne_sicherung_wird_nichts_gelöscht(self):
        self.läufe.write_bytes(self.LAUF)
        app = self.app()
        with mock.patch.object(wissen, "schreiben", side_effect=OSError("voll")):
            app.befehl("läufe_löschen", [])
        self.assertEqual((len(app.läufe), self.läufe.read_bytes()), (1, self.LAUF))

    def test_problembericht_ohne_namen(self):
        einfach.PROTOKOLL.write_text("\n".join(["alt"] * 200 + [r"FileNotFoundError: 'C:\\Users\\erika\\Desktop\\x'", r"in C:\Users\erika m\a.py", "Update: updates.example antwortet nicht"]), encoding="utf-8")
        with mock.patch.object(update, "ADRESSE", "http://updates.example:1234"):
            text = self.app().bericht()
        self.assertNotIn("erika", text)
        self.assertNotIn("updates.example", text)
        self.assertIn(r"Desktop\\x'", text)
        self.assertIn(einfach.VERSION, text)
        self.assertEqual(text.count("alt\n"), 97)

    def test_neues_nur_nach_einem_update(self):
        self.assertEqual(self.app().wahl["version"], einfach.VERSION)  # neu installiert: nichts zu erzählen
        self.wahl.write_text('{"held": "Raven"}', encoding="utf-8")
        app = self.app()
        self.assertIsNone(app.wahl["version"])
        app.befehl("wählen", ["version", einfach.VERSION])
        self.assertEqual(self.app().wahl["version"], einfach.VERSION)


class Erkennung(unittest.TestCase):
    """Echte Texterkennung, die unterwegs stirbt oder hängt."""

    def lesen(self, ocr):
        ergebnis = queue.Queue()

        def arbeiten():
            try:
                ergebnis.put(ocr.lesen(BILD))
            except Exception as fehler:
                ergebnis.put(fehler)
        threading.Thread(target=arbeiten, daemon=True).start()
        return ergebnis.get(timeout=25)

    def test_abgestürzt(self):
        ocr = einfach.Texterkennung()
        self.addCleanup(lambda: ocr.prozess.kill())
        self.assertEqual(self.lesen(ocr), [])
        ocr.prozess.kill()
        ocr.prozess.wait()
        self.assertEqual(self.lesen(ocr), [])
        ocr.schließen()
        self.assertIsNotNone(ocr.prozess.poll())

    def test_hängt(self):
        echt, befehle = subprocess.Popen, []

        def popen(befehl, **k):  # die erste PowerShell antwortet nie
            befehle.append(befehl)
            return echt(["powershell", "-NoProfile", "-Command", "Start-Sleep 60"] if len(befehle) == 1 else befehl, **k)
        with mock.patch.object(einfach.subprocess, "Popen", popen), \
                mock.patch.object(einfach.Texterkennung, "FRIST", 8, create=True):
            ocr = einfach.Texterkennung()
            self.addCleanup(lambda: ocr.prozess.kill())
            self.assertEqual(self.lesen(ocr), [])


class Spieldaten(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ordner = Path(tmp.name)
        p = mock.patch.object(wissen, "ORDNER", self.ordner)
        p.start()
        self.addCleanup(p.stop)
        wissen.descendant_namen.cache_clear()
        self.addCleanup(wissen.descendant_namen.cache_clear)
        for name in ("descendant", "module"):
            (self.ordner / f"{name}.json").write_text('[{"descendant_name": "Alt"}]', encoding="utf-8")

    def laden(self, alter=2 * wissen.TAG, **netz):
        wissen.descendant_namen.cache_clear()
        with mock.patch.object(wissen, "_alter", return_value=alter), \
                mock.patch.object(wissen.urllib.request, "urlopen", **netz) as offen:
            wissen.spieldaten_aktualisieren()
        return offen

    def test_ohne_netz_gelten_die_alten(self):
        antwort = mock.MagicMock()
        antwort.__enter__.return_value.read.side_effect = http.client.IncompleteRead(b"[")
        falsch = mock.MagicMock()
        falsch.__enter__.return_value.read.return_value = b'{"error": {"name": "OPENAPI00001"}}'
        for netz in ({"side_effect": OSError("kein Netz")}, {"return_value": antwort}, {"return_value": falsch}):
            with self.subTest(netz):
                self.laden(**netz)
                self.assertEqual(wissen.descendant_namen(), ["Alt"])

    def test_beschädigt_wird_neu_geladen(self):
        (self.ordner / "descendant.json").write_bytes(b'[{"descend')
        antwort = mock.MagicMock()
        antwort.__enter__.return_value.read.return_value = b'[{"descendant_name": "Neu"}]'
        self.laden(alter=5, return_value=antwort)
        self.assertEqual(wissen.descendant_namen(), ["Neu"])

    def test_waffen(self):
        def waffe(name, art, munition):
            return {"weapon_id": "1", "weapon_name": name, "image_url": "https://x", "weapon_type": art,
                    "weapon_category": "RangedWeapon", "weapon_tier_id": "Tier4", "weapon_rounds_type": munition,
                    "base_stat": [{"stat_id": "105000023", "stat_value": 666.0}],
                    "firearm_atk": [{"level": 100, "firearm": [{"firearm_atk_type": "a", "firearm_atk_value": 5.0},
                                                               {"firearm_atk_type": "b", "firearm_atk_value": 7.0}]}],
                    "weapon_perk_ability_name": None, "weapon_perk_ability_description": None}
        modul = {"module_id": "1", "module_name": "Feuerrate\nerhöht", "image_url": "https://x", "module_class": "Standardmunition",
                 "available_module_slot_type": [], "available_descendant_id": [], "available_weapon_type": ["WeaponHandGun"],
                 "module_stat": [{"value": "Feuerrate +10%[+]"}]}
        def held(fertigkeit, element):
            return {"descendant_name": "Alt", "descendant_id": "9", "descendant_stat": [{"level": 1, "stat_detail": []}, {"level": 40, "stat_detail": [
                        {"stat_id": "105000001", "stat_value": 1402.0}, {"stat_id": "105000102", "stat_value": 3.96}]}],
                    "descendant_skill": [{"skill_name": fertigkeit, "skill_image_url": "https://y", "skill_description": None,
                                          "element_type": element, "arche_type": None}]}
        (self.ordner / "descendant.json").write_text(json.dumps([held("Aufstieg", "Feuer")]), encoding="utf-8")
        (self.ordner / "module.json").write_text(
            json.dumps([modul, modul | {"module_id": "2", "available_weapon_type": ["WeaponShotGun"]}]), encoding="utf-8")
        netz = [[waffe("Donnerkäfig", "Maschinenpistole", "Standardmunition")],
                [waffe("Thunder Cage", "Submachine Gun", "General Rounds")],
                [{"stat_id": "a", "stat_name": "Firearm ATK"}, {"stat_id": "b", "stat_name": "Electric ATK"}],
                [modul | {"module_name": "Fire Rate UP"}, modul | {"module_name": "Fire Rate UP", "module_id": "2"}], [held("Ascent", "Fire")]]
        with mock.patch.object(wissen, "_holen", side_effect=netz):
            self.assertTrue(wissen.waffen_aktualisieren())
        self.assertEqual(wissen.helden(), [{"name": "Alt", "stufe": 40, "werte": {"lp": 1402.0}, "skills": [
            {"bild": "https://y", "name": ["Aufstieg", "Ascent"], "text": ["", ""], "element": ["Feuer", "Fire"], "typ": ["", ""]}]}])
        erste, = wissen.waffen()
        self.assertEqual((erste["name"], erste["de"], erste["stufe"], erste["attribut"]),
                         ("Thunder Cage", "Donnerkäfig", 4, "Elektrizität"))
        self.assertEqual(erste["werte"], {"feuerrate": 666.0, "ang": 5.0, "ang_attribut": 7.0})  # Fehlendes ist nicht 0
        eins, = wissen.modulliste()
        self.assertEqual((eins["name"], eins["de"], eins["arten"], eins["text"][0]),
                         ("Fire Rate UP", "Feuerrate erhöht", ["Pistole", "Schrotflinte"], "Feuerrate +10%"))
        with mock.patch.object(wissen, "_alter", return_value=2 * wissen.TAG), \
                mock.patch.object(wissen, "_holen", side_effect=OSError("kein Netz")):
            self.assertFalse(wissen.waffen_aktualisieren())
        self.assertEqual(len(wissen.waffen()), 1)

    def test_bilder_liegen_auf_dem_pc(self):
        png, adressen = io.BytesIO(), [f"https://x/img/{n}" for n in ("figur", "weg", "waffe", "modul")]
        Image.new("RGBA", (900, 600), (255, 0, 0, 128)).save(png, "PNG")

        def netz(adresse, timeout):
            if adresse.endswith("weg"):  # ein fehlendes Bild hält die übrigen nicht auf
                raise wissen.urllib.error.HTTPError(adresse, 404, "Not Found", None, None)
            return mock.MagicMock(__enter__=lambda _: io.BytesIO(png.getvalue()))
        with mock.patch.object(wissen, "BILDER", self.ordner / "bilder"), mock.patch.object(wissen, "PAUSE", 0), \
                mock.patch.object(wissen, "bilder", return_value={"Raven": adressen[:2]}), \
                mock.patch.object(wissen, "waffen", return_value=[{"bild": adressen[2]}]), \
                mock.patch.object(wissen, "modulliste", return_value=[{"bild": adressen[3]}] * 2), \
                mock.patch.object(wissen.urllib.request, "urlopen", side_effect=netz) as offen:
            wissen.bilder_laden()
            self.assertEqual({p.name for p in wissen.BILDER.iterdir()}, {"figur.webp", "waffe.webp", "modul.webp"})
            with Image.open(wissen.BILDER / "waffe.webp") as bild:
                self.assertEqual((bild.size, bild.mode), ((512, 341), "RGBA"))  # klein, aber durchsichtig wie bei Nexon
            wissen.bilder_laden()
            self.assertEqual(offen.call_count, 4 + 1)  # nur das fehlende noch einmal
            for bild in wissen.BILDER.iterdir():
                bild.unlink()
            for fehler in (OSError("kein Netz"), wissen.urllib.error.HTTPError("https://x", 429, "Too Many Requests", None, None)):
                offen.side_effect = fehler
                offen.reset_mock()
                wissen.bilder_laden()
                self.assertEqual(offen.call_count, 1)  # nicht tausendmal versuchen

    def test_kurz_warten(self):
        offen = self.laden(side_effect=TimeoutError())
        self.assertLessEqual(offen.call_args.kwargs["timeout"], 5)


if __name__ == "__main__":
    unittest.main()
