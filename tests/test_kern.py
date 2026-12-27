import numpy as np
import pytest
from PIL import Image

from papascape.kern import dateien, effekte, geometrie, kombi, retusche, umbenennen


# ---------------------------------------------------------------- Dateien

@pytest.mark.parametrize("endung", [".jpg", ".png", ".webp", ".tif", ".bmp"])
def test_speichern_und_laden(foto, tmp_path, endung):
    bild = foto()
    ziel = dateien.speichere_bild(bild, tmp_path / f"a{endung}")
    neu = dateien.lade_bild(ziel)
    assert neu.shape == bild.shape
    assert np.abs(neu.astype(int) - bild).mean() < 3
    assert [p.name for p in tmp_path.iterdir()] == [f"a{endung}"]  # keine Hilfsdateien übrig


def test_durchsichtig(foto, tmp_path):
    bild = foto()
    bild[:50, :, 3] = 0
    assert dateien.lade_bild(dateien.speichere_bild(bild, tmp_path / "a.png"))[0, 0, 3] == 0
    jpg = dateien.lade_bild(dateien.speichere_bild(bild, tmp_path / "a.jpg"))
    assert jpg[10, 10, :3].min() > 245  # Durchsichtiges wird weiß, nicht schwarz


def test_exif_drehung_und_datum(foto, tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6
    exif[0x0132] = "2024:07:03 10:11:12"
    Image.fromarray(foto()[..., :3]).save(tmp_path / "a.jpg", exif=exif)
    assert dateien.lade_bild(tmp_path / "a.jpg").shape[:2] == (600, 400)
    assert dateien.aufnahmedatum(tmp_path / "a.jpg") == "2024-07-03"
    ziel = dateien.speichere_bild(foto(), tmp_path / "b.jpg", exif=dateien.lies_exif(tmp_path / "a.jpg"))
    with Image.open(ziel) as b:
        assert b.getexif()[0x0112] == 1 and b.getexif()[0x0132].startswith("2024")


def test_kaputte_dateien(tmp_path):
    (tmp_path / "a.jpg").write_bytes(b"kein Bild")
    (tmp_path / "a.nef").write_bytes(b"kein RAW")
    for name in ("a.jpg", "a.nef", "fehlt.png"):
        with pytest.raises(dateien.BildFehler):
            dateien.lade_bild(tmp_path / name)


def test_natuerliche_reihenfolge(bilder):
    assert [p.name for p in dateien.bilder_im_ordner(bilder[0].parent)] == [
        "Bild1.jpg", "Bild2.png", "Bild3.webp", "Bild10.jpg"]


def test_gif(foto, tmp_path):
    einzel = kombi.gif_bilder([foto(saat=i, b=300 + i * 50) for i in range(3)], 160)
    ziel = dateien.speichere_gif(einzel, tmp_path / "a.gif", 300)
    with Image.open(ziel) as g:
        assert g.n_frames == 3 and g.size[0] == 160 and g.info["duration"] == 300 and g.info["loop"] == 0


# ---------------------------------------------------------------- Effekte

def test_neutral_aendert_nichts(foto):
    bild = foto()
    for neu in (effekte.licht(bild), effekte.farbe(bild), effekte.schaerfe(bild)):
        assert np.array_equal(neu, bild) and neu is not bild


def test_richtung_der_regler(foto):
    bild = foto()
    m = lambda b: b[..., :3].mean()  # noqa: E731
    assert m(effekte.licht(bild, helligkeit=40)) > m(bild) > m(effekte.licht(bild, helligkeit=-40))
    assert effekte.licht(bild, kontrast=50)[..., :3].std() > bild[..., :3].std()
    assert m(effekte.licht(bild, gegenlicht=80)) > m(bild) > m(effekte.licht(bild, lichter=80))
    warm = effekte.farbe(bild, waerme=60)
    assert warm[..., 0].mean() > bild[..., 0].mean() and warm[..., 2].mean() < bild[..., 2].mean()
    grau = effekte.farbe(bild, saettigung=-100)[..., :3].astype(int)
    assert (grau.max(-1) - grau.min(-1)).max() <= 1


def test_gegenlicht_schont_helles():
    bild = np.full((200, 400, 4), 255, np.uint8)
    bild[:, :200, :3], bild[:, 200:, :3] = 30, 220
    neu = effekte.licht(bild, gegenlicht=100)
    assert neu[100, 50, 0] > 55 and abs(int(neu[100, 350, 0]) - 220) < 6


def test_weissabgleich():
    stich = np.full((50, 50, 4), 255, np.uint8)
    stich[..., :3] = (200, 170, 120)
    neu = effekte.weissabgleich(stich, effekte.weissabgleich_faktoren((200, 170, 120)))[0, 0, :3].astype(int)
    assert neu.max() - neu.min() <= 2


@pytest.mark.parametrize("name", list(effekte.FILTER))
def test_filter(foto, name):
    bild = foto()
    bild[:9, :9, 3] = 0
    neu = effekte.filter_anwenden(bild, name)
    assert neu.shape == bild.shape and neu.dtype == np.uint8
    assert not np.array_equal(neu, bild)
    assert np.array_equal(neu[..., 3], bild[..., 3])
    assert np.array_equal(effekte.filter_anwenden(bild, name, 0), bild)


def test_alles_auf_winzigen_bildern():
    for form in ((1, 1), (1, 40), (3, 2), (17, 9)):
        bild = np.full((*form, 4), 128, np.uint8)
        for name in effekte.FILTER:
            assert effekte.filter_anwenden(bild, name).shape == bild.shape
        for art in geometrie.RAHMEN:
            geometrie.rahmen(bild, art)
        effekte.automatisch(bild)
        effekte.licht(bild, 10, 10, 50, 50)
        effekte.schaerfe(bild, -100)
        effekte.mosaik(bild, 8)
        geometrie.ausrichten(bild, 7)


# ---------------------------------------------------------------- Geometrie

def test_drehen_und_spiegeln(foto):
    bild = foto()
    assert np.array_equal(geometrie.drehen90(geometrie.drehen90(bild), False), bild)
    assert np.array_equal(geometrie.spiegeln(bild)[:, 0], bild[:, -1])


def test_ausrichten_ohne_leere_ecken():
    bild = np.full((300, 500, 4), 200, np.uint8)
    bild[..., 3] = 255
    for grad in (-20, -3, 5, 20):
        neu = geometrie.ausrichten(bild, grad)
        assert neu.shape[0] < 300 and neu.min() >= 199
        b, h = geometrie.innenrechteck(500, 300, grad)
        assert (b, h) == (neu.shape[1], neu.shape[0])


@pytest.mark.parametrize("art", geometrie.RAHMEN)
def test_rahmen_laesst_foto_heil(foto, art):
    bild = foto(603, 401)
    neu, x, y = geometrie.rahmen(bild, art, 5, (10, 20, 30))
    assert np.array_equal(neu[y + 100:y + 300, x + 100:x + 500], bild[100:300, 100:500])


# ---------------------------------------------------------------- Retusche

def test_strich_nur_im_pinsel(foto):
    bild = foto()
    vorher = bild.copy()
    s = retusche.Strich(bild, retusche.quelle_farbe((255, 0, 0)), 10, 1.0, auch_alpha=True)
    s.nach(100, 100)
    s.nach(200, 100)
    assert tuple(bild[100, 150, :3]) == (255, 0, 0)
    assert np.array_equal(bild[130:], vorher[130:])


def test_strich_staut_sich_nicht(foto):
    bild = foto()
    s = retusche.Strich(bild, retusche.quelle_farbe((255, 0, 0)), 10, 1.0, 0.5, auch_alpha=True)
    s.nach(100, 100)
    einmal = bild.copy()
    for _ in range(5):
        s.nach(100, 100)
    assert np.array_equal(bild, einmal)


def test_strich_am_rand_und_ausserhalb(foto):
    bild = foto()
    for name in retusche.EFFEKTPINSEL:
        s = retusche.Strich(bild, retusche.quelle_effekt(bild.copy(), name, 6), 25)
        for punkt in ((-10, -10), (5, 395), (599, 399), (900, 900)):
            s.nach(*punkt)


def test_klonstempel(foto):
    bild = foto()
    alt = bild.copy()
    retusche.Strich(bild, retusche.quelle_versetzt(alt, 200, 50), 12, 1.0).nach(100, 100)
    assert np.array_equal(bild[100, 100], alt[150, 300])


def test_fleck_verschwindet(foto):
    sauber = foto()
    bild = sauber.copy()
    yy, xx = np.mgrid[:400, :600]
    bild[np.hypot(xx - 300, yy - 200) < 9, :3] = (90, 20, 20)
    vorher = np.abs(bild.astype(int) - sauber)[190:210, 290:310].mean()
    retusche.fleck_entfernen(bild, 300, 200, 13)
    assert np.abs(bild.astype(int) - sauber)[190:210, 290:310].mean() < vorher / 6
    for punkt in ((0, 0), (599, 399), (2, 200)):
        retusche.fleck_entfernen(bild, *punkt, 15)


def test_rote_augen():
    bild = np.full((200, 200, 4), 255, np.uint8)
    bild[..., :3] = (224, 172, 145)  # Haut
    yy, xx = np.mgrid[:200, :200]
    bild[np.hypot(xx - 100, yy - 100) < 12, :3] = (210, 40, 45)
    haut = bild.copy()
    assert retusche.rote_augen(bild, 100, 100, 25)
    assert bild[100, 100, 0] < 60
    assert np.array_equal(bild[100, 78], haut[100, 78])
    assert retusche.rote_augen(bild, 30, 30, 20) is None


# ---------------------------------------------------------------- Kombinieren

@pytest.mark.parametrize("anzahl", range(1, 14))
def test_vorlagen_fuellen_die_flaeche(anzahl):
    for felder in kombi.vorlagen_fuer(anzahl):
        assert len(felder) == anzahl or anzahl > 9
        assert len(felder) >= anzahl
        assert sum(b * h for _, _, b, h in felder) == pytest.approx(1, abs=0.35 if anzahl > 9 else 1e-6)


def test_collage(foto):
    neu = kombi.collage([foto(saat=i) for i in range(4)], kombi.VORLAGEN[4][0], 600, 400, 20, (1, 2, 3), 10)
    assert neu.shape == (400, 600, 4) and tuple(neu[5, 5, :3]) == (1, 2, 3) and neu[..., 3].min() == 255


def test_aneinander(foto):
    a, b = foto(200, 100), foto(100, 200, 1)
    assert kombi.aneinander([a, b]).shape[:2] == (200, 500)
    assert kombi.aneinander([a, b], "untereinander").shape[:2] == (500, 200)
    assert kombi.aneinander([a, b], angleichen=False, abstand=10).shape[:2] == (220, 330)
    assert kombi.aneinander([a, b, a], "raster", 2).shape[:2] == (400, 400)


def test_teile_lueckenlos(foto):
    bild = foto(601, 401)
    stuecke = kombi.teile(bild, 3, 4)
    assert len(stuecke) == 12
    zeilen = [np.hstack([s for z, _, s in stuecke if z == i]) for i in (1, 2, 3)]
    assert np.array_equal(np.vstack(zeilen), bild)


# ---------------------------------------------------------------- Umbenennen

def test_umbenennen_und_zurueck(bilder):
    inhalt = {p.name: p.read_bytes() for p in bilder}
    paare = umbenennen.umbenennen(umbenennen.vorschlag(bilder, "nummer", "Ur/laub"))
    assert [b.name for _, b in paare] == ["Ur-laub_001.jpg", "Ur-laub_002.png", "Ur-laub_003.jpg", "Ur-laub_004.webp"]
    umbenennen.umbenennen([(b, a) for a, b in paare])
    assert {p.name: p.read_bytes() for p in bilder[0].parent.iterdir()} == inhalt


def test_umbenennen_tauscht(bilder):
    a, c = bilder[0], bilder[2]
    ia, ic = a.read_bytes(), c.read_bytes()
    umbenennen.umbenennen([(a, c), (c, a)])
    assert (a.read_bytes(), c.read_bytes()) == (ic, ia)


def test_umbenennen_ueberschreibt_nie(bilder):
    fremd = bilder[0].with_name("Neu_001.jpg")
    fremd.write_bytes(b"wichtig")
    paare = umbenennen.vorschlag(bilder[:1], "nummer", "Neu")
    assert paare[0][1].name == "Neu_001_2.jpg"
    with pytest.raises(dateien.BildFehler):
        umbenennen.umbenennen([(bilder[0], fremd)])
    assert fremd.read_bytes() == b"wichtig" and bilder[0].exists()


def test_umbenennen_setzt_bei_fehler_zurueck(bilder, monkeypatch):
    echt, zaehler = umbenennen.os.rename, []

    def kaputt(a, b):
        zaehler.append(1)
        if len(zaehler) == 6:
            raise OSError("Platte weg")
        echt(a, b)
    monkeypatch.setattr(umbenennen.os, "rename", kaputt)
    vorher = sorted(p.name for p in bilder)
    with pytest.raises(dateien.BildFehler):
        umbenennen.umbenennen(umbenennen.vorschlag(bilder, "nummer", "X"))
    assert sorted(p.name for p in bilder[0].parent.iterdir()) == vorher


def test_auto_level_und_kontrast(foto):
    flau = foto()
    flau[..., :3] = flau[..., :3] // 3 + np.array([90, 70, 50], np.uint8)
    kontrast, level = effekte.auto_kontrast(flau), effekte.auto_level(flau)
    assert kontrast[..., :3].std() > flau[..., :3].std() * 1.5
    stich = [np.ptp(b[..., :3].reshape(-1, 3).mean(0)) for b in (flau, level)]
    assert stich[1] < stich[0]
    schwach = effekte.auto_level(flau, 40)
    assert flau[..., :3].std() < schwach[..., :3].std() < level[..., :3].std()
    einfarbig = np.full((20, 20, 4), 130, np.uint8)
    assert np.array_equal(effekte.auto_level(einfarbig), einfarbig)


def test_schwelle(foto):
    assert set(np.unique(effekte.schwelle(foto())[..., :3])) == {0, 255}
