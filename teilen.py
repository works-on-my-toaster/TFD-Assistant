"""Läufe freiwillig mit dem Server der App teilen. Dazu die Frage, wie viele Leute die App gerade offen haben.
Beides gibt es nur in der fertigen App: Aus dem Quelltext gestartet kennt sie keinen Server."""
import hashlib
import http.client
import json
import re
import secrets
import ssl
import time
from urllib.parse import urlsplit

import update
import wissen

try:  # wie die Adresse in update.py: bauen.py legt beides in die fertige App
    from adresse import ZERTIFIKAT
except ImportError:
    ZERTIFIKAT = ""

GETEILT = wissen.DATEN / "geteilt.json"  # die eigene Kennung und die Nummern der Einträge, die auf dem Server stehen
AKTIV = wissen.DATEN / "aktiv.txt"  # die Zahl vom letzten Start
START = secrets.token_hex(16)  # damit zählt diese App als aktiv, und sie verrät die Kennung nicht
MERKEN = 180  # Sekunden: etwas länger, als der Server eine geschlossene App noch mitzählt
NEUE, ALTE = 50, 200  # so viele Einträge gehen höchstens in ein Paket


def möglich():
    return bool(update.ADRESSE and ZERTIFIKAT)


def vertrauen():
    """Es gilt nur der Server mit genau unserem Zertifikat. Unter welcher Adresse er steht, ist egal."""
    regeln = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    regeln.check_hostname = False
    regeln.load_verify_locations(cadata=ZERTIFIKAT)
    return regeln


def fragen(pfad, daten=None):
    """Eine verschlüsselte Anfrage an den Server."""
    leitung = http.client.HTTPSConnection(urlsplit(update.ADRESSE).netloc, timeout=20, context=vertrauen())
    try:
        leitung.request("GET" if daten is None else "POST", pfad, daten and json.dumps(daten).encode("utf-8"))
        antwort = leitung.getresponse()
        if antwort.status != 200:
            raise OSError(f"Antwort {antwort.status}")
        return json.loads(antwort.read(10_000))
    finally:
        leitung.close()


def _zählnummer():
    """Wer die App schließt und gleich wieder öffnet, behält seine Zahl und zählt nur einmal. Später gibt es eine neue."""
    global START
    try:
        alt = AKTIV.read_bytes().decode("ascii")
        if abs(time.time() - AKTIV.stat().st_mtime) < MERKEN and re.fullmatch("[0-9a-f]{32}", alt):
            START = alt
    except (OSError, ValueError):
        pass
    try:
        wissen.schreiben(AKTIV, START.encode("ascii"))
    except OSError:  # gezählt wird auch ohne die Datei
        pass
    return START


def aktive():
    """Wie viele Leute die App gerade offen haben, diese hier mitgezählt."""
    return int(fragen(f"/aktiv/{_zählnummer()}")["aktiv"])


def _lesen():
    """(Kennung, Nummern der Einträge auf dem Server). Ohne lesbare Datei fängt alles mit einer neuen Kennung an."""
    try:
        stand = json.loads(GETEILT.read_bytes())
        if re.fullmatch("[0-9a-f]{32}", stand["id"]):
            return stand["id"], set(stand["dort"])
    except (FileNotFoundError, ValueError, TypeError, KeyError):
        pass
    return secrets.token_hex(16), set()


def _schreiben(kennung, dort):
    wissen.schreiben(GETEILT, json.dumps({"id": kennung, "dort": sorted(dort)}).encode("utf-8"))


def anzahl():
    """Wie viele Einträge auf dem Server stehen. None, solange diese App noch nie etwas geteilt hat."""
    return len(_lesen()[1]) if GETEILT.exists() else None


def _nummer(kennung, eintrag):
    """Unter dieser Nummer steht ein Eintrag auf dem Server. Ändert er sich hier, bekommt er dort eine neue."""
    return hashlib.sha256((kennung + json.dumps(eintrag, sort_keys=True)).encode("utf-8")).hexdigest()[:32]


def _sauber(name):
    """So nimmt der Server Namen an. Zeichen, die nur ein Lesefehler sein können, fallen weg."""
    return re.sub(r"[^\w '’().,:&+%/-]|_|^\W+", "", " ".join(name.split()))[:60].strip()


def _sendung(e, übersetzen):
    """Was von einem Eintrag auf den Server geht. Uhrzeit, Video und alles, was hier nicht steht, bleibt auf dem PC."""
    def namen(liste):
        return [n for n in (_sauber(übersetzen(n)) for n in liste) if n]

    aufnahme, loadout = "dauer" in e, e.get("loadout")
    return {"art": "schaden" if aufnahme else "lauf", "tag": e["zeit"][:10], "held": e["held"], "waffe": e.get("waffe"),
            "stil": e["build"], "modus": e.get("modus", "Trials"), "gut": e.get("gut"), "dauer": e.get("dauer"), "schaden": e.get("schaden"),
            "karten": [[s, n] for s, k in e["karten"] for n in namen([k])] if aufnahme else namen(e["karten"]),
            "loadout": loadout and {"module": namen(loadout["module"]), "waffen": [
                w and {"name": _sauber(w["name"]), "module": namen(w["module"])} for w in loadout["waffen"]]}}


def abgleichen(einträge, version, übersetzen, weiter=lambda: True):
    """Bringt den Server auf den Stand dieser Einträge: Neue kommen dazu, gelöschte und geänderte weg.
    weiter() sagt vor jedem Paket, ob das Teilen noch an ist. Ohne Datum lässt sich ein Eintrag nicht einordnen, er bleibt hier."""
    kennung, dort = _lesen()
    hier = {_nummer(kennung, e): e for e in einträge if re.match(r"\d{4}-\d\d-\d\d", str(e.get("zeit")))}
    neu, weg = [n for n in hier if n not in dort], sorted(dort - hier.keys())
    while (neu or weg) and weiter():
        _schreiben(kennung, dort)  # vor dem ersten Paket: Sonst wüsste nach einem Absturz niemand mehr, wessen Läufe dort stehen
        paket, neu, fort, weg = neu[:NEUE], neu[NEUE:], weg[:ALTE], weg[ALTE:]
        fragen("/laeufe", {"id": kennung, "app": version, "weg": fort,
                           "neu": [{"schlüssel": n} | _sendung(hier[n], übersetzen) for n in paket]})
        dort = dort - set(fort) | set(paket)
        _schreiben(kennung, dort)


def löschen(version):
    """Löscht alles, was unter dieser Kennung auf dem Server steht, und danach die Kennung selbst."""
    if GETEILT.exists():
        fragen("/laeufe", {"id": _lesen()[0], "app": version, "neu": [], "weg": "alles"})
        GETEILT.unlink()
