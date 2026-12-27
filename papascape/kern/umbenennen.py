"""Fotos sicher umbenennen: nichts wird überschrieben, alles lässt sich zurücknehmen."""

from __future__ import annotations

import os
import uuid
from datetime import datetime
from pathlib import Path

from .dateien import BildFehler, aufnahmedatum


def saeubern(name: str) -> str:
    """Entfernt Zeichen, die in Dateinamen Ärger machen (auch auf USB-Sticks)."""
    name = "".join("-" if z in '/\\:*?"<>|' or ord(z) < 32 else z for z in name)
    return name.strip().lstrip(".")


def vorschlag(pfade, art: str, text: str = "", start: int = 1, stellen: int = 3,
              suchen: str = "", ersetzen: str = "") -> list[tuple[Path, Path]]:
    """art: 'nummer', 'datum', 'davor', 'dahinter' oder 'ersetzen'."""
    paare = []
    belegt = set()
    quellen = {Path(p) for p in pfade}
    text = saeubern(text) if text.strip() else ""
    for i, pfad in enumerate(map(Path, pfade)):
        nummer = str(start + i).zfill(stellen)
        stamm = pfad.stem
        if art == "nummer":
            neu = f"{text}_{nummer}" if text else nummer
        elif art == "datum":
            tag = aufnahmedatum(pfad)
            if not tag:
                try:
                    tag = datetime.fromtimestamp(pfad.stat().st_mtime).strftime("%Y-%m-%d")
                except OSError:
                    tag = "ohne-Datum"
            neu = "_".join(t for t in (tag, text, nummer) if t)
        elif art == "davor":
            neu = f"{text}{stamm}"
        elif art == "dahinter":
            neu = f"{stamm}{text}"
        else:
            neu = stamm.replace(suchen, saeubern(ersetzen) if ersetzen else "") if suchen else stamm
        neu = neu or stamm
        ziel = pfad.with_name(neu + pfad.suffix)
        zaehler = 2
        while ziel in belegt or (ziel.exists() and ziel not in quellen):
            ziel = pfad.with_name(f"{neu}_{zaehler}{pfad.suffix}")
            zaehler += 1
        belegt.add(ziel)
        paare.append((pfad, ziel))
    return paare


def umbenennen(paare) -> list[tuple[Path, Path]]:
    """Zwei Schritte über Hilfsnamen, damit auch Tausch (a->b, b->a) klappt.

    Geht etwas schief, werden alle Dateien auf den alten Namen zurückgesetzt.
    """
    paare = [(Path(a), Path(b)) for a, b in paare if Path(a) != Path(b)]
    quellen = {a for a, _ in paare}
    ziele = [b for _, b in paare]
    if len(set(ziele)) != len(ziele):
        raise BildFehler("Zwei Fotos würden denselben Namen bekommen.")
    for _, ziel in paare:
        if ziel.exists() and ziel not in quellen:
            raise BildFehler(f"„{ziel.name}“ gibt es schon.")
    erledigt: list[tuple[Path, Path]] = []  # (jetzt, früher)
    kennung = uuid.uuid4().hex[:8]
    try:
        zwischen = []
        for i, (alt, neu) in enumerate(paare):
            hilf = alt.with_name(f".papascape-{kennung}-{i}{alt.suffix}")
            os.rename(alt, hilf)
            erledigt.append((hilf, alt))
            zwischen.append((hilf, neu))
        for i, (hilf, neu) in enumerate(zwischen):
            if neu.exists():
                raise FileExistsError(neu.name)
            os.rename(hilf, neu)
            erledigt[i] = (neu, erledigt[i][1])
    except OSError as fehler:
        # erst alle auf Hilfsnamen, dann zurück: so blockieren sie sich nicht gegenseitig
        rueck = []
        for i, (jetzt, frueher) in enumerate(erledigt):
            hilf = frueher.with_name(f".papascape-{kennung}-r{i}{frueher.suffix}")
            os.rename(jetzt, hilf)
            rueck.append((hilf, frueher))
        for hilf, frueher in rueck:
            os.rename(hilf, frueher)
        raise BildFehler(f"Umbenennen ging nicht, alle Namen sind wie vorher ({fehler}).") from fehler
    return paare
