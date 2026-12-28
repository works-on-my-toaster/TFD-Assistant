"""Baut die fertige App und ihren Installer: python bauen.py   Das Ergebnis liegt danach in fertig/.

Braucht die Pakete aus requirements.txt, dazu PyInstaller (pip install pyinstaller) und NSIS 3 (https://nsis.sourceforge.io).
Woher die App ihre Updates holt, steht in der Umgebungsvariable UPDATE_ADRESSE. Ohne sie sucht die App keine.
Läufe teilen und Nutzer zählen geht nur, wenn dazu in UPDATE_ZERTIFIKAT das Zertifikat dieses Servers steht.
"""
import importlib.metadata
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ORDNER = Path(__file__).parent
NAME = "TFD Assistant"
VERSION = re.search(r'^VERSION = "([\d.]+)"', (ORDNER / "einfach.py").read_text(encoding="utf-8"), re.MULTILINE)[1]
DATEIEN = ("fenster.html", "designs.css", "ocr.ps1", "karten.json", "karten_module.json", "builds.json", "spielwissen.json", "spielwissen.npy", "symbol.ico", "LICENSE")
RUHIG = subprocess.IDLE_PRIORITY_CLASS  # Bauen lastet den PC minutenlang aus


def vier(version, trenner="."):
    """Windows will vier Stellen."""
    return trenner.join((version + ".0.0.0").split(".")[:4])


ANGABEN = f"""VSVersionInfo(ffi=FixedFileInfo(filevers=({vier(VERSION, ", ")}), prodvers=({vier(VERSION, ", ")})), kids=[
    StringFileInfo([StringTable("040704B0", [StringStruct("FileDescription", "{NAME}"), StringStruct("ProductName", "{NAME}"),
        StringStruct("FileVersion", "{VERSION}"), StringStruct("ProductVersion", "{VERSION}"),
        StringStruct("LegalCopyright", "GPL-3.0"), StringStruct("OriginalFilename", "{NAME}.exe")])]),
    VarFileInfo([VarStruct("Translation", [0x0407, 1200])])])"""


def makensis():
    orte = [shutil.which("makensis"), Path(os.environ["ProgramFiles(x86)"]) / "NSIS" / "makensis.exe",
            *Path(os.environ["LOCALAPPDATA"]).glob("electron-builder/Cache/nsis-3*/**/makensis.exe")]
    return next(o for o in orte if o and Path(o).exists())


def lizenzen(ziel):
    """Die Lizenztexte aller mitgelieferten Pakete. Die meisten verlangen, dass sie dabei sind."""
    ziel.mkdir()
    offen, gesehen = re.findall(r"^[\w-]+", (ORDNER / "requirements.txt").read_text(), re.MULTILINE), set()
    while offen:
        name = offen.pop().lower().replace("_", "-")
        if name in gesehen:
            continue
        gesehen.add(name)
        try:
            paket = importlib.metadata.distribution(name)
        except importlib.metadata.PackageNotFoundError:  # nur für andere Systeme
            continue
        offen += [re.match(r"[\w.-]+", b)[0] for b in paket.requires or () if "extra ==" not in b]
        texte = [f"{name} {paket.version}\n{paket.metadata.get('License-Expression') or ''} {paket.metadata.get('Home-page') or ''}"]
        texte += [Path(paket.locate_file(f)).read_text(encoding="utf-8", errors="replace") for f in paket.files or ()
                  if re.search(r"licen[sc]e|copying|notice", f.name, re.IGNORECASE) and f.suffix != ".py"]
        (ziel / f"{name}.txt").write_text("\n\n".join(texte), encoding="utf-8")
    shutil.copy(Path(sys.base_prefix) / "LICENSE.txt", ziel / "python.txt")


def seitenbild(ziel):
    """Der Streifen links im Installer, in den Farben der App."""
    streifen, symbol = Image.new("RGB", (328, 628), "#0b1013"), Image.open(ORDNER / "symbol.ico").convert("RGBA").resize((144, 144), Image.LANCZOS)
    streifen.paste(symbol, ((328 - 144) // 2, 200), symbol)
    streifen.save(ziel)


def datenschutz(quelle, ziel):
    """Die Datenschutzerklärung als reiner Text für den Installer. Ohne BOM hielte NSIS sie nicht für UTF-8."""
    text = re.sub(r"^\[.*\]\(.*\)\n+", "", quelle.read_text(encoding="utf-8"), flags=re.MULTILINE)  # der Verweis auf die andere Sprache
    text = re.sub(r"(?<!\n)\n(?![\n-])(?: +)?", " ", re.sub("^#+ |`", "", text, flags=re.MULTILINE))  # der Installer bricht selbst um
    ziel.write_text(text, encoding="utf-8-sig", newline="\r\n")
    return ziel


def installer(app, ziel, arbeit, version=VERSION, name=NAME):
    """Packt den Ordner app in einen Installer."""
    seitenbild(arbeit / "seite.bmp")
    subprocess.run([makensis(), "/V2", "/INPUTCHARSET", "UTF8", f"/DNAME={name}", f"/DVERSION={version}", f"/DVIER={vier(version)}",
                    f"/DQUELLE={app}", f"/DZIEL={ziel}", f"/DBILD={arbeit / 'seite.bmp'}",
                    f"/DDATENSCHUTZ_DE={datenschutz(ORDNER / 'PRIVACY.de.md', arbeit / 'datenschutz_de.txt')}",
                    f"/DDATENSCHUTZ_EN={datenschutz(ORDNER / 'PRIVACY.md', arbeit / 'datenschutz_en.txt')}", ORDNER / "installer.nsi"],
                   check=True, creationflags=RUHIG)


def bauen(arbeit):
    (arbeit / "adresse.py").write_text(
        "".join(f"{name} = {os.environ.get(f'UPDATE_{name}', '')!r}\n" for name in ("ADRESSE", "ZERTIFIKAT")), encoding="utf-8")
    (arbeit / "angaben.txt").write_text(ANGABEN, encoding="utf-8")
    lizenzen(arbeit / "lizenzen")
    piper = Path(importlib.util.find_spec("piper_tts").origin).parent
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--log-level", "WARN", "--name", NAME,
        "--icon", ORDNER / "symbol.ico", "--version-file", arbeit / "angaben.txt", "--paths", arbeit,
        "--distpath", arbeit / "dist", "--workpath", arbeit / "work", "--specpath", arbeit,
        *(teil for name in DATEIEN for teil in ("--add-data", f"{ORDNER / name}{os.pathsep}.")),
        "--add-data", f"{ORDNER / 'schriften'}{os.pathsep}schriften",  # samt ihren Lizenzen
        "--add-data", f"{arbeit / 'lizenzen'}{os.pathsep}lizenzen",
        "--add-data", f"{piper / 'espeak-ng-data'}{os.pathsep}piper_tts/espeak-ng-data", "--hidden-import", "piper_tts.espeakbridge",
        "--collect-data", "kokoro_onnx", "--copy-metadata", "kokoro-onnx", "--collect-all", "espeakng_loader",
        ORDNER / "einfach.py"], check=True, creationflags=RUHIG)
    app, fehler = arbeit / "dist" / NAME, arbeit / "fehler.txt"
    if subprocess.run([app / f"{NAME}.exe", "--prüfen", fehler], timeout=300).returncode:
        sys.exit(f"Der App fehlt etwas:\n{fehler.read_text(encoding='utf-8') if fehler.exists() else 'Sie startet nicht.'}")
    ziel = ORDNER / "fertig" / f"TFD-Assistant-{VERSION}.exe"
    ziel.parent.mkdir(exist_ok=True)
    installer(app, ziel, arbeit)
    print(f"{ziel} ({ziel.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="tfd-bau-") as ordner:
        bauen(Path(ordner))
