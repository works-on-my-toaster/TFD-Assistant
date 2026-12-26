"""Start: python -m unittest"""
import unittest
from unittest import mock

from PIL import ImageColor

import overlay


class Fenster(unittest.TestCase):
    def test_kein_fenster_vorn(self):
        with mock.patch.object(overlay.win32gui, "GetForegroundWindow", return_value=0):
            self.assertIsNone(overlay.spielfenster())


class OverlayBild(unittest.TestCase):
    def test_langer_text_bricht_um(self):
        kurz, lang = (overlay.overlay_bild("Expand Weapon Charge " * n, 1) for n in (1, 5))
        self.assertGreater(lang.height, kurz.height)
        self.assertLess(lang.width, 400)

    def test_rahmen_ist_innen_durchsichtig(self):
        marken = [((100, 277, 426, 802), "✔ Nimm diese\nGut: Skill Power", "#3ee08f"), ((440, 277, 766, 802), "✖ Schwächt deinen Lauf", "#ff5c5c")]
        bild, links, oben = overlay.rahmen_bild(marken, 1)
        self.assertEqual((links, oben, bild.size), (98, 211, (670, 593)))
        self.assertEqual(bild.getpixel((344, 300)), (255, 92, 92))
        leer = ImageColor.getrgb(overlay.LEER)
        self.assertEqual(bild.getpixel((165, 300)), leer)
        self.assertEqual(bild.getpixel((4, 300)), (62, 224, 143))

    def test_langer_grund_bleibt_über_der_karte(self):
        kurz, lang = (overlay.rahmen_bild([((100, 277, 426, 802), "✖ Finger weg\n" + "Skill Power " * n, "#ff5c5c")], 1)[0]
                      for n in (1, 20))
        self.assertEqual(kurz.size, lang.size)
        leer = ImageColor.getrgb(overlay.LEER)
        self.assertEqual({lang.getpixel((x, 20)) for x in (0, 1, lang.width - 2, lang.width - 1)}, {leer})


if __name__ == "__main__":
    unittest.main()
