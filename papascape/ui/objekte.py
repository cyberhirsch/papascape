"""Bewegliche Elemente auf dem Bild: Text, Sticker, Sprechblasen, Formen.

Alle Maße sind Bildpunkte des Fotos. (cx, cy) ist die Mitte, ``winkel`` in Grad.
"""

from __future__ import annotations

import copy
import math
from functools import lru_cache

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPainterPathStroker, QPen, QPolygonF, QTransform,
)
from PySide6.QtSvg import QSvgRenderer

from .stil import DATEN

STICKER = {
    "herz": "Herz", "stern": "Stern", "smiley": "Lächeln", "lachen": "Lachen", "verliebt": "Verliebt",
    "cool": "Cool", "blume": "Blume", "sonne": "Sonne", "wolke": "Wolke", "regenbogen": "Regenbogen",
    "blitz": "Blitz", "krone": "Krone", "partyhut": "Partyhut", "brille": "Brille", "schnurrbart": "Schnurrbart",
    "ballon": "Luftballon", "torte": "Torte", "geschenk": "Geschenk", "tanne": "Tannenbaum", "pfote": "Pfote",
    "katze": "Katze", "haken": "Haken", "kreuz": "Kreuz", "hierher": "Pfeil",
}
FORMEN = ["Linie", "Pfeil", "Rechteck", "Abgerundet", "Kreis", "Dreieck", "Stern", "Herz"]
BLASEN = ["Rund", "Eckig", "Gedanke", "Ausruf"]


@lru_cache(maxsize=None)
def sticker_zeichner(name: str) -> QSvgRenderer:
    return QSvgRenderer(QByteArray((DATEN / "sticker" / f"{name}.svg").read_bytes()))


class Objekt:
    gleichmaessig = True   # beim Ziehen an der Ecke Seitenverhältnis behalten
    nur_laenge = False     # nur links und rechts ziehen (Linien)
    mindest = 8

    def __init__(self, cx, cy, b, h):
        self.cx, self.cy, self.b, self.h, self.winkel = float(cx), float(cy), float(b), float(h), 0.0

    def kopie(self):
        return copy.deepcopy(self)

    def rechteck(self) -> QRectF:
        return QRectF(-self.b / 2, -self.h / 2, self.b, self.h)

    def abbildung(self) -> QTransform:
        t = QTransform()
        t.translate(self.cx, self.cy)
        t.rotate(self.winkel)
        return t

    def nach_innen(self, x, y) -> QPointF:
        umgekehrt, _ = self.abbildung().inverted()
        return umgekehrt.map(QPointF(x, y))

    def trifft(self, x, y, zugabe=0.0) -> bool:
        return self.rechteck().adjusted(-zugabe, -zugabe, zugabe, zugabe).contains(self.nach_innen(x, y))

    def verschiebe(self, dx, dy):
        self.cx += dx
        self.cy += dy

    def strecke(self, f):
        """Alles um den Faktor f vergrößern (Bildgröße geändert)."""
        self.cx *= f
        self.cy *= f
        self.setze_masse(self.b * f, self.h * f, f)

    def setze_masse(self, b, h, f=None):
        self.b, self.h = max(self.mindest, b), max(self.mindest, h)

    def male(self, maler: QPainter):
        maler.save()
        maler.setTransform(self.abbildung(), True)
        self.zeichne(maler)
        maler.restore()

    def zeichne(self, maler):
        raise NotImplementedError


class Sticker(Objekt):
    def __init__(self, cx, cy, kante, name):
        masse = sticker_zeichner(name).viewBoxF()
        f = kante / max(masse.width(), masse.height())
        super().__init__(cx, cy, masse.width() * f, masse.height() * f)
        self.name = name

    def zeichne(self, maler):
        sticker_zeichner(self.name).render(maler, self.rechteck())


def _textpfad(zeilen, schrift: QFont, buendig: str):
    """Pfad mit Mitte bei (0, 0) sowie Breite und Höhe."""
    mass = QFontMetricsF(schrift)
    breiten = [mass.horizontalAdvance(z) for z in zeilen]
    b, abstand = max(breiten + [1.0]), mass.lineSpacing()
    h = abstand * len(zeilen)
    pfad = QPainterPath()
    pfad.setFillRule(Qt.FillRule.WindingFill)
    for i, (zeile, breite) in enumerate(zip(zeilen, breiten)):
        x = {"links": -b / 2, "mitte": -breite / 2, "rechts": b / 2 - breite}[buendig]
        pfad.addText(x, -h / 2 + i * abstand + mass.ascent() + mass.leading() / 2, schrift, zeile)
    return pfad, b, h


class Textobjekt(Objekt):
    def __init__(self, cx, cy, groesse, inhalt="Dein Text"):
        super().__init__(cx, cy, 10, 10)
        self.text, self.groesse = inhalt, float(groesse)
        self.schrift, self.fett, self.kursiv = "Nunito", True, False
        self.farbe, self.randfarbe = (255, 255, 255), (32, 41, 47)
        self.rand, self.schatten, self.buendig = 12, False, "mitte"
        self.messen()

    def qschrift(self, groesse=None) -> QFont:
        f = QFont(self.schrift)
        f.setPixelSize(max(1, round(groesse or self.groesse)))
        f.setBold(self.fett)
        f.setItalic(self.kursiv)
        f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        return f

    def pfad(self):
        return _textpfad((self.text or " ").split("\n"), self.qschrift(), self.buendig)

    def messen(self):
        _, b, h = self.pfad()
        self.b, self.h = b + self.groesse * 0.3, h

    def setze_masse(self, b, h, f=None):
        self.groesse = max(6.0, self.groesse * (f or max(b / self.b, h / self.h)))
        self.messen()

    def zeichne(self, maler):
        pfad, _, _ = self.pfad()
        if self.schatten:
            maler.save()
            v = self.groesse * 0.06
            maler.translate(v, v)
            maler.fillPath(pfad, QColor(0, 0, 0, 120))
            maler.restore()
        if self.rand:
            stift = QPen(QColor(*self.randfarbe), self.groesse * self.rand / 100 * 1.4)
            stift.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            maler.strokePath(pfad, stift)
        maler.fillPath(pfad, QColor(*self.farbe))


class Sprechblase(Textobjekt):
    gleichmaessig = False

    def __init__(self, cx, cy, b, h, art="Rund"):
        super().__init__(cx, cy, h / 4, "Hallo!")
        self.b, self.h = float(b), float(h)
        self.art, self.schrift, self.fett = art, "Nunito", True
        self.farbe, self.flaeche = (32, 41, 47), (255, 255, 255)
        self.randfarbe, self.rand = (32, 41, 47), 0
        self.spitze = (-0.32, 0.95)  # Anteil an Breite und Höhe, von der Mitte aus

    def messen(self):
        pass  # Größe bestimmt der Benutzer, der Text passt sich an

    def setze_masse(self, b, h, f=None):
        Objekt.setze_masse(self, b, h)

    def spitzenpunkt(self) -> QPointF:
        return QPointF(self.spitze[0] * self.b, self.spitze[1] * self.h)

    def setze_spitze(self, punkt: QPointF):
        self.spitze = (punkt.x() / self.b, punkt.y() / self.h)

    def umriss(self) -> QPainterPath:
        r = self.rechteck()
        pfad = QPainterPath()
        if self.art == "Eckig":
            ecke = min(self.b, self.h) * 0.12
            pfad.addRoundedRect(r, ecke, ecke)
        elif self.art == "Gedanke":
            pfad.setFillRule(Qt.FillRule.WindingFill)
            n = 11
            pfad.addEllipse(r.adjusted(self.b * .1, self.h * .1, -self.b * .1, -self.h * .1))
            for i in range(n):
                w = 2 * math.pi * i / n
                p = QPointF(math.cos(w) * self.b * 0.37, math.sin(w) * self.h * 0.35)
                pfad.addEllipse(p, self.b * 0.15, self.h * 0.17)
            pfad = pfad.simplified()
        elif self.art == "Ausruf":
            punkte, n = [], 16
            for i in range(n * 2):
                w = math.pi * i / n
                f = 0.5 if i % 2 == 0 else 0.385
                punkte.append(QPointF(math.cos(w) * self.b * f, math.sin(w) * self.h * f))
            pfad.addPolygon(QPolygonF(punkte))
            pfad.closeSubpath()
        else:
            pfad.addEllipse(r)
        ziel = self.spitzenpunkt()
        laenge = math.hypot(ziel.x(), ziel.y())
        if laenge < 1 or pfad.contains(ziel):
            return pfad
        if self.art == "Gedanke":
            for t, g in ((0.62, 0.075), (0.83, 0.052), (1.0, 0.034)):
                p = QPointF(ziel.x() * t, ziel.y() * t)
                if not pfad.contains(p):
                    tropfen = QPainterPath()
                    tropfen.addEllipse(p, min(self.b, self.h) * g, min(self.b, self.h) * g)
                    pfad = pfad.united(tropfen)
            return pfad
        dicke = min(self.b, self.h) * 0.13
        nx, ny = -ziel.y() / laenge * dicke, ziel.x() / laenge * dicke
        wurzel = QPointF(ziel.x() * 0.25, ziel.y() * 0.25)
        dreieck = QPainterPath()
        dreieck.addPolygon(QPolygonF([QPointF(wurzel.x() + nx, wurzel.y() + ny), ziel,
                                      QPointF(wurzel.x() - nx, wurzel.y() - ny)]))
        dreieck.closeSubpath()
        return pfad.united(dreieck)

    def zeichne(self, maler):
        umriss = self.umriss()
        stift = QPen(QColor(*self.randfarbe), max(1.0, min(self.b, self.h) * 0.025))
        stift.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        maler.setPen(stift)
        maler.setBrush(QColor(*self.flaeche))
        maler.drawPath(umriss)
        if not self.text.strip():
            return
        innen_b, innen_h = self.b * 0.72, self.h * (0.78 if self.art == "Eckig" else 0.62)
        zeilen, groesse = self._umbrechen(innen_b, innen_h)
        pfad, _, _ = _textpfad(zeilen, self.qschrift(groesse), self.buendig)
        maler.fillPath(pfad, QColor(*self.farbe))

    def _umbrechen(self, b, h):
        """Sucht die größte Schrift, bei der der umgebrochene Text hineinpasst."""
        def versuch(groesse):
            mass = QFontMetricsF(self.qschrift(groesse))
            zeilen = []
            for absatz in self.text.split("\n"):
                zeile = ""
                for wort in absatz.split(" "):
                    lang = f"{zeile} {wort}".strip()
                    if zeile and mass.horizontalAdvance(lang) > b:
                        zeilen.append(zeile)
                        zeile = wort
                    else:
                        zeile = lang
                zeilen.append(zeile)
            passt = (mass.lineSpacing() * len(zeilen) <= h
                     and max(mass.horizontalAdvance(z) for z in zeilen) <= b)
            return passt, zeilen
        unten, oben = 4.0, max(5.0, self.h * 0.45)
        for _ in range(12):
            mitte = (unten + oben) / 2
            if versuch(mitte)[0]:
                unten = mitte
            else:
                oben = mitte
        return versuch(unten)[1], unten


class Form(Objekt):
    gleichmaessig = False

    def __init__(self, cx, cy, b, h, art="Rechteck", dicke=6):
        super().__init__(cx, cy, b, h)
        self.art, self.dicke = art, float(dicke)
        self.farbe, self.flaeche = (215, 38, 61), (255, 210, 63)
        self.gefuellt = False
        if self.nur_laenge:
            self.h = self._linienhoehe()

    @property
    def nur_laenge(self):
        return self.art in ("Linie", "Pfeil")

    def _linienhoehe(self):
        return self.dicke * (4 if self.art == "Pfeil" else 1) + 2

    def setze_dicke(self, dicke):
        self.dicke = max(1.0, dicke)
        if self.nur_laenge:
            self.h = self._linienhoehe()

    def setze_masse(self, b, h, f=None):
        super().setze_masse(b, h)
        if f:
            self.dicke *= f
        if self.nur_laenge:
            self.h = self._linienhoehe()

    def pfad(self) -> QPainterPath:
        r, p = self.rechteck(), QPainterPath()
        if self.art == "Rechteck":
            p.addRect(r)
        elif self.art == "Abgerundet":
            e = min(self.b, self.h) * 0.2
            p.addRoundedRect(r, e, e)
        elif self.art == "Kreis":
            p.addEllipse(r)
        elif self.art == "Dreieck":
            p.addPolygon(QPolygonF([QPointF(0, r.top()), r.bottomRight(), r.bottomLeft()]))
            p.closeSubpath()
        elif self.art == "Stern":
            punkte = []
            for i in range(10):
                w = math.pi * i / 5 - math.pi / 2
                f = 1 if i % 2 == 0 else 0.42
                punkte.append(QPointF(math.cos(w) * f * self.b / 2 / 0.951,
                                      (math.sin(w) * f + 0.0955) * self.h / 1.809))
            p.addPolygon(QPolygonF(punkte))
            p.closeSubpath()
        else:  # Herz
            b, h = self.b, self.h
            p.moveTo(0, h * 0.5)
            p.cubicTo(-b * 0.62, h * 0.08, -b * 0.6, -h * 0.5, -b * 0.25, -h * 0.5)
            p.cubicTo(-b * 0.1, -h * 0.5, 0, -h * 0.38, 0, -h * 0.24)
            p.cubicTo(0, -h * 0.38, b * 0.1, -h * 0.5, b * 0.25, -h * 0.5)
            p.cubicTo(b * 0.6, -h * 0.5, b * 0.62, h * 0.08, 0, h * 0.5)
        return p

    def zeichne(self, maler):
        farbe = QColor(*self.farbe)
        if self.nur_laenge:
            ende = self.b / 2
            maler.setPen(QPen(farbe, self.dicke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            if self.art == "Pfeil":
                kopf = min(self.dicke * 4, self.b * 0.6)
                maler.drawLine(QPointF(-ende, 0), QPointF(ende - kopf * 0.8, 0))
                maler.setPen(Qt.PenStyle.NoPen)
                maler.setBrush(farbe)
                maler.drawPolygon(QPolygonF([QPointF(ende, 0), QPointF(ende - kopf, -kopf * 0.55),
                                             QPointF(ende - kopf, kopf * 0.55)]))
            else:
                maler.drawLine(QPointF(-ende, 0), QPointF(ende, 0))
            return
        stift = QPen(farbe, self.dicke)
        stift.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        maler.setPen(stift)
        maler.setBrush(QBrush(QColor(*self.flaeche)) if self.gefuellt else Qt.BrushStyle.NoBrush)
        maler.drawPath(self.pfad())

    def trifft(self, x, y, zugabe=0.0):
        if self.gefuellt or self.nur_laenge:
            return super().trifft(x, y, zugabe)
        # hohle Formen greift man am Rand, damit Dahinterliegendes erreichbar bleibt
        breit = QPainterPathStroker()
        breit.setWidth(self.dicke + 2 * zugabe + 4)
        return breit.createStroke(self.pfad()).contains(self.nach_innen(x, y))
