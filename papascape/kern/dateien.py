"""Bilder laden und speichern.

Im ganzen Programm ist ein Bild ein numpy-Feld (Höhe, Breite, 4) in RGBA
mit 8 Bit je Kanal und Farbraum sRGB.
"""

from __future__ import annotations

import io
import os
import re
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, ImageOps

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:  # HEIC-Bilder gehen dann nicht, alles andere schon
    pillow_heif = None

Image.MAX_IMAGE_PIXELS = 400_000_000

RAW_ENDUNGEN = {
    ".3fr", ".arw", ".cr2", ".cr3", ".crw", ".dcr", ".dng", ".erf", ".kdc",
    ".mef", ".mos", ".mrw", ".nef", ".nrw", ".orf", ".pef", ".raf", ".raw",
    ".rw2", ".rwl", ".sr2", ".srf", ".srw", ".x3f",
}
BILD_ENDUNGEN = {
    ".jpg", ".jpeg", ".jpe", ".png", ".webp", ".gif", ".bmp", ".tif",
    ".tiff", ".heic", ".heif", ".avif", ".ico", ".ppm",
}
ALLE_ENDUNGEN = BILD_ENDUNGEN | RAW_ENDUNGEN

# Anzeigename -> (Endung, Pillow-Name)
FORMATE = {
    "JPG (für fast alles)": (".jpg", "JPEG"),
    "PNG (verlustfrei, mit Transparenz)": (".png", "PNG"),
    "WebP (klein, fürs Internet)": (".webp", "WEBP"),
    "TIFF (für Druckereien)": (".tif", "TIFF"),
    "BMP (für alte Programme)": (".bmp", "BMP"),
}
PILLOW_NAMEN = {
    ".jpg": "JPEG", ".jpeg": "JPEG", ".jpe": "JPEG", ".png": "PNG",
    ".webp": "WEBP", ".tif": "TIFF", ".tiff": "TIFF", ".bmp": "BMP",
    ".gif": "GIF",
}


class BildFehler(Exception):
    """Fehler mit einer Meldung, die direkt angezeigt werden kann."""


def ist_bild(pfad) -> bool:
    return Path(pfad).suffix.lower() in ALLE_ENDUNGEN


def ist_raw(pfad) -> bool:
    return Path(pfad).suffix.lower() in RAW_ENDUNGEN


def dateifilter() -> str:
    muster = " ".join(f"*{e} *{e.upper()}" for e in sorted(ALLE_ENDUNGEN))
    roh = " ".join(f"*{e} *{e.upper()}" for e in sorted(RAW_ENDUNGEN))
    return f"Alle Bilder ({muster});;RAW-Fotos ({roh});;Alle Dateien (*)"


def natuerlich(text) -> list:
    """Sortierschlüssel: Bild2 kommt vor Bild10."""
    return [(0, int(t), "") if t.isdigit() else (1, 0, t)
            for t in re.split(r"(\d+)", str(text).lower()) if t]


def bilder_im_ordner(ordner) -> list[Path]:
    try:
        eintraege = [p for p in Path(ordner).iterdir()
                     if not p.name.startswith(".") and ist_bild(p) and p.is_file()]
    except OSError:
        return []
    return sorted(eintraege, key=lambda p: natuerlich(p.name))


def _nach_srgb(bild: Image.Image) -> Image.Image:
    profil = bild.info.get("icc_profile")
    if bild.mode in ("RGB", "RGBA", "CMYK", "L") and profil:
        try:
            quelle = ImageCms.ImageCmsProfile(io.BytesIO(profil))
            ziel = ImageCms.createProfile("sRGB")
            if bild.mode == "RGBA":
                alpha = bild.getchannel("A")
                bild = ImageCms.profileToProfile(bild.convert("RGB"), quelle, ziel, outputMode="RGB")
                bild.putalpha(alpha)
            elif bild.mode != "L":
                bild = ImageCms.profileToProfile(bild, quelle, ziel, outputMode="RGB")
        except (ImageCms.PyCMSError, OSError, ValueError):
            pass  # kaputtes Profil: Farben unverändert übernehmen
    return bild


def aus_pillow(bild: Image.Image) -> np.ndarray:
    if bild.mode in ("I;16", "I;16B", "I;16L", "I"):
        werte = np.asarray(bild).astype(np.float32)
        if werte.max(initial=0) > 255:
            werte = werte / 257.0
        bild = Image.fromarray(np.clip(werte, 0, 255).astype(np.uint8))
    elif bild.mode == "F":
        bild = Image.fromarray(np.clip(np.asarray(bild), 0, 255).astype(np.uint8))
    return np.array(bild.convert("RGBA"))


def nach_pillow(feld: np.ndarray, hintergrund=(255, 255, 255)) -> Image.Image:
    """RGBA-Feld in ein RGB-Bild; Durchsichtiges wird mit ``hintergrund`` gefüllt."""
    if feld[..., 3].min(initial=255) == 255:
        return Image.fromarray(np.ascontiguousarray(feld[..., :3]))
    vorn = Image.fromarray(np.ascontiguousarray(feld))
    hinten = Image.new("RGBA", vorn.size, tuple(hintergrund) + (255,))
    hinten.alpha_composite(vorn)
    return hinten.convert("RGB")


def _raw_oeffnen(pfad, schnell: bool):
    try:
        import rawpy
    except ImportError as fehler:
        raise BildFehler("RAW-Fotos können hier nicht geöffnet werden (rawpy fehlt).") from fehler
    try:
        with rawpy.imread(str(pfad)) as roh:
            if schnell:
                try:
                    vorschau = roh.extract_thumb()
                    if vorschau.format == rawpy.ThumbFormat.JPEG:
                        bild = Image.open(io.BytesIO(vorschau.data))
                        gedreht = ImageOps.exif_transpose(bild)
                        # Manche Kameras speichern die Drehung nur in der RAW-Datei
                        if gedreht.size == bild.size and roh.sizes.flip in (3, 5, 6):
                            grad = {3: 180, 5: 90, 6: -90}[roh.sizes.flip]
                            if roh.sizes.flip == 3 or bild.width > bild.height:
                                gedreht = gedreht.rotate(grad, expand=True)
                        return gedreht
                    return Image.fromarray(vorschau.data)
                except (rawpy.LibRawError, OSError):
                    pass
            return Image.fromarray(roh.postprocess(use_camera_wb=True, output_bps=8,
                                                   half_size=schnell))
    except rawpy.LibRawError as fehler:
        raise BildFehler(f"„{Path(pfad).name}“ ist kein lesbares RAW-Foto.") from fehler


def lade_bild(pfad, max_kante: int | None = None) -> np.ndarray:
    """Lädt ein Bild. Mit ``max_kante`` schnell und verkleinert (für Vorschauen)."""
    pfad = Path(pfad)
    try:
        if ist_raw(pfad):
            bild = _raw_oeffnen(pfad, schnell=max_kante is not None)
        else:
            with Image.open(pfad) as datei:
                if max_kante and datei.format == "JPEG":
                    datei.draft("RGB", (max_kante, max_kante))
                datei.load()
                bild = _nach_srgb(datei)
                bild = ImageOps.exif_transpose(bild)
        if max_kante and max(bild.size) > max_kante:
            if bild.mode not in ("RGB", "RGBA", "L"):
                bild = bild.convert("RGBA")
            bild.thumbnail((max_kante, max_kante), Image.Resampling.BILINEAR, reducing_gap=2.0)
        return aus_pillow(bild)
    except BildFehler:
        raise
    except FileNotFoundError as fehler:
        raise BildFehler(f"„{pfad.name}“ wurde nicht gefunden.") from fehler
    except PermissionError as fehler:
        raise BildFehler(f"„{pfad.name}“ darf nicht gelesen werden.") from fehler
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as fehler:
        raise BildFehler(f"„{pfad.name}“ konnte nicht geöffnet werden.") from fehler
    except MemoryError as fehler:
        raise BildFehler(f"„{pfad.name}“ ist zu groß für den Arbeitsspeicher.") from fehler


def lies_exif(pfad) -> bytes | None:
    """EXIF-Daten (Aufnahmedatum, Kamera, Ort) zum Weitergeben an die neue Datei."""
    try:
        if ist_raw(pfad):
            return None
        with Image.open(pfad) as datei:
            exif = datei.getexif()
            if not exif:
                return None
            exif[0x0112] = 1  # Drehung steckt schon in den Bildpunkten
            return exif.tobytes()
    except Exception:  # EXIF ist Beiwerk und darf das Speichern nie verhindern
        return None


def aufnahmedatum(pfad) -> str | None:
    """Aufnahmedatum als JJJJ-MM-TT, wenn das Foto eines enthält."""
    try:
        with Image.open(pfad) as datei:
            exif = datei.getexif()
            wert = exif.get_ifd(0x8769).get(0x9003) or exif.get(0x0132)
        treffer = re.match(r"(\d{4})[:\-](\d{2})[:\-](\d{2})", str(wert or ""))
        if treffer and treffer.group(1) != "0000":
            return "-".join(treffer.groups())
    except Exception:
        pass
    return None


_SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def _sicher_schreiben(pfad: Path, schreiben):
    """Erst in eine Hilfsdatei, dann umbenennen: ein Abbruch zerstört nie ein Foto."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    nummer, hilfsname = tempfile.mkstemp(prefix=".papascape-", suffix=pfad.suffix, dir=pfad.parent)
    try:
        with os.fdopen(nummer, "wb") as datei:
            schreiben(datei)
        if pfad.exists():
            rechte = pfad.stat().st_mode & 0o777
        else:
            maske = os.umask(0)
            os.umask(maske)
            rechte = 0o666 & ~maske
        try:
            os.chmod(hilfsname, rechte)
        except OSError:
            pass  # z. B. FAT-USB-Sticks kennen keine Rechte
        os.replace(hilfsname, pfad)
    except BaseException:
        if os.path.exists(hilfsname):
            os.unlink(hilfsname)
        raise


def speichere_bild(feld: np.ndarray, pfad, qualitaet: int = 92, exif: bytes | None = None) -> Path:
    pfad = Path(pfad)
    art = PILLOW_NAMEN.get(pfad.suffix.lower())
    if art is None:
        raise BildFehler(f"Das Format „{pfad.suffix}“ kann Papascape nicht speichern.")
    zusatz: dict = {}
    if art in ("PNG", "WEBP", "TIFF", "GIF") and feld[..., 3].min(initial=255) < 255:
        bild = Image.fromarray(np.ascontiguousarray(feld))
    else:
        bild = nach_pillow(feld)
    if art == "JPEG":
        zusatz = {"quality": qualitaet, "subsampling": 0 if qualitaet >= 90 else 2, "optimize": True}
    elif art == "WEBP":
        zusatz = {"quality": qualitaet, "method": 4}
        if max(bild.size) > 16383:
            raise BildFehler("WebP erlaubt höchstens 16383 Bildpunkte je Seite. Nimm JPG oder PNG.")
    elif art == "TIFF":
        zusatz = {"compression": "tiff_lzw"}
    if art in ("JPEG", "PNG", "WEBP", "TIFF"):
        zusatz["icc_profile"] = _SRGB
    if exif and art in ("JPEG", "PNG", "WEBP"):
        zusatz["exif"] = exif

    try:
        _sicher_schreiben(pfad, lambda datei: bild.save(datei, art, **zusatz))
    except PermissionError as fehler:
        raise BildFehler(f"In den Ordner „{pfad.parent}“ darf nicht gespeichert werden.") from fehler
    except (OSError, ValueError) as fehler:
        raise BildFehler(f"„{pfad.name}“ konnte nicht gespeichert werden: {fehler}") from fehler
    return pfad


def freier_name(pfad) -> Path:
    """Hängt _2, _3 … an, bis es noch keine Datei mit dem Namen gibt."""
    pfad = Path(pfad)
    if not pfad.exists():
        return pfad
    nummer = 2
    while (neu := pfad.with_name(f"{pfad.stem}_{nummer}{pfad.suffix}")).exists():
        nummer += 1
    return neu


def speichere_gif(bilder: list[np.ndarray], pfad, dauer_ms: int = 500, endlos: bool = True) -> Path:
    if not bilder:
        raise BildFehler("Für ein GIF braucht es mindestens ein Bild.")
    pfad = Path(pfad)
    einzel = [nach_pillow(b).quantize(256, method=Image.Quantize.MEDIANCUT,
                                      dither=Image.Dither.FLOYDSTEINBERG) for b in bilder]
    zusatz = {"loop": 0} if endlos else {}
    try:
        _sicher_schreiben(pfad, lambda datei: einzel[0].save(
            datei, "GIF", save_all=True, append_images=einzel[1:], duration=max(20, dauer_ms),
            disposal=1, **zusatz))
    except OSError as fehler:
        raise BildFehler(f"Das GIF konnte nicht gespeichert werden: {fehler}") from fehler
    return pfad
