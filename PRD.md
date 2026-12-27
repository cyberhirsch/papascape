# Papascape: Produktanforderungen (PRD)

Stand: 27. Dezember 2026, Version 0.1.1

## Kurzfassung

Papascape ist ein Bildbearbeitungsprogramm für Linux, komplett auf Deutsch und für Menschen ohne Vorkenntnisse. Es
deckt die 33 Aufgaben ab, die im Alltag mit Fotos anfallen, vom Ansehen über Retusche bis zu Collage, GIF und Druck.
Version 0.1.0 enthält alle 33 Funktionen in einer ersten Fassung.

## Problem

Starke Programme wie GIMP oder darktable setzen Fachwissen voraus: Ebenen, Masken, Kurven. Einfache Bildbetrachter
können dafür nur drehen und zuschneiden. Wer unter Linux einen Pickel entfernen, eine Collage machen oder einen Text
auf ein Foto schreiben will, braucht dafür meist mehrere Programme, die oft nur teilweise übersetzt sind.

## Zielgruppe

*Annahme, vom Auftraggeber noch zu bestätigen.*

- **Einsteiger:** möchten ein Foto schnell besser machen und verschicken oder drucken.
- **Familie und Verein:** machen Collagen, Einladungen und GIFs und benennen Urlaubsfotos um.
- **Umsteiger von Windows:** suchen ein Programm, das alles an einem Ort hat.

Nicht die Zielgruppe sind Profis mit Bedarf an Ebenen, CMYK oder 16-Bit-Bearbeitung.

## Ziele

1. Jede Aufgabe ist von der Startseite aus mit einem Klick erreichbar.
2. Kein Originalfoto geht durch ein Versehen verloren.
3. Installation ohne Terminal: herunterladen, doppelt anklicken, loslegen.
4. Alle Texte sind Deutsch und kommen ohne Fachbegriffe aus.

## Grundsätze der Bedienung

- Knöpfe haben immer ein Symbol und ein Wort. Nur allgemein bekannte Zeichen wie Lupe und Pfeil stehen allein.
- Jede Einstellung zeigt ihr Ergebnis sofort im Bild.
- Alles lässt sich zurücknehmen. „Vorher“ zeigt jederzeit das ursprüngliche Foto.
- Wer das Werkzeug wechselt, verliert nichts: Offene Einstellungen werden übernommen.
- Gespeichert wird unter neuem Namen. Das Original wird nur nach ausdrücklicher Bestätigung ersetzt.
- Fehlermeldungen sagen, was los ist und was man tun kann.

## Funktionen

Alle Punkte sind in 0.1.0 enthalten. Mit 0.1.1 kam die Schnellleiste unter dem Foto dazu: Rahmen, Sepia,
Graustufen, Schwarz und Weiß, Negativ, Drehen, Spiegeln, Größe, Helligkeit und Farbe, Auto Level, Auto Kontrast,
Schärfen, Weichzeichnen, Gegenlicht und Filter.

### Grundlegendes

| Nr. | Funktion | So muss es sich verhalten |
| --- | --- | --- |
| 1 | Fotos ansehen | Ordner als Bildübersicht, Vollbild, Blättern mit Pfeiltasten |
| 2 | Diashow | Tempo wählbar, weiche Übergänge, zufällige Reihenfolge, Pause |
| 3 | Mehrere Fotos bearbeiten | Gleiche Einstellungen für alle, Vorschau, Abbrechen; ein kaputtes Foto hält den Rest nicht auf |
| 4 | Umbenennen | Name und Nummer, Aufnahmedatum, davor, dahinter, suchen und ersetzen; Vorschau; Zurücknehmen; überschreibt nie |
| 5 | Dateiformat ändern | JPG, PNG, WebP, TIFF, BMP mit Qualitätsregler |
| 6 | RAW in JPG | Gängige Kameraformate, mit Weißabgleich der Kamera |
| 7 | Collage | Fertige Anordnungen, Fotos ziehen, tauschen und zoomen, Abstand, Ecken, Hintergrund |
| 8 | Aneinanderfügen | Nebeneinander, untereinander oder im Raster |
| 9 | Bild teilen | 1 bis 20 Spalten und Zeilen, ohne Lücken |
| 10 | GIF erstellen | Laufende Vorschau, Tempo, Breite, Endlosschleife |
| 11 | Screenshot | Ganzer Bildschirm oder Bereich, mit Wartezeit |
| 12 | Farbe vom Bildschirm | Lupe, Werte als HEX, RGB und HSL, Verlauf |
| 13 | Drucken | 1 bis 9 Fotos je Seite, feste Fotogrößen, Passbild, auch als PDF |

### Bildbearbeitung

| Nr. | Funktion | So muss es sich verhalten |
| --- | --- | --- |
| 14 | Zuschneiden | Ziehen mit der Maus, feste Seitenverhältnisse |
| 15 | Drehen und spiegeln | Vierteldrehung, spiegeln, schiefes Foto ausrichten ohne leere Ecken |
| 16 | Größe ändern | Freie Eingabe und fertige Größen |
| 17 | Helligkeit und Kontrast | Regler und Ein-Klick-Verbesserung |
| 18 | Farbe und Sättigung | Regler, von Schwarz-Weiß bis kräftig |
| 19 | Weißabgleich | Automatisch, per Klick auf eine weiße Stelle oder von Hand |
| 20 | Gegenlicht | Hellt nur dunkle Bereiche auf |
| 21 | Schärfen und weichzeichnen | Ein Regler für beides |
| 22 | Schwarz-Weiß und Sepia | Teil der Filter, Stärke einstellbar |
| 23 | Filter und Filmeffekte | 19 Filter mit Vorschau am eigenen Foto |
| 24 | Rote Augen | Ein Klick; färbt nur Rot, lässt Haut in Ruhe |
| 25 | Hautunreinheiten und Flecken | Ein Klick je Fleck, dazu Haut glätten |
| 26 | Klonstempel | Rechtsklick setzt die Quelle, links malen |
| 27 | Mosaik | Rechteck aufziehen, Klötzchengröße wählbar |
| 28 | Malen und zeichnen | Pinsel, Stift, Marker, Radierer nur für Gemaltes |
| 29 | Effektpinsel | 9 Effekte für einzelne Stellen |
| 30 | Text | Schrift, Farbe, Umrandung, Schatten; bleibt verschiebbar |
| 31 | Sticker und Sprechblasen | 24 Sticker, 4 Blasenformen, Spitze ziehbar |
| 32 | Formen | 8 Formen, Linie und Füllung einstellbar |
| 33 | Rahmen | 9 Rahmen, Breite und Farbe wählbar |

## Technische Anforderungen

- **System:** 64-Bit-Linux (x86_64) mit glibc 2.34 oder neuer. X11 direkt, Wayland über das Desktop-Portal.
- **Auslieferung:** .deb für Ubuntu, Mint und Debian; AppImage für alle anderen. Beides baut GitHub Actions.
- **Offline:** Das Programm überträgt keine Daten und braucht kein Konto.
- **Tempo:** Regler reagieren auch bei 24 Megapixeln ohne spürbare Verzögerung, weil die Vorschau verkleinert rechnet.
- **Sicherheit der Dateien:** Geschrieben wird erst in eine Hilfsdatei, dann umbenannt. Ein Abbruch zerstört kein Foto.
- **Technik:** Python, Qt (PySide6), OpenCV, Pillow, LibRaw.

## Bekannte Grenzen von 0.1.0

- Texte und Sticker werden fest ins Bild übernommen, sobald man malt, retuschiert oder das Foto dreht.
- Beim Öffnen eines animierten GIFs erscheint nur das erste Bild.
- Bearbeitet wird mit 8 Bit je Farbkanal, auch bei RAW-Fotos.
- Papier ist fest auf A4 eingestellt.
- Screenshots unter Wayland sind nur gegen einen nachgebauten Dienst getestet, noch nicht auf einem echten Desktop.
- Es gibt keine Fassung für ARM-Rechner wie den Raspberry Pi.

## Nicht geplant

Ebenen, CMYK, Videobearbeitung, Cloudspeicher, KI-Bilderzeugung, eine Fassung für Windows oder macOS.

## Woran wir Erfolg erkennen

*Vorschlag, noch nicht gemessen.*

- Fünf Personen ohne Vorkenntnisse schaffen „Foto öffnen, zuschneiden, Text einfügen, speichern“ ohne Hilfe in unter
  drei Minuten.
- Kein gemeldeter Fall eines verlorenen Originalfotos.
- Start in unter drei Sekunden auf einem fünf Jahre alten Laptop.

## Nächste Schritte

1. **0.1.x:** Auf echten Rechnern mit Ubuntu, Mint und Fedora ausprobieren, Fehler beheben, echten Drucker testen.
2. **0.2:** Eigene Einstellungen für die Stapelbearbeitung merken, Wasserzeichen, weitere Papiergrößen.
3. **0.3:** Texte und Sticker auch nach Retusche verschiebbar, Projekte speichern, Flatpak.

## Offene Fragen

- Für wen genau ist Papascape gedacht, und wer probiert es als Erstes aus?
- Welche Linux-Distribution hat Vorrang beim Testen?
- Passt die Lizenz GPL-3.0? Sie wurde gewählt, weil mitgelieferte Bausteine für HEIC-Fotos unter der GPL stehen.
