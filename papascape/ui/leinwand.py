"""Zeichenfläche: zeigt das Foto, zoomt und reicht die Maus an Werkzeuge weiter."""

from __future__ import annotations

import math

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from . import stil

GRIFF = 7  # halbe Griffgröße in Bildschirmpunkten


class Leinwand(QWidget):
    zoom_neu = Signal(float)
    objekt_gewaehlt = Signal(object)
    objekt_doppelt = Signal(object)
    dateien_fallen = Signal(list)

    def __init__(self, dokument):
        super().__init__()
        self.dok = dokument
        self.werkzeug = None
        self.gewaehlt = None            # ausgewähltes Objekt
        self.zeige_original = False
        self._vorschau = None           # (Feld, Verhältnis, dx, dy)
        self._mip = self._mip_quelle = None
        self._mip_teiler = 1
        self.zoom = 1.0
        self.mitte = QPointF(0, 0)      # Bildpunkt in der Fenstermitte
        self.eingepasst = True
        self._schieben = None
        self._leertaste = False
        self._griff = None
        self.maus = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAcceptDrops(True)
        self.setMinimumSize(320, 240)
        self.setAccessibleName("Bildfläche")
        dokument.bild_neu.connect(self._bild_neu)
        dokument.objekte_neu.connect(self._objekte_neu)
        karo = QPixmap(20, 20)
        karo.fill(QColor("#FFFFFF"))
        m = QPainter(karo)
        m.fillRect(0, 0, 10, 10, QColor("#D5DADE"))
        m.fillRect(10, 10, 10, 10, QColor("#D5DADE"))
        m.end()
        self._karo = QBrush(karo)

    # ------------------------------------------------ Inhalt

    def _bild_neu(self):
        self._mip_quelle = None
        if self.eingepasst:
            self.einpassen()
        self.update()

    def _objekte_neu(self):
        if self.gewaehlt is not None and self.gewaehlt not in self.dok.objekte:
            self.waehle(None)
        self.update()

    def waehle(self, objekt):
        if objekt is not self.gewaehlt:
            self.gewaehlt = objekt
            self.objekt_gewaehlt.emit(objekt)
        self.update()

    def zeige_vorschau(self, feld, verhaeltnis=1.0, dx=0, dy=0):
        self._vorschau = None if feld is None else (feld, verhaeltnis, dx, dy)
        self._mip_quelle = None
        if self.eingepasst:
            self.einpassen()
        self.update()

    def _aktuell(self):
        if self.zeige_original and self.dok.original is not None:
            return self.dok.original, 1.0, 0, 0
        return self._vorschau or (self.dok.bild, 1.0, 0, 0)

    def bildmasse(self) -> tuple[float, float]:
        feld, v, _, _ = self._aktuell()
        return (1, 1) if feld is None else (feld.shape[1] / v, feld.shape[0] / v)

    def teil_neu(self, x0, y0, x1, y1):
        """Nur diesen Bildteil neu aufbereiten (während eines Pinselstrichs)."""
        k = self._mip_teiler
        if self._mip_quelle is self.dok.bild and k > 1:
            H, B = self._mip.shape[:2]
            a, b, c, d = x0 // k, y0 // k, min(B, math.ceil(x1 / k)), min(H, math.ceil(y1 / k))
            if a < c and b < d:
                stueck = self.dok.bild[b * k:d * k, a * k:c * k]
                self._mip[b:d, a:c] = cv2.resize(stueck, (c - a, d - b), interpolation=cv2.INTER_AREA)
        ecke1, ecke2 = self.zu_schirm(x0, y0), self.zu_schirm(x1, y1)
        self.update(QRectF(ecke1, ecke2).toAlignedRect().adjusted(-4, -4, 4, 4))

    def _anzeige(self, feld, verhaeltnis):
        """Verkleinerte Fassung passend zum Zoom: schnell und ohne Flimmern."""
        dichte = verhaeltnis / max(self.zoom * self.devicePixelRatioF(), 1e-6)
        k = max(1, min(int(dichte + 0.01), min(feld.shape[:2])))
        if self._mip_quelle is not feld or self._mip_teiler != k:
            if k == 1:
                self._mip = feld if feld.flags.c_contiguous else np.ascontiguousarray(feld)
            else:
                H, B = feld.shape[0] // k, feld.shape[1] // k
                self._mip = cv2.resize(feld[:H * k, :B * k], (B, H), interpolation=cv2.INTER_AREA)
            self._mip_quelle, self._mip_teiler = feld, k
        h, b = self._mip.shape[:2]
        return QImage(self._mip.data, b, h, b * 4, QImage.Format.Format_RGBA8888)

    # ------------------------------------------------ Koordinaten und Zoom

    def ursprung(self) -> QPointF:
        return QPointF(self.width() / 2 - self.mitte.x() * self.zoom, self.height() / 2 - self.mitte.y() * self.zoom)

    def zu_schirm(self, x, y) -> QPointF:
        u = self.ursprung()
        return QPointF(u.x() + x * self.zoom, u.y() + y * self.zoom)

    def zu_bild(self, p) -> tuple[float, float]:
        u = self.ursprung()
        return (p.x() - u.x()) / self.zoom, (p.y() - u.y()) / self.zoom

    def einpassen(self):
        b, h = self.bildmasse()
        self.zoom = max(0.01, min((self.width() - 48) / b, (self.height() - 48) / h, 4.0))
        self.mitte = QPointF(b / 2, h / 2)
        self.eingepasst = True
        self.zoom_neu.emit(self.zoom)
        self.update()

    def setze_zoom(self, zoom, punkt=None):
        punkt = punkt or QPointF(self.width() / 2, self.height() / 2)
        x, y = self.zu_bild(punkt)
        self.zoom = min(max(zoom, 0.02), 32.0)
        self.mitte = QPointF(x - (punkt.x() - self.width() / 2) / self.zoom,
                             y - (punkt.y() - self.height() / 2) / self.zoom)
        self.eingepasst = False
        self._begrenzen()
        self.zoom_neu.emit(self.zoom)
        self.update()

    def _begrenzen(self):
        b, h = self.bildmasse()
        self.mitte = QPointF(min(max(self.mitte.x(), 0), b), min(max(self.mitte.y(), 0), h))

    def resizeEvent(self, _):
        if self.eingepasst:
            self.einpassen()

    # ------------------------------------------------ Malen

    def paintEvent(self, _):
        m = QPainter(self)
        m.fillRect(self.rect(), QColor(stil.ARBEIT))
        feld, v, dx, dy = self._aktuell()
        if feld is None:
            return
        b, h = self.bildmasse()
        u = self.ursprung()
        flaeche = QRectF(u.x(), u.y(), b * self.zoom, h * self.zoom)
        m.setBrushOrigin(u)
        m.fillRect(flaeche, self._karo)
        m.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.zoom < 3)
        m.drawImage(flaeche, self._anzeige(feld, v))
        m.setPen(QPen(QColor(0, 0, 0, 50), 1))
        m.setBrush(Qt.BrushStyle.NoBrush)
        m.drawRect(flaeche)
        if self.zeige_original:
            return
        m.setRenderHint(QPainter.RenderHint.Antialiasing)
        m.save()
        m.translate(u)
        m.scale(self.zoom, self.zoom)
        m.translate(dx, dy)
        for o in self.dok.objekte:
            o.male(m)
        m.restore()
        if self.gewaehlt is not None:
            self._male_griffe(m)
        if self.werkzeug is not None:
            self.werkzeug.male(m)

    # ------------------------------------------------ Objektgriffe

    def _griffe(self) -> dict[str, QPointF]:
        """Griffe des gewählten Objekts in Bildschirmpunkten."""
        o = self.gewaehlt
        t = o.abbildung()
        r = o.rechteck()
        if o.nur_laenge:
            orte = {"links": QPointF(r.left(), 0), "rechts": QPointF(r.right(), 0)}
        else:
            orte = {"lo": r.topLeft(), "ro": r.topRight(), "ru": r.bottomRight(), "lu": r.bottomLeft(),
                    "drehen": QPointF(0, r.top() - 32 / self.zoom)}
        if hasattr(o, "spitzenpunkt"):
            orte["spitze"] = o.spitzenpunkt()
        return {n: self.zu_schirm(t.map(p).x(), t.map(p).y()) for n, p in orte.items()}

    def _male_griffe(self, m):
        g = self._griffe()
        blau = QColor(stil.BLAU)
        for farbe, breite in ((QColor(255, 255, 255, 220), 3.5), (blau, 1.5)):
            m.setPen(QPen(farbe, breite))
            m.setBrush(Qt.BrushStyle.NoBrush)
            if "lo" in g:
                m.drawPolygon([g["lo"], g["ro"], g["ru"], g["lu"]])
                m.drawLine((g["lo"] + g["ro"]) / 2, g["drehen"])
        for name, p in g.items():
            m.setPen(QPen(blau, 2))
            m.setBrush(QColor("#FFD23F") if name == "spitze" else blau if name == "drehen" else QColor("white"))
            m.drawEllipse(p, GRIFF, GRIFF)

    def _griff_bei(self, p):
        if self.gewaehlt is None:
            return None
        nah = [(math.hypot(q.x() - p.x(), q.y() - p.y()), n) for n, q in self._griffe().items()]
        d, name = min(nah)
        return name if d <= GRIFF + 6 else None

    def objekt_bei(self, x, y):
        for o in reversed(self.dok.objekte):
            if o.trifft(x, y, 4 / self.zoom):
                return o
        return None

    def _objekt_druck(self, p) -> bool:
        x, y = self.zu_bild(p)
        griff = self._griff_bei(p)
        if griff is None:
            o = self.objekt_bei(x, y)
            self.waehle(o)
            if o is None:
                return False
            griff = "bewegen"
        o = self.gewaehlt
        self._griff = {"art": griff, "start": (x, y), "alt": o.kopie(), "gemerkt": False}
        return True

    def _objekt_zug(self, p, umschalt):
        g, o = self._griff, self.gewaehlt
        x, y = self.zu_bild(p)
        if not g["gemerkt"]:
            if math.hypot(x - g["start"][0], y - g["start"][1]) * self.zoom < 3:
                return
            self.dok.merke("Verschieben" if g["art"] == "bewegen" else "Anpassen")
            g["gemerkt"] = True
        alt, art = g["alt"], g["art"]
        if art == "bewegen":
            o.cx, o.cy = alt.cx + x - g["start"][0], alt.cy + y - g["start"][1]
            b, h = self.bildmasse()
            for name, soll in (("cx", b / 2), ("cy", h / 2)):  # rastet in der Bildmitte ein
                if abs(getattr(o, name) - soll) * self.zoom < 6:
                    setattr(o, name, soll)
        elif art == "drehen":
            w = math.degrees(math.atan2(y - o.cy, x - o.cx)) + 90
            schritt = 15 if umschalt else 0
            w = round(w / schritt) * schritt if schritt else w
            naechster = round(w / 90) * 90
            o.winkel = (naechster if abs(w - naechster) < 3 else w) % 360
        elif art == "spitze":
            o.setze_spitze(o.nach_innen(x, y))
        elif art in ("links", "rechts"):
            t = alt.abbildung()
            fest = t.map(QPointF(alt.b / 2 if art == "links" else -alt.b / 2, 0))
            dx, dy = x - fest.x(), y - fest.y()
            if art == "links":
                dx, dy = -dx, -dy
            w = math.degrees(math.atan2(dy, dx))
            schritt = 15 if umschalt else 0
            if schritt:
                w = round(w / schritt) * schritt
            elif abs(w - round(w / 90) * 90) < 2:
                w = round(w / 90) * 90
            o.winkel = w
            o.setze_masse(math.hypot(dx, dy), o.h)
            halb = o.b / 2 * (-1 if art == "links" else 1)
            o.cx = fest.x() + math.cos(math.radians(w)) * halb
            o.cy = fest.y() + math.sin(math.radians(w)) * halb
        else:  # Ecke: die gegenüberliegende bleibt stehen
            sx, sy = (1 if art[0] == "r" else -1), (1 if art[1] == "u" else -1)
            t = alt.abbildung()
            fest = t.map(QPointF(-sx * alt.b / 2, -sy * alt.h / 2))
            w = math.radians(-alt.winkel)
            dx, dy = x - fest.x(), y - fest.y()
            lx = (dx * math.cos(w) - dy * math.sin(w)) * sx
            ly = (dx * math.sin(w) + dy * math.cos(w)) * sy
            if o.gleichmaessig or umschalt:
                f = max(lx / alt.b, ly / alt.h, 0.02)
                lx, ly = alt.b * f, alt.h * f
            frisch = alt.kopie()
            frisch.setze_masse(max(lx, o.mindest), max(ly, o.mindest))
            o.__dict__.update(frisch.__dict__)
            w = math.radians(alt.winkel)
            hx, hy = sx * o.b / 2, sy * o.h / 2
            o.cx = fest.x() + hx * math.cos(w) - hy * math.sin(w)
            o.cy = fest.y() + hx * math.sin(w) + hy * math.cos(w)
        self.update()

    # ------------------------------------------------ Maus und Tasten

    def mousePressEvent(self, e):
        if not self.dok.offen() or self.zeige_original:
            return
        self.setFocus()
        if e.button() == Qt.MouseButton.MiddleButton or (self._leertaste and e.button() == Qt.MouseButton.LeftButton):
            self._schieben = (e.position(), QPointF(self.mitte))
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        x, y = self.zu_bild(e.position())
        if self.werkzeug is not None and self.werkzeug.druck(x, y, e):
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if (self.werkzeug is None or self.werkzeug.objekte_greifbar) and self._objekt_druck(e.position()):
            return
        b, h = self.bildmasse()
        if self.zoom * b > self.width() or self.zoom * h > self.height():
            self._schieben = (e.position(), QPointF(self.mitte))
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        self.maus = e.position()
        if self._schieben:
            start, mitte = self._schieben
            weg = e.position() - start
            self.mitte = mitte - weg / self.zoom
            self.eingepasst = False
            self._begrenzen()
            self.update()
            return
        if self._griff:
            self._objekt_zug(e.position(), bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            return
        if not self.dok.offen():
            return
        x, y = self.zu_bild(e.position())
        if self.werkzeug is not None:
            self.werkzeug.bewegung(x, y, e)
        self.zeiger_neu()

    def mouseReleaseEvent(self, e):
        if self._schieben:
            self._schieben = None
        elif self._griff:
            self._griff = None
            if self.gewaehlt is not None:
                self.objekt_gewaehlt.emit(self.gewaehlt)
        elif self.werkzeug is not None and self.dok.offen():
            self.werkzeug.los(*self.zu_bild(e.position()), e)
        self.zeiger_neu()

    def mouseDoubleClickEvent(self, e):
        if self.gewaehlt is not None and (self.werkzeug is None or self.werkzeug.objekte_greifbar):
            self.objekt_doppelt.emit(self.gewaehlt)
        else:
            self.mousePressEvent(e)

    def leaveEvent(self, _):
        self.maus = None
        self.update()

    def zeiger_neu(self):
        form = Qt.CursorShape.ArrowCursor
        if self._leertaste:
            form = Qt.CursorShape.OpenHandCursor
        elif self.werkzeug is not None and self.werkzeug.zeiger() is not None:
            form = self.werkzeug.zeiger()
        elif self.maus is not None and self.dok.offen():
            griff = self._griff_bei(self.maus)
            if griff in ("lo", "ru", "ro", "lu"):
                schraeg = (griff in ("lo", "ru")) ^ (45 < self.gewaehlt.winkel % 180 < 135)
                form = Qt.CursorShape.SizeFDiagCursor if schraeg else Qt.CursorShape.SizeBDiagCursor
            elif griff:
                form = Qt.CursorShape.PointingHandCursor
            elif self.objekt_bei(*self.zu_bild(self.maus)):
                form = Qt.CursorShape.SizeAllCursor
        self.setCursor(form)

    def wheelEvent(self, e):
        if self.dok.offen():
            schritt = e.angleDelta().y() or e.pixelDelta().y()
            if schritt:
                self.setze_zoom(self.zoom * 1.0015 ** schritt, e.position())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Space and not e.isAutoRepeat():
            self._leertaste = True
            self.zeiger_neu()
        elif self.gewaehlt is not None and e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.dok.merke("Element löschen")
            self.dok.objekte.remove(self.gewaehlt)
            self.waehle(None)
        elif self.gewaehlt is not None and e.key() in (
                Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            weg = (10 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1) / min(1.0, self.zoom)
            dx, dy = {Qt.Key.Key_Left: (-weg, 0), Qt.Key.Key_Right: (weg, 0),
                      Qt.Key.Key_Up: (0, -weg), Qt.Key.Key_Down: (0, weg)}[e.key()]
            self.dok.merke("Verschieben", ("tasten", id(self.gewaehlt)))
            self.gewaehlt.verschiebe(dx, dy)
            self.update()
        elif e.key() == Qt.Key.Key_Escape and self.gewaehlt is not None:
            self.waehle(None)
        else:
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key.Key_Space and not e.isAutoRepeat():
            self._leertaste = False
            self.zeiger_neu()
        else:
            super().keyReleaseEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.dateien_fallen.emit([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
