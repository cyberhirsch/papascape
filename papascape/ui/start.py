"""Startseite mit allen Aufgaben auf einen Blick."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .. import __version__
from . import stil
from .bausteine import flachknopf, text

GRUPPEN = [
    ("Ein Foto", stil.HAUPT, [
        ("bearbeiten", "pencil", "Foto bearbeiten", "Zuschneiden, Farben, Filter, Text, Retusche"),
        ("ansehen", "images", "Fotos ansehen", "Ordner durchblättern und Diashow abspielen"),
        ("teilen", "scissors", "Bild zerteilen", "Ein Bild in gleiche Stücke schneiden"),
        ("drucken", "printer", "Drucken", "Einzeln oder mehrere auf ein Blatt"),
    ]),
    ("Mehrere Fotos", stil.BLATT, [
        ("collage", "layout-grid", "Collage", "Fotos schön auf einer Fläche anordnen"),
        ("anfuegen", "columns-3", "Aneinanderfügen", "Bilder neben- oder untereinander setzen"),
        ("gif", "clapperboard", "GIF erstellen", "Aus Fotos wird ein kleiner Film"),
        ("stapel", "layers", "Viele auf einmal", "Alle Fotos gleich bearbeiten"),
    ]),
    ("Dateien", stil.BLAU, [
        ("umbenennen", "text-cursor-input", "Umbenennen", "Klare Namen für viele Fotos"),
        ("format", "file-output", "Format ändern", "JPG, PNG, WebP, TIFF oder BMP"),
        ("raw", "aperture", "RAW in JPG", "Kamera-Rohdaten umwandeln"),
    ]),
    ("Bildschirm", stil.VIOLETT, [
        ("bildschirmfoto", "monitor", "Bildschirmfoto", "Ganzer Bildschirm oder ein Ausschnitt"),
        ("farbe", "pipette", "Farbe aufnehmen", "Farbwert von irgendwo ablesen"),
    ]),
]


class Kachel(QPushButton):
    def __init__(self, bild, titel, erklaerung, farbe):
        super().__init__()
        self.setObjectName("kachel")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(200, 84)
        self.setAccessibleName(titel)
        self.setAccessibleDescription(erklaerung)
        z = QHBoxLayout(self)
        z.setContentsMargins(14, 10, 12, 10)
        z.setSpacing(14)
        marke = QLabel()
        marke.setFixedSize(46, 46)
        marke.setAlignment(Qt.AlignmentFlag.AlignCenter)
        marke.setStyleSheet(f"background:{farbe};border-radius:12px")
        marke.setPixmap(stil.symbol(bild, "#FFFFFF").pixmap(QSize(26, 26)))
        z.addWidget(marke)
        s = QVBoxLayout()
        s.setSpacing(1)
        s.addStretch()
        t, e = text(titel, "kacheltitel"), text(erklaerung, "kacheltext")
        t.setWordWrap(False)
        s.addWidget(t)
        s.addWidget(e)
        s.addStretch()
        z.addLayout(s, 1)
        for w in (marke, t, e):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


class Startseite(QWidget):
    gewaehlt = Signal(str)
    dateien_fallen = Signal(list)

    def __init__(self):
        super().__init__()
        self.setObjectName("seite")
        self.setAcceptDrops(True)
        innen = QWidget()
        a = QVBoxLayout(innen)
        a.setContentsMargins(40, 26, 40, 26)
        a.setSpacing(10)
        kopf = QHBoxLayout()
        kopf.setSpacing(16)
        logo = QLabel()
        logo.setPixmap(stil.programmbild(68))
        kopf.addWidget(logo)
        worte = QVBoxLayout()
        worte.setSpacing(0)
        marke = text("Papascape", "marke")
        marke.setWordWrap(False)
        worte.addWidget(marke)
        worte.addWidget(text("Was möchtest du machen? Du kannst auch ein Foto hierher ziehen."))
        kopf.addLayout(worte, 1)
        self.info = flachknopf("Hilfe", "circle-help", lambda: self.gewaehlt.emit("hilfe"))
        kopf.addWidget(self.info, alignment=Qt.AlignmentFlag.AlignTop)
        a.addLayout(kopf)
        self.kacheln = {}
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(10)
        for i in range(4):
            g.setColumnStretch(i, 1)
        for zeile, (name, farbe, eintraege) in enumerate(GRUPPEN):
            ueberschrift = text(name, "gruppe")
            ueberschrift.setContentsMargins(0, 10, 0, 0)
            g.addWidget(ueberschrift, zeile * 2, 0, 1, 4)
            for i, (schluessel, bild, titel, erklaerung) in enumerate(eintraege):
                k = Kachel(bild, titel, erklaerung, farbe)
                k.clicked.connect(lambda _=False, s=schluessel: self.gewaehlt.emit(s))
                self.kacheln[schluessel] = k
                g.addWidget(k, zeile * 2 + 1, i)
        a.addLayout(g)
        a.addStretch()
        a.addWidget(text(f"Version {__version__}"))
        rolle = QScrollArea()
        rolle.setWidgetResizable(True)
        rolle.setWidget(innen)
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        aussen.addWidget(rolle)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.dateien_fallen.emit([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
