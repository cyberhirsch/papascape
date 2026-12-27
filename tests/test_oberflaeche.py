import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from papascape.kern import dateien
from papascape.ui import werkzeuge as W


@pytest.fixture
def editor(fenster, foto):
    fenster.stapel.setCurrentWidget(fenster.editor)
    fenster.editor.setze_bild(foto(), None, None)
    return fenster.editor


def waehle(editor, klasse):
    w = next(w for w in editor.werkzeuge if type(w) is klasse)
    QTest.mouseClick(w.knopf, Qt.MouseButton.LeftButton)
    assert editor.werkzeug is w
    return w


def ziehe(editor, von, nach, knopf=Qt.MouseButton.LeftButton):
    c = editor.leinwand
    a, b = c.zu_schirm(*von).toPoint(), c.zu_schirm(*nach).toPoint()
    QTest.mousePress(c, knopf, pos=a)
    for i in range(1, 6):
        QTest.mouseMove(c, a + (b - a) * i / 5)
    QTest.mouseRelease(c, knopf, pos=b)


def test_jede_seite_oeffnet(fenster, bilder, warte):
    from papascape.ui.hauptfenster import SEITEN

    for name in SEITEN:
        fenster.gehe(name)
        fenster.seite(name).setze_pfade(bilder)
        warte()
        assert fenster.stapel.currentWidget() is fenster.seite(name)


def test_regler_vorschau_und_uebernehmen(editor, warte):
    w = waehle(editor, W.Licht)
    alt = editor.dok.bild
    w.regler["helligkeit"].setze(50)
    warte(lambda: editor.leinwand._vorschau is not None)
    assert editor.dok.bild is alt and not editor.dok.veraendert()
    w.uebernehmen()
    assert editor.dok.bild.mean() > alt.mean() and w.neutral()
    editor.rueckgaengig()
    assert editor.dok.bild is alt and not editor.dok.veraendert()


def test_werkzeugwechsel_behaelt_einstellung(editor):
    waehle(editor, W.Filter).waehle("Sepia")
    waehle(editor, W.Malen)
    assert editor.dok.kann_zurueck() == "Filter"


def test_zuschneiden_mit_maus(editor):
    waehle(editor, W.Zuschneiden)
    ziehe(editor, (0, 0), (200, 100))
    editor.werkzeug.anwenden()
    h, b = editor.dok.bild.shape[:2]
    assert abs(b - 400) < 4 and abs(h - 300) < 4


def test_zuschneiden_haelt_verhaeltnis(editor):
    w = waehle(editor, W.Zuschneiden)
    for name in ("Quadrat", "4:3", "16:9", "3:2 (10×15)", "Wie Foto"):
        w.format.knoepfe[name].click()
        for von, nach in (((w.r[0], w.r[1]), (170, 90)), ((w.r[2], w.r[3]), (900, 900)),
                          ((w.r[2], (w.r[1] + w.r[3]) / 2), (420, 10))):
            ziehe(editor, von, nach)
            x0, y0, x1, y1 = w.r
            assert (x1 - x0) / (y1 - y0) == pytest.approx(w.verhaeltnis(), rel=0.02)
            assert min(x0, y0) >= -0.01 and x1 <= 600.01 and y1 <= 400.01


def test_malen_radieren_rueckgaengig(editor):
    w = waehle(editor, W.Malen)
    alt = editor.dok.bild
    ziehe(editor, (100, 100), (300, 100))
    assert tuple(editor.dok.bild[100, 200, :3]) == w.farbe.rgb()
    w.art.knoepfe["Radierer"].click()
    ziehe(editor, (100, 100), (300, 100))
    assert np.array_equal(editor.dok.bild[100, 150:250], alt[100, 150:250])
    editor.rueckgaengig()
    editor.rueckgaengig()
    assert editor.dok.bild is alt


@pytest.mark.parametrize("art", list(W.Retusche.ARTEN))
def test_retusche(editor, art):
    w = waehle(editor, W.Retusche)
    editor.dok.bild[180:220, 280:320, :3] = (220, 30, 40)
    alt = editor.dok.bild
    w.art.knoepfe[art].click()
    if art == "Klonstempel":
        QTest.mouseClick(editor.leinwand, Qt.MouseButton.RightButton, pos=editor.leinwand.zu_schirm(100, 100).toPoint())
    if art == "Fleck entfernen":
        w.groesse.setze(28)  # Kreis größer als der Fleck
    if art == "Haut glätten":  # braucht eine Kante im Pinsel
        ziehe(editor, (275, 200), (325, 200))
    else:
        ziehe(editor, (300, 200), (340, 240))
    assert editor.dok.kann_zurueck() == art
    assert not np.array_equal(alt, editor.dok.bild)
    assert np.array_equal(alt[:40], editor.dok.bild[:40])


def test_effektpinsel(editor):
    w = waehle(editor, W.Effektpinsel)
    for name, k in w.art.knoepfe.items():
        k.click()
        ziehe(editor, (200, 200), (260, 220))
        assert editor.dok.kann_zurueck() == "Effektpinsel", name


def test_text_verschieben_skalieren_loeschen(editor):
    w = waehle(editor, W.Text)
    w.neu()
    w.feld.setPlainText("Grüße\naus Köln")
    o = editor.leinwand.gewaehlt
    assert o.text == "Grüße\naus Köln"
    x = o.cx
    ziehe(editor, (o.cx, o.cy), (o.cx - 90, o.cy + 40))
    assert o.cx == pytest.approx(x - 90, abs=2)
    g, r = o.groesse, o.rechteck().bottomRight()
    ziehe(editor, (o.cx + r.x(), o.cy + r.y()), (o.cx + r.x() * 1.5, o.cy + r.y() * 1.5))
    assert o.groesse > g * 1.15
    griff = editor.leinwand._griffe()["drehen"]
    ziehe(editor, editor.leinwand.zu_bild(griff), (o.cx + 150, o.cy))
    assert o.winkel == pytest.approx(90, abs=1)
    assert not np.array_equal(editor.dok.ergebnis(), editor.dok.bild)
    QTest.keyClick(editor.leinwand, Qt.Key.Key_Delete)
    assert not editor.dok.objekte
    while editor.dok.kann_zurueck():
        editor.rueckgaengig()
    assert not editor.dok.veraendert()


def test_sticker_blasen_formen(editor):
    from papascape.ui import objekte

    s = waehle(editor, W.StickerWerkzeug)
    for name in objekte.STICKER:
        s.neu(name)
    for art in objekte.BLASEN:
        s.neue_blase(art)
        s.feld.setPlainText("Ein ziemlich langer Satz passt trotzdem hinein")
    f = waehle(editor, W.Formen)
    for art in objekte.FORMEN:
        f.neu(art)
        f.dicke.setze(20)
    n = len(editor.dok.objekte)
    assert n == len(objekte.STICKER) + 4 + 8
    editor.dok.ergebnis()
    waehle(editor, W.Rahmen).waehle("Sofortbild")
    x = editor.dok.objekte[0].cx
    editor.werkzeug.uebernehmen()
    assert editor.dok.objekte[0].cx > x  # Elemente wandern mit dem Foto


def test_drehen_nimmt_text_mit(editor):
    waehle(editor, W.Text).neu()
    vorher = editor.dok.ergebnis()
    waehle(editor, W.Drehen)._sofort("rechts")
    assert editor.dok.bild.shape == (600, 400, 4) and not editor.dok.objekte
    assert np.array_equal(np.rot90(editor.dok.bild), vorher)


def test_groesse(editor):
    w = waehle(editor, W.Groesse)
    w.breite.setValue(300)
    assert w.hoehe.value() == 200
    w.anwenden()
    assert editor.dok.bild.shape[:2] == (200, 300)


def test_speichern_laesst_original_heil(fenster, bilder, warte, monkeypatch):
    from papascape.ui import editor as modul

    e = fenster.editor
    alt = bilder[0].read_bytes()
    fenster.oeffne([bilder[0]])
    warte(e.dok.offen)
    e.automatisch()
    assert e.dok.veraendert() and fenster.windowTitle().startswith("*Bild1.jpg")
    monkeypatch.setattr(modul, "waehle_ziel", lambda _, vorschlag, original: vorschlag)
    assert e.speichern()
    assert e.dok.ziel.name == "Bild1_bearbeitet.jpg" and e.dok.ziel.exists()
    assert bilder[0].read_bytes() == alt and not e.dok.veraendert()


def test_schliessen_fragt_nach(fenster, foto, monkeypatch):
    from papascape.ui import editor as modul

    e = fenster.editor
    e.setze_bild(foto(), None, None)
    e.automatisch()
    monkeypatch.setattr(modul, "frage_speichern", lambda _: "abbrechen")
    assert not fenster.close() and fenster.isVisible()
    monkeypatch.setattr(modul, "frage_speichern", lambda _: "verwerfen")
    assert e.darf_schliessen()


def test_stapel_format_teilen(fenster, bilder, warte):
    ordner = bilder[0].parent
    s = fenster.seite("stapel")
    s.setze_pfade(bilder)
    s.auto.setChecked(True)
    s.filter.setCurrentText("Sepia")
    s.rahmen.setCurrentText("Sofortbild")
    s.kante.setCurrentIndex(1)
    s.starten()
    warte(lambda: not s.beschaeftigt())
    assert sorted(p.name for p in (ordner / "Papascape").iterdir()) == ["Bild1.jpg", "Bild10.jpg", "Bild2.png", "Bild3.webp"]
    f = fenster.seite("format")
    f.setze_pfade(bilder)
    f.format.setCurrentIndex(1)
    f.starten()
    warte(lambda: not f.beschaeftigt())
    assert len(list((ordner / "Papascape").glob("*.png"))) == 5  # vorhandene Datei nicht überschrieben
    t = fenster.seite("teilen")
    t.setze_pfade(bilder)
    t.starten()
    warte(lambda: not t.beschaeftigt())
    assert len(list((ordner / "Teile").iterdir())) == 9


def test_stapel_meldet_kaputtes_foto(fenster, bilder, warte):
    kaputt = bilder[0].with_name("kaputt.jpg")
    kaputt.write_bytes(b"x")
    f = fenster.seite("format")
    f.setze_pfade([kaputt, bilder[1]])
    f.starten()
    warte(lambda: not f.beschaeftigt())
    assert "1 Foto gespeichert" in f.fortschritt.meldung.text() and "kaputt.jpg" in f.fortschritt.meldung.text()


def test_collage_tauschen_und_weitergeben(fenster, bilder, warte):
    c = fenster.seite("collage")
    c.setze_pfade(bilder)
    fenster.gehe("collage")
    warte(lambda: len(c.speicher.bilder) == 4 and c.flaeche.bild is not None)
    a, b = (c.flaeche._feldrecht(i).center().toPoint() for i in (0, 3))
    QTest.mousePress(c.flaeche, Qt.MouseButton.LeftButton, pos=a)
    QTest.mouseMove(c.flaeche, a + QPoint(5, 5))
    QTest.mouseMove(c.flaeche, b)
    QTest.mouseRelease(c.flaeche, Qt.MouseButton.LeftButton, pos=b)
    assert [p.name for p in c.liste.pfade()] == ["Bild3.webp", "Bild2.png", "Bild10.jpg", "Bild1.jpg"]
    c.groesse.setze("Mittel")
    c.weitergeben()
    warte(fenster.editor.dok.offen)
    assert max(fenster.editor.dok.bild.shape) == 2000 and fenster.editor.dok.veraendert()


def test_aneinander_und_gif(fenster, bilder, warte, tmp_path, monkeypatch):
    from papascape.ui import kombinieren, mehrere

    a = fenster.seite("anfuegen")
    a.setze_pfade(bilder)
    monkeypatch.setattr(kombinieren, "waehle_ziel", lambda *_: tmp_path / "z" / "zusammen.jpg")
    a.speichern()
    warte(lambda: not a.beschaeftigt())
    assert dateien.lade_bild(tmp_path / "z" / "zusammen.jpg").shape[:2] == (200, 300 + 340 + 380 + 420)
    g = fenster.seite("gif")
    g.setze_pfade(bilder)
    warte(lambda: len(g.bilder) == 4)
    monkeypatch.setattr(mehrere, "waehle_ziel", lambda *_, **__: tmp_path / "z" / "film.gif")
    g.starten()
    warte(lambda: not g.beschaeftigt())
    assert (tmp_path / "z" / "film.gif").stat().st_size > 1000


def test_umbenennen_seite(fenster, bilder):
    u = fenster.seite("umbenennen")
    u.setze_pfade(bilder)
    u.name.setText("Opa")
    u.starten()
    assert sorted(p.name for p in bilder[0].parent.iterdir())[0] == "Opa_001.jpg"
    u._zuruecknehmen()
    assert all(p.exists() for p in bilder)


def test_pdf(fenster, bilder, tmp_path):
    from PySide6.QtPrintSupport import QPrinter

    d = fenster.seite("drucken")
    d.setze_pfade(bilder)
    d.groesse.setze("2 je Seite")
    drucker = d._drucker()
    drucker.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    drucker.setOutputFileName(str(tmp_path / "a.pdf"))
    assert d.drucke(drucker) == []
    inhalt = (tmp_path / "a.pdf").read_bytes()
    assert inhalt.startswith(b"%PDF") and b"/Count 2" in inhalt


def test_ansehen_und_diashow(fenster, bilder, warte):
    a = fenster.seite("ansehen")
    fenster.oeffne([bilder[0].parent])
    warte(lambda: a.gitter.item(0).data(Qt.ItemDataRole.UserRole + 1))
    assert a.gitter.count() == 4
    a._diashow()
    s = a.schau
    warte(lambda: s.jetzt is not None)
    s.uhr.setInterval(30)
    s.uhr.start()
    warte(lambda: s.stelle == 1)
    QTest.keyClick(s, Qt.Key.Key_Space)
    QTest.keyClick(s, Qt.Key.Key_Left)
    assert s.stelle == 0 and not s.laeuft
    QTest.keyClick(s, Qt.Key.Key_Escape)


def test_portal_mit_nachgebautem_dienst(tmp_path, foto):
    """Prüft das Gespräch mit dem Wayland-Portal gegen einen kleinen Ersatzdienst."""
    import shutil
    import subprocess
    import sys
    from pathlib import Path

    if not shutil.which("dbus-run-session"):
        pytest.skip("dbus-run-session fehlt")
    dateien.speichere_bild(foto(), tmp_path / "Mein Bild.png")
    lauf = subprocess.run(["dbus-run-session", "--", sys.executable, str(Path(__file__).with_name("portal_ersatz.py")),
                           str(tmp_path / "Mein Bild.png")], capture_output=True, text=True, timeout=60)
    assert lauf.stdout.split("\n")[:3] == ["(400, 600, 4)", "(255, 128, 0)", "None"], lauf.stderr
    assert not (tmp_path / "Mein Bild.png").exists()


def test_bildschirmauswahl(fenster, foto):
    from PySide6.QtGui import QGuiApplication

    from papascape.ui.bildschirm import Wahlfenster

    feld, werte = foto(800, 800), []
    f = Wahlfenster(feld, QGuiApplication.primaryScreen())
    f.fertig.connect(werte.append)
    f.show()
    f.resize(800, 800)
    QTest.mousePress(f, Qt.MouseButton.LeftButton, pos=QPoint(100, 100))
    QTest.mouseMove(f, QPoint(300, 250))
    f.grab()
    QTest.mouseRelease(f, Qt.MouseButton.LeftButton, pos=QPoint(300, 250))
    assert np.array_equal(werte[0][:150, :200], feld[100:250, 100:300])
    p = Wahlfenster(feld, QGuiApplication.primaryScreen(), farbe=True)
    p.fertig.connect(werte.append)
    p.show()
    p.resize(800, 800)
    QTest.mouseMove(p, QPoint(40, 60))
    p.grab()
    QTest.mouseClick(p, Qt.MouseButton.LeftButton, pos=QPoint(40, 60))
    assert werte[1] == tuple(feld[60, 40, :3])
    s = fenster.seite("farbe")
    s.setze(werte[1])
    assert s.werte["HEX"].text() == "#{:02X}{:02X}{:02X}".format(*werte[1])


def test_schnellleiste_jeder_knopf(editor):
    """Jeder Knopf und jeder Menüpunkt ändert das Foto oder öffnet sein Werkzeug."""
    from PySide6.QtWidgets import QToolButton

    leiste = editor.schnell
    menues = [k for k in leiste.findChildren(QToolButton) if k.menu()]
    assert {k.text() for k in menues} == {"Größe ändern", "Helligkeit, Farbe", "Auto Level", "Auto Kontrast",
                                          "Schärfen", "Filter", "Weichzeichnen", "Gegenlicht"}
    symbole = [k for k in leiste.findChildren(QToolButton) if not k.menu() and k is not leiste.stern]
    assert len(symbole) == 9
    # feine Körnung, sonst gibt es nichts zu schärfen
    koernig = editor.dok.bild.copy()
    koernig[..., :3] += np.random.default_rng(1).integers(0, 25, koernig.shape[:2] + (3,), np.uint8)
    editor.setze_bild(koernig, None, None)
    start = editor.dok.bild
    malen = next(w for w in editor.werkzeuge if type(w) is W.Malen)
    aktionen = [k.click for k in symbole + menues]
    aktionen += [a.trigger for k in menues for a in k.menu().actions() if not a.isSeparator()]
    for los in aktionen:
        editor.waehle_werkzeug(malen)
        los()
        if editor.werkzeug is malen:
            assert editor.dok.bild.shape != start.shape or not np.array_equal(editor.dok.bild, start)
            editor.rueckgaengig()
        assert editor.dok.bild is start


def test_schnellleiste_passt_in_kleines_fenster(fenster, editor, warte):
    fenster.resize(1024, 700)
    warte()
    assert editor.schnell.horizontalScrollBar().maximum() == 0


def test_schnellleiste_rahmen(editor):
    from PySide6.QtWidgets import QPushButton

    leiste = editor.schnell
    knoepfe = {k.text(): k for k in leiste.findChildren(QPushButton)}
    assert not leiste.b_fest.isEnabled()
    for name, art in (("Rund", "Runde Ecken"), ("Grenzen", "Einfacher Rand"), ("Rahmenlinie", "Rahmenlinie")):
        knoepfe[name].click()
        assert leiste.rahmen.gewaehlt == leiste.liste.currentData() == art
    leiste.breite.setValue(12)
    assert leiste.rahmen.regler["breite"].wert() == 12 and leiste.prozent.text() == "12 %"
    leiste.stern.click()
    assert leiste.liste.itemData(1) == leiste.liste.currentData() == "Rahmenlinie"
    leiste.stern.click()
    assert leiste.liste.itemData(1) == "Einfacher Rand"
    alt = editor.dok.bild.shape
    leiste.b_fest.click()
    assert editor.dok.bild.shape[0] > alt[0] and editor.dok.kann_zurueck() == "Rahmen"
    assert leiste.liste.currentText() == "kein Rahmen" and not leiste.b_fest.isEnabled()
    leiste.setze_rahmen("Sofortbild")
    leiste.setze_rahmen(None)
    assert leiste.rahmen.neutral()


def test_schnellleiste_behaelt_offene_regler(editor):
    waehle(editor, W.Licht).regler["helligkeit"].setze(40)
    editor.schnell.wende_an("Negativ", lambda b: 255 - b)
    editor.rueckgaengig()
    assert editor.dok.kann_zurueck() == "Licht"
