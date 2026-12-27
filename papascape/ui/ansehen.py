"""Ordner durchblättern, Fotos groß ansehen und Diashow."""

from __future__ import annotations

import random
from pathlib import Path

from PySide6.QtCore import QFile, QRectF, QSize, QStandardPaths, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QListWidget, QListWidgetItem, QMenu, QVBoxLayout, QWidget,
)

from ..kern import dateien
from . import stil
from .bausteine import (
    Aufgabe, _mini_icon, bilderordner, flachknopf, frage, knopf, melde_fehler, merke_ordner, miniaturen, qbild,
    text, waehle_ordner,
)
from .seite import Seite

PFAD = Qt.ItemDataRole.UserRole


class Ansehen(Seite):
    titel = "Fotos ansehen"
    weitergeben = Signal(str, list)

    def __init__(self):
        super().__init__(270)
        self.ordner = None
        self.schau = None
        zeile = QHBoxLayout()
        self.b_hoch = flachknopf("", "arrow-up", self._hoch, "Übergeordneter Ordner")
        self.ort = text("", "gruppe")
        self.ort.setWordWrap(False)
        self.zahl = text("")
        self.zahl.setWordWrap(False)
        zeile.addWidget(self.b_hoch)
        zeile.addWidget(self.ort)
        zeile.addWidget(self.zahl)
        zeile.addStretch()
        zeile.addWidget(flachknopf("", "refresh-cw", lambda: self.oeffne(self.ordner), "Neu einlesen"))
        self.links.addLayout(zeile)
        self.gitter = QListWidget()
        self.gitter.setViewMode(QListWidget.ViewMode.IconMode)
        self.gitter.setIconSize(QSize(148, 112))
        self.gitter.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.gitter.setMovement(QListWidget.Movement.Static)
        self.gitter.setUniformItemSizes(True)
        self.gitter.setSpacing(5)
        self.gitter.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.gitter.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.gitter.setAccessibleName("Fotos im Ordner")
        self.links.addWidget(self.gitter, 1)
        self.leer = text("In diesem Ordner sind keine Fotos.", "leer")
        self.leer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.links.addWidget(self.leer)
        self.gitter.itemActivated.connect(self._doppelt)
        self.gitter.itemSelectionChanged.connect(self._stand)
        self.gitter.verticalScrollBar().valueChanged.connect(lambda _: self._takt.start())
        self._takt = QTimer(singleShot=True, interval=60)
        self._takt.timeout.connect(self._sichtbare_laden)
        miniaturen().da.connect(self._miniatur)
        self._nach_pfad: dict[str, QListWidgetItem] = {}

        t = self.tafel
        t.dazu("Ordner")
        for name, ort in (("Bilder", QStandardPaths.StandardLocation.PicturesLocation),
                          ("Downloads", QStandardPaths.StandardLocation.DownloadLocation),
                          ("Schreibtisch", QStandardPaths.StandardLocation.DesktopLocation)):
            ziel = QStandardPaths.writableLocation(ort)
            if ziel and Path(ziel).is_dir():
                t.dazu(knopf(name, "folder", klick=lambda z=ziel: self.oeffne(z)))
        t.dazu(knopf("Anderer Ordner", "folder-open", klick=self._waehlen))
        t.dazu("Ausgewähltes Foto")
        self.b_gross = knopf("Groß ansehen", "maximize", klick=self._gross)
        self.b_bearbeiten = knopf("Bearbeiten", "pencil", klick=self._bearbeiten)
        self.b_mehr = knopf("Weitere Aufgaben", "layers")
        menue = QMenu(self.b_mehr)
        for schluessel, bild, name in (("collage", "layout-grid", "Collage erstellen"),
                                       ("anfuegen", "columns-3", "Aneinanderfügen"),
                                       ("gif", "clapperboard", "GIF erstellen"),
                                       ("stapel", "layers", "Alle gleich bearbeiten"),
                                       ("umbenennen", "text-cursor-input", "Umbenennen"),
                                       ("format", "file-output", "Format ändern"),
                                       ("drucken", "printer", "Drucken")):
            menue.addAction(stil.symbol(bild), name,
                            lambda s=schluessel: self.weitergeben.emit(s, self.auswahl()))
        self.b_mehr.setMenu(menue)
        self.b_weg = knopf("In den Papierkorb", "trash-2", klick=self._papierkorb)
        t.dazu(self.b_gross, self.b_bearbeiten, self.b_mehr, self.b_weg)
        self.tempo = QComboBox()
        for s in (2, 3, 5, 8, 15):
            self.tempo.addItem(f"{s} Sekunden je Foto", s)
        self.tempo.setCurrentIndex(2)
        self.tempo.setAccessibleName("Tempo der Diashow")
        self.misch = QCheckBox("Zufällige Reihenfolge")
        self.b_schau = knopf("Diashow abspielen", "play", True, self._diashow)
        t.unten(self.tempo, self.misch, self.b_schau)

    def showEvent(self, e):
        super().showEvent(e)
        if self.ordner is None:
            self.oeffne(bilderordner())

    # ------------------------------------------------ Ordner

    def _waehlen(self):
        o = waehle_ordner(self, start=self.ordner)
        if o:
            self.oeffne(o)

    def _hoch(self):
        if self.ordner:
            self.oeffne(self.ordner.parent)

    def oeffne(self, ordner):
        self.ordner = Path(ordner)
        merke_ordner(self.ordner)
        self.gitter.clear()
        self._nach_pfad.clear()
        try:
            unter = sorted((p for p in self.ordner.iterdir() if p.is_dir() and not p.name.startswith(".")),
                           key=lambda p: dateien.natuerlich(p.name))
        except OSError:
            unter = []
        ordnerbild = stil.symbol("folder", stil.BLAU)
        for p in unter:
            e = QListWidgetItem(ordnerbild, p.name)
            e.setData(PFAD, str(p))
            e.setSizeHint(QSize(172, 160))
            self.gitter.addItem(e)
        bilder = dateien.bilder_im_ordner(self.ordner)
        leer = _mini_icon(None, 148, 112)
        for p in bilder:
            e = QListWidgetItem(leer, p.name)
            e.setData(PFAD, str(p))
            e.setSizeHint(QSize(172, 160))
            self.gitter.addItem(e)
            self._nach_pfad[str(p)] = e
        self.ort.setText(self.ordner.name or str(self.ordner))
        self.ort.setToolTip(str(self.ordner))
        self.zahl.setText("1 Foto" if len(bilder) == 1 else f"{len(bilder)} Fotos")
        self.leer.setVisible(not bilder and not unter)
        self.gitter.setVisible(bool(bilder or unter))
        self._stand()
        self._takt.start()

    def _sichtbare_laden(self):
        """Nur laden, was man sieht: so bleiben auch Ordner mit 5000 Fotos flott."""
        sicht = self.gitter.viewport().rect().adjusted(0, -200, 0, 400)
        for pfad, e in self._nach_pfad.items():
            if self.gitter.visualItemRect(e).intersects(sicht) and not e.data(PFAD + 1):
                bild = miniaturen().hole(pfad)
                if bild is not None:
                    self._miniatur(pfad, bild)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._takt.start()

    def _miniatur(self, pfad, bild):
        e = self._nach_pfad.get(pfad)
        if e is not None:
            e.setIcon(_mini_icon(bild, 148, 112))
            e.setData(PFAD + 1, True)

    # ------------------------------------------------ Auswahl

    def auswahl(self) -> list[Path]:
        zeilen = sorted(self.gitter.selectedItems(), key=self.gitter.row)
        return [Path(e.data(PFAD)) for e in zeilen if e.data(PFAD) in self._nach_pfad]

    def alle(self) -> list[Path]:
        return [Path(p) for p in self._nach_pfad]

    def _stand(self):
        n = len(self.auswahl())
        for b in (self.b_gross, self.b_bearbeiten):
            b.setEnabled(n == 1)
        self.b_mehr.setEnabled(n > 0)
        self.b_weg.setEnabled(n > 0)
        self.b_schau.setEnabled(bool(self._nach_pfad))

    def _doppelt(self, e):
        p = Path(e.data(PFAD))
        if p.is_dir():
            self.oeffne(p)
        else:
            self._gross()

    def _gross(self):
        wahl = self.auswahl()
        if wahl:
            self._zeige(self.alle(), self.alle().index(wahl[0]), 0)

    def _bearbeiten(self):
        self.bearbeiten.emit(self.auswahl()[0])

    def _diashow(self):
        wahl = self.auswahl()
        bilder = wahl if len(wahl) > 1 else self.alle()
        start = bilder.index(wahl[0]) if len(wahl) == 1 else 0
        if self.misch.isChecked():
            bilder, start = random.sample(bilder, len(bilder)), 0
        self._zeige(bilder, start, self.tempo.currentData())

    def _zeige(self, bilder, start, sekunden):
        self.schau = Vollbild(bilder, start, sekunden)
        self.schau.bearbeiten.connect(self.bearbeiten)
        self.schau.showFullScreen()

    def _papierkorb(self):
        wahl = self.auswahl()
        was = f"„{wahl[0].name}“" if len(wahl) == 1 else f"{len(wahl)} Fotos"
        if not frage(self, "In den Papierkorb legen?", f"{was} kannst du aus dem Papierkorb zurückholen.",
                     "In den Papierkorb"):
            return
        fehler = [p.name for p in wahl if not QFile.moveToTrash(str(p))]
        self.oeffne(self.ordner)
        if fehler:
            melde_fehler(self, "Diese Fotos ließen sich nicht verschieben: " + ", ".join(fehler[:8]))


class Vollbild(QWidget):
    """Ein Foto auf dem ganzen Bildschirm; mit ``sekunden`` > 0 als Diashow."""

    bearbeiten = Signal(object)

    def __init__(self, bilder, start=0, sekunden=0):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Papascape")
        self.setMouseTracking(True)
        self.bilder, self.stelle, self.sekunden = bilder, start, sekunden or 5
        self.laeuft = sekunden > 0
        self.jetzt: QImage | None = None
        self.vorher: QImage | None = None
        self.fehler = ""
        self._speicher: dict[int, object] = {}
        self._unterwegs: set[int] = set()
        self.blende = QVariantAnimation(self)
        self.blende.setDuration(700)
        self.blende.setStartValue(0.0)
        self.blende.setEndValue(1.0)
        self.blende.valueChanged.connect(lambda _: self.update())
        self.uhr = QTimer(self, singleShot=True)
        self.uhr.timeout.connect(lambda: self.gehe(1, True))

        self.leiste = QWidget(self)
        self.leiste.setObjectName("schau")
        self.leiste.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.leiste.setStyleSheet("#schau{background:rgba(32,41,47,225);border-radius:12px}"
                                  "QLabel{color:white}QToolButton#flach:hover{background:rgba(255,255,255,40)}")
        z = QHBoxLayout(self.leiste)
        z.setContentsMargins(12, 6, 12, 6)
        z.addWidget(self._knopf("chevron-left", "Vorheriges Foto (Pfeil links)", lambda: self.gehe(-1)))
        self.b_lauf = self._knopf("play", "Abspielen oder anhalten (Leertaste)", self.umschalten)
        z.addWidget(self.b_lauf)
        z.addWidget(self._knopf("chevron-right", "Nächstes Foto (Pfeil rechts)", lambda: self.gehe(1)))
        self.name = text("")
        self.name.setObjectName("")
        self.name.setWordWrap(False)
        z.addWidget(self.name)
        z.addWidget(self._knopf("pencil", "Dieses Foto bearbeiten", self._bearbeite))
        z.addWidget(self._knopf("x", "Schließen (Esc)", self.close))
        self.ruhe = QTimer(self, singleShot=True, interval=2600)
        self.ruhe.timeout.connect(self._verstecken)
        self._lauf_zeigen()
        self.lade(self.stelle)
        self.ruhe.start()

    def _knopf(self, bild, tipp, klick):
        k = flachknopf("", bild, klick, tipp)
        k.setIcon(stil.symbol(bild, "#FFFFFF"))
        k.setIconSize(QSize(26, 26))
        k.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return k

    def _lauf_zeigen(self):
        self.b_lauf.setIcon(stil.symbol("pause" if self.laeuft else "play", "#FFFFFF"))

    # ------------------------------------------------ Bilder

    def lade(self, i):
        if i in self._speicher:
            if i == self.stelle:
                self._zeigen()
            return
        if i in self._unterwegs:
            return
        self._unterwegs.add(i)
        schirm = self.screen().size() * self.screen().devicePixelRatio()
        kante = max(schirm.width(), schirm.height())
        pfad = self.bilder[i]
        auftrag = Aufgabe(lambda: qbild(dateien.lade_bild(pfad, kante)))
        auftrag.signale.fertig.connect(lambda b: self._da(i, b))
        auftrag.signale.fehler.connect(lambda f: self._da(i, f))
        auftrag.start()

    def _da(self, i, wert):
        try:
            self._unterwegs.discard(i)
            self._speicher[i] = wert
            if i == self.stelle:
                self._zeigen()
        except RuntimeError:
            pass  # Fenster wurde inzwischen geschlossen

    def _zeigen(self):
        wert = self._speicher[self.stelle]
        self.vorher = self.jetzt
        self.fehler = wert if isinstance(wert, str) else ""
        self.jetzt = None if self.fehler else wert
        self.name.setText(f"{self.bilder[self.stelle].name}   {self.stelle + 1} von {len(self.bilder)}")
        self._anordnen()
        self.blende.stop()
        if self.laeuft and self.vorher is not None:
            self.blende.start()
        else:
            self.vorher = None
        self.update()
        n = len(self.bilder)
        nah = {self.stelle, (self.stelle + 1) % n, (self.stelle - 1) % n}
        self._speicher = {i: b for i, b in self._speicher.items() if i in nah}
        self.lade((self.stelle + 1) % n)
        if self.laeuft:
            self.uhr.start(self.sekunden * 1000)

    def gehe(self, richtung, von_uhr=False):
        if len(self.bilder) < 2:
            return
        self.stelle = (self.stelle + richtung) % len(self.bilder)
        self.uhr.stop()
        self.lade(self.stelle)

    def umschalten(self):
        self.laeuft = not self.laeuft
        self._lauf_zeigen()
        if self.laeuft:
            self.uhr.start(self.sekunden * 1000)
        else:
            self.uhr.stop()

    def _bearbeite(self):
        self.bearbeiten.emit(self.bilder[self.stelle])
        self.close()

    # ------------------------------------------------ Darstellung

    def _anordnen(self):
        self.leiste.adjustSize()
        self.leiste.move((self.width() - self.leiste.width()) // 2, self.height() - self.leiste.height() - 28)

    def resizeEvent(self, _):
        self._anordnen()

    def paintEvent(self, _):
        m = QPainter(self)
        m.fillRect(self.rect(), QColor("#101417"))
        m.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        t = self.blende.currentValue() if self.blende.state() == QVariantAnimation.State.Running else 1.0
        if self.vorher is not None and t < 1:
            m.setOpacity(1 - t)
            self._male(m, self.vorher)
        m.setOpacity(t if self.vorher is not None else 1)
        if self.jetzt is not None:
            self._male(m, self.jetzt)
        elif self.fehler:
            m.setOpacity(1)
            m.setPen(QColor("white"))
            m.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.fehler)

    def _male(self, m, bild):
        f = min(self.width() / bild.width(), self.height() / bild.height(), 2.0)
        b, h = bild.width() * f, bild.height() * f
        m.drawImage(QRectF((self.width() - b) / 2, (self.height() - h) / 2, b, h), bild)

    def _verstecken(self):
        if not self.leiste.underMouse():
            self.leiste.hide()
            self.setCursor(Qt.CursorShape.BlankCursor)

    def mouseMoveEvent(self, _):
        self.unsetCursor()
        self.leiste.show()
        self.ruhe.start()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.gehe(1 if e.position().x() > self.width() / 3 else -1)

    def keyPressEvent(self, e):
        T = Qt.Key
        if e.key() in (T.Key_Escape, T.Key_Q, T.Key_F11):
            self.close()
        elif e.key() in (T.Key_Right, T.Key_Down, T.Key_PageDown):
            self.gehe(1)
        elif e.key() in (T.Key_Left, T.Key_Up, T.Key_PageUp, T.Key_Backspace):
            self.gehe(-1)
        elif e.key() == T.Key_Space:
            self.umschalten()

    def closeEvent(self, e):
        self.uhr.stop()
        self.ruhe.stop()
        super().closeEvent(e)
