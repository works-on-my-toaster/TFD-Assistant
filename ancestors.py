"""Liest das Infofenster eines Ancestors-Moduls im Spiel und sagt, wie gut es zum Build passt. Sieht nur hin, klickt nie."""
import difflib
import re

import numpy as np
from PIL import Image

import wissen

# Alle Maße im Bild 1920 x 1080, gemessen am englischen Spiel
BREITE = 526
NAME = 88, 10, 420, 42  # der Name des Moduls, von der Ecke des Fensters aus
# Zeilen mit Werten: Der Pfeil davor ist grün, bei einem Nachteil rot (den kennt die App nur aus Beschreibungen)
PFEIL = 24, 42
ZEILEN = 160, 340
SPALTE, ABSTAND = 210, 6  # die Bewertung daneben

# In der Reihenfolge geprüft, Deutsch und Englisch
WERTE = [("kritrate", r"(krit|crit).*(rate)"), ("kritschaden", r"(krit|crit).*(schaden|damage)"), ("abklingzeit", r"abkling|cooldown"),
         ("dauer", r"dauer|duration"), ("kosten", r"kosten|cost"), ("reichweite", r"reichweite|range"),
         ("attributlos", r"(non|nicht)\W*attribut|attributlos"), ("Fire", r"feuer(?!waffe)|\bfire\b"), ("Chill", r"kälte|chill"),
         ("Electric", r"ele[kc]tr"), ("Toxic", r"gift|toxic"), ("Fusion", r"fusion"), ("Singular", r"singul"), ("Dimension", r"dimension"),
         ("Tech", r"\btech"), ("mp", r"\bmp\b"), ("hp", r"\b(hp|lp)\b"), ("schild", r"schild|shield"), ("def", r"\b(def|ver)\b")]


def wert_erkennen(text):
    text = text.partition("[")[0].casefold()
    return next((name for name, muster in WERTE if re.search(muster, text)), None)


def fenster_finden(bild):
    """Ecken (x, y) aller Infofenster mit rotem Kopf. Oben haben sie eine durchgehende helle Linie."""
    farben, grau = np.asarray(bild), np.asarray(bild.convert("L"))
    summe = np.cumsum((grau > 150) & (grau < 240), axis=1, dtype=np.int32)
    lang = summe[:, BREITE - 10:] - summe[:, :-(BREITE - 10)] == BREITE - 10
    ecken = []
    for y in np.flatnonzero(lang.any(axis=1)):
        x = int(lang[y].argmax()) + 1
        if y + ZEILEN[1] > bild.height or any(abs(x - a) < 20 and y - b < 6 for a, b in ecken):
            continue
        if grau[y, x + 20:x + 500].std() > 12 or grau[y + 6:y + 12, x + 300:x + 500].mean() > 110:
            continue  # ein heller Himmel ist nicht so gleichmäßig und hört nicht nach zwei Pixeln auf
        if min(grau[y + 60:y + ZEILEN[1], s - 2:s + 4].max(axis=1).min() for s in (x, x + BREITE - 2)) < 140:
            continue  # links und rechts gehört auch ein Rand hin
        r, g, _ = farben[y + 12:y + 80, x + 6:x + 14].mean(axis=(0, 1))
        if r > 40 and r > 1.6 * g:
            ecken.append((x, int(y)))
    return ecken


def zeilen_finden(bild, x, y):
    """[(Mitte der Zeile, ob es ein Nachteil ist)]"""
    r, g, _ = np.moveaxis(np.asarray(bild.crop((x + PFEIL[0], y + ZEILEN[0], x + PFEIL[1], y + ZEILEN[1])), np.int16), 2, 0)
    grün, rot = ((a - b > 45).sum(axis=1) > 2 for a, b in ((g, r), (r, g)))
    zeilen, stelle = [], None
    for i, da in enumerate([*(grün | rot), False]):
        if da and stelle is None:
            stelle = i
        elif not da and stelle is not None and not (i < len(grün) - 3 and (grün | rot)[i:i + 3].any()):  # der Pfeil hat zwei Spitzen
            if zeilen and y + ZEILEN[0] + stelle - zeilen[-1][0] > 50:
                break  # darunter kommt nichts mehr von den Werten
            if i - stelle >= 8:
                zeilen.append((y + ZEILEN[0] + (stelle + i) // 2, bool(rot[stelle:i].sum() > grün[stelle:i].sum())))
            stelle = None
    return zeilen[:4]


def ist_schwach(bild):
    """Ob der Wert blau oder lila geschrieben ist, also ein kleiner Wurf."""
    farben = np.asarray(bild, np.int16)
    text = farben[farben.max(axis=2) > 170]
    if not len(text):
        return False
    r, g, b = text.mean(axis=0)
    return bool(b > r + 15 and b > g + 15)


def bewerten(werte, tipps):
    """(Urteil, Tipp, [Urteil je Wert]). werte: [(Name oder None, Nachteil, schwach)]. Von mehreren Tipps gilt der, zu dem das Modul am besten passt."""
    beste = None
    for tipp in tipps:
        punkte, einzeln = 0, []
        for name, nachteil, schwach in werte:
            stufe = next((s for s in ("gut", "mittel", "egal") if name in tipp[s]), None)
            if nachteil:
                punkte -= {"gut": 2, "mittel": 1}.get(stufe, 0)
                einzeln.append({"gut": "minus_schlecht", "mittel": "minus_schlecht", "egal": "minus_egal"}.get(stufe, "minus_offen"))
            else:
                punkte += {"gut": 2, "mittel": 1}.get(stufe, 0) * (0.7 if schwach else 1)
                einzeln.append(stufe + "_schwach" * schwach if stufe in ("gut", "mittel") else "schlecht" if stufe else "offen")
        if beste is None or punkte > beste[0]:
            beste = punkte, tipp, einzeln
    punkte, tipp, einzeln = beste
    return "gut" if punkte >= 3 else "mittel" if punkte >= 1.4 else "schlecht", tipp, einzeln


class Rat:
    def __init__(self, figuren):
        self.figuren, self.namen, self.gelesen = figuren, {}, (None, None)
        for m in wissen.modulliste():
            if m["klasse"] == "Nachfahre" and m["helden"] and not any(m["text"]):
                self.namen |= {n.casefold(): m["helden"][0].removeprefix("Ultimate-") for n in (m["de"], m["name"])}

    def lesen(self, bild, ocr):
        """[(x, y, Descendant, [(Mitte der Zeile, Wert, Nachteil, schwach)])] für jedes offene Infofenster eines Ancestors-Moduls."""
        fenster = [(x, y, zeilen) for x, y in fenster_finden(bild) if (zeilen := zeilen_finden(bild, x, y))]
        if not fenster:
            return []
        felder = []
        for x, y, zeilen in fenster:
            felder += [bild.crop((x + NAME[0], y + NAME[1], x + NAME[2], y + NAME[3])),
                       *(bild.crop((x + 43, mitte - 14, x + 335, mitte + 14)) for mitte, _ in zeilen)]
        blatt = Image.new("RGB", (380, 60 * len(felder)), "black")
        for i, feld in enumerate(felder):
            blatt.paste(feld, (20, 60 * i + 14))
        abdruck = blatt.tobytes()
        if abdruck != self.gelesen[0]:
            texte = [""] * len(felder)
            for z in sorted(ocr.lesen(blatt.resize((760, 120 * len(felder)), Image.BICUBIC)), key=lambda z: z["links"]):
                i = min(len(felder) - 1, int((z["oben"] + z["unten"]) / 2 // 120))
                texte[i] = f"{texte[i]} {z['text']}".strip()
            self.gelesen = abdruck, texte
        texte, da, i = self.gelesen[1], [], 0
        for x, y, zeilen in fenster:
            if name := difflib.get_close_matches(texte[i].casefold(), self.namen, 1, 0.8):
                da.append((x, y, self.namen[name[0]], [(mitte, wert_erkennen(texte[i + 1 + n]), nachteil, ist_schwach(felder[i + 1 + n]))
                                                      for n, (mitte, nachteil) in enumerate(zeilen)]))
            i += 1 + len(zeilen)
        return da

    def schilder(self, da, module, text, sprache, maus=None):
        """Was neben die Infofenster gehört: [(x, y, Breite, Höhe, [Zeilen], Farbe)]. module: die des Builds, text: App.text, maus: x im Bild."""
        farbe = {"gut": "#3ee08f", "mittel": "#ffc83d", "schlecht": "#ff7b6b", "minus": "#ffc83d", "offen": "#aab7bd"}
        schilder, breite = [], SPALTE
        for x, y, held, zeilen in da:
            rechts, links = x + BREITE + ABSTAND, x - ABSTAND - breite
            seiten = [links, rechts] if maus is not None and maus > x + BREITE / 2 else [rechts, links]
            frei = [s for s in seiten if s >= 0 and s + breite <= 1920 and not any(a < s + breite and s < a + BREITE for a, *_ in da)]
            tipps = self.figuren.get(held, [])
            genau = [t for t in tipps if t["modul"] in module]
            if not tipps:
                kopf, einzeln, art = [text("anc_ohne"), held], [], "offen"
            else:
                art, tipp, einzeln = bewerten([z[1:] for z in zeilen], genau or tipps)
                kopf = [text("ancestors_" + art) if art != "schlecht" else text("anc_schlecht"),
                        text("anc_für", build=tipp["titel"][sprache != "Deutsch"] if genau or art != "schlecht" else held)]
            if frei:
                schilder.append((frei[0], y, breite, 58, kopf, farbe[art]))
                schilder += [(frei[0], mitte - 15, breite, 30, [text("anc_" + e)],
                              farbe[{"minus_egal": "gut", "minus_schlecht": "schlecht", "minus_offen": "offen"}.get(e) or e.split("_")[0]])
                             for (mitte, *_), e in zip(zeilen, einzeln)]
            else:  # kein Platz daneben: unten ins Fenster, dort liest die App nichts
                schilder.append((x + BREITE - breite - 20, y + ZEILEN[1] + 10, breite, 58, kopf, farbe[art]))
        return schilder
