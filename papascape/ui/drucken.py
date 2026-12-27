"""Fotos drucken oder als PDF speichern."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPageLayout, QPageSize, QPainter
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import QCheckBox, QFileDialog, QHBoxLayout, QLabel, QSpinBox, QWidget

from ..kern import dateien, geometrie
from . import stil
from .bausteine import (
    Auswahl, BilderListe, Wartezeiger, bilderordner, flachknopf, knopf, melde_fehler, qbild, text,
)
from .kombinieren import Bildspeicher
from .seite import Bildflaeche, Seite

BLATT = QSizeF(210, 297)
RAND = 8.0
# Name -> Fotogröße in mm oder Zahl der Fotos je Seite
GROESSEN = {"1 je Seite": 1, "2 je Seite": 2, "4 je Seite": 4, "9 je Seite": 9, "9 × 13 cm": (130, 90),
            "10 × 15 cm": (150, 100), "13 × 18 cm": (180, 130), "Passbild": (35, 45)}


def plaetze(groesse, quer) -> list[QRectF]:
    """Plätze für Fotos auf einer Seite, in Millimetern."""
    b, h = (BLATT.height(), BLATT.width()) if quer else (BLATT.width(), BLATT.height())
    ib, ih = b - 2 * RAND, h - 2 * RAND
    luft = 4.0
    if isinstance(groesse, int):
        s, z = {1: (1, 1), 2: (2, 1) if quer else (1, 2), 4: (2, 2), 9: (3, 3)}[groesse]
        fb, fh = (ib - luft * (s - 1)) / s, (ih - luft * (z - 1)) / z
        x0 = y0 = RAND
    else:
        moeglich = []
        for fb, fh in (groesse, groesse[::-1]) if max(groesse) > 60 else (groesse,):
            s, z = int((ib + luft) // (fb + luft)), int((ih + luft) // (fh + luft))
            moeglich.append((s * z, s, z, fb, fh))
        _, s, z, fb, fh = max(moeglich, key=lambda m: m[0])
        s, z = max(1, s), max(1, z)
        x0 = (b - s * fb - (s - 1) * luft) / 2
        y0 = (h - z * fh - (z - 1) * luft) / 2
    return [QRectF(x0 + i * (fb + luft), y0 + j * (fh + luft), fb, fh) for j in range(z) for i in range(s)]


class Drucken(Seite):
    titel = "Drucken"

    def __init__(self):
        super().__init__()
        self.extra: np.ndarray | None = None   # Bild direkt aus dem Editor
        self.seite = 0
        self.speicher = Bildspeicher(1000, lambda: self._takt.start())
        self._takt = QTimer(self, singleShot=True, interval=30)
        self._takt.timeout.connect(self.vorschau)
        self.flaeche = Bildflaeche("Füge unten Fotos hinzu.")
        self.links.addWidget(self.flaeche, 1)
        blatt = QWidget()
        z = QHBoxLayout(blatt)
        z.setContentsMargins(0, 0, 0, 0)
        self.vor = flachknopf("", "chevron-left", lambda: self._blaettern(-1), "Vorige Seite")
        self.nach = flachknopf("", "chevron-right", lambda: self._blaettern(1), "Nächste Seite")
        self.zahl = QLabel("")
        z.addStretch()
        for w in (self.vor, self.zahl, self.nach):
            z.addWidget(w)
        z.addStretch()
        self.links.addWidget(blatt)
        self.liste = BilderListe()
        self.liste.setFixedHeight(220)
        self.links.addWidget(self.liste)
        self.groesse = Auswahl(GROESSEN, 2)
        self.lage = Auswahl(["Hochformat", "Querformat"], 2)
        self.passung = Auswahl(["Ganzes Foto", "Feld ausfüllen"], 2)
        self.drehen = QCheckBox("Fotos passend drehen")
        self.drehen.setChecked(True)
        self.kopien = QSpinBox()
        self.kopien.setRange(1, 50)
        self.kopien.setSuffix("-mal je Foto")
        self.kopien.setAccessibleName("Wie oft jedes Foto")
        self.tafel.dazu("Fotogröße", self.groesse, "Papier A4", self.lage, "Foto im Feld", self.passung,
                        self.drehen, "Anzahl", self.kopien)
        self.meldung = text("")
        self.los = knopf("Drucken", "printer", True, self.starten)
        self.pdf = knopf("Als PDF speichern", "file-output", klick=self.als_pdf)
        self.tafel.unten(self.meldung, self.los, self.pdf)
        for w in (self.groesse, self.lage, self.passung):
            w.geaendert.connect(lambda _: self.neu())
        self.drehen.toggled.connect(lambda _: self.neu())
        self.kopien.valueChanged.connect(lambda _: self.neu())
        self.liste.geaendert.connect(self.neu)
        self.neu()

    def setze_pfade(self, pfade):
        self.extra = None
        self.liste.setze_pfade(pfade)

    def setze_feld(self, feld):
        """Bild aus dem Editor drucken, ohne es vorher speichern zu müssen."""
        self.liste.leeren()
        self.extra = feld
        self.neu()

    # ------------------------------------------------ Aufteilung

    def quer(self):
        return self.lage.wert() == "Querformat"

    def folge(self) -> list:
        quellen = ([None] if self.extra is not None else []) + self.liste.pfade()
        return [q for q in quellen for _ in range(self.kopien.value())]

    def seiten(self) -> list[list]:
        folge, je = self.folge(), len(plaetze(GROESSEN[self.groesse.wert()], self.quer()))
        return [folge[i:i + je] for i in range(0, len(folge), je)]

    def neu(self):
        n = len(self.seiten())
        self.seite = min(self.seite, max(0, n - 1))
        self.vor.setEnabled(self.seite > 0)
        self.nach.setEnabled(self.seite < n - 1)
        self.zahl.setText(f"Seite {self.seite + 1} von {n}" if n else "")
        self.los.setEnabled(n > 0)
        self.pdf.setEnabled(n > 0)
        self.meldung.setText("")
        self._takt.start()

    def _blaettern(self, r):
        self.seite += r
        self.neu()

    def _male_seite(self, m, inhalt, skala, hole, dpi=None):
        """skala: Zeichenpunkte je Millimeter."""
        fuellen, drehen = self.passung.wert() == "Feld ausfüllen", self.drehen.isChecked()
        m.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for quelle, platz in zip(inhalt, plaetze(GROESSEN[self.groesse.wert()], self.quer())):
            bild = hole(quelle)
            if bild is None:
                continue
            if drehen and (bild.shape[1] > bild.shape[0]) != (platz.width() > platz.height()):
                bild = geometrie.drehen90(bild)
            H, B = bild.shape[:2]
            if fuellen:
                v = platz.width() / platz.height()
                b, h = min(B, H * v), min(H, B / v)
                bild = geometrie.zuschneiden(bild, (B - b) / 2, (H - h) / 2, b, h)
                ziel = platz
            else:
                f = min(platz.width() / B, platz.height() / H)
                ziel = QRectF(0, 0, B * f, H * f)
                ziel.moveCenter(platz.center())
            if dpi:  # mehr als die Druckauflösung bringt nichts außer riesigen Druckaufträgen
                bild = geometrie.einpassen(bild, max(1, math.ceil(max(ziel.width(), ziel.height()) / 25.4 * dpi)))
            feld = np.array(dateien.nach_pillow(bild).convert("RGBA"))
            m.drawImage(QRectF(ziel.x() * skala, ziel.y() * skala, ziel.width() * skala, ziel.height() * skala), qbild(feld))

    def vorschau(self):
        seiten = self.seiten()
        if not seiten:
            self.flaeche.setze(None)
            return
        self.speicher.hole(self.liste.pfade())
        b, h = (297, 210) if self.quer() else (210, 297)
        skala = 4
        blatt = QImage(b * skala, h * skala, QImage.Format.Format_RGBA8888)
        blatt.fill(QColor("white"))
        m = QPainter(blatt)
        klein = geometrie.einpassen(self.extra, 1000) if self.extra is not None else None
        self._male_seite(m, seiten[self.seite], skala, lambda q: klein if q is None else self.speicher.bilder.get(q))
        m.setPen(QColor(stil.LINIE))
        m.setBrush(Qt.BrushStyle.NoBrush)
        m.drawRect(0, 0, blatt.width() - 1, blatt.height() - 1)
        m.end()
        self.flaeche.setze(blatt)

    # ------------------------------------------------ Ausgabe

    def _drucker(self) -> QPrinter:
        d = QPrinter(QPrinter.PrinterMode.HighResolution)
        d.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4),
                                    QPageLayout.Orientation.Landscape if self.quer() else QPageLayout.Orientation.Portrait,
                                    QMarginsF(0, 0, 0, 0)))
        d.setFullPage(True)
        d.setDocName("Papascape")
        return d

    def drucke(self, drucker) -> list[str]:
        fehler, letztes = [], {}

        def hole(q):
            if q is None:
                return self.extra
            if q not in letztes:
                letztes.clear()
                try:
                    letztes[q] = dateien.lade_bild(q)
                except dateien.BildFehler as f:
                    fehler.append(str(f))
                    letztes[q] = None
            return letztes[q]
        m = QPainter()
        if not m.begin(drucker):
            raise dateien.BildFehler("Der Drucker oder die Datei ist nicht bereit.")
        skala = drucker.resolution() / 25.4
        for i, inhalt in enumerate(self.seiten()):
            if i:
                drucker.newPage()
            self._male_seite(m, inhalt, skala, hole, dpi=300)
        m.end()
        return list(dict.fromkeys(fehler))

    def _ausfuehren(self, drucker, gut):
        try:
            with Wartezeiger():
                fehler = self.drucke(drucker)
        except dateien.BildFehler as f:
            melde_fehler(self, str(f))
            return
        self.meldung.setText(gut)
        if fehler:
            melde_fehler(self, "\n".join(fehler[:6]), "Einige Fotos fehlen im Druck")

    def starten(self):
        drucker = self._drucker()
        dialog = QPrintDialog(drucker, self)
        dialog.setWindowTitle("Drucken")
        if dialog.exec() == QPrintDialog.DialogCode.Accepted:
            self._ausfuehren(drucker, "An den Drucker geschickt.")

    def als_pdf(self):
        ziel, _ = QFileDialog.getSaveFileName(self, "Als PDF speichern",
                                              str(dateien.freier_name(Path(bilderordner()) / "Fotos.pdf")), "PDF (*.pdf)")
        if ziel:
            if not ziel.lower().endswith(".pdf"):
                ziel = str(dateien.freier_name(ziel + ".pdf"))
            d = self._drucker()
            d.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            d.setResolution(300)
            d.setOutputFileName(ziel)
            self._ausfuehren(d, f"Gespeichert: {Path(ziel).name}")
