"""Leiste unter dem Foto: die häufigsten Aufgaben mit einem Klick.

Der Pfeil neben einem Knopf öffnet die Auswahl, der Knopf selbst nimmt die mittlere Stärke
oder öffnet das passende Werkzeug.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSettings, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QScrollArea, QSizePolicy, QSlider, QToolButton,
    QVBoxLayout, QWidget,
)

from ..kern import effekte
from . import stil, werkzeuge
from .bausteine import Wartezeiger, knopf

STUFEN = ("Schwach", "Mittel", "Stark")
KEIN_RAHMEN = "kein Rahmen"


def _farbsymbol(links, rechts, schraeg=False) -> QIcon:
    pix = QPixmap(44, 44)
    pix.fill(Qt.GlobalColor.transparent)
    m = QPainter(pix)
    m.setRenderHint(QPainter.RenderHint.Antialiasing)
    form = QPainterPath()
    form.addRoundedRect(QRectF(3, 3, 38, 38), 8, 8)
    m.setClipPath(form)
    if schraeg:
        m.fillRect(pix.rect(), QColor(links))
        ecke = QPainterPath()
        ecke.moveTo(44, 0)
        ecke.lineTo(44, 44)
        ecke.lineTo(0, 44)
        ecke.closeSubpath()
        m.fillPath(ecke, QColor(rechts))
    else:
        verlauf = QLinearGradient(0, 0, 44, 44)
        verlauf.setColorAt(0, QColor(links))
        verlauf.setColorAt(1, QColor(rechts))
        m.fillRect(pix.rect(), verlauf)
    m.setClipping(False)
    m.setPen(QColor(stil.LEISE))
    m.drawPath(form)
    m.end()
    return QIcon(pix)


def _negativsymbol() -> QIcon:
    pix = _farbsymbol("#20292F", "#20292F").pixmap(44, 44)
    m = QPainter(pix)
    m.setRenderHint(QPainter.RenderHint.Antialiasing)
    m.setPen(Qt.PenStyle.NoPen)
    m.setBrush(QColor("white"))
    m.drawPie(QRectF(10, 10, 24, 24), 45 * 16, 180 * 16)
    m.end()
    return QIcon(pix)


class Schnellleiste(QScrollArea):
    def __init__(self, editor):
        super().__init__()
        self.ed = editor
        self.rahmen = self._werkzeug(werkzeuge.Rahmen)
        self.setObjectName("schnellleiste")
        self.setWidgetResizable(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        innen = QWidget()
        z = QHBoxLayout(innen)
        z.setContentsMargins(12, 8, 12, 8)
        z.setSpacing(12)
        z.addWidget(self._rahmenteil())
        strich = QFrame()
        strich.setFixedWidth(1)
        strich.setStyleSheet(f"background: {stil.LINIE};")
        z.addWidget(strich)
        z.addWidget(self._bildteil())
        z.addStretch()
        self.setWidget(innen)
        # Platz für die Querleiste, falls das Fenster schmal ist
        self.setFixedHeight(innen.sizeHint().height() + 12)
        self.rahmen.beobachter = self.stand
        self._favoriten = [n for n in str(QSettings().value("lieblingsrahmen", "")).split("|")
                           if n in self.rahmen.eintraege]
        self._liste_neu()
        self.stand()

    def _werkzeug(self, klasse):
        return next(w for w in self.ed.werkzeuge if type(w) is klasse)

    # ------------------------------------------------ Aufbau

    def _rahmenteil(self):
        w = QWidget()
        w.setFixedWidth(272)
        a = QVBoxLayout(w)
        a.setContentsMargins(0, 0, 0, 0)
        a.setSpacing(6)
        self.b_fest = self._knopf("Foto + Rahmen", self.rahmen.uebernehmen, "Den gewählten Rahmen fest ans Foto setzen")
        self.breite = QSlider(Qt.Orientation.Horizontal)
        vorlage = self.rahmen.regler["breite"]
        self.breite.setRange(vorlage.schieber.minimum(), vorlage.schieber.maximum())
        self.breite.setAccessibleName("Rahmenbreite")
        self.breite.setToolTip("Rahmenbreite")
        self.breite.valueChanged.connect(vorlage.setze)
        self.prozent = QLabel()
        self.prozent.setFixedWidth(38)
        self.prozent.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        oben = QHBoxLayout()
        oben.setSpacing(6)
        for e in (self.b_fest, self.breite, self.prozent):
            oben.addWidget(e)
        self.liste = QComboBox()
        self.liste.setAccessibleName("Rahmen")
        self.liste.activated.connect(lambda _: self.setze_rahmen(self.liste.currentData()))
        self.stern = self._symbolknopf(stil.symbol("star"), self._favorit, "")
        mitte = QHBoxLayout()
        mitte.setSpacing(6)
        mitte.addWidget(self.liste, 1)
        mitte.addWidget(self.stern)
        unten = QHBoxLayout()
        unten.setSpacing(6)
        for name, art, farbe, tipp in (
                ("Rund", "Runde Ecken", None, "Ecken abrunden"),
                ("Grenzen", "Einfacher Rand", "#FFFFFF", "Weißen Rand um das Foto legen"),
                ("Rahmenlinie", "Rahmenlinie", "#20292F", "Dünne Linie um das Foto ziehen")):
            unten.addWidget(self._knopf(name, lambda a=art, f=farbe: self.setze_rahmen(a, f), tipp))
        a.addLayout(oben)
        a.addLayout(mitte)
        a.addLayout(unten)
        a.addStretch()
        return w

    def _bildteil(self):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(6)
        farben = QHBoxLayout()
        farben.setSpacing(2)
        for icon, name, rechne in (
                (_farbsymbol("#E8C9A0", "#5A3416"), "Sepia", effekte.sepia),
                (_farbsymbol("#F2F2F2", "#4A4A4A"), "Graustufen", effekte.sw),
                (_farbsymbol("#FFFFFF", "#000000", True), "Nur Schwarz und Weiß", effekte.schwelle),
                (_negativsymbol(), "Negativ", lambda b: effekte.filter_anwenden(b, "Negativ"))):
            farben.addWidget(self._symbolknopf(icon, lambda n=name, r=rechne: self.wende_an(n, r), name))
        farben.addStretch()
        drehen = QHBoxLayout()
        drehen.setSpacing(2)
        for bild, tipp, ziel in (
                ("refresh-cw", "Frei drehen und gerade ausrichten", lambda: self._oeffne(werkzeuge.Drehen)),
                ("rotate-ccw", "Nach links drehen", lambda: self._drehe("links")),
                ("rotate-cw", "Nach rechts drehen", lambda: self._drehe("rechts")),
                ("flip-vertical-2", "Links und rechts tauschen", lambda: self._drehe("waagerecht")),
                ("flip-horizontal-2", "Oben und unten tauschen", lambda: self._drehe("senkrecht"))):
            drehen.addWidget(self._symbolknopf(stil.symbol(bild), ziel, tipp))
        drehen.addStretch()
        g.addLayout(farben, 0, 0)
        g.addLayout(drehen, 1, 0)

        groesse = self._werkzeug(werkzeuge.Groesse)
        g.addWidget(self._menueknopf("Größe ändern", lambda: self._oeffne(werkzeuge.Groesse), [
            *((n, lambda k=k: self._groesse(k)) for n, k in groesse.VORGABEN.items()),
            ("Halb so groß", lambda: self._groesse(0)), None,
            ("Eigene Größe …", lambda: self._oeffne(werkzeuge.Groesse))]), 2, 0)

        def licht(name, **werte):
            return name, lambda: self.wende_an(name, lambda b: effekte.licht(b, **werte))

        def farbe(name, **werte):
            return name, lambda: self.wende_an(name, lambda b: effekte.farbe(b, **werte))
        g.addWidget(self._menueknopf("Helligkeit, Farbe", lambda: self._oeffne(werkzeuge.Licht), [
            licht("Heller", helligkeit=20), licht("Dunkler", helligkeit=-20),
            licht("Mehr Kontrast", kontrast=25), licht("Weniger Kontrast", kontrast=-25), None,
            farbe("Kräftigere Farben", saettigung=25), farbe("Blassere Farben", saettigung=-25),
            farbe("Wärmer", waerme=20), farbe("Kühler", waerme=-20), None,
            ("Licht genau einstellen …", lambda: self._oeffne(werkzeuge.Licht)),
            ("Farbe genau einstellen …", lambda: self._oeffne(werkzeuge.Farbe))]), 3, 0)

        g.addWidget(self._stufenknopf("Auto Level", effekte.auto_level, (40, 70, 100),
                                      "Helligkeit und Farbstich automatisch ausgleichen"), 0, 1)
        g.addWidget(self._stufenknopf("Auto Kontrast", effekte.auto_kontrast, (40, 70, 100),
                                      "Kontrast automatisch verbessern, Farben bleiben gleich"), 1, 1)
        g.addWidget(self._stufenknopf("Schärfen", effekte.schaerfe, (20, 40, 70), "Foto schärfer machen"), 2, 1)
        g.addWidget(self._menueknopf("Filter", lambda: self._oeffne(werkzeuge.Filter), [
            (n, lambda n=n: self.wende_an(n, lambda b: effekte.filter_anwenden(b, n))) for n in effekte.FILTER]), 3, 1)
        g.addWidget(self._stufenknopf("Weichzeichnen", lambda b, s: effekte.schaerfe(b, -s), (20, 35, 60),
                                      "Foto weicher machen"), 1, 2)
        g.addWidget(self._stufenknopf("Gegenlicht", lambda b, s: effekte.licht(b, gegenlicht=s), (25, 50, 80),
                                      "Dunkle Stellen aufhellen"), 2, 2)
        for s in range(3):
            g.setColumnStretch(s, 1)
        return w

    @staticmethod
    def _knopf(name, klick, tipp):
        k = knopf(name, klick=klick, tipp=tipp)
        k.setObjectName("schnell")
        return k

    @staticmethod
    def _symbolknopf(icon, klick, tipp):
        k = QToolButton()
        k.setObjectName("schnellsymbol")
        k.setIcon(icon)
        k.setIconSize(QSize(20, 20))
        k.setToolTip(tipp)
        k.setAccessibleName(tipp)
        k.clicked.connect(lambda *_: klick())
        return k

    def _menueknopf(self, name, klick, eintraege, tipp=None):
        k = QToolButton()
        k.setObjectName("schnell")
        k.setText(name)
        k.setToolTip(tipp or name)
        k.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        k.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        k.clicked.connect(lambda *_: klick())
        menue = QMenu(k)
        for e in eintraege:
            if e is None:
                menue.addSeparator()
            else:
                menue.addAction(e[0]).triggered.connect(lambda _=False, ziel=e[1]: ziel())
        k.setMenu(menue)
        return k

    def _stufenknopf(self, name, rechne, staerken, tipp):
        def los(staerke):
            self.wende_an(name, lambda b: rechne(b, staerke))
        return self._menueknopf(name, lambda: los(staerken[1]),
                                [(n, lambda s=s: los(s)) for n, s in zip(STUFEN, staerken)], tipp)

    # ------------------------------------------------ Aufgaben

    def wende_an(self, name, rechne):
        dok = self.ed.dok
        if not dok.offen():
            return
        self.ed._abschliessen()
        with Wartezeiger():
            neu = rechne(dok.bild)
        dok.setze(name, neu)
        self.ed.melde(f"„{name}“ angewendet. „Rückgängig“ nimmt es zurück.")

    def _oeffne(self, klasse):
        self.ed.waehle_werkzeug(self._werkzeug(klasse))

    def _drehe(self, art):
        self.ed._abschliessen()
        self._werkzeug(werkzeuge.Drehen)._sofort(art)

    def _groesse(self, kante):
        self.ed._abschliessen()
        w = self._werkzeug(werkzeuge.Groesse)
        w.an()
        w._vorgabe(kante)
        w.anwenden()

    # ------------------------------------------------ Rahmen

    def setze_rahmen(self, name, farbe=None):
        """Zeigt den Rahmen als Vorschau; fest wird er erst mit „Foto + Rahmen“."""
        if name is None and self.rahmen.neutral():
            return
        self._oeffne(werkzeuge.Rahmen)
        if farbe:
            self.rahmen.farbe.setze(farbe)
        if name != self.rahmen.gewaehlt:
            self.rahmen.waehle(name)

    def _liste_neu(self):
        self.liste.clear()
        self.liste.addItem(KEIN_RAHMEN, None)
        for n in self._favoriten:
            self.liste.addItem(f"★ {n}", n)
        for n in self.rahmen.eintraege:
            if n not in self._favoriten:
                self.liste.addItem(n, n)

    def _favorit(self):
        name = self.rahmen.gewaehlt
        if name is None:
            return
        if name in self._favoriten:
            self._favoriten.remove(name)
        else:
            self._favoriten.append(name)
        QSettings().setValue("lieblingsrahmen", "|".join(self._favoriten))
        self._liste_neu()
        self.stand()

    def stand(self):
        """Gleicht die Leiste mit der Rahmentafel ab."""
        name = self.rahmen.gewaehlt
        self.liste.setCurrentIndex(max(0, self.liste.findData(name)) if name else 0)
        wert = self.rahmen.regler["breite"].wert()
        self.breite.blockSignals(True)
        self.breite.setValue(wert)
        self.breite.blockSignals(False)
        self.prozent.setText(f"{wert} %")
        for w in (self.b_fest, self.breite, self.prozent, self.stern):
            w.setEnabled(name is not None)
        lieb = name in self._favoriten
        self.stern.setIcon(stil.symbol("star", "#D99A00" if lieb else stil.TEXT))
        tipp = "Aus den Lieblingsrahmen nehmen" if lieb else "Als Lieblingsrahmen merken, er steht dann oben in der Liste"
        self.stern.setToolTip(tipp)
        self.stern.setAccessibleName(tipp)
