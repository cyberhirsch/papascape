"""Farb-, Schärfe- und Filmeffekte.

Alle Funktionen nehmen ein RGBA-Feld (uint8) und geben ein neues zurück.
``skala`` ist das Verhältnis Vorschau zu Original, damit Radien in der
kleinen Vorschau genauso wirken wie im großen Bild.
"""

from __future__ import annotations

import cv2
import numpy as np

_X = np.arange(256, dtype=np.float32)


def _lut(kurve) -> np.ndarray:
    return np.clip(np.rint(kurve), 0, 255).astype(np.uint8)


def _lut_rgb(bild, r, g, b) -> np.ndarray:
    tabelle = np.stack([_lut(r), _lut(g), _lut(b), _lut(_X)], axis=-1)[None]
    return cv2.LUT(bild, tabelle)


def _grau(bild) -> np.ndarray:
    return cv2.cvtColor(bild, cv2.COLOR_RGBA2GRAY)


def _mit_alpha(rgb, bild) -> np.ndarray:
    return np.dstack([rgb, bild[..., 3]])


def mischen(a, b, anteil: float) -> np.ndarray:
    """anteil 0 ergibt a, 1 ergibt b."""
    if anteil <= 0:
        return a.copy()
    if anteil >= 1:
        return b
    return cv2.addWeighted(a, 1 - anteil, b, anteil, 0)


def _weich(bild, sigma: float) -> np.ndarray:
    """Gaußunschärfe; große Radien werden auf einer verkleinerten Fassung gerechnet."""
    if sigma < 0.15:
        return bild.copy()
    if sigma > 12 and min(bild.shape[:2]) > 64:
        teiler = min(int(sigma // 6) + 1, 16, min(bild.shape[:2]) // 8)
        h, b = bild.shape[:2]
        klein = cv2.resize(bild, (max(1, b // teiler), max(1, h // teiler)), interpolation=cv2.INTER_AREA)
        klein = cv2.GaussianBlur(klein, (0, 0), sigma / teiler)
        return cv2.resize(klein, (b, h), interpolation=cv2.INTER_LINEAR)
    return cv2.GaussianBlur(bild, (0, 0), sigma)


def _kante(bild) -> int:
    return max(bild.shape[:2])


# ---------------------------------------------------------------- Licht

def licht(bild, helligkeit=0, kontrast=0, gegenlicht=0, lichter=0) -> np.ndarray:
    """Alle Werte -100..100, gegenlicht und lichter 0..100."""
    aus = bild
    if gegenlicht or lichter:
        # Der Aufhellgrad richtet sich nach der Umgebung, so bleiben Details knackig.
        umgebung = _weich(_grau(bild), _kante(bild) / 60)
        t = umgebung.astype(np.float32) / 255
        faktor = np.ones_like(t)
        if gegenlicht:
            faktor += (gegenlicht / 100) * 1.7 * np.clip(1 - t / 0.62, 0, 1) ** 1.2
        if lichter:
            faktor -= (lichter / 100) * 0.45 * np.clip((t - 0.5) / 0.5, 0, 1)
        rgb = bild[..., :3].astype(np.float32) / 255
        hoch = faktor[..., None]
        # sanfte Kurve statt hartem Abschneiden bei Weiß
        rgb = np.where(hoch > 1, 1 - (1 - rgb) ** hoch, rgb * hoch)
        aus = _mit_alpha((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8), bild)
    if helligkeit or kontrast:
        x = _X / 255
        if helligkeit:
            x = x ** (2 ** (-helligkeit / 70))
        if kontrast > 0:
            k = kontrast / 100
            s = 0.5 - 0.5 * np.cos(np.pi * np.clip((x - 0.5) * (1 + 0.6 * k) + 0.5, 0, 1))
            x = x * (1 - k) + s * k
        elif kontrast < 0:
            x = 0.5 + (x - 0.5) * (1 + kontrast / 130)
        aus = _lut_rgb(aus, x * 255, x * 255, x * 255)
    return aus.copy() if aus is bild else aus


# ---------------------------------------------------------------- Farbe

def farbe(bild, saettigung=0, waerme=0, toenung=0) -> np.ndarray:
    """Werte -100..100. waerme: blau/orange, toenung: grün/magenta."""
    aus = bild
    if waerme or toenung:
        w, t = waerme / 100, toenung / 100
        aus = _lut_rgb(aus, _X * (1 + 0.22 * w + 0.06 * t), _X * (1 + 0.03 * w - 0.16 * t),
                       _X * (1 - 0.28 * w + 0.06 * t))
    if saettigung:
        grau = cv2.cvtColor(_grau(aus), cv2.COLOR_GRAY2RGB)
        s = saettigung / 100
        faktor = 1 + s if s < 0 else 1 + 1.4 * s
        rgb = cv2.addWeighted(aus[..., :3], faktor, grau, 1 - faktor, 0)
        aus = _mit_alpha(rgb, aus)
    return aus.copy() if aus is bild else aus


def weissabgleich_faktoren(rgb) -> tuple[float, float, float]:
    """Faktoren, die die angeklickte Farbe zu neutralem Grau machen."""
    r, g, b = (max(float(v), 4.0) for v in rgb)
    ziel = 0.299 * r + 0.587 * g + 0.114 * b
    return tuple(float(np.clip(ziel / v, 0.4, 2.5)) for v in (r, g, b))


def weissabgleich(bild, faktoren) -> np.ndarray:
    return _lut_rgb(bild, *(_X * f for f in faktoren))


def auto_weissabgleich_faktoren(bild) -> tuple[float, float, float]:
    """Schätzt den Farbstich aus den hellen, nicht überstrahlten Bildteilen."""
    schritt = max(1, _kante(bild) // 400)
    klein = bild[::schritt, ::schritt]
    rgb = klein[klein[..., 3] > 0][:, :3].astype(np.float32)
    if len(rgb) < 10:
        return (1.0, 1.0, 1.0)
    gut = rgb[(rgb.max(1) < 250) & (rgb.max(1) > 12)]
    if len(gut) < 10:
        return (1.0, 1.0, 1.0)
    # „Shades of Gray": Mittelweg aus Grauwelt und hellster Fläche
    mittel = ((gut / 255) ** 5).mean(0) ** (1 / 5) * 255
    voll = weissabgleich_faktoren(mittel)
    return tuple(1 + (f - 1) * 0.85 for f in voll)


def automatisch(bild, messbild=None) -> np.ndarray:
    """Ein-Klick-Verbesserung: Farbstich, Tonwerte und etwas Farbe."""
    mess = bild if messbild is None else messbild
    f = auto_weissabgleich_faktoren(mess)
    f = tuple(1 + (v - 1) * 0.6 for v in f)
    aus = weissabgleich(bild, f)
    grau = _grau(weissabgleich(mess, f))
    unten, mitte, oben = np.percentile(grau, (0.5, 50, 99.5))
    unten, oben = min(unten, 60), max(oben, 170)
    x = np.clip((_X - unten) / max(oben - unten, 1), 0, 1)
    m = np.clip((mitte - unten) / max(oben - unten, 1), 0.05, 0.95)
    gamma = np.clip(np.log(0.46) / np.log(m), 0.65, 1.25)
    y = x ** gamma * 255
    y = _X * 0.2 + y * 0.8
    return farbe(_lut_rgb(aus, y, y, y), saettigung=10)


def _spreizung(werte):
    """Kurve, die den genutzten Tonbereich auf 0..255 streckt. Fast einfarbige Bilder bleiben, wie sie sind."""
    unten, oben = np.percentile(werte, (0.5, 99.5))
    return _X if oben - unten < 12 else (_X - unten) * 255 / (oben - unten)


def _messpunkte(bild) -> np.ndarray:
    schritt = max(1, _kante(bild) // 800)
    klein = bild[::schritt, ::schritt]
    sichtbar = klein[klein[..., 3] > 0]
    return (sichtbar if len(sichtbar) else klein.reshape(-1, 4))[None]


def auto_level(bild, staerke=100) -> np.ndarray:
    """Streckt jede Farbe für sich und mindert so auch einen Farbstich."""
    mess = _messpunkte(bild)
    return mischen(bild, _lut_rgb(bild, *(_spreizung(mess[..., k]) for k in range(3))), staerke / 100)


def auto_kontrast(bild, staerke=100) -> np.ndarray:
    """Streckt alle Farben gleich, der Farbton bleibt."""
    kurve = _spreizung(_grau(_messpunkte(bild)))
    return mischen(bild, _lut_rgb(bild, kurve, kurve, kurve), staerke / 100)


# ---------------------------------------------------------------- Schärfe

def schaerfe(bild, staerke=0) -> np.ndarray:
    """staerke > 0 schärft, < 0 zeichnet weich (-100..100)."""
    if staerke > 0:
        weich = cv2.GaussianBlur(bild, (0, 0), _kante(bild) / 2200 + 0.4)
        k = staerke / 100 * 2.2
        rgb = cv2.addWeighted(bild[..., :3], 1 + k, weich[..., :3], -k, 0)
        return _mit_alpha(rgb, bild)
    if staerke < 0:
        return _weich(bild, (-staerke / 100) ** 1.5 * _kante(bild) / 60)
    return bild.copy()


# ---------------------------------------------------------------- Filter

def _vignette(bild, staerke) -> np.ndarray:
    h, b = bild.shape[:2]
    y = np.linspace(-1, 1, h, dtype=np.float32)[:, None]
    x = np.linspace(-1, 1, b, dtype=np.float32)[None]
    maske = 1 - staerke * np.clip((x * x + y * y) / 2 - 0.12, 0, 1) ** 1.1 * 1.3
    maske = (np.clip(maske, 0, 1) * 255).astype(np.uint8)
    rgb = cv2.multiply(bild[..., :3], cv2.cvtColor(maske, cv2.COLOR_GRAY2RGB), scale=1 / 255)
    return _mit_alpha(rgb, bild)


def _korn(bild, staerke, skala) -> np.ndarray:
    h, b = bild.shape[:2]
    groesse = max(1.0, _kante(bild) / skala / 1800) * skala
    kh, kb = max(1, int(h / max(groesse, 1))), max(1, int(b / max(groesse, 1)))
    rauschen = np.random.default_rng(7).normal(0, staerke, (kh, kb)).astype(np.float32)
    if (kh, kb) != (h, b):
        rauschen = cv2.resize(rauschen, (b, h), interpolation=cv2.INTER_LINEAR)
    plus = np.clip(rauschen, 0, 255).astype(np.uint8)
    minus = np.clip(-rauschen, 0, 255).astype(np.uint8)
    rgb = cv2.subtract(cv2.add(bild[..., :3], cv2.cvtColor(plus, cv2.COLOR_GRAY2RGB)),
                       cv2.cvtColor(minus, cv2.COLOR_GRAY2RGB))
    return _mit_alpha(rgb, bild)


def _toenen(bild, dunkel, hell) -> np.ndarray:
    grau = _grau(bild)
    tabellen = [_lut(d + (h - d) * _X / 255) for d, h in zip(dunkel, hell)]
    return np.dstack([t[grau] for t in tabellen] + [bild[..., 3]])


def _kurve(*punkte) -> np.ndarray:
    xs, ys = zip(*punkte)
    grob = np.interp(_X, xs, ys).astype(np.float32)
    kern = np.ones(41, np.float32) / 41
    return np.convolve(np.pad(grob, 20, mode="reflect", reflect_type="odd"), kern, "valid")


def sw(b, s=1.0):
    return _toenen(b, (0, 0, 0), (255, 255, 255))


def schwelle(b, s=1.0):
    """Nur reines Schwarz und reines Weiß; die Grenze richtet sich nach dem Foto."""
    _, hart = cv2.threshold(_grau(b), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return np.dstack([hart] * 3 + [b[..., 3]])


def sw_stark(b, s=1.0):
    return _vignette(licht(sw(b), kontrast=70), 0.5)


def sepia(b, s=1.0):
    return _toenen(b, (28, 14, 4), (255, 240, 208))


def _alter_film(b, s):
    k = farbe(b, saettigung=-30, waerme=25)
    k = _lut_rgb(k, _kurve((0, 38), (128, 142), (255, 248)), _kurve((0, 28), (128, 130), (255, 238)),
                 _kurve((0, 46), (128, 116), (255, 206)))
    return _korn(_vignette(k, 0.45), 7, s)


def _diafilm(b, s):
    k = farbe(licht(b, kontrast=38), saettigung=32, waerme=14)
    return _lut_rgb(k, _kurve((0, 0), (90, 86), (255, 255)), _kurve((0, 2), (128, 126), (255, 252)),
                    _kurve((0, 10), (128, 118), (255, 240)))


def _sofortbild(b, s):
    k = farbe(b, saettigung=-14)
    return _lut_rgb(k, _kurve((0, 26), (128, 144), (255, 255)), _kurve((0, 30), (128, 136), (255, 246)),
                    _kurve((0, 52), (128, 130), (255, 222)))


def _sommer(b, s):
    return farbe(licht(b, helligkeit=12, kontrast=12), saettigung=24, waerme=38)


def _winter(b, s):
    return farbe(licht(b, helligkeit=6, kontrast=14), saettigung=-18, waerme=-42)


def _kino(b, s):
    k = farbe(licht(b, kontrast=28), saettigung=8)
    return _vignette(_lut_rgb(k, _kurve((0, 0), (90, 78), (190, 206), (255, 255)),
                              _kurve((0, 12), (128, 128), (255, 244)),
                              _kurve((0, 36), (90, 104), (190, 172), (255, 218))), 0.3)


def _kreuz(b, s):
    k = licht(b, kontrast=30)
    return _lut_rgb(k, _kurve((0, 0), (80, 56), (180, 212), (255, 255)),
                    _kurve((0, 0), (80, 72), (180, 200), (255, 255)),
                    _kurve((0, 42), (128, 126), (255, 206)))


def _verblasst(b, s):
    k = farbe(b, saettigung=-38)
    kurve = _kurve((0, 52), (128, 142), (255, 236))
    return _lut_rgb(k, kurve, kurve, kurve + 5)


def _traum(b, s):
    weich = licht(_weich(b, _kante(b) / 70), helligkeit=12)
    rgb = 255 - cv2.multiply(255 - b[..., :3], 255 - weich[..., :3], scale=1 / 255)
    return _mit_alpha(cv2.addWeighted(b[..., :3], 0.45, rgb, 0.55, 0), b)


def _lichtleck(b, s):
    h, w = b.shape[:2]
    x = np.linspace(0, 1, w, dtype=np.float32)[None]
    y = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    links = np.exp(-(((x + 0.05) / 0.28) ** 2 + ((y - 0.3) / 0.75) ** 2))
    rechts = np.exp(-(((x - 1.02) / 0.18) ** 2 + ((y - 0.85) / 0.5) ** 2))
    schein = np.dstack([links * 240 + rechts * 230, links * 96 + rechts * 140, links * 30 + rechts * 60])
    rgb = cv2.add(_sofortbild(b, s)[..., :3], np.clip(schein, 0, 255).astype(np.uint8))
    return _mit_alpha(rgb, b)


def _koernig(b, s):
    return _korn(licht(sw(b), kontrast=35), 20, s)


def _bleistift(b, s):
    grau = _grau(b)
    kehrwert = _weich(255 - grau, _kante(b) / 140)
    strich = cv2.divide(grau, 255 - np.minimum(kehrwert, 254), scale=256)
    strich = _lut(255 * (_X / 255) ** 2.2)[strich]
    return np.dstack([strich] * 3 + [b[..., 3]])


def _in_klein(b, kante, funktion):
    """Malerische Effekte sind bei fester Arbeitsgröße schnell und überall gleich stark."""
    h, w = b.shape[:2]
    f = min(1.0, kante / max(h, w))
    klein = cv2.resize(b[..., :3], (max(1, int(w * f)), max(1, int(h * f))), interpolation=cv2.INTER_AREA)
    return cv2.resize(np.ascontiguousarray(funktion(klein)), (w, h), interpolation=cv2.INTER_CUBIC)


def _comic(b, s):
    def rechne(k):
        flaeche = k
        for _ in range(4):
            flaeche = cv2.bilateralFilter(flaeche, 7, 45, 7)
        stufen = _lut(np.floor(_X / 32) * 32 + 20)
        flaeche = cv2.addWeighted(cv2.LUT(flaeche, stufen), 0.7, flaeche, 0.3, 0)
        grau = cv2.medianBlur(cv2.cvtColor(k, cv2.COLOR_RGB2GRAY), 5)
        rand = cv2.adaptiveThreshold(grau, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 9, 5)
        return cv2.min(flaeche, cv2.cvtColor(rand, cv2.COLOR_GRAY2RGB))
    return farbe(_mit_alpha(_in_klein(b, 1200, rechne), b), saettigung=30)


def _gemaelde(b, s):
    def rechne(k):
        # Kuwahara-Filter: jeder Punkt übernimmt das ruhigste Nachbarviertel
        r = 4
        f = k.astype(np.float32)
        g = cv2.cvtColor(k, cv2.COLOR_RGB2GRAY).astype(np.float32)
        mittel = cv2.blur(f, (r + 1, r + 1))
        streu = cv2.blur(g * g, (r + 1, r + 1)) - cv2.blur(g, (r + 1, r + 1)) ** 2
        bester, aus = None, mittel
        for dy, dx in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            matrix = np.float32([[1, 0, dx * r / 2], [0, 1, dy * r / 2]])
            groesse = (k.shape[1], k.shape[0])
            st = cv2.warpAffine(streu, matrix, groesse, borderMode=cv2.BORDER_REPLICATE)
            mi = cv2.warpAffine(mittel, matrix, groesse, borderMode=cv2.BORDER_REPLICATE)
            if bester is None:
                bester, aus = st, mi
            else:
                besser = st < bester
                bester = np.where(besser, st, bester)
                aus = np.where(besser[..., None], mi, aus)
        return np.clip(aus, 0, 255).astype(np.uint8)
    return farbe(_mit_alpha(_in_klein(b, 1100, rechne), b), saettigung=25)


def _negativ(b, s):
    return _mit_alpha(255 - b[..., :3], b)


FILTER = {
    "Schwarz-Weiß": lambda b, s: sw(b),
    "S/W kräftig": lambda b, s: sw_stark(b),
    "S/W körnig": _koernig,
    "Sepia": lambda b, s: sepia(b),
    "Alter Film": _alter_film,
    "Diafilm": _diafilm,
    "Sofortbild": _sofortbild,
    "Lichtleck": _lichtleck,
    "Sommer": _sommer,
    "Winter": _winter,
    "Kino": _kino,
    "Farbdreher": _kreuz,
    "Verblasst": _verblasst,
    "Traumhaft": _traum,
    "Dunkler Rand": lambda b, s: _vignette(b, 1.0),
    "Bleistift": _bleistift,
    "Comic": _comic,
    "Gemälde": _gemaelde,
    "Negativ": _negativ,
}


def filter_anwenden(bild, name: str, staerke=100, skala=1.0) -> np.ndarray:
    return mischen(bild, FILTER[name](bild, skala), staerke / 100)


# ---------------------------------------------------------------- Mosaik

def mosaik(bild, block: int, versatz=(0, 0)) -> np.ndarray:
    """Verpixeln. ``versatz`` ist die Lage des Ausschnitts im Gesamtbild,
    damit das Raster beim Pinseln nicht springt."""
    block = max(2, int(block))
    h, b = bild.shape[:2]
    ox, oy = versatz[0] % block, versatz[1] % block
    gross = cv2.copyMakeBorder(bild, oy, (-(h + oy)) % block, ox, (-(b + ox)) % block, cv2.BORDER_REPLICATE)
    klein = cv2.resize(gross, (gross.shape[1] // block, gross.shape[0] // block), interpolation=cv2.INTER_AREA)
    gross = cv2.resize(klein, (gross.shape[1], gross.shape[0]), interpolation=cv2.INTER_NEAREST)
    return gross[oy:oy + h, ox:ox + b].copy()
