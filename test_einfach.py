"""Start: python -m unittest   (nutzt die echte Windows-Texterkennung auf nachgemalten Karten)"""
import array
import io
import re
import tempfile
import json
import time
import types
import unittest
import wave
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

import einfach

LISTE = einfach.liste_laden()


def setUpModule():
    """Holt Nexons Spieldaten wie die App beim ersten Start, danach höchstens einmal am Tag."""
    einfach.wissen.spieldaten_aktualisieren()
    einfach.wissen.waffen_aktualisieren()


def auswahl(*karten, zahl=1, würfe=2):
    """Kartenauswahl wie im Spiel bei 1920x1080 (Maße aus einem echten Bild)."""
    bild = Image.new("RGB", (1920, 1080), "#30343a")
    stift, schrift = ImageDraw.Draw(bild), ImageFont.truetype("segoeui.ttf", 19)
    stift.text((960, 168), f"Select Variable Code: {zahl}", font=schrift.font_variant(size=32), fill="white", anchor="mm")
    for i, text in enumerate(karten):
        x = 960 + (i - (len(karten) - 1) / 2) * 340
        stift.rounded_rectangle((x - 155, 285, x + 155, 794), 20, fill="black", outline="#5b8dff", width=3)
        name, _, effekt = text.partition("\n")
        stift.multiline_text((x, 592), name.replace("|", "\n"), font=schrift.font_variant(size=23), align="center",
                             fill=("#c78bff", "#f0d060", "#5bb0f0")[i % 3], anchor="mm", spacing=2)
        stift.multiline_text((x, 624), effekt, font=schrift, fill="white", anchor="ma", align="center", spacing=6)
    for i in range(würfe):
        x = 960 + (i - (würfe - 1) / 2) * 20
        stift.ellipse((x - 5, 943, x + 5, 953), fill=(1, 248, 158))
    return bild


class Karten(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ocr = einfach.Texterkennung()
        cls.addClassCleanup(cls.ocr.prozess.stdout.close)
        cls.addClassCleanup(cls.ocr.schließen)

    def beste(self, stil, *karten, **weitere):
        return einfach.beste_karte(auswahl(*karten), self.ocr, stil, LISTE, **weitere)

    def test_bekannte_namen(self):
        karten = ("Iron Willpower\nRaises Max HP", "Infinite Magazine\nFirearm rounds", "Hypernova\nSkill hits")
        self.assertEqual(self.beste("waffe", *karten)[0]["platz"], 2)
        self.assertEqual(self.beste("skill", *karten)[0]["name"], "Hypernova")
        self.assertEqual(len(self.beste("waffe", *karten)), 3)

    def test_onslaught_karten(self):
        namen = LISTE["onslaught"]
        liste = LISTE | {"namen": namen}
        self.assertEqual(len(namen), 48)
        for name, punkte in namen.items():
            for text in name, name.replace("l", "I", 1):  # auch mit Lesefehler keine Verwechslung ähnlicher Namen
                self.assertEqual([einfach.bewerten([text], stil, liste) for stil in einfach.STILE], [(p, name) for p in punkte])

    def test_unbekannte_deutsche_karten(self):
        karten = ("Karte A\nFertigkeitsstärke +20 %", "Karte B\nSchusswaffen-ANG +20 %", "Karte C\nMax. LP +20 %")
        self.assertEqual(self.beste("waffe", *karten)[0]["platz"], 2)
        self.assertEqual(self.beste("skill", *karten)[0]["platz"], 1)

    def test_descendant(self):
        karten = ("Karte A\nFire Skill Power +20%", "Karte B\nChill Skill Power +20%", "Karte C\nFusion Skill +20%")
        for eigene, platz in (({"Feuer", "Tech"}, 1), ({"Kälte", "Tech"}, 2), ({"Gift", "Fusion"}, 3)):
            k = self.beste("skill", *karten, eigene=eigene)
            self.assertEqual((k[0]["platz"], len(k)), (platz, 3))
        self.assertEqual(einfach.passung("Fertigkeit, Feuerrate, Fire Rate", {"Gift"}, "skill"), 0)

    def test_waffe(self):
        karten = ("Karte A\nImpact Rounds\nFirearm ATK +20%", "Vital Shot\nSniper attacks\nadd damage",
                  "Karte C\nGeneral Rounds\nFirearm ATK +20%")
        for waffe, platz in (("Revolver", 1), ("Scharfschützengewehr", 2), ("Sturmgewehr", 3)):
            k = self.beste("waffe", *karten, eigene={waffe, einfach.MUNITION_VON[waffe]})
            self.assertEqual((k[0]["platz"], len(k)), (platz, 3))
        self.assertEqual(set(einfach.MUNITION_VON), set(einfach.WAFFENARTEN))
        self.assertEqual(set(einfach.MUNITION_VON), set(einfach.WAFFEN_EN))
        self.assertEqual(set(einfach.MUNITION_VON.values()), set(einfach.MUNITION_EN))
        for regel in LISTE["nur_mit_waffe"].values():
            self.assertLessEqual(set(regel["waffen"]), set(einfach.WAFFENARTEN))

    def test_schlechte_karten_bleiben_karten(self):
        k = self.beste("waffe", "Karte A\nFoo Bar", "Karte B\nMax HP +5%", "Karte C\nLorem Ipsum")
        self.assertEqual((k[0]["platz"], k[0]["punkte"], len(k)), (2, 1, 3))

    def test_kombi_und_erfahrung(self):
        karten = ("Karte A\nFirearm ATK\nWeak Point", "Karte B\nFirearm ATK\nReload", "Karte C\nFoo Bar\nMulti-Hat")

        def punkte(lauf, läufe):
            return {c["platz"]: c["punkte"] for c in self.beste("waffe", *karten, lauf=lauf, läufe=läufe)}
        ohne = punkte([], [])
        self.assertEqual(punkte([{"name": "X", "merkmale": ["Schwachpunkt"]}] * 5, [])[1], ohne[1] + 2)
        mit_b, ohne_b = ([{"karten": [name], "gut": gut} for gut in (True, False)] for name in ("Karte B", "X"))
        self.assertEqual(punkte([], [mit_b[0]] * 9 + [ohne_b[1]] * 9)[2], ohne[2] + 2)
        self.assertEqual(punkte([], [mit_b[1]] * 9 + [ohne_b[0]] * 9)[2], ohne[2] - 2)
        self.assertEqual(punkte([], [mit_b[1], ohne_b[0]])[2], ohne[2] - 1)  # ein Lauf: höchstens ein Punkt
        self.assertEqual(punkte([], [{"karten": ["Karte C"], "gut": True}, ohne_b[1]])[3], 0)
        # Gingen alle Läufe gleich aus oder war die Karte immer dabei, lag es nicht an ihr.
        for läufe in ([mit_b[1]] * 3, [mit_b[0]] * 3, [mit_b[1], ohne_b[1]], mit_b):
            self.assertEqual(punkte([], läufe), ohne)

    def test_schwache_karten_steigen_nicht_durch_kombis(self):
        k = self.beste("skill", "Heavy Swordsmanship\nMelee ATK", "Foo\nBar", lauf=[{"name": "X", "merkmale": ["Nahkampf"]}] * 3)
        self.assertEqual(k[0]["punkte"], 1)

        hp = [{"name": "X", "merkmale": ["LP"]}] * 3
        k = self.beste("waffe", "Iron Willpower\nMax HP +50%", "Foo\nBar", lauf=hp)
        self.assertLessEqual(k[0]["punkte"], LISTE["neu_würfeln_bis"]["Selten"][0])  # weiter neu würfeln

    def test_kombi_nur_mit_passendem_wert(self):
        def punkte(stil, karte, *lauf):
            k = self.beste(stil, "Karte A\n" + karte, "Foo\nBar", lauf=lauf)
            return next(c["punkte"] for c in k if c["platz"] == 1)
        skill, waffe = ({"name": "X", "merkmale": einfach.merkmale([t])} for t in
                        ("Skill Critical Hit Rate", "Firearm Critical Hit Rate"))
        karte = "Firearm ATK +20%\nFirearm Critical Hit Rate +20%"
        self.assertEqual(punkte("waffe", karte, skill), punkte("waffe", karte))
        self.assertEqual(punkte("waffe", karte, waffe), punkte("waffe", karte) + 1)
        magazin, endlos = ({"name": n, "merkmale": ["Magazin"]} for n in ("X", "Infinite Magazine"))
        karte = "Firearm ATK +20%\nReload Time -20%"
        self.assertEqual(punkte("waffe", karte, magazin), punkte("waffe", karte) + 1)
        self.assertEqual(punkte("waffe", karte, magazin, endlos), punkte("waffe", karte))

    def test_modulkarten(self):
        def punkte(*texte, stil="waffe", **weitere):
            return einfach.bewerten(texte, stil, LISTE, **weitere)
        self.assertEqual(punkte("Rifllng Reinforcement", "Foo"), (4, "Rifling Reinforcement"))
        self.assertEqual(punkte("Skill Concentration", "Foo", stil="skill")[0], 4)
        self.assertEqual(punkte("Skill Concentration", "Foo")[0], 0)
        standard, einschlag = (punkte(f"Better Insight ({m} Rounds)", "Foo") for m in ("General", "Impact"))
        self.assertEqual(standard[0], einschlag[0])  # beide für Schusswaffen, die gleichnamige Nahkampf-Fassung zählt nicht
        self.assertEqual(punkte("Better Insight (General Rounds)", "Foo", eigene={"Revolver", "Einschlag"})[0], 0)
        self.assertEqual(punkte("Better Insight (General Rounds)", "Foo", stil="skill", eigene={"Sturmgewehr", "Standard"})[0], 0)
        self.assertEqual(punkte("Overcharge Shield", "Foo", stil="skill")[0], 7)  # karten.json geht vor
        for werte in LISTE["module"].values():
            self.assertTrue(len(werte) == 2 and all(0 <= w <= 7 for w in werte))

    def test_unpassende_karten(self):
        def punkte(stil, eigene, *texte):
            return einfach.bewerten(texte, stil, LISTE, eigene)[0]
        # Ein passender Typ macht aus einer Skillkarte keine Waffenkarte.
        self.assertEqual(punkte("waffe", {"Fusion"}, "Enhancement Fusion Skill (Power)", "Fusion Skill Power +20%"), 0)
        # Der Zeilenumbruch im Namen wird als "Non- Attribute" gelesen.
        for eigene, richtig in (({"Elektro"}, 0), ({"Attributlos"}, 7)):
            self.assertEqual(punkte("skill", eigene, "Skill Concentration (Non- Attribute)", "Foo"), richtig)
        # "Master"-Karten erhöhen auch die Stärke aller übrigen Fertigkeiten.
        for text, richtig in (("Base Skill Power boost ratio +44%", 4), ("Fire Skill Power Boost Ratio +19%", 0)):
            self.assertEqual(punkte("skill", {"Gift"}, "Fire Master", text), richtig)
        for waffe, munition, karte in (("Revolver", "Einschlag", "Impact"), ("Schrotflinte", "Hochleistungs", "High-Power")):
            for name in ("Better Insight", "Fire Conductor", "Fire Enhancement"):
                schuss, nahkampf, fremd = (punkte("waffe", eigene, f"{name} ({karte} Rounds)", f"{art} ATK +26%") for eigene, art in (
                    ({waffe, munition}, "Firearm"), ({waffe, munition}, "Melee Weapon"), ({"Pistole", "Standard"}, "Firearm")))
                self.assertGreaterEqual(schuss, 7)
                self.assertEqual((nahkampf, fremd), (0, 0))

    def test_nachteile(self):
        for gelesen, richtig in (("-5096", "-50%"), ("-10096[x]", "-100%[x]"), ("+2500/0", "+250%"), ("+509'0 [x]", "+50% [x]"),
                                 ("196%", "196%"), ("96s", "96s")):
            self.assertEqual(einfach.PROZENT.sub("%", gelesen), richtig)
        self.assertEqual(einfach.nachteile("Skill Power +1,200%[+] Max MP -25%[x] Skill Cooldown -30%[+]"), {"MP": (25, "Max MP -25%")})
        self.assertEqual(set(einfach.nachteile("Skill Cooldown 30%[+]")), {"Abklingzeit"})
        self.assertEqual(einfach.nachteile("target DEF -30%[x], Skill Effect Range 125%[+]"), {})
        self.assertEqual(set(einfach.nachteile("Fertigkeitsstärke-Modifikator -20 %[+]")), {"Fertigkeitsstärke"})
        fest = einfach.nachteile("Passive Skill Power +468%[+], but Critical Hit Damage is fixed at 100%")
        self.assertEqual(fest, {"Fertigkeiten-Krit": (100, "Critical Hit Damage is fixed at 100%")})
        self.assertEqual(set(einfach.nachteile("Consumes -2,500 Energy Shield per second")), {"Schild"})
        self.assertEqual(einfach.stärken("Skill 2 Enhancement (Critical Hit)"), ["Fertigkeiten-Krit"])
        self.assertEqual(einfach.stärken("Firearm Critical Hit Damage 100%[x]"), ["Schusswaffen-Krit"])
        k = self.beste("skill", "Foo Bar\nSkill Power +468%, but\nCritical Hit Damage\nis fixed at 100%", "Karte B\nMax HP +5%")
        self.assertEqual([(c["platz"], c["punkte"], bool(c["schwächt"])) for c in k], [(2, 1, False), (1, 0, True)])
        # Ein Nachteil gibt keine Pluspunkte ...
        self.assertEqual(einfach.bewerten(["Foo", "Skill Power -50%[x]"], "skill", LISTE)[0], 0)
        # ... und wiegt umso mehr, je mehr Karten im Lauf darauf aufbauen.
        karten = ("Compressed Magazine\nFirearm ATK +456%\nRounds per Magazine -50%", "Foo Bar\nFirearm ATK +5%")

        def punkte(*lauf):
            return next(k for k in self.beste("waffe", *karten, lauf=lauf) if k["platz"] == 1)
        magazin = {"name": "X", "merkmale": [], "stärken": ["Magazin"]}
        self.assertEqual((punkte()["punkte"], punkte()["schwächt"]), (8, []))
        self.assertEqual(punkte(magazin)["punkte"], 6)
        self.assertEqual(punkte(*[magazin] * 3)["punkte"], 2)
        self.assertIn("Rounds per Magazine", punkte(magazin)["schwächt"][0])
        self.assertEqual(punkte(magazin, {"name": "Infinite Magazine", "merkmale": [], "stärken": []})["punkte"], 8)
        k = self.beste("waffe", *karten, lauf=[magazin] * 3, eigene={"Magazin egal"})[0]
        self.assertEqual((k["platz"], k["punkte"], k["schwächt"]), (1, 8, []))
        nur_magazin = self.beste("waffe", "Foo Bar\nRounds per Magazine 66%", "Foo\nBar", lauf=[
            {"name": "Infinite Magazine", "merkmale": []}])
        self.assertEqual(nur_magazin[0]["punkte"], 0)
        self.assertEqual(punkte({"name": "alt", "merkmale": []})["punkte"], 8)  # gespeichert vor dieser Änderung

    def test_magazin_egal(self):
        egal = {n for n in einfach.wissen.descendant_namen() if "Magazin egal" in einfach.wissen.eigenschaften(n)}
        self.assertLessEqual({"Raven", "Gley", "Ultimate-Gley", "Ajax", "Ultimate-Ajax", "Serena"}, egal)
        self.assertFalse({"Hailey", "Enzo", "Bunny"} & egal)

    def test_nachteile_aus_nexon_daten(self):
        for text, werte in (("VER +164 %[x] Modifikator des ausgeteilten SDN -7 %[+]", {"Schaden"}),
                            ("Modifikator des erhaltenen Schadens -13.5 %[+]", set()),
                            ("Bewegungstempo und Schusswaffen-ANG (Explosion) -22 %[+]", {"Schusswaffen-ANG"}),
                            ("Rounds per Magazine +39%[x] Weak Point Damage -10%[x]", {"Schwachpunkt"}),
                            ("Munition pro Magazin +39 %[x] Schwachpunktschaden -10 %[x]", {"Schwachpunkt"}),
                            ("Setzt max. LP auf 1 fest und erhöht max. Schild um 26.8 %[x]", {"LP"}),
                            ("Fixes Max Shield at 1, and increases Max HP by 19.8%[x]", {"Schild"}),
                            ("When using skill, consumes 4%[x] of Max HP and recovers 9%[x] of Max Shield", {"LP"}),
                            ("Verbraucht 4%[x] der max. LP und stellt 9 %[x] des max. Schildes wieder her", {"LP"}),
                            ("Verbraucht bei einem Fertigkeitsangriff den gesamten Schild", {"Schild"}),
                            ("abhängig vom verbrauchten Schild", set()), ("MP is no longer consumed", set()),
                            ("Es werden keine MP mehr verbraucht", set())):
            self.assertEqual(set(einfach.nachteile(text)), werte, text)
        for text, werte in (("Nachladezeit-Modifikator +30 %", set()), ("Reload Time Modifier -30%", {"Nachladen"}),
                            ("Reload Time +30%", {"Nachladen"}), ("Decreases Max HP by 50%", {"LP"}),
                            ("Increases DEF by 900%, then decreases DEF by 80%", set()), ("Reduces Skill Cooldown by 20%", set()),
                            ("DMG against enemies. Max HP -50%", {"LP"}), ("enemy DEF -30%", set())):
            self.assertEqual(set(einfach.nachteile(text)), werte, text)
        self.assertEqual(einfach.wunsch_treffer("Movement Speed -20%", {"Tempo": 1})[0], 0)
        self.assertEqual(einfach.ähnlich("Hypemova", ("Hypernova", "Overcharge")), "Hypernova")
        for text, soll in (("Outgoing DMG +30%", 4), ("Upon defeating an enemy with a skill, Firearm ATK +40%", 0)):
            self.assertEqual(einfach.bewerten(["Foo", text], "skill", LISTE)[0], soll, text)
        self.assertEqual(einfach.ohne_nachteile("Skill Critical Hit Rate -140%[x]"), "[x]")
        for text in ("the firearm's base Weak Point Damage is fixed at 100%",
                     "Der Basis-Schwachpunktschaden der Waffe ist jedoch auf 100 % festgelegt"):
            self.assertEqual(einfach.FEST.search(text)[0], text)

    def test_grund(self):
        self.assertEqual(einfach.pluspunkt("Max MP -25%[x], Skill Power +20%, Skill Duration 9%", "skill"), "Skill Power")
        self.assertEqual(einfach.pluspunkt("Skill Power +20%", "waffe"), "")
        app = einfach.App.__new__(einfach.App)
        app.wahl = {"sprache": "Deutsch", "build": "Skill", "held": "Bunny", "waffe": "Pistole"}
        gut, fest = ({"mitte": x, "punkte": p, "schwächt": s, "gut": g} for x, p, s, g in (
            (620, 7, [], "Skill Power"), (960, 0, ["Critical Hit Damage is fixed at 100%"], "")))
        bild = Image.new("RGB", (1920, 1080))

        def texte(karten, würfe=0):
            return [m[1] for m in app.markierungen(karten, würfe, "", (0, 0, 1920, 1080), bild)[0]]
        self.assertEqual(texte([gut, fest]), ["✔ Nimm diese\nGut: Skill Power",
                                              "✖ Nicht nehmen\nCritical Hit Damage is fixed at 100%"])
        self.assertEqual(texte([gut | {"gut": ""}]), ["✔ Nimm diese\nBeste Karte für Skill"])
        self.assertEqual(texte([fest]), ["⚠ Am wenigsten schlecht\nCritical Hit Damage is fixed at 100%"])
        self.assertEqual(texte([gut | {"punkte": 3}], 2), ["↻ Neu würfeln (noch 2)\nNichts Gutes dabei"])
        self.assertEqual(texte([gut | {"platz": 1}], 2), ["↻ Neu würfeln (noch 2)\nKarte 1 geht, aber da ist mehr drin"])
        self.assertEqual(len(texte([gut | {"platz": 1, "schwächt": ["Max HP -50%"]}], 2)), 1)  # nicht zugleich "geht" und rot
        app.wahl["held"] = None
        self.assertIn("Ungenau", texte([gut])[0])

    def test_wünsche(self):
        def punkte(stil, karte, eigene=frozenset(), lauf=(), **wunsch):
            wunsch = {k.replace("_", " "): v for k, v in wunsch.items()}
            k = self.beste(stil, karte, "Foo\nBar", eigene=eigene, lauf=lauf, wunsch=wunsch)
            return next((c["punkte"], c["gut"], c["schwächt"]) for c in k if c["platz"] == 1)
        skill3 = "Skill 3 Enhancement (Power)\nSkill Power +50%"
        ohne = punkte("skill", skill3)[0]
        self.assertEqual(punkte("skill", skill3, Skill_3=1)[0], ohne + 2)
        self.assertEqual(punkte("skill", skill3, Skill_3=1, Stärke=1)[0], ohne + 4)
        self.assertLessEqual(punkte("skill", skill3, Skill_3=-1)[0], 1)
        self.assertEqual(punkte("skill", skill3, Skill_1=-1)[0], ohne)
        hp = "Iron Willpower\nMax HP +50%"
        self.assertEqual(punkte("skill", hp, LP=1)[:2], (4, "Max HP"))
        # Der Nachteil einer Karte zählt nicht, wenn der Wert egal ist, und doppelt, wenn er wichtig ist.
        karte = "Compressed Magazine\nFirearm ATK +456%\nRounds per Magazine -50%"
        lauf = [{"name": "X", "merkmale": [], "stärken": ["Magazin"]}] * 3
        self.assertEqual(punkte("waffe", karte, lauf=lauf, Magazin=-1)[::2], (8, []))
        for eigene in (frozenset(), {"Magazin egal"}):
            self.assertEqual(punkte("waffe", karte, eigene, Magazin=1)[::2], (4, ["Rounds per Magazine -50%"]))
        # Wünsche retten weder fremde Elemente noch feste Werte.
        self.assertEqual(punkte("skill", "Foo Fire Skill\nFire Skill Power +50%", {"Kälte"}, Stärke=1)[0], 0)
        self.assertEqual(punkte("skill", "Foo\nSkill Power +50%\nMax HP is fixed at 1", Stärke=1)[0], 0)

    def test_feste_werte_sind_immer_wertlos(self):
        lauf = [{"name": "X", "merkmale": ["Krit"], "stärken": []}] * 2
        # Der deutsche Wortlaut "ist jedoch auf 100 % festgelegt" stammt aus Nexons Moduldaten.
        for fest in ("Skill Power +468%, but\nCritical Hit Damage\nis fixed at 100%",
                     "Fertigkeitsstärke +468 %\nKrit-Schaden ist jedoch\nauf 100 % festgelegt"):
            for name in ("Foo Bar", "Hypernova"):  # auch eine sonst sehr gute Karte
                k = self.beste("skill", f"{name}\n{fest}", "Karte B\nMax HP +5%", lauf=lauf,
                               läufe=[{"karten": [name], "gut": True}] * 2)
                self.assertEqual([(c["platz"], c["punkte"], bool(c["schwächt"])) for c in k], [(2, 1, False), (1, 0, True)])

    def test_echte_auswahl(self):
        """Echte Ausschnitte (Kartentexte, grüne Punkte, Anzeige am Rand), der Rest des Bilds ist schwarz."""
        with Image.open(einfach.ORDNER / "test_auswahl.png") as datei:
            bild = datei.convert("RGB")
        k = einfach.beste_karte(bild, self.ocr, "skill", LISTE)
        self.assertEqual([(c["platz"], c["name"], c["punkte"]) for c in k], [
            (3, "Overcharge Shield", 7), (1, "Heavy Swordsmanship", 1),
            (2, "Passive Skill Enhancement (No Critical Hit)", 0)])
        self.assertEqual(k[2]["schwächt"], ["Critical Hit Damage is fixed at 100%"])
        self.assertEqual(einfach.würfe_übrig(bild), 2)
        self.assertEqual(einfach.offene_auswahlen(self.ocr.lesen(bild.crop((1540, 570, 1840, 620)))), 0)

    def test_lange_namen(self):
        k = self.beste("waffe", "Better Insight|(General Rounds)\nFirearm Critical Hit\nRate +20%",
                       "Skill Enhancement: Weak|Point Analysis\nWhen landing a hit", "Rock Smash\nMax HP +5%")
        self.assertEqual({c["platz"]: c["name"] for c in k},
                         {1: "Better Insight (General Rounds)", 2: "Skill Enhancement: Weak Point Analysis",
                          3: "Rock Smash"})

    def test_getrennte_wörter_sind_eine_karte(self):
        def z(links, oben, rechts, text):
            return {"links": links, "oben": oben, "rechts": rechts, "unten": oben + 17, "text": text}
        b = einfach.blöcke([z(130, 20, 190, "Karte A"), z(135, 62, 260, "Rounds ATK"), z(60, 64, 125, "General"),
                             z(470, 20, 530, "Karte B")], 1080)
        self.assertEqual([k["texte"] for k in b], [["Karte A", "General Rounds ATK"], ["Karte B"]])

    def test_abklingzeit_in_klammern_ist_kein_bonus(self):
        self.assertEqual(einfach.bewerten(["Karte", "Foo (Cooldown 1s)"], "skill", LISTE)[0], 0)
        self.assertEqual(einfach.bewerten(["Karte", "Skill Cooldown -10%"], "skill", LISTE)[0], 7)

    def test_überschrift_und_würfe(self):
        for zahl, würfe in ((1, 0), (2, 1), (3, 3)):
            bild = auswahl("Karte A\nFoo", "Karte B\nBar", zahl=zahl, würfe=würfe)
            self.assertEqual((einfach.kopf_lesen(bild, self.ocr), einfach.würfe_übrig(bild)), (zahl, würfe))
        for würfe in range(4):  # auf grünem Boden zählen nur Punkte mit dunklem Ring
            bild = Image.new("RGB", (1920, 1080), "#28c85a")
            for i in range(würfe):
                x, stift = 960 + (i - (würfe - 1) / 2) * 20, ImageDraw.Draw(bild)
                stift.ellipse((x - 8, 940, x + 8, 956), fill="#1c4036")
                stift.ellipse((x - 4, 944, x + 4, 952), fill=(1, 248, 158))
            self.assertEqual(einfach.würfe_übrig(bild), würfe)
        # Echter Ausschnitt mit Eiszapfen hinter der Schrift: Windows las "SeleCtMariable Code".
        with Image.open(einfach.ORDNER / "test_titel.png") as eis:
            self.assertEqual(einfach.offene_auswahlen(self.ocr.lesen(einfach.nur_weiß(eis))), 1)
        for text in ("Variablencode auswählen: 2", "Variable Codes auswählen: 2"):  # deutsche Fassung ungeprüft
            self.assertEqual(einfach.offene_auswahlen([{"text": text}]), 2)
        self.assertIsNone(einfach.offene_auswahlen([{"text": "Time Limit 04:37"}]))
        self.assertEqual(self.beste("waffe"), [])

    def test_ende_am_ergebnisbildschirm(self):
        """Echte Ausschnitte. Wer ihn schnell öffnet, sieht das Banner davor nur kurz: Titel und Leiste müssen beide allein reichen."""
        with Image.open(einfach.ORDNER / "test_ende.png") as datei:
            bild = datei.convert("RGB")
        for stelle in ((0, 0, 1920, 540), (0, 540, 1920, 1080)):
            halb = Image.new("RGB", bild.size)
            halb.paste(bild.crop(stelle), stelle[:2])
            self.assertTrue(einfach.lauf_vorbei(halb, self.ocr), stelle)
        self.assertFalse(einfach.lauf_vorbei(Image.new("RGB", bild.size), self.ocr))

    def test_würfe_bei_hellem_bild(self):
        bild = Image.open(Path(__file__).with_name("test_auswahl.png")).convert("RGB")
        for hell in (0.6, 1, 1.2, 1.4):
            self.assertEqual(einfach.würfe_übrig(ImageEnhance.Brightness(bild).enhance(hell)), 2, hell)

    def test_seitenverhältnisse(self):
        spiel = auswahl("Hypernova\nFoo", "Powder Keg\nBar")
        balken = Image.new("RGB", (1920, 1200))
        balken.paste(spiel, (0, 60))
        erweitert = spiel.resize((2133, 1200)).crop((106, 0, 2026, 1200))
        for bild, passt, bereich in ((spiel, 0, (5, 7, 1925, 1087)), (balken, 0, (5, 67, 1925, 1147)),
                                     (erweitert, 1, (5, 7, 1925, 1207))):
            alle = einfach.lagen(bild, (5, 7, 5 + bild.width, 7 + bild.height))
            self.assertEqual([einfach.kopf_lesen(b, self.ocr) for b, _ in alle],
                             [1 if i == passt else None for i in range(len(alle))])
            self.assertEqual((einfach.würfe_übrig(alle[passt][0]), alle[passt][1]), (2, bereich))

    def test_rest_am_rand(self):
        for höhe in (720, 1080, 2160):
            for breite, rechts in ((1920, 1920), (2560, 2560), (2560, 2240)):  # Breitbild: Bildrand oder 16:9-Mitte
                bild = Image.new("RGB", (breite, 1080), "#30343a")
                ImageDraw.Draw(bild).text((rechts - 208, 595), "Select Variable Code: 2", "#8a8d92",
                                          ImageFont.truetype("segoeui.ttf", 18), "mm")
                bild = bild.resize((round(breite * höhe / 1080), höhe))
                self.assertEqual(einfach.rest_lesen(bild, self.ocr), 2, (höhe, breite, rechts))

    def test_gleiche_namen(self):
        self.assertTrue(einfach.gleiche_namen(["Multi-Piercing Trigger"], ["Mu Iti-Piercing Trigger"]))
        self.assertFalse(einfach.gleiche_namen(["Hypernova", "Overcharge"], ["Hypernova", "Last Stand"]))
        self.assertFalse(einfach.gleiche_namen(["Hypernova"], ["Hypernova", "Last Stand"]))

    def test_dunkel_und_klein(self):
        karten = ("Hypernova\nFoo", "Mental Focus\nBar", "Powder Keg\nFoo")
        for ändern in (lambda b: b.point(lambda wert: wert * 0.6), lambda b: b.resize((1600, 900))):
            bild = ändern(auswahl(*karten, würfe=2))
            self.assertEqual((einfach.kopf_lesen(bild, self.ocr), einfach.würfe_übrig(bild)), (1, 2))
            self.assertTrue(einfach.karten_bekannt(bild, self.ocr, LISTE))
        self.assertFalse(einfach.karten_bekannt(auswahl(), self.ocr, LISTE))


class Texte(unittest.TestCase):
    def test_bilder_für_jeden_descendant(self):
        bilder = einfach.wissen.bilder()
        self.assertEqual(set(bilder), set(einfach.wissen.descendant_namen()))
        for name, adressen in bilder.items():  # Bild, Skill 1 bis 4, Passiv
            self.assertEqual(len([a for a in adressen if a.startswith("https://open.api.nexon.com/")]), 6, name)

    def test_beide_sprachen_haben_dieselben_platzhalter(self):
        for schlüssel, texte in einfach.TEXTE.items():
            deutsch, englisch = (sorted(re.findall(r"{.*?}", t)) for t in texte)
            self.assertTrue(all(texte), schlüssel)
            self.assertEqual(deutsch, englisch, schlüssel)

    def test_jeder_text_im_fenster_ist_da(self):
        html = (einfach.ORDNER / "fenster.html").read_text(encoding="utf-8")
        gebraucht = set(re.findall(r'data-t="(\w+)"', html)) | set(re.findall(r"\bs\.t\.(\w+)", html))
        for name, werte in (("mut", einfach.WÜRFELN), ("build", einfach.BUILDS), ("ausgabe", ("Overlay", "Stimme", "Fenster")),
                            ("erkennung", ("Auto", "F8")), ("größe", einfach.GRÖSSEN), ("teilen", ("unterwegs", "da", "fehler", "löscht"))):
            gebraucht |= {f"{name}_{wert}" for wert in werte}
        fragen = re.findall(r'"(\w+)"', re.search(r'\["start", "farben".*?\]', html)[0])
        gebraucht |= {f"hilfe_{f}{teil}" for f in fragen for teil in ("", "_text")}
        self.assertGreater(len(gebraucht), 150)
        self.assertLessEqual(gebraucht, einfach.TEXTE.keys())
        self.assertEqual([t.count("\n") for t in einfach.TEXTE["hilfe_farben_text"]], [3, 3])  # je Zeile eine Farbe

    def test_themen_sind_vollständig_und_lesbar(self):
        css = (einfach.ORDNER / "designs.css").read_text(encoding="utf-8")

        def farben(kopf):
            return dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6});", css.split(kopf + "] {", 1)[1].split("}", 1)[0]))

        def hell(farbe):
            r, g, b = (k / 12.92 if k <= 0.04045 else ((k + 0.055) / 1.055) ** 2.4
                       for k in (w / 255 for w in bytes.fromhex(farbe[1:])))
            return 0.2126 * r + 0.7152 * g + 0.0722 * b

        paare = [("schrift", f) for f in ("grund", "seite", "feld", "feld-hell", "gewählt", "nimmt-auf")] + [("auf-blau", f) for f in ("blau-tief", "blau-hell")]
        paare += [("auf-gold", "gold")] + [("leise", f) for f in ("grund", "seite", "feld", "feld-hell")]
        paare += [(v, f) for v in ("gold", "rot", "blau") for f in ("seite", "feld")]
        paare += [(f"stufe-{i}", f) for i in range(1, 5) for f in ("feld", "feld-hell")]
        for thema, grund in einfach.THEMEN.items():
            f = farben("[data-thema=Visier") | farben(f"[data-thema={thema}")
            self.assertEqual(f["grund"], grund, thema)
            for vorn, hinten in paare:
                a, b = sorted((hell(f[vorn]), hell(f[hinten])))
                self.assertGreaterEqual((b + 0.05) / (a + 0.05), 4.5, f"{thema}: {vorn} auf {hinten}")

    def test_seite_hat_design_und_alle_schriften(self):
        """Das Fenster lädt keine Dateien neben sich: Fehlt eine Schrift, merkte es sonst niemand."""
        html = einfach.seite_laden("Kartentisch")
        self.assertIn('data-thema="Kartentisch"', html)
        self.assertNotIn("url(schriften/", html)
        self.assertNotIn("designs.css\"", html)
        for datei in (einfach.ORDNER / "schriften").glob("*.woff2"):
            self.assertIn(f"url(schriften/{datei.name})", (einfach.ORDNER / "designs.css").read_text(encoding="utf-8"))
            self.assertTrue((datei.parent / f"{datei.stem.split('-')[0]}-Lizenz.txt").exists(), datei.name)


class Zeitverhalten(unittest.TestCase):
    """App.auswerten mit künstlicher Uhr und vorgegebener Lesung: (Überschrift offen, Helligkeit, Name der ersten Karte)."""

    def tipps(self, *bilder, abstand=0.2):
        app, uhr, gesagt = einfach.App.__new__(einfach.App), mock.Mock(), []
        app.liste, app.läufe, app.eigene, app.angebot, app.gelesen, app.karten, app.marken = LISTE, [], set(), [], [], [], None
        app.wahl = {"sprache": "Deutsch", "held": None, "build": "Waffe", "ausgabe": "Stimme", "lauf": [], "zuletzt": 0, "bewerten": "An"}
        app.gesehen = app.lesbar = app.hell = app.offen = app.lage = 0
        app.gezählt, app.letzter, app.overlay, app.ocr = True, None, mock.Mock(), None
        app.auf = False
        app.geladen = False
        app.ausgeben = lambda text, *rest: gesagt.append((round(uhr.monotonic() - 100, 1), text))
        for i, (offen, hell, name) in enumerate(bilder):
            uhr.monotonic.return_value = 100 + i * abstand
            karten = [{"name": n, "platz": p, "punkte": 5 - p, "schwächt": [], "gut": "", "mitte": 620 + 340 * p, "merkmale": [],
                       "stärken": []} for p, n in enumerate((name, "Foo"), 1)] if name else []
            with (mock.patch.object(einfach, "time", uhr), mock.patch.object(einfach, "beste_karte", return_value=karten),
                  mock.patch.object(einfach, "spielfenster", return_value=(0, 0, 1920, 1080)),
                  mock.patch.object(einfach.ImageGrab, "grab", return_value=auswahl()),
                  mock.patch.object(einfach.win32api, "GetCursorPos", return_value=(0, 0)),
                  mock.patch.object(einfach, "kopf_lesen", return_value=offen),
                  mock.patch.object(einfach, "kopf_helligkeit", return_value=hell)):
                app.auswerten(False)
        return gesagt, app

    def test_einblenden_beim_start(self):
        gesagt, _ = self.tipps(*[(1, 130, None)] * 3, *[(1, 250, "Hypernova")] * 3)
        self.assertEqual([t for t, _ in gesagt], [0.8])
        self.assertEqual(self.tipps(*[(1, 130, None)] * 18)[0], [(3.0, "Karten nicht lesbar. Drück F8 für einen neuen Versuch.")])

    def test_wackelnde_lesung(self):
        gesagt, _ = self.tipps(*[(1, 250, n) for n in ("Hypernova", "Quatsch")] * 10)
        self.assertGreaterEqual(gesagt[0][0], 3)

    def test_ausblenden_ändert_das_angebot_nicht(self):
        gesagt, app = self.tipps(*[(1, 250, "Hypernova")] * 2, *[(1, h, "Firearm ATK") for h in (220, 190, 160)])
        self.assertEqual((len(gesagt), app.angebot[0]["name"]), (1, "Hypernova"))


class Lauf(unittest.TestCase):
    def test_vergessener_lauf_zählt_nicht_weiter(self):
        for minuten, übrig in ((15, 1), (25, 0)):
            app = mock.Mock(wahl={"lauf": [{"name": "X"}], "zuletzt": time.time() - minuten * 60, "held": None,
                                  "build": "Skill", "ausgabe": "Stimme", "fertig": [], "bewerten": "An"}, läufe=[], gezählt=True, offen=1, gelesen=[], auf=False,
                            lesbar=time.monotonic(), gesehen=0, hell=0, lage=0, angebot=[], liste=LISTE, eigene=set())
            app.neuer_lauf = lambda: einfach.App.neuer_lauf(app)
            app.lauf_fertig = lambda: einfach.App.lauf_fertig(app)
            with mock.patch.multiple(einfach, spielfenster=lambda: (0, 0, 1920, 1080),
                                     ImageGrab=mock.Mock(grab=mock.Mock(return_value=auswahl())),
                                     kopf_lesen=mock.Mock(return_value=1), beste_karte=mock.Mock(return_value=[])):
                einfach.App.auswerten(app, False)
                self.assertEqual(len(einfach.beste_karte.call_args[0][5]), übrig)


def einfach_karten(namen):
    return [{"name": n, "platz": i + 1, "mitte": 620 + 340 * i, "punkte": 5 - i, "merkmale": [], "stärken": [], "schwächt": [], "gut": ""}
            for i, n in enumerate(namen)]


class Kartennamen(unittest.TestCase):
    def test_lange_namen_ganz(self):
        for gelesen, ganz in (("Better Insight (General", "Better Insight (General Rounds)"), ("Annihilation Bullet (Multi-", "Annihilation Bullet (Multi-Hit)"),
                              ("Annihilation Bullet (Multi- Hit)", "Annihilation Bullet (Multi-Hit)"), ("Annihilation Bullet (Firearm", "Annihilation Bullet (Firearm and Explosive ATK)"),
                              ("Mu Iti-Piercing Trigger (Special Rounds)", "Multi-Piercing Trigger (Special Rounds)"), ("Better Insight (Gener Rounds)", "Better Insight (General Rounds)"),
                              ("Annihilation Bullet (Critical", "Annihilation Bullet (Critical Hit)"), ("Enhancement Fusion Skill (Critical)", "Enhancement Fusion Skill (Critical)"),
                              ("Skill 4 Enhancement (No", "Skill 4 Enhancement (No Critical Hit)"), ("Skill Concentration (Non- Attribute)", "Skill Concentration (Non-Attribute)"),
                              ("Enhancement Dimension Skill (Critical)", "Enhancement Dimension Skill (Critical)"), ("Hypernova", "Hypernova"),
                              ("Anvisierte Verwundbarkeit (Spezialmunition)", "Anvisierte Verwundbarkeit (Spezialmunition)")):
            self.assertEqual(einfach.ganzer_name(gelesen), ganz)

    def test_ein_wort_mehr_ist_eine_andere_karte(self):
        self.assertEqual(einfach.bewerten(["Piercing Support Ammo", "Penetration 800[+]"], "waffe", LISTE)[1], "Piercing Support Ammo")
        self.assertEqual(einfach.bewerten(["Multi-Piercing Support Ammo"], "waffe", LISTE)[1], "Multi-Piercing Support Ammo")


class GenommeneKarte(unittest.TestCase):
    """Welche Karte im Lauf landet. Ein Bild ist hier (Zahl der Überschrift, Zahl am Rand, Karten)."""
    A, B = ("Hypernova", "Powder Keg", "Mental Focus"), ("Last Stand", "Overcharge", "Iron Willpower")
    LINKS, MITTE, RECHTS, AUSSEN = (620, 600), (960, 600), (1300, 600), (960, 900)

    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        for ziel, name, wert in (
                (einfach, "EINSTELLUNGEN", Path(ordner.name) / "e.json"), (einfach, "LÄUFE", Path(ordner.name) / "l.jsonl"),
                (einfach, "webview", mock.MagicMock()), (einfach, "Stimme", mock.MagicMock()),
                (einfach, "spielfenster", lambda: (0, 0, 1920, 1080)), (einfach, "kopf_lesen", lambda *_: self.bild[0]),
                (einfach, "offene_auswahlen", lambda _: self.bild[1]), (einfach, "beste_karte", self.karten),
                (einfach.ImageGrab, "grab", lambda *_, **__: Image.new("RGB", (1920, 1080))),
                (einfach.win32api, "GetCursorPos", lambda: self.maus)):
            ersatz = mock.patch.object(ziel, name, wert)
            ersatz.start()
            self.addCleanup(ersatz.stop)
        self.app, self.danach = einfach.App(), None
        self.app.overlay, self.app.ocr = mock.MagicMock(ende=0), mock.MagicMock()
        self.app.auswahl_anwenden()

    def karten(self, *_):
        namen = self.bild[2]
        self.maus = self.danach or self.maus  # Lesen dauert, die Maus ist inzwischen woanders
        return [{"name": n, "platz": i + 1, "mitte": 620 + 340 * i, "punkte": 5 - i, "merkmale": [], "stärken": [],
                 "schwächt": [], "gut": ""} for i, n in enumerate(namen)]

    def sehen(self, kopf, rand, karten=(), maus=AUSSEN, mal=1, danach=None):
        self.bild, self.maus, self.danach = (kopf, rand, karten), maus, danach
        for _ in range(mal):
            self.app.auswerten(False)

    def lauf(self):
        return [k["name"] for k in self.app.wahl["lauf"]]

    def test_maus_und_esc(self):
        self.sehen(1, None, self.A, self.RECHTS, 3)
        self.sehen(None, 1)  # Esc
        self.assertEqual(self.lauf(), [])
        self.sehen(1, None, self.A, self.RECHTS, 3)
        self.sehen(None, None)  # Rand noch nicht lesbar
        self.sehen(None, 0)
        self.sehen(1, None, self.B, self.AUSSEN, 3)
        self.sehen(None, 0)
        self.assertEqual(self.lauf(), ["Mental Focus", "Last Stand"])

    def test_klick_zählt_auch_zwischen_zwei_blicken(self):
        """Die Maus war nie auf einer Karte zu sehen, und kurz davor wurde noch gewürfelt."""
        self.sehen(1, None, self.A, self.AUSSEN, 3)
        self.maus = self.RECHTS
        self.app.klicks.merken()
        self.bild = (1, None, self.B)
        self.maus = self.AUSSEN
        with mock.patch.object(einfach, "beste_karte", lambda *_: einfach_karten(self.B)):
            self.app.karte_zählen()
        self.assertEqual(self.lauf(), ["Iron Willpower"])
        self.assertFalse(self.app.klicks.letzte)

    def test_klick_auf_reroll_ist_keine_wahl(self):
        self.sehen(1, None, self.A, self.AUSSEN, 3)
        self.maus = self.AUSSEN
        self.app.klicks.merken()
        self.assertFalse(self.app.klicks.letzte)
        self.maus = self.MITTE  # dann mit Esc zurück: Der Klick gilt nicht für die nächste Auswahl
        self.app.klicks.merken()
        self.sehen(None, 1)
        self.assertEqual((self.lauf(), len(self.app.klicks.letzte)), ([], 0))

    def test_angeklickte_karte_leuchtet_und_ist_unlesbar(self):
        self.sehen(1, None, self.A, self.AUSSEN, 3)
        self.maus = self.RECHTS
        self.app.klicks.merken()
        with mock.patch.object(einfach, "beste_karte", lambda *_: einfach_karten(self.A)[:2]):
            self.app.karte_zählen()
        self.assertEqual(self.lauf(), ["Mental Focus"])

    def test_bei_pause_und_nur_f8_zählen_klicks_nicht(self):
        self.sehen(1, None, self.A, self.AUSSEN, 3)
        self.assertTrue(self.app.klicks.offen())
        self.app.pause = True
        self.assertFalse(self.app.klicks.offen())
        self.app.pause = False
        with mock.patch.object(self.app, "nur_f8", return_value=True):
            self.assertFalse(self.app.klicks.offen())

    def test_schuss_gleich_nach_der_wahl(self):
        """Im Kampf steht die Maus in der Mitte, also genau auf der mittleren Karte."""
        self.sehen(1, None, self.A, self.AUSSEN, 3)
        kopf = [None, None, 1]  # gelesen wird der neueste Klick zuerst
        for self.maus in (self.RECHTS, self.MITTE, self.MITTE):
            self.app.klicks.merken()
        with mock.patch.object(einfach, "kopf_lesen", lambda *_: kopf.pop(0)):
            self.app.karte_zählen()
        self.assertEqual(self.lauf(), ["Mental Focus"])

    def test_alte_läufe_bleiben_in_der_datei_wie_sie_sind(self):
        """Das Teilen und das Umwerten finden einen Lauf nur, wenn er noch genau so dasteht."""
        läufe = [{"gut": True, "karten": ["Better Insight (General"]}, {"gut": True, "karten": ["Better Insight (General Rounds)"]},
                 {"gut": False, "karten": ["Foo"]}, {"gut": False, "karten": ["Foo"]}]
        gelernt = einfach.erfahrung(läufe)
        self.assertNotIn("Better Insight (General", gelernt)
        self.assertGreater(gelernt["Better Insight (General Rounds)"], 0)
        self.assertEqual(läufe[0]["karten"], ["Better Insight (General"])

    def test_klicks_nur_bei_offener_auswahl(self):
        """Im Kampf ist jeder Schuss ein Klick. Dann darf der Thread weder die Taste abfragen noch ein Bild machen."""
        offen, taste = False, mock.Mock(side_effect=[0, -32768, -32768, 0, -32768] + [0] * 1000)
        klicks = einfach.Klicks(lambda: offen)
        with mock.patch.object(einfach.win32api, "GetAsyncKeyState", taste), mock.patch.object(klicks, "merken") as merken:
            klicks.start()
            time.sleep(0.25)
            self.assertFalse(taste.called)
            offen = True
            time.sleep(0.6)
            klicks.ende.set()
            klicks.join(2)
        self.assertEqual(merken.call_count, 2)

    def test_maus_springt_nach_dem_klick(self):
        self.sehen(1, None, self.A, self.RECHTS, 2)
        self.sehen(1, None, self.A, self.RECHTS, danach=self.MITTE)
        self.sehen(None, 0)
        self.assertEqual(self.lauf(), ["Mental Focus"])

    def test_schnelle_wahl(self):
        self.sehen(1, None, self.A, self.AUSSEN, 3)
        self.sehen(1, None, self.B, self.RECHTS)  # neu gewürfelt und sofort genommen
        self.sehen(None, 0)
        self.sehen(1, None, self.A, self.MITTE)  # neue Auswahl, sofort genommen
        self.sehen(None, 0)
        self.assertEqual(self.lauf(), ["Iron Willpower", "Powder Keg"])

    def test_ausblenden_ist_keine_neue_auswahl(self):
        self.sehen(1, None, self.A, self.RECHTS, 2)
        for rest in (("Hypernova", "Overcharge"), ("ansion", "Buuet", "Liel")):
            self.sehen(1, None, rest, self.LINKS)
        self.sehen(None, 0)
        self.assertEqual(self.lauf(), ["Mental Focus"])

    def test_f10(self):
        self.sehen(2, None, self.A, self.LINKS, 3)
        self.sehen(1, None, self.B, self.LINKS, 3)
        self.assertEqual(self.lauf(), ["Hypernova"])
        self.app.andere_karte()  # berichtigt die vorige, die offene Auswahl zählt noch nicht
        self.assertEqual(self.lauf(), ["Powder Keg"])
        self.bild = (None, 0, ())
        self.app.andere_karte()  # Auswahl gerade zugegangen
        self.assertEqual(self.lauf(), ["Powder Keg", "Overcharge"])
        self.sehen(None, 0)
        self.app.andere_karte()
        self.assertEqual(self.lauf(), ["Powder Keg", "Iron Willpower"])
        self.app.lauf_beenden(True)
        self.sehen(1, None, self.A, self.LINKS, 3)
        self.app.andere_karte()  # noch nichts genommen
        self.assertEqual(self.lauf(), [])
        self.sehen(None, None)
        self.app.andere_karte()  # Rand noch nicht lesbar
        self.sehen(None, 0)
        self.assertEqual(self.lauf(), ["Powder Keg"])


class Overlay:
    """Merkt sich nur, was zu sehen wäre."""
    marken, ende = None, 0

    def __init__(self):
        self.rahmen = types.SimpleNamespace(winfo_viewable=lambda: self.marken is not None)

    def umrahmen(self, marken, f):
        self.marken, self.ende = marken, 1

    def zeigen(self, text):
        self.marken, self.ende = None, 1

    def weg(self):
        self.marken, self.ende = None, 0

    def frage_weg(self):
        pass


def rat(marke):
    """Der Text eines Schilds ohne Symbol und Grund."""
    return marke[1].split("\n")[0].split(" ", 1)[1]


GUT = ("Infinite Magazine\nFirearm rounds", "Hypernova\nSkill hits", "Iron Willpower\nRaises Max HP")
SCHLECHT = ("Heavy Swordsmanship\nMelee ATK", "Foo Bar\nMax HP +5%", "Manus Magna\nMelee ATK")


def kampf(offen=None):
    """Bild ohne Kartenauswahl. Rechts am Rand steht, wie viele Auswahlen noch offen sind."""
    bild = Image.new("RGB", (1920, 1080), "#30343a")
    if offen is not None:
        ImageDraw.Draw(bild).text((1690, 595), f"Select Variable Code: {offen}", fill="white", anchor="mm",
                                  font=ImageFont.truetype("segoeui.ttf", 22))
    return bild


class Ablauf(unittest.TestCase):
    """App.auswerten mit gemalten Bildern, echter Texterkennung und gestellter Uhr, ohne Fenster und Ton."""
    @classmethod
    def setUpClass(cls):
        cls.ocr = einfach.Texterkennung()
        cls.addClassCleanup(cls.ocr.prozess.stdout.close)
        cls.addClassCleanup(cls.ocr.schließen)

    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.uhr, self.maus = 1000, (0, 0)
        for ziel, name, wert in (
                (einfach, "EINSTELLUNGEN", Path(ordner.name) / "e.json"), (einfach, "LÄUFE", Path(ordner.name) / "l.jsonl"),
                (einfach, "Stimme", mock.Mock()), (einfach.webview, "create_window", mock.MagicMock()),
                (einfach, "spielfenster", lambda: (100, 50, 2020, 1130)),
                (einfach.ImageGrab, "grab", lambda *_, **__: self.bild),
                (einfach.win32api, "GetCursorPos", lambda: self.maus),
                (einfach, "time", types.SimpleNamespace(monotonic=lambda: self.uhr, strftime=time.strftime, time=time.time))):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)
        self.app = self.starten()

    def starten(self):
        app = einfach.App()
        app.overlay, app.ocr = Overlay(), self.ocr
        app.auswahl_anwenden()
        return app

    def sehen(self, bild, male=2):
        """Zeigt der App ein Bild. Zurück kommen die Schilder, die danach im Overlay stehen, ohne die Würfe an den Knöpfen."""
        self.bild = bild
        for _ in range(male):
            self.uhr += 0.4
            self.app.auswerten(False)
        return [rat(m) for m in self.app.overlay.marken or () if not rat(m).startswith("Noch")]

    def lauf(self):
        return [k["name"] for k in self.app.wahl["lauf"]]

    def test_neu_würfeln(self):
        self.assertEqual(self.sehen(auswahl(*SCHLECHT), 1), [])  # erst urteilen, wenn die Karten stillstehen
        self.assertEqual(self.sehen(auswahl(*SCHLECHT), 1), ["Neu würfeln (noch 2)"])
        self.assertIsNone(self.app.beste)
        self.assertEqual(self.sehen(kampf(), 1), [])  # beim Würfeln ist die Auswahl kurz weg
        self.assertEqual(self.sehen(auswahl(*GUT, würfe=1), 1), [])
        self.assertEqual(self.sehen(auswahl(*GUT, würfe=1), 1), ["Nimm diese"])
        self.assertEqual((self.app.beste, self.lauf()), (1, []))  # Würfeln ist keine Wahl
        # Ohne Umblenden gewürfelt: Der alte Rahmen muss sofort weg.
        self.assertEqual(self.sehen(auswahl(*SCHLECHT, würfe=0), 1), [])
        self.assertEqual(self.sehen(auswahl(*SCHLECHT, würfe=0), 1), ["Am wenigsten schlecht"])

    def test_onslaught(self):
        """Maße aus einem echten Bild der Auswahl."""
        def karten(*texte, frei=(620, 960, 1300)):
            bild = auswahl(*texte, würfe=0)
            stift, schrift = ImageDraw.Draw(bild), ImageFont.truetype("segoeui.ttf", 32)
            stift.rectangle((576, 100, 1344, 210), fill="#30343a")
            stift.text((960, 138), "Select Arche Parameter", font=schrift, fill="white", anchor="mm")
            for x in (620, 960, 1300):
                stift.rectangle((x - 31, 849, x + 31, 911), fill="#404040")
                stift.ellipse((x - 12, 869, x + 12, 893), outline="white" if x in frei else "#a5a5a5", width=3)
            return bild
        self.app.wählen("held", "Monet")
        self.app.wählen("waffe", "Pistole")
        self.sehen(auswahl(*GUT))
        self.sehen(kampf(0))
        self.assertEqual(len(self.lauf()), 1)
        self.app.wählen("modus", "Onslaught")
        self.assertEqual(self.lauf(), [])  # eigener Lauf je Modus
        schwach = "Enhanced DEF\nDEF +234%", "Tenacious HP\nDBNO", "Hook Specialist:|Skill\nSkill Power"
        self.assertEqual(self.sehen(karten(*schwach)), ["Diese austauschen", "Behalten"])
        self.assertIn("Hook Specialist: Skill", self.app.tipp)
        self.assertIn("Noch 2 frei", self.app.overlay.marken[0][1])
        self.assertEqual(self.sehen(karten(*schwach, frei=(620, 960))), ["Diese austauschen", "Behalten"])
        self.assertIn("Tausche Karte 2", self.app.tipp)
        self.assertIn("Karte 1 behalten: Enhanced DEF", self.app.tipp)
        self.assertEqual(self.sehen(karten(*schwach, frei=(620,))), ["Nimm diese"])  # die beste behalten
        gut = karten(*schwach[:2], "Enhanced Firearm\nFirearm ATK +93%", frei=(620, 960))
        self.assertEqual(self.sehen(gut), ["Diese austauschen", "Behalten"])  # auch neben einer guten Karte
        self.app.wählen("mut", "Selten")
        self.assertEqual(self.sehen(gut), ["Nimm diese"])
        self.app.wählen("mut", "Normal")
        self.assertEqual(self.sehen(karten("Tenacious HP\nDBNO", "Hook Specialist:|Skill\nSkill Power", "Hook Specialist:|Melee Weapon\nFoo")),
                         ["Diese austauschen"])  # nichts davon ist es wert, behalten zu werden
        self.assertEqual(self.sehen(karten(*schwach[:2], "Heyday\nBarrier")), ["Nimm diese"])
        self.assertEqual((self.app.beste, self.lauf()), (3, []))  # Austauschen zählt nicht als genommen
        self.sehen(karten("Rampage\nFoo", "Colossus Hunter\nBar", "Offense Master\nBaz"))
        self.assertEqual(self.lauf(), ["Heyday"])  # gleich die nächste Auswahl
        self.sehen(kampf(), 2)
        self.assertEqual(len(self.lauf()), 1)  # könnte nur geblendet haben
        self.sehen(kampf(), 3)
        self.assertEqual(len(self.lauf()), 2)
        self.sehen(karten("Rampage\nFoo", "Colossus Hunter\nBar", "Offense Master\nBaz"))
        self.assertEqual(len(self.lauf()), 1)  # nur vom Menü verdeckt: doch noch keine Wahl
        with mock.patch.object(einfach, "spielfenster", lambda: None):
            self.sehen(kampf(), 10)
        self.sehen(kampf(), 1)
        self.assertEqual(len(self.lauf()), 1)  # Alt-Tab ist keine Wahl
        self.sehen(kampf(), 5)
        self.assertEqual(len(self.lauf()), 2)
        self.app.lauf_beenden(True)
        self.assertEqual(self.app.läufe[-1]["modus"], "Onslaught")
        self.app.wählen("modus", "Trials")
        self.assertEqual(len(self.lauf()), 1)
        self.app.wählen("modus", "Onslaught")
        # Jede Karte lässt sich zweimal rollen, erst danach ist ihr Knopf grau (Aufnahme vom 28.12.2026).
        def noch(*bild, **frei):
            """Die Würfe je Platz, wie sie an den Knöpfen stehen."""
            self.sehen(karten(*bild, **frei))
            return {round((ort[0] + ort[2]) / 2 - 100 - 620) // 340 + 1: int(re.search(r"Noch (\d)", text)[1])
                    for ort, text, _ in self.app.overlay.marken if "Noch" in text}
        rest = "Colossus Hunter\nBar", "Enhanced HP\nBaz"
        self.assertEqual(noch("Rampage\nFoo", *rest), {1: 2, 3: 2})  # die beste gibt man nicht her
        self.assertEqual(noch("Enhanced Skill\nFoo", *rest), {1: 1, 3: 2})
        self.sehen(kampf(), 5)  # das Menü verdeckt die Auswahl
        self.assertEqual(noch("Enhanced Skill\nFoo", *rest), {1: 1, 3: 2})
        self.assertEqual(noch("Enhanced Shield\nFoo", *rest, frei=(960, 1300)), {3: 2})
        self.assertEqual(noch("Heyday\nFoo", "Last Stand\nBar", "Tenacious HP\nBaz"), {2: 2, 3: 2})  # neue Auswahl, neue Würfe
        self.assertEqual(noch("Enhanced DEF\nFoo", "Last Stand\nBar", "Hook Specialist:|Skill\nBaz")[3], 1)  # auch am Schild "austauschen"

    def test_echte_onslaught_auswahl(self):
        """Echte Ausschnitte (Überschrift, Kartentexte, Knöpfe), der Rest des Bilds ist schwarz."""
        with Image.open(einfach.ORDNER / "test_onslaught.png") as datei:
            bild = datei.convert("RGB")
        self.assertEqual((einfach.kopf_lesen(bild, self.ocr, True), einfach.kopf_lesen(bild, self.ocr)), (1, None))
        k = einfach.beste_karte(bild, self.ocr, "skill", self.app.liste_onslaught)
        self.assertEqual([(c["platz"], c["name"], c["punkte"]) for c in k], [
            (1, "Enhanced Skill Critical Hit", 6), (3, "Conditional Defense", 3), (2, "Hunting Specialist: Mobility", 2)])
        self.assertEqual(len(einfach.tauschbar(bild, k)), 3)

    def test_spielmodus_von_selbst(self):
        """Die Überschrift verrät den Spielmodus: Niemand muss ihn vorher einstellen."""
        with Image.open(einfach.ORDNER / "test_onslaught.png") as datei:
            onslaught = datei.convert("RGB")
        self.sehen(auswahl(*GUT))
        self.sehen(kampf(0))
        self.assertEqual((self.app.wahl["modus"], len(self.lauf())), ("Trials", 1))
        self.sehen(kampf(), 10)
        self.assertEqual(self.app.wahl["modus"], "Trials")  # ohne Auswahl bleibt es, wie es ist
        self.assertTrue(self.sehen(onslaught, 8))
        self.assertEqual((self.app.wahl["modus"], self.lauf(), len(self.app.karten)), ("Onslaught", [], 3))
        self.sehen(kampf(), 8)
        self.assertEqual(len(self.lauf()), 1)
        self.assertTrue(self.sehen(auswahl(*GUT), 8))
        self.assertEqual((self.app.wahl["modus"], len(self.lauf())), ("Trials", 1))  # der Lauf von vorhin geht weiter
        self.bild = onslaught
        self.app.auswerten(True)  # F8 sieht sofort nach
        self.assertEqual((self.app.wahl["modus"], len(self.app.karten)), ("Onslaught", 3))

    def test_zocken(self):
        halbgut = ("Karte A\nSkill duration +5%", "Foo Bar\nMelee ATK", "Manus Magna\nMelee ATK")
        self.app.wahl["build"] = "Skill"
        for mut, würfe, soll in (("Selten", 2, "Nimm diese"), ("Normal", 2, "Neu würfeln (noch 2)"), ("Oft", 1, "Neu würfeln (noch 1)"),
                                  ("Oft", 0, "Nimm diese")):
            self.app.wahl["mut"] = mut
            self.app.auswahl_anwenden()
            self.assertEqual(self.sehen(auswahl(*halbgut, würfe=würfe)), [soll], mut)

    def test_wünsche_je_held_und_build(self):
        for soll in (1, -1, 0):
            self.app.wünschen("Krit")
            self.assertEqual(self.app.wunsch()["Krit"], soll)
        self.app.wünschen("Krit")
        self.app.wählen("build", "Skill")
        self.assertEqual(self.app.wunsch(), {})
        self.app = self.starten()  # übersteht einen Neustart
        self.app.wählen("build", "Waffe")
        self.assertEqual(self.app.wunsch(), {"Krit": 1})

    def test_unlesbare_karten(self):
        self.sehen(kampf(), 1)
        self.sehen(auswahl(), 8)  # die 3 Sekunden beginnen mit dem ersten Bild der Auswahl
        self.assertNotEqual(self.app.tipp, self.app.text("keine_karten"))  # vielleicht blenden sie noch ein
        self.sehen(auswahl(), 1)
        self.assertEqual(self.app.tipp, self.app.text("keine_karten"))

    def test_lauf_merken(self):
        self.sehen(auswahl(*GUT, zahl=2))
        self.sehen(auswahl(*GUT[::-1], zahl=1))  # gleich die nächste Auswahl: die empfohlene Karte zählt
        self.assertEqual(self.lauf(), ["Infinite Magazine"])
        self.sehen(kampf(1))  # mit Esc zurück
        self.assertEqual(self.lauf(), ["Infinite Magazine"])
        self.maus = 100 + 960, 50 + 500
        self.sehen(auswahl(*GUT))
        self.sehen(kampf())  # Anzeige am Rand noch nicht da
        self.assertEqual(self.lauf(), ["Infinite Magazine"])
        self.sehen(kampf(0))  # genommen: die Karte unter der Maus, und nur einmal
        self.assertEqual(self.lauf(), ["Infinite Magazine", "Hypernova"])
        self.app.andere_karte()  # F10 ersetzt sie
        self.assertEqual(self.lauf(), ["Infinite Magazine", "Infinite Magazine"])
        self.app.andere_karte()
        self.assertEqual(self.lauf(), ["Infinite Magazine", "Iron Willpower"])
        self.app = self.starten()  # übersteht einen Neustart
        self.assertEqual(self.lauf(), ["Infinite Magazine", "Iron Willpower"])
        self.app.lauf_beenden(True)
        self.app.lauf_beenden(False)  # ein leerer Lauf wird nicht gespeichert
        zeilen = einfach.LÄUFE.read_text(encoding="utf-8").splitlines()
        self.assertEqual([(z["karten"], z["gut"]) for z in map(json.loads, zeilen)],
                         [(["Infinite Magazine", "Iron Willpower"], True)])
        self.app = self.starten()
        self.assertEqual((self.lauf(), len(self.app.läufe)), ([], 1))

    def test_markierungen(self):
        def marken(würfe, *karten, größe=(1920, 1080)):
            f, mitte = größe[1] / 1080, größe[0] / 2
            karten = [{"mitte": mitte + (x + 9) * f, "punkte": p, "schwächt": s, "gut": ""} for x, p, s in karten]  # Text sitzt nie genau
            marken = self.app.markierungen(karten, würfe, "", (100, 50), Image.new("1", größe))[0]
            return [(m[0], rat(m), m[2]) for m in marken]
        grün, gelb, rot = "#3ee08f", "#ffc83d", "#ff5c5c"
        self.assertEqual(marken(0, (340, 8, []), (0, 5, []), (-340, 0, ["x"])), [
            ((1237, 327, 1563, 852), "Nimm diese", grün), ((557, 327, 883, 852), "Nicht nehmen", rot)])
        self.assertEqual(marken(2, (0, 1, ["x"])), [
            ((903, 920, 1217, 984), "Neu würfeln (noch 2)", gelb), ((897, 327, 1223, 852), "Nicht nehmen", rot)])
        # Die am wenigsten schlechte Karte bekommt nur ein Schild, auch wenn sie dem Lauf schadet.
        self.assertEqual([m[1:] for m in marken(0, (0, 0, ["x"]))], [("Am wenigsten schlecht", gelb)])
        # Vier Karten in 2560x1080 und drei in 4K
        self.assertEqual(marken(0, (-510, 8, []), größe=(2560, 1080))[0][0], (707, 327, 1033, 852))
        self.assertEqual(marken(0, (340, 8, []), größe=(3840, 2160))[0][0], (2374, 604, 3026, 1654))


class Sprachausgabe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stimme = einfach.Stimme()
        if any(cls.stimme.fehlt(name) for name in (*cls.stimme.PIPER, *cls.stimme.KOKORO)):
            raise unittest.SkipTest("Dafür müssen alle Stimmen geladen sein")

    def messen(self, name, **werte):
        with wave.open(io.BytesIO(self.stimme.erzeugen(name, "Take card three from the left", **werte))) as w:
            return w.getnframes() / w.getframerate(), max(map(abs, array.array("h", w.readframes(w.getnframes()))))

    def test_tempo_und_lautstärke(self):
        for name in ("LJSpeech", "Heart"):
            normal, schnell, leise = self.messen(name), self.messen(name, tempo=1.6), self.messen(name, laut=0.3)
            self.assertLess(schnell[0], normal[0] * 0.8)
            self.assertLess(leise[1], normal[1] * 0.5)

    def test_jede_stimme(self):
        for name in (*einfach.Stimme.PIPER, *einfach.Stimme.KOKORO):
            with self.subTest(name):
                dauer, spitze = self.messen(name)
                self.assertTrue(0.8 < dauer < 6 and spitze > 25000, (dauer, spitze))

    def test_vorlesen(self):
        with mock.patch.object(einfach.winsound, "PlaySound") as ton:
            self.stimme.sprechen("Thorsten")
            self.stimme.sprechen("Thorsten", "Karte 3")
            ende = time.monotonic() + 20
            while ton.call_count < 2 and self.stimme.fehler.empty() and time.monotonic() < ende:
                time.sleep(0.05)
            self.assertTrue(self.stimme.fehler.empty())
            self.assertEqual(ton.call_count, 2)


class AblaufZahlen(unittest.TestCase):
    """Mehrere Takte hintereinander mit erfundenen Bildern, ohne Fenster, Overlay und Texterkennung."""

    def setUp(self):
        self.uhr, self.kopf, self.rand, self.karten = 1000.0, None, None, []
        self.maus = (0, 0)
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        for ziel, name, wert in (
                (einfach, "EINSTELLUNGEN", Path(ordner.name) / "e.json"), (einfach, "LÄUFE", Path(ordner.name) / "l.jsonl"),
                (einfach, "Stimme", mock.MagicMock()), (einfach.webview, "create_window", mock.MagicMock()),
                (einfach, "spielfenster", lambda: (0, 0, 1920, 1080)),
                (einfach.ImageGrab, "grab", lambda *a, **k: Image.new("RGB", (1920, 1080))),
                (einfach, "kopf_lesen", lambda *a: self.kopf), (einfach, "offene_auswahlen", lambda *a: self.rand),
                (einfach, "karten_bekannt", lambda *a: bool(self.karten)), (einfach, "würfe_übrig", lambda *a: 0),
                (einfach, "beste_karte", lambda *a: [dict(k) for k in self.karten]),
                (einfach.win32api, "GetCursorPos", lambda: self.maus),
                (einfach.time, "monotonic", lambda: self.uhr)):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)
        self.app = einfach.App()
        self.app.overlay, self.app.ocr = mock.MagicMock(ende=1), mock.MagicMock()
        self.app.auswahl_anwenden()

    def bild(self, kopf, *namen, rand=None, sekunden=0.5, mal=3, punkte=5):
        self.kopf, self.rand = kopf, rand
        self.karten = [{"name": n, "merkmale": [], "stärken": [], "schwächt": [], "gut": "", "mitte": 620 + 340 * i,
                        "punkte": punkte - i, "platz": i + 1} for i, n in enumerate(namen)]
        for _ in range(mal):
            self.uhr += sekunden
            self.app.auswerten(False)

    def lauf(self):
        return [k["name"] for k in self.app.wahl["lauf"]]

    def lauf_mit(self, *namen):
        for name in namen:
            self.bild(1, name, "Beta")
            self.bild(None, rand=0)

    def spiel_zeigt(self, ende=False, runden=()):
        with mock.patch.object(einfach, "lauf_vorbei", lambda *_: ende):
            for runde in runden or [None]:
                with mock.patch.object(einfach, "runde_lesen", lambda *_: runde):
                    self.bild(None, sekunden=2.1, mal=1)

    def test_ende_des_laufs_fragt_und_trennt(self):
        with mock.patch.object(einfach, "lauf_vorbei", lambda *_: False), mock.patch.object(einfach, "runde_lesen", lambda *_: None):
            self.lauf_mit("Alpha", "Gamma")
        self.spiel_zeigt(ende=True)
        self.spiel_zeigt(ende=True)  # das Schlussbild steht 20 Sekunden: Es zählt nur einmal
        self.assertEqual((self.lauf(), [e["lauf"]["karten"] for e in self.app.wahl["fertig"]]), ([], [["Alpha", "Gamma"]]))
        self.app.overlay.fragen.assert_called_once()
        self.assertEqual([a[1:3] for a in self.app.overlay.fragen.call_args.args[1]], [("Ja", "F9"), ("Nein", "F10")])
        with mock.patch.object(einfach, "lauf_vorbei", lambda *_: False), mock.patch.object(einfach, "runde_lesen", lambda *_: None):
            self.lauf_mit("Delta")  # ohne Antwort weitergespielt
        self.assertEqual((self.lauf(), len(self.app.wahl["fertig"]), self.app.läufe), (["Delta"], 1, []))
        eintrag = self.app.wahl["fertig"][0]
        self.app.fertig_werten(eintrag, True)
        self.app.fertig_werten(eintrag, True)  # doppelt geklickt
        self.assertEqual(([(l["karten"], l["gut"]) for l in self.app.läufe], self.lauf(), self.app.wahl["fertig"]),
                         ([(["Alpha", "Gamma"], True)], ["Delta"], []))
        self.app.lauf_zurückholen()
        self.assertEqual((self.app.läufe, self.app.wahl["fertig"], self.lauf()), ([], [eintrag], ["Delta"]))
        self.app.fertig_werten(eintrag, None)  # nicht werten
        self.assertEqual((self.app.läufe, self.app.wahl["fertig"]), ([], []))

    def test_kleinere_runde_heißt_neuer_lauf(self):
        self.app.wahl["lauf"] = [{"name": n, "merkmale": [], "stärken": []} for n in ("Alpha", "Gamma")]
        self.spiel_zeigt(runden=(1, 1, 1, 4, 1, 1, 1, 2, 2, 2, 3, 3, 3))  # die 4 war verlesen
        self.assertEqual((len(self.lauf()), self.app.wahl["fertig"]), (2, []))
        self.app.wahl["lauf"].append({"name": "Delta", "merkmale": [], "stärken": []})  # schon im neuen Lauf gewählt
        self.spiel_zeigt(runden=(1, 1, 1))
        self.assertEqual((self.lauf(), self.app.wahl["fertig"][0]["lauf"]["karten"]), (["Delta"], ["Alpha", "Gamma"]))

    def test_tasten_antworten_nur_solange_die_frage_steht(self):
        self.app.wahl["lauf"] = [{"name": "Alpha", "merkmale": [], "stärken": []}]
        self.spiel_zeigt(ende=True)
        self.app.pause = True  # ohne Blick aufs Spiel
        self.app.tasten.put(einfach.F10)
        self.app.takt()
        self.assertEqual(([l["gut"] for l in self.app.läufe], self.app.wahl["build"], self.app.wahl["fertig"]), ([False], "Waffe", []))
        self.app.overlay.beantwortet.assert_called_once_with(True)  # der Daumen nach unten leuchtet auf
        self.app.tasten.put(einfach.F9)
        self.app.takt()
        self.assertEqual((len(self.app.läufe), self.app.wahl["build"]), (1, "Skill"))

    def test_unlesbare_zahl_vergisst_offene_auswahlen_nicht(self):
        self.bild(2, "Alpha", "Beta")
        self.bild(0, "Alpha", "Beta")
        self.bild(1, "Gamma", "Delta")
        self.assertEqual(self.lauf(), ["Alpha"])

    def test_f10_korrigiert_die_letzte_karte_bei_neuer_auswahl(self):
        self.bild(2, "Alpha", "Beta")
        self.bild(1, "Gamma", "Delta")
        self.app.andere_karte()
        self.assertEqual(self.lauf(), ["Beta"])
        self.app.andere_karte()
        self.assertEqual(self.lauf(), ["Alpha"])
        self.app.andere_karte()
        self.bild(1, "Gamma", "Delta")
        self.bild(None, rand=0)
        self.assertEqual(self.lauf(), ["Beta", "Gamma"])
        self.app.andere_karte()
        self.assertEqual(self.lauf(), ["Beta", "Delta"])

    def test_f10_nach_neuem_lauf_und_esc(self):
        self.bild(1, "Alpha", "Beta")
        self.bild(None, rand=0)
        self.bild(1, "Gamma", "Delta")
        self.bild(None, rand=1)
        self.app.andere_karte()
        self.assertEqual(self.lauf(), ["Beta"])
        self.app.lauf_beenden(True)
        self.app.andere_karte()
        self.assertEqual(self.lauf(), [])

    def test_nach_langer_abwesenheit_erst_warten(self):
        self.app.lesbar = self.uhr
        self.uhr += 60  # Pause oder ein anderes Programm vorn
        self.bild(1, mal=1)  # Karten blenden noch ein
        self.assertNotEqual(self.app.tipp, self.app.text("keine_karten"))
        self.bild(1, mal=8)
        self.assertEqual(self.app.tipp, self.app.text("keine_karten"))

    def test_fenster_zeigt_geänderte_andere_karten(self):
        self.bild(1, "Alpha", "Beta")
        self.bild(1, "Alpha", "Omega Ganz Anders")
        self.assertEqual([k["name"] for k in self.app.karten], ["Alpha", "Omega Ganz Anders"])


class Textmuster(unittest.TestCase):
    def test_lesefehler_in_zahlen_stürzen_nicht_ab(self):
        self.assertEqual(einfach.nachteile("Skill Power -12.,5%")["Fertigkeitsstärke"][0], 12)
        self.assertEqual(einfach.nachteile("Max MP -5,10,20%")["MP"][0], 5.1)

    def test_doppelter_nachteil(self):
        text = "Skill Power -50%[x] Foo Skill Power -20%[x]"
        self.assertEqual(einfach.nachteile(text)["Fertigkeitsstärke"][0], 50)
        self.assertEqual(einfach.bewerten(["Foo", text], "skill", LISTE)[0], 0)

    def test_nicht_attribut_über_zwei_zeilen(self):
        self.assertEqual(einfach.passung("Skill Concentration (Non- Attribute)", {"Feuer"}, "skill"), -9)
        self.assertEqual(einfach.merkmale(["Multi-", "Hit Chance"]), ["Mehrfachtreffer"])

    def test_munition_macht_waffenkarte_nicht_zur_skillkarte(self):
        self.assertEqual(einfach.bewerten(["Foo", "General Rounds Firearm ATK +20%"], "skill", LISTE,
                                          {"Sturmgewehr", "Standard"})[0], 0)

    def test_kürzel_sind_ganze_wörter(self):
        for satz in ("verursacht Bumm", "When defeating an enemy"):
            self.assertEqual(einfach.bewerten(["Foo", satz], "waffe", LISTE)[0], 0)
        self.assertEqual(einfach.bewerten(["Foo", "DEF +5%"], "waffe", LISTE)[0], 1)

    def test_lesefehler_in_namen(self):
        zeilen = [{"text": t, "links": x - 60, "rechts": x + 60, "oben": y, "unten": y + 20}
                  for t, x, y in (("Mu Iti-Shot (Multi-", 160, 20), ("Hit)", 160, 42), ("Hypernova", 840, 20))]
        with mock.patch.object(einfach, "ist_name", return_value=True):
            karten = einfach.beste_karte(Image.new("RGB", (1920, 1080)), mock.Mock(lesen=lambda bild: zeilen), "skill", LISTE)
        self.assertEqual({k["name"] for k in karten}, {"Multi-Shot (Multi-Hit)", "Hypernova"})

    def test_platz_stimmt_auch_wenn_eine_karte_unlesbar_ist(self):
        zeilen = [{"text": t, "links": x - 60, "rechts": x + 60, "oben": 20, "unten": 40}
                  for t, x in (("Alpha", 160), ("Hypernova", 840))]
        ocr = mock.Mock(lesen=lambda bild: [dict(z) for z in zeilen])
        karten = einfach.beste_karte(Image.new("RGB", (1920, 1080)), ocr, "skill", LISTE)
        self.assertEqual({k["name"]: k["platz"] for k in karten}, {"Alpha": 1, "Hypernova": 3})


if __name__ == "__main__":
    unittest.main()
