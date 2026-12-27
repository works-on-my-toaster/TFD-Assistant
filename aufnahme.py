"""Nimmt nur das Spielfenster auf (ffmpeg) und liest danach den Gesamtschaden vom Ergebnisbildschirm ab."""
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

from PIL import Image, ImageOps

if sys.platform == "win32":
    import win32gui
else:
    import linux

LÄNGSTENS = 2 * 3600  # Sekunden, falls das Beenden vergessen wird
SCHLUSS = 180  # so viele Sekunden vor dem Ende sucht die App den Ergebnisbildschirm
SCHADEN = re.compile(r"(?:\b(?:total|overall)\s+(?:damage|dmg)\b|\bdamage\s+dealt\b|\bgesamt\w*schaden\b|\bverursachter\s+schaden\b)(?!\s+(?:taken|received|reduc|erlitten))",
                     re.IGNORECASE)
ZAHL = re.compile(r"(?<![\d.,])(?:(\d{1,3}(?:[.,\s]\d{3})+|\d{4,})(?![\d.,%])|(\d+(?:[.,]\d+)?)\s*([KMB])\b)")


def spiel_suchen():
    """Fenster des Spiels, auch wenn gerade die App vorn ist."""
    gefunden = []

    def prüfen(fenster, _):
        try:
            if (win32gui.GetClassName(fenster) == "UnrealWindow" and win32gui.IsWindowVisible(fenster)
                    and win32gui.GetWindowText(fenster).strip() == "The First Descendant"):
                gefunden.append(fenster)
        except win32gui.error:  # wurde gerade geschlossen
            pass

    win32gui.EnumWindows(prüfen, None)
    return gefunden[0] if gefunden else None


if sys.platform != "win32":
    spiel_suchen = linux.spiel_suchen


class Aufnahme:
    def __init__(self, fenster, pfad):
        pfad.parent.mkdir(exist_ok=True)
        self.pfad, self.beginn, self.karten = pfad, time.time(), []  # karten: [Sekunde, Name]
        self.fehler, self.grund = tempfile.TemporaryFile(), ""  # grund: warum nichts aufgenommen wurde
        # shortcut: unter Windows nur AMD-Grafikkarten (h264_amf), andere brauchen einen anderen Encoder
        quelle = linux.aufnahme_befehl(fenster) if sys.platform != "win32" else [
            "-filter_complex", f"gfxcapture=hwnd={fenster}:capture_cursor=0:max_framerate=30:width=-2:height=-2,hwdownload,format=bgra", "-c:v", "h264_amf"]
        self.prozess = subprocess.Popen(
            [shutil.which("ffmpeg") or "ffmpeg", "-loglevel", "error", "-y", *quelle, "-b:v", "6M", "-g", "30", "-t", str(LÄNGSTENS), str(pfad)],
            stdin=subprocess.PIPE, stderr=self.fehler, creationflags=subprocess.CREATE_NO_WINDOW)

    def läuft(self):
        return self.prozess.poll() is None

    def stoppen(self):
        """Beendet das Video sauber. False, wenn nichts aufgenommen wurde."""
        try:
            self.prozess.communicate(b"q", timeout=8)
        except (OSError, ValueError, subprocess.TimeoutExpired):  # schon zu Ende, oder ffmpeg hängt
            self.prozess.kill()
            self.prozess.wait()
        if self.pfad.exists() and self.pfad.stat().st_size > 10_000:
            return True
        self.pfad.unlink(missing_ok=True)
        self.fehler.seek(0)
        meldung = self.fehler.read().decode("utf-8", "replace").strip()
        self.grund = (meldung.splitlines() or [""])[0][:160]
        (self.pfad.parent / "letzter_fehler.txt").write_text(meldung, encoding="utf-8")
        return False


def zahlen(text, nur_kurz=False):
    """Alle großen Zahlen im Text: "1,234,567", "1.234.567", "1.24B". nur_kurz: nur die mit Buchstabe."""
    return [int(re.sub(r"\D", "", ganz)) if ganz
            else round(float(kurz.replace(",", ".")) * {"K": 1e3, "M": 1e6, "B": 1e9}[einheit])
            for ganz, kurz, einheit in ZAHL.findall(text) if kurz or not nur_kurz]


def abschnitte(maske, lücke):
    """(links, rechts) je zusammenhängendem Stück, getrennt durch mehr als lücke leere Spalten."""
    stücke = []
    for x in range(maske.width):
        if maske.crop((x, 0, x + 1, maske.height)).getbbox():
            if stücke and x - stücke[-1][1] <= lücke:
                stücke[-1][1] = x + 1
            else:
                stücke.append([x, x + 1])
    return stücke


def zahlen_im_bild(bild, ocr):
    """Große Zahlen in einem Streifen. Windows übergeht "1,234,567", wenn es allein steht, darum ohne die Kommas lesen."""
    maske = ImageOps.autocontrast(bild.convert("L")).point(lambda v: 255 if v > 150 else 0)
    gedreht = maske.transpose(Image.Transpose.ROTATE_90)  # Zeilen werden zu Spalten, von oben nach unten
    for oben, unten in abschnitte(gedreht, 1):
        hoch, gefunden = unten - oben, []
        if hoch < 8:
            continue
        zeile, farbig = maske.crop((0, oben, maske.width, unten)), bild.convert("RGB").crop((0, oben, bild.width, unten))
        for links, rechts in abschnitte(zeile, hoch * 0.7):
            if links == 0 or rechts == zeile.width:
                continue  # am Rand abgeschnitten
            wort = zeile.crop((links, 0, rechts, hoch))
            teile = [(a, b, wort.crop((a, 0, b, hoch)).getbbox()) for a, b in abschnitte(wort, 0)]
            ziffern = [(a, b) for a, b, kasten in teile if kasten[3] - kasten[1] > hoch * 0.55]
            if any(kasten[3] - kasten[1] <= hoch * 0.55 and kasten[1] < hoch * 0.55 for _, _, kasten in teile):
                continue  # Kommas liegen unten. Höher steht der Doppelpunkt einer Zeit
            if not 4 <= len(ziffern) <= 15:
                continue
            neu, x = Image.new("RGB", (sum(b - a for a, b in ziffern) + hoch * (len(ziffern) + 2), hoch + 20), farbig.getpixel((0, 0))), 10
            for a, b in ziffern:
                neu.paste(farbig.crop((links + a - 1, 0, links + b + 1, hoch)), (x, 10))
                x += b - a + 2 + round(hoch * 0.15)
            grau = ImageOps.autocontrast(neu.convert("L"))
            fassungen = (neu.resize((neu.width * 2, neu.height * 2)), neu.resize((neu.width * 3, neu.height * 3)),
                         ImageOps.invert(grau.resize((neu.width * 3, neu.height * 3), Image.BICUBIC).point(lambda v: 255 if v > 150 else 0)))
            gelesen = {re.sub(r"\s", "", "".join(z["text"] for z in sorted(ocr.lesen(f), key=lambda z: z["links"]))) for f in fassungen}
            text = gelesen.pop()
            if not gelesen and text.isdecimal() and len(text) == len(ziffern):  # alle Fassungen gleich, keine Ziffer verloren
                gefunden.append(int(text))
        if gefunden:
            return gefunden
    return []


def bild_lesen(bild, ocr):
    """Schaden in einem Bild. Vor unruhigem Hintergrund findet Windows die Beschriftung nur, wenn allein die helle Schrift bleibt."""
    bild = bild.convert("RGB")
    schaden = schaden_lesen(ocr.lesen(bild), bild, ocr)
    if schaden is None:
        hell = bild.convert("L").point(lambda v: 255 if v > 165 else 0).convert("RGB")
        schaden = schaden_lesen(ocr.lesen(hell), bild, ocr)
    return schaden


def schaden_lesen(zeilen, bild=None, ocr=None):
    """Die Zahl neben oder direkt unter "Total Damage". None, wenn sie fehlt oder mehrere in Frage kommen."""
    # Von "98,765,432" liest Windows manchmal nur "765,432". Ausgeschriebene Zahlen gelten darum nur aus dem Bild.
    lies, gefunden = lambda text: zahlen(text, nur_kurz=bild is not None), set()
    # "DPS 1.2M" daneben oder darunter ist ein anderer Wert: Dort gilt nur eine Zahl ohne eigenes Wort.
    allein = [a for a in zeilen if not re.search(r"[^\W\d_]{2}", a["text"])]
    zeiten = {int(t.replace(":", "")) for a in zeilen for t in re.findall(r"\d+(?::\d\d)+", a["text"])}  # "12:34" ist kein Schaden

    def im_bild(*bereich):
        links, oben, rechts, unten = (max(0, round(wert)) for wert in bereich)
        streifen = bild.crop((links, oben, min(rechts, bild.width), min(unten, bild.height)))
        return min(streifen.size) > 8 and zahlen_im_bild(streifen, ocr) or []
    for z in zeilen:
        treffer = SCHADEN.search(z["text"])
        if not treffer:
            continue
        hoch, mitte = z["unten"] - z["oben"], (z["oben"] + z["unten"]) / 2
        # Im Bild ab der Beschriftung suchen, weil die Zahl zur selben Textzeile gehören kann.
        hier = lies(z["text"][treffer.end():]) or bild and im_bild(
            z["links"] - hoch, z["oben"] - hoch * 0.4, z["rechts"] + 25 * hoch, z["unten"] + hoch * 0.4) or [
            n for a in allein if a is not z and a["oben"] < mitte < a["unten"] and a["links"] >= z["rechts"]
            for n in lies(a["text"])] or [
            n for a in allein if 0 <= a["oben"] - z["unten"] + hoch / 2 < 3 * hoch
            and a["links"] < z["rechts"] and a["rechts"] > z["links"] for n in lies(a["text"])] or bild and im_bild(
            z["links"] - 4 * hoch, z["unten"] + hoch * 0.2, z["rechts"] + 4 * hoch, z["unten"] + 3 * hoch) or []
        gefunden |= set(hier) - zeiten
    return gefunden.pop() if len(gefunden) == 1 else None


def auswerten(pfad, ocr):
    """Gesamtschaden aus dem Ende des Videos. Er gilt erst, wenn zwei Bilder dieselbe Zahl zeigen."""
    with tempfile.TemporaryDirectory() as ordner:
        subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-loglevel", "quiet", "-sseof", f"-{SCHLUSS}", "-i", str(pfad),
                        "-vf", "fps=1", "-q:v", "2", str(Path(ordner) / "%04d.jpg")],
                       stdin=subprocess.DEVNULL, timeout=300,
                       creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)  # das nächste Spiel geht vor
        gelesen = Counter()
        for bild in sorted(Path(ordner).glob("*.jpg"), reverse=True):  # die Zahl zählt oft hoch: das Ende stimmt
            with Image.open(bild) as datei:
                schaden = bild_lesen(datei, ocr)
            gelesen[schaden] += 1
            if schaden is not None and gelesen[schaden] == 2:
                return schaden
    return None
