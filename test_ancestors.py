"""Ancestors-Module im Spiel bewerten, geprüft an einem echten Infofenster (test_ancestors.webp)."""
import unittest
from unittest import mock

import numpy as np
from PIL import Image

import ancestors
import einfach
import einsetzen
import test_pannen

BILD = Image.open("test_ancestors.webp").convert("RGB")
TIPP = {"titel": ["Test", "Test"], "modul": "Hypothermia", "zweck": [], "gut": ["kritrate", "kritschaden"], "mittel": ["Tech"], "egal": ["def"]}


def setUpModule():
    global OCR
    einfach.wissen.spieldaten_aktualisieren()
    einfach.wissen.waffen_aktualisieren()
    OCR = einfach.Texterkennung()


def tearDownModule():
    OCR.schließen()


class Lesen(unittest.TestCase):
    def setUp(self):
        self.rat = ancestors.Rat({"Viessa": [TIPP]})

    def test_infofenster(self):
        for größe in ((1920, 1080), (2560, 1440), (1600, 900)):
            (_, _, held, zeilen), = self.rat.lesen(einsetzen.einpassen(BILD.resize(größe, Image.LANCZOS)), OCR)
            self.assertEqual((held, [z[1:] for z in zeilen]), ("Viessa", [("mp", False, True), ("hp", False, True)]))

    def test_anderswo_nichts(self):
        self.assertEqual(self.rat.lesen(Image.open("test_module.webp").convert("RGB"), OCR), [])  # dort liegt ein graues Infofenster
        for farbe in ("black", "#bebebe", "white"):
            self.assertEqual(ancestors.fenster_finden(Image.new("RGB", (1920, 1080), farbe)), [])

    def test_nachteil(self):
        bild = BILD.copy()
        x, y = 1205, 435  # aus dem grünen Pfeil der zweiten Zeile wird ein roter
        r, g, b = bild.crop((x, y - 5, x + 18, y + 25)).split()
        bild.paste(Image.merge("RGB", (g, r, b)), (x, y - 5))
        self.assertEqual([z[2] for z in self.rat.lesen(bild, OCR)[0][3]], [False, True])

    def test_namen_der_werte(self):
        for text, name in (("Skill Critical Hit Rate [1-2]%", "kritrate"), ("Fertigkeiten-KritTrefferrate", "kritrate"), ("Skill Critical Hit Damage", "kritschaden"),
                           ("Fertigkeiten-KritSchaden", "kritschaden"), ("Skill Cooldown", "abklingzeit"), ("Fertigkeiten-Abklingzeit", "abklingzeit"),
                           ("Skill Duration UP", "dauer"), ("Fertigkeitendauer", "dauer"), ("Skill Effect Range", "reichweite"), ("Fertigkeitenkosten", "kosten"),
                           ("Non-Attribute Skill Power Boost Ratio", "attributlos"), ("Chill Skill Power Boost Ratio", "Chill"),
                           ("Steigerung der Kälte-Fertigkeitsstärke", "Chill"), ("Singular Skill Modifier", "Singular"), ("Tech-Fertigkeiten-Modifikator", "Tech"),
                           ("Max HP", "hp"), ("Max. LP", "hp"), ("Max Shield", "schild"), ("DEF", "def"), ("VER", "def"), ("Skill Power Modifier", None)):
            self.assertEqual(ancestors.wert_erkennen(text), name, text)

    def test_urteil(self):
        def urteil(*werte):
            return ancestors.bewerten([(name, minus, schwach) for name, minus, schwach in werte], [TIPP])[0]
        self.assertEqual(urteil(("kritrate", False, False), ("kritschaden", False, False), ("def", True, False)), "gut")
        self.assertEqual(urteil(("kritrate", False, False), ("kritschaden", False, False), ("Tech", True, False)), "gut")
        self.assertEqual(urteil(("kritrate", False, True), ("kritschaden", False, True)), "mittel")
        self.assertEqual(urteil(("kritrate", False, False), ("hp", False, False)), "mittel")
        self.assertEqual(urteil(("kritrate", False, False), ("kritschaden", True, False)), "schlecht")
        self.assertEqual(urteil(("mp", False, False), ("hp", False, False)), "schlecht")

    def test_ohne_empfehlung(self):
        self.rat.figuren = {}
        (*_, zeilen, _), = self.rat.schilder(self.rat.lesen(BILD, OCR), [], lambda s, **w: s, "Deutsch")
        self.assertEqual(zeilen, ["anc_ohne", "Viessa"])


class Ablauf(test_pannen.MitDateien):
    def setUp(self):
        super().setUp()
        self.app_ = app = self.app()
        app.ocr, app.overlay = OCR, mock.Mock(ende=0)
        app.overlay.rahmen.winfo_viewable.return_value = True
        app.wahl["held"] = "Ultimate-Viessa"
        app.wahl["loadouts"] = {"Ultimate-Viessa": {"module": ["Hypothermia"], "waffen": [None] * 3}}
        self.bild = BILD
        for ersatz in (mock.patch.object(einfach, "spielfenster", return_value=(0, 0, 1920, 1080)),
                       mock.patch.object(einfach.win32api, "GetCursorPos", return_value=(1780, 640)),
                       mock.patch.object(einfach.ImageGrab, "grab", side_effect=lambda *_, **__: self.bild)):
            ersatz.start()
            self.addCleanup(ersatz.stop)

    def mit_schildern(self):
        schild, x, y = self.app_.overlay.einblenden.call_args.args
        self.bild = BILD.copy()
        self.bild.paste(schild, (x, y), Image.fromarray(((np.asarray(schild) != (255, 0, 254)).any(2) * 237).astype(np.uint8)))

    def test_ohne_im_spiel_zeigen_und_ohne_blinken(self):
        app = self.app_
        app.auswerten(False)  # sieht das Infofenster, danach übernimmt takt
        self.assertTrue(app.modulseite)
        self.assertTrue(app.einsetzen_zeigen())
        self.assertEqual([s[4] for s in app.einsetzbild[2]], [["Schlecht", "für Unterkühlung"], ["Schlecht"], ["Nicht empfohlen"]])
        for _ in range(3):  # Windows nimmt die Schilder mit auf
            self.mit_schildern()
            self.assertTrue(app.einsetzen_zeigen())
        app.overlay.einblenden.assert_called_once()
        self.bild = Image.new("RGB", (1920, 1080), "#30343a")  # Fenster zu
        self.assertFalse(app.einsetzen_zeigen())
        app.overlay.weg.assert_called_once()

    def test_ausgeschaltet(self):
        self.app_.befehl("wählen", ["bewerten", "Aus"])
        self.assertFalse(self.app_.einsetzen_zeigen())
        self.app_.overlay.einblenden.assert_not_called()

    def test_zusammen_mit_im_spiel_zeigen(self):
        self.app_.befehl("einsetzen", ["Ultimate-Viessa"])
        self.assertTrue(self.app_.einsetzen_zeigen())
        self.assertEqual(self.app_.einsetzbild[2][0][4][0], "Schlecht")


if __name__ == "__main__":
    unittest.main()
