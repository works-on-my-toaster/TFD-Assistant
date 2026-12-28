"""Der Installer mit einer winzigen App. Was auch immer ihn stört: Danach ist die neue Version da oder unverändert die alte.

Legt für die Dauer der Tests eigene Einträge im Startmenü und unter „Apps“ an. Ohne NSIS werden sie übersprungen.
"""
import os
import shutil
import subprocess
import tempfile
import time
import unittest
import winreg
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import win32event

import bauen

LOKAL = Path(os.environ["LOCALAPPDATA"])
STARTMENÜ = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs"
try:
    NSIS = bauen.makensis()
except StopIteration:
    NSIS = None


def eintrag(name):
    """Die Version, die Windows unter „Apps“ zeigt."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{name}") as schlüssel:
            return winreg.QueryValueEx(schlüssel, "DisplayVersion")[0]
    except FileNotFoundError:
        return None


def inhalt(ordner):
    return {d.relative_to(ordner).as_posix(): d.read_text() for d in ordner.rglob("*") if d.is_file() and d.name != "Uninstall.exe"}


@unittest.skipUnless(NSIS, "NSIS fehlt")
class Installer(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.ordner = Path(ordner.name)

    def app(self, kennung):
        """Name, Programmordner und je ein Installer für Version 1.0 und 2.0. In jeder Datei der App steht ihre Version."""
        name = f"TFD Test {os.getpid()} {kennung}"
        for version in ("1.0", "2.0"):
            arbeit = self.ordner / kennung / version
            (arbeit / "app/_internal/tief").mkdir(parents=True)
            for datei in (f"{name}.exe", "_internal/a.txt", f"_internal/tief/nur in {version}.txt"):
                (arbeit / "app" / datei).write_text(version)
            bauen.installer(arbeit / "app", arbeit / "setup.exe", arbeit, version, name)
        self.addCleanup(shutil.rmtree, LOKAL / name, ignore_errors=True)
        self.addCleanup(self.entfernen, name)
        return name, LOKAL / "Programs" / name, *(self.ordner / kennung / v / "setup.exe" for v in ("1.0", "2.0"))

    def entfernen(self, name):
        einzeln = win32event.CreateMutex(None, False, "TFD Test Uninstall")  # NSIS vertauscht sonst gleichzeitige Deinstallationen
        win32event.WaitForSingleObject(einzeln, win32event.INFINITE)
        try:
            if eintrag(name):
                subprocess.run([LOKAL / "Programs" / name / "Uninstall.exe", "/S"], check=True)  # läuft in einer Kopie weiter
            for _ in range(300):
                rest = eintrag(name), (LOKAL / "Programs" / name).exists(), (STARTMENÜ / f"{name}.lnk").exists()
                if rest == (None, False, False):
                    break
                time.sleep(0.1)
            else:
                self.fail(f"Noch da: {rest}")
        finally:
            win32event.ReleaseMutex(einzeln)

    def test_störungen_beim_update(self):
        """Etwas hält eine Datei fest: die App, die noch zugeht, oder ein Virenscanner in den alten oder neuen Dateien."""
        def stören(kennung, ort):
            name, ordner, alt, neu = self.app(kennung)
            datei = ordner / ort.format(name)
            for dauerhaft in (False, True):
                subprocess.run([alt, "/S"], check=True)
                vorher = inhalt(ordner)
                datei.parent.mkdir(parents=True, exist_ok=True)
                datei.exists() or datei.write_text("Rest")
                with datei.open("rb"):
                    lauf = subprocess.Popen([neu, "/S"])
                    if dauerhaft:
                        self.assertEqual(lauf.wait(60), 2)
                    else:
                        time.sleep(2)
                        self.assertIsNone(lauf.poll())  # er wartet
                if dauerhaft:
                    self.assertEqual({d: v for d, v in inhalt(ordner).items() if not d.startswith("neu/")}, vorher)
                    lauf = subprocess.Popen([neu, "/S"])  # nichts hält ihn mehr auf
                self.assertEqual(lauf.wait(60), 0)
                self.assertEqual(inhalt(ordner), {f"{name}.exe": "2.0", "_internal/a.txt": "2.0", "_internal/tief/nur in 2.0.txt": "2.0"})
        orte = "_internal/a.txt", "{}.exe", "neu/_internal/a.txt", "neu/{}.exe"
        with ThreadPoolExecutor(len(orte)) as helfer:
            list(helfer.map(stören, "abcd", orte))  # list() reicht Fehler weiter

    def test_datenschutz_als_text(self):
        for name in ("PRIVACY.md", "PRIVACY.de.md"):
            roh = bauen.datenschutz(bauen.ORDNER / name, self.ordner / "d.txt").read_bytes()
            text = roh.decode("utf-8-sig")
            self.assertTrue(roh.startswith(b"\xef\xbb\xbf"))
            self.assertNotRegex(text, r"(?m)^#|`|\]\(|[^\r]\n|\w  \w")
            self.assertEqual(text.count("\r\n- "), (bauen.ORDNER / name).read_text(encoding="utf-8").count("\n- "))

    def test_unsichtbar_bleibt_das_mitzählen_wie_es_ist(self):
        name, _, _, neu = self.app("still")
        subprocess.run([neu, "/S"], check=True)
        self.assertFalse((LOKAL / name / "nicht_zaehlen.txt").exists())  # sonst schaltete jedes Update es aus

    def test_wartet_auf_die_offene_app(self):
        name, ordner, alt, neu = self.app("offen")
        subprocess.run([alt, "/S"], check=True)
        sperre = win32event.CreateMutex(None, False, name)
        lauf = subprocess.Popen([neu, "/S"])
        time.sleep(1.5)
        self.assertEqual((lauf.poll(), inhalt(ordner)["_internal/a.txt"]), (None, "1.0"))
        sperre.Close()
        self.assertEqual((lauf.wait(30), inhalt(ordner)["_internal/a.txt"]), (0, "2.0"))

    def test_repariert_eine_kaputte_app(self):
        name, ordner, _, neu = self.app("kaputt")
        subprocess.run([neu, "/S"], check=True)
        ganz = inhalt(ordner)
        for fehlt in (f"{name}.exe", "_internal"):  # die Programmdatei etwa, weil ein Virenscanner sie entfernt hat
            (ordner / fehlt).rename(self.ordner / f"weg {fehlt}")
            self.assertEqual(subprocess.run([neu, "/S"]).returncode, 0)
            self.assertEqual(inhalt(ordner), ganz)

    def test_daten_der_alten_app_und_entfernen(self):
        name, _, setup, _ = self.app("daten")
        alt, daten = self.ordner / "alte App", LOKAL / name
        (alt / "stimmen/kokoro").mkdir(parents=True)
        for datei in ("einstellungen.json", "laeufe.jsonl", "läufe.jsonl", "stimmen/kokoro/x.bin", "einfach.py"):
            (alt / datei).write_text(datei)
        shutil.copy(setup, alt)
        subprocess.run([alt / "setup.exe", "/S"], check=True)
        mit = {d: d for d in ("einstellungen.json", "laeufe.jsonl", "läufe.jsonl", "stimmen/kokoro/x.bin")}
        self.assertEqual(inhalt(daten), mit)
        self.assertTrue((alt / "läufe.jsonl").exists())
        (alt / "läufe.jsonl").write_text("veraltet")
        subprocess.run([alt / "setup.exe", "/S"], check=True)
        self.assertEqual(inhalt(daten), mit)  # was die neue App schon hat, bleibt
        self.assertEqual((eintrag(name), (STARTMENÜ / f"{name}.lnk").exists()), ("1.0", True))
        self.entfernen(name)
        self.assertEqual(inhalt(daten), mit)


if __name__ == "__main__":
    unittest.main()
