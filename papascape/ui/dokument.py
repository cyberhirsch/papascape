"""Das geöffnete Foto mit Verlauf für Rückgängig und Wiederholen."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QPainter

from ..kern import dateien
from .bausteine import feld_aus_qbild, qbild


def objekte_malen(bild: np.ndarray, objekte) -> np.ndarray:
    if not objekte:
        return bild
    q = qbild(bild)
    maler = QPainter(q)
    maler.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    for o in objekte:
        o.male(maler)
    maler.end()
    return feld_aus_qbild(q)


class Dokument(QObject):
    """Bildfelder im Verlauf werden nie verändert, sondern immer durch neue ersetzt."""

    bild_neu = Signal()        # anderes Bild oder andere Größe
    objekte_neu = Signal()
    verlauf_neu = Signal()

    SCHRITTE = 60
    SPEICHER = 1_500_000_000   # Bytes für den Verlauf

    def __init__(self):
        super().__init__()
        self.bild: np.ndarray | None = None
        self.original: np.ndarray | None = None
        self.objekte: list = []
        self.pfad: Path | None = None       # geöffnete Datei
        self.ziel: Path | None = None       # zuletzt gespeicherte Datei
        self.exif: bytes | None = None
        self._zurueck: list = []
        self._vor: list = []
        self._stand = self._zaehler = self._gespeichert = 0
        self._schluessel = (None, 0.0)

    # ------------------------------------------------ Laden und Speichern

    def neu(self, bild, pfad=None, exif=None, ungespeichert=False):
        self.bild = self.original = bild
        self.objekte, self.pfad, self.ziel, self.exif = [], Path(pfad) if pfad else None, None, exif
        self._zurueck, self._vor = [], []
        self._stand = self._zaehler = 0
        self._gespeichert = -1 if ungespeichert else 0
        self._schluessel = (None, 0.0)
        self.bild_neu.emit()
        self.objekte_neu.emit()
        self.verlauf_neu.emit()

    def offen(self) -> bool:
        return self.bild is not None

    def veraendert(self) -> bool:
        return self.offen() and self._stand != self._gespeichert

    def ergebnis(self) -> np.ndarray:
        return objekte_malen(self.bild, self.objekte)

    def speichern(self, ziel):
        dateien.speichere_bild(self.ergebnis(), ziel, exif=self.exif)
        self.ziel = Path(ziel)
        self._gespeichert = self._stand
        self._schluessel = (None, 0.0)
        self.verlauf_neu.emit()

    # ------------------------------------------------ Verlauf

    def _zustand(self, name):
        return self.bild, [o.kopie() for o in self.objekte], self._stand, name

    def merke(self, name: str, schluessel=None):
        """Vor jeder Änderung aufrufen. Gleiche ``schluessel`` kurz hintereinander
        (Tippen, Schieben) ergeben nur einen Schritt."""
        jetzt = time.monotonic()
        gleich = schluessel is not None and schluessel == self._schluessel[0] and jetzt - self._schluessel[1] < 1.5
        self._schluessel = (schluessel, jetzt)
        self._zaehler += 1
        if not gleich:
            self._zurueck.append(self._zustand(name))
            self._kuerzen()
        self._stand = self._zaehler
        self._vor.clear()
        self.verlauf_neu.emit()

    def _kuerzen(self):
        del self._zurueck[:-self.SCHRITTE]
        gesehen, summe = {id(self.bild)}, 0
        for i in range(len(self._zurueck) - 1, -1, -1):
            bild = self._zurueck[i][0]
            if id(bild) not in gesehen:
                gesehen.add(id(bild))
                summe += bild.nbytes
            if summe > self.SPEICHER and len(self._zurueck) - i > 3:
                del self._zurueck[:i + 1]
                break

    def _hole(self, von, nach):
        if not von:
            return None
        bild, objekte, stand, name = von.pop()
        nach.append(self._zustand(name))
        anderes = bild is not self.bild
        self.bild, self.objekte, self._stand = bild, objekte, stand
        self._schluessel = (None, 0.0)
        if anderes:
            self.bild_neu.emit()
        self.objekte_neu.emit()
        self.verlauf_neu.emit()
        return name

    def rueckgaengig(self):
        return self._hole(self._zurueck, self._vor)

    def wiederholen(self):
        return self._hole(self._vor, self._zurueck)

    def kann_zurueck(self) -> str | None:
        return self._zurueck[-1][3] if self._zurueck else None

    def kann_vor(self) -> str | None:
        return self._vor[-1][3] if self._vor else None

    def letzten_verwerfen(self):
        """Nimmt einen gerade begonnenen Schritt ohne Wirkung spurlos zurück."""
        if self._zurueck:
            self.bild, self.objekte, self._stand, _ = self._zurueck.pop()
            self._schluessel = (None, 0.0)
            self.bild_neu.emit()
            self.objekte_neu.emit()
            self.verlauf_neu.emit()

    # ------------------------------------------------ Ändern

    def setze(self, name, bild, versatz=(0, 0), faktor=1.0, eingebrannt=False):
        """Neues Bild als ein Schritt; Objekte wandern mit."""
        self.merke(name)
        self.bild = bild
        if eingebrannt:
            self.objekte = []
        for o in self.objekte:
            if faktor != 1.0:
                o.strecke(faktor)
            o.verschiebe(*versatz)
        self.bild_neu.emit()
        self.objekte_neu.emit()

    def beginne_strich(self, name) -> np.ndarray:
        """Gibt das alte Bild zurück; ``self.bild`` darf danach direkt bemalt werden."""
        self.merke(name)
        if self.objekte:
            self.bild = objekte_malen(self.bild, self.objekte)
            self.objekte = []
            self.objekte_neu.emit()
        vorher = self.bild
        self.bild = vorher.copy()
        self.bild_neu.emit()
        return vorher
