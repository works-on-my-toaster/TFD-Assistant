"""Start: python -m unittest   (braucht Internet für die Nexon-Daten, keinen Claude-Zugang)"""
import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageColor

import assistent
import wissen

SCHWARZ, GRAU, WEISS = (Image.new("RGB", (192, 108), f) for f in ("black", "gray", "white"))


class Bildwechsel(unittest.TestCase):
    def test_wann_gefragt_wird(self):
        frage = assistent.soll_fragen
        self.assertTrue(frage(GRAU, GRAU, SCHWARZ, 6))       # neues Menü steht still
        self.assertFalse(frage(GRAU, GRAU, SCHWARZ, 2))      # zu früh
        self.assertFalse(frage(GRAU, GRAU, GRAU, 999))       # schon ausgewertet
        self.assertFalse(frage(WEISS, GRAU, SCHWARZ, 10))    # Bewegung, noch zu früh
        self.assertTrue(frage(WEISS, GRAU, SCHWARZ, 31))     # Bewegung, lange genug her


class Fenster(unittest.TestCase):
    def test_kein_fenster_vorn(self):
        with mock.patch.object(assistent.win32gui, "GetForegroundWindow", return_value=0):
            self.assertIsNone(assistent.spielfenster())


class OverlayBild(unittest.TestCase):
    def test_langer_text_bricht_um(self):
        kurz, lang = (assistent.overlay_bild("Expand Weapon Charge " * n, 1) for n in (1, 5))
        self.assertGreater(lang.height, kurz.height)
        self.assertLess(lang.width, 400)

    def test_rahmen_ist_innen_durchsichtig(self):
        marken = [((100, 277, 426, 802), "✔ Nimm diese\nGut: Skill Power", "#3ee08f"), ((440, 277, 766, 802), "✖ Schwächt deinen Lauf", "#ff5c5c")]
        bild, links, oben = assistent.rahmen_bild(marken, 1)
        self.assertEqual((links, oben, bild.size), (98, 211, (670, 593)))
        self.assertEqual(bild.getpixel((344, 300)), (255, 92, 92))
        leer = ImageColor.getrgb(assistent.LEER)
        self.assertEqual(bild.getpixel((165, 300)), leer)
        self.assertEqual(bild.getpixel((4, 300)), (62, 224, 143))

    def test_langer_grund_bleibt_über_der_karte(self):
        kurz, lang = (assistent.rahmen_bild([((100, 277, 426, 802), "✖ Finger weg\n" + "Skill Power " * n, "#ff5c5c")], 1)[0]
                      for n in (1, 20))
        self.assertEqual(kurz.size, lang.size)
        leer = ImageColor.getrgb(assistent.LEER)
        self.assertEqual({lang.getpixel((x, 20)) for x in (0, 1, lang.width - 2, lang.width - 1)}, {leer})


class Wissen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        ordner = Path(cls.tmp.name)
        for name, wert in (("ORDNER", ordner), ("LEITFADEN", ordner / "leitfaden.md")):
            p = mock.patch.object(wissen, name, wert)
            p.start()
            cls.addClassCleanup(p.stop)
        cls.erstes_mal = wissen.spieldaten_laden()

    def test_nur_beim_ersten_mal_neu(self):
        self.assertTrue(self.erstes_mal)
        self.assertFalse(wissen.spieldaten_laden())

    def test_jeder_descendant_hat_wissen(self):
        self.assertIn("Module", wissen.allgemein())
        for name in wissen.descendant_namen():
            self.assertIn("Fertigkeiten", wissen.zu_descendant(name))

    def test_anfrage(self):
        inhalt = json.dumps({"descendant": "Bunny", "tipp": "Nimm A.", "notiz": ""})
        client = mock.Mock()
        client.beta.messages.create.return_value = types.SimpleNamespace(
            stop_reason="end_turn", content=[types.SimpleNamespace(type="text", text=inhalt)])
        namen = wissen.descendant_namen()
        self.assertEqual(assistent.fragen(client, GRAU, "Bunny", [], namen, True)["tipp"], "Nimm A.")
        self.assertEqual(len(client.beta.messages.create.call_args.kwargs["system"]), 2)
        client.beta.messages.create.return_value.stop_reason = "refusal"
        self.assertIsNone(assistent.fragen(client, GRAU, "unbekannt", [], namen, False))


if __name__ == "__main__":
    unittest.main()
