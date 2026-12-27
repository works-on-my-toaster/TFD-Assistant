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


class Frage(unittest.TestCase):
    ANTWORTEN = [("👍", "Ja", "F9", "#3ee08f"), ("👎", "Nein", "F10", "#ff5c5c")]

    def test_gedrückte_antwort_leuchtet(self):
        offen, ja, nein = (overlay.frage_bild("War der Lauf gut?", self.ANTWORTEN, 1, g) for g in (None, 0, 1))
        links, rechts = (28, 108), (162, 108)
        self.assertEqual([b.getpixel(links) == (62, 224, 143) for b in (offen, ja, nein)], [False, True, False])
        self.assertEqual([b.getpixel(rechts) == (255, 92, 92) for b in (offen, ja, nein)], [False, False, True])

    def test_gleitet_nur_über_dem_spiel(self):
        """Mit einem erfundenen Fenster: Es ragt nie über den rechten Rand des Spiels, etwa auf einen zweiten Bildschirm."""
        o = overlay.Overlay.__new__(overlay.Overlay)
        o.tk, o.frage, o.ende, o.frage_ende = mock.MagicMock(), mock.MagicMock(), 0, 0
        o.tk.winfo_fpixels.return_value, o.schilder = 96, mock.MagicMock()
        with mock.patch.object(overlay, "spielfenster", return_value=(100, 50, 2020, 1130)), mock.patch.object(overlay, "ImageTk"):
            o.fragen("War der Lauf gut?", self.ANTWORTEN, 20)
            self.assertEqual(o.frage.geometry.call_args.args, ("300x138+1720+70",))
            for (ort,), _ in o.frage.geometry.call_args_list:
                breite, x = int(ort.split("x")[0]), int(ort.split("+")[1])
                self.assertEqual(breite + x, 2020)
            o.beantwortet(0)
            o.frage_ende = 1  # längst vorbei
            o.pflegen()
        self.assertTrue(o.frage.geometry.call_args.args[0].startswith("1x"))
        o.frage.withdraw.assert_called_once()
        self.assertEqual(o.frage_ende, 0)


if __name__ == "__main__":
    unittest.main()
