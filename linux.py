"""Was die App unter Windows vom System bekommt, für Linux nachgebaut: Spielfenster, Bilder, Tasten, Töne und Fenster über dem Spiel.

Das Spiel läuft unter Proton in einem X11-Fenster, auch auf einem Wayland-Desktop (über XWayland). Darum reicht hier X11.
win32api, win32con und die anderen haben dieselben Namen wie unter Windows, können aber nur, was die App davon benutzt.
"""
import fcntl
import os
import select
import shutil
import subprocess
import sys
import threading
from types import SimpleNamespace

import numpy as np
from PIL import Image
from Xlib import X, XK, display, error
from Xlib.ext import shape

os.startfile = lambda pfad: subprocess.Popen(["xdg-open", str(pfad)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for name in ("CREATE_NO_WINDOW", "BELOW_NORMAL_PRIORITY_CLASS"):
    setattr(subprocess, name, 0)  # gibt es hier nicht, 0 heißt: nichts Besonderes

FEHLER = (error.XError, error.ConnectionClosedError, error.DisplayError)
je_thread = threading.local()  # eine Verbindung darf nur ein Thread benutzen


def bildschirm():
    if not hasattr(je_thread, "x"):
        je_thread.x = display.Display()
        je_thread.x.set_error_handler(lambda *_: None)  # etwa ein Fenster, das gerade zuging: Die Aufrufer merken es an der Antwort
    return je_thread.x


def eigenschaft(fenster, name, art=X.AnyPropertyType):
    wert = fenster.get_full_property(bildschirm().intern_atom(name), art)
    return wert.value if wert else None


def ist_spiel(fenster):
    klasse = fenster.get_wm_class() or ("",)
    if not any(k.startswith("steam_") or k.endswith(".exe") for k in klasse):
        return False
    titel = eigenschaft(fenster, "_NET_WM_NAME") or fenster.get_wm_name() or ""
    return (titel.decode("utf-8", "replace") if isinstance(titel, bytes) else titel).strip() == "The First Descendant"


def vorn():
    """Das Fenster im Vordergrund. Unter Wayland None, wenn gerade ein Wayland-Fenster vorn ist."""
    x = bildschirm()
    nummer = eigenschaft(x.screen().root, "_NET_ACTIVE_WINDOW")
    return x.create_resource_object("window", nummer[0]) if nummer is not None and len(nummer) and nummer[0] else None


def spielfenster():
    """Bildausschnitt des Spiels, aber nur, wenn es im Vordergrund ist (sonst nie ein Foto)."""
    try:
        fenster = vorn()
        if not fenster or not ist_spiel(fenster):
            return None
        maße, ort = fenster.get_geometry(), fenster.translate_coords(bildschirm().screen().root, 0, 0)
        return (-ort.x, -ort.y, -ort.x + maße.width, -ort.y + maße.height) if maße.width > 1 and maße.height > 1 else None
    except FEHLER:  # beim Fensterwechsel ist kurz keins vorn, oder es wurde gerade geschlossen
        return None


def spiel_suchen():
    """Fenster des Spiels, auch wenn gerade die App vorn ist."""
    try:
        x = bildschirm()
        for nummer in eigenschaft(x.screen().root, "_NET_CLIENT_LIST") or ():
            try:
                if ist_spiel(x.create_resource_object("window", nummer)):
                    return nummer
            except FEHLER:  # wurde gerade geschlossen
                pass
    except FEHLER:
        pass
    return None


def punkte_holen(x, y, breite, höhe):
    """Ein Stück des Bildschirms (Höhe, Breite, 3) aus dem Fenster des Spiels. Den ganzen Bildschirm gibt Wayland nicht her."""
    try:
        fenster = vorn()
        ort = fenster.translate_coords(bildschirm().screen().root, 0, 0)
        bild = fenster.get_image(x + ort.x, y + ort.y, breite, höhe, X.ZPixmap, 0xffffffff)
        return np.frombuffer(bild.data, np.uint8).reshape(höhe, breite, 4)[..., 2::-1].copy()  # aus Blau, Grün, Rot
    except (*FEHLER, AttributeError, ValueError) as fehler:
        raise OSError(f"Kein Bild vom Spiel: {fehler}") from fehler


class ImageGrab:
    @staticmethod
    def grab(bereich, all_screens=True):
        links, oben, rechts, unten = bereich
        return Image.fromarray(punkte_holen(links, oben, rechts - links, unten - oben))


def zeiger():
    return bildschirm().screen().root.query_pointer()


def ort_der_maus():
    ort = zeiger()
    return ort.root_x, ort.root_y


def maße(nummer):
    schirm = bildschirm().screen()
    return {0: schirm.width_in_pixels, 1: schirm.height_in_pixels}.get(nummer, 0)


def meldung(_, text, titel, art):
    """Ein eigener Prozess: Sie kommt auch aus Threads, in denen kein Fenster aufgehen darf."""
    subprocess.run([sys.executable, "-c", "import sys, tkinter, tkinter.messagebox as m; tkinter.Tk().withdraw(); getattr(m, sys.argv[1])(sys.argv[2], sys.argv[3])",
                    {16: "showerror", 48: "showwarning"}.get(art, "showinfo"), titel, text])


win32con = SimpleNamespace(VK_LBUTTON=1, VK_RBUTTON=2, SM_SWAPBUTTON=23, MB_ICONERROR=16, MB_ICONWARNING=48, MB_ICONINFORMATION=64)
winerror = SimpleNamespace(ERROR_ALREADY_EXISTS=183)
win32api = SimpleNamespace(
    error=error.XError, GetCursorPos=ort_der_maus, GetSystemMetrics=maße, MessageBox=meldung,
    GetAsyncKeyState=lambda taste: -1 if zeiger().mask & X.Button1Mask else 0, GetLastError=lambda: win32event.fehler)


def fenster_aufzählen(*_):
    raise win32gui.error("Unter Linux holt die App kein fremdes Fenster nach vorn")


win32gui = SimpleNamespace(error=OSError, EnumWindows=fenster_aufzählen)


class win32event:
    """Damit die App nur einmal läuft. Die Sperre gilt, solange der Prozess lebt."""
    fehler = 0

    @classmethod
    def CreateMutex(cls, _, __, name):
        datei = open(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", f"{name.replace(' ', '-')}-{os.getuid()}.lock"), "w")
        try:
            fcntl.flock(datei, fcntl.LOCK_EX | fcntl.LOCK_NB)
            cls.fehler = 0
        except OSError:
            cls.fehler = winerror.ERROR_ALREADY_EXISTS
        return datei


class winsound:
    SND_FILENAME = SND_ASYNC = 0
    läuft = None

    @classmethod
    def PlaySound(cls, datei, _):
        if cls.läuft and cls.läuft.poll() is None:
            cls.läuft.kill()
        if cls.läuft:
            cls.läuft.wait()
        cls.läuft = None
        if datei:
            spieler = next((p for p in ("pw-play", "paplay", "aplay") if shutil.which(p)), None)
            if not spieler:
                raise OSError("pw-play, paplay oder aplay fehlt / is missing")
            cls.läuft = subprocess.Popen([spieler, datei], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def tasten_erlaubt():
    """Ob das Fenster der App selbst vorn ist."""
    try:
        fenster = vorn()
        prozess = fenster and eigenschaft(fenster, "_NET_WM_PID")
        return bool(prozess is not None and len(prozess) and prozess[0] == os.getpid())
    except FEHLER:
        return False


def hotkeys_starten(gedrückt, melden, erlaubt):
    """F7 bis F10. Umschalt, Strg und Alt gehören anderen, aber Num und die Feststelltaste dürfen an sein."""
    def lauschen():
        x, an, gemeldet, letzte = bildschirm(), False, [], {}  # letzte: wann jede Taste zuletzt kam
        wurzel, tasten = x.screen().root, {x.keysym_to_keycode(XK.XK_F7 + i): i for i in range(4)}
        while True:
            if erlaubt() != an:
                an, belegt = not an, []
                for taste, i in tasten.items():
                    fehler = error.CatchError(error.BadAccess)
                    for dazu in (0, X.LockMask, X.Mod2Mask, X.LockMask | X.Mod2Mask):
                        if an:
                            wurzel.grab_key(taste, dazu, False, X.GrabModeAsync, X.GrabModeAsync, onerror=fehler)
                        else:
                            wurzel.ungrab_key(taste, dazu)
                    x.sync()
                    if fehler.get_error():
                        belegt.append(f"F{7 + i}")
                if belegt and belegt != gemeldet:
                    melden.put(("belegt", {"taste": ", ".join(belegt)}))
                    gemeldet = belegt
            if not x.pending_events():
                select.select([x], [], [], 0.25)
            while x.pending_events():
                ereignis = x.next_event()
                if (ereignis.type == X.KeyPress and ereignis.detail in tasten
                        and ereignis.time - letzte.get(ereignis.detail, -1000) > 60):  # festgehalten kommt sie sonst immer wieder
                    gedrückt.put(tasten[ereignis.detail])
                if ereignis.type in (X.KeyPress, X.KeyRelease):
                    letzte[ereignis.detail] = ereignis.time

    threading.Thread(target=lauschen, daemon=True).start()


def durchlässig(tk_fenster):
    """Klicks gehen durch ein Fenster von tkinter hindurch."""
    fenster = rahmen_von(tk_fenster)
    fenster.shape_rectangles(shape.SO.Set, shape.SK.Input, X.Unsorted, 0, 0, [])
    bildschirm().sync()


def rahmen_von(tk_fenster):
    """tkinter steckt jedes Fenster noch in ein zweites. Das äußere zählt."""
    fenster = bildschirm().create_resource_object("window", tk_fenster.winfo_id())
    while (darüber := fenster.query_tree()).parent.id != darüber.root.id:
        fenster = darüber.parent
    return fenster


def nach_oben(tk_fenster):
    """Ohne Compositor bleibt ein Fenster sonst unter dem Spiel, wenn das Spiel zuletzt nach vorn kam."""
    tk_fenster.update_idletasks()
    rahmen_von(tk_fenster).configure(stack_mode=X.Above)
    bildschirm().sync()


def ausschneiden(tk_fenster, bild, leer):
    """Vom Fenster bleibt nur, was im Bild nicht die Farbe leer hat."""
    voll = (np.asarray(bild) != np.array([int(leer[i:i + 2], 16) for i in (1, 3, 5)], np.uint8)).any(axis=2)
    teile, offen = [], {}  # offen: {(von, bis): erste Zeile}, gleiche Stücke untereinander werden ein Rechteck
    for y in range(len(voll) + 1):
        stücke = set()
        if y < len(voll):
            wechsel = np.flatnonzero(np.diff(np.concatenate(([0], voll[y].view(np.int8), [0]))))
            stücke = set(zip(wechsel[::2].tolist(), wechsel[1::2].tolist()))
        for stück in offen.keys() - stücke:
            teile.append((stück[0], offen.pop(stück), stück[1] - stück[0], y))
        for stück in stücke - offen.keys():
            offen[stück] = y
    rahmen_von(tk_fenster).shape_rectangles(shape.SO.Set, shape.SK.Bounding, X.Unsorted, 0, 0, [(x, y, b, bis - y) for x, y, b, bis in teile])
    bildschirm().sync()


class Kachelfenster:
    """Ein halbdurchsichtiges Fenster über dem Spiel. Klicks gehen durch, und es nimmt nie den Fokus."""

    def __init__(self):
        x = bildschirm()
        schirm = x.screen()
        art = next(v.visual_id for t in schirm.allowed_depths if t.depth == 32 for v in t.visuals if v.visual_class == X.TrueColor)
        self.fenster = schirm.root.create_window(
            0, 0, 1, 1, 0, 32, X.InputOutput, art, background_pixel=0, border_pixel=0, override_redirect=True,
            colormap=schirm.root.create_colormap(art, X.AllocNone))
        self.fenster.shape_rectangles(shape.SO.Set, shape.SK.Input, X.Unsorted, 0, 0, [])
        self.stift, self.da = self.fenster.create_gc(), False

    def zeigen(self, bild, x, y):
        punkte = np.array(bild).astype(np.uint16)
        farben = np.empty(punkte.shape, np.uint8)
        farben[..., :3] = punkte[..., 2::-1] * punkte[..., 3:] // 255  # die Farben mit der Deckkraft malgenommen
        farben[..., 3] = punkte[..., 3]
        self.fenster.configure(x=x, y=y, width=bild.width, height=bild.height, stack_mode=X.Above)
        if not self.da:
            self.fenster.map()
            self.da = True
        zeilen = max(1, 200_000 // (bild.width * 4))  # mehr passt nicht in eine Nachricht
        for oben in range(0, bild.height, zeilen):
            teil = farben[oben:oben + zeilen]
            self.fenster.put_image(self.stift, 0, oben, bild.width, len(teil), X.ZPixmap, 32, 0, teil.tobytes())
        bildschirm().sync()

    def verstecken(self):
        self.fenster.unmap()
        self.da = False
        bildschirm().sync()

    def weg(self):
        self.fenster.destroy()
        bildschirm().sync()


def encoder():
    """Was die Grafikkarte kann, sonst rechnet der Prozessor. Ein kurzes Probevideo zeigt es."""
    render = next((f"/dev/dri/{d}" for d in sorted(os.listdir("/dev/dri")) if d.startswith("renderD")), None) if os.path.isdir("/dev/dri") else None
    möglich = [([], ["-c:v", "h264_nvenc"])]
    if render:
        möglich.append((["-vaapi_device", render], ["-vf", "format=nv12,hwupload", "-c:v", "h264_vaapi"]))
    for davor, danach in möglich:
        probe = subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-loglevel", "quiet", *davor, "-f", "lavfi", "-i", "color=s=640x360:d=0.1", *danach, "-f", "null", "-"],
                               stdin=subprocess.DEVNULL, timeout=10)
        if not probe.returncode:
            return davor, danach
    return [], ["-vf", "format=yuv420p", "-c:v", "libx264", "-preset", "ultrafast"]


def aufnahme_befehl(fenster):
    """ffmpeg nimmt nur das Fenster des Spiels auf."""
    davor, danach = encoder()
    maße_ = bildschirm().create_resource_object("window", fenster).get_geometry()
    return [*davor, "-f", "x11grab", "-window_id", str(fenster), "-framerate", "30", "-draw_mouse", "0",
            "-video_size", f"{maße_.width // 2 * 2}x{maße_.height // 2 * 2}", "-i", os.environ.get("DISPLAY", ":0"), *danach]
