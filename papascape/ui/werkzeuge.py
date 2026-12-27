"""Alle Werkzeuge des Editors: je eine Tafel rechts plus Verhalten auf dem Bild."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QPlainTextEdit, QSpinBox, QToolButton, QVBoxLayout, QWidget

from ..kern import effekte, geometrie, retusche
from . import objekte, stil
from .bausteine import Auswahl, Farbknopf, Regler, Tafel, Wartezeiger, knopf, qbild, text


def reihe(*elemente) -> QWidget:
    w = QWidget()
    z = QHBoxLayout(w)
    z.setContentsMargins(0, 0, 0, 0)
    z.setSpacing(6)
    for e in elemente:
        z.addWidget(e, 1)
    return w


class Werkzeug:
    name = ""
    symbol = ""
    tipp = ""
    objekte_greifbar = True

    def __init__(self, editor):
        self.ed = editor
        self.dok = editor.dok
        self.wand = editor.leinwand
        self.tafel = Tafel(self.name)
        self.bauen()

    def bauen(self): ...
    def an(self): ...
    def aus(self): ...
    def bild_neu(self): ...
    def druck(self, x, y, e) -> bool: return False
    def bewegung(self, x, y, e): ...
    def los(self, x, y, e): ...
    def male(self, m): ...
    def zeiger(self): return None
    def objekt_gewaehlt(self, objekt): ...


# ==================================================================== Regler

class ReglerWerkzeug(Werkzeug):
    """Rechnet live auf einer kleinen Vorschau und erst beim Übernehmen im Original."""

    VORSCHAU = 1500

    def bauen(self):
        self._klein = None
        self._klein_von = None
        self._takt = QTimer(singleShot=True, interval=15)
        self._takt.timeout.connect(self.vorschau)
        self.regler: dict[str, Regler] = {}
        self.inhalt()
        self.fertig = knopf("Übernehmen", "check", True, self.uebernehmen)
        self.weg = knopf("Zurücksetzen", "undo-2", klick=self.zuruecksetzen)
        self.tafel.unten(self.fertig, self.weg)
        self._stand()

    def inhalt(self): ...

    def neuer_regler(self, schluessel, name, von=-100, bis=100, wert=0, einheit="", tipp=None):
        r = Regler(name, von, bis, wert, einheit, tipp)
        r.geaendert.connect(lambda _: self.angestossen())
        self.regler[schluessel] = r
        self.tafel.dazu(r)
        return r

    def werte(self) -> dict:
        return {k: r.wert() for k, r in self.regler.items()}

    def neutral(self) -> bool:
        return all(r.wert() == r.standard for r in self.regler.values())

    def rechne(self, bild, skala):
        """Gibt das Bild zurück, wahlweise mit Versatz (Bild, dx, dy)."""
        raise NotImplementedError

    def klein(self):
        if self._klein_von is not self.dok.bild:
            self._klein_von = self.dok.bild
            self._klein = geometrie.einpassen(self.dok.bild, self.VORSCHAU)
        return self._klein, self._klein.shape[1] / self.dok.bild.shape[1]

    def angestossen(self):
        self._stand()
        if not self._takt.isActive():
            self._takt.start()

    def _stand(self):
        offen = self.dok.offen() and not self.neutral()
        self.fertig.setEnabled(offen)
        self.weg.setEnabled(offen)

    def vorschau(self):
        if not self.dok.offen() or self.ed.werkzeug is not self:
            return
        if self.neutral():
            self.wand.zeige_vorschau(None)
            return
        klein, v = self.klein()
        aus = self.rechne(klein, v)
        feld, dx, dy = aus if isinstance(aus, tuple) else (aus, 0, 0)
        self.wand.zeige_vorschau(feld, v, dx / v, dy / v)

    def uebernehmen(self):
        self._takt.stop()
        if not self.dok.offen() or self.neutral():
            return
        with Wartezeiger():
            aus = self.rechne(self.dok.bild, 1.0)
        feld, dx, dy = aus if isinstance(aus, tuple) else (aus, 0, 0)
        self.wand.zeige_vorschau(None)
        self.dok.setze(self.name, feld, (dx, dy))
        self.zuruecksetzen()

    def zuruecksetzen(self):
        for r in self.regler.values():
            r.setze(r.standard, still=True)
        self.wand.zeige_vorschau(None)
        self._stand()

    def aus(self):
        # Wer weiterklickt, will seine Einstellung behalten. Rückgängig geht immer.
        if not self.neutral() and self.dok.offen():
            self.uebernehmen()
            self.ed.melde(f"„{self.name}“ übernommen. „Rückgängig“ nimmt es zurück.")

    def bild_neu(self):
        self._stand()
        if not self.neutral():
            self.angestossen()


class Licht(ReglerWerkzeug):
    name, symbol, tipp = "Licht", "sun", "Helligkeit, Kontrast und Gegenlicht"

    def inhalt(self):
        self.tafel.dazu(knopf("Automatisch verbessern", "wand-sparkles", klick=self.ed.automatisch,
                              tipp="Licht und Farbe mit einem Klick verbessern"))
        self.neuer_regler("helligkeit", "Helligkeit")
        self.neuer_regler("kontrast", "Kontrast")
        self.tafel.dazu("Gegenlicht korrigieren")
        self.neuer_regler("gegenlicht", "Dunkle Stellen aufhellen", 0, 100)
        self.neuer_regler("lichter", "Helle Stellen abdunkeln", 0, 100)

    def rechne(self, bild, skala):
        return effekte.licht(bild, **self.werte())


class Farbe(ReglerWerkzeug):
    name, symbol, tipp = "Farbe", "palette", "Sättigung und Weißabgleich"

    def inhalt(self):
        self.faktoren = None
        self.pipette = knopf("Weiße Stelle anklicken", "pipette",
                             tipp="Klick auf etwas, das in echt weiß oder grau ist")
        self.pipette.setCheckable(True)
        self.neuer_regler("saettigung", "Sättigung", tipp="Ganz links wird das Foto schwarz-weiß")
        self.tafel.dazu("Weißabgleich")
        self.neuer_regler("waerme", "Kühler oder wärmer")
        self.neuer_regler("toenung", "Grüner oder rosiger")
        self.tafel.dazu(knopf("Farbstich automatisch entfernen", "wand-sparkles", klick=self._auto), self.pipette)

    def _auto(self):
        if self.dok.offen():
            self.faktoren = effekte.auto_weissabgleich_faktoren(self.klein()[0])
            self.angestossen()

    def neutral(self):
        return self.faktoren is None and super().neutral()

    def zuruecksetzen(self):
        self.faktoren = None
        self.pipette.setChecked(False)
        super().zuruecksetzen()

    def rechne(self, bild, skala):
        if self.faktoren:
            bild = effekte.weissabgleich(bild, self.faktoren)
        return effekte.farbe(bild, **self.werte())

    def zeiger(self):
        return Qt.CursorShape.CrossCursor if self.pipette.isChecked() else None

    def druck(self, x, y, e):
        if not self.pipette.isChecked():
            return False
        H, B = self.dok.bild.shape[:2]
        if 0 <= x < B and 0 <= y < H:
            r = max(1, max(H, B) // 600)
            x, y = int(x), int(y)
            stelle = self.dok.bild[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1, :3]
            self.faktoren = effekte.weissabgleich_faktoren(stelle.reshape(-1, 3).mean(0))
            self.pipette.setChecked(False)
            self.angestossen()
        return True


class Schaerfe(ReglerWerkzeug):
    name, symbol, tipp = "Schärfe", "focus", "Schärfen oder weichzeichnen"

    def inhalt(self):
        self.neuer_regler("staerke", "Weicher oder schärfer")
        self.tafel.dazu(text("Nach links wird das Foto weich, nach rechts scharf. "
                             "Nur eine Stelle? Nimm den Effektpinsel."))

    def rechne(self, bild, skala):
        return effekte.schaerfe(bild, **self.werte())


def _probenraster(eintraege, spalten=2, masse=QSize(120, 84)):
    """Umschaltbare Vorschauknöpfe; gibt (Widget, {Name: Knopf}) zurück."""
    w = QWidget()
    g = QGridLayout(w)
    g.setContentsMargins(0, 0, 0, 0)
    g.setSpacing(6)
    knoepfe = {}
    for i, name in enumerate(eintraege):
        k = QToolButton()
        k.setObjectName("probe")
        k.setText(name)
        k.setCheckable(True)
        k.setIconSize(masse)
        k.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        k.setFixedWidth(masse.width() + 12)
        knoepfe[name] = k
        g.addWidget(k, i // spalten, i % spalten)
    return w, knoepfe


class AuswahlWerkzeug(ReglerWerkzeug):
    """Regler plus Raster aus Vorschaubildern, eines davon gewählt."""

    eintraege: list = []

    def raster(self):
        self.gewaehlt = None
        self._proben_von = None
        w, self.knoepfe = _probenraster(self.eintraege)
        for name, k in self.knoepfe.items():
            k.clicked.connect(lambda _=False, n=name: self.waehle(n))
        self.tafel.dazu(w)

    def waehle(self, name):
        self.gewaehlt = None if name == self.gewaehlt else name
        self._haken()
        self.angestossen()

    def _haken(self):
        for n, k in self.knoepfe.items():
            k.setChecked(n == self.gewaehlt)

    def neutral(self):
        return self.gewaehlt is None

    def zuruecksetzen(self):
        self.gewaehlt = None
        self._haken()
        super().zuruecksetzen()

    def probe(self, bild, name):
        raise NotImplementedError

    def proben_neu(self):
        if self.dok.offen() and self._proben_von is not self.dok.bild:
            self._proben_von = self.dok.bild
            klein = geometrie.einpassen(self.dok.bild, 240)
            for name, k in self.knoepfe.items():
                k.setIcon(QIcon(QPixmap.fromImage(qbild(self.probe(klein, name)))))

    def an(self):
        self.proben_neu()

    def bild_neu(self):
        super().bild_neu()
        if self.ed.werkzeug is self:
            self.proben_neu()


class Filter(AuswahlWerkzeug):
    name, symbol, tipp = "Filter", "sparkles", "Schwarz-Weiß, Sepia, Filmeffekte und mehr"
    eintraege = list(effekte.FILTER)

    def inhalt(self):
        self.neuer_regler("staerke", "Stärke", 0, 100, 100, " %")
        self.raster()

    def probe(self, bild, name):
        return effekte.filter_anwenden(bild, name, 100, bild.shape[1] / self.dok.bild.shape[1])

    def rechne(self, bild, skala):
        return effekte.filter_anwenden(bild, self.gewaehlt, self.regler["staerke"].wert(), skala)


class Rahmen(AuswahlWerkzeug):
    name, symbol, tipp = "Rahmen", "frame", "Einen Rahmen um das Foto legen"
    eintraege = geometrie.RAHMEN
    beobachter = None  # die Schnellleiste zeigt dieselbe Auswahl

    def _stand(self):
        super()._stand()
        if self.beobachter:
            self.beobachter()

    def inhalt(self):
        self.neuer_regler("breite", "Breite", 1, 20, 5, " %")
        self.farbe = Farbknopf("#FFFFFF")
        self.farbe.geaendert.connect(lambda _: (self._proben_vergessen(), self.angestossen()))
        self.tafel.dazu("Rahmenfarbe", self.farbe, "Art")
        self.raster()

    def _proben_vergessen(self):
        self._proben_von = None
        self.proben_neu()

    def probe(self, bild, name):
        feld, _, _ = geometrie.rahmen(bild, name, 7, self.farbe.rgb())
        # leicht grauer Grund, sonst sieht man weiße Rahmen auf Weiß nicht
        return geometrie.rahmen(geometrie.einpassen(feld, 220), "Einfacher Rand", 6, (208, 214, 219))[0]

    def rechne(self, bild, skala):
        return geometrie.rahmen(bild, self.gewaehlt, self.regler["breite"].wert(), self.farbe.rgb())


# ==================================================================== Zuschneiden, Drehen, Größe

class Zuschneiden(Werkzeug):
    name, symbol, tipp = "Zuschneiden", "crop", "Ränder wegschneiden"
    objekte_greifbar = False
    FORMATE = {"Frei": 0, "Wie Foto": -1, "Quadrat": 1, "4:3": 4 / 3, "3:2 (10×15)": 3 / 2, "16:9": 16 / 9}

    def bauen(self):
        self.r = None  # x0, y0, x1, y1 in Bildpunkten
        self._zug = None
        self.tafel.dazu(text("Zieh an den Ecken. Der helle Bereich bleibt übrig."), "Seitenverhältnis")
        self.format = Auswahl(self.FORMATE, 2)
        self.format.geaendert.connect(lambda _: self.zuruecksetzen())
        self.hoch = QCheckBox("Hochformat")
        self.hoch.toggled.connect(lambda _: self.zuruecksetzen())
        self.masse = text("")
        self.tafel.dazu(self.format, self.hoch, self.masse)
        self.tafel.unten(knopf("Zuschneiden", "check", True, self.anwenden),
                         knopf("Zurücksetzen", "undo-2", klick=self.zuruecksetzen))

    def verhaeltnis(self) -> float:
        v = self.FORMATE[self.format.wert()]
        H, B = self.dok.bild.shape[:2]
        if v == 0:
            return 0
        if v == -1:
            return B / H
        return 1 / v if self.hoch.isChecked() else v

    def an(self):
        if self.dok.offen():
            self.hoch.blockSignals(True)
            self.hoch.setChecked(self.dok.bild.shape[0] > self.dok.bild.shape[1])
            self.hoch.blockSignals(False)
        self.zuruecksetzen()

    bild_neu = an

    def zuruecksetzen(self):
        if not self.dok.offen():
            self.r = None
            return
        H, B = self.dok.bild.shape[:2]
        v = self.verhaeltnis()
        b, h = (B, H) if not v else (min(B, H * v), min(H, B / v))
        self.r = [(B - b) / 2, (H - h) / 2, (B + b) / 2, (H + h) / 2]
        self.hoch.setVisible(v not in (0, 1) and self.format.wert() != "Wie Foto")
        self._zeige()

    def _zeige(self):
        x0, y0, x1, y1 = self.r
        self.masse.setText(f"Neue Größe: {round(x1 - x0)} × {round(y1 - y0)} Bildpunkte")
        self.wand.update()

    def anwenden(self):
        if not self.r:
            return
        x0, y0, x1, y1 = self.r
        x, y = round(x0), round(y0)
        b, h = round(x1) - x, round(y1) - y
        if (b, h) == (self.dok.bild.shape[1], self.dok.bild.shape[0]):
            self.ed.melde("Zieh zuerst an einer Ecke, um den Ausschnitt zu wählen.")
            return
        self.dok.setze(self.name, geometrie.zuschneiden(self.dok.bild, x, y, b, h), (-x, -y))

    def _griff(self, p):
        x0, y0, x1, y1 = self.r
        a, b = self.wand.zu_schirm(x0, y0), self.wand.zu_schirm(x1, y1)
        xs = {"l": a.x(), "m": (a.x() + b.x()) / 2, "r": b.x()}
        ys = {"o": a.y(), "m": (a.y() + b.y()) / 2, "u": b.y()}
        orte = [(math.hypot(p.x() - xs[i], p.y() - ys[j]), i + j) for i in "lrm" for j in "oum" if i + j != "mm"]
        d, name = min(orte)
        if d < 18:
            return name
        if a.x() - 6 < p.x() < b.x() + 6 and a.y() - 6 < p.y() < b.y() + 6:
            for seite, w in (("lm", abs(p.x() - a.x())), ("rm", abs(p.x() - b.x())),
                             ("mo", abs(p.y() - a.y())), ("mu", abs(p.y() - b.y()))):
                if w < 7:
                    return seite
            return "mm"
        return None

    def druck(self, x, y, e):
        if e.button() != Qt.MouseButton.LeftButton or not self.r:
            return False
        griff = self._griff(e.position())
        self._zug = (griff, x, y, list(self.r)) if griff else None
        return griff is not None

    def bewegung(self, x, y, e):
        if not self._zug:
            return
        griff, sx, sy, alt = self._zug
        H, B = self.dok.bild.shape[:2]
        x0, y0, x1, y1 = alt
        if griff == "mm":
            dx = min(max(x - sx, -x0), B - x1)
            dy = min(max(y - sy, -y0), H - y1)
            self.r = [x0 + dx, y0 + dy, x1 + dx, y1 + dy]
            self._zeige()
            return
        klein = 8
        if griff[0] == "l":
            x0 = min(max(x, 0), x1 - klein)
        elif griff[0] == "r":
            x1 = max(min(x, B), x0 + klein)
        if griff[1] == "o":
            y0 = min(max(y, 0), y1 - klein)
        elif griff[1] == "u":
            y1 = max(min(y, H), y0 + klein)
        v = self.verhaeltnis()
        if v:
            # gegenüberliegende Seite steht fest, bei Seitengriffen die Mitte
            platz_b = {"l": x1, "r": B - x0, "m": 2 * min(alt[0] + (alt[2] - alt[0]) / 2, B - (alt[0] + alt[2]) / 2)}[griff[0]]
            platz_h = {"o": y1, "u": H - y0, "m": 2 * min((alt[1] + alt[3]) / 2, H - (alt[1] + alt[3]) / 2)}[griff[1]]
            b, h = x1 - x0, y1 - y0
            if griff[0] == "m":
                b = h * v
            elif griff[1] != "m":
                b = max(b, h * v)
            b = max(klein, min(b, platz_b, platz_h * v))
            h = b / v
            if griff[0] == "l":
                x0 = x1 - b
            elif griff[0] == "r":
                x1 = x0 + b
            else:
                c = (alt[0] + alt[2]) / 2
                x0, x1 = c - b / 2, c + b / 2
            if griff[1] == "o":
                y0 = y1 - h
            elif griff[1] == "u":
                y1 = y0 + h
            else:
                c = (alt[1] + alt[3]) / 2
                y0, y1 = c - h / 2, c + h / 2
        self.r = [x0, y0, x1, y1]
        self._zeige()

    def los(self, x, y, e):
        self._zug = None

    def zeiger(self):
        if self.wand.maus is None or not self.r:
            return None
        g = self._zug[0] if self._zug else self._griff(self.wand.maus)
        S = Qt.CursorShape
        return {"lo": S.SizeFDiagCursor, "ru": S.SizeFDiagCursor, "ro": S.SizeBDiagCursor, "lu": S.SizeBDiagCursor,
                "lm": S.SizeHorCursor, "rm": S.SizeHorCursor, "mo": S.SizeVerCursor, "mu": S.SizeVerCursor,
                "mm": S.SizeAllCursor}.get(g)

    def male(self, m):
        if not self.r:
            return
        x0, y0, x1, y1 = self.r
        innen = QRectF(self.wand.zu_schirm(x0, y0), self.wand.zu_schirm(x1, y1))
        b, h = self.wand.bildmasse()
        aussen = QPainterPath()
        aussen.addRect(QRectF(self.wand.zu_schirm(0, 0), self.wand.zu_schirm(b, h)))
        loch = QPainterPath()
        loch.addRect(innen)
        m.fillPath(aussen.subtracted(loch), QColor(20, 26, 30, 150))
        m.setBrush(Qt.BrushStyle.NoBrush)
        m.setPen(QPen(QColor(255, 255, 255, 110), 1))
        for i in (1, 2):
            x, y = innen.left() + innen.width() * i / 3, innen.top() + innen.height() * i / 3
            m.drawLine(QPointF(x, innen.top()), QPointF(x, innen.bottom()))
            m.drawLine(QPointF(innen.left(), y), QPointF(innen.right(), y))
        m.setPen(QPen(QColor("white"), 2))
        m.drawRect(innen)
        c = innen.center()
        for p in (innen.topLeft(), innen.topRight(), innen.bottomLeft(), innen.bottomRight(),
                  QPointF(c.x(), innen.top()), QPointF(c.x(), innen.bottom()),
                  QPointF(innen.left(), c.y()), QPointF(innen.right(), c.y())):
            m.setPen(QPen(QColor(stil.HAUPT), 2))
            m.setBrush(QColor("white"))
            m.drawEllipse(p, 7, 7)


class Drehen(ReglerWerkzeug):
    name, symbol, tipp = "Drehen", "rotate-cw", "Drehen, spiegeln und gerade ausrichten"

    def inhalt(self):
        self.tafel.dazu(
            reihe(knopf("Links", "rotate-ccw", klick=lambda: self._sofort("links"), tipp="Um 90° nach links drehen"),
                  knopf("Rechts", "rotate-cw", klick=lambda: self._sofort("rechts"), tipp="Um 90° nach rechts drehen")),
            "Spiegeln",
            knopf("Links und rechts tauschen", "flip-vertical-2", klick=lambda: self._sofort("waagerecht")),
            knopf("Oben und unten tauschen", "flip-horizontal-2", klick=lambda: self._sofort("senkrecht")),
            "Schiefes Foto gerade machen")
        self.neuer_regler("zehntel", "Neigung", -200, 200)
        self.regler["zehntel"].zahl.setVisible(False)
        self.anzeige = text("0,0°")
        self.regler["zehntel"].geaendert.connect(self._grad)
        self.tafel.dazu(self.anzeige, text("Leere Ecken werden automatisch weggeschnitten."))

    def _grad(self, w):
        self.anzeige.setText(f"{w / 10:.1f}°".replace(".", ","))

    def zuruecksetzen(self):
        super().zuruecksetzen()
        self._grad(0)

    def _sofort(self, art):
        if not self.dok.offen():
            return
        self.uebernehmen()
        bild = self.dok.ergebnis()
        neu = {"links": lambda: geometrie.drehen90(bild, False), "rechts": lambda: geometrie.drehen90(bild, True),
               "waagerecht": lambda: geometrie.spiegeln(bild, True),
               "senkrecht": lambda: geometrie.spiegeln(bild, False)}[art]()
        self.dok.setze("Spiegeln" if art in ("waagerecht", "senkrecht") else "Drehen", neu, eingebrannt=True)
        self.wand.einpassen()

    def rechne(self, bild, skala):
        return geometrie.ausrichten(bild, self.regler["zehntel"].wert() / 10)

    def uebernehmen(self):
        self._takt.stop()
        if not self.dok.offen() or self.neutral():
            return
        with Wartezeiger():
            feld = self.rechne(self.dok.ergebnis(), 1.0)
        self.wand.zeige_vorschau(None)
        self.dok.setze("Ausrichten", feld, eingebrannt=True)
        self.zuruecksetzen()

    def vorschau(self):
        if self.dok.offen() and not self.neutral() and self.dok.objekte:
            # Objekte bleiben in der Vorschau stehen; darum vorher ins Bild übernehmen
            self.dok.setze("Ausrichten vorbereiten", self.dok.ergebnis(), eingebrannt=True)
        super().vorschau()

    def male(self, m):
        if self.neutral():
            return
        b, h = self.wand.bildmasse()
        a, c = self.wand.zu_schirm(0, 0), self.wand.zu_schirm(b, h)
        m.setPen(QPen(QColor(255, 255, 255, 130), 1))
        for i in range(1, 8):
            x, y = a.x() + (c.x() - a.x()) * i / 8, a.y() + (c.y() - a.y()) * i / 8
            m.drawLine(QPointF(x, a.y()), QPointF(x, c.y()))
            m.drawLine(QPointF(a.x(), y), QPointF(c.x(), y))


class Groesse(Werkzeug):
    name, symbol, tipp = "Größe", "scaling", "Bildgröße ändern"
    VORGABEN = {"Für E-Mail (1600)": 1600, "Fürs Internet (1920)": 1920, "Klein (800)": 800, "Profilbild (400)": 400}

    def bauen(self):
        self.jetzt = text("")
        self.breite, self.hoehe = QSpinBox(), QSpinBox()
        for s in (self.breite, self.hoehe):
            s.setRange(1, 30000)
            s.setSuffix(" px")
            s.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.breite.setAccessibleName("Breite")
        self.hoehe.setAccessibleName("Höhe")
        self.fest = QCheckBox("Seitenverhältnis beibehalten")
        self.fest.setChecked(True)
        self.breite.valueChanged.connect(lambda _: self._folge(True))
        self.hoehe.valueChanged.connect(lambda _: self._folge(False))
        self.fest.toggled.connect(lambda an: self._folge(True) if an else None)
        self.tafel.dazu(self.jetzt, reihe(text("Breite"), self.breite), reihe(text("Höhe"), self.hoehe), self.fest,
                        "Fertige Größen")
        for name, kante in self.VORGABEN.items():
            self.tafel.dazu(knopf(name, klick=lambda k=kante: self._vorgabe(k)))
        self.tafel.dazu(knopf("Halb so groß", klick=lambda: self._vorgabe(0)))
        self.fertig = knopf("Größe ändern", "check", True, self.anwenden)
        self.tafel.unten(self.fertig)

    def an(self):
        if self.dok.offen():
            H, B = self.dok.bild.shape[:2]
            self.jetzt.setText(f"Jetzt: {B} × {H} Bildpunkte")
            self._setze(B, H)

    bild_neu = an

    def _setze(self, b, h):
        for s, w in ((self.breite, b), (self.hoehe, h)):
            s.blockSignals(True)
            s.setValue(max(1, round(w)))
            s.blockSignals(False)

    def _folge(self, von_breite):
        if self.fest.isChecked() and self.dok.offen():
            H, B = self.dok.bild.shape[:2]
            if von_breite:
                self._setze(self.breite.value(), self.breite.value() * H / B)
            else:
                self._setze(self.hoehe.value() * B / H, self.hoehe.value())

    def _vorgabe(self, kante):
        if self.dok.offen():
            H, B = self.dok.bild.shape[:2]
            f = kante / max(H, B) if kante else 0.5
            self._setze(B * f, H * f)

    def anwenden(self):
        if not self.dok.offen():
            return
        b, h = self.breite.value(), self.hoehe.value()
        H, B = self.dok.bild.shape[:2]
        if (b, h) == (B, H):
            return
        if b * h > 200_000_000:
            self.ed.melde("Das wäre zu groß. Wähle eine kleinere Größe.")
            return
        verzerrt = abs(b / B - h / H) > 0.01
        with Wartezeiger():
            neu = geometrie.groesse(self.dok.ergebnis() if verzerrt else self.dok.bild, b, h)
        self.dok.setze(self.name, neu, faktor=1.0 if verzerrt else b / B, eingebrannt=verzerrt)
        self.wand.einpassen()


# ==================================================================== Pinsel

class PinselWerkzeug(Werkzeug):
    """Grundlage für alles, was mit gedrückter Maus über das Bild fährt."""

    objekte_greifbar = False
    schritt = "Pinsel"

    def bauen(self):
        self.strich = None
        self.inhalt()

    def inhalt(self): ...

    def groessenregler(self, wert=6, bis=40):
        self.groesse = Regler("Pinselgröße", 1, bis, wert)
        self.groesse.geaendert.connect(lambda _: self.wand.update())
        return self.groesse

    def radius(self) -> float:
        """In Bildpunkten; bezogen auf die Bildgröße, damit der Regler immer passt."""
        if not self.dok.offen():
            return 1
        return max(0.7, max(self.dok.bild.shape[:2]) * self.groesse.wert() / 600)

    def neuer_strich(self, vorher, x, y):
        raise NotImplementedError

    def druck(self, x, y, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return False
        vorher = self.dok.beginne_strich(self.schritt)
        self.strich = self.neuer_strich(vorher, x, y)
        self.bewegung(x, y, e)
        return True

    def bewegung(self, x, y, e):
        if self.strich is not None:
            r = self.strich.nach(x, y)
            if r:
                self.wand.teil_neu(*r)
        self.wand.update()

    def los(self, x, y, e):
        self.strich = None

    def zeiger(self):
        return Qt.CursorShape.BlankCursor if self.wand.maus is not None else None

    def male(self, m):
        if self.wand.maus is None:
            return
        self.kreis(m, self.wand.maus)

    def kreis(self, m, p, farbe="white"):
        r = max(2.0, self.radius() * self.wand.zoom)
        m.setBrush(Qt.BrushStyle.NoBrush)
        m.setPen(QPen(QColor(0, 0, 0, 170), 3))
        m.drawEllipse(p, r, r)
        m.setPen(QPen(QColor(farbe), 1.4))
        m.drawEllipse(p, r, r)
        m.drawPoint(p)


class Malen(PinselWerkzeug):
    name, symbol, tipp, schritt = "Malen", "brush", "Mit dem Pinsel malen und zeichnen", "Malen"

    def inhalt(self):
        self.grund = None
        self.art = Auswahl(["Pinsel", "Stift", "Marker", "Radierer"], 2)
        self.farbe = Farbknopf("#D7263D")
        self.deck = Regler("Deckkraft", 5, 100, 100, " %")
        self.art.geaendert.connect(self._art)
        self.tafel.dazu(self.art, self.groessenregler(8), self.deck, "Farbe", self.farbe,
                        text("Der Radierer entfernt nur Gemaltes. Dein Foto bleibt heil."))

    def _art(self, art):
        self.deck.setze(45 if art == "Marker" else 100)

    def an(self):
        self.grund = self.dok.bild

    def bild_neu(self):
        # Zuschneiden, neues Foto und Ähnliches: alter Malgrund passt nicht mehr
        if self.dok.offen() and (self.grund is None or self.grund.shape != self.dok.bild.shape):
            self.grund = self.dok.bild

    def druck(self, x, y, e):
        if self.dok.objekte:
            self.grund = self.dok.ergebnis()
        return super().druck(x, y, e)

    def neuer_strich(self, vorher, x, y):
        art = self.art.wert()
        haerte = {"Pinsel": 0.45, "Stift": 1.0, "Marker": 0.95, "Radierer": 0.7}[art]
        if art == "Radierer":
            return retusche.Strich(self.dok.bild, retusche.quelle_bild(self.grund), self.radius(), haerte, vorher=vorher)
        return retusche.Strich(self.dok.bild, retusche.quelle_farbe(self.farbe.rgb()), self.radius(), haerte,
                               self.deck.wert() / 100, auch_alpha=True, vorher=vorher)


class Effektpinsel(PinselWerkzeug):
    name, symbol, tipp, schritt = "Effektpinsel", "wand", "Nur einzelne Bereiche verändern", "Effektpinsel"

    def inhalt(self):
        self.art = Auswahl([n for n in retusche.EFFEKTPINSEL if n != "Haut glätten"], 2)
        self.staerke = Regler("Stärke", 10, 100, 80, " %")
        self.weich = Regler("Weiche Kante", 0, 100, 60, " %")
        self.tafel.dazu(text("Fahr mit gedrückter Maus über die Stelle, die sich ändern soll."),
                        self.art, self.groessenregler(14, 60), self.staerke, self.weich)

    def neuer_strich(self, vorher, x, y):
        g = max(2.0, max(vorher.shape[:2]) / 160)
        return retusche.Strich(self.dok.bild, retusche.quelle_effekt(vorher, self.art.wert(), g), self.radius(),
                               1 - self.weich.wert() / 100, self.staerke.wert() / 100, vorher=vorher)


class Retusche(PinselWerkzeug):
    name, symbol, tipp = "Retusche", "bandage", "Flecken, rote Augen, Klonstempel und Verpixeln"
    ARTEN = {
        "Fleck entfernen": ("Klick auf den Pickel oder Fleck. Der Kreis sollte etwas größer sein als die Stelle.", 5),
        "Haut glätten": ("Fahr mit gedrückter Maus über die Haut.", 14),
        "Rote Augen": ("Klick mitten in das rote Auge. Der Kreis sollte die Pupille bedecken.", 8),
        "Klonstempel": ("1. Rechtsklick dorthin, wo kopiert werden soll.\n2. Mit gedrückter linker Maustaste "
                        "über die Stelle malen, die verschwinden soll.", 10),
        "Verpixeln": ("Zieh ein Rechteck über Gesicht, Nummernschild oder Text.", 10),
    }

    @property
    def schritt(self):
        return self.art.wert()

    def inhalt(self):
        self.quelle = self.versatz = self.rechteck = None
        self.art = Auswahl(self.ARTEN, 1)
        self.hilfe = text("")
        self.block = Regler("Größe der Klötzchen", 1, 20, 6)
        self.tafel.dazu(self.art, self.hilfe, self.groessenregler(5), self.block)
        self.art.geaendert.connect(self._art)
        self._art(self.art.wert())

    def _art(self, art):
        hilfe, groesse = self.ARTEN[art]
        self.hilfe.setText(hilfe)
        self.groesse.setze(groesse)
        self.groesse.setVisible(art != "Verpixeln")
        self.block.setVisible(art == "Verpixeln")
        self.rechteck = None
        self.wand.update()

    def bild_neu(self):
        if self.quelle and self.dok.offen():
            H, B = self.dok.bild.shape[:2]
            if not (0 <= self.quelle[0] < B and 0 <= self.quelle[1] < H):
                self.quelle = self.versatz = None

    def druck(self, x, y, e):
        art = self.art.wert()
        if art == "Klonstempel":
            strg = bool(e.modifiers() & (Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.ControlModifier))
            if e.button() == Qt.MouseButton.RightButton or (strg and e.button() == Qt.MouseButton.LeftButton):
                self.quelle, self.versatz = (x, y), None
                self.ed.melde("Quelle gesetzt. Jetzt mit der linken Maustaste malen.")
                self.wand.update()
                return True
            if e.button() == Qt.MouseButton.LeftButton and self.quelle is None:
                self.ed.melde("Erst mit der rechten Maustaste festlegen, von wo kopiert wird.")
                return True
            if self.versatz is None and self.quelle:
                self.versatz = (self.quelle[0] - x, self.quelle[1] - y)
            return super().druck(x, y, e)
        if e.button() != Qt.MouseButton.LeftButton:
            return False
        if art == "Verpixeln":
            self.rechteck = [x, y, x, y]
            return True
        if art in ("Fleck entfernen", "Rote Augen"):
            self.dok.beginne_strich(art)
            funktion = retusche.fleck_entfernen if art == "Fleck entfernen" else retusche.rote_augen
            geaendert = funktion(self.dok.bild, x, y, self.radius())
            if geaendert:
                self.wand.teil_neu(*geaendert)
            else:
                self.dok.letzten_verwerfen()
                self.ed.melde("Hier ist kein rotes Auge zu finden. Zoom heran und klick genau auf die Pupille."
                              if art == "Rote Augen" else "Hier gibt es nichts zu ändern.")
            return True
        return super().druck(x, y, e)

    def neuer_strich(self, vorher, x, y):
        if self.art.wert() == "Klonstempel":
            return retusche.Strich(self.dok.bild, retusche.quelle_versetzt(vorher, *self.versatz), self.radius(),
                                   0.6, vorher=vorher)
        g = max(3.0, max(vorher.shape[:2]) / 170)
        return retusche.Strich(self.dok.bild, retusche.quelle_effekt(vorher, "Haut glätten", g), self.radius(),
                               0.3, 0.85, vorher=vorher)

    def bewegung(self, x, y, e):
        if self.rechteck:
            self.rechteck[2:] = [x, y]
            self.wand.update()
        else:
            super().bewegung(x, y, e)

    def los(self, x, y, e):
        super().los(x, y, e)
        if not self.rechteck:
            return
        a, b, c, d = self.rechteck
        self.rechteck = None
        H, B = self.dok.bild.shape[:2]
        x0, x1 = (int(min(max(v, 0), B)) for v in sorted((a, c)))
        y0, y1 = (int(min(max(v, 0), H)) for v in sorted((b, d)))
        if x1 - x0 > 2 and y1 - y0 > 2:
            block = max(4, max(H, B) * self.block.wert() / 500)
            self.dok.beginne_strich("Verpixeln")
            self.dok.bild[y0:y1, x0:x1] = effekte.mosaik(self.dok.bild[y0:y1, x0:x1].copy(), block)
            self.wand.teil_neu(x0, y0, x1, y1)
        self.wand.update()

    def zeiger(self):
        return Qt.CursorShape.CrossCursor if self.art.wert() == "Verpixeln" else super().zeiger()

    def male(self, m):
        art = self.art.wert()
        if art == "Verpixeln":
            if self.rechteck:
                a, b, c, d = self.rechteck
                r = QRectF(self.wand.zu_schirm(a, b), self.wand.zu_schirm(c, d)).normalized()
                m.setBrush(QColor(255, 255, 255, 60))
                m.setPen(QPen(QColor(0, 0, 0, 170), 3))
                m.drawRect(r)
                m.setPen(QPen(QColor("white"), 1.4, Qt.PenStyle.DashLine))
                m.drawRect(r)
            return
        if art == "Klonstempel" and self.quelle:
            p = self.wand.zu_schirm(*self.quelle)
            if self.versatz and self.wand.maus is not None:
                x, y = self.wand.zu_bild(self.wand.maus)
                p = self.wand.zu_schirm(x + self.versatz[0], y + self.versatz[1])
            self.kreis(m, p, "#FFD23F")
        super().male(m)


# ==================================================================== Text, Sticker, Formen

class ObjektWerkzeug(Werkzeug):
    klasse: type = objekte.Objekt

    def bauen(self):
        self._still = False
        self.inhalt()
        self.gruppe = QWidget()
        self.zeilen = QVBoxLayout(self.gruppe)
        self.zeilen.setContentsMargins(0, 0, 0, 0)
        self.zeilen.setSpacing(8)
        self.eigenschaft_felder()
        self.zeilen.addWidget(reihe(knopf("Doppeln", "copy", klick=self.verdoppeln),
                                    knopf("Löschen", "trash-2", klick=self.loeschen)))
        self.zeilen.addWidget(knopf("Ganz nach vorn", "arrow-up", klick=self.nach_vorn))
        self.gruppe.hide()
        self.tafel.dazu(self.gruppe)

    def inhalt(self): ...
    def eigenschaft_felder(self): ...
    def lade(self, o): ...

    def objekt(self):
        o = self.wand.gewaehlt
        return o if o is not None and self.ed.werkzeug_fuer(o) is self else None

    def objekt_gewaehlt(self, _):
        o = self.objekt()
        self.gruppe.setVisible(o is not None)
        if o is not None:
            self._still = True
            self.lade(o)
            self._still = False

    def aendere(self, name, **werte):
        o = self.objekt()
        if o is None or self._still:
            return
        self.dok.merke("Anpassen", (id(o), name))
        for k, w in werte.items():
            if k == "dicke":
                o.setze_dicke(w)
            else:
                setattr(o, k, w)
        if isinstance(o, objekte.Textobjekt):
            o.messen()
        self.wand.update()

    def einfuegen(self, o, name):
        self.dok.merke(name)
        self.dok.objekte.append(o)
        self.wand.waehle(o)
        self.wand.setFocus()

    def mitte(self):
        """Mitte des sichtbaren Bildteils und Länge der kurzen Bildseite."""
        H, B = self.dok.bild.shape[:2]
        n = len(self.dok.objekte) % 5
        v = min(H, B) * 0.03 * n  # neue Elemente nicht genau übereinander legen
        return min(max(self.wand.mitte.x(), 0), B) + v, min(max(self.wand.mitte.y(), 0), H) + v, min(H, B)

    def verdoppeln(self):
        o = self.objekt()
        if o:
            neu = o.kopie()
            v = min(self.dok.bild.shape[:2]) * 0.05
            neu.verschiebe(v, v)
            self.einfuegen(neu, "Doppeln")

    def loeschen(self):
        o = self.objekt()
        if o:
            self.dok.merke("Element löschen")
            self.dok.objekte.remove(o)
            self.wand.waehle(None)

    def nach_vorn(self):
        o = self.objekt()
        if o:
            self.dok.merke("Nach vorn")
            self.dok.objekte.remove(o)
            self.dok.objekte.append(o)
            self.wand.update()

    def aus(self):
        self.wand.waehle(None)


class Text(ObjektWerkzeug):
    name, symbol, tipp = "Text", "type", "Text auf das Foto schreiben"

    def inhalt(self):
        self.tafel.dazu(knopf("Text einfügen", "plus", True, self.neu),
                        text("Zieh den Text mit der Maus an seinen Platz. An den Ecken änderst du die Größe, "
                             "am blauen Punkt die Drehung."))

    def neu(self):
        if not self.dok.offen():
            return
        x, y, kurz = self.mitte()
        o = objekte.Textobjekt(x, y, kurz * 0.11)
        self.einfuegen(o, "Text")
        self.feld.setFocus()
        self.feld.selectAll()

    def eigenschaft_felder(self):
        self.feld = QPlainTextEdit()
        self.feld.setFixedHeight(76)
        self.feld.setPlaceholderText("Hier tippen")
        self.feld.setAccessibleName("Text")
        self.feld.textChanged.connect(lambda: self.aendere("text", text=self.feld.toPlainText()))
        self.schrift = QComboBox()
        self.schrift.setAccessibleName("Schriftart")
        for name in stil.SCHRIFTEN:
            self.schrift.addItem(name)
            f = self.tafel.font()
            f.setFamily(name)
            f.setPixelSize(17)
            self.schrift.setItemData(self.schrift.count() - 1, f, Qt.ItemDataRole.FontRole)
        self.schrift.currentTextChanged.connect(lambda n: self.aendere("schrift", schrift=n))
        self.fett = knopf("Fett", tipp="Fette Schrift")
        self.kursiv = knopf("Kursiv", tipp="Schräge Schrift")
        self.schatten = knopf("Schatten")
        for k, n in ((self.fett, "fett"), (self.kursiv, "kursiv"), (self.schatten, "schatten")):
            k.setCheckable(True)
            k.setStyleSheet("QPushButton{padding:7px 4px}QPushButton:focus{padding:6px 3px}")
            k.toggled.connect(lambda an, n=n: self.aendere(n, **{n: an}))
        self.buendig = Auswahl(["links", "mitte", "rechts"], 3)
        self.buendig.geaendert.connect(lambda n: self.aendere("buendig", buendig=n))
        self.farbe = Farbknopf()
        self.farbe.geaendert.connect(lambda f: self.aendere("farbe", farbe=f))
        self.rand = Regler("Umrandung", 0, 30, 12)
        self.rand.geaendert.connect(lambda w: self.aendere("rand", rand=w))
        self.randfarbe = Farbknopf()
        self.randfarbe.geaendert.connect(lambda f: self.aendere("randfarbe", randfarbe=f))
        for w in (self.feld, self.schrift, reihe(self.fett, self.kursiv, self.schatten), self.buendig,
                  text("Schriftfarbe", "gruppe"), self.farbe, self.rand, text("Randfarbe", "gruppe"), self.randfarbe):
            self.zeilen.addWidget(w)

    def lade(self, o):
        if self.feld.toPlainText() != o.text:
            self.feld.setPlainText(o.text)
        self.schrift.setCurrentText(o.schrift)
        self.fett.setChecked(o.fett)
        self.kursiv.setChecked(o.kursiv)
        self.schatten.setChecked(o.schatten)
        self.buendig.setze(o.buendig)
        self.farbe.setze(o.farbe, still=True)
        self.rand.setze(o.rand)
        self.randfarbe.setze(o.randfarbe, still=True)


class StickerWerkzeug(ObjektWerkzeug):
    name, symbol, tipp = "Sticker", "sticker", "Sticker und Sprechblasen"

    def inhalt(self):
        self.tafel.dazu("Sprechblasen")
        blasen, knoepfe = _probenraster(objekte.BLASEN, 4, QSize(50, 40))
        for name, k in knoepfe.items():
            o = objekte.Sprechblase(50, 32, 84, 50, name)
            o.text = ""
            k.setIcon(_objekt_icon(o, 100, 80))
            k.setCheckable(False)
            k.clicked.connect(lambda _=False, n=name: self.neue_blase(n))
        self.tafel.dazu(blasen)
        self.blasenfeld = QWidget()
        z = QVBoxLayout(self.blasenfeld)
        z.setContentsMargins(0, 0, 0, 0)
        self.feld = QPlainTextEdit()
        self.feld.setFixedHeight(70)
        self.feld.setAccessibleName("Text der Sprechblase")
        self.feld.textChanged.connect(lambda: self.aendere("text", text=self.feld.toPlainText()))
        self.farbe, self.flaeche = Farbknopf(), Farbknopf()
        self.farbe.geaendert.connect(lambda f: self.aendere("farbe", farbe=f))
        self.flaeche.geaendert.connect(lambda f: self.aendere("flaeche", flaeche=f))
        for w in (text("Text der Sprechblase", "gruppe"), self.feld,
                  text("Am gelben Punkt ziehst du die Spitze zum Mund."),
                  text("Schriftfarbe", "gruppe"), self.farbe, text("Blasenfarbe", "gruppe"), self.flaeche):
            z.addWidget(w)
        self.blasenfeld.hide()

    def eigenschaft_felder(self):
        self.zeilen.addWidget(self.blasenfeld)

    def bauen(self):
        super().bauen()
        self.tafel.dazu("Sticker")
        w, knoepfe = _probenraster(objekte.STICKER, 4, QSize(50, 44))
        for name, k in knoepfe.items():
            pix = QPixmap(100, 88)
            pix.fill(Qt.GlobalColor.transparent)
            m = QPainter(pix)
            s = objekte.Sticker(50, 44, 84, name)
            if s.h > 80:
                s.setze_masse(s.b * 80 / s.h, 80)
            s.male(m)
            m.end()
            k.setIcon(QIcon(pix))
            k.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            k.setCheckable(False)
            k.setToolTip(objekte.STICKER[name])
            k.setAccessibleName(objekte.STICKER[name])
            k.clicked.connect(lambda _=False, n=name: self.neu(n))
        self.tafel.dazu(w)

    def neu(self, name):
        if self.dok.offen():
            x, y, kurz = self.mitte()
            self.einfuegen(objekte.Sticker(x, y, kurz * 0.28, name), "Sticker")

    def neue_blase(self, art):
        if self.dok.offen():
            x, y, kurz = self.mitte()
            self.einfuegen(objekte.Sprechblase(x, y, kurz * 0.45, kurz * 0.27, art), "Sprechblase")
            self.feld.setFocus()
            self.feld.selectAll()

    def lade(self, o):
        blase = isinstance(o, objekte.Sprechblase)
        self.blasenfeld.setVisible(blase)
        if blase:
            if self.feld.toPlainText() != o.text:
                self.feld.setPlainText(o.text)
            self.farbe.setze(o.farbe, still=True)
            self.flaeche.setze(o.flaeche, still=True)


def _objekt_icon(o, b, h) -> QIcon:
    pix = QPixmap(b, h)
    pix.fill(Qt.GlobalColor.transparent)
    m = QPainter(pix)
    m.setRenderHint(QPainter.RenderHint.Antialiasing)
    o.male(m)
    m.end()
    return QIcon(pix)


class Formen(ObjektWerkzeug):
    name, symbol, tipp = "Formen", "shapes", "Pfeile, Linien, Kreise und mehr"

    def inhalt(self):
        w, knoepfe = _probenraster(objekte.FORMEN, 4, QSize(50, 40))
        for name, k in knoepfe.items():
            k.setIcon(_objekt_icon(objekte.Form(50, 40, 76, 60, name, 7), 100, 80))
            k.setCheckable(False)
            k.setStyleSheet("font-size:11px")
            k.clicked.connect(lambda _=False, n=name: self.neu(n))
        self.tafel.dazu(text("Klick auf eine Form, um sie einzufügen."), w)

    def eigenschaft_felder(self):
        self.farbe, self.flaeche = Farbknopf(), Farbknopf()
        self.dicke = Regler("Liniendicke", 1, 60, 8)
        self.voll = QCheckBox("Ausfüllen")
        self.farbe.geaendert.connect(lambda f: self.aendere("farbe", farbe=f))
        self.flaeche.geaendert.connect(lambda f: self.aendere("flaeche", flaeche=f))
        self.dicke.geaendert.connect(lambda w: self.aendere("dicke", dicke=w * self._einheit()))
        self.voll.toggled.connect(lambda an: (self.flaeche.setVisible(an), self.aendere("gefuellt", gefuellt=an)))
        for w in (text("Linienfarbe", "gruppe"), self.farbe, self.dicke, self.voll, self.flaeche):
            self.zeilen.addWidget(w)

    def _einheit(self):
        return min(self.dok.bild.shape[:2]) / 500 if self.dok.offen() else 1

    def neu(self, art):
        if self.dok.offen():
            x, y, kurz = self.mitte()
            g = kurz * 0.35
            self.einfuegen(objekte.Form(x, y, g, g if art not in ("Rechteck", "Abgerundet") else g * 0.7, art,
                                        8 * self._einheit()), "Form")

    def lade(self, o):
        self.farbe.setze(o.farbe, still=True)
        self.flaeche.setze(o.flaeche, still=True)
        self.dicke.setze(round(o.dicke / self._einheit()))
        self.voll.setVisible(not o.nur_laenge)
        self.voll.setChecked(o.gefuellt)
        self.flaeche.setVisible(o.gefuellt and not o.nur_laenge)


ALLE = [Zuschneiden, Drehen, Groesse, Licht, Farbe, Schaerfe, Filter, Retusche, Malen, Effektpinsel,
        Text, StickerWerkzeug, Formen, Rahmen]
