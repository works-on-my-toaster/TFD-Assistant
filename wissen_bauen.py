"""Start: python wissen_bauen.py   Nach jeder Änderung an den Fragen in spielwissen.json: berechnet ihre Vektoren neu."""
import numpy as np

import einfach
import verstehen

if __name__ == "__main__":
    modell = verstehen.Verstehen(einfach.MODELL)
    sätze = [satz for satz, _ in verstehen.Spielwissen(einfach.ORDNER / "spielwissen.json", (), "").sätze]
    np.save(einfach.ORDNER / "spielwissen.npy", np.stack([modell.vektor(satz) for satz in sätze]).astype(np.float16))
    print(len(sätze), "Fragen")
