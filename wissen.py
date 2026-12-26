"""Hält das Spielwissen aktuell: Nexon-Spieldaten plus ein Leitfaden aus der Websuche."""
import functools
import http.client
import io
import json
import logging
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image

# Was dem Spieler gehört, liegt in der fertigen App getrennt vom Programm: Updates und Deinstallieren kommen nie daran
DATEN = Path(os.environ["LOCALAPPDATA"]) / "TFD Assistant" if getattr(sys, "frozen", False) else Path(__file__).parent
ORDNER = DATEN / "wissen"
BILDER = DATEN / "bilder"
LEITFADEN = ORDNER / "leitfaden.md"
NEXON = "https://open.api.nexon.com/static/tfd/meta/de/{}.json"
TAG = 86400
PAUSE = 0.2  # Sekunden zwischen zwei Bildern: Das Spiel behält die Leitung, und Nexons Server hat Ruhe

# Nexons Nummern der Werte, die das Arsenal zeigt. Nahkampfwaffen haben eigene.
WAFFENWERTE = {"feuerrate": ("105000023", "105000245"), "krit": ("105000030", "105000250"),
               "kritschaden": ("105000031", "105000251"), "schwachpunkt": ("105000035",), "magazin": ("105000021",),
               "nachladen": ("105000095",), "reichweite": ("105000054",), "status": ("105000170",)}
HELDENWERTE = {"105000001": "lp", "105000025": "schild", "105000024": "mp", "105000029": "ver"}
ATTRIBUTE = {"Fire ATK": "Feuer", "Chill ATK": "Kälte", "Toxic ATK": "Gift", "Electric ATK": "Elektrizität"}  # "Fire" allein steckt auch in "Firearm"
NAHKAMPF = ("25209", "25210")  # so beginnen die Nummern der Nahkampf-Module. Sie heißen teils wie die für Schusswaffen
MODUL_FÜR = {"WeaponShotGun": "Schrotflinte", "WeaponLauncher": "Werfer/Kanone", "WeaponSniperRifle": "Scharfschützengewehr",
              "WeaponBeamRifle": "Strahlengewehr", "WeaponAssaultRifle": "Sturmgewehr", "WeaponHandGun": "Pistole"}

LEITFADEN_AUFTRAG = """Recherchiere den aktuellen Stand von The First Descendant (Nexon) und schreibe \
einen kompakten Leitfaden auf Deutsch (höchstens 2500 Wörter) für einen Live-Coach. Inhalt:
1. Spielmodus Trials: Ablauf, die Auswahl der "Variable Codes" (die Karten zwischen den Zonen), \
ihre Kategorien, Synergien und welche für welche Spielweise gut sind.
2. Empfohlene Modul-Builds je Descendant, kurz. Modulnamen auf Englisch und, wenn bekannt, auf Deutsch.
3. Wichtige Boss-Mechaniken und was der letzte Patch geändert hat.
Nenne Patchstand und Quellen. Schreibe nur, was die Quellen hergeben, und markiere Unsicheres. \
Gib nur den Leitfaden aus."""


def _alter(pfad):
    return time.time() - pfad.stat().st_mtime if pfad.exists() else float("inf")


def schreiben(pfad, daten):
    # Erst daneben schreiben: ein Abbruch darf den alten Stand nicht zerstören.
    neu = pfad.with_suffix(".neu")
    neu.write_bytes(daten)
    neu.replace(pfad)


def _eintrag(zeile):
    """Eine Zeile einer .jsonl-Datei, None, wenn sie unlesbar ist. Ältere Läufe enthalten noch Lesefehler in Kartennamen."""
    for falsch, richtig in ((b"Mu Iti", b"Multi"), (b"(Multi- ", b"(Multi-"), (b"(Non- ", b"(Non-")):
        zeile = zeile.replace(falsch, richtig)
    try:
        return json.loads(zeile)
    except ValueError:
        return None


def zeilen_lesen(pfad, felder):
    """(Einträge einer .jsonl-Datei, Zahl der unlesbaren Zeilen). Die Datei selbst bleibt, wie sie ist."""
    einträge, kaputt = [], 0
    for zeile in pfad.read_bytes().splitlines() if pfad.exists() else ():
        eintrag = _eintrag(zeile)
        if isinstance(eintrag, dict) and felder <= eintrag.keys():
            einträge.append(eintrag)
        elif zeile.strip():
            kaputt += 1
    return einträge, kaputt


def zeile_anhängen(pfad, eintrag):
    with pfad.open("a+b") as datei:
        if datei.tell():
            datei.seek(-1, os.SEEK_END)
            if datei.read(1) != b"\n":  # nach einer halb geschriebenen Zeile neu anfangen
                datei.write(b"\n")
        datei.write(json.dumps(eintrag, ensure_ascii=False).encode("utf-8") + b"\n")


def zeile_ersetzen(pfad, alt, neu):
    """Tauscht den Eintrag alt gegen die Einträge in neu. Alle anderen Zeilen bleiben, wie sie sind, auch unlesbare."""
    zeilen = pfad.read_bytes().splitlines(keepends=True) if pfad.exists() else []
    for i, zeile in enumerate(zeilen):
        if _eintrag(zeile) == alt:
            zeilen[i:i + 1] = [json.dumps(e, ensure_ascii=False).encode("utf-8") + b"\n" for e in neu]
            return schreiben(pfad, b"".join(zeilen))
    for eintrag in neu:  # alt ließ sich damals nicht speichern
        zeile_anhängen(pfad, eintrag)


def spieldaten_laden():
    """Lädt die Nexon-Daten. True, wenn sich seit dem letzten Mal etwas geändert hat (Patch)."""
    geändert = False
    for name in ("descendant", "module"):
        with urllib.request.urlopen(NEXON.format(name), timeout=5) as antwort:
            daten = antwort.read()
        liste = json.loads(daten)
        if not liste or not isinstance(liste, list):  # eine Fehlermeldung darf die alten Daten nicht ersetzen
            raise ValueError(f"Nexon lieferte keine Daten für {name}")
        pfad = ORDNER / f"{name}.json"
        geändert |= not pfad.exists() or pfad.read_bytes() != daten
        schreiben(pfad, daten)
    return geändert


def _holen(adresse):
    with urllib.request.urlopen(adresse, timeout=5) as antwort:
        return json.loads(antwort.read())


def waffe_kürzen(deutsch, englisch, statnamen):
    """Aus Nexons Waffe wird, was das Arsenal zeigt. Fehlende Werte bleiben weg, statt 0 zu heißen."""
    alle = {s["stat_id"]: s["stat_value"] for s in deutsch["base_stat"]}
    werte = {name: next(alle[n] for n in nummern if n in alle)
             for name, nummern in WAFFENWERTE.items() if any(n in alle for n in nummern)}
    attribut = None
    for angriff in deutsch["firearm_atk"][-1]["firearm"]:  # höchste Stufe
        name = statnamen[angriff["firearm_atk_type"]]
        element = next((d for e, d in ATTRIBUTE.items() if e in name), None)
        feld = "ang_attribut" if element else "ang_explosion" if "Explosive" in name else "ang"
        werte[feld], attribut = angriff["firearm_atk_value"], element or attribut
    art = deutsch["weapon_type"]
    return {"name": englisch["weapon_name"], "de": deutsch["weapon_name"], "bild": deutsch["image_url"],
            "art": "Nahkampf" if deutsch["weapon_category"] == "MeleeWeapon" else art,
            "munition": [deutsch["weapon_rounds_type"], englisch["weapon_rounds_type"]],
            "stufe": int(deutsch["weapon_tier_id"][-1]), "stand": deutsch["firearm_atk"][-1]["level"],
            "attribut": attribut, "werte": werte,
            "fähigkeit": [[w["weapon_perk_ability_name"], w["weapon_perk_ability_description"]] for w in (deutsch, englisch)]
            if deutsch["weapon_perk_ability_name"] else None}


def module_kürzen(deutsch, englisch, helden):
    """Alle Module für die Auswahl im Loadout, jedes je Klasse nur einmal."""
    andere, kurz = {m["module_id"]: m for m in englisch}, {}
    for m in deutsch:
        e = andere[m["module_id"]]
        if e["module_name"].startswith("[Training]"):  # nur im Übungsmodus
            continue
        text = [((x["module_stat"] or [{}])[-1].get("value") or "").replace("[+]", "").replace("[x]", "") for x in (m, e)]
        eintrag = {"name": " ".join(e["module_name"].split()), "de": " ".join(m["module_name"].split()), "bild": m["image_url"],
                   "klasse": "Nahkampf-" * m["module_id"].startswith(NAHKAMPF) + m["module_class"],
                   "auslöser": "Trigger" in m["available_module_slot_type"], "text": text,
                   "helden": [helden[h] for h in m["available_descendant_id"] if h in helden],
                   "arten": [MODUL_FÜR[a] for a in m["available_weapon_type"] if a in MODUL_FÜR]}
        schon = kurz.setdefault((eintrag["name"], eintrag["klasse"]), eintrag)
        if schon is not eintrag:  # dasselbe Modul für mehrere Waffenarten; leer heißt: für alle
            for feld in ("helden", "arten"):
                schon[feld] = sorted({*schon[feld], *eintrag[feld]}) if schon[feld] and eintrag[feld] else []
    return list(kurz.values())


def helden_kürzen(deutsch, englisch):
    """Fertigkeiten in beiden Sprachen und die Werte der höchsten Stufe, für die Seite eines Descendants."""
    andere = {d["descendant_id"]: d["descendant_skill"] for d in englisch}
    return [{"name": d["descendant_name"], "stufe": d["descendant_stat"][-1]["level"],
             "werte": {HELDENWERTE[w["stat_id"]]: w["stat_value"] for w in d["descendant_stat"][-1]["stat_detail"] if w["stat_id"] in HELDENWERTE},
             "skills": [{"bild": s["skill_image_url"],
                         **{feld: [x[quelle] or "" for x in (s, e)] for feld, quelle in
                            (("name", "skill_name"), ("text", "skill_description"), ("element", "element_type"), ("typ", "arche_type"))}}
                        for s, e in zip(d["descendant_skill"], andere[d["descendant_id"]])]} for d in deutsch]


def waffen_laden():
    """Waffen, Module und Descendants in beiden Sprachen, gekürzt nach wissen/waffen.json, modulliste.json und helden.json."""
    deutsch = _holen(NEXON.format("weapon"))
    englisch, stats, module, figuren = (_holen(NEXON.replace("/de/", "/en/").format(n)) for n in ("weapon", "stat", "module", "descendant"))
    helden = {d["descendant_id"]: d["descendant_name"] for d in _lesen("descendant")}
    liste = module_kürzen(_lesen("module"), module, helden)
    andere, namen = {w["weapon_id"]: w for w in englisch}, {s["stat_id"]: s["stat_name"] for s in stats}
    waffen = [waffe_kürzen(w, andere[w["weapon_id"]], namen) for w in deutsch]
    if not waffen:
        raise ValueError("Nexon lieferte keine Waffen")
    schreiben(ORDNER / "helden.json", json.dumps(helden_kürzen(_lesen("descendant"), figuren), ensure_ascii=False).encode("utf-8"))
    schreiben(ORDNER / "modulliste.json", json.dumps(liste, ensure_ascii=False).encode("utf-8"))
    schreiben(ORDNER / "waffen.json", json.dumps(waffen, ensure_ascii=False).encode("utf-8"))


def waffen():
    """Alle Waffen, die stärkste Stufe zuerst. Leer, solange sie noch nie geladen wurden."""
    try:
        return sorted(_lesen("waffen"), key=lambda w: (-w["stufe"], w["name"]))
    except (FileNotFoundError, ValueError):
        return []


def modulliste():
    try:
        return _lesen("modulliste")
    except (FileNotFoundError, ValueError):
        return []


def helden():
    try:
        return _lesen("helden")
    except (FileNotFoundError, ValueError):
        return []


def leitfaden_schreiben(client, modell):
    nachrichten = [{"role": "user", "content": LEITFADEN_AUFTRAG}]
    for _ in range(5):  # pause_turn: die Websuche läuft in einer weiteren Anfrage weiter
        with client.beta.messages.stream(
            model=modell,
            max_tokens=32000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            tools=[{"type": "web_search_20260318", "name": "web_search", "max_uses": 12}],
            messages=nachrichten,
        ) as stream:
            antwort = stream.get_final_message()
        if antwort.stop_reason != "pause_turn":
            break
        nachrichten.append({"role": "assistant", "content": antwort.content})
    text = "".join(b.text for b in antwort.content if b.type == "text")
    if antwort.stop_reason != "end_turn" or not text.strip():
        raise RuntimeError(f"Leitfaden unvollständig ({antwort.stop_reason})")
    schreiben(LEITFADEN, text.encode("utf-8"))


def _brauchbar():
    """Sind beide Dateien da und unbeschädigt?"""
    try:
        return all(isinstance(_lesen(name), list) for name in ("descendant", "module"))
    except (FileNotFoundError, ValueError):
        return False


def spieldaten_aktualisieren():
    """Prüft höchstens einmal am Tag auf neue Spieldaten; ohne Internet gelten die alten."""
    ORDNER.mkdir(exist_ok=True)
    try:
        if (_alter(ORDNER / "module.json") > TAG or not _brauchbar()) and spieldaten_laden():
            if LEITFADEN.exists():
                os.utime(LEITFADEN, (0, 0))  # als veraltet markieren, bis ein neuer fertig ist
    except (OSError, ValueError, http.client.HTTPException) as fehler:
        if not _brauchbar():
            raise
        logging.warning("Spieldaten nicht aktualisiert, nutze die alten: %s", fehler)


def waffen_aktualisieren():
    """Wie spieldaten_aktualisieren, aber ohne Waffendaten läuft die App trotzdem. True, wenn es neue gibt."""
    if _alter(ORDNER / "waffen.json") > TAG or not (waffen() and modulliste() and helden()):
        try:
            waffen_laden()
            return True
        except (OSError, ValueError, LookupError, TypeError, http.client.HTTPException) as fehler:
            logging.warning("Waffendaten nicht aktualisiert, nutze die alten: %s", fehler)


def aktualisieren(client, modell):
    """Spieldaten prüfen; Leitfaden nach einem Patch oder nach 7 Tagen neu schreiben."""
    spieldaten_aktualisieren()
    if _alter(LEITFADEN) > 7 * TAG:
        print("Schreibe den Leitfaden per Websuche neu, das dauert ein paar Minuten ...")
        try:
            leitfaden_schreiben(client, modell)
        except Exception as fehler:  # ohne frischen Leitfaden läuft der Coach trotzdem
            print(f"Leitfaden nicht aktualisiert: {fehler}")


def _lesen(name):
    return json.loads((ORDNER / f"{name}.json").read_text(encoding="utf-8"))


def _modulzeile(modul):
    wert = (modul["module_stat"] or [{}])[-1].get("value") or "?"
    return f"{modul['module_name']} ({modul['module_type'] or '-'}, {modul['module_socket_type']}): {wert}"


@functools.cache  # felder() fragt bei jeder Änderung danach
def descendant_namen():
    return sorted(d["descendant_name"] for d in _lesen("descendant"))


@functools.cache  # die Datei ändert sich nur beim Start
def bilder():
    """{Descendant: [Bild, Skill 1 bis 4, Passiv]}, Adressen bei Nexon."""
    return {d["descendant_name"]: [d["descendant_image_url"]] + [s["skill_image_url"] for s in d["descendant_skill"]]
            for d in _lesen("descendant")}


def bilder_laden():
    """Legt fehlende Bilder verkleinert auf den PC. Der Browser der App behält keine: Ohne diesen Ordner kämen alle
    bei jedem Start neu aus dem Netz."""
    BILDER.mkdir(exist_ok=True)
    adressen = [a for liste in bilder().values() for a in liste] + [x["bild"] for x in waffen() + modulliste()]
    for adresse in dict.fromkeys(adressen):
        ziel = BILDER / f"{adresse.rsplit('/', 1)[-1]}.webp"
        if ziel.exists():
            continue
        time.sleep(PAUSE)
        try:
            with urllib.request.urlopen(adresse, timeout=10) as antwort:
                daten = antwort.read()
        except (OSError, http.client.HTTPException) as fehler:
            if getattr(fehler, "code", 0) in (403, 404, 410):  # nur dieses Bild fehlt bei Nexon
                continue
            return logging.warning("Bilder nicht vollständig geladen, der Rest kommt beim nächsten Start: %s", fehler)
        try:
            bild = Image.open(io.BytesIO(daten)).convert("RGBA")
            bild.thumbnail((512, 512))
            bild.save(klein := io.BytesIO(), "WEBP", quality=85)
        except (OSError, ValueError, SyntaxError):  # kein lesbares Bild
            continue
        schreiben(ziel, klein.getvalue())


MAGAZIN_EGAL = re.compile(r"keine Munition verbraucht|sofort nachgeladen|Munition für [^.]*(?:nachgeladen|zu erhalten)")


def eigenschaften(name):
    """Elemente und Fertigkeitstypen eines Descendants, etwa {"Feuer", "Fusion"}. Dazu "Magazin egal", wenn eine
    Fertigkeit ohne Munition schießen lässt (Gley) oder das Magazin von selbst füllt (Raven, Serena, Ajax, Monet)."""
    held = next(d for d in _lesen("descendant") if d["descendant_name"] == name)
    skills = held["descendant_skill"]
    egal = any(MAGAZIN_EGAL.search(s["skill_description"] or "") for s in skills)
    return {s[k] for s in skills for k in ("element_type", "arche_type") if s[k]} | ({"Magazin egal"} if egal else set())


def allgemein():
    """Leitfaden und alle Module, die jeder Descendant tragen kann."""
    module = [
        _modulzeile(m)
        for m in _lesen("module")
        if m["module_class"] == "Nachfahre" and not m["available_descendant_id"]
    ]
    leitfaden = LEITFADEN.read_text(encoding="utf-8") if LEITFADEN.exists() else "(noch keiner)"
    return f"# Leitfaden\n{leitfaden}\n\n# Allgemeine Module (höchste Stufe)\n" + "\n".join(module)


def zu_descendant(name):
    """Fertigkeiten und eigene Module eines Descendants."""
    held = next(d for d in _lesen("descendant") if d["descendant_name"] == name)
    skills = [
        f"{s['skill_name']} ({s['element_type']}, {s['arche_type']}): {s['skill_description']}"
        for s in held["descendant_skill"]
    ]
    module = [
        _modulzeile(m) for m in _lesen("module") if held["descendant_id"] in m["available_descendant_id"]
    ]
    return f"# {name}: Fertigkeiten\n" + "\n".join(skills) + "\n\n# Eigene Module\n" + "\n".join(module)
