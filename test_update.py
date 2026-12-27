"""Start: python -m unittest test_update   (eigener kleiner Server auf diesem PC, ohne Internet, Ton und Fenster)"""
import hashlib
import http.server
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import einfach
import update
from test_pannen import MitDateien, setUpModule  # holt die Spieldaten

INSTALLER = b"MZ" + b"installer" * 40_000


def brief(version, unterschrift="00", inhalt=INSTALLER):
    daten = json.dumps({"version": version, "größe": len(inhalt), "sha256": hashlib.sha256(inhalt).hexdigest()})
    return json.dumps({"daten": daten, "unterschrift": unterschrift}).encode()


class MitServer(unittest.TestCase):
    """dateien: was der Server ausliefert. echt() ist hier nur ein Platzhalter, "00" gilt als richtig."""

    def setUp(self):
        super().setUp()
        self.dateien = dateien = {}
        self.gefragt = gefragt = []

        class Antwort(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                gefragt.append(self.path)
                inhalt = dateien.get(self.path)
                self.send_response(200 if inhalt else 404)
                self.end_headers()
                self.wfile.write(inhalt or b"")

            def log_message(self, *_):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Antwort)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.adresse, self.ordner = f"http://127.0.0.1:{server.server_port}", Path(ordner.name) / "update"
        for name, wert in (("ADRESSE", self.adresse), ("ORDNER", self.ordner), ("echt", lambda daten, unterschrift: unterschrift == b"\0")):
            p = mock.patch.object(update, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def anbieten(self, version, **werte):
        self.dateien.update({"/version.json": brief(version, **werte), f"/TFD-Assistant-{version}.exe": INSTALLER})


class Laden(MitServer):
    def test_nur_ganze_und_richtige_dateien(self):
        ziel, summe, gemeldet = self.ordner / "a" / "b.bin", hashlib.sha256(INSTALLER).hexdigest(), []
        self.dateien |= {"/gut": INSTALLER, "/kurz": INSTALLER[:-1], "/lang": INSTALLER + b"x" * 200_000, "/falsch": b"X" + INSTALLER[1:]}
        for name in ("kurz", "lang", "falsch"):
            with self.subTest(name), self.assertRaises(ValueError):
                update.laden(f"{self.adresse}/{name}", ziel, len(INSTALLER), summe)
            self.assertEqual(list(ziel.parent.iterdir()), [])
        with self.assertRaises(OSError):
            update.laden(f"{self.adresse}/fehlt", ziel, len(INSTALLER), summe)
        update.laden(f"{self.adresse}/gut", ziel, len(INSTALLER), summe, gemeldet.append)
        self.assertEqual((ziel.read_bytes(), gemeldet[-1]), (INSTALLER, len(INSTALLER)))
        self.assertEqual(gemeldet, sorted(gemeldet))

    def test_im_spiel_gebremst(self):
        self.dateien["/gut"], beginn = INSTALLER, time.monotonic()
        update.laden(f"{self.adresse}/gut", self.ordner / "b", len(INSTALLER), hashlib.sha256(INSTALLER).hexdigest(), gebremst=lambda: True)
        self.assertGreater(time.monotonic() - beginn, len(INSTALLER) / update.TEMPO_IM_SPIEL * 0.9)

    def test_nur_neuere_versionen(self):
        for angeboten, neuer in (("2.9", False), ("2.10", True), ("2.9.1", True), ("3", True), ("2.8.9", False)):
            with self.subTest(angeboten):
                self.anbieten(angeboten)
                self.assertEqual(bool(update.nachsehen("2.9")), neuer)

    def test_gefälschte_unterschrift(self):
        self.anbieten("9.9", unterschrift="01")
        with self.assertRaises(ValueError):
            update.nachsehen("2.9")

    def test_holen_lädt_nur_einmal_und_räumt_auf(self):
        self.anbieten("9.9")
        self.ordner.mkdir()
        (self.ordner / "TFD-Assistant-9.8.exe").write_bytes(b"alt")
        neu = update.nachsehen("2.9")
        for _ in range(2):
            self.assertEqual(update.holen(neu).read_bytes(), INSTALLER)
        self.assertEqual([p.name for p in self.ordner.iterdir()], ["TFD-Assistant-9.9.exe"])
        self.assertEqual(self.gefragt.count("/TFD-Assistant-9.9.exe"), 1)
        update.holen(neu).write_bytes(b"halb")  # beschädigt: neu laden
        self.assertEqual(update.holen(neu).read_bytes(), INSTALLER)


class Unterschrift(unittest.TestCase):
    def test_bekanntes_beispiel(self):  # aus RFC 6979, A.2.5: Nachricht "sample", P-256, SHA-256
        schlüssel = bytes.fromhex("60FED4BA255A9D31C961EB74C6356D68C049B8923B61FA6CE669622E60F29FB6"
                                   "7903FE1008B8BC99A41AE9E95628BC64F2F1B20C2D7E9F5177A3C294D4462299")
        unterschrift = bytes.fromhex("EFD48B2AACB6A8FD1140DD9CD45E81D69D2C877B56AAF991C34D0EA84EAF3716"
                                     "F7CB1C942D657C41D436C7A1B6E29F65F3E900DBB9AFF4064DC4AB2F843ACDA8")
        self.assertTrue(update.echt(b"sample", unterschrift, schlüssel))
        self.assertFalse(update.echt(b"Sample", unterschrift, schlüssel))
        self.assertFalse(update.echt(b"sample", unterschrift[:-1] + b"\0", schlüssel))
        self.assertFalse(update.echt(b"sample", b"", schlüssel))
        self.assertFalse(update.echt(b"sample", unterschrift, bytes(64)))
        self.assertFalse(update.echt(b"sample", unterschrift))  # nicht mit dem Schlüssel der App unterschrieben


class InDerApp(MitServer, MitDateien):
    def warten(self, app, stand):
        ende = time.monotonic() + 10
        while (app.update or {}).get("stand") != stand and time.monotonic() < ende:
            app.takt()
            time.sleep(0.01)
        self.assertEqual(app.update["stand"], stand)

    def test_von_selbst_und_auf_knopfdruck(self):
        app = self.app()
        with mock.patch.object(einfach, "VERSION", "2.9"):
            threading.Thread(target=einfach.aktuell_halten, args=(app,), daemon=True).start()
            self.warten(app, "fehler")  # der Server antwortet noch nicht
            self.assertIsNone(app.installer)
            self.anbieten("2.9")
            app.befehl("update_suchen", [])
            self.warten(app, "aktuell")
            self.anbieten("2.10")
            app.befehl("update_suchen", [])
            self.warten(app, "bereit")
            self.assertEqual((app.update["version"], app.installer.read_bytes()), ("2.10", INSTALLER))
            self.dateien.clear()  # später ist der Server weg: Das geladene Update bleibt
            app.befehl("update_suchen", [])
            time.sleep(0.3)
            app.takt()
            self.warten(app, "bereit")
            self.assertTrue(app.installer.exists())

    def test_unsinn_vom_server(self):
        """Etwa von der Anmeldeseite eines WLANs. Die Suche endet trotzdem, sonst bliebe der Knopf für immer grau."""
        app = self.app()
        threading.Thread(target=einfach.aktuell_halten, args=(app,), daemon=True).start()
        for antwort in (b"<html>", b"[]", b"{}", b'{"daten": 1, "unterschrift": "00"}', b'{"daten": "{}", "unterschrift": 5}'):
            self.warten(app, "fehler")
            app.update = None
            self.dateien["/version.json"] = antwort
            app.befehl("update_suchen", [])
        self.warten(app, "fehler")

    def test_fehlende_stimme_lädt_und_gilt_dann(self):
        app, stimme = self.app(), {"Thorsten": [("t.onnx", f"{self.adresse}/t", len(INSTALLER), hashlib.sha256(INSTALLER).hexdigest())]}
        with mock.patch.object(einfach, "STIMMEN", self.ordner / "stimmen"), mock.patch.object(einfach.Stimme, "DATEIEN", stimme), \
                mock.patch.object(app.stimme, "sprechen") as sprechen, mock.patch.object(app, "einblenden") as einblenden:
            def fertig():
                ende = time.monotonic() + 10
                while app.stimme_lädt and time.monotonic() < ende:
                    app.takt()
                    time.sleep(0.01)
            app.befehl("wählen", ["ausgabe", "Stimme"])
            self.assertEqual((app.wahl["ausgabe"], app.stimme_lädt["name"]), ("Overlay", "Thorsten"))
            fertig()  # der Server hat sie nicht
            self.assertEqual((app.wahl["ausgabe"], einblenden.call_args.args), ("Overlay", ("stimme_fehler",)))
            with mock.patch.object(update, "laden", side_effect=OSError()) as laden:  # ein Fehler ohne Text ist auch einer
                app.befehl("wählen", ["ausgabe", "Stimme"])
                fertig()
            self.assertEqual((laden.call_count, einblenden.call_args), (1, mock.call("stimme_fehler", fehler="OSError: ")))
            self.dateien["/t"] = INSTALLER
            app.befehl("wählen", ["ausgabe", "Stimme"])
            app.befehl("wählen", ["ausgabe", "Fenster"])  # umentschieden: Sie lädt fertig, aber die App stellt nichts um
            fertig()
            self.assertEqual((app.wahl["ausgabe"], app.stimme.fehlt("Thorsten"), sprechen.call_count), ("Fenster", [], 0))
            (einfach.STIMMEN / "t.onnx").unlink()
            app.befehl("wählen", ["ausgabe", "Stimme"])
            fertig()
            self.assertEqual((app.wahl["ausgabe"], sprechen.call_args.args), ("Stimme", ("Thorsten",)))

    def test_sprachmodell_lädt_nur_auf_knopfdruck(self):
        summe, adressen = hashlib.sha256(INSTALLER).hexdigest(), []
        dateien = [(n, f"{self.adresse}/{n}", len(INSTALLER), summe) for n in ("woerter.model", "modell.onnx")]
        app, echt = self.app(), update.laden
        with mock.patch.object(einfach, "MODELL", self.ordner / "modell"), mock.patch.object(einfach, "MODELLDATEIEN", dateien), \
                mock.patch.object(app, "einblenden") as einblenden, mock.patch.object(update, "laden", side_effect=lambda a, *r, **k: (adressen.append(a), echt(a, *r, **k))):
            def fertig():
                ende = time.monotonic() + 10
                while app.modell_lädt is not None and time.monotonic() < ende:
                    app.takt()
                    time.sleep(0.01)
            app.deuten(1, "Hallo", False)
            self.assertEqual(adressen, [])  # Fragen allein lädt nichts
            self.dateien["/woerter.model"] = INSTALLER
            app.befehl("modell_laden", [])
            fertig()
            self.assertEqual(einblenden.call_args.args, ("modell_fehler",))
            self.assertFalse((einfach.MODELL / "modell.onnx").exists())
            self.dateien["/modell.onnx"] = INSTALLER
            app.befehl("modell_laden", [])
            app.befehl("modell_laden", [])  # doppelt geklickt
            fertig()
            self.assertEqual(einblenden.call_args.args, ("modell_da",))
            self.assertEqual([a.rsplit("/", 1)[1] for a in adressen], ["woerter.model", "modell.onnx", "modell.onnx"])  # was schon da ist, lädt sie nicht noch einmal
            self.assertEqual((einfach.MODELL / "modell.onnx").read_bytes(), INSTALLER)

    def test_andere_sprache_ohne_stimme(self):
        app = self.app()
        app.wahl["ausgabe"] = "Stimme"
        with mock.patch.object(einfach.Stimme, "fehlt", lambda _, name: [] if name == "Thorsten" else [("x", f"{self.adresse}/x", 1, "")]), \
                mock.patch.object(app.stimme, "sprechen"):
            app.befehl("wählen", ["sprache", "English"])
            self.assertEqual(app.wahl["ausgabe"], "Overlay")
            app.takt()
            self.assertEqual(app.stimme_lädt["name"], "Heart")


if __name__ == "__main__":
    unittest.main()
