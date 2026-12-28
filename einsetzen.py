"""Zeigt auf den Modulseiten des Spiels, welches Modul aus dem Loadout auf welchen leeren Platz gehört. Sieht nur hin, klickt nie."""
import base64
import difflib
import io
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import wissen
from overlay import DUNKEL, LEER, SCHRIFT, ZEICHEN

# Alle Maße im Bild 1920 x 1080, gemessen am englischen Spiel
PLÄTZE = {(spalte, reihe): (518 + 148 * spalte, 100 + 188 * reihe) for reihe in (0, 1) for spalte in range(6)}
BREITE, HÖHE = 130, 177
AUSLÖSER = "Auslöser"
ORTE = PLÄTZE | {AUSLÖSER: (354, 104)}
ART = {(0, 0): "Skill", (0, 1): "Sub", AUSLÖSER: "Trigger"}  # alle anderen: "Main"
REITER = (610, 860, 1110)  # "Setting 1" bis "Setting 3", der offene ist weiß
HELD = 90, 95, 345, 130
WAFFE = 90, 76, 370, 144  # Name und darunter die Art. Etwas größer, denn gemessen ist das nur an Nexons älterem Bild
WAFFENPLÄTZE = [platz for platz in PLÄTZE if platz[0] < 5]  # dasselbe Raster wie bei Descendants, ohne die letzte Spalte
# Der obere Rand eines leeren Platzes, 118 x 19. Er bleibt frei, denn das Schild darunter ist auf dem Foto vom Spiel mit drauf
MUSTER = Image.open(io.BytesIO(base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAHYAAAATCAAAAABg9aYkAAADiUlEQVR42l2WQXfkuBGDP6BK3fbObHKYW/7/P8s9yc7bbNyWWMihZbt7eNF7JFUgQBQkvbKZtEB8DSEMM3r9/fj5LslS"
    "6lv+lz5uu1FtG2uSRQgKQb/9yL/eWjvEGhKIrpfjWEE1+xAgk9WtakkWkA/UpQurF1tmu6iqJEl03ZrEV4wo+6gb+P6OeZ/e/tzZgpeVGcLU1kQAVazI+7FpGle1yBNbqaXN48GdHt3p"
    "llUcNAipy/Jx1wYEl3Z3UUXTjAykusYfpZVQxZq+uLrM8DRklWPPlG1LlqTejkytOmFb8hKffKmqanqoFJ65z4X+kHElKSZuuQi1zbl0f9hOhUK9sY0sYZU9Pn1glyt286WTquvONp9s"
    "dYA+hVyFVoquNkhVK08iY9eopje5JEuoW7VUIKh2M9XH1904tbX9zPaX2ysmYXqTSlWSko97YrmgsaPqlG0JVNXLsDC4XVN2PRRdXW1JSAIZnjADLfaspKWyqxQrX1ZWETs1lKtKlkFV"
    "po4pQF3VSe2PjnBvXTpFzqN8J+wWUsxU0wUEqWCdXkemXLHiGlt1P75NigHkcq2yH2urXJJ8sn3yKMFmAbT25muHMAOGnEIJuCzZ5CLojV6D73nS7pEei9d2camWw7bLj91hrZSGWlBR"
    "e9RGKgSKfxGGrq8GkS1JRFhSrSfQc/Nniz6tjWmDJqpAA5JOY9RAooBOB2orZe7vcceMxC8SfjWQ7nlmeX3R9QCbEnlJc4wcd4IkBcV2xD1NA4QuPyglWZ8T5+me2epz79PJXM2MlIhQ"
    "PZw5TqSwzdxL1dK9F6+Sgcsk3UZxDJIttme2pq6U1XpXHccZfhGmPIHQK0jjyZyNc80h7XqdoMLVIPPt9UO4jDPy2d/01t7zDPzyIo7pmTn1tUGe6Wutj8sJszerpkRpXxVy5OX1xotN"
    "67rpr7ckCfCdzO91vPz1Ngjq+4+6/PvH8c9H1MvW2/z9tz++q7799zRiAV09S4mCvAjTkylg+eXAWZ2flyuqNWSNj/z1tj6D/j/b7XUEQSze3/98rfUI+/bHcZt9+dA6ODPvBUW971FW"
    "EWCB9I+61CbR20LezepSrvt7vKTZL1+5GhGut0Hg7QZ18PDp8rO/NYryNymZ3MYslEPM+8zeUyHCudWWeX3j4oDI/e+gF5wZwjTwdvbhEbH0bNcQPtKEwNr2nyaRXVna1rrPj/4PokDR"
    "Zd3sjHUAAAAASUVORK5CYII="
)))
# Die Zeichen der Sockel nebeneinander, je 30 x 30. "" ist das gestrichelte Kästchen: Da passt alles
SOCKEL = "", "Coelin", "Rutil", "Almandin", "Malachit", "Xanthin"
ZEICHEN = Image.open(io.BytesIO(base64.b64decode(
    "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"
    "QmCC"
)))


def _reihe(bild):
    werte = np.asarray(bild, np.float32).ravel()
    return (werte - werte.mean()) / (werte.std() or 1)


MUSTER = _reihe(MUSTER)
ZEICHEN = np.stack([_reihe(ZEICHEN.crop((30 * i, 0, 30 * i + 30, 30))) for i in range(len(SOCKEL))])


def einpassen(bild):
    """Die 16:9-Mitte in 1920 x 1080."""
    if bild.size == (1920, 1080):
        return bild.convert("RGB")
    halb = min(bild.width, bild.height * 16 / 9) / 2
    return bild.convert("RGB").resize((1920, 1080), Image.BICUBIC, (bild.width / 2 - halb, 0, bild.width / 2 + halb, bild.height))


def ist_leer(bild, platz):
    x, y = PLÄTZE[platz]
    stück = bild.crop((x + 6, y + 3, x + 124, y + 22)).convert("L")
    return float(np.mean(_reihe(stück) * MUSTER)) > 0.7  # gemessen: leer ab 0.96, belegt und verdeckt bis 0.29


def sockel_lesen(bild, platz):
    """Welche Sockel ein leerer Platz hat. Nach dem Kristallisieren können das zwei sein: "" und etwa "Rutil"."""
    x, y = PLÄTZE[platz]
    streifen = np.asarray(bild.crop((x + 25, y + 107, x + 110, y + 143)).convert("L"), np.float32)
    fenster = np.lib.stride_tricks.sliding_window_view(streifen, (30, 30)).reshape(-1, 900)
    streuung = fenster.std(axis=1, keepdims=True)
    treffer = ((fenster - fenster.mean(axis=1, keepdims=True)) / np.maximum(streuung, 5) @ ZEICHEN.T / 900).max(axis=0)
    return {name for name, wert in zip(SOCKEL, treffer) if wert > 0.75}


def reiter_offen(bild):
    """Ob oben genau ein Reiter weiß ist und die anderen dunkel. Ein heller Himmel wäre überall hell."""
    _, zweiter, hell = sorted((np.asarray(bild.crop((x, 24, x + 30, 60)).convert("L")) for x in REITER), key=np.mean)
    return hell.min() > 170 and zweiter.mean() < 90


def ist_gesperrt(bild):
    """Ob auf dem Platz für das Auslöser-Modul das sandfarbene Schloss liegt."""
    r, g, b = np.asarray(bild.crop((398, 196, 440, 202)), np.float32).mean(axis=(0, 1))
    return r > 120 and r > g > b and r - b > 25


def modularten():
    """{Klasse: {englischer Name: (Art, Sockel)}}. Art ist "Main", "Skill", "Sub" oder "Trigger". Je Klasse kann der Sockel anders sein."""
    arten = {("Nahkampf-" * m["module_id"].startswith(wissen.NAHKAMPF) + m["module_class"], " ".join(m["module_name"].split())):
             ((m["available_module_slot_type"] or ["Main"])[0], m["module_socket_type"]) for m in wissen._lesen("module")}
    klassen = {}
    for m in wissen.modulliste():
        klassen.setdefault(m["klasse"], {})[m["name"]] = arten.get((m["klasse"], m["de"]), ("Main", None))
    return klassen


def waffenklasse(waffe):
    """Welche Module in diese Waffe passen. Wie waffenklasse in fenster.html."""
    munition = waffe["munition"][0]
    return "Nahkampf-" * (waffe["art"] == "Nahkampf") + {"Verbesserte Munition": "Spezialmunition"}.get(munition, munition)


def raster_suchen(bild):
    """Um wie viele Pixel (x, y) die leeren Plätze einer Waffe neben den gemessenen liegen. Ohne leeren Platz (0, 0)."""
    grau = np.asarray(bild.convert("L"), np.float32)
    for platz in WAFFENPLÄTZE:
        x, y = PLÄTZE[platz]
        fenster = np.lib.stride_tricks.sliding_window_view(grau[y - 9:y + 34, x - 68:x + 198], (19, 118))
        werte = fenster.reshape(-1, 19 * 118)
        treffer = (werte - werte.mean(axis=1, keepdims=True)) @ MUSTER / np.maximum(werte.std(axis=1), 2) / MUSTER.size
        if treffer.max() > 0.8:
            zeile, spalte = np.unravel_index(treffer.argmax(), fenster.shape[:2])
            return int(spalte) - 74, int(zeile) - 12
    return 0, 0


def passt(sockel, platz):
    """3: Der Sockel stimmt, das Modul kostet weniger. 2: Der Platz ist neutral. 1: Er ist es auch, wäre aber für ein anderes besser.
    0: Ein fremder Sockel, dort kostet es mehr."""
    return 3 if sockel in platz else 0 if platz and "" not in platz else 1 if len(platz) > 1 else 2


class Hilfe:
    """Merkt sich, was auf den Plätzen liegt, und verteilt die fehlenden Module auf die leeren."""

    def __init__(self):
        self.klassen, self.namen_je = modularten(), {}
        for m in wissen.modulliste():
            self.namen_je.setdefault(m["klasse"], {}).update({n.casefold(): m["name"] for n in (m["de"], m["name"])})
        self.waffen = {n.casefold(): w for w in wissen.waffen() for n in (w["de"], w["name"])}
        self.helden = {h.casefold(): h for h in wissen.descendant_namen()}
        self.zu()

    def zu(self):
        """Die Modulseite ist nicht offen."""
        self.gelesen = None
        self.wechseln(None, None)

    def wechseln(self, held, waffe):
        """Eine andere Modulseite: Was auf den Plätzen lag, gilt nicht mehr."""
        self.held, self.waffe, self.klasse = held, waffe, waffenklasse(self.waffen[waffe.casefold()]) if waffe else "Nachfahre"
        self.arten, self.namen = self.klassen.get(self.klasse, {}), self.namen_je.get(self.klasse, {})
        self.drin, self.ziele, self.sichtbar, self.fehlt = {}, {}, {}, []
        self.sockel = {}  # was zuletzt auf den Plätzen zu sehen war
        self.versatz = None  # nur bei Waffen: wie weit ihre Plätze neben den gemessenen liegen
        self.verdeckt = self.gesperrt = False

    def lesen(self, ocr, felder):
        """{Feld: Text}. Alle Felder kommen untereinander in ein Blatt, das liest Windows in einem Durchgang."""
        blatt = Image.new("RGB", (300, 80 * len(felder)), "black")
        for i, feld in enumerate(felder.values()):
            blatt.paste(feld, (20 if feld.width < 280 else 10, 80 * i + 6))
        klein = np.asarray(blatt.convert("L").resize((75, 20 * len(felder)), Image.BOX), np.int16)
        if self.gelesen and self.gelesen[0] == list(felder) and np.abs(self.gelesen[1] - klein).max() < 25:
            return self.gelesen[2]  # nichts hat sich geändert
        texte = dict.fromkeys(felder, "")
        for z in sorted(ocr.lesen(blatt.resize((450, 120 * len(felder)), Image.BICUBIC)), key=lambda z: (z["oben"], z["links"])):
            feld = list(felder)[min(len(felder) - 1, int((z["oben"] + z["unten"]) / 2 // 120))]
            texte[feld] = f"{texte[feld]} {z['text']}".strip()
        self.gelesen = list(felder), klein, texte
        return texte

    def waffe_erkennen(self, text):
        """Der englische Name der Waffe. Davor steht ihre Stufe, dahinter ihre Art."""
        text = re.sub(r"^\W*\d*\W*", "", text).casefold()
        ähnlich = lambda name, t: difflib.SequenceMatcher(None, name, t[:len(name)]).ratio()
        wert, _, name = max(((max(ähnlich(n, text), ähnlich(n, text.partition(" ")[2])), len(n), n) for n in self.waffen), default=(0, 0, ""))
        return self.waffen[name]["name"] if wert >= 0.8 else None

    def erkennen(self, text, module):
        """Der Modulname, den das Spiel dort zeigt. Bei denen aus dem Loadout dürfen mehr Buchstaben falsch gelesen sein."""
        eigene = {n: m for n, m in self.namen.items() if m in module}
        for namen, grenze in ((self.namen, 0.85), (eigene, 0.65), (self.namen, 0.75)):
            if treffer := difflib.get_close_matches(text.casefold(), namen, 1, grenze):
                return namen[treffer[0]]
        return None

    def sehen(self, bild, ocr, module, waffen={}):
        """Ob im Bild (1920 x 1080) die Modulseite eines Descendants oder einer Waffe offen ist. module: für den Descendant, waffen: {Name: Module}.
        Danach stimmen held oder waffe, sichtbar, fehlt, verdeckt und gesperrt."""
        if not reiter_offen(bild):
            self.zu()
            return False
        ganz, kopf = bild, {"held": bild.crop(HELD), "waffe": bild.crop(WAFFE)}
        if self.versatz and self.versatz != (0, 0):
            x, y = self.versatz
            bild = bild.crop((x, y, x + 1920, y + 1080))
        leer = {p for p in PLÄTZE if ist_leer(bild, p)}
        felder = kopf | {p: bild.crop((x + 3, y + 101, x + BREITE - 3, y + 158)) for p, (x, y) in ORTE.items() if p not in leer}
        texte = self.lesen(ocr, felder)
        held = difflib.get_close_matches(texte["held"].casefold(), self.helden, 1, 0.75)
        held, waffe = self.helden[held[0]] if held else None, None if held else self.waffe_erkennen(texte["waffe"])
        if not held and not waffe:
            self.zu()
            return False
        if (held, waffe) != (self.held, self.waffe):
            self.wechseln(held, waffe)
        self.verdeckt, orte = False, ORTE
        if waffe:
            module, orte = waffen.get(waffe, []), WAFFENPLÄTZE
            leer &= set(orte)
            if not leer and self.versatz is None:  # nur einmal je Seite, das dauert
                self.versatz = raster_suchen(bild)
                if self.versatz != (0, 0):
                    return self.sehen(ganz, ocr, module, waffen)
        for p in orte:
            if p in leer:
                self.drin.pop(p, None)
            elif name := self.erkennen(texte[p], module):
                self.drin[p] = name
            elif p != AUSLÖSER:
                self.verdeckt = True  # von einem Tooltip: Dann gilt, was vorher dort lag
        self.gesperrt = gesperrt = not waffe and AUSLÖSER not in self.drin and ist_gesperrt(bild)
        self.fehlt = [m for m in module if m not in self.drin.values() and not (gesperrt and self.art(m) == "Trigger")]
        frei = leer | ({AUSLÖSER} - self.drin.keys() if not gesperrt and not waffe else set())
        for p in leer:
            self.sockel[p] = sockel_lesen(bild, p) or self.sockel.get(p, set())  # leer, wenn etwa die Maus darauf steht
        self.ziele = self.verteilen(frei | {p for p in self.ziele if p not in self.drin})  # auch die unter einem Tooltip
        self.sichtbar = {p: m for p, m in self.ziele.items() if p in frei}
        return True

    def art(self, modul):
        return self.arten.get(modul, ("Main", None))[0]

    def verteilen(self, plätze):
        """{Platz: Modul}, passende Sockel zuerst. Bei gleich guten bleibt jedes, wo es stand, sonst springen die Namen."""
        paare = [(-passt(self.arten.get(m, ("Main", None))[1], self.sockel.get(p, set())), self.ziele.get(p) != m, i, j, p, m)
                 for i, m in enumerate(self.fehlt) for j, p in enumerate(ORTE) if p in plätze and (self.waffe or ART.get(p, "Main") == self.art(m))]
        ziele = {}
        for *_, p, m in sorted(paare, key=lambda paar: paar[:4]):
            if p not in ziele and m not in ziele.values():
                ziele[p] = m
        return ziele


def gleicher_held(a, b):
    """Viessa und Ultimate-Viessa haben dieselben Module."""
    return a.removeprefix("Ultimate-") == b.removeprefix("Ultimate-")


def umbrechen(text, schrift, breite):
    zeilen = [""]
    for wort in text.split():
        probe = f"{zeilen[-1]} {wort}".strip()
        if zeilen[-1] and schrift.getlength(probe) > breite:
            zeilen.append(wort)
        else:
            zeilen[-1] = probe
    return zeilen


def bild_malen(ziele, satz, f, mitte=960, oben_=0, schilder=()):
    """(Bild, links, oben) für das Overlay. mitte und oben_: wo auf dem Bildschirm das Spiel liegt. Das Zeichen des Sockels bleibt frei.
    schilder: siehe ancestors.Rat.schilder."""
    p = lambda wert: round(wert * f)
    links, oben, rechts, unten = 340, 96, 1410, 500
    if schilder:  # sie können überall stehen
        kanten = [(x, y, x + b + 1, y + h + 1) for x, y, b, h, *_ in schilder] + [(links, oben, rechts, unten)] * bool(ziele or satz)
        links, oben, rechts, unten = (wahl(k) for wahl, k in zip((min, min, max, max), zip(*kanten)))
    bild = Image.new("RGB", (p(rechts - links), p(unten - oben)), LEER)
    stift = ImageDraw.Draw(bild)
    for platz, name in ziele.items():
        x, y = ORTE[platz][0] - links, ORTE[platz][1] - oben
        größe = 18
        while True:
            schrift = ImageFont.truetype(SCHRIFT, p(größe))
            zeilen = umbrechen(name, schrift, p(BREITE - 14))
            if größe <= 11 or len(zeilen) <= 3 and max(map(schrift.getlength, zeilen)) <= p(BREITE - 14):
                break
            größe -= 1
        stift.rounded_rectangle((p(x + 2), p(y + 24), p(x + BREITE - 2), p(y + 98)), p(8), fill="#3ee08f", outline=DUNKEL, width=p(2))
        for i, zeile in enumerate(zeilen):
            stift.text((p(x + BREITE / 2), p(y + 61 + (i - (len(zeilen) - 1) / 2) * (größe + 3))), zeile, DUNKEL, schrift, "mm")
    if satz:
        schrift = ImageFont.truetype(SCHRIFT, p(17))
        platz = p(850)
        if schrift.getlength(satz) > platz:
            while schrift.getlength(satz + "…") > platz:
                satz = satz[:-1]
            satz = satz.rstrip(" ,") + "…"
        x, y = p(518 - links), p(470 - oben)
        stift.rounded_rectangle((x, y, x + round(schrift.getlength(satz)) + p(20), y + p(27)), p(6), fill="#ffc83d", outline=DUNKEL, width=p(2))
        stift.text((x + p(10), y + p(14)), satz, DUNKEL, schrift, "lm")
    for x, y, breite, höhe, zeilen, farbe in schilder:
        x, y = p(x - links), p(y - oben)
        stift.rounded_rectangle((x, y, x + p(breite), y + p(höhe)), p(6), fill=farbe, outline=DUNKEL, width=p(2))
        for i, zeile in enumerate(zeilen):
            größe = 22 if len(zeilen) > 1 and not i else 16
            while (schrift := ImageFont.truetype(SCHRIFT, p(größe))).getlength(zeile) > p(breite - 14) and größe > 10:
                größe -= 1
            stift.text((x + p(breite) / 2, y + p(höhe) * (i + 0.5 + (0.06 if len(zeilen) > 1 and not i else 0)) / len(zeilen)), zeile, DUNKEL, schrift, "mm")
    return bild, round(mitte + (links - 960) * f), round(oben_ + oben * f)
