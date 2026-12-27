"""Texterkennung unter Linux: liest je Zeile ein Bild (Base64), antwortet je Zeile mit JSON. Dasselbe wie ocr.ps1 unter Windows."""
import base64
import io
import json
import os
import sys

import numpy as np
from PIL import Image
from rapidocr import RapidOCR

ausgabe, sys.stdout = sys.stdout, sys.stderr  # was die Pakete von sich geben, darf nicht zwischen die Antworten
os.nice(5)  # das Spiel geht vor
leser = RapidOCR(params={"Global.use_cls": False, "Global.log_level": "error", "Global.max_side_len": 4000, "Global.min_side_len": 1,
                         "Global.width_height_ratio": -1, "Det.limit_type": "max", "Det.limit_side_len": 960,
                         "EngineConfig.onnxruntime.intra_op_num_threads": 2})
for zeile in sys.stdin.buffer:
    bild = Image.open(io.BytesIO(base64.b64decode(zeile))).convert("RGB")
    text = leser(np.array(bild)[:, :, ::-1].copy(), use_cls=False)
    zeilen = []
    for wort, ecken in zip(text.txts or (), text.boxes if text.boxes is not None else ()):
        (links, oben), (rechts, unten) = ecken.min(0).tolist(), ecken.max(0).tolist()
        luft = (unten - oben) * 0.15  # ihre Kästen sind höher als die Schrift, die von Windows nicht
        zeilen.append({"text": wort, "links": links, "oben": oben + luft, "rechts": rechts, "unten": unten - luft})
    print(json.dumps(zeilen), file=ausgabe, flush=True)
