"""Farben, Schriften und Symbole der Oberfläche."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer

DATEN = Path(__file__).resolve().parent.parent / "daten"

HAUPT = "#C8401A"      # Papaya
HAUPT_DUNKEL = "#A63211"
HAUPT_HELL = "#FCE9E2"
BLATT = "#2B7A58"
BLAU = "#2C69B0"
VIOLETT = "#7A4E9E"
TEXT = "#20292F"
LEISE = "#5A6670"
LINIE = "#D6DCE1"
GRUND = "#F2F4F6"
FLAECHE = "#FFFFFF"
ARBEIT = "#DDE2E6"

SCHRIFTEN = ["Nunito", "Anton", "Bangers", "Caveat", "Lobster", "Pacifico", "Papascape Serif"]

QSS = f"""
* {{ font-family: 'Nunito'; font-size: 14px; color: {TEXT}; }}
QMainWindow, QDialog, QMessageBox, #seite {{ background: {GRUND}; }}
#kopf {{ background: {FLAECHE}; border-bottom: 1px solid {LINIE}; }}
#leiste, #tafel {{ background: {FLAECHE}; }}
#leiste {{ border-right: 1px solid {LINIE}; }}
#tafel {{ border-left: 1px solid {LINIE}; }}
#fuss {{ background: {FLAECHE}; border-top: 1px solid {LINIE}; }}
QScrollArea, #durchsichtig, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QLabel {{ background: transparent; }}
QLabel#titel {{ font-size: 20px; font-weight: 800; }}
QLabel#marke {{ font-size: 32px; font-weight: 900; }}
QLabel#gruppe {{ font-size: 15px; font-weight: 800; }}
QLabel#hinweis {{ color: {LEISE}; }}
QLabel#leer {{ color: {LEISE}; font-size: 16px; }}

QPushButton, QToolButton {{ background: {FLAECHE}; border: 1px solid {LINIE}; border-radius: 8px;
    padding: 8px 14px; font-weight: 700; }}
QPushButton:hover, QToolButton:hover {{ background: #F0F3F5; border-color: #B4BEC6; }}
QPushButton:pressed, QToolButton:pressed {{ background: #E3E8EC; }}
QPushButton:focus, QToolButton:focus {{ border: 2px solid {BLAU}; padding: 7px 13px; }}
QPushButton:checked, QToolButton:checked {{ background: {HAUPT_HELL}; border-color: {HAUPT}; color: {HAUPT_DUNKEL}; }}
QPushButton:disabled, QToolButton:disabled {{ color: #9AA5AE; background: #F6F8F9; border-color: #E5E9EC; }}
QPushButton#haupt {{ background: {HAUPT}; color: white; border-color: {HAUPT}; }}
QPushButton#haupt:hover {{ background: {HAUPT_DUNKEL}; border-color: {HAUPT_DUNKEL}; }}
QPushButton#haupt:focus {{ border: 2px solid {TEXT}; }}
QPushButton#haupt:disabled {{ background: #E6B8AA; border-color: #E6B8AA; color: white; }}
QToolButton#flach {{ border-color: transparent; background: transparent; padding: 6px 10px; }}
QToolButton#flach:hover {{ background: #EDF0F2; }}
QToolButton#flach:focus {{ border: 2px solid {BLAU}; padding: 5px 9px; }}
QToolButton#werkzeug {{ border: 1px solid transparent; background: transparent; padding: 6px 2px; font-size: 13px; }}
QToolButton#werkzeug:hover {{ background: #EDF0F2; }}
QToolButton#werkzeug:checked {{ background: {HAUPT_HELL}; color: {HAUPT_DUNKEL}; }}
QToolButton#werkzeug:focus {{ border: 2px solid {BLAU}; padding: 5px 1px; }}
QToolButton#probe {{ padding: 4px; font-size: 12px; font-weight: 600; }}
QToolButton#probe:checked, QToolButton#probe:focus {{ border: 2px solid {HAUPT}; padding: 3px; }}
QToolButton::menu-indicator {{ image: none; }}
QScrollArea#schnellleiste {{ background: {FLAECHE}; border-top: 1px solid {LINIE}; }}
QPushButton#schnell, QToolButton#schnell {{ padding: 4px 8px; font-size: 13px; min-height: 20px; }}
QPushButton#schnell:focus, QToolButton#schnell:focus {{ padding: 3px 7px; }}
QToolButton#schnell {{ padding-right: 28px; }}
QToolButton#schnell:focus {{ padding-right: 27px; }}
QToolButton#schnell::menu-button {{ border: none; border-left: 1px solid {LINIE}; width: 22px; }}
QToolButton#schnell::menu-button:hover {{ background: #E3E8EC; }}
QToolButton#schnell::menu-arrow {{ image: url("{(DATEN / 'icons' / 'pfeil-unten.svg').as_posix()}"); width: 12px; height: 12px; }}
QToolButton#schnellsymbol {{ border: 1px solid transparent; background: transparent; padding: 4px; }}
QToolButton#schnellsymbol:hover {{ background: #EDF0F2; }}
QToolButton#schnellsymbol:focus {{ border: 2px solid {BLAU}; padding: 3px; }}

QPushButton#kachel {{ background: {FLAECHE}; border: 1px solid {LINIE}; border-radius: 12px; text-align: left; }}
QPushButton#kachel:hover {{ border-color: {HAUPT}; background: #FFFBF9; }}
QPushButton#kachel:focus {{ border: 2px solid {BLAU}; }}
QLabel#kacheltitel {{ font-size: 15px; font-weight: 800; }}
QLabel#kacheltext {{ font-size: 13px; color: {LEISE}; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {{ background: {FLAECHE};
    border: 1px solid #B9C3CB; border-radius: 6px; padding: 6px 8px; selection-background-color: {BLAU};
    selection-color: white; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{ border: 2px solid {BLAU}; padding: 5px 7px; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url("{(DATEN / 'icons' / 'pfeil-unten.svg').as_posix()}"); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {FLAECHE}; border: 1px solid {LINIE}; selection-background-color: {HAUPT_HELL};
    selection-color: {TEXT}; outline: 0; }}
QSpinBox {{ padding-right: 4px; }}
QSpinBox::up-button, QSpinBox::down-button {{ subcontrol-origin: border; width: 24px; border: none; background: transparent; }}
QSpinBox::up-button {{ subcontrol-position: top right; margin-top: 3px; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; margin-bottom: 3px; }}
QSpinBox::up-arrow {{ image: url("{(DATEN / 'icons' / 'pfeil-oben.svg').as_posix()}"); width: 12px; height: 12px; }}
QSpinBox::down-arrow {{ image: url("{(DATEN / 'icons' / 'pfeil-unten.svg').as_posix()}"); width: 12px; height: 12px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 2px solid #8794A0; border-radius: 5px; background: {FLAECHE}; }}
QCheckBox::indicator:checked {{ background: {HAUPT}; border-color: {HAUPT};
    image: url("{(DATEN / 'icons' / 'haken-weiss.svg').as_posix()}"); }}
QCheckBox::indicator:focus {{ border-color: {BLAU}; }}
QCheckBox, QRadioButton {{ background: transparent; padding: 3px 0; }}

QSlider {{ background: transparent; min-height: 24px; }}
QSlider::groove:horizontal {{ height: 6px; background: #CDD5DB; border-radius: 3px; }}
QSlider::handle:horizontal {{ width: 20px; height: 20px; margin: -7px 0; border-radius: 10px; background: {HAUPT}; }}
QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus {{ background: {HAUPT_DUNKEL}; }}
QSlider::handle:horizontal:disabled {{ background: #B9C3CB; }}

QListView {{ background: {FLAECHE}; border: 1px solid {LINIE}; border-radius: 8px; outline: 0; }}
QListView::item {{ border-radius: 8px; padding: 6px; color: {TEXT}; }}
QListView::item:hover {{ background: #EDF0F2; }}
QListView::item:selected {{ background: {HAUPT_HELL}; color: {TEXT}; border: 2px solid {HAUPT}; }}
QTableWidget {{ background: {FLAECHE}; border: 1px solid {LINIE}; border-radius: 8px; gridline-color: #E8ECEF; }}
QHeaderView::section {{ background: {GRUND}; border: none; border-bottom: 1px solid {LINIE}; padding: 8px; font-weight: 800; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle {{ background: #B9C3CB; border-radius: 4px; min-height: 32px; min-width: 32px; }}
QScrollBar::handle:hover {{ background: #96A3AD; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none; width: 0; height: 0; }}
QMenu {{ background: {FLAECHE}; border: 1px solid {LINIE}; padding: 6px; }}
QMenu::item {{ padding: 8px 22px 8px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {HAUPT_HELL}; }}
QMenu::item:disabled {{ color: #9AA5AE; }}
QToolTip {{ background: {TEXT}; color: white; border: none; padding: 6px 8px; }}
QProgressBar {{ border: none; background: #CDD5DB; border-radius: 5px; height: 10px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {BLATT}; border-radius: 5px; }}
"""


def _svg(name: str, farbe: str) -> bytes:
    return (DATEN / "icons" / f"{name}.svg").read_bytes().replace(b"currentColor", farbe.encode())


def male_svg(daten: bytes, groesse: int, dpr=2.0) -> QPixmap:
    pixmap = QPixmap(int(groesse * dpr), int(groesse * dpr))
    pixmap.fill(Qt.GlobalColor.transparent)
    maler = QPainter(pixmap)
    QSvgRenderer(QByteArray(daten)).render(maler, QRectF(0, 0, groesse * dpr, groesse * dpr))
    maler.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


@lru_cache(maxsize=None)
def symbol(name: str, farbe: str = TEXT, aktiv: str | None = None) -> QIcon:
    icon = QIcon()
    icon.addPixmap(male_svg(_svg(name, farbe), 32), QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(male_svg(_svg(name, aktiv or farbe), 32), QIcon.Mode.Normal, QIcon.State.On)
    icon.addPixmap(male_svg(_svg(name, "#9AA5AE"), 32), QIcon.Mode.Disabled)
    return icon


@lru_cache(maxsize=None)
def programmbild(groesse: int) -> QPixmap:
    return male_svg((DATEN / "papascape.svg").read_bytes(), groesse)


def einrichten(app):
    """Eigenes helles Aussehen, damit dunkle Desktop-Themen nichts unlesbar machen."""
    for datei in sorted((DATEN / "schriften").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(datei))
    app.setStyle("Fusion")
    palette = QPalette()
    rollen = {
        QPalette.ColorRole.Window: GRUND, QPalette.ColorRole.Base: FLAECHE,
        QPalette.ColorRole.AlternateBase: GRUND, QPalette.ColorRole.Text: TEXT,
        QPalette.ColorRole.WindowText: TEXT, QPalette.ColorRole.Button: FLAECHE,
        QPalette.ColorRole.ButtonText: TEXT, QPalette.ColorRole.Highlight: BLAU,
        QPalette.ColorRole.HighlightedText: "#FFFFFF", QPalette.ColorRole.PlaceholderText: "#75818B",
        QPalette.ColorRole.ToolTipBase: TEXT, QPalette.ColorRole.ToolTipText: "#FFFFFF",
    }
    for rolle, wert in rollen.items():
        palette.setColor(rolle, QColor(wert))
    app.setPalette(palette)
    schrift = QFont("Nunito")
    schrift.setPixelSize(14)
    app.setFont(schrift)
    app.setStyleSheet(QSS)
    app.setWindowIcon(QIcon(programmbild(128)))
