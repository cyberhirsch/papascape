"""Grundgerüst für alle Seiten außer dem Editor."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QImage, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from ..kern import dateien
from . import stil
from .bausteine import Aufgabe, Kopf, Tafel, knopf, melde_fehler, merke_ordner, qbild, text, waehle_ordner


class Seite(QWidget):
    zum_start = Signal()
    bearbeiten = Signal(object)            # Pfad im Editor öffnen
    bearbeite_feld = Signal(object, str)   # fertiges Bild im Editor öffnen
    titel = ""

    def __init__(self, tafelbreite=310):
        super().__init__()
        self.setObjectName("seite")
        self.kopf = Kopf(self.titel)
        self.kopf.zum_start.connect(self.zum_start)
        self.tafel = Tafel("", tafelbreite)
        links = QWidget()
        self.links = QVBoxLayout(links)
        self.links.setContentsMargins(16, 14, 16, 16)
        self.links.setSpacing(12)
        mitte = QHBoxLayout()
        mitte.setContentsMargins(0, 0, 0, 0)
        mitte.setSpacing(0)
        mitte.addWidget(links, 1)
        mitte.addWidget(self.tafel)
        a = QVBoxLayout(self)
        a.setContentsMargins(0, 0, 0, 0)
        a.setSpacing(0)
        a.addWidget(self.kopf)
        a.addLayout(mitte, 1)

    def setze_pfade(self, pfade): ...

    def beschaeftigt(self) -> bool:
        return False


class Bildflaeche(QWidget):
    """Zeigt ein Bild eingepasst; Unterklassen malen darüber."""

    def __init__(self, leertext=""):
        super().__init__()
        self.bild: QImage | None = None
        self.leertext = leertext
        self.setMinimumSize(280, 200)

    def setze(self, bild):
        self.bild = bild if bild is None or isinstance(bild, QImage) else qbild(bild)
        self.update()

    def bereich(self) -> QRectF:
        if self.bild is None:
            return QRectF()
        platz = QRectF(self.rect()).adjusted(16, 16, -16, -16)
        f = min(platz.width() / self.bild.width(), platz.height() / self.bild.height())
        b, h = self.bild.width() * f, self.bild.height() * f
        return QRectF(platz.center().x() - b / 2, platz.center().y() - h / 2, b, h)

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        m.setPen(Qt.PenStyle.NoPen)
        m.setBrush(QColor(stil.ARBEIT))
        m.drawRoundedRect(self.rect(), 8, 8)
        if self.bild is None:
            m.setPen(QColor(stil.LEISE))
            schrift = m.font()
            schrift.setPixelSize(16)
            m.setFont(schrift)
            m.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.leertext)
            return
        ziel = self.bereich()
        dichte = self.devicePixelRatioF()
        klein = self.bild
        if ziel.width() * dichte < self.bild.width() * 0.7:
            klein = self.bild.scaled(int(ziel.width() * dichte), int(ziel.height() * dichte),
                                     Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        m.drawImage(ziel, klein)
        self.darueber(m, ziel)

    def darueber(self, m, ziel): ...


class Ordnerwahl(QWidget):
    """Zielordner. Ohne Auswahl entsteht neben den Fotos ein Unterordner."""

    def __init__(self, unterordner="Papascape"):
        super().__init__()
        self.unterordner, self.ordner = unterordner, None
        z = QVBoxLayout(self)
        z.setContentsMargins(0, 0, 0, 0)
        self.zeile = text("")
        z.addWidget(self.zeile)
        z.addWidget(knopf("Anderer Ordner", "folder", klick=self._waehlen))
        self._zeige()

    def _zeige(self):
        self.zeile.setText(str(self.ordner) if self.ordner else
                           f"Im neuen Ordner „{self.unterordner}“ neben deinen Fotos. Die Originale bleiben, wie sie sind.")

    def _waehlen(self):
        o = waehle_ordner(self, "Wohin speichern?")
        if o:
            self.ordner = Path(o)
            self._zeige()

    def fuer(self, pfad) -> Path:
        return self.ordner or Path(pfad).parent / self.unterordner


def ordner_zeigen(pfad):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(pfad)))


class Fortschritt(QWidget):
    """Balken mit Abbrechen und Ergebniszeile für längere Arbeiten."""

    def __init__(self, startknopf: QPushButton):
        super().__init__()
        self.startknopf = startknopf
        self._aufgabe = None
        self._ordner = None
        z = QVBoxLayout(self)
        z.setContentsMargins(0, 0, 0, 0)
        z.setSpacing(6)
        self.meldung = QLabel("")
        self.meldung.setWordWrap(True)
        self.balken = QProgressBar()
        self.balken.setTextVisible(False)
        self.abbruch = knopf("Abbrechen", "x", klick=self._abbrechen)
        self.zeigen = knopf("Ordner öffnen", "folder-open", klick=lambda: ordner_zeigen(self._ordner))
        for w in (self.meldung, self.balken, self.abbruch, self.zeigen):
            z.addWidget(w)
            w.hide()

    def laeuft(self) -> bool:
        return self._aufgabe is not None

    def _abbrechen(self):
        if self._aufgabe:
            self._aufgabe.abgebrochen = True
            self.abbruch.setEnabled(False)

    def starte(self, funktion, gesamt, fertig):
        """funktion(melde) läuft im Hintergrund; fertig(wert) gibt (Text, Ordner) zurück."""
        if self._aufgabe:
            return
        aufgabe = self._aufgabe = Aufgabe(funktion, mit_schritt=True)
        self.balken.setRange(0, gesamt if gesamt > 1 else 0)
        self.balken.setValue(0)
        self.meldung.setText("Einen Moment …")
        self.abbruch.setEnabled(True)
        self.zeigen.hide()
        for w in (self.meldung, self.balken):
            w.show()
        self.abbruch.setVisible(gesamt > 1)
        self.startknopf.setEnabled(False)

        def schritt(n, _):
            self.balken.setValue(n)
            if gesamt > 1:
                self.meldung.setText(f"{n} von {gesamt} fertig")

        def ende():
            self._aufgabe = None
            self.startknopf.setEnabled(True)
            self.balken.hide()
            self.abbruch.hide()

        def gut(wert):
            ende()
            nachricht, self._ordner = fertig(wert)
            self.meldung.setText(nachricht)
            self.zeigen.setVisible(self._ordner is not None)

        def schlecht(nachricht):
            ende()
            self.meldung.hide()
            melde_fehler(self, nachricht)
        aufgabe.signale.schritt.connect(schritt)
        aufgabe.signale.fertig.connect(gut)
        aufgabe.signale.fehler.connect(schlecht)
        aufgabe.start()


def viele_speichern(melde, pfade, zielordner, endung, bearbeite, qualitaet=92):
    """Bearbeitet Fotos der Reihe nach. Ein kaputtes Foto hält die anderen nicht auf."""
    fertig, fehler, ordner = 0, [], None
    for i, pfad in enumerate(pfade):
        try:
            bild = bearbeite(dateien.lade_bild(pfad))
            neu = endung or pfad.suffix.lower()
            if neu not in dateien.PILLOW_NAMEN or neu == ".gif":
                neu = ".jpg"
            ordner = zielordner(pfad)
            dateien.speichere_bild(bild, dateien.freier_name(ordner / (pfad.stem + neu)), qualitaet,
                                   dateien.lies_exif(pfad))
            fertig += 1
        except dateien.BildFehler as f:
            fehler.append(str(f))
        except MemoryError:
            fehler.append(f"„{pfad.name}“ ist zu groß für den Arbeitsspeicher.")
        if not melde(i + 1, None):
            break
    return fertig, fehler, ordner


def ergebnistext(wert):
    fertig, fehler, ordner = wert
    if ordner is not None:
        merke_ordner(ordner.parent)
    t = "1 Foto gespeichert." if fertig == 1 else f"{fertig} Fotos gespeichert."
    if fehler:
        t += "\nNicht geklappt:\n" + "\n".join(fehler[:5])
        if len(fehler) > 5:
            t += f"\nund {len(fehler) - 5} weitere"
    return t, ordner if fertig else None
