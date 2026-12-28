"""Das Overlay über The First Descendant: Text oben links und Rahmen um die Karten. Es zeigt nur an und steuert nie das Spiel."""
import ctypes
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageTk

if sys.platform == "win32":
    import win32con
    import win32gui
    SCHRIFT, ZEICHEN = "bahnschrift.ttf", "seguisym.ttf"
else:
    import linux
    SCHRIFT, ZEICHEN = (str(Path(__file__).parent / "schriften" / name) for name in ("Barlow-600.woff2", "Zeichen.ttf"))

DUNKEL = "#10141f"
LEER = "#ff00fe"  # Farbe, die im Rahmenfenster durchsichtig ist


def spielfenster():
    """Bildausschnitt des Spiels, aber nur, wenn es im Vordergrund ist (sonst nie ein Foto)."""
    fenster = win32gui.GetForegroundWindow()
    try:
        if win32gui.GetClassName(fenster) != "UnrealWindow":
            return None
        if win32gui.GetWindowText(fenster).strip() != "The First Descendant":
            return None
        _, _, breite, höhe = win32gui.GetClientRect(fenster)
        x, y = win32gui.ClientToScreen(fenster, (0, 0))
    except win32gui.error:  # beim Fensterwechsel ist kurz keins vorn, oder es wurde gerade geschlossen
        return None
    return (x, y, x + breite, y + höhe) if breite and höhe else None


if sys.platform != "win32":
    spielfenster = linux.spielfenster


def overlay_bild(text, f):
    """Zeichnet den Text im Design von fenster.html. f = Skalierung des Bildschirms."""
    p = lambda wert: round(wert * f * 3)  # dreifach groß gezeichnet und verkleinert, das glättet die Kanten
    schrift = ImageFont.truetype(SCHRIFT, p(19))
    zeilen = [""]
    for wort in text.split():
        probe = f"{zeilen[-1]} {wort}".strip()
        if zeilen[-1] and schrift.getlength(probe) > p(340):
            zeilen.append(wort)
        else:
            zeilen[-1] = probe
    breite, höhe = p(38) + round(max(map(schrift.getlength, zeilen))), p(28 + 25 * len(zeilen))
    bild = Image.new("RGB", (breite, höhe), "#0b1013")
    stift = ImageDraw.Draw(bild)
    for i, zeile in enumerate(zeilen):
        stift.text((p(18), höhe / 2 + p(25) * (i - (len(zeilen) - 1) / 2)), zeile, "#e9f1f3", schrift, "lm")
    return bild.resize((breite // 3, höhe // 3), Image.LANCZOS)


def rahmen_bild(marken, f):
    """(Bild, links, oben) mit einem Rahmen samt Schild je (Bereich, "Symbol Rat" oder "Symbol Rat\\nGrund", Farbe).

    LEER wird im Fenster durchsichtig. Der dunkle Rand hält die Farben auch auf Schnee lesbar.
    """
    p = lambda wert: round(wert * f)
    rand = p(2)
    # Schilder an Karten sitzen auf der Oberkante, denn darüber laufen Überschrift und Countdown.
    links, oben = round(min(m[0][0] for m in marken)) - rand, round(min(m[0][1] for m in marken)) - p(66)
    rechts, unten = (round(max(m[0][i] for m in marken)) + rand for i in (2, 3))
    bild = Image.new("RGB", (rechts - links, unten - oben), LEER)
    stift = ImageDraw.Draw(bild)
    groß, klein, zeichen = (ImageFont.truetype(datei, p(größe)) for datei, größe in (
        (SCHRIFT, 22), (SCHRIFT, 17), (ZEICHEN, 22)))
    for (x1, y1, x2, y2), text, farbe in marken:
        x1, x2, y1, y2 = round(x1) - links, round(x2) - links, round(y1) - oben, round(y2) - oben
        stift.rounded_rectangle((x1 - rand, y1 - rand, x2 - 1 + rand, y2 - 1 + rand), p(26), outline=DUNKEL,
                                width=p(6) + 2 * rand)
        stift.rounded_rectangle((x1, y1, x2 - 1, y2 - 1), p(24), outline=farbe, width=p(6))
        rat, _, grund = text.partition("\n")
        platz = x2 - x1 - p(28)  # nicht breiter als die Karte, sonst stoßen die Schilder aneinander
        if klein.getlength(grund) > platz:
            while klein.getlength(grund + "…") > platz:
                grund = grund[:-1]
            grund = grund.rstrip(" ,") + "…"
        symbol, _, rat = rat.partition(" ")  # Symbole helfen bei Rot-Grün-Schwäche
        vorn = zeichen.getlength(symbol) + p(8)
        mitte, breite = (x1 + x2) / 2, vorn + groß.getlength(rat)
        halb, hoch = max(breite, klein.getlength(grund)) / 2 + p(14), p(58 if grund else 36)
        kopf = y1 - p(14) if y2 - y1 > p(200) else y1 - p(6) - hoch  # über den kleinen Knöpfen ist Platz
        stift.rounded_rectangle((mitte - halb, kopf, mitte + halb, kopf + hoch), p(8), fill=farbe, outline=DUNKEL,
                                width=rand)
        stift.text((mitte - breite / 2, kopf + p(19)), symbol, DUNKEL, zeichen, "lm")
        stift.text((mitte - breite / 2 + vorn, kopf + p(19)), rat, DUNKEL, groß, "lm")
        stift.text((mitte, kopf + p(42)), grund, DUNKEL, klein, "mm")
    return bild, links, oben


def frage_bild(titel, antworten, f, gewählt=None):
    """Das Kärtchen nach einem Lauf. antworten: je (Symbol, Wort, Taste, Farbe). gewählt: welche davon gerade gedrückt wurde."""
    p = lambda wert: round(wert * f * 3)  # dreifach groß gezeichnet und verkleinert, das glättet die Kanten
    bild = Image.new("RGB", (p(300), p(138)), "#0b1013")
    stift = ImageDraw.Draw(bild)
    kopf, wort_, zeichen = (ImageFont.truetype(datei, p(größe)) for datei, größe in (
        (SCHRIFT, 20), (SCHRIFT, 19), (ZEICHEN, 32)))
    stift.rectangle((0, 0, p(4), bild.height), "#ffc83d")
    stift.text((p(20), p(24)), titel, "#e9f1f3", kopf, "lm")
    for i, (symbol, wort, taste, farbe) in enumerate(antworten):
        x, y, breite, hoch = p(20 + 134 * i), p(46), p(126), p(72)
        voll, schwach = i == gewählt, gewählt not in (None, i)
        schrift = DUNKEL if voll else "#4a5458" if schwach else "#e9f1f3"
        stift.rounded_rectangle((x, y, x + breite, y + hoch), p(10), fill=farbe if voll else "#182025",
                                outline="#273137" if schwach else farbe, width=p(2))
        stift.text((x + p(30), y + hoch / 2), symbol, DUNKEL if voll else "#4a5458" if schwach else farbe, zeichen, "mm")
        stift.text((x + p(58), y + p(22)), wort, schrift, wort_, "lm")
        stift.rounded_rectangle((x + p(58), y + p(36), x + p(58) + wort_.getlength(taste) + p(16), y + p(62)), p(5), outline=schrift, width=p(1.5))
        stift.text((x + p(66), y + p(49)), taste, schrift, wort_, "lm")
    return bild.resize((bild.width // 3, bild.height // 3), Image.LANCZOS)


class Overlay:
    """Textfenster oben links, Rahmen um Stellen im Spiel und eine Frage oben rechts. Alle lassen Klicks durch und nehmen nie den Fokus."""

    def __init__(self):
        import tkinter as tk
        self.tk, self.ende = tk.Tk(), 0
        self.rahmen = tk.Toplevel(self.tk)
        self.frage = tk.Toplevel(self.tk)
        self.frage_ende, self.frage_dauer = 0, 1  # wann die Frage geht und wie lange sie steht
        self.schilder = {}
        for fenster in (self.tk, self.rahmen, self.frage):
            fenster.overrideredirect(True)
            fenster.attributes("-topmost", True, "-alpha", 0.93)
            self.schilder[fenster] = tk.Label(fenster, bd=0, bg=LEER if fenster is self.rahmen else "#0b1013")
            if fenster is self.frage:
                self.schilder[fenster].place(x=0, y=0)  # so schneidet das Fenster das Bild ab, statt mitzuwachsen
            else:
                self.schilder[fenster].pack()
            if sys.platform != "win32":
                fenster.geometry("+-9999+-9999")  # sonst blitzt es beim Start kurz schwarz auf
            fenster.update()
            if sys.platform != "win32":
                linux.durchlässig(fenster)
                fenster.withdraw()
                continue
            kennung = win32gui.GetAncestor(fenster.winfo_id(), win32con.GA_ROOT)
            stil = win32gui.GetWindowLong(kennung, win32con.GWL_EXSTYLE)
            win32gui.SetWindowLong(kennung, win32con.GWL_EXSTYLE, stil | win32con.WS_EX_LAYERED
                                   | win32con.WS_EX_TRANSPARENT | win32con.WS_EX_NOACTIVATE)
            if fenster is self.tk:  # runde Ecken (Win 11)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(kennung, 33, ctypes.byref(ctypes.c_int(2)), 4)
            fenster.withdraw()
        if sys.platform == "win32":
            self.rahmen.attributes("-transparentcolor", LEER)

    def öffnen(self, fenster, bild, x, y, sekunden):
        if fenster is self.rahmen and fenster.winfo_viewable():
            self.tk.withdraw()  # nur das Bild tauschen: Zu und wieder auf würde bei jeder Änderung blinken
        else:
            self.weg()
        fenster.bild = ImageTk.PhotoImage(bild, master=self.tk)  # tkinter hält selbst keinen Verweis
        self.schilder[fenster].config(image=fenster.bild)
        fenster.geometry(f"+{x}+{y}")
        if sys.platform != "win32" and fenster is self.rahmen:
            linux.ausschneiden(fenster, bild, LEER)
        fenster.deiconify()
        if sys.platform != "win32":
            linux.nach_oben(fenster)
        self.ende = time.monotonic() + sekunden

    def zeigen(self, text):
        x, y = (spielfenster() or (0, 0))[:2]  # auf dem Bildschirm, auf dem das Spiel läuft
        self.öffnen(self.tk, overlay_bild(text, self.tk.winfo_fpixels("1i") / 96), x + 20, y + 20, 12)

    def umrahmen(self, marken, f):
        """marken: (Bereich in Bildschirmpixeln, Text, Farbe), f: Bildhöhe des Spiels / 1080."""
        self.öffnen(self.rahmen, *rahmen_bild(marken, f), 2)

    def einblenden(self, bild, x, y):
        """Ein fertiges Bild über dem Spiel. Wo es LEER ist, sieht man durch."""
        self.öffnen(self.rahmen, bild, x, y, 2)

    def fragen(self, titel, antworten, sekunden):
        """Lässt die Frage am rechten Rand des Spiels hereingleiten. Ein Balken zeigt, wie lange sie noch steht."""
        links, oben, rechts, _ = spielfenster() or (0, 0, self.tk.winfo_screenwidth(), 0)
        self.f = self.tk.winfo_fpixels("1i") / 96
        self.inhalt, self.ecke = (titel, antworten), (rechts, oben + round(20 * self.f))
        self.frage_malen(frage_bild(titel, antworten, self.f), 1)
        self.gleiten(0, 1)
        self.frage_dauer, self.frage_ende = sekunden, time.monotonic() + sekunden

    def beantwortet(self, welche):
        """Die gedrückte Antwort leuchtet kurz auf, dann gleitet die Frage hinaus."""
        if self.frage_ende:
            self.frage_malen(frage_bild(*self.inhalt, self.f, welche), 0)
            self.frage_dauer, self.frage_ende = 0, time.monotonic() + 1.2

    def frage_malen(self, bild, rest):
        self.karte = bild
        bild, dick = bild.copy(), round(4 * self.f)
        if bild.width * rest > dick:
            ImageDraw.Draw(bild).rectangle((dick, bild.height - dick, round(bild.width * rest), bild.height), "#ffc83d")
        self.frage.bild = ImageTk.PhotoImage(bild, master=self.tk)
        self.schilder[self.frage].config(image=self.frage.bild)

    def gleiten(self, von, nach, sekunden=0.35):
        """Nur über dem Spiel: Das Fenster wird am rechten Rand breiter, statt vom Bildschirm nebenan zu kommen."""
        beginn, (rechts, oben) = time.monotonic(), self.ecke
        self.frage.deiconify()
        if sys.platform != "win32":
            linux.nach_oben(self.frage)
        while (t := min(1, (time.monotonic() - beginn) / sekunden)) is not None:
            weit = von + (nach - von) * (1 - (1 - t) ** 3 if nach else t ** 3)  # kommt schnell an und bremst, geht umgekehrt
            breite = max(1, round(self.karte.width * weit))
            self.frage.geometry(f"{breite}x{self.karte.height}+{rechts - breite}+{oben}")
            self.tk.update()
            if t == 1:
                break
            time.sleep(0.008)

    def frage_weg(self):
        self.frage.withdraw()
        self.frage_ende = 0

    def weg(self):
        self.tk.withdraw()
        self.rahmen.withdraw()
        self.ende = 0

    def pflegen(self):
        if self.ende and time.monotonic() > self.ende:
            self.weg()
        if self.frage_ende and time.monotonic() > self.frage_ende:
            self.gleiten(1, 0)
            self.frage_weg()
        elif self.frage_ende and self.frage_dauer:
            self.frage_malen(self.karte, (self.frage_ende - time.monotonic()) / self.frage_dauer)
        self.tk.update()
