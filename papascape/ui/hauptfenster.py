"""Hauptfenster: Startseite, Editor und alle Aufgabenseiten."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths
from PySide6.QtWidgets import QDialog, QMainWindow, QStackedWidget, QVBoxLayout

from .. import __version__
from ..kern import dateien
from . import stil
from .bausteine import frage, knopf, melde_fehler, text
from .editor import Editor
from .start import Startseite


def _seitenklasse(name):
    # erst bei Bedarf laden: das Programm startet dadurch schneller
    if name == "ansehen":
        from .ansehen import Ansehen as klasse
    elif name == "collage":
        from .kombinieren import Collage as klasse
    elif name == "anfuegen":
        from .kombinieren import Aneinander as klasse
    elif name == "teilen":
        from .kombinieren import Teilen as klasse
    elif name == "stapel":
        from .mehrere import Stapel as klasse
    elif name == "format":
        from .mehrere import Format as klasse
    elif name == "raw":
        from .mehrere import Raw as klasse
    elif name == "umbenennen":
        from .mehrere import Umbenennen as klasse
    elif name == "gif":
        from .mehrere import Gif as klasse
    elif name == "drucken":
        from .drucken import Drucken as klasse
    elif name == "bildschirmfoto":
        from .bildschirm import Bildschirmfoto as klasse
    elif name == "farbe":
        from .bildschirm import Farbpipette as klasse
    else:
        raise KeyError(name)
    return klasse


SEITEN = ["ansehen", "collage", "anfuegen", "teilen", "stapel", "format", "raw", "umbenennen", "gif", "drucken",
          "bildschirmfoto", "farbe"]


class Hauptfenster(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Papascape")
        self.setMinimumSize(980, 640)
        self.resize(1280, 820)
        self.stapel = QStackedWidget()
        self.setCentralWidget(self.stapel)
        self.start = Startseite()
        self.editor = Editor()
        self.seiten = {}
        self.stapel.addWidget(self.start)
        self.stapel.addWidget(self.editor)
        self.start.gewaehlt.connect(self.gehe)
        self.start.dateien_fallen.connect(self.oeffne)
        self.editor.zum_start.connect(self.zum_start)
        self.editor.drucken.connect(self._drucke_feld)
        self.editor.dok.verlauf_neu.connect(self._titel)
        lage = QSettings().value("fenster")
        if lage:
            self.restoreGeometry(lage)

    def _titel(self):
        dok = self.editor.dok
        name = (dok.ziel or dok.pfad)
        stern = "*" if dok.veraendert() else ""
        self.setWindowTitle(f"{stern}{name.name} – Papascape" if name else "Papascape")

    def seite(self, name):
        if name not in self.seiten:
            s = _seitenklasse(name)()
            s.zum_start.connect(self.zum_start)
            s.bearbeiten.connect(lambda pfad: self.oeffne([pfad]))
            s.bearbeite_feld.connect(self._bearbeite_feld)
            if hasattr(s, "weitergeben") and name == "ansehen":
                s.weitergeben.connect(self._weiter)
            self.seiten[name] = s
            self.stapel.addWidget(s)
        return self.seiten[name]

    def zum_start(self):
        self.stapel.setCurrentWidget(self.start)

    def gehe(self, name):
        if name == "hilfe":
            Hilfe(self).exec()
        elif name == "bearbeiten":
            self.stapel.setCurrentWidget(self.editor)
            if not self.editor.dok.offen():
                self.editor.oeffnen_dialog()
        else:
            self.stapel.setCurrentWidget(self.seite(name))

    def _weiter(self, name, pfade):
        s = self.seite(name)
        s.setze_pfade(pfade)
        self.stapel.setCurrentWidget(s)

    def _bearbeite_feld(self, feld, name):
        self.stapel.setCurrentWidget(self.editor)
        self.editor.oeffne_feld(feld, name)

    def _drucke_feld(self, feld):
        s = self.seite("drucken")
        s.setze_feld(feld)
        self.stapel.setCurrentWidget(s)

    def oeffne(self, pfade):
        """Dateien aus der Befehlszeile, dem Dateimanager oder per Hineinziehen."""
        pfade = [Path(p) for p in pfade]
        ordner = next((p for p in pfade if p.is_dir()), None)
        bilder = [p for p in pfade if dateien.ist_bild(p)]
        if ordner:
            s = self.seite("ansehen")
            s.oeffne(ordner)
            self.stapel.setCurrentWidget(s)
        elif len(bilder) > 1:
            self._weiter("stapel", bilder)
        elif bilder:
            self.stapel.setCurrentWidget(self.editor)
            self.editor.oeffne(bilder[0])
        elif pfade:
            melde_fehler(self, f"„{pfade[0].name}“ ist kein Bild, das Papascape kennt.")

    def closeEvent(self, e):
        if any(s.beschaeftigt() for s in self.seiten.values()) and not frage(
                self, "Wirklich beenden?", "Papascape arbeitet noch. Fertige Bilder bleiben erhalten.",
                "Beenden", "Weiterarbeiten"):
            e.ignore()
            return
        if self.editor.dok.veraendert():
            self.stapel.setCurrentWidget(self.editor)
        if not self.editor.darf_schliessen():
            e.ignore()
            return
        QSettings().setValue("fenster", self.saveGeometry())
        e.accept()


HILFE = """
<p><b>So geht's</b><br>Such dir auf der Startseite eine Aufgabe aus. Mit „Start“ oben links kommst du immer zurück.</p>
<p><b>Dein Original ist sicher</b><br>Beim Speichern schlägt Papascape einen neuen Namen vor. Das Originalfoto wird nur
ersetzt, wenn du es ausdrücklich bestätigst.</p>
<p><b>Tasten im Editor</b><br>Strg+Z rückgängig, Strg+Y wiederholen, Strg+S speichern, Strg+O öffnen, Strg+0 ganzes Bild.<br>
Mausrad zoomt. Mit gedrückter Leertaste verschiebst du das Bild. Entf löscht den ausgewählten Text oder Sticker.</p>
<p><b>Klonstempel</b><br>Rechtsklick setzt die Quelle, danach mit links malen.</p>
"""


class Hilfe(QDialog):
    def __init__(self, eltern):
        super().__init__(eltern)
        self.setWindowTitle("Hilfe")
        self.setMinimumWidth(520)
        z = QVBoxLayout(self)
        z.setContentsMargins(24, 20, 24, 20)
        z.setSpacing(10)
        z.addWidget(text("Hilfe", "titel"))
        t = text(HILFE)
        t.setObjectName("")
        z.addWidget(t)
        z.addWidget(text(f"Papascape {__version__}. Nutzt Qt, OpenCV, Pillow und LibRaw. Symbole von Lucide, Schriften "
                         "unter der Open Font License."))
        self.meldung = text("")
        if os.environ.get("APPIMAGE"):
            z.addWidget(knopf("Ins Startmenü eintragen", "plus", klick=self._eintragen))
        z.addWidget(self.meldung)
        z.addWidget(knopf("Schließen", haupt=True, klick=self.accept))

    def _eintragen(self):
        basis = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation))
        try:
            symbolziel = basis / "icons/hicolor/scalable/apps/papascape.svg"
            symbolziel.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(stil.DATEN / "papascape.svg", symbolziel)
            programm = os.environ["APPIMAGE"].replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
            eintrag = (stil.DATEN / "papascape.desktop").read_text("utf-8").replace(
                "Exec=papascape", 'Exec="' + programm.replace("%", "%%") + '"')
            ziel = basis / "applications/papascape.desktop"
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ziel.write_text(eintrag, "utf-8")
            self.meldung.setText("Fertig. Du findest Papascape jetzt im Startmenü. Lass die Programmdatei bitte dort "
                                 "liegen, wo sie ist.")
        except OSError as f:
            self.meldung.setText(f"Das hat nicht geklappt: {f}")
