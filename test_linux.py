"""Nur unter Linux, mit einem Bildschirm (etwa Xvfb): Das Overlay lässt Klicks durch, und das Bild kommt aus dem Fenster des Spiels."""
import queue
import sys
import time
import unittest
from unittest import mock

import numpy as np

if sys.platform != "win32":
    from Xlib import X, XK, Xatom, display
    from Xlib.ext import xtest

    import effekte
    import linux
    import overlay


@unittest.skipIf(sys.platform == "win32", "nur für Linux")
class Linux(unittest.TestCase):
    def setUp(self):
        self.x = display.Display()
        self.addCleanup(self.x.close)
        self.wurzel = self.x.screen().root
        self.spiel = self.wurzel.create_window(0, 0, 1000, 700, 0, self.x.screen().root_depth, background_pixel=0x205080,
                                               event_mask=X.ButtonPressMask, override_redirect=True)
        self.spiel.set_wm_class("steam_app_2074920", "steam_app_2074920")
        self.spiel.set_wm_name("The First Descendant  ")
        self.spiel.map()
        self.nach_vorn(self.spiel.id)
        time.sleep(0.2)

    def nach_vorn(self, nummer):
        self.wurzel.change_property(self.x.intern_atom("_NET_ACTIVE_WINDOW"), Xatom.WINDOW, 32, [nummer])
        self.x.sync()

    def klick_kommt_an(self, x, y):
        xtest.fake_input(self.x, X.MotionNotify, x=x, y=y)
        xtest.fake_input(self.x, X.ButtonPress, 1)
        xtest.fake_input(self.x, X.ButtonRelease, 1)
        self.x.sync()
        time.sleep(0.15)
        return any([self.x.next_event().type == X.ButtonPress for _ in range(self.x.pending_events())])

    def test_nur_das_spiel_und_nur_vorn(self):
        self.assertEqual(linux.spielfenster(), (0, 0, 1000, 700))
        self.assertEqual(linux.punkte_holen(10, 20, 5, 4).tolist(), [[[0x20, 0x50, 0x80]] * 5] * 4)
        self.spiel.set_wm_class("firefox", "firefox")  # ein Browser mit einer Seite über das Spiel
        self.x.sync()
        self.assertIsNone(linux.spielfenster())
        self.spiel.set_wm_class("steam_app_2074920", "steam_app_2074920")
        self.nach_vorn(0)
        self.assertIsNone(linux.spielfenster())
        with self.assertRaises(OSError):
            linux.punkte_holen(0, 0, 5, 5)

    def test_klicks_gehen_durch(self):
        o = overlay.Overlay()
        o.umrahmen([((100, 200, 400, 600), "✔ Nimm diese\nGrund", "#3ee08f")], 1)
        o.tk.update()
        time.sleep(0.2)
        self.assertTrue(self.klick_kommt_an(250, 205), "Schild")
        self.assertTrue(self.klick_kommt_an(102, 400), "Rahmen")
        self.assertTrue(self.klick_kommt_an(250, 400), "Mitte")
        o.zeigen("Hallo")
        o.tk.update()
        time.sleep(0.2)
        self.assertTrue(self.klick_kommt_an(40, 40), "Text")
        kachel = effekte.Kachelfenster()
        kachel.zeigen(600, 300, np.ones((32, 32), np.float32), 0.5, 7.0, 120, False, False)
        self.assertTrue(self.klick_kommt_an(600, 300), "Kachel")
        kachel.verstecken()
        kachel.weg()
        o.tk.destroy()

    def test_über_dem_spiel(self):
        """Das Spiel kommt nach vorn, nachdem die Fenster der App schon da sind."""
        o = overlay.Overlay()
        self.spiel.configure(stack_mode=X.Above)
        self.x.sync()

        def farbe(x, y):
            o.tk.update()
            time.sleep(0.2)
            o.tk.update()
            return tuple(self.wurzel.get_image(x, y, 1, 1, X.ZPixmap, 0xffffffff).data[2::-1])
        self.assertEqual(farbe(102, 400), (0x20, 0x50, 0x80))
        o.umrahmen([((100, 200, 400, 600), "✔ Nimm diese\nGrund", "#3ee08f")], 1)
        self.assertEqual(farbe(102, 400), (0x3e, 0xe0, 0x8f), "Rahmen")
        self.assertEqual(farbe(250, 400), (0x20, 0x50, 0x80), "Mitte bleibt frei")
        o.zeigen("Hallo")
        self.assertEqual(farbe(24, 24), (0x0b, 0x10, 0x13), "Text")
        o.fragen("Wie war der Lauf?", [("👍", "Gut", "F9", "#3ee08f"), ("👎", "Schlecht", "F10", "#ff5c5c")], 20)
        self.assertNotEqual(farbe(850, 40), (0x20, 0x50, 0x80), "Frage")
        o.tk.destroy()

    def test_tasten_nur_wenn_erlaubt(self):
        gedrückt, melden, erlaubt = queue.SimpleQueue(), queue.SimpleQueue(), mock.Mock(return_value=True)
        linux.hotkeys_starten(gedrückt, melden, erlaubt)

        def drücken():
            time.sleep(0.6)
            taste = self.x.keysym_to_keycode(XK.XK_F8)
            xtest.fake_input(self.x, X.KeyPress, taste)
            xtest.fake_input(self.x, X.KeyRelease, taste)
            self.x.sync()
            time.sleep(0.4)
            return [gedrückt.get() for _ in range(gedrückt.qsize())]
        self.assertEqual(drücken(), [1])
        erlaubt.return_value = False
        self.assertEqual(drücken(), [])


if __name__ == "__main__":
    unittest.main()
