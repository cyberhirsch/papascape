# Papascape

Ein einfaches Bildbearbeitungsprogramm auf Deutsch für Linux. Große beschriftete Knöpfe, keine Fachsprache, und das
Originalfoto bleibt immer erhalten.

## Installieren

Die fertigen Dateien liegen unter **Releases**. Einzelne Bauergebnisse findest du unter **Actions** beim jeweiligen
Lauf als „papascape-linux“.

**Ubuntu, Linux Mint, Debian:** `papascape_…_amd64.deb` herunterladen und doppelt anklicken, oder:

```
sudo apt install ./papascape_0.1.1_amd64.deb
```

**Andere Distributionen:** `Papascape-…-x86_64.AppImage` herunterladen, in den Dateieigenschaften „Als Programm
ausführen“ erlauben und doppelt anklicken. Unter „Hilfe“ kannst du es ins Startmenü eintragen.

Voraussetzung ist ein 64-Bit-PC (x86_64) mit einer Distribution ab etwa 2022 (glibc 2.34 oder neuer, zum Beispiel
Ubuntu 22.04, Debian 12, Fedora 35).

## Was es kann

| Bereich | Funktionen |
| --- | --- |
| Fotos | ansehen, Diashow, umbenennen, drucken, als PDF speichern |
| Umwandeln | JPG, PNG, WebP, TIFF, BMP; öffnet auch GIF, HEIC, AVIF und RAW |
| Mehrere Fotos | alle gleich bearbeiten, Collage, aneinanderfügen, GIF erstellen |
| Schnellleiste | die häufigsten Aufgaben direkt unter dem Foto, mit einem Klick |
| Bearbeiten | zuschneiden, drehen, spiegeln, ausrichten, Größe, Licht, Gegenlicht, Farbe, Weißabgleich, Schärfe |
| Effekte | 19 Filter, 9 Rahmen, Effektpinsel |
| Retusche | Flecken, Haut, rote Augen, Klonstempel, Mosaik |
| Einfügen | Text, 24 Sticker, Sprechblasen, Formen, Pinsel |
| Bildschirm | Bildschirmfoto, Farbpipette (X11 und Wayland) |

Was das Programm werden soll und was noch fehlt, steht im [PRD](PRD.md).

## Aus dem Quellcode starten

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m papascape
```

Tests: `.venv/bin/pip install pytest && .venv/bin/python -m pytest`

## Selbst bauen

`paket/bauen.sh` erzeugt AppImage und .deb in `dist/`. GitHub macht das bei jedem Push von selbst. Ein Tag wie `v0.1.1`
veröffentlicht die Dateien zusätzlich als Release.

## Aufbau

- `papascape/kern`: Bildverarbeitung ohne Oberfläche
- `papascape/ui`: Oberfläche mit Qt (PySide6)
- `papascape/daten`: Symbole, Sticker, Schriften

## Lizenz

GPL-3.0, siehe [LICENSE](LICENSE). Symbole von [Lucide](https://lucide.dev) (ISC), Schriften unter der SIL Open Font
License, Hinweise liegen jeweils daneben.
