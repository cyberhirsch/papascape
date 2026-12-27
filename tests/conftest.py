import os
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def foto(b=600, h=400, saat=0):
    """Weiches Zufallsbild, das sich wie ein Foto verhält."""
    klein = np.random.default_rng(saat).integers(30, 225, (6, 8, 3), np.uint8)
    rgb = cv2.resize(klein, (b, h), interpolation=cv2.INTER_CUBIC)
    return np.dstack([rgb, np.full((h, b), 255, np.uint8)])


@pytest.fixture(name="foto")
def foto_fixture():
    return foto


@pytest.fixture
def bilder(tmp_path):
    from papascape.kern import dateien

    pfade = []
    for i, name in enumerate(("Bild1.jpg", "Bild2.png", "Bild10.jpg", "Bild3.webp")):
        pfade.append(dateien.speichere_bild(foto(300 + 40 * i, 200, i), tmp_path / name))
    return pfade


@pytest.fixture(scope="session")
def app(tmp_path_factory):
    os.environ["XDG_CONFIG_HOME"] = str(tmp_path_factory.mktemp("config"))
    from PySide6.QtWidgets import QApplication

    from papascape.ui import stil

    QApplication.setApplicationName("PapascapeTest")
    QApplication.setOrganizationName("papascape-test")
    a = QApplication.instance() or QApplication([])
    stil.einrichten(a)
    return a


@pytest.fixture
def warte(app):
    from PySide6.QtCore import QElapsedTimer, QEventLoop, QTimer

    def warten(bedingung=None, ms=8000):
        uhr = QElapsedTimer()
        uhr.start()
        while uhr.elapsed() < (ms if bedingung else 60):
            schleife = QEventLoop()
            QTimer.singleShot(15, schleife.quit)
            schleife.exec()
            if bedingung and bedingung():
                return
        assert bedingung is None, "Zeit abgelaufen"
    return warten


@pytest.fixture
def fenster(app, monkeypatch):
    from papascape.ui import bausteine, editor, kombinieren, mehrere, seite
    from papascape.ui.hauptfenster import Hauptfenster

    def unerwartet(_, nachricht, *rest):
        raise AssertionError(f"Fehlermeldung: {nachricht}")
    for modul in (bausteine, editor, kombinieren, mehrere, seite):
        monkeypatch.setattr(modul, "melde_fehler", unerwartet)
    f = Hauptfenster()
    f.resize(1280, 820)
    f.show()
    yield f
    f.editor.dok._gespeichert = f.editor.dok._stand
    f.close()
    f.deleteLater()
