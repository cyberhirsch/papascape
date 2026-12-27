"""Ersatz für xdg-desktop-portal, nur für Tests."""

import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jeepney import DBusAddress, new_method_return, new_signal  # noqa: E402
from jeepney.bus_messages import message_bus  # noqa: E402
from jeepney.io.blocking import Proxy, open_dbus_connection  # noqa: E402

from papascape.kern import portal  # noqa: E402

dienst = open_dbus_connection(bus="SESSION")
Proxy(message_bus, dienst).RequestName(portal.ZIEL)


def bediene():
    for nummer in range(3):
        while True:
            frage = dienst.receive()
            if frage.header.message_type.name == "method_call":
                break
        felder = {k.name: v for k, v in frage.header.fields.items()}
        absender, marke = felder["sender"], frage.body[1]["handle_token"][1]
        pfad = f"{portal.PFAD}/request/{absender[1:].replace('.', '_')}/{marke}"
        dienst.send(new_method_return(frage, "o", (pfad,)))
        antwort = {"Screenshot": {"uri": ("s", Path(sys.argv[1]).as_uri())}, "PickColor": {"color": ("(ddd)", (1.0, 0.5, 0.0))}}
        inhalt = (0, antwort[felder["member"]]) if nummer < 2 else (1, {})
        dienst.send(new_signal(DBusAddress(pfad, interface="org.freedesktop.portal.Request"), "Response", "ua{sv}", inhalt))


threading.Thread(target=bediene, daemon=True).start()
print(portal.bildschirmfoto().shape)
print(portal.farbe())
print(portal.farbe())
