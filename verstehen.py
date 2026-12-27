"""Ordnet frei formulierte Fragen zu. Das Modell schreibt nichts selbst: Es vergleicht nur, welcher bekannten Frage eine neue am ähnlichsten ist.

Modell: multilingual-e5-small von intfloat (MIT), verkleinert auf 118 MB. Fehlt es, antwortet der Chat ohne es.
"""
import collections
import json
import math
import re
import unicodedata

import numpy as np

# Was der Chat in fenster.html sicher versteht, und wie Leute es sonst sagen. None: Darüber weiß die App nichts.
BEDEUTUNGEN = {
    "beste Waffen": ["Welche Waffe macht am meisten Schaden?", "Welche Knarre haut richtig rein?", "Womit soll ich schießen?",
        "Which gun hits the hardest?", "What should I shoot with?", "Was ist die beste Knarre im Spiel?", "Welche Schusswaffe soll ich leveln?",
        "best gun in the game", "which weapon should I level"],
    "beste Waffen für Bosse": ["Womit mache ich am meisten Schaden gegen große Gegner?", "Welche Waffe haut einen Koloss schnell um?",
        "Which gun kills a Colossus fastest?", "What do I use for high single target damage?", "Waffe gegen Kolosse",
        "Schaden auf ein einzelnes Ziel, welche Waffe", "weapon for bossing", "highest boss damage weapon"],
    "beste Waffen für Farmen": ["Welche Waffe räumt viele kleine Gegner auf einmal weg?", "Womit töte ich große Gruppen?",
        "Which gun clears lots of enemies at once?", "Waffe für Gegnerwellen", "weapon for mobbing", "gun for farming"],
    "bester Descendant": ["Wen soll ich spielen?", "Welche Figur soll ich als Nächstes freischalten?", "Mit wem fange ich als Neuling an?",
        "Who should I play?", "Which character should I unlock next?", "Who is good for beginners?", "Welcher Charakter ist gerade der stärkste?",
        "Welche Figur lohnt sich?", "Wer ist aktuell in der Meta?", "strongest character right now", "which descendant is worth building"],
    "bester Descendant für Bosse": ["Mit wem besiege ich große Gegner am schnellsten?", "Wer macht am meisten Schaden an einem Koloss?",
        "Who kills a Colossus fastest?", "Welche Figur gegen Kolosse?", "Charakter für Bosskämpfe", "best character for bossing"],
    "bester Descendant für Farmen": ["Mit wem räume ich schnell viele Gegner weg?", "Wer eignet sich zum Sammeln von Material?",
        "Who clears groups of enemies fastest?", "Who should I use to grind materials?", "Welche Figur zum Farmen?", "Charakter für viele Gegner",
        "best farming character", "best mobbing character"],
    "Welche Karten in Trials": ["Was wähle ich in Trials aus?", "Welche Boni sind in den Prüfungen am besten?", "What do I choose in Trials?",
        "Which buffs are best in a Trials run?", "Welche Verbesserungen nehme ich in Trials?", "trials upgrades", "best trials picks"],
    "Welche Karten in Onslaught": ["Was wähle ich in Onslaught aus?", "Welche Arche-Parameter sind am besten?", "What do I choose in Onslaught?",
        "Which Arche parameters are best?", "Welche Verbesserungen nehme ich in Onslaught?", "onslaught upgrades"],
    "bester Build für mich": ["Wie soll ich meine Figur ausrüsten?", "Was soll ich einbauen, damit ich stärker werde?", "Wie werde ich stärker?",
        "How should I gear my character?", "How do I get stronger?", "What should I equip?", "Wie mache ich mit meiner Figur mehr Schaden?",
        "Meine Figur ist zu schwach", "Welche Ausrüstung brauche ich?", "my damage is too low", "how do I deal more damage with my character"],
    "bester Build für Trials": ["Wie rüste ich mich für Trials aus?", "What should I equip for Trials?"],
    "bester Build für Onslaught": ["Wie rüste ich mich für Onslaught aus?", "What should I equip for Onslaught?"],
    "bester Build für Bosse": ["Wie rüste ich mich gegen einen Koloss aus?", "What should I equip against a Colossus?"],
    "was wurde generft": ["Was ist jetzt schwächer als früher?", "Was haben sie kaputt gemacht?", "What did they make weaker?",
        "Welche Sachen sind schlechter geworden?", "Wer wurde abgeschwächt?", "what is weaker now", "who got worse"],
    "was wurde gebufft": ["Was ist jetzt stärker als früher?", "Was haben sie verbessert?", "What did they make stronger?",
        "Welche Sachen sind besser geworden?", "Wer wurde verstärkt?", "what is better now"],
    "was ist neu": ["Was hat das letzte Update gebracht?", "Was ist im neuen Patch anders?", "What did the last update bring?",
        "Was wurde zuletzt geändert?", "Patchnotes", "recent changes"],
    "welche Descendants machen Feuer": ["Wer kann Gegner verbrennen?", "Who burns enemies?", "Wer hat Feuerfähigkeiten?", "who has fire skills"],
    "welche Descendants machen Kälte": ["Wer kann Gegner einfrieren?", "Who can freeze enemies?", "Wer hat Eisfähigkeiten?", "ice character"],
    "welche Descendants machen Gift": ["Wer kann Gegner vergiften?", "Who poisons enemies?", "Wer hat Giftfähigkeiten?", "who has poison skills"],
    "welche Descendants machen Elektro": ["Wer macht Schaden mit Strom und Blitzen?", "Who uses lightning?", "Wer hat Stromfähigkeiten?",
        "who has electric skills"],
    "wird man gebannt": ["Ist die App sicher für mein Konto?", "Kann Nexon mich dafür sperren?", "Is this app safe for my account?",
        "Will I lose my account?", "Ist das legal?", "Ist das erlaubt oder ein Cheat?", "is this cheating"],
    "es kommt kein Tipp, keine Tipps": ["Die App erkennt nichts im Spiel", "Warum zeigt die App nichts an?", "The app doesn't detect anything",
        "Why is nothing showing up in the game?", "Das Overlay geht nicht", "Die App funktioniert nicht im Spiel", "the overlay is not working"],
    "wie entstehen die Punkte": ["Warum bekommt eine Karte so eine Bewertung?", "Woher weißt du, welche Karte gut ist?", "How do you rate a card?"],
    "Schaden messen": ["Wie sehe ich, wie viel Schaden ich mache?", "How do I see how much damage I do?", "Wo sehe ich meine DPS?",
        "Schaden aufzeichnen", "track my dps"],
    "Lauf war gut": ["Lernt die App aus meinen Runden?", "Does the app learn from my matches?"],
    "welche Tasten": ["Womit bediene ich die App im Spiel?", "Which buttons control the app?"],
    "wie funktioniert die App": ["Was muss ich am Anfang einstellen?", "Wie richte ich das hier ein?", "How do I set this up?"],
    None: ["Wie ist das Wetter heute?", "Erzähl mir einen Witz", "Wer bist du?", "Wie geht es dir?", "Wie spät ist es?", "Was kostet das Spiel?",
        "Wie viele Leute spielen das noch?", "Wie bekomme ich schnell Gold?", "Wie steige ich schneller auf?", "Wie finde ich Freunde zum Spielen?",
        "Warum stürzt mein Spiel ab?", "Wie ändere ich meine Grafikeinstellungen?", "Welche Skins gibt es?", "Was passiert in der Geschichte?",
        "Wann kommt die nächste Season?", "Wie heißt die Hauptstadt von Frankreich?", "Was soll ich heute kochen?", "Hallo", "Danke",
        "What's the weather like?", "Tell me a joke", "Who are you?", "How do I earn gold fast?", "How do I level up faster?",
        "Why does my game crash?", "Which skins are there?", "What is the story about?", "How many people still play this?",
        "When is the next season?", "Hello", "Thanks", "Was ist fünf plus fünf?", "Wer ist Präsident?", "Wie bekomme ich Caliber?",
        "Wo finde ich Baupläne?", "Wie trete ich einem Clan bei?", "Wie vergrößere ich mein Lager?", "Gibt es Crossplay?",
        "Wie handle ich mit Freunden?", "Wie viel kostet der Battle Pass?", "Bestes Restaurant in der Stadt", "Wer hat das Fußballspiel gewonnen?",
        "Was ist der Sinn des Lebens?", "Mein Internet ist langsam", "Hilf mir bei den Hausaufgaben", "bla bla", "du bist blöd",
        "where do I find blueprints", "how do I join a clan", "how do I get more storage", "is there crossplay", "who won the match yesterday",
        "what is two times three", "can you write code for me", "recommend me a movie", "how long is the main quest", "where is the vendor"]}

# So fragt der Chat dann selbst nach, Deutsch und Englisch
GEMEINT = {
    "beste Waffen": ("Welche Waffen sind die besten?", "Which weapons are the best?"),
    "beste Waffen für Bosse": ("Welche Waffen sind die besten für Bosse?", "Which weapons are the best for bosses?"),
    "beste Waffen für Farmen": ("Welche Waffen sind die besten zum Farmen?", "Which weapons are the best for farming?"),
    "bester Descendant": ("Welcher Descendant ist der beste?", "Which Descendant is the best?"),
    "bester Descendant für Bosse": ("Welcher Descendant ist der beste für Bosse?", "Which Descendant is the best for bosses?"),
    "bester Descendant für Farmen": ("Welcher Descendant ist der beste zum Farmen?", "Which Descendant is the best for farming?"),
    "Welche Karten in Trials": ("Welche Karten sind in Trials die besten?", "Which cards are the best in Trials?"),
    "Welche Karten in Onslaught": ("Welche Karten sind in Onslaught die besten?", "Which cards are the best in Onslaught?"),
    "bester Build für mich": ("Welcher Build ist gut für mich?", "Which build is good for me?"),
    "bester Build für Trials": ("Welche Builds gibt es für Trials?", "Which builds are there for Trials?"),
    "bester Build für Onslaught": ("Welche Builds gibt es für Onslaught?", "Which builds are there for Onslaught?"),
    "bester Build für Bosse": ("Welche Builds gibt es für Bosse?", "Which builds are there for bosses?"),
    "was wurde generft": ("Was wurde generft?", "What got nerfed?"),
    "was wurde gebufft": ("Was wurde gebufft?", "What got buffed?"),
    "was ist neu": ("Was wurde zuletzt geändert?", "What changed recently?"),
    "welche Descendants machen Feuer": ("Welche Descendants haben Feuer?", "Which Descendants have fire?"),
    "welche Descendants machen Kälte": ("Welche Descendants haben Kälte?", "Which Descendants have chill?"),
    "welche Descendants machen Gift": ("Welche Descendants haben Gift?", "Which Descendants have toxic?"),
    "welche Descendants machen Elektro": ("Welche Descendants haben Elektro?", "Which Descendants have electric?"),
    "wird man gebannt": ("Kann ich gebannt werden?", "Can I get banned?"),
    "es kommt kein Tipp, keine Tipps": ("Warum kommen keine Tipps?", "Why are there no tips?"),
    "wie entstehen die Punkte": ("Wie entstehen die Punkte?", "How are the points made?"),
    "Schaden messen": ("Wie kann ich meinen Schaden messen?", "How do I measure my damage?"),
    "Lauf war gut": ("Was bringt „Lauf war gut“?", "What does \"Good run\" do?"),
    "welche Tasten": ("Welche Tasten gibt es?", "Which keys are there?"),
    "wie funktioniert die App": ("Wie funktioniert die App?", "How do I use this app?")}
# An 58 neuen Fragen gemessen, die nicht oben stehen: 48 richtig, 2 falsch, 8-mal unnötig "weiß ich nicht"
GLÄTTUNG, SICHER, ABSTAND = 0.1, 0.25, 0.05


class Verstehen:
    """Lädt das Modell erst bei der ersten Frage, die es braucht."""

    def __init__(self, ordner):
        import onnxruntime
        import sentencepiece
        optionen = onnxruntime.SessionOptions()
        optionen.intra_op_num_threads = 1  # das Spiel braucht die Kerne
        self.modell = onnxruntime.InferenceSession(str(ordner / "modell.onnx"), optionen, providers=["CPUExecutionProvider"])
        self.worte = sentencepiece.SentencePieceProcessor(model_proto=(ordner / "woerter.model").read_bytes())
        self.sätze = [(satz, ziel) for ziel, sätze in BEDEUTUNGEN.items() for satz in ([ziel] if ziel else []) + sätze]
        self.ziele = list(BEDEUTUNGEN)
        vektoren, welches = np.stack([self.vektor(satz) for satz, _ in self.sätze]), [self.ziele.index(ziel) for _, ziel in self.sätze]
        # Aus allen Beispielen lernen (Ridge-Regression) trifft besser als nur der ähnlichste Satz
        self.lehre = vektoren.T @ np.linalg.solve(vektoren @ vektoren.T + GLÄTTUNG * np.eye(len(vektoren)), np.eye(len(self.ziele))[welches])

    def vektor(self, text):
        # Das Modell zählt die Wörter um eins versetzt, 0 und 2 rahmen den Satz ein, 3 heißt unbekannt
        nummern = [0, *(n + 1 if n else 3 for n in self.worte.encode("query: " + text)[:120]), 2]
        eingabe = {"input_ids": nummern, "attention_mask": [1] * len(nummern), "token_type_ids": [0] * len(nummern)}
        namen = {e.name for e in self.modell.get_inputs()}
        v = self.modell.run(None, {k: np.array([w], np.int64) for k, w in eingabe.items() if k in namen})[0][0].mean(0)
        return v / np.linalg.norm(v)

    def deuten(self, frage, vektor=None):
        """(Deutsch, Englisch) einer Frage, die der Chat sicher versteht, oder None, wenn keine klar genug passt."""
        nähe = (self.vektor(frage) if vektor is None else vektor) @ self.lehre
        beste, zweite = np.sort(nähe)[:-3:-1]
        return GEMEINT.get(self.ziele[int(nähe.argmax())]) if beste >= SICHER and beste - zweite >= ABSTAND else None


# Ab wann eine Antwort sofort dasteht und ab wann der Chat ähnliche Fragen anbietet, mit Modell und ohne
# KLAR reicht, wenn der zweitbeste Eintrag um VORSPRUNG dahinter liegt oder eine Figur genannt ist: Dann ist die Auswahl schon klein
SOFORT, KLAR, VORSPRUNG, ÄHNLICH, ÄHNLICH_OHNE = 0.73, 0.6, 0.1, 0.5, 0.55


def wörter(text):
    text = unicodedata.normalize("NFD", text.lower().replace("ß", "ss"))
    return re.findall(r"[a-z0-9]+", "".join(z for z in text if not unicodedata.combining(z)))


def stücke(text):
    """Vier Buchstaben am Stück: So passen auch "Reaktoren" und "Reaktor" zusammen."""
    return {f" {w} "[i:i + 4] for w in wörter(text) for i in range(max(1, len(w) - 1))}


class Spielwissen:
    """Fragen und Antworten aus spielwissen.json. Mit Modell zählt der Sinn einer Frage, ohne nur ihre Wörter."""

    def __init__(self, datei, figuren, heute):
        einträge = json.loads(datei.read_text(encoding="utf-8"))
        self.gilt = [heute <= e.get("gilt_bis", heute) for e in einträge]  # abgelaufene Events und Codes nicht mehr zeigen
        self.einträge, self.figuren = einträge, set(figuren)
        self.sätze = [(satz, i) for i, e in enumerate(einträge) for satz in e["fragen"][0] + e["fragen"][1]]
        self.wem = np.array([i for _, i in self.sätze])
        self.namen = [frozenset().union(*(self.genannt(satz) for satz in e["fragen"][0] + e["fragen"][1])) for e in einträge]
        self.wo = collections.defaultdict(list)  # Stück → Sätze
        for i, (satz, _) in enumerate(self.sätze):
            for s in stücke(satz):
                self.wo[s].append(i)
        self.länge = np.array([self.gewicht(stücke(satz)) for satz, _ in self.sätze])
        self.vektoren = None
        self.themen = sorted({t for e in einträge if (t := self.thema(e, 1)) and len(t) > 2}, key=len, reverse=True)

    def genannt(self, text):
        return self.figuren & set(wörter(text))

    def seltenheit(self, stück):
        return math.log((len(self.sätze) + 1) / (len(self.wo.get(stück, ())) + 0.5))

    def gewicht(self, stücke_):
        return math.sqrt(sum(self.seltenheit(s) ** 2 for s in stücke_)) or 1

    def vektoren_laden(self, datei):
        """Vorab berechnet, siehe wissen_bauen.py: Hier dauerte es eine halbe Minute."""
        v = np.load(datei).astype(np.float32)
        if len(v) != len(self.sätze):
            raise ValueError("spielwissen.npy passt nicht zu spielwissen.json")
        self.mitte = v.mean(0)  # alle Vektoren zeigen in eine ähnliche Richtung, erst ohne sie sieht man Unterschiede
        v -= self.mitte
        self.vektoren = v / np.linalg.norm(v, axis=1, keepdims=True)

    @staticmethod
    def thema(eintrag, sprache):
        """Worum es im Titel geht, etwa "Frost Walker", damit der Chat weiß, was mit "den" gemeint ist. Eigennamen heißen in beiden Sprachen gleich."""
        titel = [satz[0].rstrip("?") for satz in eintrag["fragen"]]
        namen = [[re.sub(r"['’]s?$", "", n) for n in re.findall(r"(?<=\s)[A-ZÄÖÜ][\w.-]*(?:['’]\w+)?(?:\s+(?:(?:of the|of|the)\s+)?[A-ZÄÖÜ][\w.-]*(?:['’]\w+)?)*", t) if len(n) > 1 and n not in ("German", "PC", "Deutsch")] for t in titel]
        return next((n for n in namen[1] if n in titel[sprache]), next(iter(namen[sprache]), None))

    def genanntes_thema(self, frage):
        """Das längste Thema, das in der Frage steht: Wer nach Kuiper fragt, meint danach mit "das" Kuiper, auch wenn die Antwort anders heißt."""
        text = f" {' '.join(wörter(frage))} "
        return next((t for t in self.themen if f" {' '.join(wörter(t))} " in text), None)

    def suchen(self, frage, vektor=None, ohne=(), streng=False):
        """(ob die erste Antwort sicher passt, bis zu drei Einträge). ohne: Titel, die schon dastanden.
        streng: Den Namen hat der Chat selbst ergänzt, er macht den Treffer nicht sicherer"""
        if vektor is not None and self.vektoren is not None:
            vektor = vektor - self.mitte
            nähe, ab = self.vektoren @ (vektor / np.linalg.norm(vektor)), ÄHNLICH
        else:
            nähe, ab, gesucht = np.zeros(len(self.sätze)), ÄHNLICH_OHNE, stücke(frage)
            for s in gesucht & self.wo.keys():
                nähe[self.wo[s]] += self.seltenheit(s) ** 2
            nähe /= self.länge * self.gewicht(gesucht)
        punkte = np.full(len(self.einträge), -1.0)
        np.maximum.at(punkte, self.wem, nähe)
        genannt = self.genannt(frage)
        for i, namen in enumerate(self.namen):  # wer nach Ajax fragt, will nichts über Viessa wissen
            if not self.gilt[i] or ohne and not {self.einträge[i]["fragen"][s][0] for s in (0, 1)}.isdisjoint(ohne) or (genannt or namen) and not genannt & namen:
                punkte[i] = -1
        beste = [int(i) for i in np.argsort(-punkte)[:3] if punkte[i] >= ab]
        erster, zweiter = np.sort(punkte)[:-3:-1]
        sicher = ab == ÄHNLICH and (erster >= SOFORT or erster >= KLAR and (bool(genannt) and not streng or erster - zweiter >= VORSPRUNG))
        return bool(beste and sicher), [self.einträge[i] for i in beste]
