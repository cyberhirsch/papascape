"""Pinselstriche, Fleckenretusche und rote Augen."""

from __future__ import annotations

import math

import cv2
import numpy as np

from . import effekte


class Strich:
    """Ein Pinselstrich, der ``quelle`` mit weicher Maske ins Bild blendet.

    Das Bild wird immer aus dem Zustand vor dem Strich berechnet. So wird eine
    Stelle nicht stärker, wenn man innerhalb eines Strichs öfter darüberfährt.
    ``vorher`` spart eine Kopie, wenn der alte Zustand schon gesichert ist.
    ``quelle(x0, y0, x1, y1)`` liefert das RGBA-Feld für den Ausschnitt.
    """

    def __init__(self, bild: np.ndarray, quelle, radius: float, haerte=0.5, deckkraft=1.0,
                 auch_alpha=False, vorher=None):
        self.bild = bild
        self.vorher = bild.copy() if vorher is None else vorher
        self.quelle = quelle
        self.radius = max(0.5, radius)
        self.haerte = min(max(haerte, 0.0), 1.0)
        self.deckkraft = deckkraft
        self.auch_alpha = auch_alpha
        self.maske = np.zeros(bild.shape[:2], np.float32)
        self.letzter: tuple[float, float] | None = None

    def nach(self, x: float, y: float):
        """Zieht weiter bis (x, y); gibt das geänderte Rechteck x0,y0,x1,y1 zurück."""
        ax, ay = self.letzter or (x, y)
        self.letzter = (x, y)
        r = self.radius + 1
        H, B = self.bild.shape[:2]
        x0, x1 = max(0, math.floor(min(ax, x) - r)), min(B, math.ceil(max(ax, x) + r) + 1)
        y0, y1 = max(0, math.floor(min(ay, y) - r)), min(H, math.ceil(max(ay, y) + r) + 1)
        if x0 >= x1 or y0 >= y1:
            return None
        gx = np.arange(x0, x1, dtype=np.float32)[None] + 0.5
        gy = np.arange(y0, y1, dtype=np.float32)[:, None] + 0.5
        dx, dy = x - ax, y - ay
        laenge = dx * dx + dy * dy
        if laenge > 1e-6:
            t = np.clip(((gx - ax) * dx + (gy - ay) * dy) / laenge, 0, 1)
            abstand = np.hypot(gx - ax - t * dx, gy - ay - t * dy)
        else:
            abstand = np.hypot(gx - x, gy - y)
        weich = max(1.0, self.radius * (1 - self.haerte))
        neu = np.clip((self.radius + 0.5 - abstand) / weich, 0, 1)
        neu = neu * neu * (3 - 2 * neu)
        teil = self.maske[y0:y1, x0:x1]
        np.maximum(teil, neu, out=teil)
        alt = self.vorher[y0:y1, x0:x1].astype(np.float32)
        quelle = self.quelle(x0, y0, x1, y1).astype(np.float32)
        a = teil[..., None] * self.deckkraft
        if self.auch_alpha:
            a = a * quelle[..., 3:4] / 255
            va = alt[..., 3:4] / 255
            ga = a + va * (1 - a)
            rgb = (quelle[..., :3] * a + alt[..., :3] * va * (1 - a)) / np.maximum(ga, 1e-6)
            aus = np.concatenate([rgb, ga * 255], axis=-1)
        else:
            aus = alt + (quelle - alt) * a
        self.bild[y0:y1, x0:x1] = np.clip(aus + 0.5, 0, 255).astype(np.uint8)
        return x0, y0, x1, y1


def quelle_farbe(rgb):
    def hole(x0, y0, x1, y1):
        feld = np.empty((y1 - y0, x1 - x0, 4), np.uint8)
        feld[:] = (*rgb[:3], 255)
        return feld
    return hole


def quelle_bild(bild):
    return lambda x0, y0, x1, y1: bild[y0:y1, x0:x1]


def quelle_versetzt(bild, dx: float, dy: float):
    """Für den Klonstempel: gleiche Größe, aber um (dx, dy) versetzt gelesen."""
    dx, dy = round(dx), round(dy)
    H, B = bild.shape[:2]

    def hole(x0, y0, x1, y1):
        ys = np.arange(y0, y1) + dy
        xs = np.arange(x0, x1) + dx
        feld = bild[np.clip(ys, 0, H - 1)[:, None], np.clip(xs, 0, B - 1)[None]].copy()
        # außerhalb des Bildes gibt es nichts zu kopieren: dort bleibt alles, wie es ist
        aussen = ((ys < 0) | (ys >= H))[:, None] | ((xs < 0) | (xs >= B))[None]
        feld[aussen] = bild[y0:y1, x0:x1][aussen]
        return feld
    return hole


def _haut(b, block):
    glatt = cv2.bilateralFilter(np.ascontiguousarray(b[..., :3]), 0 if block < 4 else 9, 34, max(2, block / 3))
    glatt = cv2.GaussianBlur(glatt, (0, 0), max(0.6, block / 14))
    rgb = cv2.addWeighted(glatt, 0.8, b[..., :3], 0.2, 0)
    return np.dstack([rgb, b[..., 3]])


# Name -> Funktion(Ausschnitt, Merkmalsgröße in Bildpunkten, Lage)
EFFEKTPINSEL = {
    "Aufhellen": lambda b, g, v: effekte.licht(b, helligkeit=45),
    "Abdunkeln": lambda b, g, v: effekte.licht(b, helligkeit=-45),
    "Mehr Farbe": lambda b, g, v: effekte.farbe(b, saettigung=60),
    "Schwarz-Weiß": lambda b, g, v: effekte.sw(b),
    "Wärmer": lambda b, g, v: effekte.farbe(b, waerme=55),
    "Kühler": lambda b, g, v: effekte.farbe(b, waerme=-55),
    "Unscharf": lambda b, g, v: cv2.GaussianBlur(b, (0, 0), max(1.0, g / 2.5)),
    "Schärfer": lambda b, g, v: effekte.schaerfe(b, 70),
    "Verpixeln": lambda b, g, v: effekte.mosaik(b, g * 2, v),
    "Haut glätten": lambda b, g, v: _haut(b, g),
}


def quelle_effekt(bild, name: str, groesse: float):
    """Berechnet den Effekt nur für den nötigen Ausschnitt (mit Zugabe am Rand)."""
    funktion = EFFEKTPINSEL[name]
    H, B = bild.shape[:2]
    zugabe = int(groesse * 3) + 8

    def hole(x0, y0, x1, y1):
        ax, ay = max(0, x0 - zugabe), max(0, y0 - zugabe)
        feld = funktion(bild[ay:min(H, y1 + zugabe), ax:min(B, x1 + zugabe)].copy(), groesse, (ax, ay))
        return feld[y0 - ay:y1 - ay, x0 - ax:x1 - ax]
    return hole


def _scheibe(d: int, weich: float) -> np.ndarray:
    m = (d - 1) / 2
    y, x = np.mgrid[:d, :d].astype(np.float32)
    a = np.hypot(x - m, y - m) / max(m, 0.5)
    return np.clip((1 - a) / weich, 0, 1)


def fleck_entfernen(bild: np.ndarray, x: float, y: float, radius: float):
    """Ersetzt einen Fleck durch passende Struktur aus der Nachbarschaft (ändert ``bild``)."""
    H, B = bild.shape[:2]
    r = max(2, int(round(radius * 1.25)))
    cx, cy = int(x), int(y)
    d = 2 * r + 1
    polster = r * 5
    gross = cv2.copyMakeBorder(
        bild[max(0, cy - polster):cy + polster + 1, max(0, cx - polster):cx + polster + 1],
        max(0, polster - cy), max(0, cy + polster + 1 - H),
        max(0, polster - cx), max(0, cx + polster + 1 - B), cv2.BORDER_REFLECT_101)
    m = polster
    ziel = gross[m - r:m + r + 1, m - r:m + r + 1, :3].astype(np.float32)
    maske = _scheibe(d, 0.3)
    ring = (maske < 0.35) & (_scheibe(d, 1.0) > 0.0)
    bester, bester_wert = None, None
    for abstand in (2.1, 2.9, 3.7):
        for winkel in range(0, 360, 30):
            ox = int(round(math.cos(math.radians(winkel)) * abstand * r))
            oy = int(round(math.sin(math.radians(winkel)) * abstand * r))
            stueck = gross[m + oy - r:m + oy + r + 1, m + ox - r:m + ox + r + 1, :3].astype(np.float32)
            if stueck.shape != ziel.shape:
                continue
            rand = stueck[ring] - ziel[ring]
            versatz = rand.mean(0)
            innen = stueck[maske > 0.5]
            wert = (np.abs(rand - versatz).mean() + 0.5 * np.abs(versatz).mean()
                    + 0.6 * np.abs(innen - np.median(stueck[ring], axis=0)).mean())
            if bester_wert is None or wert < bester_wert:
                bester, bester_wert = stueck - versatz, wert
    if bester is None:
        return None
    neu = ziel + (bester - ziel) * maske[..., None]
    x0, y0 = max(0, cx - r), max(0, cy - r)
    x1, y1 = min(B, cx + r + 1), min(H, cy + r + 1)
    if x0 >= x1 or y0 >= y1:
        return None
    teil = neu[y0 - cy + r:y1 - cy + r, x0 - cx + r:x1 - cx + r]
    bild[y0:y1, x0:x1, :3] = np.clip(teil + 0.5, 0, 255).astype(np.uint8)
    return x0, y0, x1, y1


def rote_augen(bild: np.ndarray, x: float, y: float, radius: float):
    """Färbt nur deutlich rote Punkte im Kreis dunkel-neutral (ändert ``bild``)."""
    H, B = bild.shape[:2]
    r = max(2, int(round(radius)))
    cx, cy = int(x), int(y)
    x0, y0, x1, y1 = max(0, cx - r), max(0, cy - r), min(B, cx + r + 1), min(H, cy + r + 1)
    if x0 >= x1 or y0 >= y1:
        return None
    teil = bild[y0:y1, x0:x1, :3].astype(np.float32)
    rot, gb = teil[..., 0], teil[..., 1:].mean(-1)
    # Haut ist auch rötlich, aber lange nicht so satt wie ein Blitzauge
    maske = np.clip((rot / (gb + 12) - 1.55) / 0.5, 0, 1) * np.clip((rot - 45) / 30, 0, 1)
    gy, gx = np.mgrid[y0:y1, x0:x1]
    maske = maske * (np.hypot(gx - cx, gy - cy) <= r)
    maske = maske.astype(np.float32)
    if maske.max() < 0.2:
        return None
    k = max(3, r // 5 | 1)
    maske = cv2.morphologyEx(maske, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    maske = cv2.GaussianBlur(maske, (0, 0), max(0.6, r / 22))[..., None]
    dunkel = np.minimum(teil[..., 1], teil[..., 2])[..., None] * np.float32([0.85, 0.85, 0.9])
    bild[y0:y1, x0:x1, :3] = np.clip(teil + (dunkel - teil) * maske + 0.5, 0, 255).astype(np.uint8)
    return x0, y0, x1, y1
