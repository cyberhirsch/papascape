"""Die Bearbeitungsseite."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from ..kern import dateien, effekte, geometrie
from . import objekte, stil, werkzeuge
from .bausteine import (
    Aufgabe, Kopf, Wartezeiger, flachknopf, frage_speichern, knopf, melde_fehler, text, waehle_bild, waehle_ziel,
)
from .dokument import Dokument
from .leinwand import Leinwand
from .schnellleiste import Schnellleiste


class Editor(QWidget):
    zum_start = Signal()
    drucken = Signal(object)

    def __init__(self):
        super().__init__()
        self.setObjectName("seite")
        self.dok = Dokument()
        self.leinwand = Leinwand(self.dok)
        self.werkzeug = None
        self._laedt = None

        kopf = Kopf("")
        kopf.zum_start.connect(self.zum_start)
        z = kopf.zeile
        z.addWidget(flachknopf("Öffnen", "folder-open", self.oeffnen_dialog, "Foto öffnen (Strg+O)"))
        self.b_speichern = knopf("Speichern", "save", True, self.speichern, "Speichern (Strg+S)")
        z.addWidget(self.b_speichern)
        self.b_unter = flachknopf("Speichern unter", "file-output", self.speichern_unter, "Unter neuem Namen speichern")
        z.addWidget(self.b_unter)
        self.b_drucken = flachknopf("Drucken", "printer", lambda: self.drucken.emit(self.dok.ergebnis()))
        z.addWidget(self.b_drucken)
        z.addStretch()
        self.b_zurueck = flachknopf("Rückgängig", "undo-2", self.rueckgaengig)
        self.b_vor = flachknopf("Wiederholen", "redo-2", self.wiederholen)
        self.b_original = flachknopf("Vorher", "eye", tipp="Gedrückt halten, um das ursprüngliche Foto zu sehen")
        self.b_original.pressed.connect(lambda: self._original(True))
        self.b_original.released.connect(lambda: self._original(False))
        for w in (self.b_zurueck, self.b_vor, self.b_original):
            z.addWidget(w)

        leiste = QWidget()
        leiste.setObjectName("leiste")
        leiste.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        raster = QGridLayout(leiste)
        raster.setContentsMargins(8, 10, 8, 10)
        raster.setSpacing(4)
        self.stapel = QStackedWidget()
        self.stapel.setFixedWidth(300)
        self.gruppe = QButtonGroup(self)
        self.werkzeuge = []
        for i, klasse in enumerate(werkzeuge.ALLE):
            w = klasse(self)
            self.werkzeuge.append(w)
            self.stapel.addWidget(w.tafel)
            k = QToolButton()
            k.setObjectName("werkzeug")
            k.setText(w.name)
            k.setIcon(stil.symbol(w.symbol, stil.TEXT, stil.HAUPT_DUNKEL))
            k.setIconSize(QSize(26, 26))
            k.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            k.setFixedSize(92, 66)
            k.setCheckable(True)
            k.setToolTip(w.tipp)
            k.clicked.connect(lambda _=False, w=w: self.waehle_werkzeug(w))
            self.gruppe.addButton(k)
            w.knopf = k
            raster.addWidget(k, i // 2, i % 2)
        raster.setRowStretch(raster.rowCount(), 1)
        rolle = QScrollArea()
        rolle.setWidget(leiste)
        rolle.setWidgetResizable(True)
        rolle.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rolle.setFixedWidth(206)

        fuss = QWidget()
        fuss.setObjectName("fuss")
        fuss.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        fuss.setFixedHeight(46)
        f = QHBoxLayout(fuss)
        f.setContentsMargins(14, 0, 8, 0)
        self.info = QLabel("")
        self.info.setObjectName("hinweis")
        f.addWidget(self.info, 1)
        self.l_zoom = QLabel("100 %")
        self.l_zoom.setFixedWidth(52)
        self.l_zoom.setAlignment(Qt.AlignmentFlag.AlignCenter)
        f.addWidget(flachknopf("", "zoom-out", lambda: self.leinwand.setze_zoom(self.leinwand.zoom / 1.25), "Kleiner"))
        f.addWidget(self.l_zoom)
        f.addWidget(flachknopf("", "zoom-in", lambda: self.leinwand.setze_zoom(self.leinwand.zoom * 1.25), "Größer"))
        f.addWidget(flachknopf("Ganzes Bild", "maximize", self.leinwand.einpassen, "Ganzes Bild zeigen (Strg+0)"))

        self.leer = QWidget(self.leinwand)
        lz = QVBoxLayout(self.leer)
        lz.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t = text("Zieh ein Foto hierher oder öffne eines.", "leer")
        t.setWordWrap(False)
        lz.addWidget(t, alignment=Qt.AlignmentFlag.AlignCenter)
        lz.addWidget(knopf("Foto öffnen", "folder-open", True, self.oeffnen_dialog), alignment=Qt.AlignmentFlag.AlignCenter)

        mitte = QHBoxLayout()
        mitte.setContentsMargins(0, 0, 0, 0)
        mitte.setSpacing(0)
        mitte.addWidget(rolle)
        spalte = QVBoxLayout()
        spalte.setSpacing(0)
        spalte.addWidget(self.leinwand, 1)
        spalte.addWidget(fuss)
        oben = QHBoxLayout()
        oben.setSpacing(0)
        oben.addLayout(spalte, 1)
        oben.addWidget(self.stapel)
        self.schnell = Schnellleiste(self)
        rechts = QVBoxLayout()
        rechts.setSpacing(0)
        rechts.addLayout(oben, 1)
        rechts.addWidget(self.schnell)
        mitte.addLayout(rechts, 1)
        a = QVBoxLayout(self)
        a.setContentsMargins(0, 0, 0, 0)
        a.setSpacing(0)
        a.addWidget(kopf)
        a.addLayout(mitte, 1)

        self._meldezeit = QTimer(singleShot=True, interval=6000)
        self._meldezeit.timeout.connect(self._info)
        self.leinwand.zoom_neu.connect(lambda z: self.l_zoom.setText(f"{round(z * 100)} %"))
        self.leinwand.objekt_gewaehlt.connect(self._objekt)
        self.leinwand.objekt_doppelt.connect(self._doppelt)
        self.leinwand.dateien_fallen.connect(self._fallen)
        self.dok.verlauf_neu.connect(self._stand)
        self.dok.bild_neu.connect(self._bild_neu)
        for tasten, ziel in (("Ctrl+O", self.oeffnen_dialog), ("Ctrl+S", self.speichern),
                             ("Ctrl+Shift+S", self.speichern_unter), ("Ctrl+Z", self.rueckgaengig),
                             ("Ctrl+Y", self.wiederholen), ("Ctrl+Shift+Z", self.wiederholen),
                             ("Ctrl+0", self.leinwand.einpassen),
                             ("Ctrl++", lambda: self.leinwand.setze_zoom(self.leinwand.zoom * 1.25)),
                             ("Ctrl+-", lambda: self.leinwand.setze_zoom(self.leinwand.zoom / 1.25))):
            QShortcut(QKeySequence(tasten), self, ziel, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.waehle_werkzeug(next(w for w in self.werkzeuge if isinstance(w, werkzeuge.Licht)))
        self._stand()
        self._bild_neu()

    # ------------------------------------------------ Werkzeuge

    def waehle_werkzeug(self, w):
        if w is self.werkzeug:
            w.knopf.setChecked(True)
            return
        behalten = self.leinwand.gewaehlt
        if self.werkzeug is not None:
            self.werkzeug.aus()
        self.werkzeug = self.leinwand.werkzeug = w
        w.knopf.setChecked(True)
        self.stapel.setCurrentWidget(w.tafel)
        w.an()
        if behalten is not None and behalten in self.dok.objekte and self.werkzeug_fuer(behalten) is w:
            self.leinwand.waehle(behalten)
        elif isinstance(w, werkzeuge.PinselWerkzeug) or not w.objekte_greifbar:
            self.leinwand.waehle(None)
        self.leinwand.zeiger_neu()
        self.leinwand.update()

    def werkzeug_fuer(self, objekt):
        if isinstance(objekt, (objekte.Sprechblase, objekte.Sticker)):
            klasse = werkzeuge.StickerWerkzeug
        elif isinstance(objekt, objekte.Form):
            klasse = werkzeuge.Formen
        else:
            klasse = werkzeuge.Text
        return next(w for w in self.werkzeuge if isinstance(w, klasse))

    def _objekt(self, objekt):
        if objekt is not None:
            self.waehle_werkzeug(self.werkzeug_fuer(objekt))
        self.werkzeug.objekt_gewaehlt(objekt)

    def _doppelt(self, objekt):
        if isinstance(objekt, objekte.Textobjekt):
            feld = self.werkzeug_fuer(objekt).feld
            feld.setFocus()
            feld.selectAll()

    def automatisch(self):
        if not self.dok.offen():
            return
        with Wartezeiger():
            neu = effekte.automatisch(self.dok.bild, geometrie.einpassen(self.dok.bild, 800))
        self.dok.setze("Automatisch verbessern", neu)
        self.melde("Verbessert. Zum Vergleichen „Vorher“ gedrückt halten.")

    # ------------------------------------------------ Anzeige

    def melde(self, nachricht):
        self.info.setText(nachricht)
        self._meldezeit.start()

    def _info(self):
        if not self.dok.offen():
            self.info.setText("")
            return
        h, b = self.dok.bild.shape[:2]
        name = (self.dok.ziel or self.dok.pfad or Path("Neues Bild")).name
        self.info.setText(f"{name}    {b} × {h}" + ("    noch nicht gespeichert" if self.dok.veraendert() else ""))

    def _stand(self):
        offen = self.dok.offen()
        zurueck, vor = self.dok.kann_zurueck(), self.dok.kann_vor()
        self.b_zurueck.setEnabled(bool(zurueck))
        self.b_zurueck.setToolTip(f"„{zurueck}“ rückgängig machen (Strg+Z)" if zurueck else "Nichts rückgängig zu machen")
        self.b_vor.setEnabled(bool(vor))
        self.b_vor.setToolTip(f"„{vor}“ wiederholen (Strg+Y)" if vor else "Nichts zu wiederholen")
        for w in (self.b_speichern, self.b_unter, self.b_drucken, self.b_original):
            w.setEnabled(offen)
        if not self._meldezeit.isActive():
            self._info()

    def _bild_neu(self):
        offen = self.dok.offen()
        self.leer.setVisible(not offen)
        self.stapel.setEnabled(offen)
        self.schnell.setEnabled(offen)
        for w in self.werkzeuge:
            w.knopf.setEnabled(offen)
        if offen and self.werkzeug is not None:
            for w in self.werkzeuge:
                if w is self.werkzeug or isinstance(w, (werkzeuge.Malen, werkzeuge.Retusche)):
                    w.bild_neu()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, lambda: self.leer.setGeometry(self.leinwand.rect()))

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, lambda: self.leer.setGeometry(self.leinwand.rect()))

    def _original(self, an):
        self.leinwand.zeige_original = an
        self.leinwand._mip_quelle = None
        if self.leinwand.eingepasst:
            self.leinwand.einpassen()
        self.leinwand.update()

    # ------------------------------------------------ Verlauf

    def _abschliessen(self):
        """Offene Reglerwerte zählen als Änderung und werden zuerst übernommen."""
        if isinstance(self.werkzeug, werkzeuge.ReglerWerkzeug):
            self.werkzeug.uebernehmen()

    def rueckgaengig(self):
        w = self.werkzeug
        if isinstance(w, werkzeuge.ReglerWerkzeug) and not w.neutral():
            w.zuruecksetzen()
            return
        name = self.dok.rueckgaengig()
        if name:
            self.melde(f"Rückgängig: {name}")

    def wiederholen(self):
        name = self.dok.wiederholen()
        if name:
            self.melde(f"Wiederholt: {name}")

    # ------------------------------------------------ Dateien

    def darf_schliessen(self) -> bool:
        """Fragt bei ungespeicherten Änderungen nach. False heißt: hierbleiben."""
        offen = isinstance(self.werkzeug, werkzeuge.ReglerWerkzeug) and not self.werkzeug.neutral()
        if not self.dok.offen() or not (self.dok.veraendert() or offen):
            return True
        antwort = frage_speichern(self)
        if antwort == "speichern":
            return self.speichern()
        if antwort == "verwerfen" and offen:
            self.werkzeug.zuruecksetzen()
        return antwort == "verwerfen"

    def oeffnen_dialog(self):
        pfad = waehle_bild(self)
        if pfad:
            self.oeffne(pfad)

    def _fallen(self, pfade):
        bilder = [p for p in pfade if dateien.ist_bild(p)]
        if bilder:
            self.oeffne(bilder[0])
        elif pfade:
            melde_fehler(self, "Diese Datei ist kein Bild, das Papascape kennt.")

    def oeffne(self, pfad) -> bool:
        if not self.darf_schliessen():
            return False
        self.info.setText(f"„{Path(pfad).name}“ wird geöffnet …")
        self._meldezeit.stop()
        auftrag = Aufgabe(lambda: (dateien.lade_bild(pfad), dateien.lies_exif(pfad)))
        self._laedt = auftrag

        def fertig(wert):
            if self._laedt is auftrag:
                self._laedt = None
                self.setze_bild(wert[0], pfad, wert[1])

        def fehler(nachricht):
            if self._laedt is auftrag:
                self._laedt = None
                self._info()
                melde_fehler(self, nachricht)
        auftrag.signale.fertig.connect(fertig)
        auftrag.signale.fehler.connect(fehler)
        auftrag.start()
        return True

    def oeffne_feld(self, feld, name="Neues Bild") -> bool:
        """Öffnet ein fertiges Bild, z. B. eine Collage oder ein Bildschirmfoto."""
        if not self.darf_schliessen():
            return False
        self._laedt = None
        self.setze_bild(feld, None, None, ungespeichert=True)
        self._neuer_name = name
        return True

    _neuer_name = "Neues Bild"

    def setze_bild(self, feld, pfad, exif, ungespeichert=False):
        self.leinwand.waehle(None)
        self.leinwand.zeige_vorschau(None)
        self.leinwand.eingepasst = True
        self.dok.neu(feld, pfad, exif, ungespeichert)
        for w in self.werkzeuge:
            if isinstance(w, werkzeuge.ReglerWerkzeug):
                w.zuruecksetzen()
            elif isinstance(w, werkzeuge.Malen):
                w.grund = feld
        self.werkzeug.an()
        self._meldezeit.stop()
        self._info()

    def _vorschlag(self) -> Path:
        from .bausteine import bilderordner

        if self.dok.ziel:
            return self.dok.ziel
        if self.dok.pfad is None:
            return dateien.freier_name(Path(bilderordner()) / f"{self._neuer_name}.jpg")
        p = self.dok.pfad
        endung = p.suffix.lower() if p.suffix.lower() in {e for e, _ in dateien.FORMATE.values()} | {".jpeg"} else ".jpg"
        return dateien.freier_name(p.with_name(f"{p.stem}_bearbeitet{endung}"))

    def speichern(self) -> bool:
        self._abschliessen()
        return self._sichere(self.dok.ziel) if self.dok.ziel else self.speichern_unter()

    def speichern_unter(self) -> bool:
        if not self.dok.offen():
            return False
        self._abschliessen()
        ziel = waehle_ziel(self, self._vorschlag(), self.dok.pfad)
        return self._sichere(ziel) if ziel else False

    def _sichere(self, ziel) -> bool:
        try:
            with Wartezeiger():
                self.dok.speichern(ziel)
        except dateien.BildFehler as fehler:
            melde_fehler(self, str(fehler))
            return False
        self.melde(f"Gespeichert: {ziel}")
        return True
