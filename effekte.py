"""Die Effekt-Symbole links unter der Bildmitte: erkennt sie wieder und misst, wie viel Zeit noch bleibt.

Auf jedem Symbol läuft eine Uhr: Von 12 Uhr aus wird es im Uhrzeigersinn hell, dunkel ist der Rest. Kurz vor Schluss wird Grün zu Orange.
Ausgewählte Effekte zeigt sie groß im Spiel, mit den Sekunden bis zum Ende. Sie liest nur diesen Fleck vom Bildschirm."""
import base64
import ctypes
import io
import logging
import re
import statistics
import sys
import threading
import time
from ctypes import wintypes

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from overlay import SCHRIFT, spielfenster

if sys.platform == "win32":
    import win32con
    import win32gui
else:
    import linux

SEITE, SPALTEN, ZEILEN = 32, 5, 4  # Pixel bei 1080p
LINKS, OBEN, SCHRITT_X, SCHRITT_Y = 400, 594, 36, 38
NAMEN = 380, 470, 660, 592  # darüber tauchen die Namen auf
ZIELEN = 240  # so weit rutscht beim Zielen alles nach links
BEREICH = LINKS - ZIELEN, OBEN, LINKS + SPALTEN * SCHRITT_X, OBEN + ZEILEN * SCHRITT_Y  # im Bild 1920 x 1080

_y, _x = np.mgrid[0:SEITE, 0:SEITE] - (SEITE - 1) / 2
WINKEL = np.degrees(np.arctan2(_x, -_y)) % 360  # 0 = 12 Uhr, im Uhrzeigersinn
INNEN = (abs(_x) < 13) & (abs(_y) < 13) & (_x + _y > -20)  # ohne Rand und die abgeschnittene Ecke
ZAHL = (_x > -3) & (_y > 1)  # dort steht, wie oft der Effekt gestapelt ist
RAND = (abs(_x) > 15) & (_y > -10) | (abs(_y) > 15) & (_x > -10)
STUFEN = np.arange(0, 361, 5)
MITTE = INNEN & ~ZAHL
VOR = (WINKEL[INNEN] < STUFEN[:, None]).astype(np.float32)  # je Stufe: Was die Uhr dann schon überstrichen hat
REIHE = np.flatnonzero(INNEN)[np.argsort(WINKEL[INNEN], kind="stable")]  # die Pixel in der Reihenfolge, in der die Uhr sie überstreicht
BIS = np.searchsorted(WINKEL.ravel()[REIHE], STUFEN)
GEWICHT = np.where(ZAHL, 0.2, 1).ravel()[REIHE].astype(np.float32)  # die Zahl wechselt, aber ganz ohne diese Ecke wäre die Uhr dort blind
GLEICH, NOCH_DA = 0.35, 0.15  # so gut muss eine bekannte Zeichnung passen, und so gut, wenn sie eben noch da war


def symbolfarbe(feld):
    """1 = grün, 2 = orange, also gleich vorbei. 0: In dem Feld von 32 x 32 Pixeln ist kein Symbol."""
    if (feld.min(axis=2)[RAND] < 120).mean() > 0.3:  # der Rahmen ist fast weiß
        return 0
    r, g, b = feld.astype(np.int16)[MITTE].T
    grün, orange = ((g > r + 12) & (g > b + 12)).mean(), ((r > g + 25) & (g > b + 10)).mean()
    return 0 if max(grün, orange) < 0.35 else 2 if orange > grün else 1


def zeichnung(klein, stufe, hell, dunkel):
    """Nur das Weiße auf dem Symbol, ohne die Uhr dahinter."""
    grund = np.where(WINKEL < stufe, hell, dunkel)
    return np.where(_x + _y > -20, np.clip((klein - grund) / np.maximum(235 - grund, 20), 0, 1), 0)


def lesen(feld):
    """(Rest von 0 bis 1, gleich vorbei, Zeichnung) eines Symbols, das noch keiner kennt. None: Dort ist keins, oder es ist zu undeutlich."""
    farbe = symbolfarbe(feld)
    if not farbe:
        return None
    klein = feld.min(axis=2).astype(np.float32)
    # die Grenze, bei der links davon am wenigsten Dunkles und rechts davon am wenigsten helle Fläche liegt
    d, h = (klein[INNEN] < 85).astype(np.float32), ((klein[INNEN] > 95) & (klein[INNEN] < 165)).astype(np.float32)
    fehler = VOR @ d + h.sum() - VOR @ h
    s = int(np.argmin(fehler))
    if fehler[s] > 0.3 * len(d):
        return None
    vorbei = WINKEL < STUFEN[s]
    hell, dunkel = (np.median(klein[MITTE & teil & (klein < 165)]) if (MITTE & teil & (klein < 165)).any() else 0 for teil in (vorbei, ~vorbei))
    return 1 - STUFEN[s] / 360, farbe == 2, zeichnung(klein, STUFEN[s], hell, dunkel)


def fingerabdruck(muster):
    """So normiert, dass das Produkt zweier Abdrücke 1 ist, wenn sie dasselbe Symbol zeigen, und um 0 bei zwei verschiedenen."""
    x = muster[MITTE] - muster[MITTE].mean()
    return (x / (np.linalg.norm(x) + 1e-6)).astype(np.float32)


def felder(bild, links):
    """Jedes Feld, in dem ein Symbol sein kann. bild: BEREICH als Array, links: wo darin die Symbole anfangen."""
    for zeile in range(ZEILEN):
        for spalte in reversed(range(SPALTEN)):  # jede Zeile füllt sich von rechts
            y, x = zeile * SCHRITT_Y, links + spalte * SCHRITT_X
            yield bild[y:y + SEITE, x:x + SEITE]


class Schablonen:
    """Sucht zu einem Symbol die bekannte Zeichnung und die Uhrstellung, die es zusammen am besten erklären.
    Erst die Uhr und dann die Zeichnung zu lesen geht schief: Feine weiße Linien sehen aus wie die helle Fläche der Uhr."""

    def __init__(self, effekte):
        self.effekte = list(effekte)
        alle = [e.muster.ravel()[REIHE] for e in effekte]
        # auch blasser, denn neue Symbole blenden sich ein. Die letzte ist leer, zum Vergleich
        self.weiß = np.array([*alle, *(0.65 * m for m in alle), np.zeros(len(REIHE))], np.float32)
        self.grund = 1 - self.weiß
        self.hell, self.dunkel = self.teilen(self.grund ** 2)

    @staticmethod
    def teilen(werte):
        """Je Uhrstellung die Summe über das Überstrichene und über den Rest."""
        summe = np.zeros((len(werte), len(REIHE) + 1), np.float32)
        np.cumsum(werte * GEWICHT, axis=1, out=summe[:, 1:])  # als Matrixprodukt würde es alle Prozessorkerne belegen
        vorbei = summe[:, BIS]
        return vorbei, summe[:, -1:] - vorbei

    def suchen(self, klein):
        """(Effekt, wie viel er vom Bild erklärt, Rest, Zeichnung). 1 wäre genau dasselbe Bild. klein: der kleinste Farbwert je Pixel."""
        y = klein.ravel()[REIHE] - 235 * self.weiß
        a, b = self.teilen(self.grund * y)
        hell, dunkel = a / np.maximum(self.hell, 1e-3), b / np.maximum(self.dunkel, 1e-3)  # die Helligkeiten, die am besten passen
        fehler = (y * y * GEWICHT).sum(axis=1, keepdims=True) - a * hell - b * dunkel
        fehler[(self.hell > 4) & (self.dunkel > 4) & (hell < dunkel + 40)] = np.inf  # das Überstrichene ist immer deutlich heller
        stufen = fehler.argmin(axis=1)
        beste = fehler[np.arange(len(fehler)), stufen]
        i = int(beste[:-1].argmin())
        s, effekt = stufen[i], self.effekte[i % len(self.effekte)]
        stufe, licht = STUFEN[s], hell[i, s]
        if self.dunkel[i, s] <= 4 and licht < 90 or self.hell[i, s] <= 4:  # nur eine Fläche: Sie verrät selbst, ob die Uhr voll oder leer ist
            fläche = licht if self.dunkel[i, s] <= 4 else dunkel[i, s]
            stufe = 360 if fläche > 100 else 0
            return effekt, 1 - beste[i] / max(beste[-1], 1), 1 - stufe / 360, zeichnung(klein, stufe, fläche, fläche)
        return effekt, 1 - beste[i] / max(beste[-1], 1), 1 - stufe / 360, zeichnung(klein, stufe, licht, dunkel[i, s])


class Effekt:
    def __init__(self, nummer, muster, name="", dauer=None):
        self.nummer, self.muster, self.name, self.dauer = nummer, muster, name, dauer
        self.abdruck = fingerabdruck(muster)
        self.beginn = self.gesehen = -1e9
        self.rest, self.warnt = 0, False
        self.seit_voll = self.abweichung = 0  # seit wann die Uhr steht, wie viele Lesungen zuletzt nicht passten
        self.gelernt, self.verlauf = [], []  # gemessene Dauern, (Zeit, Rest) des laufenden Ablaufs

    def melden(self, jetzt, rest, warnt):
        her = jetzt - self.gesehen
        if her > 0.5:  # neu, oder er war verdeckt
            self.verlauf, self.abweichung, self.seit_voll = [], 0, jetzt
            self.rest, self.beginn = rest, jetzt
        elif warnt:  # beim Blinken stimmen die Farben der Uhr nicht: von selbst weiterzählen
            self.rest = max(0, self.rest - her / self.dauer) if self.dauer else rest
        else:
            erwartet = self.rest - her / self.dauer if self.dauer and rest < 0.99 else self.rest
            self.abweichung = self.abweichung + 1 if abs(rest - erwartet) > 0.08 else 0
            if self.abweichung >= 3:  # wirklich aufgefrischt, nicht nur einmal verlesen
                self.rest, self.verlauf, self.abweichung = rest, [], 0
            elif self.abweichung:
                self.rest = max(0, erwartet)
            else:
                self.rest = erwartet + (rest - erwartet) * (0.3 if self.dauer else 1)
                self.lernen(jetzt, rest)
        if rest < 0.95:
            self.seit_voll = jetzt
        self.gesehen, self.warnt = jetzt, warnt

    def lernen(self, jetzt, rest):
        """Aus einem gleichmäßigen Ablauf folgt, wie lange der Effekt insgesamt dauert."""
        if rest > 0.97:
            self.verlauf = []
            return
        self.verlauf.append((jetzt, rest))
        if self.verlauf[0][1] - rest < 0.3 or len(self.verlauf) < 12:
            return
        zeiten, reste = np.array(self.verlauf).T
        steigung, anfang = np.polyfit(zeiten, reste, 1)
        if steigung < 0 and np.abs(steigung * zeiten + anfang - reste).max() < 0.05:
            self.gelernt = [*self.gelernt, float(-1 / steigung)][-15:]
            mitte = statistics.median(self.gelernt)
            if sum(abs(d - mitte) < mitte * 0.1 for d in self.gelernt) >= 2:  # einmal kann Zufall sein
                self.dauer = round(mitte, 1)
        self.verlauf = []

    def sekunden(self, jetzt):
        """Wie lange er noch läuft. None, solange die Dauer unbekannt ist oder er gar nicht abläuft."""
        if not self.dauer or self.gesehen - self.seit_voll > 2:
            return None
        return max(0, self.rest * self.dauer - (jetzt - self.gesehen))

    def eintrag(self):
        """Für die Einstellungen. platz: wo und wie er im Spiel steht, None = gar nicht. weg: gelöscht, bleibt aber bekannt."""
        puffer = io.BytesIO()
        Image.fromarray((self.muster * 255).astype(np.uint8)).save(puffer, "PNG", optimize=True)
        return {"nummer": self.nummer, "name": self.name, "dauer": self.dauer, "platz": None,
                "muster": base64.b64encode(puffer.getvalue()).decode()}

    @classmethod
    def aus(cls, e):
        muster = np.array(Image.open(io.BytesIO(base64.b64decode(e["muster"]))).convert("L"), np.float32) / 255
        if muster.shape != (SEITE, SEITE):
            raise ValueError("Effekt mit falschen Maßen")
        return cls(e["nummer"], muster, e["name"], e["dauer"])


class Sammlung:
    """Alle Effekte, die je zu sehen waren. Neue lernt sie selbst, wenn sie eine Weile stillstehen."""
    LANGE_GENUG = 10  # so oft hintereinander: Leuchtende Kulissen sehen höchstens kurz wie ein Symbol aus

    def __init__(self, einträge=()):
        self.effekte = [Effekt.aus(e) for e in einträge]
        self.schablonen = None
        self.anwärter = []  # [Abdruck, wie oft gesehen, zuletzt gesehen]
        self.zielt = False

    def erkennen(self, feld, jetzt=-1e9):
        """(Effekt oder None, Rest, Zeichnung) eines Felds, in dem ein Symbol ist."""
        if not self.effekte:
            return None, 0, None
        if self.schablonen is None or self.schablonen.effekte != self.effekte:
            self.schablonen = Schablonen(self.effekte)
        effekt, güte, rest, muster = self.schablonen.suchen(feld.min(axis=2).astype(np.float32))
        return effekt if güte >= (NOCH_DA if jetzt - effekt.gesehen < 1 else GLEICH) else None, rest, muster

    def ansehen(self, bild, jetzt):
        """bild: BEREICH als Array. Zurück kommt der Effekt, der neu dazukam, sonst None."""
        neu, da = None, {}
        normal, zielend = ([(feld, farbe) for feld in felder(bild, links) if (farbe := symbolfarbe(feld))] for links in (ZIELEN, 0))
        if normal or zielend:
            self.zielt = len(zielend) > len(normal)
        for feld, farbe in zielend if self.zielt else normal:
            effekt, rest, muster = self.erkennen(feld, jetzt)
            if effekt:
                if effekt.nummer not in da or rest < da[effekt.nummer][1]:  # manche gibt es doppelt, dauerhaft und mit Uhr
                    da[effekt.nummer] = effekt, rest, farbe == 2, muster
            elif (gelesen := lesen(feld)) and gelesen[0] > 0.5 and not gelesen[1]:  # im Hellen ist die Zeichnung zu blass zum Merken
                neu = self.vormerken(fingerabdruck(gelesen[2]), gelesen[2], jetzt) or neu
        for effekt, rest, warnt, muster in da.values():
            effekt.melden(jetzt, rest, warnt)
            effekt.jetzt = muster  # mit der Zahl, wie oft er gestapelt ist
        return neu

    def vormerken(self, abdruck, muster, jetzt):
        if any(e.abdruck @ abdruck > 0.55 for e in self.effekte):  # nur undeutlich zu sehen, aber bekannt
            return None
        self.anwärter = [a for a in self.anwärter if jetzt - a[2] < 1]
        for a in self.anwärter:
            if a[0] @ abdruck >= 0.75:
                a[1:] = a[1] + 1, jetzt
                if a[1] < self.LANGE_GENUG:
                    return None
                self.anwärter = []
                if np.sort(muster[MITTE])[-20:].mean() < 0.7:  # verwaschen, dann lieber beim nächsten Mal
                    return None
                self.effekte.append(Effekt(max((e.nummer for e in self.effekte), default=0) + 1, muster))
                return self.effekte[-1]
        self.anwärter.append([abdruck, 1, jetzt])
        return None

    def namen_ort(self):
        """NAMEN, beim Zielen verschoben."""
        links, oben, rechts, unten = NAMEN
        return links - ZIELEN * self.zielt, oben, rechts - ZIELEN * self.zielt, unten

    def namenlos(self, jetzt):
        """Die gerade aufgetauchten ohne Namen. Nur für sie lohnt es sich, über den Symbolen zu lesen."""
        return [e for e in self.effekte if not e.name and jetzt - e.beginn < 4]

    def benennen(self, bild, zeilen, jetzt):
        """Beim Auftauchen steht der Name kurz über den Symbolen, mit einem kleinen Symbol davor. zeilen: Texterkennung von bild, dem Fleck NAMEN.
        Zurück kommt {Nummer: Name} für alle, die noch keinen haben."""
        namen, offen = {}, self.namenlos(jetzt)
        for z in zeilen if offen else ():
            text, mitte = z["text"].strip(), round((z["oben"] + z["unten"]) / 2)
            if not re.fullmatch(r"[^\W\d_][\w' :()-]{3,40}", text):
                continue
            beste = (0, None)
            for x in range(int(z["links"]) - 28, int(z["links"]) - 19):  # wo genau es anfängt, schwankt mit der Lesung
                for y in range(mitte - 12, mitte - 7):
                    if x < 0 or y < 0 or y + 20 > bild.height:
                        continue
                    klein = np.array(bild.crop((x, y, x + 20, y + 20)).resize((SEITE, SEITE), Image.BICUBIC), np.float32).min(axis=2)
                    abdruck = fingerabdruck(klein)
                    beste = max(beste, *((float(e.abdruck @ abdruck), e.nummer) for e in self.effekte), key=lambda b: b[0])
            if beste[0] >= 0.68 and beste[1] in {e.nummer for e in offen}:  # lieber kein Name als ein falscher
                namen[beste[1]] = text
        return namen


class Fläche:
    """Ein Bild, in das Windows zeichnen und das numpy lesen kann."""

    def __init__(self, breite, höhe):
        class Kopf(ctypes.Structure):
            _fields_ = [("größe", wintypes.DWORD), ("breite", wintypes.LONG), ("höhe", wintypes.LONG), ("ebenen", wintypes.WORD),
                        ("bits", wintypes.WORD), ("rest", wintypes.DWORD * 6)]
        self.maße, self.dc, ort = (breite, höhe), gdi.CreateCompatibleDC(None), ctypes.c_void_p()
        self.bild = gdi.CreateDIBSection(self.dc, ctypes.byref(Kopf(40, breite, -höhe, 1, 32)), 0, ctypes.byref(ort), None, 0)
        if not self.bild:
            raise OSError("CreateDIBSection")
        self.vorher = gdi.SelectObject(self.dc, self.bild)
        self.punkte = np.ctypeslib.as_array(ctypes.cast(ort, ctypes.POINTER(ctypes.c_uint8)), (höhe, breite, 4))  # blau, grün, rot, Deckkraft

    def weg(self):
        gdi.SelectObject(self.dc, self.vorher)
        gdi.DeleteObject(self.bild)
        gdi.DeleteDC(self.dc)


if sys.platform == "win32":
    gdi = ctypes.WinDLL("gdi32")
    for name in ("CreateCompatibleDC", "CreateDIBSection", "SelectObject"):
        getattr(gdi, name).restype = ctypes.c_void_p
    gdi.CreateCompatibleDC.argtypes = gdi.DeleteDC.argtypes = gdi.DeleteObject.argtypes = [ctypes.c_void_p]
    gdi.CreateDIBSection.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD]
    gdi.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    gdi.BitBlt.argtypes = [ctypes.c_void_p, *[ctypes.c_int] * 4, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, wintypes.DWORD]


def fleck(fenster):
    """BEREICH im Spielfenster als (links, oben, Breite, Höhe) auf dem Bildschirm und die Skalierung. Gerechnet wird wie überall ab der Mitte."""
    links, oben, rechts, unten = fenster
    balken = max(0, round((unten - oben - (rechts - links) * 9 / 16) / 2))  # 16:10 hat oben und unten Balken
    f = (unten - oben - 2 * balken) / 1080
    x = (links + rechts) / 2 - 960 * f
    return (round(x + BEREICH[0] * f), round(oben + balken + BEREICH[1] * f), round((BEREICH[2] - BEREICH[0]) * f), round((BEREICH[3] - BEREICH[1]) * f)), (x, oben + balken, f)


def kachel(muster, rest, sekunden, seite, eilig, blass=False):
    """Das Symbol groß mit einem Balken, darunter die Sekunden. rest: None, wenn er nicht abläuft. seite: Kantenlänge des Symbols in Bildschirmpixeln."""
    p = lambda wert: round(wert * seite * 2 / 100)  # doppelt groß gezeichnet und verkleinert, das glättet die Kanten
    farbe = "#ff8a4a" if eilig else "#3ee08f"
    bild = Image.new("RGBA", (p(100), p(100 if sekunden is None else 160)))
    stift = ImageDraw.Draw(bild)
    stift.rounded_rectangle((0, 0, p(100) - 1, p(100) - 1), p(14), "#3a1c0ee6" if eilig else "#0b1013d9", farbe, max(1, p(4)))
    zeichnung = Image.fromarray((np.clip(muster[3:-3, 3:-3] * 1.25 - 0.12, 0, 1) * 255).astype(np.uint8)).resize((p(78), p(78)), Image.LANCZOS)
    bild.paste("#ffffff", (p(11), p(9)), zeichnung)
    if rest is not None:
        stift.rounded_rectangle((p(12), p(85), p(12) + max(p(6), round(p(76) * rest)), p(91)), p(3), farbe)
    if sekunden is not None:
        text = f"{sekunden:.1f}" if sekunden < 9.95 else f"{sekunden:.0f}"
        stift.text((p(50), p(130)), text, "#ffd9c4" if eilig else "#ffffff", ImageFont.truetype(SCHRIFT, p(48)), "mm",
                   stroke_width=max(1, p(4)), stroke_fill="#000000")
    bild = bild.resize((bild.width // 2, bild.height // 2), Image.LANCZOS)
    if blass:
        bild.putalpha(bild.getchannel("A").point(lambda a: a * 5 // 9))
    return bild


class Kachelfenster:
    """Ein Fenster ohne Rahmen über dem Spiel. Klicks gehen durch, und es nimmt nie den Fokus."""

    def __init__(self):
        self.stand = None
        if sys.platform != "win32":
            self.linux = linux.Kachelfenster()
            return
        self.kennung = win32gui.CreateWindowEx(
            win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT | win32con.WS_EX_NOACTIVATE | win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW,
            "Static", "", win32con.WS_POPUP, 0, 0, 1, 1, 0, 0, 0, None)

    def zeigen(self, x, y, *inhalt):
        """x, y: Mitte des Symbols."""
        stand = x, y, *(w if not isinstance(w, np.ndarray) else w.tobytes() for w in inhalt)
        if stand == self.stand:
            return
        bild = kachel(*inhalt)
        if sys.platform != "win32":
            self.linux.zeigen(bild, round(x - bild.width / 2), round(y - bild.width / 2))
            self.stand = stand
            return
        punkte = np.array(bild).astype(np.uint16)
        fläche = Fläche(*bild.size)
        fläche.punkte[..., :3] = punkte[..., 2::-1] * punkte[..., 3:] // 255  # Windows will die Farben mit der Deckkraft malgenommen
        fläche.punkte[..., 3] = punkte[..., 3]
        try:
            win32gui.UpdateLayeredWindow(self.kennung, 0, (round(x - bild.width / 2), round(y - bild.width / 2)), bild.size, fläche.dc, (0, 0), 0,
                                         (win32con.AC_SRC_OVER, 0, 255, win32con.AC_SRC_ALPHA), win32con.ULW_ALPHA)
        finally:
            fläche.weg()
        if not self.stand:
            win32gui.ShowWindow(self.kennung, win32con.SW_SHOWNOACTIVATE)
        self.stand = stand

    def verstecken(self):
        if self.stand:
            if sys.platform == "win32":
                win32gui.ShowWindow(self.kennung, win32con.SW_HIDE)
            else:
                self.linux.verstecken()
            self.stand = None

    def weg(self):
        if sys.platform == "win32":
            win32gui.DestroyWindow(self.kennung)
        else:
            self.linux.weg()


class Anzeige(threading.Thread):
    """Sieht zehnmal in der Sekunde auf die Symbole. Ein eigener Thread, denn das Lesen der Karten dauert zu lange für einen flüssigen Countdown."""

    def __init__(self, melden):
        super().__init__(daemon=True)
        self.melden = melden  # melden(Befehl, Werte) stellt etwas in die Warteschlange der App
        self.aktiv, self.ende = True, threading.Event()
        self.einträge, self.geändert = [], False
        self.sammlung, self.fenster, self.plätze = Sammlung(), {}, {}

    def einstellen(self, einträge):
        """einträge: die Liste aus den Einstellungen. Darf aus jedem Thread kommen."""
        self.einträge, self.geändert = [dict(e) for e in einträge], True

    def run(self):
        patzer = 0
        while not self.ende.wait(0.1 if self.plätze else 0.25):  # nur zum Lernen reicht seltener
            try:
                self.takt(time.monotonic())
                if sys.platform == "win32":
                    win32gui.PumpWaitingMessages()
            except Exception:  # ohne die Kacheln läuft die App weiter
                logging.exception("Effekte")
                patzer += 1
                if patzer > 5:
                    break
        for f in self.fenster.values():
            f.weg()

    def übernehmen(self):
        self.geändert = False
        alt, neu = {e.nummer: e for e in self.sammlung.effekte}, []
        for e in self.einträge:
            if e["nummer"] in alt:  # die laufende Messung behalten
                neu.append(alt[e["nummer"]])
                neu[-1].name, neu[-1].dauer = e["name"], neu[-1].dauer or e["dauer"]
            else:
                neu.append(Effekt.aus(e))
        self.sammlung.effekte = neu
        self.plätze = {e["nummer"]: e["platz"] for e in self.einträge if e["platz"]}

    def takt(self, jetzt):
        if self.geändert:
            self.übernehmen()
        fenster = spielfenster() if self.aktiv else None
        if not fenster:
            for f in self.fenster.values():
                f.verstecken()
            return
        ort, lage = fleck(fenster)
        dauern = {e.nummer: e.dauer for e in self.sammlung.effekte}
        neu = self.sammlung.ansehen(self.fotografieren(*ort), jetzt)
        if neu:
            self.melden("effekt_neu", (neu.eintrag(),))
        for e in self.sammlung.effekte:
            if e.nummer in dauern and e.dauer != dauern[e.nummer]:
                self.melden("effekt_dauer", (e.nummer, e.dauer))
        self.zeichnen(jetzt, *lage)

    def fotografieren(self, x, y, breite, höhe):
        if sys.platform != "win32":
            return self.einpassen(linux.punkte_holen(x, y, breite, höhe))
        fläche, bildschirm = Fläche(breite, höhe), win32gui.GetDC(0)
        try:
            if not gdi.BitBlt(fläche.dc, 0, 0, breite, höhe, bildschirm, x, y, win32con.SRCCOPY):
                raise OSError("BitBlt")
            bild = fläche.punkte[..., 2::-1].copy()
        finally:
            win32gui.ReleaseDC(0, bildschirm)
            fläche.weg()
        return self.einpassen(bild)

    @staticmethod
    def einpassen(bild):
        """Auf die Größe wie bei 1920 x 1080."""
        maße = BEREICH[2] - BEREICH[0], BEREICH[3] - BEREICH[1]
        return bild if bild.shape[1::-1] == maße else np.array(Image.fromarray(bild).resize(maße, Image.BICUBIC))

    def zeichnen(self, jetzt, links, oben, f):
        # Ein Aussetzer beim Lesen soll nicht flackern. Was noch sicher läuft, zählt auch hinter einem Blitz oder einer Schadenszahl weiter.
        da = {e.nummer: e for e in self.sammlung.effekte if jetzt - e.gesehen < (1 if e.sekunden(jetzt) else 0.45)}
        for nummer, platz in self.plätze.items():
            effekt = da.get(nummer)
            if not effekt:
                if nummer in self.fenster:
                    self.fenster[nummer].verstecken()
                continue
            sekunden = effekt.sekunden(jetzt)
            läuft_ab = jetzt - effekt.seit_voll < 2
            eilig = effekt.warnt or sekunden is not None and sekunden <= platz["warnen"]
            if nummer not in self.fenster:
                self.fenster[nummer] = Kachelfenster()
            self.fenster[nummer].zeigen(round(links + platz["x"] * 19.2 * f), round(oben + platz["y"] * 10.8 * f), effekt.jetzt,
                                        round(sekunden / effekt.dauer if sekunden is not None else effekt.rest, 2) if läuft_ab else None,
                                        None if sekunden is None else round(sekunden, 1), round(platz["größe"] * f), bool(eilig),
                                        bool(eilig and läuft_ab and jetzt % 0.6 < 0.2))
        for nummer in self.fenster.keys() - self.plätze.keys():
            self.fenster[nummer].verstecken()


def platz_prüfen(p):
    """Was das Fenster schickt, auf erlaubte Werte gebracht."""
    def zahl(name, sonst, kleinste, größte):
        wert = p.get(name)
        return min(größte, max(kleinste, round(float(wert), 1))) if isinstance(wert, (int, float)) and wert == wert else sonst
    return {"x": zahl("x", 50, 1, 99), "y": zahl("y", 38, 1, 99), "größe": zahl("größe", 72, 40, 160), "warnen": zahl("warnen", 3, 0, 15)}


def brauchbar(e):
    """Ob ein gespeicherter Effekt heil ist."""
    try:
        Effekt.aus(e)
        e["platz"] = e["platz"] and platz_prüfen(e["platz"])
        return True
    except Exception:
        return False
