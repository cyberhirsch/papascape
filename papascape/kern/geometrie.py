"""Zuschneiden, Drehen, Größe, Rahmen."""

from __future__ import annotations

import math

import cv2
import numpy as np


def zuschneiden(bild, x, y, b, h) -> np.ndarray:
    H, B = bild.shape[:2]
    x, y = int(np.clip(round(x), 0, B - 1)), int(np.clip(round(y), 0, H - 1))
    b, h = int(np.clip(round(b), 1, B - x)), int(np.clip(round(h), 1, H - y))
    return bild[y:y + h, x:x + b].copy()


def drehen90(bild, rechts=True) -> np.ndarray:
    return cv2.rotate(bild, cv2.ROTATE_90_CLOCKWISE if rechts else cv2.ROTATE_90_COUNTERCLOCKWISE)


def spiegeln(bild, waagerecht=True) -> np.ndarray:
    return cv2.flip(bild, 1 if waagerecht else 0)


def innenrechteck(b, h, grad) -> tuple[int, int]:
    """Größtes Rechteck ohne leere Ecken nach dem Drehen."""
    w = math.radians(abs(grad))
    if w < 1e-6:
        return b, h
    lang, kurz = max(b, h), min(b, h)
    s, c = math.sin(w), math.cos(w)
    if kurz <= 2 * s * c * lang:
        halb = kurz / 2
        nb, nh = (halb / s, halb / c) if b >= h else (halb / c, halb / s)
    else:
        c2 = c * c - s * s
        nb, nh = (b * c - h * s) / c2, (h * c - b * s) / c2
    return max(1, int(nb)), max(1, int(nh))


def ausrichten(bild, grad: float) -> np.ndarray:
    """Dreht um kleine Winkel (im Uhrzeigersinn) und schneidet die Ecken weg."""
    if abs(grad) < 0.01:
        return bild.copy()
    h, b = bild.shape[:2]
    nb, nh = innenrechteck(b, h, grad)
    m = cv2.getRotationMatrix2D(((b - 1) / 2, (h - 1) / 2), -grad, 1)
    m[0, 2] += (nb - b) / 2
    m[1, 2] += (nh - h) / 2
    return cv2.warpAffine(bild, m, (nb, nh), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def groesse(bild, b: int, h: int) -> np.ndarray:
    b, h = max(1, int(b)), max(1, int(h))
    if (b, h) == (bild.shape[1], bild.shape[0]):
        return bild.copy()
    kleiner = b * h < bild.shape[0] * bild.shape[1]
    return cv2.resize(bild, (b, h), interpolation=cv2.INTER_AREA if kleiner else cv2.INTER_CUBIC)


def einpassen(bild, max_kante: int, vergroessern=False) -> np.ndarray:
    h, b = bild.shape[:2]
    f = max_kante / max(h, b)
    if f >= 1 and not vergroessern:
        return bild
    return groesse(bild, max(1, round(b * f)), max(1, round(h * f)))


def fuellen(bild, b: int, h: int, zoom=1.0, versatz=(0.5, 0.5)) -> np.ndarray:
    """Füllt b×h ganz aus; Überstehendes fällt weg. versatz 0..1 wählt den Ausschnitt."""
    H, B = bild.shape[:2]
    f = max(b / B, h / H) * max(1.0, zoom)
    ab, ah = min(B, b / f), min(H, h / f)
    x, y = (B - ab) * versatz[0], (H - ah) * versatz[1]
    return groesse(zuschneiden(bild, x, y, ab, ah), b, h)


# ---------------------------------------------------------------- Rahmen

RAHMEN = ["Einfacher Rand", "Doppelrand", "Sofortbild", "Passepartout", "Filmstreifen",
          "Runde Ecken", "Schatten", "Unscharfer Rand", "Rahmenlinie"]


def _runde_maske(h, b, radius) -> np.ndarray:
    """Weich gezeichnete Kante durch vierfache Auflösung nur in den Ecken."""
    r = int(min(radius, h // 2, b // 2))
    maske = np.full((h, b), 255, np.uint8)
    if r < 1:
        return maske
    ecke = np.zeros((r * 4, r * 4), np.uint8)
    cv2.circle(ecke, (r * 4, r * 4), r * 4, 255, -1)
    ecke = cv2.resize(ecke, (r, r), interpolation=cv2.INTER_AREA)
    maske[:r, :r] = ecke
    maske[:r, -r:] = ecke[:, ::-1]
    maske[-r:, :r] = ecke[::-1]
    maske[-r:, -r:] = ecke[::-1, ::-1]
    return maske


def _flaeche(h, b, farbe) -> np.ndarray:
    f = np.empty((h, b, 4), np.uint8)
    f[:] = (*farbe[:3], 255)
    return f


def _auflegen(unten, oben, x, y):
    h, b = oben.shape[:2]
    ziel = unten[y:y + h, x:x + b]
    if oben[..., 3].min() == 255:
        ziel[:] = oben
        return
    a = oben[..., 3:4].astype(np.float32) / 255
    ua = ziel[..., 3:4].astype(np.float32) / 255
    ga = a + ua * (1 - a)
    rgb = (oben[..., :3] * a + ziel[..., :3] * ua * (1 - a)) / np.maximum(ga, 1e-6)
    ziel[..., :3] = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
    ziel[..., 3:4] = (ga * 255 + 0.5).astype(np.uint8)


def rahmen(bild, art: str, breite=5, farbe=(255, 255, 255)) -> tuple[np.ndarray, int, int]:
    """breite in Prozent der kürzeren Seite. Gibt (Bild, Versatz x, Versatz y) zurück."""
    h, b = bild.shape[:2]
    r = max(1, round(min(h, b) * breite / 100))
    if art == "Rahmenlinie":
        r = max(1, round(r * 0.2))
    if art == "Sofortbild":
        r = max(1, round(min(h, b) * (0.02 + breite / 160)))
        unten = r * 4
        aus = _flaeche(h + r + unten, b + 2 * r, farbe)
        _auflegen(aus, bild, r, r)
        return aus, r, r
    if art == "Doppelrand":
        aus = _flaeche(h + 2 * r, b + 2 * r, farbe)
        kontrast = (40, 44, 52) if sum(farbe[:3]) > 380 else (245, 245, 245)
        a, d = round(r * 0.5), max(1, round(r * 0.14))
        aus[a:-a, a:-a, :3] = kontrast
        aus[a + d:-(a + d), a + d:-(a + d), :3] = farbe[:3]
        _auflegen(aus, bild, r, r)
        return aus, r, r
    if art == "Passepartout":
        aussen, innen = max(1, round(r * 0.35)), r * 2
        g = aussen + innen
        aus = _flaeche(h + 2 * g, b + 2 * g, farbe)
        karton = aus[aussen:-aussen, aussen:-aussen]
        karton[..., :3] = (250, 248, 243)
        k = max(1, round(r * 0.08))
        kante = aus[g - k:g + h + k, g - k:g + b + k]
        kante[..., :3] = (205, 200, 190)
        _auflegen(aus, bild, g, g)
        return aus, g, g
    if art == "Filmstreifen":
        hoch = max(6, round(r * 1.9))
        quer = b >= h
        q = bild if quer else cv2.rotate(bild, cv2.ROTATE_90_CLOCKWISE)
        qh, qb = q.shape[:2]
        aus = _flaeche(qh + 2 * hoch, qb, (18, 18, 20))
        _auflegen(aus, q, 0, hoch)
        lh, lb = max(2, round(hoch * 0.5)), max(2, round(hoch * 0.36))
        anzahl = max(1, round(qb / (lb * 2)))
        loch = _runde_maske(lh, lb, lb * 0.25)[..., None].astype(np.float32) / 255
        for i in range(anzahl):
            x = round((i + 0.5) * qb / anzahl - lb / 2)
            for y in ((hoch - lh) // 2, qh + hoch + (hoch - lh) // 2):
                x0, x1 = max(0, x), min(qb, x + lb)
                stueck = aus[y:y + lh, x0:x1, :3]
                m = loch[:, x0 - x:x1 - x]
                stueck[:] = (stueck * (1 - m) + np.array(farbe[:3], np.float32) * m).astype(np.uint8)
        if not quer:
            return cv2.rotate(aus, cv2.ROTATE_90_COUNTERCLOCKWISE), hoch, 0
        return aus, 0, hoch
    if art == "Runde Ecken":
        aus = bild.copy()
        maske = _runde_maske(h, b, r * 2)
        aus[..., 3] = cv2.multiply(aus[..., 3], maske, scale=1 / 255)
        return aus, 0, 0
    if art == "Schatten":
        g = r * 2
        aus = _flaeche(h + 2 * g, b + 2 * g, farbe)
        maske = np.zeros(aus.shape[:2], np.uint8)
        v = max(1, r // 4)
        maske[g + v:g + h + v, g + v:g + b + v] = 150
        t = max(1, r // 8)
        klein = cv2.resize(maske, (max(1, aus.shape[1] // t), max(1, aus.shape[0] // t)), interpolation=cv2.INTER_AREA)
        klein = cv2.GaussianBlur(klein, (0, 0), max(0.6, r * 0.45 / t))
        dunkel = cv2.resize(klein, (aus.shape[1], aus.shape[0]), interpolation=cv2.INTER_LINEAR)
        aus[..., :3] = cv2.multiply(aus[..., :3], cv2.cvtColor(255 - dunkel, cv2.COLOR_GRAY2RGB), scale=1 / 255)
        _auflegen(aus, bild, g, g)
        return aus, g, g
    if art == "Unscharfer Rand":
        g = r * 2
        H, B = h + 2 * g, b + 2 * g
        klein = fuellen(bild, max(8, B // 12), max(8, H // 12))
        klein = cv2.GaussianBlur(klein, (0, 0), max(1.0, max(klein.shape) / 50))
        aus = cv2.resize(klein, (B, H), interpolation=cv2.INTER_CUBIC)
        aus[..., :3] = (aus[..., :3] * 0.82).astype(np.uint8)
        aus[..., 3] = 255
        _auflegen(aus, bild, g, g)
        return aus, g, g
    aus = _flaeche(h + 2 * r, b + 2 * r, farbe)
    _auflegen(aus, bild, r, r)
    return aus, r, r
