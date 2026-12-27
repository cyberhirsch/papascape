"""Collage, Aneinanderfügen und Bild zerteilen."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QGridLayout, QToolButton, QWidget

from ..kern import dateien, geometrie, kombi
from . import stil
from .bausteine import (
    Aufgabe, Auswahl, BilderListe, Farbknopf, Regler, Wartezeiger, bilderordner, knopf, melde_fehler,
    text, waehle_bild, waehle_ziel,
)
from .seite import Bildflaeche, Fortschritt, Ordnerwahl, Seite


MITTE = (1.0, 0.5, 0.35)  # Gesichter sind meist im oberen Teil


class Bildspeicher:
    """Lädt Vorschaufassungen im Hintergrund und ruft danach ``fertig`` auf."""

    def __init__(self, kante, fertig):
        self.kante, self.fertig = kante, fertig
        self.bilder: dict[Path, np.ndarray] = {}
        self._unterwegs = set()

    def hole(self, pfade):
        for p in pfade:
            if p not in self.bilder and p not in self._unterwegs:
                self._unterwegs.add(p)
                a = Aufgabe(lambda p=p: dateien.lade_bild(p, self.kante))
                a.signale.fertig.connect(lambda b, p=p: self._da(p, b))
                a.signale.fehler.connect(lambda _, p=p: self._da(p, np.full((90, 120, 4), 220, np.uint8)))
                a.start()
        for p in set(self.bilder) - set(pfade):
            del self.bilder[p]
        return [self.bilder.get(p) for p in pfade]

    def _da(self, p, b):
        self._unterwegs.discard(p)
        self.bilder[p] = b
        self.fertig()


class KombiSeite(Seite):
    """Fotos rein, ein Bild raus: Vorschau, Speichern, Weiterbearbeiten."""

    leertext = ""
    dateiname = "Bild"

    def __init__(self):
        super().__init__()
        self.liste = BilderListe()
        self.liste.setFixedHeight(230)
        self.flaeche = self.neue_flaeche()
        self.links.addWidget(self.flaeche, 1)
        self.links.addWidget(self.liste)
        self.speicher = Bildspeicher(900, self.angestossen)
        self._takt = QTimer(self, singleShot=True, interval=30)
        self._takt.timeout.connect(self.vorschau)
        self.los = knopf("Speichern", "save", True, self.speichern)
        self.weiter = knopf("Weiter bearbeiten", "pencil", klick=self.weitergeben)
        self.fortschritt = Fortschritt(self.los)
        self.einstellungen()
        self.tafel.unten(self.fortschritt, self.los, self.weiter)
        self.liste.geaendert.connect(self.liste_neu)
        self.liste_neu()

    def neue_flaeche(self):
        return Bildflaeche(self.leertext)

    def einstellungen(self): ...
    def vorschau(self): ...

    def rechne(self):
        """Gibt eine Funktion ohne Argumente zurück, die das volle Bild baut."""
        raise NotImplementedError

    def liste_neu(self):
        hat = bool(self.liste.pfade())
        self.los.setEnabled(hat and not self.fortschritt.laeuft())
        self.weiter.setEnabled(hat)
        self.angestossen()

    def angestossen(self):
        self._takt.start()

    def setze_pfade(self, pfade):
        self.liste.setze_pfade(pfade)

    def beschaeftigt(self):
        return self.fortschritt.laeuft()

    def speichern(self):
        ziel = waehle_ziel(self, dateien.freier_name(Path(bilderordner()) / f"{self.dateiname}.jpg"))
        if ziel:
            bauen = self.rechne()
            self.fortschritt.starte(lambda melde: dateien.speichere_bild(bauen(), ziel), 1,
                                    lambda p: (f"Gespeichert: {p.name}", p.parent))

    def weitergeben(self):
        bauen = self.rechne()

        def fertig(feld):
            self.bearbeite_feld.emit(feld, self.dateiname)
            return "", None
        self.fortschritt.starte(lambda melde: bauen(), 1, fertig)


# ==================================================================== Collage

class CollageFlaeche(Bildflaeche):
    """Fotos in den Feldern verschieben, zoomen und per Ziehen tauschen."""

    tauschen = Signal(int, int)
    geaendert = Signal()

    def __init__(self, leertext):
        super().__init__(leertext)
        self.felder: list[tuple] = []   # Zellen in Bildpunkten der Vorschau
        self.lagen: list[list] = []     # Zoom, x, y je Foto
        self.groessen: list[tuple] = []
        self.aktiv = -1
        self.ziel = -1
        self._zug = None
        self.setMouseTracking(True)

    def _feldrecht(self, i) -> QRectF:
        r, f = self.bereich(), self.felder[i]
        s = r.width() / self.bild.width()
        return QRectF(r.x() + f[0] * s, r.y() + f[1] * s, f[2] * s, f[3] * s)

    def _bei(self, p) -> int:
        if self.bild is None:
            return -1
        return next((i for i in range(len(self.felder)) if self._feldrecht(i).contains(p)), -1)

    def mousePressEvent(self, e):
        i = self._bei(e.position())
        self.aktiv = i
        if i >= 0 and i < len(self.lagen):
            self._zug = (i, e.position(), list(self.lagen[i]))
        self.update()

    def mouseMoveEvent(self, e):
        if not self._zug:
            self.setCursor(Qt.CursorShape.OpenHandCursor if self._bei(e.position()) >= 0 else Qt.CursorShape.ArrowCursor)
            return
        i, start, alt = self._zug
        dort = self._bei(e.position())
        self.ziel = dort if dort not in (-1, i) else -1
        if self.ziel == -1 and self.groessen[i]:
            r = self._feldrecht(i)
            b, h = self.groessen[i]
            f = max(r.width() / b, r.height() / h) * alt[0]
            weg = e.position() - start
            for k, (rest, w) in enumerate(((b * f - r.width(), weg.x()), (h * f - r.height(), weg.y())), 1):
                if rest > 1:
                    self.lagen[i][k] = min(max(alt[k] - w / rest, 0), 1)
            self.geaendert.emit()
        self.update()

    def mouseReleaseEvent(self, _):
        if self._zug and self.ziel >= 0:
            i = self._zug[0]
            self.lagen[i] = self._zug[2]
            self.tauschen.emit(i, self.ziel)
            self.aktiv = self.ziel
        self._zug, self.ziel = None, -1
        self.update()

    def wheelEvent(self, e):
        i = self._bei(e.position())
        if 0 <= i < len(self.lagen):
            self.lagen[i][0] = min(max(self.lagen[i][0] * 1.0012 ** e.angleDelta().y(), 1), 6)
            self.aktiv = i
            self.geaendert.emit()

    def darueber(self, m, _):
        m.setBrush(Qt.BrushStyle.NoBrush)
        for i, farbe in ((self.aktiv, stil.BLAU), (self.ziel, stil.HAUPT)):
            if 0 <= i < len(self.felder):
                m.setPen(QPen(QColor(farbe), 3))
                m.drawRect(self._feldrecht(i))


class Collage(KombiSeite):
    titel = "Collage"
    leertext = "Füge unten Fotos hinzu.\nDie Collage entsteht von selbst."
    dateiname = "Collage"
    FORMATE = {"Quadrat": (1, 1), "Quer 3:2": (3, 2), "Hoch 2:3": (2, 3), "Quer 16:9": (16, 9), "Hoch 9:16": (9, 16),
               "A4 hoch": (210, 297)}

    def neue_flaeche(self):
        return CollageFlaeche(self.leertext)

    def einstellungen(self):
        self.vorlage = 0
        self._pfade = []
        self.format = Auswahl(self.FORMATE, 2, "Quer 3:2")
        self.abstand = Regler("Abstand", 0, 100, 20)
        self.rund = Regler("Runde Ecken", 0, 100, 0)
        self.farbe = Farbknopf("#FFFFFF")
        self.vorlagen = QWidget()
        self.vraster = QGridLayout(self.vorlagen)
        self.vraster.setContentsMargins(0, 0, 0, 0)
        self.vraster.setSpacing(6)
        self.groesse = Auswahl(["Mittel", "Groß", "Sehr groß"], 3, "Groß")
        self.tafel.dazu("Anordnung", self.vorlagen,
                        text("Zieh ein Foto, um den Ausschnitt zu verschieben. Zieh es auf ein anderes Feld, um beide "
                             "zu tauschen. Mit dem Mausrad zoomst du."),
                        "Form", self.format, self.abstand, self.rund, "Hintergrund", self.farbe,
                        "Größe beim Speichern", self.groesse)
        self.format.geaendert.connect(lambda _: self.angestossen())
        self.farbe.geaendert.connect(lambda _: self.angestossen())
        self.abstand.geaendert.connect(lambda _: self.angestossen())
        self.rund.geaendert.connect(lambda _: self.angestossen())
        self.flaeche.geaendert.connect(self.angestossen)
        self.flaeche.tauschen.connect(self._tauschen)

    def liste_neu(self):
        alt = dict(zip(map(str, self._pfade), self.flaeche.lagen))
        neu = self.liste.pfade()
        if len(neu) != len(self._pfade):
            self.vorlage = 0
        self.flaeche.lagen = [alt.get(str(p), list(MITTE)) for p in neu]
        # doppelte Fotos dürfen sich keine Lage teilen
        self.flaeche.lagen = [list(l) for l in self.flaeche.lagen]
        self.flaeche.aktiv = -1
        anders = len(neu) != len(self._pfade)
        self._pfade = neu
        if anders or not self.vraster.count():
            self._vorlagen_zeigen()
        super().liste_neu()

    def _vorlagen_zeigen(self):
        while self.vraster.count():
            self.vraster.takeAt(0).widget().deleteLater()
        for i, felder in enumerate(kombi.vorlagen_fuer(max(1, len(self._pfade)))):
            pix = QPixmap(96, 72)
            pix.fill(Qt.GlobalColor.transparent)
            m = QPainter(pix)
            for x, y, b, h in felder:
                m.fillRect(QRectF(x * 92 + 4, y * 68 + 4, b * 92 - 4, h * 68 - 4), QColor(stil.BLATT))
            m.end()
            k = QToolButton()
            k.setObjectName("probe")
            k.setIcon(QIcon(pix))
            k.setIconSize(QSize(48, 36))
            k.setCheckable(True)
            k.setAutoExclusive(True)
            k.setChecked(i == self.vorlage)
            k.setAccessibleName(f"Anordnung {i + 1}")
            k.clicked.connect(lambda _=False, i=i: self._vorlage(i))
            self.vraster.addWidget(k, i // 4, i % 4)

    def _vorlage(self, i):
        self.vorlage = i
        self.angestossen()

    def _tauschen(self, a, b):
        pfade = self.liste.pfade()
        if b >= len(pfade):
            return
        pfade[a], pfade[b] = pfade[b], pfade[a]
        lagen = self.flaeche.lagen
        lagen[a], lagen[b] = list(MITTE), list(MITTE)
        self._pfade = []
        gemerkt, vorlage = [list(l) for l in lagen], self.vorlage
        self.liste.setze_pfade(pfade)
        self.flaeche.lagen, self.vorlage = gemerkt, vorlage
        self._vorlagen_zeigen()
        self.angestossen()

    def masse(self, lang):
        x, y = self.FORMATE[self.format.wert()]
        f = lang / max(x, y)
        return round(x * f), round(y * f)

    def _werte(self, lang):
        b, h = self.masse(lang)
        felder = kombi.vorlagen_fuer(max(1, len(self._pfade)))[self.vorlage]
        return (felder, b, h, round(self.abstand.wert() * lang / 2000), self.farbe.rgb(),
                round(self.rund.wert() * lang / 1200), [tuple(l) for l in self.flaeche.lagen])

    def vorschau(self):
        if not self._pfade:
            self.flaeche.felder = []
            self.flaeche.setze(None)
            return
        bilder = self.speicher.hole(self._pfade)
        w = self._werte(1100)
        self.flaeche.felder = kombi.zellen(w[0], w[1], w[2], w[3])
        self.flaeche.groessen = [(b.shape[1], b.shape[0]) if b is not None else None for b in bilder]
        self.flaeche.setze(kombi.collage(bilder, *w))

    def rechne(self):
        lang = {"Mittel": 2000, "Groß": 3600, "Sehr groß": 6000}[self.groesse.wert()]
        pfade, w = list(self._pfade), self._werte(lang)
        felder, b, h, abstand, farbe, radius, lagen = w

        def bauen():
            # jedes Foto nur so groß behalten, wie sein Feld es braucht
            bilder = []
            for pfad, (_, _, zb, zh), lage in zip(pfade, kombi.zellen(felder, b, h, abstand), lagen):
                bild = dateien.lade_bild(pfad)
                f = max(zb / bild.shape[1], zh / bild.shape[0]) * lage[0]
                bilder.append(geometrie.einpassen(bild, max(1, round(max(bild.shape[:2]) * min(1, f * 1.05)))))
            return kombi.collage(bilder, *w)
        return bauen


class Aneinander(KombiSeite):
    titel = "Bilder aneinanderfügen"
    leertext = "Füge unten mindestens zwei Fotos hinzu."
    dateiname = "Zusammen"

    def einstellungen(self):
        self.art = Auswahl(["Nebeneinander", "Untereinander", "Im Raster"], 1)
        self.spalten = Regler("Spalten", 1, 10, 2)
        self.angleichen = Auswahl(["Gleich groß", "Originalgröße"], 2)
        self.abstand = Regler("Abstand", 0, 100, 0)
        self.farbe = Farbknopf("#FFFFFF")
        self.grenze = Auswahl(["Volle Größe", "Verkleinert"], 2)
        self.tafel.dazu("Anordnung", self.art, self.spalten, "Fotogröße", self.angleichen, self.abstand,
                        "Hintergrund", self.farbe, "Ergebnis", self.grenze,
                        text("„Verkleinert“ macht die längste Seite höchstens 4000 Bildpunkte groß."))
        self.spalten.hide()
        self.art.geaendert.connect(lambda a: (self.spalten.setVisible(a == "Im Raster"), self.angestossen()))
        for w in (self.spalten, self.angleichen, self.abstand, self.farbe):
            w.geaendert.connect(lambda _: self.angestossen())

    def _werte(self, bilder):
        bezug = max((max(b.shape[:2]) for b in bilder), default=0)
        art = {"Nebeneinander": "nebeneinander", "Untereinander": "untereinander", "Im Raster": "raster"}[self.art.wert()]
        return {"art": art, "spalten": self.spalten.wert(), "angleichen": self.angleichen.wert() == "Gleich groß",
                "abstand": round(self.abstand.wert() * bezug / 1000), "farbe": self.farbe.rgb()}

    def vorschau(self):
        pfade = self.liste.pfade()
        bilder = self.speicher.hole(pfade)
        if not pfade or any(b is None for b in bilder):
            self.flaeche.setze(None)
            return
        # viele Fotos: kleiner rechnen, das Verhältnis bleibt gleich
        bilder = [geometrie.einpassen(b, 900 if len(bilder) < 7 else 360) for b in bilder]
        try:
            self.flaeche.setze(kombi.aneinander(bilder, **self._werte(bilder)))
        except dateien.BildFehler:
            self.flaeche.setze(None)

    def rechne(self):
        pfade, klein = self.liste.pfade(), self.grenze.wert() == "Verkleinert"
        einstellung = self._werte([])
        staerke = self.abstand.wert()

        def bauen():
            bilder = [dateien.lade_bild(p) for p in pfade]
            einstellung["abstand"] = round(staerke * max(max(b.shape[:2]) for b in bilder) / 1000)
            fertig = kombi.aneinander(bilder, **einstellung)
            return geometrie.einpassen(fertig, 4000) if klein else fertig
        return bauen


# ==================================================================== Zerteilen

class TeileFlaeche(Bildflaeche):
    zeilen = spalten = 3
    datei = Signal(str)

    def __init__(self, leertext):
        super().__init__(leertext)
        self.setAcceptDrops(True)

    def darueber(self, m, r):
        for farbe, breite in ((QColor(0, 0, 0, 140), 4), (QColor("white"), 2)):
            m.setPen(QPen(farbe, breite))
            for i in range(1, self.spalten):
                x = r.x() + r.width() * i / self.spalten
                m.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            for i in range(1, self.zeilen):
                y = r.y() + r.height() * i / self.zeilen
                m.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        pfade = [u.toLocalFile() for u in e.mimeData().urls() if dateien.ist_bild(u.toLocalFile())]
        if pfade:
            self.datei.emit(pfade[0])


class Teilen(Seite):
    titel = "Bild zerteilen"

    def __init__(self):
        super().__init__()
        self.pfad = self.bild = None
        self.flaeche = TeileFlaeche("Zieh ein Foto hierher oder klick auf „Foto öffnen“.")
        self.flaeche.datei.connect(self.oeffne)
        self.links.addWidget(knopf("Foto öffnen", "folder-open", True, self._waehlen),
                             alignment=Qt.AlignmentFlag.AlignLeft)
        self.links.addWidget(self.flaeche, 1)
        self.spalten, self.zeilen = Regler("Spalten", 1, 20, 3), Regler("Zeilen", 1, 20, 3)
        self.info = text("")
        self.format = Auswahl(["Wie Original", "JPG", "PNG"], 3)
        self.ziel = Ordnerwahl("Teile")
        self.los = knopf("Zerteilen", "scissors", True, self.starten)
        self.fortschritt = Fortschritt(self.los)
        self.tafel.dazu("In wie viele Stücke?", self.spalten, self.zeilen, self.info, "Format", self.format,
                        "Speichern", self.ziel)
        self.tafel.unten(self.fortschritt, self.los)
        self.spalten.geaendert.connect(lambda _: self._neu())
        self.zeilen.geaendert.connect(lambda _: self._neu())
        self._neu()

    def setze_pfade(self, pfade):
        if pfade:
            self.oeffne(pfade[0])

    def beschaeftigt(self):
        return self.fortschritt.laeuft()

    def _waehlen(self):
        p = waehle_bild(self)
        if p:
            self.oeffne(p)

    def oeffne(self, pfad):
        try:
            with Wartezeiger():
                self.bild = dateien.lade_bild(pfad)
        except dateien.BildFehler as f:
            melde_fehler(self, str(f))
            return
        self.pfad = Path(pfad)
        self.flaeche.setze(geometrie.einpassen(self.bild, 1600))
        self._neu()

    def _neu(self):
        z, s = self.zeilen.wert(), self.spalten.wert()
        self.flaeche.zeilen, self.flaeche.spalten = z, s
        self.flaeche.update()
        self.los.setEnabled(self.bild is not None and z * s > 1)
        if self.bild is None:
            self.info.setText(f"Ergibt {z * s} Bilder.")
        else:
            h, b = self.bild.shape[:2]
            self.info.setText(f"Ergibt {z * s} Bilder, jedes etwa {b // s} × {h // z} Bildpunkte.")

    def starten(self):
        bild, pfad, z, s = self.bild, self.pfad, self.zeilen.wert(), self.spalten.wert()
        endung = {"JPG": ".jpg", "PNG": ".png"}.get(self.format.wert(), pfad.suffix.lower())
        if endung not in dateien.PILLOW_NAMEN or endung == ".gif":
            endung = ".jpg"
        ordner = self.ziel.fuer(pfad)

        def rechne(melde):
            n = 0
            for zeile, spalte, stueck in kombi.teile(bild, z, s):
                dateien.speichere_bild(stueck, dateien.freier_name(ordner / f"{pfad.stem}_{zeile}-{spalte}{endung}"), 95)
                n += 1
                if not melde(n, None):
                    break
            return n
        self.fortschritt.starte(rechne, z * s, lambda n: (f"{n} Bilder gespeichert.", ordner))
