"""Neue Versionen der App: nachsehen, laden, prüfen, einspielen. Beim Spielen läuft das gebremst und ohne Fenster."""
import ctypes
import hashlib
import json
import logging
import os
import subprocess
import time
import urllib.request

import wissen

try:  # bauen.py legt die Adresse in die fertige App. Im Quelltext steht sie nicht, von dort gestartet gibt es keine Updates
    from adresse import ADRESSE
except ImportError:
    ADRESSE = ""

ORDNER = wissen.DATEN / "update"
# Der öffentliche Teil des Schlüssels. Eingespielt wird nur, was mit dem geheimen Teil unterschrieben ist
SCHLÜSSEL = bytes.fromhex("3a734105de8820440a4c62345be7d6537371fd24fc3b5843d49b94514abc8989"
                           "24da2129745ca954874f47c1c6036da8857f15c8fd830dd88a8098182cd907c5")
TEMPO_IM_SPIEL = 500_000  # Bytes je Sekunde: Das Spiel behält die Leitung


def echt(daten, unterschrift, schlüssel=SCHLÜSSEL):
    """Ob daten mit dem geheimen Schlüssel unterschrieben sind (ECDSA P-256, Windows rechnet nach)."""
    bcrypt, anbieter, key = ctypes.windll.bcrypt, ctypes.c_void_p(), ctypes.c_void_p()
    form, summe = b"ECS1" + (32).to_bytes(4, "little") + schlüssel, hashlib.sha256(daten).digest()
    try:
        return (bcrypt.BCryptOpenAlgorithmProvider(ctypes.byref(anbieter), "ECDSA_P256", None, 0) == 0
                and bcrypt.BCryptImportKeyPair(anbieter, None, "ECCPUBLICBLOB", ctypes.byref(key), form, len(form), 0) == 0
                and bcrypt.BCryptVerifySignature(key, None, summe, len(summe), unterschrift, len(unterschrift), 0) == 0)
    finally:
        if key:
            bcrypt.BCryptDestroyKey(key)
        if anbieter:
            bcrypt.BCryptCloseAlgorithmProvider(anbieter, 0)


def laden(adresse, ziel, größe, summe, melden=lambda da: None, gebremst=lambda: False):
    """Lädt eine Datei. An ihrem Platz steht sie erst, wenn Größe und Prüfsumme stimmen.
    shortcut: fängt nach einem Abbruch von vorn an, fortsetzen erst, wenn jemand mit langsamer Leitung nie fertig wird."""
    ziel.parent.mkdir(parents=True, exist_ok=True)
    teil, da, gemeldet, gelesen = ziel.with_name(f"{ziel.name}.teil"), 0, 0, hashlib.sha256()
    with urllib.request.urlopen(adresse, timeout=30) as quelle, teil.open("wb") as datei:
        while da <= größe and (block := quelle.read(65536)):
            datei.write(block)
            gelesen.update(block)
            da += len(block)
            if da - gemeldet >= größe / 50:
                melden(gemeldet := da)
            if gebremst():
                time.sleep(len(block) / TEMPO_IM_SPIEL)
    if da != größe or gelesen.hexdigest() != summe:
        teil.unlink()
        raise ValueError(f"{ziel.name} kam unvollständig oder verändert an")
    teil.replace(ziel)


def nummer(version):
    return tuple(map(int, version.split(".")))


def nachsehen(ab):
    """Die neueste Version auf dem Server ({version, größe, sha256}), wenn sie neuer ist als ab."""
    with urllib.request.urlopen(f"{ADRESSE}/version.json", timeout=15) as antwort:
        brief = json.loads(antwort.read(10_000))
    if not echt(brief["daten"].encode("utf-8"), bytes.fromhex(brief["unterschrift"])):
        raise ValueError("Die Unterschrift der neuen Version stimmt nicht")
    neu = json.loads(brief["daten"])
    return neu if nummer(neu["version"]) > nummer(ab) else None


def aufräumen(behalten=None):
    for datei in ORDNER.glob("*"):
        if datei != behalten:
            try:
                datei.unlink()
            except OSError:  # der Installer beendet sich gerade erst: beim nächsten Mal
                pass


def holen(neu, melden=lambda da: None, gebremst=lambda: False):
    """Der geprüfte Installer. Einen, der schon da ist, lädt sie nicht noch einmal."""
    ziel = ORDNER / f"TFD-Assistant-{neu['version']}.exe"
    if not ziel.exists() or hashlib.sha256(ziel.read_bytes()).hexdigest() != neu["sha256"]:
        laden(f"{ADRESSE}/{ziel.name}", ziel, neu["größe"], neu["sha256"], melden, gebremst)
    aufräumen(behalten=ziel)
    return ziel


def nachholen(version):
    """Nach einem Absturz: Vielleicht behebt ihn schon eine neue Version. Die App selbst käme nicht mehr dazu, sie zu laden."""
    try:
        if ADRESSE and (neu := nachsehen(version)):
            return holen(neu)
    except Exception:
        logging.exception("Update nach einem Absturz")


def einspielen(installer, neustart):
    """Startet den Installer unsichtbar. Er wartet, bis die App zu ist, und öffnet sie auf Wunsch wieder."""
    ctypes.windll.kernel32.SetDllDirectoryW(None)  # sonst erbt er den Programmordner von PyInstaller und hält ihn selbst fest
    subprocess.Popen([installer, "/S", *["/NEUSTART"] * neustart], cwd=ORDNER, env=os.environ | {"PYINSTALLER_RESET_ENVIRONMENT": "1"},
                     creationflags=0 if neustart else subprocess.BELOW_NORMAL_PRIORITY_CLASS)  # das Spiel kann noch laufen
