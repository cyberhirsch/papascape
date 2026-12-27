"""Collage, Aneinanderfügen, Teilen, GIF-Bilder."""

from __future__ import annotations

import math

import numpy as np

from .dateien import BildFehler
from .geometrie import _auflegen, _flaeche, _runde_maske, einpassen, fuellen, groesse

MAX_PUNKTE = 200_000_000


def _raster(*zeilen):
    """Zeilen als (Höhenanteil, [Breitenanteile]) -> Felder (x, y, b, h) von 0 bis 1."""
    felder, y = [], 0.0
    gesamt = sum(z[0] for z in zeilen)
    for hoch, breiten in zeilen:
        x, summe = 0.0, sum(breiten)
        for b in breiten:
            felder.append((x, y, b / summe, hoch / gesamt))
            x += b / summe
        y += hoch / gesamt
    return felder


def _gekippt(felder):
    return [(y, x, h, b) for x, y, b, h in felder]


_GROSS_LINKS = [(0, 0, 2 / 3, 1), (2 / 3, 0, 1 / 3, 1 / 2), (2 / 3, 1 / 2, 1 / 3, 1 / 2)]

VORLAGEN: dict[int, list] = {
    1: [_raster((1, [1]))],
    2: [_raster((1, [1, 1])), _raster((1, [1]), (1, [1])), _raster((1, [2, 1])), _raster((2, [1]), (1, [1]))],
    3: [_GROSS_LINKS, _gekippt(_GROSS_LINKS), _raster((1, [1, 1, 1])), _raster((1, [1]), (1, [1]), (1, [1]))],
    4: [_raster((1, [1, 1]), (1, [1, 1])), _raster((2, [1]), (1, [1, 1, 1])),
        _gekippt(_raster((2, [1]), (1, [1, 1, 1]))), _raster((1, [2, 1]), (1, [1, 2]))],
    5: [_raster((1, [1, 1]), (1, [1, 1, 1])), _raster((1, [1, 1, 1]), (1, [1, 1])),
        _gekippt(_raster((1, [1, 1]), (1, [1, 1, 1]))), _raster((2, [1]), (1, [1, 1, 1, 1]))],
    6: [_raster((1, [1, 1, 1]), (1, [1, 1, 1])), _raster((1, [1, 1]), (1, [1, 1]), (1, [1, 1])),
        [(0, 0, 2 / 3, 2 / 3), (2 / 3, 0, 1 / 3, 1 / 3), (2 / 3, 1 / 3, 1 / 3, 1 / 3),
         (0, 2 / 3, 1 / 3, 1 / 3), (1 / 3, 2 / 3, 1 / 3, 1 / 3), (2 / 3, 2 / 3, 1 / 3, 1 / 3)]],
    7: [_raster((1, [1, 1]), (1, [1, 1, 1]), (1, [1, 1])), _raster((1, [1, 1, 1]), (1, [1]), (1, [1, 1, 1]))],
    8: [_raster((1, [1, 1, 1]), (1, [1, 1]), (1, [1, 1, 1])), _raster((1, [1] * 4), (1, [1] * 4))],
    9: [_raster((1, [1] * 3), (1, [1] * 3), (1, [1] * 3)), _raster((2, [1]), (1, [1] * 4), (1, [1] * 4))],
}


def vorlagen_fuer(anzahl: int) -> list:
    if anzahl in VORLAGEN:
        return VORLAGEN[anzahl]
    spalten = math.ceil(math.sqrt(anzahl))
    zeilen, rest = [], anzahl
    while rest > 0:
        n = min(spalten, rest)
        zeilen.append((1, [1] * n))
        rest -= n
    return [_raster(*zeilen), _gekippt(_raster(*zeilen))]


def zellen(felder, b, h, abstand):
    """Felder in Bildpunkte umrechnen, überall mit gleichem Abstand."""
    ib, ih = b - abstand, h - abstand
    aus = []
    for fx, fy, fb, fh in felder:
        x0, y0 = round(abstand + fx * ib), round(abstand + fy * ih)
        x1, y1 = round((fx + fb) * ib), round((fy + fh) * ih)
        aus.append((x0, y0, max(1, x1 - x0), max(1, y1 - y0)))
    return aus


def collage(bilder, felder, b, h, abstand=20, farbe=(255, 255, 255), radius=0, lagen=None) -> np.ndarray:
    """lagen: je Bild (Zoom, x 0..1, y 0..1)."""
    aus = _flaeche(h, b, farbe)
    for i, (x, y, zb, zh) in enumerate(zellen(felder, b, h, abstand)):
        if i >= len(bilder) or bilder[i] is None:
            continue
        zoom, vx, vy = (lagen[i] if lagen and i < len(lagen) else (1.0, 0.5, 0.5))
        stueck = fuellen(bilder[i], zb, zh, zoom, (vx, vy))
        if radius:
            stueck[..., 3] = (stueck[..., 3].astype(np.uint16) * _runde_maske(zh, zb, radius) // 255).astype(np.uint8)
        _auflegen(aus, stueck, x, y)
    return aus


def aneinander(bilder, art="nebeneinander", spalten=2, angleichen=True, abstand=0,
               farbe=(255, 255, 255)) -> np.ndarray:
    if not bilder:
        raise BildFehler("Bitte zuerst Fotos hinzufügen.")
    if art == "nebeneinander":
        reihen = [list(bilder)]
    elif art == "untereinander":
        reihen = [[x] for x in bilder]
    else:
        reihen = [list(bilder[i:i + spalten]) for i in range(0, len(bilder), spalten)]
    if art == "raster":
        zb = max(x.shape[1] for x in bilder)
        zh = max(x.shape[0] for x in bilder)
        if angleichen:
            reihen = [[fuellen(x, zb, zh) for x in r] for r in reihen]
        spaltenbreite, zeilenhoehe = [zb] * min(spalten, len(bilder)), [zh] * len(reihen)
    elif art == "nebeneinander":
        ziel = max(x.shape[0] for x in bilder)
        if angleichen:
            reihen = [[groesse(x, round(x.shape[1] * ziel / x.shape[0]), ziel) for x in reihen[0]]]
        spaltenbreite, zeilenhoehe = [x.shape[1] for x in reihen[0]], [ziel]
    else:
        ziel = max(x.shape[1] for x in bilder)
        if angleichen:
            reihen = [[groesse(r[0], ziel, round(r[0].shape[0] * ziel / r[0].shape[1]))] for r in reihen]
        spaltenbreite, zeilenhoehe = [ziel], [r[0].shape[0] for r in reihen]
    B = sum(spaltenbreite) + abstand * (len(spaltenbreite) + 1)
    H = sum(zeilenhoehe) + abstand * (len(zeilenhoehe) + 1)
    if B * H > MAX_PUNKTE:
        raise BildFehler("Das Ergebnis wäre zu groß. Nimm weniger oder kleinere Fotos.")
    aus = _flaeche(H, B, farbe)
    y = abstand
    for reihe, zh in zip(reihen, zeilenhoehe):
        x = abstand
        for bild, zb in zip(reihe, spaltenbreite):
            _auflegen(aus, bild, x + (zb - bild.shape[1]) // 2, y + (zh - bild.shape[0]) // 2)
            x += zb + abstand
        y += zh + abstand
    return aus


def teile(bild, zeilen: int, spalten: int) -> list[tuple[int, int, np.ndarray]]:
    """Zerlegt lückenlos; Restpunkte verteilen sich gleichmäßig."""
    h, b = bild.shape[:2]
    if zeilen > h or spalten > b:
        raise BildFehler("Das Bild ist zu klein für so viele Teile.")
    ys = [round(i * h / zeilen) for i in range(zeilen + 1)]
    xs = [round(i * b / spalten) for i in range(spalten + 1)]
    return [(z + 1, s + 1, bild[ys[z]:ys[z + 1], xs[s]:xs[s + 1]].copy())
            for z in range(zeilen) for s in range(spalten)]


def gif_bilder(bilder, breite: int, fuellend=False, farbe=(255, 255, 255)) -> list[np.ndarray]:
    """Bringt alle Bilder auf die Größe des ersten."""
    if not bilder:
        return []
    h = max(1, round(bilder[0].shape[0] * breite / bilder[0].shape[1]))
    aus = []
    for bild in bilder:
        if fuellend:
            aus.append(fuellen(bild, breite, h))
            continue
        f = min(breite / bild.shape[1], h / bild.shape[0])
        klein = groesse(bild, max(1, min(breite, round(bild.shape[1] * f))), max(1, min(h, round(bild.shape[0] * f))))
        flaeche = _flaeche(h, breite, farbe)
        _auflegen(flaeche, klein, (breite - klein.shape[1]) // 2, (h - klein.shape[0]) // 2)
        aus.append(flaeche)
    return aus


def stapel_bearbeiten(bild, o: dict) -> np.ndarray:
    """Wendet die Einstellungen der Stapelbearbeitung auf ein Bild an."""
    from . import effekte
    from .geometrie import drehen90, rahmen

    if o.get("drehen") == "rechts":
        bild = drehen90(bild, True)
    elif o.get("drehen") == "links":
        bild = drehen90(bild, False)
    if o.get("max_kante"):
        bild = einpassen(bild, o["max_kante"])
    if o.get("automatisch"):
        bild = effekte.automatisch(bild)
    if o.get("helligkeit") or o.get("kontrast"):
        bild = effekte.licht(bild, o.get("helligkeit", 0), o.get("kontrast", 0))
    if o.get("saettigung"):
        bild = effekte.farbe(bild, o["saettigung"])
    if o.get("schaerfe"):
        bild = effekte.schaerfe(bild, o["schaerfe"])
    if o.get("filter"):
        bild = effekte.filter_anwenden(bild, o["filter"])
    if o.get("rahmen"):
        bild = rahmen(bild, o["rahmen"], 5, o.get("rahmenfarbe", (255, 255, 255)))[0]
    return bild
