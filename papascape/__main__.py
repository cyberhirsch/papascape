"""Startpunkt: ``python -m papascape [Fotos oder Ordner …]``."""

from __future__ import annotations

import signal
import sys


def main() -> int:
    from PySide6.QtCore import QLibraryInfo, QLocale, QTimer, QTranslator
    from PySide6.QtWidgets import QApplication

    from . import __version__

    if "--version" in sys.argv[1:]:
        print(f"Papascape {__version__}")
        return 0
    QApplication.setApplicationName("Papascape")
    QApplication.setOrganizationName("papascape")
    QApplication.setApplicationVersion(__version__)
    QApplication.setDesktopFileName("papascape")
    QLocale.setDefault(QLocale(QLocale.Language.German, QLocale.Country.Germany))
    app = QApplication(["papascape", *sys.argv[1:]])
    uebersetzer = QTranslator(app)
    if uebersetzer.load("qtbase_de", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(uebersetzer)

    from .ui import stil
    from .ui.hauptfenster import SEITEN, Hauptfenster

    stil.einrichten(app)
    fenster = Hauptfenster()
    if "--selbsttest" in sys.argv[1:]:
        # Für den automatischen Bau: lädt jede Seite einmal und beendet sich
        for name in SEITEN:
            fenster.gehe(name)
            app.processEvents()
        print(f"Selbsttest in Ordnung: {len(SEITEN)} Seiten, {len(fenster.editor.werkzeuge)} Werkzeuge")
        return 0
    fenster.show()
    pfade = [a for a in app.arguments()[1:] if not a.startswith("-")]
    if pfade:
        QTimer.singleShot(0, lambda: fenster.oeffne(pfade))
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
