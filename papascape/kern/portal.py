"""Bildschirmfoto und Farbwahl unter Wayland über das XDG-Desktop-Portal.

Unter Wayland darf kein Programm den Bildschirm selbst lesen. Stattdessen fragt
man das Portal, das bei Bedarf den Benutzer um Erlaubnis bittet.
"""

from __future__ import annotations

import time
import uuid
from pathlib import Path
from urllib.parse import unquote, urlparse

from .dateien import BildFehler

ZIEL = "org.freedesktop.portal.Desktop"
PFAD = "/org/freedesktop/portal/desktop"


def _frage(methode: str, optionen: dict, wartezeit=120) -> dict | None:
    """Ruft org.freedesktop.portal.Screenshot auf. None heißt: Benutzer hat abgebrochen."""
    from jeepney import DBusAddress, MatchRule, new_method_call
    from jeepney.bus_messages import message_bus
    from jeepney.io.blocking import Proxy, open_dbus_connection
    from jeepney.wrappers import DBusErrorResponse, unwrap_msg

    try:
        verbindung = open_dbus_connection(bus="SESSION")
    except (OSError, KeyError) as fehler:
        raise BildFehler("Der Bildschirm lässt sich hier nicht aufnehmen (kein Desktop-Dienst gefunden).") from fehler
    try:
        marke = "papascape" + uuid.uuid4().hex[:10]
        absender = verbindung.unique_name.lstrip(":").replace(".", "_")
        antwort = f"{PFAD}/request/{absender}/{marke}"
        regel = MatchRule(type="signal", interface="org.freedesktop.portal.Request", member="Response", path=antwort)
        Proxy(message_bus, verbindung).AddMatch(regel)
        adresse = DBusAddress(PFAD, bus_name=ZIEL, interface="org.freedesktop.portal.Screenshot")
        with verbindung.filter(regel) as schlange:
            try:
                unwrap_msg(verbindung.send_and_get_reply(new_method_call(
                    adresse, methode, "sa{sv}", ("", {"handle_token": ("s", marke), **optionen})), timeout=30))
                nachricht = verbindung.recv_until_filtered(schlange, timeout=wartezeit)
            except DBusErrorResponse as fehler:
                raise BildFehler("Dein Desktop bietet keine Bildschirmaufnahme für Programme an. "
                                 "Installiere „xdg-desktop-portal“ für deinen Desktop.") from fehler
            except TimeoutError as fehler:
                raise BildFehler("Dein Desktop hat nicht geantwortet.") from fehler
        code, ergebnis = nachricht.body
        if code == 1:
            return None
        if code != 0:
            raise BildFehler("Dein Desktop hat die Aufnahme abgelehnt.")
        return {name: wert[1] for name, wert in ergebnis.items()}
    finally:
        verbindung.close()


def bildschirmfoto():
    from .dateien import lade_bild

    ergebnis = _frage("Screenshot", {"interactive": ("b", False), "modal": ("b", False)})
    if ergebnis is None:
        return None
    pfad = Path(unquote(urlparse(ergebnis["uri"]).path))
    bild = lade_bild(pfad)
    try:
        # Zwischendatei des Portals wieder wegräumen, sonst sammelt sie sich im Bilderordner
        if time.time() - pfad.stat().st_mtime < 120:
            pfad.unlink()
    except OSError:
        pass
    return bild


def farbe():
    ergebnis = _frage("PickColor", {})
    if ergebnis is None:
        return None
    return tuple(min(255, max(0, round(w * 255))) for w in ergebnis["color"])
