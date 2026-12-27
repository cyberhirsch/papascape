"""Wiederverwendbare Bedienelemente."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QRunnable, QSettings, QSize, QStandardPaths, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QColorDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSlider, QSpinBox, QToolButton,
    QVBoxLayout, QWidget,
)

from ..kern import dateien
from . import stil


# ------------------------------------------------------------ Bildwandlung

def qbild(feld: np.ndarray) -> QImage:
    """Kopiert ein RGBA-Feld in ein QImage."""
    feld = np.ascontiguousarray(feld)
    h, b = feld.shape[:2]
    return QImage(feld.data, b, h, b * 4, QImage.Format.Format_RGBA8888).copy()


def feld_aus_qbild(bild: QImage) -> np.ndarray:
    bild = bild.convertToFormat(QImage.Format.Format_RGBA8888)
    b, h, zeile = bild.width(), bild.height(), bild.bytesPerLine()
    return np.frombuffer(bild.constBits(), np.uint8, zeile * h).reshape(h, zeile)[:, :b * 4].reshape(h, b, 4).copy()


# ------------------------------------------------------------ Hintergrundarbeit

class _Signale(QObject):
    fertig = Signal(object)
    fehler = Signal(str)
    schritt = Signal(int, object)


class Aufgabe(QRunnable):
    """Führt ``funktion`` in einem Nebenfaden aus.

    Bekommt ``mit_schritt=True`` die Funktion ``melde(nummer, wert)`` als erstes
    Argument; ``melde`` gibt False zurück, sobald abgebrochen wurde.
    """

    _laufend: set = set()

    def __init__(self, funktion, *args, mit_schritt=False):
        super().__init__()
        self.setAutoDelete(False)
        self.signale = _Signale()
        self._funktion, self._args, self._mit_schritt = funktion, args, mit_schritt
        self.abgebrochen = False

    def _melde(self, nummer, wert=None):
        self._sende(self.signale.schritt, nummer, wert)
        return not self.abgebrochen

    @staticmethod
    def _sende(signal, *werte):
        try:
            signal.emit(*werte)
        except RuntimeError:
            pass  # Programm wird gerade beendet

    def run(self):
        try:
            args = (self._melde, *self._args) if self._mit_schritt else self._args
            wert = self._funktion(*args)
        except dateien.BildFehler as fehler:
            self._sende(self.signale.fehler, str(fehler))
        except Exception as fehler:
            self._sende(self.signale.fehler, f"Unerwarteter Fehler: {fehler}")
        else:
            self._sende(self.signale.fertig, wert)
        finally:
            Aufgabe._laufend.discard(self)

    def start(self, becken: QThreadPool | None = None, rang=0):
        Aufgabe._laufend.add(self)
        (becken or QThreadPool.globalInstance()).start(self, rang)
        return self


class Miniaturen(QObject):
    """Lädt Vorschaubilder im Hintergrund und merkt sie sich."""

    da = Signal(str, QImage)
    KANTE = 320

    def __init__(self):
        super().__init__()
        self._speicher: dict[tuple, QImage] = {}
        self._unterwegs: set[str] = set()
        self.becken = QThreadPool()
        self.becken.setMaxThreadCount(max(2, QThreadPool.globalInstance().maxThreadCount() // 2))

    @staticmethod
    def _schluessel(pfad):
        try:
            return str(pfad), Path(pfad).stat().st_mtime_ns
        except OSError:
            return str(pfad), 0

    def hole(self, pfad) -> QImage | None:
        pfad = str(pfad)
        schluessel = self._schluessel(pfad)
        if schluessel in self._speicher:
            return self._speicher[schluessel]
        if pfad not in self._unterwegs:
            self._unterwegs.add(pfad)
            aufgabe = Aufgabe(lambda: qbild(dateien.lade_bild(pfad, self.KANTE)))
            aufgabe.signale.fertig.connect(lambda bild: self._fertig(schluessel, bild))
            aufgabe.signale.fehler.connect(lambda _: self._fertig(schluessel, self._kaputt()))
            aufgabe.start(self.becken)
        return None

    def _fertig(self, schluessel, bild):
        self._unterwegs.discard(schluessel[0])
        if len(self._speicher) > 1500:
            for alt in list(self._speicher)[:300]:
                del self._speicher[alt]
        self._speicher[schluessel] = bild
        self.da.emit(schluessel[0], bild)

    @staticmethod
    def _kaputt() -> QImage:
        bild = QImage(160, 120, QImage.Format.Format_RGBA8888)
        bild.fill(QColor("#E3E8EC"))
        maler = QPainter(bild)
        maler.setPen(QColor(stil.LEISE))
        maler.drawText(bild.rect(), Qt.AlignmentFlag.AlignCenter, "Nicht lesbar")
        maler.end()
        return bild


_miniaturen: Miniaturen | None = None


def miniaturen() -> Miniaturen:
    global _miniaturen
    if _miniaturen is None:
        _miniaturen = Miniaturen()
    return _miniaturen


class Wartezeiger:
    def __enter__(self):
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))

    def __exit__(self, *_):
        QApplication.restoreOverrideCursor()


# ------------------------------------------------------------ Meldungen und Dialoge

def _meldung(eltern, titel, text, art):
    kasten = QMessageBox(eltern)
    kasten.setWindowTitle(titel)
    kasten.setText(f"<b>{titel}</b>")
    kasten.setInformativeText(text)
    kasten.setIcon(art)
    return kasten


def melde_fehler(eltern, text, titel="Das hat nicht geklappt"):
    kasten = _meldung(eltern, titel, text, QMessageBox.Icon.Warning)
    kasten.addButton("Verstanden", QMessageBox.ButtonRole.AcceptRole)
    kasten.exec()


def frage(eltern, titel, text, ja, nein="Abbrechen") -> bool:
    kasten = _meldung(eltern, titel, text, QMessageBox.Icon.Question)
    knopf = kasten.addButton(ja, QMessageBox.ButtonRole.AcceptRole)
    zurueck = kasten.addButton(nein, QMessageBox.ButtonRole.RejectRole)
    kasten.setDefaultButton(zurueck)
    kasten.setEscapeButton(zurueck)
    kasten.exec()
    return kasten.clickedButton() is knopf


def frage_speichern(eltern) -> str:
    """Gibt 'speichern', 'verwerfen' oder 'abbrechen' zurück."""
    kasten = _meldung(eltern, "Änderungen speichern?",
                      "Dein Foto wurde verändert und noch nicht gespeichert.", QMessageBox.Icon.Question)
    speichern = kasten.addButton("Speichern", QMessageBox.ButtonRole.AcceptRole)
    weg = kasten.addButton("Nicht speichern", QMessageBox.ButtonRole.DestructiveRole)
    zurueck = kasten.addButton("Abbrechen", QMessageBox.ButtonRole.RejectRole)
    kasten.setDefaultButton(speichern)
    kasten.setEscapeButton(zurueck)
    kasten.exec()
    return {speichern: "speichern", weg: "verwerfen"}.get(kasten.clickedButton(), "abbrechen")


def bilderordner() -> str:
    gemerkt = QSettings().value("ordner", "")
    if gemerkt and Path(gemerkt).is_dir():
        return gemerkt
    ort = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
    return ort if ort and Path(ort).is_dir() else str(Path.home())


def merke_ordner(pfad):
    pfad = Path(pfad)
    QSettings().setValue("ordner", str(pfad if pfad.is_dir() else pfad.parent))


def waehle_bild(eltern) -> str | None:
    pfad, _ = QFileDialog.getOpenFileName(eltern, "Foto öffnen", bilderordner(), dateien.dateifilter())
    if pfad:
        merke_ordner(pfad)
    return pfad or None


def waehle_bilder(eltern) -> list[str]:
    pfade, _ = QFileDialog.getOpenFileNames(eltern, "Fotos auswählen", bilderordner(), dateien.dateifilter())
    if pfade:
        merke_ordner(pfade[0])
    return pfade


def waehle_ordner(eltern, titel="Ordner auswählen", start=None) -> str | None:
    pfad = QFileDialog.getExistingDirectory(eltern, titel, str(start or bilderordner()))
    if pfad:
        merke_ordner(pfad)
    return pfad or None


def waehle_ziel(eltern, vorschlag, original=None, nur_gif=False) -> Path | None:
    """Speichern-Dialog. Ersetzt nie ohne Rückfrage das Original."""
    vorschlag = Path(vorschlag)
    filter_ = {"GIF-Animation (*.gif)": ".gif"} if nur_gif else {
        f"{name} (*{endung})": endung for name, (endung, _) in dateien.FORMATE.items()}
    passend = next((f for f, e in filter_.items() if e == vorschlag.suffix.lower()), next(iter(filter_)))
    while True:
        name, gewaehlt = QFileDialog.getSaveFileName(eltern, "Speichern unter", str(vorschlag),
                                                     ";;".join(filter_), passend)
        if not name:
            return None
        ziel = Path(name)
        erlaubt = {".gif"} if nur_gif else set(dateien.PILLOW_NAMEN) - {".gif"}
        ergaenzt = ziel.suffix.lower() not in erlaubt
        if ergaenzt:
            ziel = ziel.with_name(ziel.name + filter_.get(gewaehlt, filter_[passend]))
        merke_ordner(ziel)
        if original and ziel.exists() and Path(original).exists() and ziel.samefile(original):
            if frage(eltern, "Originalfoto ersetzen?",
                     f"„{ziel.name}“ ist dein Originalfoto. Wenn du es ersetzt, ist die alte Fassung weg.",
                     "Original ersetzen", "Anderen Namen wählen"):
                return ziel
            vorschlag = ziel.with_name(f"{ziel.stem}_bearbeitet{ziel.suffix}")
            continue
        if ergaenzt and ziel.exists() and not frage(
                eltern, "Datei ersetzen?", f"„{ziel.name}“ gibt es schon.", "Ersetzen", "Anderen Namen wählen"):
            vorschlag = ziel
            continue
        return ziel


# ------------------------------------------------------------ kleine Elemente

def knopf(text, bild=None, haupt=False, klick=None, tipp=None) -> QPushButton:
    k = QPushButton(text)
    if bild:
        k.setIcon(stil.symbol(bild, "#FFFFFF" if haupt else stil.TEXT))
        k.setIconSize(QSize(18, 18))
    if haupt:
        k.setObjectName("haupt")
    if klick:
        k.clicked.connect(lambda *_: klick())
    if tipp:
        k.setToolTip(tipp)
    k.setCursor(Qt.CursorShape.PointingHandCursor)
    return k


def flachknopf(text, bild, klick=None, tipp=None) -> QToolButton:
    k = QToolButton()
    k.setObjectName("flach")
    k.setIcon(stil.symbol(bild))
    k.setIconSize(QSize(20, 20))
    if text:
        k.setText(text)
        k.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    k.setToolTip(tipp or text)
    k.setAccessibleName(tipp or text)
    if klick:
        k.clicked.connect(lambda *_: klick())
    return k


def text(inhalt, art="hinweis") -> QLabel:
    t = QLabel(inhalt)
    t.setObjectName(art)
    t.setWordWrap(True)
    return t


class Regler(QWidget):
    """Beschrifteter Schieberegler mit Zahlenfeld. Doppelklick auf den Namen setzt zurück."""

    geaendert = Signal(int)

    def __init__(self, name, von=-100, bis=100, wert=0, einheit="", tipp=None):
        super().__init__()
        self.standard = wert
        self.schieber = QSlider(Qt.Orientation.Horizontal)
        self.schieber.setRange(von, bis)
        self.schieber.setValue(wert)
        self.schieber.setPageStep(max(1, (bis - von) // 10))
        self.schieber.setAccessibleName(name)
        self.zahl = QSpinBox()
        self.zahl.setRange(von, bis)
        self.zahl.setValue(wert)
        self.zahl.setSuffix(einheit)
        self.zahl.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.zahl.setFixedWidth(68)
        self.zahl.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.zahl.setAccessibleName(name)
        name_ = QLabel(name)
        name_.mouseDoubleClickEvent = lambda _: self.setze(self.standard)
        name_.setToolTip((tipp + "\n" if tipp else "") + "Doppelklick setzt zurück")
        g = QGridLayout(self)
        g.setContentsMargins(0, 2, 0, 2)
        g.setVerticalSpacing(0)
        g.addWidget(name_, 0, 0)
        g.addWidget(self.zahl, 0, 1)
        g.addWidget(self.schieber, 1, 0, 1, 2)
        self.schieber.valueChanged.connect(self.zahl.setValue)
        self.zahl.valueChanged.connect(self.schieber.setValue)
        self.schieber.valueChanged.connect(self.geaendert)

    def wert(self) -> int:
        return self.schieber.value()

    def setze(self, wert, still=False):
        if still:
            for w in (self.schieber, self.zahl):
                w.blockSignals(True)
                w.setValue(int(wert))
                w.blockSignals(False)
        else:
            self.schieber.setValue(int(wert))


class Farbknopf(QWidget):
    """Fertige Farbfelder und ein Knopf für jede andere Farbe."""

    geaendert = Signal(tuple)
    FARBEN = ["#FFFFFF", "#20292F", "#D7263D", "#F28C28", "#FFD23F", "#3BA55D", "#2C69B0", "#8E4FB0", "#F29BB7", "#8B5A3C"]

    def __init__(self, farbe="#FFFFFF"):
        super().__init__()
        self._farbe = QColor(farbe)
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(5)
        self._felder = []
        for i, f in enumerate(self.FARBEN):
            k = QPushButton()
            k.setFixedSize(34, 30)
            k.setToolTip(f)
            k.setAccessibleName(f"Farbe {f}")
            k.clicked.connect(lambda _=False, f=f: self.setze(f))
            self._felder.append((k, QColor(f)))
            g.addWidget(k, i // 6, i % 6)
        self.eigene = QPushButton("Andere …")
        self.eigene.clicked.connect(self._waehlen)
        self.eigene.setFixedHeight(30)
        g.addWidget(self.eigene, 1, 4, 1, 3)
        g.setColumnStretch(6, 1)
        self._zeichne()

    def _zeichne(self):
        eigene = True
        for k, f in self._felder:
            aktiv = f.rgb() == self._farbe.rgb()
            eigene &= not aktiv
            rand = f"3px solid {stil.BLAU}" if aktiv else "1px solid #9FABB4"
            k.setStyleSheet(f"QPushButton{{background:{f.name()};border:{rand};border-radius:6px;padding:0}}"
                            f"QPushButton:focus{{border:3px solid {stil.BLAU};padding:0}}")
        hell = self._farbe.lightness() > 140
        self.eigene.setStyleSheet(
            f"QPushButton{{background:{self._farbe.name()};color:{'#20292F' if hell else 'white'};"
            f"border:3px solid {stil.BLAU};padding:2px 8px}}" if eigene else "QPushButton{padding:2px 8px}")

    def _waehlen(self):
        f = QColorDialog.getColor(self._farbe, self, "Farbe auswählen")
        if f.isValid():
            self.setze(f)

    def setze(self, farbe, still=False):
        self._farbe = QColor(farbe) if not isinstance(farbe, (tuple, list)) else QColor(*farbe[:3])
        self._zeichne()
        if not still:
            self.geaendert.emit(self.rgb())

    def rgb(self) -> tuple[int, int, int]:
        return self._farbe.red(), self._farbe.green(), self._farbe.blue()


class Auswahl(QWidget):
    """Reihe von Umschaltknöpfen, von denen genau einer aktiv ist."""

    geaendert = Signal(str)

    def __init__(self, namen, spalten=2, aktiv=None):
        super().__init__()
        from PySide6.QtWidgets import QButtonGroup

        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(6)
        self.gruppe = QButtonGroup(self)
        self.knoepfe = {}
        for i, name in enumerate(namen):
            k = QPushButton(name)
            k.setCheckable(True)
            k.setStyleSheet("QPushButton{padding:7px 6px}QPushButton:focus{padding:6px 5px}")
            k.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.gruppe.addButton(k)
            self.knoepfe[name] = k
            g.addWidget(k, i // spalten, i % spalten)
            k.clicked.connect(lambda _=False, n=name: self.geaendert.emit(n))
        self.setze(aktiv or list(namen)[0])

    def wert(self) -> str:
        return next(n for n, k in self.knoepfe.items() if k.isChecked())

    def setze(self, name):
        self.knoepfe[name].setChecked(True)


class Tafel(QWidget):
    """Rollbare Einstellungsspalte rechts mit festem Fuß."""

    def __init__(self, titel="", breite=300):
        super().__init__()
        self.setObjectName("tafel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedWidth(breite)
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        aussen.setSpacing(0)
        rolle = QScrollArea()
        rolle.setWidgetResizable(True)
        rolle.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        innen = QWidget()
        self.inhalt = QVBoxLayout(innen)
        self.inhalt.setContentsMargins(16, 16, 16, 16)
        self.inhalt.setSpacing(10)
        self.inhalt.setAlignment(Qt.AlignmentFlag.AlignTop)
        rolle.setWidget(innen)
        aussen.addWidget(rolle, 1)
        self.fuss = QVBoxLayout()
        self.fuss.setContentsMargins(16, 10, 16, 16)
        self.fuss.setSpacing(8)
        aussen.addLayout(self.fuss)
        if titel:
            self.dazu(text(titel, "titel"))

    def dazu(self, *elemente):
        for e in elemente:
            if isinstance(e, str):
                self.inhalt.addSpacing(4)
                e = text(e, "gruppe")
            self.inhalt.addWidget(e)
        return elemente[-1]

    def unten(self, *elemente):
        for e in elemente:
            self.fuss.addWidget(e)


class Kopf(QWidget):
    """Leiste oben mit Zurück-zum-Start und Seitentitel."""

    zum_start = Signal()

    def __init__(self, titel):
        super().__init__()
        self.setObjectName("kopf")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedHeight(58)
        self.zeile = QHBoxLayout(self)
        self.zeile.setContentsMargins(10, 0, 12, 0)
        self.zeile.setSpacing(6)
        self.zeile.addWidget(flachknopf("Start", "house", self.zum_start.emit, "Zurück zur Startseite"))
        if titel:
            t = QLabel(titel)
            t.setObjectName("titel")
            self.zeile.addSpacing(6)
            self.zeile.addWidget(t)


class BilderListe(QWidget):
    """Fotoliste mit Hinzufügen, Entfernen, Sortieren und Hineinziehen."""

    geaendert = Signal()

    def __init__(self):
        super().__init__()
        self.liste = _Liste()
        self.liste.dateien_fallen.connect(self.hinzufuegen)
        self.leer = text("Zieh Fotos hierher\noder klick auf „Fotos hinzufügen“.", "leer")
        self.leer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.leer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.leer.setParent(self.liste)
        zeile = QHBoxLayout()
        zeile.setSpacing(8)
        self.weg = knopf("Entfernen", "x", klick=self.entfernen, tipp="Ausgewählte Fotos aus der Liste nehmen")
        self.vor = flachknopf("", "arrow-left", lambda: self.schieben(-1), "Nach vorn")
        self.zurueck = flachknopf("", "arrow-right", lambda: self.schieben(1), "Nach hinten")
        self.zahl = text("")
        self.zahl.setWordWrap(False)
        for w in (knopf("Fotos hinzufügen", "image-plus", True, self._dateien),
                  knopf("Ganzen Ordner", "folder-plus", klick=self._ordner), self.weg, self.vor, self.zurueck):
            zeile.addWidget(w)
        zeile.addStretch()
        zeile.addWidget(self.zahl)
        a = QVBoxLayout(self)
        a.setContentsMargins(0, 0, 0, 0)
        a.setSpacing(10)
        a.addLayout(zeile)
        a.addWidget(self.liste, 1)
        miniaturen().da.connect(self._miniatur)
        self.liste.itemSelectionChanged.connect(self._stand)
        self.geaendert.connect(self._stand)
        self._stand()

    def resizeEvent(self, ereignis):
        super().resizeEvent(ereignis)
        QTimer.singleShot(0, lambda: self.leer.setGeometry(self.liste.viewport().rect()))

    def _stand(self):
        n = self.liste.count()
        self.leer.setVisible(n == 0)
        self.zahl.setText("" if n == 0 else "1 Foto" if n == 1 else f"{n} Fotos")
        hat = bool(self.liste.selectedItems())
        for w in (self.weg, self.vor, self.zurueck):
            w.setEnabled(hat)

    def _dateien(self):
        self.hinzufuegen(waehle_bilder(self))

    def _ordner(self):
        ordner = waehle_ordner(self)
        if ordner:
            bilder = dateien.bilder_im_ordner(ordner)
            if not bilder:
                melde_fehler(self, "In diesem Ordner sind keine Fotos.", "Keine Fotos gefunden")
            self.hinzufuegen(bilder)

    def hinzufuegen(self, pfade):
        neu = []
        for p in map(Path, pfade):
            neu += dateien.bilder_im_ordner(p) if p.is_dir() else [p] if dateien.ist_bild(p) else []
        for p in neu:
            e = QListWidgetItem(_mini_icon(None), p.name)
            e.setData(Qt.ItemDataRole.UserRole, str(p))
            e.setToolTip(str(p))
            e.setSizeHint(QSize(148, 146))
            self.liste.addItem(e)
            fertig = miniaturen().hole(p)
            if fertig:
                e.setIcon(_mini_icon(fertig))
        if neu:
            self.geaendert.emit()

    def _miniatur(self, pfad, bild):
        icon = None
        for i in range(self.liste.count()):
            e = self.liste.item(i)
            if e.data(Qt.ItemDataRole.UserRole) == pfad:
                icon = icon or _mini_icon(bild)
                e.setIcon(icon)

    def entfernen(self):
        for e in self.liste.selectedItems():
            self.liste.takeItem(self.liste.row(e))
        self.geaendert.emit()

    def leeren(self):
        self.liste.clear()
        self.geaendert.emit()

    def schieben(self, richtung):
        reihen = sorted((self.liste.row(e) for e in self.liste.selectedItems()), reverse=richtung > 0)
        if not reihen or not 0 <= reihen[0] + richtung < self.liste.count():
            return
        eintraege = []
        for r in reihen:
            e = self.liste.takeItem(r)
            self.liste.insertItem(r + richtung, e)
            eintraege.append(e)
        for e in eintraege:
            e.setSelected(True)
        self.geaendert.emit()

    def pfade(self) -> list[Path]:
        return [Path(self.liste.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(self.liste.count())]

    def setze_pfade(self, pfade):
        self.liste.clear()
        self.hinzufuegen(pfade)
        self.geaendert.emit()


def _mini_icon(bild: QImage | None, b=124, h=96) -> QIcon:
    pix = QPixmap(b * 2, h * 2)
    pix.fill(Qt.GlobalColor.transparent)
    maler = QPainter(pix)
    if bild is None:
        maler.fillRect(40, 30, b * 2 - 80, h * 2 - 60, QColor("#E3E8EC"))
    else:
        k = bild.scaled(b * 2, h * 2, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        maler.drawImage((b * 2 - k.width()) // 2, (h * 2 - k.height()) // 2, k)
    maler.end()
    pix.setDevicePixelRatio(2)
    icon = QIcon(pix)
    icon.addPixmap(pix, QIcon.Mode.Selected)  # Auswahl soll das Foto nicht einfärben
    return icon


class _Liste(QListWidget):
    dateien_fallen = Signal(list)

    def __init__(self):
        super().__init__()
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setIconSize(QSize(124, 96))
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSpacing(4)
        self.setUniformItemSizes(True)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.setAcceptDrops(True)
        self.setAccessibleName("Fotoliste")

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, e):
        pfade = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if pfade:
            e.acceptProposedAction()
            self.dateien_fallen.emit(pfade)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Delete:
            self.parent().entfernen()
        else:
            super().keyPressEvent(e)
