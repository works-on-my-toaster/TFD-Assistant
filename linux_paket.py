"""Packt die Linux-Version: fertig/TFD-Assistant-<Version>-linux.tar.gz. Start: python linux_paket.py"""
import io
import re
import tarfile
from pathlib import Path

ORDNER, NAME = Path(__file__).parent, "TFD-Assistant"
DATEIEN = ("tfd-assistant.sh", "requirements-linux.txt", "einfach.py", "aufnahme.py", "effekte.py", "ancestors.py", "einsetzen.py", "linux.py", "ocr_linux.py", "overlay.py", "teilen.py",
           "update.py", "verstehen.py", "wissen.py", "fenster.html", "designs.css", "karten.json", "karten_module.json", "builds.json",
           "spielwissen.json", "spielwissen.npy", "symbol.ico", "LICENSE", "README.md", "README.de.md", "PRIVACY.md", "PRIVACY.de.md")


def packen():
    version = re.search(r'^VERSION = "([\d.]+)"', (ORDNER / "einfach.py").read_text(encoding="utf-8"), re.MULTILINE)[1]
    ziel = ORDNER / "fertig" / f"{NAME}-{version}-linux.tar.gz"
    ziel.parent.mkdir(exist_ok=True)
    with tarfile.open(ziel, "w:gz") as paket:
        for datei in (*(ORDNER / d for d in DATEIEN), *sorted((ORDNER / "schriften").iterdir())):
            inhalt = datei.read_bytes()
            if datei.suffix in (".sh", ".py", ".txt"):
                inhalt = inhalt.replace(b"\r\n", b"\n")  # mit Zeilenenden von Windows startet das Skript nicht
            eintrag = tarfile.TarInfo(f"{NAME}/{datei.relative_to(ORDNER).as_posix()}")  # ohne Namen und Rechte von diesem PC
            eintrag.size, eintrag.mode, eintrag.mtime = len(inhalt), 0o755 if datei.suffix == ".sh" else 0o644, int(datei.stat().st_mtime)
            paket.addfile(eintrag, io.BytesIO(inhalt))
    return ziel


if __name__ == "__main__":
    ziel = packen()
    print(f"{ziel} ({ziel.stat().st_size / 1e6:.1f} MB)")
