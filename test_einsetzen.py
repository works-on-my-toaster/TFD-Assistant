"""Module im Spiel anzeigen, geprüft an einem echten Bild der Modulseite (test_module.webp)."""
import unittest
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import einfach
import einsetzen
import test_pannen

SEITE = Image.open("test_module.webp").convert("RGB")
KARTE = SEITE.crop((518, 567, 642, 738))  # "Nimble Fingers" aus der Liste, sie sieht auf einem Platz genauso aus
MODULE = ["Glacial Cloud", "Nimble Fingers", "Skill Insight", "MP Harvest"]
OHNE_TOOLTIP = SEITE.copy()
for platz in ((4, 0), (5, 0), (4, 1), (5, 1)):
    OHNE_TOOLTIP.paste(SEITE.crop((666, 98, 796, 278)), (einsetzen.PLÄTZE[platz][0], einsetzen.PLÄTZE[platz][1] - 2))


SOCKEL = OHNE_TOOLTIP.copy()  # echtes Bild mit kristallisierten Plätzen, auf dreien liegen schon Schilder der App
SOCKEL.paste(Image.open("test_sockel.webp").convert("RGB"), (500, 68))
BUILD = ["Glacial Cloud", "MP Harvest", "Nimble Fingers", "Shield Consumption", "Skill Concentration", "Skill Insight", "Skill Expansion",
         "Dangerous Ambush", "Emergency Measures", "Front Lines", "Hunter's Resolution", "Increased Power"]


def mit_schildern(bild, hilfe):
    """Das nächste Foto vom Spiel: Windows nimmt die Schilder der App mit auf."""
    schilder, x, y = einsetzen.bild_malen(hilfe.sichtbar, "Fehlende Module: 3", 1)
    deckt = Image.fromarray(((np.asarray(schilder) != (255, 0, 254)).any(2) * 237).astype(np.uint8))
    bild = bild.copy()
    bild.paste(schilder, (x, y), deckt)
    return bild


def waffenseite(name, versatz=(0, 0), voll=()):
    """Nachgebaut aus der Seite des Descendants, die Anordnung stammt von Nexons Bild aus der Modul-Anleitung. voll: {Platz: Modul}"""
    bild, schrift = OHNE_TOOLTIP.copy(), lambda größe: ImageFont.truetype("segoeui.ttf", größe)
    leer = SEITE.crop((666, 98, 796, 278))
    bild.paste("#101214", (32, 78, 1420, 474))
    stift = ImageDraw.Draw(bild)
    stift.text((98, 84), name, "white", schrift(20))
    stift.text((98, 114), "Hand Cannon", "#c8c8c8", schrift(18))
    for platz in einsetzen.WAFFENPLÄTZE:
        x, y = (a + b for a, b in zip(einsetzen.PLÄTZE[platz], versatz))
        bild.paste(leer, (x, y - 2))
        if platz in voll:
            stift.rectangle((x, y, x + 130, y + 177), "#26282c")
            for i, wort in enumerate(voll[platz].split()):
                stift.text((x + 65, y + 116 + 22 * i), wort, "white", schrift(18), "mm")
    return bild


def setUpModule():
    global OCR
    einfach.wissen.spieldaten_aktualisieren()
    einfach.wissen.waffen_aktualisieren()
    OCR = einfach.Texterkennung()


def tearDownModule():
    OCR.schließen()


def mit_karte(platz, bild=OHNE_TOOLTIP):
    bild = bild.copy()
    bild.paste(KARTE, einsetzen.PLÄTZE[platz])
    return bild


class Erkennen(unittest.TestCase):
    def setUp(self):
        self.hilfe = einsetzen.Hilfe()

    def test_leere_und_belegte_plätze(self):
        self.assertTrue(self.hilfe.sehen(OHNE_TOOLTIP, OCR, MODULE))
        self.assertEqual(self.hilfe.held, "Viessa")
        self.assertEqual(self.hilfe.drin, {(0, 0): "Glacial Cloud"})
        self.assertEqual(self.hilfe.sichtbar, {(1, 0): "Nimble Fingers", (2, 0): "Skill Insight", (0, 1): "MP Harvest"})  # Sub-Modul auf den Sub-Platz
        self.assertTrue(self.hilfe.gesperrt)
        self.assertFalse(self.hilfe.verdeckt)

    def test_schilder_blinken_nicht(self):
        for seite, module in ((OHNE_TOOLTIP, MODULE), (SOCKEL, BUILD)):
            self.hilfe.zu()
            self.hilfe.sehen(seite, OCR, module)
            vorher = self.hilfe.sichtbar
            self.assertTrue(vorher)
            for _ in range(3):
                self.hilfe.sehen(mit_schildern(seite, self.hilfe), OCR, module)
                self.assertEqual(self.hilfe.sichtbar, vorher)
        eingesetzt = mit_karte(next(p for p, m in vorher.items() if m == "Nimble Fingers"), SOCKEL)  # und unter dem Schild merkt sie es trotzdem
        self.hilfe.sehen(mit_schildern(eingesetzt, self.hilfe), OCR, BUILD)
        self.assertNotIn("Nimble Fingers", self.hilfe.sichtbar.values())

    def test_module_kommen_auf_passende_sockel(self):
        self.hilfe.sehen(SOCKEL, OCR, BUILD)
        self.assertEqual(self.hilfe.drin, {(0, 0): "Glacial Cloud", (0, 1): "MP Harvest"})
        self.assertEqual(self.hilfe.sockel, {(1, 0): {""}, (2, 0): {"Coelin"}, (3, 0): {"Rutil"}, (4, 0): {"", "Rutil"}, (5, 0): {"Almandin"},
                                             (1, 1): {"", "Malachit"}, (2, 1): {"", "Xanthin"}, (3, 1): {"Almandin"}, (4, 1): {""}, (5, 1): {""}})
        self.assertEqual(sorted(self.hilfe.ziele.values()), sorted(BUILD[2:]))  # jedes hat einen Platz
        für = {m: self.hilfe.arten[m][1] for m in BUILD[2:]}
        for platz, sockel in self.hilfe.sockel.items():  # gibt es ein passendes Modul, liegt auch eins dort, außer es liegt woanders schon passend
            for art in sockel - {""}:
                if art in für.values() and für[self.hilfe.ziele[platz]] != art:
                    self.assertTrue(all(art in self.hilfe.sockel[p] for p, m in self.hilfe.ziele.items() if für[m] == art))

    def test_eingesetzt_verschwindet_und_der_rest_springt_nicht(self):
        self.hilfe.sehen(OHNE_TOOLTIP, OCR, MODULE)
        self.hilfe.sehen(mit_karte((1, 0)), OCR, MODULE)
        self.assertEqual(self.hilfe.sichtbar, {(2, 0): "Skill Insight", (0, 1): "MP Harvest"})
        self.hilfe.sehen(OHNE_TOOLTIP, OCR, MODULE)  # wieder herausgenommen
        self.assertIn("Nimble Fingers", self.hilfe.sichtbar.values())

    def test_auf_einem_anderen_platz_eingesetzt(self):
        self.hilfe.sehen(OHNE_TOOLTIP, OCR, MODULE)
        self.hilfe.sehen(mit_karte((2, 0)), OCR, MODULE)  # dort stand Skill Insight
        self.assertEqual(sorted(self.hilfe.sichtbar.values()), ["MP Harvest", "Skill Insight"])

    def test_tooltip_verdeckt_plätze(self):
        self.hilfe.sehen(mit_karte((4, 0)), OCR, MODULE)
        self.assertTrue(self.hilfe.sehen(SEITE, OCR, MODULE))
        self.assertTrue(self.hilfe.verdeckt)
        self.assertNotIn("Nimble Fingers", self.hilfe.fehlt)  # liegt unter dem Tooltip
        self.assertFalse(self.hilfe.sichtbar.keys() & {(4, 0), (5, 0), (4, 1), (5, 1)})

    def test_andere_seiten(self):
        waffe = SEITE.copy()
        waffe.paste("#101010", (90, 95, 345, 130))  # dort steht bei Waffen kein Descendant
        for bild in (waffe, Image.new("RGB", (1920, 1080), "white"), Image.new("RGB", (1920, 1080), "black")):
            self.assertFalse(self.hilfe.sehen(bild, OCR, MODULE))

    def test_andere_auflösungen(self):
        breit = Image.new("RGB", (3440, 1440))
        breit.paste(OHNE_TOOLTIP.resize((2560, 1440)), (440, 0))
        for bild in (OHNE_TOOLTIP.resize((2560, 1440)), OHNE_TOOLTIP.resize((1600, 900)), breit):
            with self.subTest(bild.size):
                self.assertTrue(self.hilfe.sehen(einsetzen.einpassen(bild), OCR, MODULE))
                self.assertEqual(len(self.hilfe.sichtbar), 3)

    def test_bild_deckt_nur_die_leeren_plätze(self):
        bild, x, y = einsetzen.bild_malen({(1, 0): "Hunter's Resolution"}, "", 1)
        belegt = np.argwhere((np.asarray(bild) != (255, 0, 254)).any(2))
        (oben, links), (unten, rechts) = belegt.min(0) + (y, x), belegt.max(0) + (y, x)
        self.assertTrue(666 <= links and rechts <= 796 and 100 <= oben and unten < 205)  # das Zeichen des Sockels bleibt frei


    def test_waffe(self):
        module = ["Rifling Reinforcement", "Fire Rate UP", "Vibration Absorption"]
        for versatz in ((0, 0), (40, 5), (-30, -4)):  # falls die Plätze im Spiel etwas anders liegen
            self.hilfe.zu()
            seite = waffenseite("Explorer's Path", versatz, {(0, 0): "Fire Rate UP"})
            self.assertTrue(self.hilfe.sehen(seite, OCR, MODULE, {"Explorer's Path": module}))
            self.assertEqual((self.hilfe.held, self.hilfe.waffe, self.hilfe.drin), (None, "Explorer's Path", {(0, 0): "Fire Rate UP"}))
            self.assertEqual(self.hilfe.sichtbar, {(1, 0): "Rifling Reinforcement", (2, 0): "Vibration Absorption"})
            self.assertEqual(self.hilfe.versatz or (0, 0), versatz)
        self.assertTrue(self.hilfe.sehen(OHNE_TOOLTIP, OCR, MODULE))  # gleich weiter zum Descendant: nichts von der Waffe bleibt
        self.assertEqual((self.hilfe.held, self.hilfe.waffe, self.hilfe.drin), ("Viessa", None, {(0, 0): "Glacial Cloud"}))

    def test_namen_der_waffen(self):
        for text, name in (("100 Thunder Cage Submachine Gun", "Thunder Cage"), ("IOO Explorers Path Hand Cannon", "Explorer's Path"),
                           ("Exptorer's Path Hand Cannon", "Explorer's Path"), ("40 Viessa In Use", None), ("", None)):
            self.assertEqual(self.hilfe.waffe_erkennen(text), name, text)

    def test_waffen_builds_passen_zur_klasse(self):
        """Jedes Modul der Waffen-Builds ist bei der Klasse seiner Waffe bekannt, sonst fände die App es im Spiel nie."""
        for build in einfach.json.loads((einfach.ORDNER / "builds.json").read_text(encoding="utf-8"))["waffen_builds"]:
            klasse = einsetzen.waffenklasse(self.hilfe.waffen[build["waffe"].casefold()])
            self.assertEqual(set(build["module"]) - self.hilfe.klassen[klasse].keys(), set(), build["waffe"])

    def test_ancestors_empfehlungen(self):
        daten = einfach.json.loads((einfach.ORDNER / "builds.json").read_text(encoding="utf-8"))["ancestors"]["figuren"]
        for figur, tipps in daten.items():
            self.assertIn(figur, self.hilfe.helden.values())
            for tipp in tipps:
                self.assertTrue(tipp["gut"])
                self.assertTrue(tipp["modul"] is None or tipp["modul"] in self.hilfe.klassen["Nachfahre"], tipp)
                self.assertFalse(set(tipp["gut"]) & {*tipp["mittel"], *tipp["egal"]} or set(tipp["mittel"]) & set(tipp["egal"]), tipp)
                for wert in tipp["gut"] + tipp["mittel"] + tipp["egal"]:
                    self.assertIn("anc_" + wert, einfach.TEXTE)


class Ablauf(test_pannen.MitDateien):
    def setUp(self):
        super().setUp()
        self.app_ = app = self.app()
        app.ocr, self.gezeigt = OCR, []
        app.overlay = mock.Mock(ende=0)
        app.overlay.rahmen.winfo_viewable.return_value = True
        app.wahl["loadouts"] = {h: {"module": MODULE[:2], "waffen": [None] * 3} for h in ("Ultimate-Viessa", "Bunny")}
        self.bild = OHNE_TOOLTIP
        for ersatz in (mock.patch.object(einfach, "spielfenster", return_value=(100, 50, 2020, 1130)),
                       mock.patch.object(einfach.ImageGrab, "grab", side_effect=lambda *_, **__: self.bild),
                       mock.patch.object(einsetzen, "bild_malen", side_effect=lambda ziele, satz, *_: self.gezeigt.append((ziele, satz)) or (None, 0, 0))):
            ersatz.start()
            self.addCleanup(ersatz.stop)

    def blick(self):
        return self.app_.einsetzen_zeigen()

    def test_bis_alle_drin_sind(self):
        self.app_.befehl("einsetzen", ["Ultimate-Viessa"])  # im Spiel steht Viessa, die Module sind dieselben
        self.assertTrue(self.blick())
        self.assertEqual(self.gezeigt[-1], ({(1, 0): "Nimble Fingers"}, "Fehlende Module: 1"))
        self.blick()
        self.assertEqual(len(self.gezeigt), 1)  # ohne Änderung nichts neu zeichnen, sonst flackert es
        self.bild = mit_karte((1, 0))
        self.blick()
        self.assertEqual(self.gezeigt[-1], ({}, "Alle Module sind drin"))
        self.assertIsNone(self.app_.einsetzen)

    def test_anderer_descendant(self):
        self.app_.befehl("einsetzen", ["Bunny"])
        self.assertTrue(self.blick())
        self.assertEqual(self.gezeigt[-1], ({}, "Dieser Build ist für Bunny"))

    def test_waffen_build(self):
        ziel = {"waffe": "Explorer's Path", "module": ["Rifling Reinforcement", "Fire Rate UP"]}
        self.app_.befehl("einsetzen", [ziel])
        self.assertEqual(self.app_.einsetzen, ziel)
        self.blick()  # noch ist Viessa offen
        self.assertEqual(self.gezeigt[-1], ({}, "Dieser Build ist für Explorer's Path"))
        self.bild = waffenseite("Explorer's Path", voll={(0, 0): "Fire Rate UP"})
        self.blick()
        self.assertEqual(self.gezeigt[-1], ({(1, 0): "Rifling Reinforcement"}, "Fehlende Module: 1"))
        self.app_.befehl("einsetzen", [None])  # mitten drin ausschalten
        self.assertIsNone(self.app_.einsetzen)
        self.app_.overlay.weg.assert_called()

    def test_loadout_mit_waffe(self):
        """Erst wenn der Descendant und seine Waffen fertig sind, hört sie auf."""
        self.app_.wahl["loadouts"]["Ultimate-Viessa"] = {"module": ["Glacial Cloud"], "waffen": [{"name": "Explorer's Path", "module": ["Fire Rate UP"]}, None, None]}
        self.app_.befehl("einsetzen", ["Ultimate-Viessa"])
        self.blick()
        self.assertEqual(self.gezeigt[-1], ({}, "Alle Module sind drin"))
        self.assertEqual(self.app_.einsetzen, "Ultimate-Viessa")
        self.bild = waffenseite("Explorer's Path")
        self.blick()
        self.assertEqual(self.gezeigt[-1], ({(0, 0): "Fire Rate UP"}, "Fehlende Module: 1"))
        self.bild = waffenseite("Explorer's Path", voll={(0, 0): "Fire Rate UP"})
        self.blick()
        self.assertIsNone(self.app_.einsetzen)

    def test_kein_freier_platz(self):
        for platz in einsetzen.PLÄTZE:
            if platz != (0, 0):
                self.bild = mit_karte(platz, self.bild)
        self.app_.wahl["loadouts"]["Viessa"] = {"module": ["Skill Insight"], "waffen": [None] * 3}
        self.app_.befehl("einsetzen", ["Viessa"])
        self.blick()
        self.assertEqual(self.gezeigt[-1], ({}, "Kein freier Platz für: Skill Insight"))

    def test_seite_zu_und_abschalten(self):
        self.app_.befehl("einsetzen", ["Viessa"])
        self.assertIsNone(self.app_.einsetzen)  # ohne Loadout gibt es nichts zu zeigen
        self.app_.befehl("einsetzen", ["Ultimate-Viessa"])
        self.blick()
        self.bild = Image.new("RGB", (1920, 1080), "#30343a")
        self.assertFalse(self.blick())
        self.app_.overlay.weg.assert_called_once()
        self.app_.befehl("einsetzen", [None])
        self.assertIsNone(self.app_.einsetzen)


if __name__ == "__main__":
    unittest.main()
