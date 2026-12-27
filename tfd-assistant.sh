#!/usr/bin/env bash
# Startet den TFD Assistant unter Linux. Beim ersten Mal lädt es Python und alle Pakete in einen eigenen Ordner, am System ändert es nichts.
# Starts TFD Assistant on Linux. The first time, it loads Python and all packages into its own folder and changes nothing on the system.
set -euo pipefail
ordner="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
daten="${XDG_DATA_HOME:-$HOME/.local/share}/tfd-assistant"
um="$daten/umgebung"
UV=0.14.0
UV_SUMME=5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9

schluss() { echo; echo "$1"; [ -t 0 ] && read -rp "Enter …" _; exit 1; }

[ "$(uname -m)" = x86_64 ] || schluss "Nur für 64-Bit-PCs (x86_64). / Only for 64-bit PCs (x86_64)."
[ "$(id -u)" != 0 ] || schluss "Bitte ohne sudo starten. / Please start without sudo."
mkdir -p "$um"
stand="$(cat "$ordner/requirements-linux.txt" <(echo "$UV") | sha256sum | cut -c1-64)"
if [ "$(cat "$um/stand" 2>/dev/null)" != "$stand" ]; then
    echo "Erster Start: Ich lade rund 400 MB, das dauert ein paar Minuten …"
    echo "First start: downloading about 400 MB, this takes a few minutes …"
    adresse="https://github.com/astral-sh/uv/releases/download/$UV/uv-x86_64-unknown-linux-gnu.tar.gz"
    if command -v curl >/dev/null; then curl -fL --retry 3 -o "$um/uv.tgz" "$adresse"; else wget -O "$um/uv.tgz" "$adresse"; fi \
        || schluss "Kein Internet? / No internet connection?"
    echo "$UV_SUMME  $um/uv.tgz" | sha256sum -c --quiet || schluss "Der Download ist beschädigt. / The download is damaged."
    tar xzf "$um/uv.tgz" -C "$um" --strip-components=1 --no-same-owner
    rm "$um/uv.tgz"
    export UV_CACHE_DIR="$um/cache" UV_PYTHON_INSTALL_DIR="$um/python"
    "$um/uv" venv --quiet --clear --python 3.12 --managed-python "$um/venv"
    VIRTUAL_ENV="$um/venv" "$um/uv" pip install -r "$ordner/requirements-linux.txt" || schluss "Die Pakete ließen sich nicht laden. / Could not load the packages."
    rm -rf "$um/cache"
    echo "$stand" > "$um/stand"
fi

# Was Qt vom System braucht. Auf den meisten Desktops ist es schon da.
qt="$um/venv/lib/python3.12/site-packages/PySide6/Qt"
fehlt="$(ldd "$qt/lib/libQt6WebEngineCore.so.6" "$qt/plugins/platforms/libqxcb.so" 2>/dev/null | awk '/not found/{print "  " $1}' | sort -u)"
[ -z "$fehlt" ] || schluss "Deinem Linux fehlen diese Bibliotheken / Your Linux is missing these libraries:
$fehlt
Ubuntu, Debian, Mint:  sudo apt install libnss3 libxcb-cursor0 libxkbcommon-x11-0 libasound2
Fedora, Bazzite:       sudo dnf install nss xcb-util-cursor libxkbcommon-x11 alsa-lib
Arch, EndeavourOS:     sudo pacman -S nss xcb-util-cursor libxkbcommon-x11 alsa-lib"

# Eintrag im Starteintrag
eintrag="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$eintrag"
"$um/venv/bin/python" -c "import sys; from PIL import Image; Image.open(sys.argv[1]).save(sys.argv[2])" "$ordner/symbol.ico" "$daten/symbol.png"
printf '[Desktop Entry]\nType=Application\nName=TFD Assistant\nExec="%s"\nIcon=%s\nTerminal=false\nCategories=Game;\n' "$ordner/tfd-assistant.sh" "$daten/symbol.png" > "$eintrag/tfd-assistant.desktop"

export QT_API=pyside6 PYTHONUTF8=1
cd "$ordner"
exec "$um/venv/bin/python" einfach.py
