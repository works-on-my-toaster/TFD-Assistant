"""Läufe teilen und Nutzer zählen, gegen einen nachgebauten Server: python test_teilen.py"""
import json
import os
import re
import threading
import time
import unittest
from unittest import mock

import einfach
import teilen
import update
import wissen
from test_pannen import MitDateien, setUpModule  # holt die Spieldaten

LAUF = {"held": "Freyna", "waffe": "Sturmgewehr", "build": "Skill", "modus": "Trials", "gut": True, "karten": ["Hypernova", "Overcharge"], "loadout": None, "zeit": "2026-12-20 18:15"}
AUFNAHME = {"held": "Freyna", "waffe": "Sturmgewehr", "build": "Skill", "modus": "Trials", "dauer": 600, "schaden": 30_000_000_000, "karten": [[14, "Hypernova"]],
            "loadout": None, "video": "2026-12-20 18-15-10.mkv", "zeit": "2026-12-20 18:15:10"}


class Server:
    """Verhält sich wie der echte: merkt sich je Kennung die Einträge. kaputt: der wievielte Versuch scheitert."""

    def __init__(self):
        self.da, self.anfragen, self.kaputt = {}, [], ()

    def __call__(self, pfad, daten=None):
        self.anfragen.append((pfad, json.loads(json.dumps(daten))))
        if self.kaputt == "immer" or len(self.anfragen) in self.kaputt:
            raise ConnectionRefusedError("nicht da")
        if pfad.startswith("/aktiv/"):
            return {"aktiv": 3}
        läufe = self.da.setdefault(daten["id"], {})
        if daten["weg"] == "alles":
            del self.da[daten["id"]]
        else:
            for k in daten["weg"]:
                läufe.pop(k, None)
            läufe |= {e["schlüssel"]: {k: v for k, v in e.items() if k != "schlüssel"} for e in daten["neu"]}
        return {}

    def läufe(self):
        return [e for läufe in self.da.values() for e in läufe.values()]

    def pfade(self):
        return [p for p, _ in self.anfragen]


class MitTeilen(MitDateien):
    def setUp(self):
        super().setUp()
        self.server = Server()
        for ziel, name, wert in ((teilen, "GETEILT", self.ordner / "geteilt.json"), (teilen, "AKTIV", self.ordner / "aktiv.txt"), (teilen, "START", "0" * 32), (teilen, "fragen", self.server), (teilen, "ZERTIFIKAT", "…"),
                                 (update, "ADRESSE", "http://geheim.example:8443")):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def app(self, *läufe, **wahl):
        if läufe:
            for datei, einträge in ((einfach.LÄUFE, [e for e in läufe if "dauer" not in e]), (einfach.SCHÄDEN, [e for e in läufe if "dauer" in e])):
                datei.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in einträge), encoding="utf-8")
        app = super().app()
        app.rahmen_färben = app.vergrößern = mock.Mock()  # es gibt hier kein echtes Fenster
        app.wahl |= wahl
        return app

    def im_fenster(self, app):
        """Der Stand, den die Einstellungen zeigen."""
        app.geladen = True
        app.anzeigen()
        app.geladen = False
        return json.loads(app.fenster.run_js.call_args[0][0][len("zeigen("):-1])

    def melden(self, app):
        """Eine Runde von verbunden_bleiben."""
        einfach.beim_server_melden(app)
        app.takt()


class Teilen(MitTeilen):
    def test_ohne_einwilligung_geht_kein_lauf_raus(self):
        app = self.app(LAUF, AUFNAHME)
        self.assertEqual(app.wahl["teilen"], "Aus")
        self.melden(app)
        app.wählen("teilen", "An")
        app.wählen("teilen", "Aus")
        self.melden(app)
        self.assertEqual([p.split("/")[1] for p in self.server.pfade()], ["aktiv", "aktiv"])
        self.assertFalse(teilen.GETEILT.exists())  # auch keine Kennung

    def test_eingeschaltet_stehen_dort_dieselben_läufe_wie_hier(self):
        app = self.app(LAUF, LAUF | {"gut": False}, AUFNAHME, teilen="An")
        self.melden(app)
        self.assertEqual((len(self.server.läufe()), app.verbindung), (3, {"aktive": 3, "stand": "da", "geteilt": 3}))
        self.melden(app)
        self.assertEqual(self.server.pfade().count("/laeufe"), 1)  # nichts Neues, nichts zu schicken
        app.eintrag_ändern("lauf", LAUF, False)
        app.eintrag_ändern("schaden", AUFNAHME, 5)
        self.melden(app)
        self.assertEqual(sorted((e["gut"], e["schaden"]) for e in self.server.läufe() if e["schaden"]), [(None, 5)])
        self.assertEqual([e["gut"] for e in self.server.läufe() if e["art"] == "lauf"], [False])  # jetzt zweimal derselbe Lauf
        app.eintrag_ändern("schaden", AUFNAHME | {"schaden": 5})
        app.läufe_löschen()
        self.melden(app)
        self.assertEqual((self.server.läufe(), app.verbindung["geteilt"]), ([], 0))
        app.zurückholen(app.sicherungen[0]["name"])
        self.melden(app)
        self.assertEqual(len(self.server.läufe()), 1)

    def test_ein_neuer_lauf_mit_loadout_und_wieder_zurück(self):
        app = self.app(held="Freyna", waffe="Pistole", build="Waffe", teilen="An")
        app.loadout_merken("Freyna", {"module": ["Skill Expansion"], "waffen": [None, None, None]})
        app.wahl["lauf"] = [{"name": "Hypernova", "merkmale": [], "stärken": [], "held": "Freyna"}]
        app.lauf_beenden(True)
        self.melden(app)
        [lauf] = self.server.läufe()
        self.assertEqual((lauf["waffe"], lauf["loadout"]), ("Pistole", {"module": ["Skill Expansion"], "waffen": [None, None, None]}))
        self.melden(self.app(teilen="An"))  # nach einem Neustart ist es noch derselbe Lauf
        self.assertEqual(self.server.pfade().count("/laeufe"), 1)
        app.lauf_zurückholen()
        self.melden(app)
        self.assertEqual(self.server.läufe(), [])

    def test_was_geschickt_wird(self):
        app = self.app(LAUF | {"held": "Ultimate-Bunny", "karten": ["Bessere Erkenntnis (Einschlagmunition)", "Fertigkeitserweiterung", "Hypernova", "Sk|ll <3 „x“", "?!"], "fremd": "C:\\Users\\Name"}, AUFNAHME, teilen="An")
        self.melden(app)
        lauf, aufnahme = sorted(self.server.läufe(), key=lambda e: e["art"])
        deutsch = {m["de"]: m["name"] for m in wissen.modulliste()}
        self.assertEqual(lauf, {"art": "lauf", "tag": "2026-12-20", "held": "Ultimate-Bunny", "waffe": "Sturmgewehr", "stil": "Skill", "modus": "Trials", "gut": True, "dauer": None, "schaden": None,
                                "karten": ["Better Insight (Impact Rounds)", deutsch.get("Fertigkeitserweiterung", "Fertigkeitserweiterung"), "Hypernova", "Skll 3 x"], "loadout": None})
        self.assertEqual(aufnahme, {"art": "schaden", "tag": "2026-12-20", "held": "Freyna", "waffe": "Sturmgewehr", "stil": "Skill", "modus": "Trials", "gut": None, "dauer": 600,
                                    "schaden": 30_000_000_000, "karten": [[14, "Hypernova"]], "loadout": None})
        for _, daten in self.server.anfragen[1:]:
            self.assertEqual(set(daten), {"id", "app", "neu", "weg"})
            self.assertNotRegex(json.dumps(daten), r"18[:-]15|mkv|Users")  # weder Uhrzeit noch Video noch Unbekanntes

    def test_alte_läufe(self):
        """Aus der Zeit, als die App sich weder Spielmodus noch Waffe und Loadout gemerkt hat, manche auch ohne Datum."""
        alt = {"held": "Freyna", "build": "Skill", "gut": True, "karten": ["Hypernova"]}
        app = self.app(alt, alt | {"zeit": "2026-12-01 10:00"}, alt | {"zeit": None}, teilen="An")
        self.melden(app)
        [lauf] = self.server.läufe()
        self.assertEqual((lauf["tag"], lauf["modus"], lauf["waffe"], lauf["loadout"]), ("2026-12-01", "Trials", None, None))

    def test_ohne_internet(self):
        app = self.app(LAUF, teilen="An")
        self.server.kaputt = "immer"
        with self.assertLogs(level="WARNING"):
            self.melden(app)
        self.assertEqual(app.verbindung, {"aktive": None, "stand": "fehler", "geteilt": None})
        self.server.kaputt = ()
        app.später = 0
        self.melden(app)
        self.assertEqual((len(self.server.läufe()), app.verbindung["stand"]), (1, "da"))

    def test_viele_läufe_und_ein_abbruch_mittendrin(self):
        app = self.app(*[LAUF | {"karten": [f"Karte {i}"]} for i in range(230)], teilen="An")
        self.server.kaputt = (4,)  # Zahl, zwei Pakete, dann bricht es ab
        with self.assertLogs(level="WARNING"):
            self.melden(app)
        self.assertEqual((app.verbindung["aktive"], app.verbindung["stand"], len(self.server.läufe())), (3, "fehler", 100))
        app.später = 0
        self.melden(app)
        self.assertEqual((app.verbindung["geteilt"], len(self.server.läufe()), len(self.server.da)), (230, 230, 1))
        gesendet = [e["schlüssel"] for _, d in self.server.anfragen if d for e in d["neu"]]
        self.assertEqual(len(gesendet), 230 + 50)  # nur das abgebrochene Paket ging zweimal
        self.assertLessEqual(max(len(d["neu"]) for _, d in self.server.anfragen if d), 50)
        app.läufe_löschen()
        self.melden(app)
        self.assertEqual(self.server.läufe(), [])
        self.assertLessEqual(max(len(d["weg"]) for _, d in self.server.anfragen if d), 200)

    def test_ausschalten_wirkt_mitten_im_schicken(self):
        app = self.app(*[LAUF | {"karten": [f"Karte {i}"]} for i in range(230)], teilen="An")

        def fragen(pfad, daten=None):
            if self.server.pfade().count("/laeufe") == 1:  # während das zweite Paket unterwegs ist
                app.wählen("teilen", "Aus")
            return self.server(pfad, daten)
        with mock.patch.object(teilen, "fragen", fragen):
            self.melden(app)
        self.melden(app)
        self.assertEqual((len(self.server.läufe()), app.wahl["teilen"], app.verbindung["geteilt"]), (100, "Aus", 100))

    def test_nach_einem_fehler_erst_später_wieder(self):
        """Sonst schickte jede App jede Minute dasselbe Paket, wenn der Server es nicht annimmt."""
        app = self.app(LAUF, teilen="An")
        self.server.kaputt = (2,)
        with self.assertLogs(level="WARNING"):
            self.melden(app)
        self.melden(app)
        self.assertEqual((self.server.pfade().count("/laeufe"), app.verbindung["aktive"], app.verbindung["stand"]), (1, 3, "fehler"))
        app.wählen("teilen", "An")  # wer selbst noch einmal klickt, wartet nicht
        self.melden(app)
        self.assertEqual(app.verbindung["stand"], "da")

    def test_vom_server_löschen(self):
        app = self.app(LAUF, AUFNAHME, teilen="An")
        self.melden(app)
        [erste] = self.server.da
        self.server.kaputt = "immer"
        app.befehl("teilen_löschen", [])
        stand = self.im_fenster(app)
        self.assertEqual((stand["wahl"]["teilen"], stand["verbindung"]), ("Aus", {"aktive": 3, "stand": "löscht", "geteilt": 2}))
        with self.assertLogs(level="WARNING"):
            self.melden(app)
        self.assertEqual((app.verbindung["stand"], len(self.server.läufe())), ("löscht", 2))
        app = self.app()  # auch nach einem Neustart vergisst sie es nicht
        self.assertEqual(app.verbindung["stand"], "löscht")
        self.server.kaputt = ()
        self.melden(app)
        self.assertEqual((self.server.da, app.verbindung, len(app.läufe), len(app.schäden)), ({}, {"aktive": 3, "stand": None, "geteilt": None}, 1, 1))
        self.assertEqual(app.wahl["teilen"], "Aus")
        self.assertFalse(teilen.GETEILT.exists())
        app.wählen("teilen", "An")
        self.melden(app)
        self.assertEqual(len(self.server.läufe()), 2)
        self.assertNotIn(erste, self.server.da)  # niemand kann alt und neu zusammenbringen

    def test_ohne_mitzählen_meldet_sich_die_app_nicht(self):
        einfach.NICHT_ZÄHLEN.touch()  # im Installer abgewählt
        app = self.app(LAUF)
        self.assertFalse(einfach.NICHT_ZÄHLEN.exists())
        self.melden(app)
        self.assertEqual((self.server.pfade(), app.verbindung["aktive"]), ([], None))
        self.assertEqual(self.app().wahl["zählen"], "Aus")  # auch nach einem Neustart
        app.wählen("teilen", "An")  # das geht auch, ohne mitgezählt zu werden
        self.melden(app)
        self.assertEqual((self.server.pfade(), app.verbindung["stand"]), (["/laeufe"], "da"))
        app.wählen("zählen", "An")
        self.melden(app)
        self.assertEqual(app.verbindung["aktive"], 3)
        app.wählen("zählen", "Aus")
        self.assertIsNone(app.verbindung["aktive"])

    def test_eine_sicherung_schaltet_das_mitzählen_nicht_wieder_ein(self):
        app = self.app(LAUF)
        app.wahl_speichern()
        app.sichern()
        app.wählen("zählen", "Aus")
        app.zurückholen(app.sicherungen[0]["name"])
        self.assertEqual(app.wahl["zählen"], "Aus")

    def test_eine_sicherung_schaltet_das_teilen_nicht_wieder_ein(self):
        app = self.app(LAUF)
        app.wählen("teilen", "An")
        app.sichern()
        app.wählen("teilen", "Aus")
        app.zurückholen(app.sicherungen[0]["name"])
        self.assertEqual((app.wahl["teilen"], self.app().wahl["teilen"]), ("Aus", "Aus"))
        self.melden(app)
        self.assertNotIn("/laeufe", self.server.pfade())

    def test_kennung(self):
        app = self.app(LAUF, teilen="An")
        self.server.kaputt = (2,)
        with self.assertLogs(level="WARNING"):
            self.melden(app)
        kennung = json.loads(teilen.GETEILT.read_bytes())["id"]  # steht schon da, bevor der erste Lauf beim Server ist
        app.später = 0
        self.melden(app)
        self.assertEqual(list(self.server.da), [kennung])
        self.assertRegex(kennung, r"^[0-9a-f]{32}$")
        zähler = {p.removeprefix("/aktiv/") for p in self.server.pfade() if "aktiv" in p}
        self.assertEqual(len(zähler), 1)
        self.assertNotIn(kennung, zähler)  # die Zählung verrät nicht, wessen Läufe es sind
        self.assertNotIn(kennung, app.bericht() + json.dumps(app.wahl))
        for kaputt in (b"", b"\0\0", b"null", b'{"id": 5}', b'{"id": "x", "dort": []}'):
            teilen.GETEILT.write_bytes(kaputt)
            self.melden(app)
            self.assertRegex(json.loads(teilen.GETEILT.read_bytes())["id"], r"^[0-9a-f]{32}$")
            self.assertEqual(app.verbindung["stand"], "da")

    def test_neustart_zählt_nicht_doppelt(self):
        """Der Server zählt eine geschlossene App noch 2,5 Minuten mit. Wer sie gleich wieder öffnet, ist trotzdem nur einer."""
        def start(zufall):
            teilen.START = zufall * 32
            teilen.aktive()
            return self.server.pfade()[-1].removeprefix("/aktiv/")

        def vor(sekunden):
            os.utime(teilen.AKTIV, (time.time() - sekunden,) * 2)

        self.assertEqual([start("a"), start("b"), start("c")], ["a" * 32] * 3)
        vor(170)
        self.assertEqual(start("d"), "a" * 32)
        vor(200)  # der Server hat sie vergessen, also wieder eine neue
        self.assertEqual(start("e"), "e" * 32)
        for kaputt in (b"", b"\xff\0", b"x" * 32, b"/laeufe"):
            teilen.AKTIV.write_bytes(kaputt)
            self.assertEqual(start("f"), "f" * 32)
        with mock.patch.object(wissen, "schreiben", side_effect=PermissionError):  # gezählt wird auch ohne die Datei
            teilen.AKTIV.unlink()
            self.assertEqual([start("a"), teilen.aktive()], ["a" * 32, 3])

    def test_unsinn_statt_einer_zahl(self):
        app = self.app()
        for antwort in ({}, [], None, {"aktiv": "viele"}, {"aktiv": None}):
            with mock.patch.object(teilen, "fragen", return_value=antwort):
                app.klappt = True
                with self.assertLogs(level="WARNING"):
                    self.melden(app)
                self.assertIsNone(app.verbindung["aktive"], antwort)

    def test_nebenher(self):
        """Der Thread aus main(): meldet sich von selbst, und ein Klick wirkt sofort und nicht erst nach einer Minute."""
        app = self.app(LAUF)

        def warten(stand):
            ende = time.monotonic() + 10
            while app.verbindung["stand"] != stand or app.verbindung["aktive"] != 3:
                self.assertLess(time.monotonic(), ende)
                app.takt()
                time.sleep(0.01)
        faden = threading.Thread(target=einfach.verbunden_bleiben, args=(app,), daemon=True)

        def beenden():  # sonst meldet er sich noch im nächsten Test
            with mock.patch.object(einfach, "beim_server_melden", side_effect=SystemExit):
                app.anstoß.set()
                faden.join(10)
        faden.start()
        self.addCleanup(beenden)
        warten(None)
        app.befehl("wählen", ["teilen", "An"])
        warten("da")
        app.befehl("teilen_löschen", [])
        warten(None)
        self.assertEqual(self.server.da, {})

    def test_ohne_server(self):
        """Aus dem Quelltext gestartet kennt die App keinen Server: Sie zählt nicht, teilt nicht und zeigt nichts davon."""
        for ziel, name in ((update, "ADRESSE"), (teilen, "ZERTIFIKAT")):
            with mock.patch.object(ziel, name, ""):
                self.assertFalse(teilen.möglich())
                self.assertIsNone(self.app().verbindung)
        self.assertTrue(teilen.möglich())
        self.assertEqual(self.app().verbindung, {"aktive": None, "stand": None, "geteilt": None})


class Hinweis(MitTeilen):
    def test_risiko_bis_man_es_bestätigt(self):
        app = self.app()
        self.assertFalse(app.wahl["risiko"])
        app.befehl("wählen", ["risiko", True])
        self.assertTrue(self.app().wahl["risiko"])
        self.wahl.write_text('{"sprache": "Deutsch", "version": "2.1.1"}', encoding="utf-8")  # wer schon länger dabei ist, sieht ihn auch
        self.assertFalse(self.app().wahl["risiko"])

    def test_text_sagt_worum_es_geht(self):
        for texte, worte in ((einfach.TEXTE["risiko_text"], ("Nexon", r"gebannt|banned")), (einfach.TEXTE["hilfe_bann_text"], ("Nexon", r"eigenes Risiko|own risk", r"dauerhaft|permanent"))):
            for text in texte:
                for wort in worte:
                    self.assertTrue(re.search(wort, text), (wort, text))


if __name__ == "__main__":
    unittest.main()
