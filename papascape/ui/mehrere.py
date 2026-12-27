"""Seiten für viele Dateien: Stapel, Format, RAW, Umbenennen, GIF."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFormLayout, QHeaderView, QLineEdit, QSpinBox, QTableWidget,
    QTableWidgetItem, QWidget,
)

from ..kern import dateien, effekte, geometrie, kombi, umbenennen
from .bausteine import (
    Aufgabe, Auswahl, BilderListe, Regler, bilderordner, knopf, melde_fehler, qbild, text, waehle_ziel,
)
from .seite import Bildflaeche, Fortschritt, Ordnerwahl, Seite, ergebnistext, viele_speichern

GLEICH = "Wie das Original"


class ListenSeite(Seite):
    """Links die Fotoliste, rechts die Einstellungen."""

    knopftext = "Los"
    knopfbild = "check"

    def __init__(self):
        super().__init__()
        self.liste = BilderListe()
        self.links.addWidget(self.liste, 1)
        self.los = knopf(self.knopftext, self.knopfbild, True, self.starten)
        self.fortschritt = Fortschritt(self.los)
        self.einstellungen()
        self.tafel.unten(self.fortschritt, self.los)
        self.liste.geaendert.connect(self.neu)
        self.neu()

    def einstellungen(self): ...
    def starten(self): ...

    def neu(self):
        self.los.setEnabled(bool(self.liste.pfade()) and not self.fortschritt.laeuft())

    def setze_pfade(self, pfade):
        self.liste.setze_pfade(pfade)

    def beschaeftigt(self):
        return self.fortschritt.laeuft()


class Stapel(ListenSeite):
    titel = "Viele Fotos auf einmal bearbeiten"
    knopftext = "Alle bearbeiten"

    def einstellungen(self):
        t = self.tafel
        self.vorschau = Bildflaeche("Vorschau")
        self.vorschau.setFixedHeight(190)
        self.links.addWidget(self.vorschau)
        self.auto = QCheckBox("Automatisch verbessern")
        self.hell = Regler("Helligkeit")
        self.kontrast = Regler("Kontrast")
        self.satt = Regler("Sättigung")
        self.scharf = Regler("Weicher oder schärfer")
        self.filter = QComboBox()
        self.filter.addItems(["Kein Filter", *effekte.FILTER])
        self.rahmen = QComboBox()
        self.rahmen.addItems(["Kein Rahmen", *geometrie.RAHMEN])
        self.drehen = Auswahl(["Nicht drehen", "Links", "Rechts"], 3)
        self.kante = QComboBox()
        for name, wert in (("Größe nicht ändern", 0), ("Längste Seite 1000 px", 1000), ("Längste Seite 1600 px", 1600),
                           ("Längste Seite 1920 px", 1920), ("Längste Seite 3000 px", 3000)):
            self.kante.addItem(name, wert)
        self.format = QComboBox()
        self.format.addItems([GLEICH, *dateien.FORMATE])
        self.ziel = Ordnerwahl()
        t.dazu("Licht und Farbe", self.auto, self.hell, self.kontrast, self.satt, self.scharf,
               "Filter und Rahmen", self.filter, self.rahmen, "Drehen", self.drehen,
               "Größe", self.kante, "Format", self.format, "Speichern", self.ziel)
        self._takt = QTimer(self, singleShot=True, interval=60)
        self._takt.timeout.connect(self._vorschau)
        self._probe = self._probe_von = None
        for r in (self.hell, self.kontrast, self.satt, self.scharf):
            r.geaendert.connect(lambda _: self._takt.start())
        self.auto.toggled.connect(lambda _: self._takt.start())
        for c in (self.filter, self.rahmen):
            c.currentIndexChanged.connect(lambda _: self._takt.start())
        self.drehen.geaendert.connect(lambda _: self._takt.start())
        self.liste.liste.itemSelectionChanged.connect(self.neu)

    def optionen(self) -> dict:
        return {
            "automatisch": self.auto.isChecked(), "helligkeit": self.hell.wert(), "kontrast": self.kontrast.wert(),
            "saettigung": self.satt.wert(), "schaerfe": self.scharf.wert(),
            "filter": self.filter.currentText() if self.filter.currentIndex() else None,
            "rahmen": self.rahmen.currentText() if self.rahmen.currentIndex() else None,
            "drehen": {"Links": "links", "Rechts": "rechts"}.get(self.drehen.wert()),
            "max_kante": self.kante.currentData(),
        }

    def neu(self):
        super().neu()
        pfade = self.liste.pfade()
        wahl = self.liste.liste.selectedItems()
        pfad = Path(wahl[0].data(Qt.ItemDataRole.UserRole)) if wahl else pfade[0] if pfade else None
        if pfad is None:
            self._probe = self._probe_von = None
            self.vorschau.setze(None)
        elif pfad != self._probe_von:
            self._probe_von = pfad
            a = Aufgabe(lambda: dateien.lade_bild(pfad, 640))
            a.signale.fertig.connect(lambda b: self._probe_da(pfad, b))
            a.signale.fehler.connect(lambda _: self._probe_da(pfad, None))
            a.start()

    def _probe_da(self, pfad, bild):
        if pfad == self._probe_von:
            self._probe = bild
            self._vorschau()

    def _vorschau(self):
        if self._probe is None:
            self.vorschau.setze(None)
            return
        o = self.optionen() | {"max_kante": 0}
        self.vorschau.setze(kombi.stapel_bearbeiten(self._probe, o))

    def starten(self):
        pfade, o = self.liste.pfade(), self.optionen()
        endung = None if self.format.currentIndex() == 0 else dateien.FORMATE[self.format.currentText()][0]
        ziel = self.ziel.fuer
        self.fortschritt.starte(
            lambda melde: viele_speichern(melde, pfade, ziel, endung, lambda b: kombi.stapel_bearbeiten(b, o)),
            len(pfade), ergebnistext)


class Format(ListenSeite):
    titel = "Format ändern"
    knopftext = "Umwandeln"
    nur_raw = False

    def einstellungen(self):
        self.format = QComboBox()
        self.format.addItems(dateien.FORMATE)
        self.format.setAccessibleName("Neues Format")
        self.qualitaet = Regler("Qualität", 40, 100, 92, " %",
                                "Weniger Qualität macht kleinere Dateien. 85 bis 95 ist ein guter Bereich.")
        self.format.currentTextChanged.connect(
            lambda n: self.qualitaet.setEnabled(dateien.FORMATE[n][1] in ("JPEG", "WEBP")))
        self.ziel = Ordnerwahl()
        self.tafel.dazu("Neues Format", self.format, self.qualitaet)
        self.auto = QCheckBox("Automatisch verbessern")
        if self.nur_raw:
            self.tafel.dazu(self.auto)
        self.tafel.dazu("Speichern", self.ziel)

    def starten(self):
        pfade, endung = self.liste.pfade(), dateien.FORMATE[self.format.currentText()][0]
        q, ziel, auto = self.qualitaet.wert(), self.ziel.fuer, self.auto.isChecked()
        self.fortschritt.starte(
            lambda melde: viele_speichern(melde, pfade, ziel, endung,
                                          effekte.automatisch if auto else (lambda b: b), q),
            len(pfade), ergebnistext)


class Raw(Format):
    titel = "RAW in JPG umwandeln"
    nur_raw = True

    def einstellungen(self):
        super().einstellungen()
        self.liste.leer.setText("Zieh RAW-Fotos hierher\n(z. B. CR2, CR3, NEF, ARW, RAF, ORF, DNG)")


class Umbenennen(Seite):
    titel = "Fotos umbenennen"
    ARTEN = {"Name und Nummer": "nummer", "Aufnahmedatum": "datum", "Davor schreiben": "davor",
             "Dahinter schreiben": "dahinter", "Suchen, ersetzen": "ersetzen"}

    def __init__(self):
        super().__init__()
        self.liste = BilderListe()
        self.links.addWidget(self.liste, 3)
        self.tabelle = QTableWidget(0, 2)
        self.tabelle.setHorizontalHeaderLabels(["Jetzt", "Neu"])
        self.tabelle.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tabelle.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft)
        self.tabelle.verticalHeader().hide()
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tabelle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.links.addWidget(self.tabelle, 2)
        self.art = Auswahl(self.ARTEN, 1)
        self.name = QLineEdit("Urlaub")
        self.name.setAccessibleName("Text")
        self.suchen, self.ersetzen = QLineEdit(), QLineEdit()
        self.start, self.stellen = QSpinBox(), QSpinBox()
        self.start.setRange(0, 999999)
        self.start.setValue(1)
        self.stellen.setRange(1, 6)
        self.stellen.setValue(3)
        w = QWidget()
        self.form = QFormLayout(w)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        for name, feld in (("Text", self.name), ("Suchen nach", self.suchen), ("Ersetzen durch", self.ersetzen),
                           ("Erste Nummer", self.start), ("Stellen der Nummer", self.stellen)):
            self.form.addRow(name, feld)
        self.tafel.dazu("Wie sollen die Fotos heißen?", self.art, w)
        self.ergebnis = text("")
        self.los = knopf("Umbenennen", "check", True, self.starten)
        self.zurueck = knopf("Alte Namen zurückholen", "undo-2", klick=self._zuruecknehmen)
        self.zurueck.setEnabled(False)
        self.tafel.unten(self.ergebnis, self.los, self.zurueck)
        self._letzte = []
        self._paare = []
        self.liste.geaendert.connect(self.neu)
        self.art.geaendert.connect(lambda _: self.neu())
        for f in (self.name, self.suchen, self.ersetzen):
            f.textChanged.connect(lambda _: self.neu())
        for f in (self.start, self.stellen):
            f.valueChanged.connect(lambda _: self.neu())
        self.neu()

    def setze_pfade(self, pfade):
        self.liste.setze_pfade(pfade)

    def neu(self):
        art = self.ARTEN[self.art.wert()]
        for feld, da in ((self.name, art != "ersetzen"), (self.suchen, art == "ersetzen"),
                         (self.ersetzen, art == "ersetzen"), (self.start, art in ("nummer", "datum")),
                         (self.stellen, art in ("nummer", "datum"))):
            self.form.setRowVisible(feld, da)
        pfade = list(dict.fromkeys(self.liste.pfade()))
        self._paare = umbenennen.vorschlag(pfade, art, self.name.text(), self.start.value(), self.stellen.value(),
                                           self.suchen.text(), self.ersetzen.text())
        self.tabelle.setRowCount(len(self._paare))
        for i, (alt, neu) in enumerate(self._paare):
            for j, p in enumerate((alt, neu)):
                e = QTableWidgetItem(p.name)
                if j and alt != neu:
                    f = e.font()
                    f.setBold(True)
                    e.setFont(f)
                self.tabelle.setItem(i, j, e)
        self.los.setEnabled(any(a != b for a, b in self._paare))

    def _tu(self, paare) -> bool:
        try:
            erledigt = umbenennen.umbenennen(paare)
        except dateien.BildFehler as fehler:
            melde_fehler(self, str(fehler))
            return False
        neu = dict(erledigt)
        self._letzte = [(b, a) for a, b in erledigt]
        self.liste.setze_pfade([neu.get(p, p) for p in self.liste.pfade()])
        return True

    def starten(self):
        if self._tu(self._paare):
            n = len(self._letzte)
            self.ergebnis.setText("1 Foto umbenannt." if n == 1 else f"{n} Fotos umbenannt.")
            self.zurueck.setEnabled(True)

    def _zuruecknehmen(self):
        if self._tu(self._letzte):
            self.ergebnis.setText("Die alten Namen sind wieder da.")
            self._letzte = []
            self.zurueck.setEnabled(False)


class Gif(ListenSeite):
    titel = "GIF erstellen"
    knopftext = "GIF speichern"
    knopfbild = "save"

    def einstellungen(self):
        self.film = Bildflaeche("Füge mindestens zwei Fotos hinzu.")
        self.links.addWidget(self.film, 2)
        self.dauer = Regler("Zeit je Bild", 1, 50, 5)
        self.dauer.zahl.hide()
        self.dauertext = text("")
        self.dauer.geaendert.connect(self._tempo)
        self.breite = Auswahl(["320", "480", "640", "800"], 4, "480")
        self.passung = Auswahl(["Ganzes Foto", "Ausfüllen"], 2)
        self.endlos = QCheckBox("Endlos wiederholen")
        self.endlos.setChecked(True)
        self.tafel.dazu("Tempo", self.dauer, self.dauertext, "Breite in Bildpunkten", self.breite,
                        "Wenn Fotos verschieden groß sind", self.passung, self.endlos)
        self.bilder, self._stelle, self._auftrag = [], 0, None
        self.uhr = QTimer(self)
        self.uhr.timeout.connect(self._weiter)
        self._tempo(5)
        self.breite.geaendert.connect(lambda _: self._laden())
        self.passung.geaendert.connect(lambda _: self._laden())

    def ms(self):
        return self.dauer.wert() * 100

    def _tempo(self, w):
        self.dauertext.setText(f"{w / 10:.1f} Sekunden je Bild".replace(".", ","))
        self.uhr.setInterval(self.ms())

    def neu(self):
        super().neu()
        self._laden()

    def _laden(self):
        pfade, breite, voll = self.liste.pfade(), int(self.breite.wert()), self.passung.wert() == "Ausfüllen"
        if not pfade:
            self._auftrag, self.bilder = None, []
            self.uhr.stop()
            self.film.setze(None)
            return

        def rechne():
            return [qbild(b) for b in kombi.gif_bilder([dateien.lade_bild(p, 480) for p in pfade[:60]],
                                                       min(breite, 480), voll)]
        a = self._auftrag = Aufgabe(rechne)

        def da(bilder):
            if self._auftrag is a:
                self.bilder, self._stelle = bilder, 0
                self.film.setze(bilder[0])
                self.uhr.start(self.ms())
        a.signale.fertig.connect(da)
        a.signale.fehler.connect(lambda f: melde_fehler(self, f) if self._auftrag is a else None)
        a.start()

    def _weiter(self):
        if self.bilder and self.isVisible():
            self._stelle = (self._stelle + 1) % len(self.bilder)
            self.film.setze(self.bilder[self._stelle])

    def starten(self):
        pfade, breite, voll = self.liste.pfade(), int(self.breite.wert()), self.passung.wert() == "Ausfüllen"
        ms, endlos = self.ms(), self.endlos.isChecked()
        ziel = waehle_ziel(self, dateien.freier_name(Path(bilderordner()) / "Animation.gif"), nur_gif=True)
        if not ziel:
            return

        def rechne(melde):
            bilder = []
            for i, p in enumerate(pfade):
                bilder.append(dateien.lade_bild(p, 1600))
                if i == 0:
                    hoehe = max(1, round(bilder[0].shape[0] * breite / bilder[0].shape[1]))
                bilder[-1] = geometrie.einpassen(bilder[-1], max(breite, hoehe) * 2) if i else bilder[0]
                if not melde(i + 1, None):
                    return None
            return dateien.speichere_gif(kombi.gif_bilder(bilder, breite, voll), ziel, ms, endlos)
        self.fortschritt.starte(rechne, len(pfade), lambda p: (
            (f"Gespeichert: {p.name}", p.parent) if p else ("Abgebrochen.", None)))
