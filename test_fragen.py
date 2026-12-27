"""Start: python -m unittest test_fragen   (stellt dem Chat Fragen, in einem unsichtbaren Browser mit eigenem, leerem Profil)"""
import html
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import einfach
import verstehen
from test_einfach import setUpModule  # noqa: F401, holt die Spieldaten
from test_pannen import MitDateien

BROWSER = next((p for p in map(Path, (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                                      r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                                      r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")) if p.exists()), None)


def seite(app, skript, thema="Visier"):
    """Die Seite der App mit ihrem echten Stand, ohne die App selbst zu starten."""
    app.geladen = True
    app.fenster = mock.Mock()
    app.anzeigen()
    app.daten_schicken()
    stand = ";\n".join(a[0][0] for a in app.fenster.run_js.call_args_list).replace("</", "<\\/")
    return (einfach.seite_laden(thema).replace("<script>", "<script>window.pywebview = { api: { senden(name, werte) { if (name === 'deuten') gedeutet(werte[0], ...((window.gemeint || {})[werte[1]] || [null, false, []])); } } };</script>\n<script>", 1)
            .replace("</body>", f"<script>{stand};\n{skript}</script></body>"))


def browser(text, *optionen):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:
        datei = Path(ordner) / "seite.html"
        datei.write_text(text, encoding="utf-8")
        return subprocess.run([BROWSER, "--headless=new", "--force-prefers-reduced-motion", "--disable-gpu", "--mute-audio", "--no-first-run", f"--user-data-dir={ordner}\\profil",
                               "--host-resolver-rules=MAP * ~NOTFOUND", *optionen, datei.as_uri()], capture_output=True, timeout=90,
                              creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW).stdout.decode("utf-8")


@unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
class Fragen(MitDateien):
    def antworten(self, fragen, gemeint={}, **wahl):
        app = self.app()
        app.wahl.update({"held": "Ultimate-Gley", "waffe": "Sturmgewehr", "build": "Waffe", "modus": "Trials"} | wahl)
        skript = f"""window.gemeint = {json.dumps(gemeint)}; const aus = {json.dumps(fragen)}.map((f) => {{ try {{ fragen(f); return $("#gespräch").lastChild.querySelector(".antwort").innerText; }} catch (e) {{ return "FEHLER " + e.stack; }} }});
            const pre = neu("pre", "", JSON.stringify(aus)); pre.id = "aus"; seite("fragen"); document.body.append(pre);"""
        dom = browser(seite(app, skript), "--dump-dom")
        return dict(zip(fragen, json.loads(html.unescape(re.search(r'<pre id="aus">(.*?)</pre>', dom, re.DOTALL)[1]))))

    def pruefen(self, erwartet, **wahl):
        for frage, antwort in self.antworten(list(erwartet), **wahl).items():
            da, fehlt = erwartet[frage]
            with self.subTest(frage, antwort=antwort[:300]):
                self.assertNotIn("FEHLER", antwort)
                for text in da:
                    self.assertIn(text, antwort)
                for text in fehlt:
                    self.assertNotIn(text, antwort)

    def test_deutsch(self):
        weiß_nicht = einfach.TEXTE["frage_unbekannt"][0]
        self.pruefen({
            "Bester Build für Bunny": (["Bunny", "Passende Builds"], ["Gley"]),
            "und für Bosse?": (["Bunny", "Bosse"], ["Gley"]),  # meint noch Bunny
            "Und Gley?": (["Gley", "Bosse"], ["Bunny"]),  # meint noch Bosse
            "gley build gegen gravewalker": (["Genau dafür habe ich keinen Build"], ["Passende Builds"]),
            "bester skill build für mich": (["Ultimate-Gley", "Passende Builds"], ["10 Punkten"]),
            "Was macht Skill 2 von Ultimate Bunny": (["Skill 2"], ["Skill 1", "Passende Builds"]),
            "was macht donerschlag": (["Donnerschlag"], [weiß_nicht]),  # Tippfehler
            "Welche Karten soll ich in Trials nehmen?": (["Infinite Magazine", "Spielweise Waffe", "geschätzt"], ["Heyday"]),
            "Beste Karten Onslaught Skill": (["Heyday", "Spielweise Skill"], ["Infinite Magazine"]),
            "Hypernova Karte": (["9 von 10 für Skill-Builds"], ["Nahkampfwaffe"]),  # so heißt auch eine Waffe
            "Beste Schrotflinte": (["Hammer und Amboss"], ["Sturmkäfig"]),
            "Was macht das Modul Better Insight": (["Bessere Erkenntnis", "(Standardmunition)"], []),
            "wo bekomme ich Gley": (["steht nicht in meinen Daten"], []),
            "Was wurde generft?": (["Abgeschwächt"], ["Verstärkt"]),
            "welche descendants machen gift": (["Freyna"], ["Bunny"]),
            "kann ich gebannt werden": (["Garantie"], []),
            "verliere ich meinen account": (["Garantie"], []),
            "gibt es pvp": (["Genau beantworten kann ich das nicht", "Colosseum"], []),
            **{f: ([weiß_nicht], []) for f in ("wie ist das wetter", "wie viele spieler gibt es", "<img src=x onerror=alert(1)>", "???")}})

    def test_englisch(self):
        self.pruefen({
            "Which cards should I pick in Trials?": (["Limit Break: Acceleration", "playstyle Skill"], ["Karten"]),
            "What are Gley's skills?": (["Skill 1", "Passive"], ["Matching builds"]),
            "Is Thunderclap good?": (["Thunderclap", "Melee weapon"], ["Nahkampfwaffe"]),
            "who is the best descendant": (["Raven"], ["Keelan"]),
            "how is the weather": ([einfach.TEXTE["frage_unbekannt"][1]], [])}, sprache="English", build="Skill")

    def test_jedes_beispiel_hat_eine_antwort(self):
        for spalte, sprache in enumerate(("Deutsch", "English")):
            for frage, antwort in self.antworten(einfach.TEXTE["frage_beispiele"][spalte].split("\n"), sprache=sprache).items():
                with self.subTest(frage):
                    for name in ("frage_unbekannt", "frage_vielleicht"):
                        self.assertNotIn(einfach.TEXTE[name][spalte], antwort)
                    self.assertGreater(len(antwort), 100)

    def test_einfache_fragen(self):
        def text(name, spalte=0):
            return einfach.TEXTE[name][spalte]
        self.pruefen({
            "Hallo": ([text("frage_hallo")], []), "hey du": ([text("frage_hallo")], []), "danke dir": ([text("frage_danke")], []),
            "Hallo, bester Build für Bunny": (["Bunny", "Passende Builds"], [text("frage_hallo")]),
            "wie geht's dir": ([text("frage_gehts")], []), "wer bist du?": ([text("frage_wer")], []), "was kannst du": ([text("frage_kann")], []),
            "Was ist Onslaught?": ([text("begriff_onslaught")], []), "onslaught": ([text("begriff_onslaught")], []),
            "was ist der unterschied zwischen trials und onslaught": ([text("begriff_trials"), text("begriff_onslaught")], []),
            "was bedeutet nerf": ([text("begriff_nerf")], ["Abgeschwächt"]), "wie funktioniert der reaktor": ([text("begriff_reaktor")], []),
            "was ist der beste build für onslaught": (["Passende Builds"], [text("begriff_onslaught")]),
            "welche waffen gibt es": ([str(len(einfach.wissen.waffen())), "Sturmgewehr"], []), "welche module gibt es": ([text("begriff_modul")], []),
            "welche elemente gibt es": ([text("begriff_elemente")], []), "was macht der reaktor": ([text("begriff_reaktor")], []),
            "wie viele waffen gibt es": ([str(len(einfach.wissen.waffen()))], []), "wie viele descendants gibt es": (["24"], []),
            "welche schrotflinten gibt es": (["Hammer und Amboss"], ["Sturmkäfig"]), "welche descendants gibt es": (["Bunny", "Yujin"], []),
            "welches element hat bunny": (["Elemente: Elektro"], ["Passende Builds"]),
            "12 * 3": (["= 36"], []), "was ist 7,5 plus 2": (["= 9,5"], []), "20 % von 500": (["= 100"], []), "5 / 0": ([text("frage_durch_null")], []),
            "welche version hat die app": ([einfach.VERSION], []), "welcher patch ist aktuell": (["1.4.12"], ["Quelle"]),
            "wie funktioniert die app": ([text("hilfe_start_text")[:30]], []), "wie spät ist es": ([":"], [text("frage_unbekannt")])})
        self.pruefen({"hello": ([text("frage_hallo", 1)], []), "what are modules": ([text("begriff_modul", 1)], []), "what is a descendant": ([text("begriff_descendant", 1)], []), "what does dps mean": ([text("begriff_dps", 1)], []),
                      "how many guns are there": (["110"], []), "what can you do": ([text("frage_kann", 1)], []), "2.5 x 4": (["= 10"], [])}, sprache="English")

    def test_jeder_begriff_hat_einen_text(self):
        seite_ = (einfach.ORDNER / "fenster.html").read_text(encoding="utf-8")
        for name, anfang in (("PLAUDERN", "frage_"), ("BEGRIFF", "begriff_")):
            block = re.search(rf"const {name} = {{\n(.*?)\n}};", seite_, re.DOTALL)[1]
            schlüssel = re.findall(r"(?:^  |/, )(\w+): /", block, re.MULTILINE)
            self.assertGreater(len(schlüssel), 5)
            self.assertLessEqual({anfang + k for k in schlüssel}, einfach.TEXTE.keys())

    def test_spielwissen_im_chat(self):
        def w(n, sicher=True):
            return {"frage": f"Titel {n}?", "antwort": f"Antwort {n} <b>", "quelle": ["https://a.de/x", "https://www.b.de/"], "stand": "2026-11", "sicher": sicher}
        a = self.antworten(["alpha beta", "gamma delta", "bester build für bunny", "wie bekomme ich bunny"], {
            "alpha beta": [None, True, [w(1, False), w(2)]], "gamma delta": [None, False, [w(3), w(4)]],
            "bester build für bunny": [None, True, [w(5)]], "wie bekomme ich bunny": [None, True, [w(6)]]})
        for text in ("Antwort 1 <b>", "Titel 2?"):
            self.assertIn(text, a["alpha beta"])
        self.assertNotIn("Antwort 3", a["gamma delta"])  # unsicher: nur Knöpfe
        self.assertIn("Titel 3?", a["gamma delta"])
        self.assertTrue(a["bester build für bunny"].index("Passende Builds") < a["bester build für bunny"].index("Titel 5?"))  # die Daten der App gehen vor
        self.assertNotIn("Antwort 5", a["bester build für bunny"])
        self.assertTrue(a["wie bekomme ich bunny"].startswith("Antwort 6"))

    def warten(self, skript, *optionen):
        """Was das Skript nach und nach ausgibt, mit Animationen und nach dem Bedenken."""
        app = self.app()
        app.wahl.update({"held": "Ultimate-Gley", "waffe": "Sturmgewehr", "build": "Waffe", "modus": "Trials"})
        dom = browser(seite(app, f"""seite("fragen"); const pause = (ms) => new Promise((r) => setTimeout(r, ms)), feld = () => $("#gespräch").lastChild.querySelector(".antwort");
            (async () => {{ const aus = []; {skript} const pre = neu("pre", "", JSON.stringify(aus)); pre.id = "aus"; document.body.append(pre); }})();"""),
            "--dump-dom", "--virtual-time-budget=15000", *optionen)
        return json.loads(html.unescape(re.search(r'<pre id="aus">(.*?)</pre>', dom, re.DOTALL)[1]))

    def test_antwortet_in_der_sprache_der_frage(self):
        def w(sprache):
            return {"frage": "Titel?", "antwort": sprache, "quelle": ["https://a.de/x"], "stand": "2026-11", "sicher": True}
        unbekannt, kann, moment = (einfach.TEXTE[k] for k in ("frage_unbekannt", "frage_sprache", "frage_meintest_du"))
        fälle = [("ich meinte dihc", unbekannt[0]), ("ich meinte ob du deutsch schreiben kannst", kann[0]), ("kannst du deutsch", kann[0]), ("xyzzy", unbekannt[0]),
                 ("can you speak German?", kann[0]), ("answer in english please", kann[1]), ("xyzzy plugh", unbekannt[1]), ("was ist onslaught", einfach.TEXTE["begriff_onslaught"][0]),
                 ("what is onslaught", einfach.TEXTE["begriff_onslaught"][1]), ("wie viele shotguns gibt es", "Schrotflinte"), ("how many shotguns are there", "Shotgun"), ("wie abc", moment[0])]
        for app_sprache in ("English", "Deutsch"):
            a = self.antworten([f for f, _ in fälle], {"wie abc": [None, False, [w("de")]]}, sprache=app_sprache)
            for frage, text in fälle:
                with self.subTest(frage, app=app_sprache):
                    self.assertIn(text, a[frage])
        for sprache, erste in (("English", unbekannt[1]), ("Deutsch", unbekannt[0])):  # nichts zu erkennen: Sprache der App
            self.assertIn(erste, self.antworten(["xyzzy"], sprache=sprache)["xyzzy"])

    def test_sprache_an_allen_gesammelten_fragen(self):
        richtig, falsch, spiel = self.warten("""const f = """ + json.dumps([e["fragen"] for e in Spielwissen.EINTRÄGE]).replace("</", "<\\/") + """; let r = 0, w = 0;
            for (const zwei of f) zwei.forEach((l, i) => l.forEach((q) => { const s = spracheVon(q); if (s) (s === "en") === (i === 1) ? r++ : w++; }));
            aus.push(r, w, PLAUDERN.sprache.test(satz("Gibt es das Spiel auf Deutsch?")));""")
        self.assertGreater(richtig, 7000)
        self.assertLess(falsch / richtig, .01)
        self.assertFalse(spiel)

    def gespräch(self, sätze, gemeint={}):
        """Antworten und was der Chat Python wirklich gefragt hat."""
        return self.warten(f"""window.gemeint = {json.dumps(gemeint)}; const gefragt = [], echt = window.pywebview.api.senden;
            window.pywebview.api.senden = (n, w) => {{ if (n === "deuten") gefragt.push(w[1]); echt(n, w); }};
            for (const f of {json.dumps(sätze)}) {{ gefragt.length = 0; fragen(f); aus.push([feld().innerText, gefragt.at(-1) || "", gedächtnis.thema]); }}""")

    @staticmethod
    def eintrag(frage, thema, sicher=True):
        return {"frage": frage, "antwort": f"Zu {frage}", "quelle": ["https://a.de/x"], "stand": "2026-11", "sicher": sicher, "thema": thema}

    def test_weiß_worum_es_geht(self):
        frost = self.eintrag("Wie besiege ich Frost Walker?", "Frost Walker")
        ines = self.eintrag("Wie bekomme ich Ines?", "Ines")
        for sätze, erwartet in (
                (["wie besiege ich frost walker", "was droppt der", "danke", "wo finde ich ihn?", "und gluttony?"],
                 ["wie besiege ich frost walker", "was droppt Frost Walker?", "", "wo finde ich Frost Walker?", "Wie besiege ich gluttony?"]),
                (["wie bekomme ich ines", "wie stark ist sie", "wie spielt man die", "was kostet sie"],
                 ["wie bekomme ich ines", "wie stark ist Ines?", "wie spielt man Ines?", "Wie bekomme ich Ines?"]),
                (["wie bekomme ich ines", "ich meinte keelan", "warum"], ["wie bekomme ich ines", "Wie bekomme ich keelan?", "warum Keelan?"]),
                (["was ist das", "wie spät ist es"], ["was ist das", "wie spät ist es"]),  # noch kein Thema
                (["wie bekomme ich ines", "wo kriege ich gold her", "does it have crossplay", "how do i beat her"],  # "her" ist nur im Englischen eine Person, "it" ist hier das Spiel
                 ["wie bekomme ich ines", "wo kriege ich gold her", "does it have crossplay", "how do i beat Ines?"]),
                (["wie bekomme ich ines", "wie bekomme ich den Reaktor", "gibt es neue Waffen", "wie viele waffen gibt es"],  # "den" gehört zum Reaktor
                 ["wie bekomme ich ines", "wie bekomme ich den Reaktor", "gibt es neue Waffen", "wie viele waffen gibt es"])):
            with self.subTest(sätze):
                gefragt = [g for _, g, _ in self.gespräch(sätze, {"wie besiege ich frost walker": [None, True, [frost]], "wie bekomme ich ines": [None, True, [ines]],
                                                               "wo kriege ich gold her": [None, True, [ines]]})]
                self.assertEqual(gefragt, erwartet)

    def test_ja_nein_mehr_und_die_zweite(self):
        a, b = self.eintrag("Titel A?", "A-Thema"), self.eintrag("Titel B?", "B-Thema")
        offen = {"alpha beta": [None, False, [a, b]], "gamma": [None, True, [a, b]], "A-Thema": [None, False, [b]]}
        ja, zweite, nein, danach, mehr, stimmt = (antwort for antwort, *_ in [
            *self.gespräch(["alpha beta", "ja"], offen)[1:], *self.gespräch(["alpha beta", "die zweite"], offen)[1:],
            *self.gespräch(["gamma", "nein", "4*3", "mehr", "genau"], offen)[1:]])
        self.assertIn("Zu Titel A?", ja)
        self.assertIn("Zu Titel B?", zweite)
        self.assertEqual(nein, einfach.TEXTE["frage_nein"][0])
        self.assertEqual(danach, "4*3 = 12")
        self.assertIn("Zu Titel B?", mehr)
        self.assertEqual(stimmt, einfach.TEXTE["frage_ok"][0])
        self.assertEqual(self.gespräch(["2+2", "und mal 3"])[1][0], "4 mal 3 = 12")

    def test_neues_thema_bleibt_nicht_beim_alten(self):
        ines = self.eintrag("Wie bekomme ich Ines?", "Ines")
        antworten = self.gespräch(["wie bekomme ich ines", "wie koche ich nudeln"], {"wie bekomme ich ines": [None, True, [ines]], "Ines: wie koche ich nudeln?": [None, False, [ines]]})
        self.assertIn(einfach.TEXTE["frage_unbekannt"][0].split(".")[0], antworten[1][0])
        self.assertEqual(antworten[1][2], "Ines")  # "und wie stark ist sie?" geht danach noch

    def test_scrollt_zur_neuesten_nachricht(self):
        lang = self.eintrag("Titel?", None) | {"antwort": "Wort " * 900}
        kurz, lange, zurück = self.warten(f"""window.gemeint = {{ lang: [null, true, [{json.dumps(lang)}]] }}; const main = $("main"), wo = () => {{ const f = $("#gespräch").lastChild.getBoundingClientRect(), m = main.getBoundingClientRect(); return [f.top - m.top, m.bottom - $("#frageform").getBoundingClientRect().top, m.height, main.scrollTop, m.bottom - f.bottom]; }};
            fragen("bester build für bunny"); fragen("was wurde generft"); fragen("danke"); await pause(50); aus.push(wo());
            fragen("lang"); await pause(50); aus.push(wo());
            seite("live"); seite("fragen"); await pause(50); aus.push(wo());""", "--window-size=1080,700")
        self.assertGreater(kurz[3], 200)
        self.assertGreaterEqual(kurz[4], kurz[1] - 1)  # die ganze Antwort steht über dem Eingabefeld
        self.assertTrue(0 <= lange[0] <= 100, lange)  # die Frage steht oben, darunter der Anfang der Antwort
        self.assertTrue(0 <= zurück[0] <= 100, zurück)

    def test_trails_ist_trials(self):
        raven = self.eintrag("Wofür ist Raven gut?", "Raven")
        a = self.antworten(["was ist der beste raven build für trails", "welche karten in trails"], {"was ist der beste raven build für trails": [None, True, [raven]]})
        self.assertTrue(a["was ist der beste raven build für trails"].startswith("Raven"))  # die Builds zuerst, nicht die Erklärung
        self.assertIn("in Trials", a["welche karten in trails"])
        aoe = "sollte man aber nicht in trails lieber aoe sachen spielen"
        self.assertTrue(self.antworten([aoe], {aoe: [None, True, [self.eintrag("AoE?", "Trials")]]})[aoe].startswith("Zu AoE?"))
        app = self.app()
        app.deuten(1, "sollte man aber nicht in trails lieber aoe sachen spielen", False)
        _, (_, _, _, treffer, thema) = app.befehle.get_nowait()
        self.assertEqual((treffer[0]["frage"], thema), ("Soll ich in Trials AoE oder Einzelziel spielen?", "Trials"))

    def test_quellen_stehen_rechts(self):
        eintrag = {"frage": "Titel?", "antwort": "Antwort", "quelle": ["https://a.de/x", "https://www.b.de/"], "stand": "2026-11", "sicher": False}
        rechts, im_chat, builds, danach, leer = self.warten(f"""window.gemeint = {{ alpha: [null, true, [{json.dumps(eintrag)}]] }};
            fragen("alpha"); await pause(50); aus.push($("#quellenliste").innerText, feld().innerText);
            fragen("was wurde generft"); await pause(50); aus.push($("#quellenliste").children.length, document.querySelectorAll("#gespräch .quelle").length);
            fragenLeeren(vorher); await pause(50); aus.push($("#quellen").hidden);""")
        for text in ("alpha", "a.de, November 2026", "b.de, November 2026", "Nur eine Quelle"):
            self.assertIn(text, rechts)
        self.assertEqual((im_chat, builds, danach, leer), ("Antwort", 2, 0, True))

    def test_antwort_erscheint_nach_und_nach(self):
        with mock.patch.object(subprocess, "run", lambda befehl, _echt=subprocess.run, **k: _echt([b for b in befehl if b != "--force-prefers-reduced-motion"], **k)):
            sofort, bald, worte, spät, wort_weg = self.warten("""fragen("was ist onslaught"); aus.push(!!feld().querySelector(".denkt"));
                await pause(550); aus.push(!!feld().querySelector(".denkt"), feld().querySelectorAll(".wort").length);
                await pause(2500); aus.push(feld().innerText, !feld().querySelector(".wort"));""")
        self.assertEqual((sofort, bald, wort_weg), (True, False, True))
        self.assertGreater(worte, 5)
        self.assertEqual(spät, einfach.TEXTE["begriff_onslaught"][0])

    def test_gedeutete_fragen(self):
        gemeint = {"womit hau ich den dicken um": ["Welche Waffen sind die besten für Bosse?", False, []], "wie besiegt man den tyrant": ["Welche Builds gibt es für Bosse?", False, []]}
        antworten = self.antworten([*gemeint, "und für Trials?"], gemeint)
        self.assertIn("So habe ich dich verstanden", antworten["womit hau ich den dicken um"])
        self.assertIn("am häufigsten", antworten["womit hau ich den dicken um"])
        self.assertIn("Builds", antworten["wie besiegt man den tyrant"])

    def test_der_chat_versteht_jede_deutung(self):
        self.assertEqual({z for z in verstehen.BEDEUTUNGEN if z}, verstehen.GEMEINT.keys())
        for spalte, sprache in enumerate(("Deutsch", "English")):
            for frage, antwort in self.antworten([g[spalte] for g in verstehen.GEMEINT.values()], sprache=sprache).items():
                with self.subTest(frage):
                    for name in ("frage_unbekannt", "frage_vielleicht"):
                        self.assertNotIn(einfach.TEXTE[name][spalte], antwort)
                    self.assertGreater(len(antwort), 100)


class Deuten(MitDateien):
    def test_antwortet_auch_ohne_oder_mit_kaputtem_modell(self):
        for inhalt in (None, b"kaputt"):
            if inhalt:
                (self.ordner / "modell.onnx").write_bytes(inhalt)
            app = self.app()
            app.fenster = mock.Mock()
            with mock.patch.object(einfach, "MODELL", self.ordner), mock.patch.object(einfach.logging, "exception") as fehler:
                app.deuten(7, "Hallo", False)
            self.assertEqual(fehler.called, bool(inhalt))
            app.befehl(*app.befehle.get_nowait())
            self.assertRegex(app.fenster.run_js.call_args[0][0], r"^gedeutet\(7, null, false, \[.*\], null\)$")

    @unittest.skipUnless((einfach.MODELL / "modell.onnx").exists(), "Modell fehlt")
    def test_versteht_neue_fragen(self):
        v = verstehen.Verstehen(einfach.MODELL)
        for frage, ziel in {"what gun melts bosses": "beste Waffen für Bosse", "wer haut bosse am schnellsten weg": "bester Descendant für Bosse",
                            "ich mache viel zu wenig schaden": "bester Build für mich", "will nexon punish me": "wird man gebannt",
                            "was haben die entwickler schwächer gemacht": "was wurde generft"}.items():
            self.assertEqual(v.deuten(frage), verstehen.GEMEINT[ziel], frage)
        for frage in ("wie koche ich nudeln", "best football player", "is the server down", "qwertz", "", "?" * 200):
            self.assertIsNone(v.deuten(frage), frage)


class Spielwissen(unittest.TestCase):
    EINTRÄGE = json.loads((einfach.ORDNER / "spielwissen.json").read_text(encoding="utf-8"))
    FIGUREN = {re.sub("^Ultimate-", "", h["name"]).lower() for h in einfach.wissen.helden()}

    def wissen(self, heute="2026-12-27"):
        return verstehen.Spielwissen(einfach.ORDNER / "spielwissen.json", self.FIGUREN, heute)

    def test_jeder_eintrag_ist_vollständig(self):
        self.assertEqual(len({e["id"] for e in self.EINTRÄGE}), len(self.EINTRÄGE))
        for e in self.EINTRÄGE:
            with self.subTest(e["id"]):
                self.assertTrue(all(e["fragen"]) and all(e["antwort"]) and e["quelle"])
                self.assertTrue(all(q.startswith("https://") for q in e["quelle"]))
                self.assertRegex(e.get("stand") or "2026", r"^20\d\d(-\d\d){0,2}$")
                self.assertRegex(e.get("gilt_bis", "2026-01-01"), r"^20\d\d-\d\d-\d\d$")
                self.assertNotRegex(e["antwort"][0], r"(?i)\b(fuer|ueber|koennen|moeglich|zurueck|naechste)\b")

    def test_abgelaufenes_verschwindet(self):
        eintrag = next(e for e in self.EINTRÄGE if "gilt_bis" in e)
        frage = eintrag["fragen"][0][0]
        self.assertIn(eintrag["id"], [e["id"] for e in self.wissen(eintrag["gilt_bis"]).suchen(frage)[1]])
        self.assertNotIn(eintrag["id"], [e["id"] for e in self.wissen("2099-01-01").suchen(frage)[1]])

    def test_themen(self):
        w = self.wissen()
        for id_, thema in {"gluttony-mechanik": "Gluttony", "ines-freischalten": "Ines"}.items():
            eintrag = next(e for e in self.EINTRÄGE if e["id"] == id_)
            self.assertEqual([w.thema(eintrag, s) for s in (0, 1)], [thema] * 2)
        self.assertEqual(w.genanntes_thema("wo farme ich kuiper"), "Kuiper")
        self.assertIsNone(w.genanntes_thema("wie koche ich nudeln"))
        titel = w.suchen("Wie schalte ich Ines frei?")[1][0]["fragen"][0][0]
        self.assertNotIn(titel, [e["fragen"][0][0] for e in w.suchen("Wie schalte ich Ines frei?", None, [titel])[1]])

    def test_ohne_modell_nur_vorschläge(self):
        sicher, treffer = self.wissen().suchen("Wie schalte ich Ines frei?")
        self.assertFalse(sicher)
        self.assertIn("ines-freischalten", [e["id"] for e in treffer])
        self.assertEqual(self.wissen().suchen("wie koche ich nudeln")[1], [])
        self.assertEqual(self.wissen().suchen("")[1], [])

    @unittest.skipUnless((einfach.MODELL / "modell.onnx").exists(), "Modell fehlt")
    def test_mit_modell(self):
        w, v = self.wissen(), verstehen.Verstehen(einfach.MODELL)
        w.vektoren_laden(einfach.ORDNER / "spielwissen.npy")  # wirft, wenn wissen_bauen.py vergessen wurde
        for frage, ziel in {"spiel stürzt dauernd ab": "crash-basic-fixes", "kann ich mit ps5 freunden spielen": "crossplay", "wie bekomm ich keelan": "keelan-freischalten",
                            "how to beat gluttony": "gluttony-mechanik", "wer ist karel": "karel", "how do i reset my arche tuning": "arche-tuning-reset"}.items():
            with self.subTest(frage):
                sicher, treffer = w.suchen(frage, v.vektor(frage))
                self.assertTrue(sicher)
                self.assertEqual(treffer[0]["id"], ziel)
        for frage in ("wie koche ich nudeln", "schreib mir ein gedicht", "best football player", "qwertz", "", "?" * 200):
            self.assertFalse(w.suchen(frage, v.vektor(frage))[0], frage)
        for frage in ("wie bekomme ich ajax", "how do i unlock ajax"):  # nie eine andere Figur
            self.assertTrue(all("ajax" in e["id"] or "ajax" in str(e["fragen"]).lower() for e in w.suchen(frage, v.vektor(frage))[1]))


@unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
class Urteil(MitDateien):
    def test_daumen_ändern_das_urteil(self):
        """Auf der Seite „Läufe“ reicht ein Klick auf den Daumen, auch bei Läufen ohne Urteil. Der Lauf klappt dabei nicht auf."""
        app = self.app()
        lauf = {"held": "Ultimate-Gley", "waffe": "Sturmgewehr", "build": "Waffe", "modus": "Trials", "gut": True, "karten": ["Hypernova"],
                "loadout": None, "zeit": "2026-12-27 12:00"}
        offen = {"lauf": lauf | {"gut": None, "zeit": "2026-12-27 13:00"}, "karten": [{"name": "Hypernova", "merkmale": [], "stärken": []}]}
        app.läufe, app.wahl["fertig"] = [lauf], [offen]
        dom = browser(seite(app, """const rufe = []; window.pywebview.api.senden = (name, werte) => rufe.push([name, ...werte]); seite("läufe");
            const daumen = (wo) => alle(wo + " summary .chips button"), stand = [...daumen("#läufe")].map((k) => k.getAttribute("aria-pressed"));
            for (const k of [...daumen("#offene"), ...daumen("#laufliste")]) k.click();
            const pre = neu("pre", "", JSON.stringify([stand, rufe, alle("#läufe details[open]").length, $("#fertig").hidden])); pre.id = "aus"; document.body.append(pre);"""),
                      "--dump-dom")
        stand, rufe, aufgeklappt, frage_weg = json.loads(html.unescape(re.search(r'<pre id="aus">(.*?)</pre>', dom, re.DOTALL)[1]))
        self.assertEqual(stand, ["false", "false", "true", "false"])
        self.assertEqual(rufe, [["fertig_werten", offen, True], ["fertig_werten", offen, False], ["eintrag", "lauf", lauf, False]])
        self.assertEqual((aufgeklappt, frage_weg), (0, True))


if __name__ == "__main__":
    unittest.main()
