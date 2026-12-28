"""Start: python -m unittest"""
import html
import json
import re
import unittest
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

import effekte
from test_fragen import BROWSER, MitDateien, browser, seite


def symbol(form, rest, orange=False):
    """Ein erfundenes Symbol, gebaut wie im Spiel: weißer Rahmen, weiße Zeichnung, darüber die Uhr."""
    dunkel, hell = ((120, 78, 18), (235, 165, 130)) if orange else ((45, 115, 30), (145, 185, 140))
    feld = np.where((effekte.WINKEL < (1 - rest) * 360)[..., None], hell, dunkel).astype(np.uint8)
    bild = Image.fromarray(feld)
    stift = ImageDraw.Draw(bild)
    {"kreuz": lambda: (stift.line((8, 8, 20, 20), "white", 3), stift.line((20, 8, 8, 20), "white", 3)),
     "ring": lambda: stift.ellipse((6, 6, 22, 22), outline="white", width=3),
     "balken": lambda: (stift.rectangle((6, 6, 9, 24), "white"), stift.rectangle((14, 5, 24, 8), "white"))}[form]()
    stift.rectangle((0, 0, 31, 31), outline=(235, 245, 235), width=1)
    return np.array(bild)


def fleck(*symbole, versatz=240):  # 0: so weit links stehen sie beim Zielen
    bild = np.full((effekte.BEREICH[3] - effekte.BEREICH[1], effekte.BEREICH[2] - effekte.BEREICH[0], 3), 40, np.uint8)
    for i, s in enumerate(symbole):  # die Reihe füllt sich von rechts
        x = versatz + (effekte.SPALTEN - 1 - i) * effekte.SCHRITT_X
        bild[:effekte.SEITE, x:x + effekte.SEITE] = s
    return bild


def ablauf(sammlung, form, dauer, beginn=0.0, bis=1.0, orange_ab=0):
    """Lässt einen Effekt ablaufen, zehn Bilder in der Sekunde. Zurück kommt, wie spät es dann ist."""
    for i in range(int(dauer * bis * 10)):
        rest = 1 - i / dauer / 10
        sammlung.ansehen(fleck(symbol(form, rest, rest < orange_ab)), beginn + i / 10)
    return beginn + int(dauer * bis * 10) / 10


class Erkennen(unittest.TestCase):
    def test_uhr_ablesen(self):
        for form in ("kreuz", "ring", "balken"):
            for rest in (1, 0.8, 0.5, 0.25, 0.1):
                gelesen = effekte.lesen(symbol(form, rest))
                self.assertAlmostEqual(gelesen[0], rest, delta=0.04, msg=(form, rest))
                self.assertFalse(gelesen[1])
        self.assertTrue(effekte.lesen(symbol("ring", 0.1, orange=True))[1])

    def test_kein_symbol(self):
        zufall = np.random.default_rng(1)
        for feld in (np.zeros((32, 32, 3), np.uint8), np.full((32, 32, 3), 255, np.uint8), np.full((32, 32, 3), (60, 230, 60), np.uint8),
                     zufall.integers(0, 255, (32, 32, 3), np.uint8)):
            self.assertIsNone(effekte.lesen(feld))

    def test_lernt_dauer_und_zählt_herunter(self):
        s, zeit = effekte.Sammlung(), 0
        for _ in range(4):
            zeit = ablauf(s, "ring", 8, zeit) + 1
        effekt, = s.effekte
        self.assertAlmostEqual(effekt.dauer, 8, delta=0.4)
        zeit = ablauf(s, "ring", 8, zeit, bis=0.5)
        self.assertAlmostEqual(effekt.sekunden(zeit), 4, delta=0.4)
        for i in range(5):  # aufgefrischt
            s.ansehen(fleck(symbol("ring", 0.98)), zeit + i / 10)
        self.assertGreater(effekt.sekunden(zeit + 0.4), 7)

    def test_dauereffekt_hat_keinen_timer(self):
        s = effekte.Sammlung()
        for i in range(60):
            s.ansehen(fleck(symbol("kreuz", 1)), i / 10)
        s.effekte[0].dauer = 10  # dasselbe Symbol gibt es auch mit Uhr
        self.assertIsNone(s.effekte[0].sekunden(6))

    def test_kurz_leuchtendes_wird_nicht_gelernt_und_nichts_doppelt(self):
        s = effekte.Sammlung()
        for i in range(effekte.Sammlung.LANGE_GENUG - 1):
            s.ansehen(fleck(symbol("ring", 0.9)), i / 10)
        self.assertEqual(s.effekte, [])
        for i in range(40):
            s.ansehen(fleck(symbol("kreuz", 1 - i / 100), symbol("ring", 1), symbol("balken", 0.9)), 10 + i / 10)
        self.assertEqual([e.nummer for e in s.effekte], [1, 2, 3])
        wieder = effekte.Sammlung()
        wieder.effekte = [effekte.Effekt.aus(json.loads(json.dumps(e.eintrag()))) for e in s.effekte]
        for form, nummer in (("kreuz", s.effekte[0].nummer), ("ring", s.effekte[1].nummer), ("balken", s.effekte[2].nummer)):
            self.assertEqual(wieder.erkennen(symbol(form, 0.3))[0].nummer, nummer)

    def test_viele_effekte_auf_einmal(self):
        """Feine weiße Linien sahen aus wie die helle Fläche der Uhr, und mit vielen Symbolen verschwand fast jeder zweite Effekt."""
        def fein(nummer, rest, orange=False):
            bild = Image.fromarray(symbol("ring", rest, orange))
            stift = ImageDraw.Draw(bild)
            stift.rectangle((2, 2, 29, 29), fill=None)
            for i in range(nummer % 5 + 2):
                stift.line((4 + i * 4, 4, 4 + nummer * 2, 27), "#a5c8a0", 1)
            return np.array(bild)
        s = effekte.Sammlung()
        s.effekte = [effekte.Effekt(n + 1, effekte.lesen(fein(n, 1))[2]) for n in range(12)]
        for rest in (1, 0.85, 0.6, 0.4, 0.2):
            bild = np.full((effekte.BEREICH[3] - effekte.BEREICH[1], effekte.BEREICH[2] - effekte.BEREICH[0], 3), 40, np.uint8)
            for n in range(12):
                y, x = n // 5 * effekte.SCHRITT_Y, 240 + (4 - n % 5) * effekte.SCHRITT_X
                bild[y:y + effekte.SEITE, x:x + effekte.SEITE] = fein(n, rest)
            s.ansehen(bild, 100 * rest)
            self.assertEqual([e.nummer for e in s.effekte if e.gesehen == 100 * rest], list(range(1, 13)), rest)
            for n in range(12):
                self.assertAlmostEqual(s.erkennen(fein(n, rest))[1], rest, delta=0.05)

    def test_blass_eingeblendet_ist_kein_neuer_effekt(self):
        s = effekte.Sammlung()
        for i in range(60):
            blass = symbol("kreuz", 1) * (0.75 if i > 20 else 1) + (20 if i > 20 else 0)
            s.ansehen(fleck(blass.astype(np.uint8)), i / 10)
        self.assertEqual(len(s.effekte), 1)

    def test_name_nur_beim_richtigen_symbol(self):
        s = effekte.Sammlung()
        for i in range(20):
            s.ansehen(fleck(symbol("kreuz", 1)), i / 10)
        zeile = {"text": "Power Resonance", "links": 60, "rechts": 160, "oben": 40, "unten": 56}
        for form, erwartet in (("kreuz", {1: "Power Resonance"}), ("balken", {})):
            bild = Image.new("RGB", (280, 122), "#202020")
            bild.paste(Image.fromarray(symbol(form, 1)).resize((20, 20), Image.BICUBIC), (36, 38))
            self.assertEqual(s.benennen(bild, [zeile], 2), erwartet)
        self.assertEqual(s.benennen(bild, [zeile | {"text": "9,946,644"}], 2), {})
        self.assertEqual(s.namen_ort(), effekte.NAMEN)
        s.ansehen(fleck(symbol("kreuz", 1), versatz=0), 3)  # beim Zielen rutschen auch die Namen
        self.assertEqual(s.namen_ort(), (140, 470, 420, 592))


class ImSpiel(unittest.TestCase):
    def setUp(self):
        self.bild, self.fenster, self.gemeldet = fleck(), (0, 0, 1920, 1080), []
        for ziel, name, wert in ((effekte, "spielfenster", lambda: self.fenster), (effekte, "Kachelfenster", lambda: mock.Mock()),
                                 (effekte.Anzeige, "fotografieren", lambda *_: self.bild)):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)
        self.anzeige = effekte.Anzeige(lambda *was: self.gemeldet.append(was))

    def lernen(self):
        for i in range(12):
            self.bild = fleck(symbol("ring", 0.9))
            self.anzeige.takt(i / 10)
        (name, (eintrag,)), = self.gemeldet
        self.assertEqual((name, eintrag["platz"]), ("effekt_neu", None))
        return eintrag | {"platz": {"x": 50, "y": 40, "größe": 80, "warnen": 3}, "dauer": 10}

    def test_kachel_steht_wo_man_sie_hinzieht(self):
        self.anzeige.einstellen([self.lernen()])
        self.anzeige.sammlung.effekte = []  # wie nach einem Neustart
        self.anzeige.takt(20)
        x, y, _, rest, sekunden, größe, eilig, _ = self.anzeige.fenster[1].zeigen.call_args.args
        self.assertEqual((x, y, größe, eilig), (960, 432, 80, False))
        self.assertAlmostEqual(sekunden, 9, delta=0.4)
        self.fenster = (0, 0, 2560, 1440)
        self.anzeige.takt(20.1)
        self.assertEqual(self.anzeige.fenster[1].zeigen.call_args.args[:2], (1280, 576))

    def test_verschwindet_mit_dem_spiel(self):
        self.anzeige.einstellen([self.lernen()])
        self.anzeige.takt(2)
        for tun in (lambda: setattr(self, "bild", fleck()), lambda: setattr(self, "fenster", None), lambda: setattr(self.anzeige, "aktiv", False)):
            self.bild, self.fenster, self.anzeige.aktiv = fleck(symbol("ring", 0.9)), (0, 0, 1920, 1080), True
            self.anzeige.takt(3)
            kachel = self.anzeige.fenster[1]
            kachel.reset_mock()
            tun()
            self.anzeige.takt(4)
            self.assertTrue(kachel.verstecken.called and not kachel.zeigen.called)

    def test_kurz_verdeckt_zählt_weiter(self):
        self.anzeige.einstellen([self.lernen()])
        self.anzeige.takt(3)
        self.bild = fleck()
        self.anzeige.takt(3.8)
        self.assertAlmostEqual(self.anzeige.fenster[1].zeigen.call_args.args[4], 8.2, delta=0.4)

    def test_beim_zielen_rutschen_die_symbole_nach_links(self):
        """Aufnahme vom 27.12.2026: Sie gleiten eine Drittelsekunde lang 240 Pixel weit und danach wieder zurück."""
        self.anzeige.einstellen([self.lernen()])
        for i, versatz in enumerate([240] * 5 + [170, 80, 25] + [0] * 40 + [25, 80, 170] + [240] * 5):
            self.bild = fleck(symbol("ring", 0.9 - i / 100), versatz=versatz)
            self.anzeige.takt(3 + i / 10)
            kachel = self.anzeige.fenster[1]
            self.assertFalse(kachel.verstecken.called, i)
            self.assertAlmostEqual(kachel.zeigen.call_args.args[4], 9 - i / 10, delta=0.5, msg=i)
        self.assertEqual(len(self.anzeige.sammlung.effekte), 1)

    def test_warnt_vor_dem_ende(self):
        self.anzeige.einstellen([self.lernen()])
        self.bild = fleck(symbol("ring", 0.2))
        self.anzeige.takt(5)
        self.assertTrue(self.anzeige.fenster[1].zeigen.call_args.args[6])

    def test_kachelbild(self):
        muster = effekte.lesen(symbol("ring", 1))[2]
        mit, ohne = effekte.kachel(muster, 0.5, 4.2, 80, False), effekte.kachel(muster, None, None, 80, False)
        self.assertEqual((mit.size, ohne.size), ((80, 128), (80, 80)))


class InDerApp(MitDateien):
    def test_befehle(self):
        app = self.app()
        app.wahl["effekte"] = []
        neu = effekte.Effekt(4, effekte.lesen(symbol("ring", 1))[2]).eintrag()
        for befehl, werte in (("effekt_neu", (neu,)), ("effekt_dauer", (4, 9.9)), ("effekt_name", (4, "  Mein Effekt ")),
                              ("effekt_platz", (4, {"x": 500, "y": 20, "größe": "riesig", "warnen": 5}))):
            app.befehl(befehl, werte)
        e, = app.wahl["effekte"]
        self.assertEqual((e["dauer"], e["name"], e["platz"]), (9.9, "Mein Effekt", {"x": 99, "y": 20, "größe": 72, "warnen": 5}))
        app.wahl["effekte"].append({"nummer": 5, "name": "", "dauer": None, "platz": None, "muster": "kaputt"})
        app.wahl_speichern()
        app.laden()
        self.assertEqual(app.wahl["effekte"], [e])  # der kaputte fällt weg
        app.befehl("effekt_platz", (4, None))
        self.assertIsNone(app.wahl["effekte"][0]["platz"])
        app.befehl("effekt_weg", (4,))
        self.assertTrue(app.wahl["effekte"][0]["weg"])  # bleibt bekannt, sonst käme er beim nächsten Auftauchen wieder
        app.befehl("effekte_zurück", ())
        self.assertNotIn("weg", app.wahl["effekte"][0])

    @unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
    def test_editor(self):
        app = self.app()
        app.wahl["effekte"] = [effekte.Effekt(n, effekte.lesen(symbol(f, 1))[2], f).eintrag() for n, f in ((1, "ring"), (2, "kreuz"))]
        app.wahl["effekte"][0]["platz"] = {"x": 50, "y": 38, "größe": 72, "warnen": 3}
        dom = browser(seite(app, """const rufe = []; window.pywebview.api.senden = (name, werte) => rufe.push([name, ...werte]); seite("effekte");
            const liste = alle("#effektliste li button"); liste[2].click(); liste[0].click();
            const k = $("#bildschirm button"), feld = $("#bildschirm").getBoundingClientRect(); k.setPointerCapture = () => {};
            k.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowLeft" }));
            const maus = (art, x, y) => k.dispatchEvent(new PointerEvent(art, { clientX: feld.left + feld.width * x, clientY: feld.top + feld.height * y }));
            maus("pointerdown", .49, .38); maus("pointermove", .29, .58); maus("pointerup", .29, .58);
            const r = $("#effektwerkzeug input[type=range]"); r.value = 100; r.dispatchEvent(new Event("change"));
            liste[3].click(); alle("#effekte-zurück")[0].click();
            const pre = neu("pre", "", JSON.stringify(rufe)); pre.id = "aus"; document.body.append(pre);"""), "--dump-dom")
        rufe = json.loads(html.unescape(re.search(r'<pre id="aus">(.*?)</pre>', dom, re.DOTALL)[1]))
        self.assertEqual(rufe[:3], [["effekt_platz", 2, {"x": 45, "y": 38}], ["effekt_platz", 1, None],
                                    ["effekt_platz", 1, {"x": 49, "y": 38, "größe": 72, "warnen": 3}]])
        gezogen = effekte.platz_prüfen(rufe[3][2])
        self.assertEqual((gezogen["x"], gezogen["y"]), (29, 58))
        self.assertEqual(rufe[4][2]["größe"], 100)
        self.assertEqual(rufe[5:], [["effekt_weg", 2], ["effekte_zurück"]])


if __name__ == "__main__":
    unittest.main()
