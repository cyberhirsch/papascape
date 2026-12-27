"""Bildschirmfotos und Farbpipette."""

from __future__ import annotations

import colorsys
import os
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QWidget

from ..kern import dateien, portal
from . import stil
from .bausteine import (
    Aufgabe, Auswahl, bilderordner, feld_aus_qbild, knopf, melde_fehler, qbild, text, waehle_ziel,
)
from .seite import Bildflaeche, Seite


def unter_wayland() -> bool:
    return bool(os.environ.get("WAYLAND_DISPLAY")) or os.environ.get("XDG_SESSION_TYPE") == "wayland"


def _aufnehmen_x11() -> np.ndarray:
    """Alle Bildschirme in einem Bild, in echten Bildpunkten."""
    schirme = QGuiApplication.screens()
    if len(schirme) == 1:
        return feld_aus_qbild(schirme[0].grabWindow(0).toImage())
    gesamt = QGuiApplication.primaryScreen().virtualGeometry()
    dichte = max(s.devicePixelRatio() for s in schirme)
    bild = QImage(round(gesamt.width() * dichte), round(gesamt.height() * dichte), QImage.Format.Format_RGBA8888)
    bild.fill(QColor("black"))
    m = QPainter(bild)
    for s in schirme:
        g = s.geometry()
        m.drawImage(QRectF((g.x() - gesamt.x()) * dichte, (g.y() - gesamt.y()) * dichte,
                           g.width() * dichte, g.height() * dichte), s.grabWindow(0).toImage())
    m.end()
    return feld_aus_qbild(bild)


def ausschnitt_fuer(feld: np.ndarray, schirm) -> tuple[int, int, int, int]:
    """Lage eines Bildschirms im Gesamtbild."""
    gesamt, g = QGuiApplication.primaryScreen().virtualGeometry(), schirm.geometry()
    fx, fy = feld.shape[1] / gesamt.width(), feld.shape[0] / gesamt.height()
    return (round((g.x() - gesamt.x()) * fx), round((g.y() - gesamt.y()) * fy),
            round(g.width() * fx), round(g.height() * fy))


class Wahlfenster(QWidget):
    """Eingefrorener Bildschirm zum Aufziehen eines Bereichs oder Antippen einer Farbe."""

    fertig = Signal(object)   # Feld, Farbe oder None

    def __init__(self, feld, schirm, farbe=False):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.feld, self.farbe = feld, farbe
        self.bild = qbild(feld)
        self.start = self.ende = None
        self.maus = None
        self.setScreen(schirm)
        self.setGeometry(schirm.geometry())

    def _punkt(self, p) -> tuple[int, int]:
        H, B = self.feld.shape[:2]
        return (min(max(int(p.x() * B / self.width()), 0), B - 1), min(max(int(p.y() * H / self.height()), 0), H - 1))

    def _rechteck(self) -> QRect:
        return QRect(self.start, self.ende).normalized()

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            self.fertig.emit(None)
        elif self.farbe:
            x, y = self._punkt(e.position())
            self.fertig.emit(tuple(int(v) for v in self.feld[y, x, :3]))
        else:
            self.start = self.ende = e.position().toPoint()

    def mouseMoveEvent(self, e):
        self.maus = e.position()
        if self.start is not None:
            self.ende = e.position().toPoint()
        self.update()

    def leaveEvent(self, _):
        self.maus = None
        self.update()

    def mouseReleaseEvent(self, e):
        if self.farbe or self.start is None:
            return
        r = self._rechteck()
        self.start = None
        if r.width() < 5 or r.height() < 5:
            self.update()
            return
        x0, y0 = self._punkt(QPointF(r.left(), r.top()))
        x1, y1 = self._punkt(QPointF(r.right() + 1, r.bottom() + 1))
        self.fertig.emit(self.feld[y0:y1 + 1, x0:x1 + 1].copy())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.fertig.emit(None)

    def paintEvent(self, _):
        m = QPainter(self)
        m.drawImage(QRectF(self.rect()), self.bild)
        if not self.farbe:
            dunkel = QColor(10, 14, 17, 110)
            if self.start is None:
                m.fillRect(self.rect(), dunkel)
            else:
                r = self._rechteck()
                for t in (QRect(0, 0, self.width(), r.top()), QRect(0, r.bottom() + 1, self.width(), self.height()),
                          QRect(0, r.top(), r.left(), r.height()), QRect(r.right() + 1, r.top(), self.width(), r.height())):
                    m.fillRect(t, dunkel)
                m.setPen(QPen(QColor("white"), 2))
                m.drawRect(r)
                b, h = r.width() * self.feld.shape[1] // self.width(), r.height() * self.feld.shape[0] // self.height()
                self._schild(m, f"{b} × {h}", QPointF(r.left(), r.top() - 36 if r.top() > 40 else r.top() + 8))
        if self.start is None:
            self._schild(m, "Klick auf eine Farbe. Esc bricht ab." if self.farbe else
                         "Zieh mit der Maus ein Rechteck auf. Esc bricht ab.", None)
        if self.farbe and self.maus is not None:
            self._lupe(m)

    def _schild(self, m, inhalt, ort):
        breite = m.fontMetrics().horizontalAdvance(inhalt) + 28
        ort = ort or QPointF((self.width() - breite) / 2, 28)
        r = QRectF(ort.x(), ort.y(), breite, 32)
        m.setRenderHint(QPainter.RenderHint.Antialiasing)
        m.setPen(Qt.PenStyle.NoPen)
        m.setBrush(QColor(32, 41, 47, 235))
        m.drawRoundedRect(r, 8, 8)
        m.setPen(QColor("white"))
        m.drawText(r, Qt.AlignmentFlag.AlignCenter, inhalt)

    def _lupe(self, m):
        n, g = 11, 12
        x, y = self._punkt(self.maus)
        seite = n * g
        ox = self.maus.x() + 24 if self.maus.x() + seite + 40 < self.width() else self.maus.x() - seite - 24
        oy = self.maus.y() + 24 if self.maus.y() + seite + 80 < self.height() else self.maus.y() - seite - 64
        ziel = QRectF(ox, oy, seite, seite)
        m.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        m.fillRect(ziel, QColor("black"))
        m.drawImage(ziel, self.bild, QRectF(x - n // 2, y - n // 2, n, n))
        m.setBrush(Qt.BrushStyle.NoBrush)
        m.setPen(QPen(QColor(stil.TEXT), 3))
        m.drawRect(ziel)
        mitte = QRectF(ox + n // 2 * g, oy + n // 2 * g, g, g)
        m.setPen(QPen(QColor("white"), 2))
        m.drawRect(mitte)
        r, gr, b = (int(v) for v in self.feld[y, x, :3])
        unten = QRectF(ox - 1, oy + seite, seite + 2, 34)
        m.fillRect(unten, QColor(r, gr, b))
        m.setPen(QColor("black" if QColor(r, gr, b).lightness() > 140 else "white"))
        m.drawText(unten, Qt.AlignmentFlag.AlignCenter, f"#{r:02X}{gr:02X}{b:02X}")


class Aufnahme(Seite):
    """Gemeinsamer Ablauf: Fenster verstecken, Bildschirm holen, auswählen, Fenster zurück."""

    def __init__(self):
        super().__init__()
        self._fenster: list[Wahlfenster] = []

    def nimm_auf(self, weiter, verzug_ms=0):
        self.window().hide()
        QTimer.singleShot(max(450, verzug_ms), lambda: self._holen(weiter))

    def zurueck(self):
        f = self.window()
        f.show()
        f.raise_()
        f.activateWindow()

    def _fehler(self, nachricht):
        self.zurueck()
        melde_fehler(self, nachricht)

    def _holen(self, weiter):
        if unter_wayland():
            self._portal(portal.bildschirmfoto, weiter)
            return
        try:
            feld = _aufnehmen_x11()
        except Exception:
            self._fehler("Der Bildschirm ließ sich nicht aufnehmen.")
            return
        weiter(feld)

    def _portal(self, funktion, weiter):
        a = Aufgabe(funktion)
        a.signale.fertig.connect(lambda wert: self.zurueck() if wert is None else weiter(wert))
        a.signale.fehler.connect(self._fehler)
        a.start()

    def auswaehlen(self, feld, farbe, fertig):
        for schirm in QGuiApplication.screens():
            x, y, b, h = ausschnitt_fuer(feld, schirm)
            f = Wahlfenster(feld[y:y + h, x:x + b].copy(), schirm, farbe)

            def ende(wert):
                fenster, self._fenster = self._fenster, []
                for w in fenster:
                    w.close()
                self.zurueck()
                if wert is not None:
                    fertig(wert)
            f.fertig.connect(ende)
            self._fenster.append(f)
        for f in self._fenster:
            f.showFullScreen()
        self._fenster[0].activateWindow()

    def beschaeftigt(self):
        return bool(self._fenster)


class Bildschirmfoto(Aufnahme):
    titel = "Bildschirmfoto"

    def __init__(self):
        super().__init__()
        self.feld = None
        self.flaeche = Bildflaeche("Hier erscheint dein Bildschirmfoto.")
        self.links.addWidget(self.flaeche, 1)
        self.art = Auswahl(["Bereich auswählen", "Ganzer Bildschirm"], 1)
        self.verzug = Auswahl(["Sofort", "3 Sek.", "5 Sek.", "10 Sek."], 2)
        self.tafel.dazu("Was aufnehmen?", self.art, "Wann?", self.verzug,
                        text("Papascape versteckt sich beim Aufnehmen von selbst. Mit Wartezeit kannst du vorher noch "
                             "ein Menü öffnen."),
                        knopf("Aufnehmen", "camera", True, self.starten), "Dein Bild")
        self.b_speichern = knopf("Speichern", "save", klick=self.speichern)
        self.b_weiter = knopf("Bearbeiten", "pencil",
                              klick=lambda: self.bearbeite_feld.emit(self.feld, "Bildschirmfoto"))
        self.b_kopieren = knopf("Kopieren", "copy", klick=self.kopieren, tipp="In die Zwischenablage legen")
        self.meldung = text("")
        self.tafel.dazu(self.b_speichern, self.b_weiter, self.b_kopieren, self.meldung)
        self._stand()

    def _stand(self):
        for b in (self.b_speichern, self.b_weiter, self.b_kopieren):
            b.setEnabled(self.feld is not None)

    def starten(self):
        self.meldung.setText("")
        ms = {"Sofort": 0, "3 Sek.": 3000, "5 Sek.": 5000, "10 Sek.": 10000}[self.verzug.wert()]
        if self.art.wert() == "Ganzer Bildschirm":
            self.nimm_auf(lambda feld: (self.zurueck(), self.setze(feld)), ms)
        else:
            self.nimm_auf(lambda feld: self.auswaehlen(feld, False, self.setze), ms)

    def setze(self, feld):
        self.feld = feld
        self.flaeche.setze(feld)
        self._stand()

    def speichern(self):
        ziel = waehle_ziel(self, dateien.freier_name(Path(bilderordner()) / "Bildschirmfoto.png"))
        if ziel:
            try:
                dateien.speichere_bild(self.feld, ziel)
                self.meldung.setText(f"Gespeichert: {ziel.name}")
            except dateien.BildFehler as f:
                melde_fehler(self, str(f))

    def kopieren(self):
        QGuiApplication.clipboard().setImage(qbild(self.feld))
        self.meldung.setText("Kopiert. Mit Strg+V kannst du es einfügen.")


class Farbpipette(Aufnahme):
    titel = "Farbe vom Bildschirm aufnehmen"

    def __init__(self):
        super().__init__()
        self.letzte: list[tuple] = []
        self.feld = QLabel("Noch keine Farbe aufgenommen")
        self.feld.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.links.addWidget(self.feld, 1)
        self.links.addWidget(text("Zuletzt aufgenommen", "gruppe"))
        self.reihe = QWidget()
        self.reihe.setFixedHeight(56)
        self.reihenlayout = QHBoxLayout(self.reihe)
        self.reihenlayout.setContentsMargins(0, 0, 0, 0)
        self.reihenlayout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.links.addWidget(self.reihe)
        self.werte = {}
        self.tafel.dazu(knopf("Farbe aufnehmen", "pipette", True, self.starten),
                        text("Danach klickst du auf eine beliebige Stelle auf dem Bildschirm."))
        for name in ("HEX", "RGB", "HSL"):
            w = QWidget()
            z = QHBoxLayout(w)
            z.setContentsMargins(0, 0, 0, 0)
            feld = QLineEdit()
            feld.setReadOnly(True)
            feld.setAccessibleName(name)
            z.addWidget(feld, 1)
            z.addWidget(knopf("Kopieren", "copy", klick=lambda f=feld, n=name: self._kopiere(f, n)))
            self.werte[name] = feld
            self.tafel.dazu(name, w)
        self.meldung = text("")
        self.tafel.dazu(self.meldung)
        self._zeichne("#E3E8EC", stil.LEISE)

    def _zeichne(self, farbe, schrift):
        self.feld.setStyleSheet(f"background:{farbe};color:{schrift};border-radius:12px;font-size:22px;font-weight:800")

    def _kopiere(self, feld, name):
        if feld.text():
            QGuiApplication.clipboard().setText(feld.text())
            self.meldung.setText(f"{name} kopiert.")

    def starten(self):
        self.meldung.setText("")
        if unter_wayland():
            self.window().hide()
            QTimer.singleShot(300, lambda: self._portal(portal.farbe, lambda f: (self.zurueck(), self.setze(f))))
        else:
            self.nimm_auf(lambda feld: self.auswaehlen(feld, True, self.setze))

    def setze(self, rgb, merken=True):
        r, g, b = rgb
        hexwert = f"#{r:02X}{g:02X}{b:02X}"
        h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        self.werte["HEX"].setText(hexwert)
        self.werte["RGB"].setText(f"rgb({r}, {g}, {b})")
        self.werte["HSL"].setText(f"hsl({round(h * 360)}, {round(s * 100)}%, {round(l * 100)}%)")
        self.feld.setText(hexwert)
        self._zeichne(hexwert, "#20292F" if QColor(r, g, b).lightness() > 140 else "white")
        if merken:
            self.letzte = ([rgb] + [f for f in self.letzte if f != rgb])[:12]
            while self.reihenlayout.count():
                self.reihenlayout.takeAt(0).widget().deleteLater()
            for f in self.letzte:
                name = "#{:02X}{:02X}{:02X}".format(*f)
                k = knopf("", klick=lambda f=f: self.setze(f, False), tipp=name)
                k.setAccessibleName(name)
                k.setFixedSize(48, 48)
                k.setStyleSheet(f"background:{name};border:1px solid #9FABB4;border-radius:8px")
                self.reihenlayout.addWidget(k)
