"""Das Overlay über The First Descendant: Text oben links und Rahmen um die Karten. Es zeigt nur an und steuert nie das Spiel."""
import ctypes
import time

import win32con
import win32gui
from PIL import Image, ImageDraw, ImageFont, ImageTk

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


def overlay_bild(text, f):
    """Zeichnet den Text im Design von fenster.html. f = Skalierung des Bildschirms."""
    p = lambda wert: round(wert * f * 3)  # dreifach groß gezeichnet und verkleinert, das glättet die Kanten
    schrift = ImageFont.truetype("bahnschrift.ttf", p(19))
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
        ("bahnschrift.ttf", 22), ("bahnschrift.ttf", 17), ("seguisym.ttf", 22)))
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


class Overlay:
    """Textfenster oben links und Rahmen um Stellen im Spiel. Beide lassen Klicks durch und nehmen nie den Fokus."""

    def __init__(self):
        import tkinter as tk
        self.tk, self.ende = tk.Tk(), 0
        self.rahmen = tk.Toplevel(self.tk)
        self.schilder = {}
        for fenster in (self.tk, self.rahmen):
            fenster.overrideredirect(True)
            fenster.attributes("-topmost", True, "-alpha", 0.93)
            self.schilder[fenster] = tk.Label(fenster, bd=0, bg=LEER if fenster is self.rahmen else "#0b1013")
            self.schilder[fenster].pack()
            fenster.update()
            kennung = win32gui.GetAncestor(fenster.winfo_id(), win32con.GA_ROOT)
            stil = win32gui.GetWindowLong(kennung, win32con.GWL_EXSTYLE)
            win32gui.SetWindowLong(kennung, win32con.GWL_EXSTYLE, stil | win32con.WS_EX_LAYERED
                                   | win32con.WS_EX_TRANSPARENT | win32con.WS_EX_NOACTIVATE)
            if fenster is self.tk:  # runde Ecken (Win 11)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(kennung, 33, ctypes.byref(ctypes.c_int(2)), 4)
            fenster.withdraw()
        self.rahmen.attributes("-transparentcolor", LEER)

    def öffnen(self, fenster, bild, x, y, sekunden):
        self.weg()
        fenster.bild = ImageTk.PhotoImage(bild, master=self.tk)  # tkinter hält selbst keinen Verweis
        self.schilder[fenster].config(image=fenster.bild)
        fenster.geometry(f"+{x}+{y}")
        fenster.deiconify()
        self.ende = time.monotonic() + sekunden

    def zeigen(self, text):
        x, y = (spielfenster() or (0, 0))[:2]  # auf dem Bildschirm, auf dem das Spiel läuft
        self.öffnen(self.tk, overlay_bild(text, self.tk.winfo_fpixels("1i") / 96), x + 20, y + 20, 12)

    def umrahmen(self, marken, f):
        """marken: (Bereich in Bildschirmpixeln, Text, Farbe), f: Bildhöhe des Spiels / 1080."""
        self.öffnen(self.rahmen, *rahmen_bild(marken, f), 2)

    def weg(self):
        self.tk.withdraw()
        self.rahmen.withdraw()
        self.ende = 0

    def pflegen(self):
        if self.ende and time.monotonic() > self.ende:
            self.weg()
        self.tk.update()
