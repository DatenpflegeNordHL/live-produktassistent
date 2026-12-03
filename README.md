# KI-Produktassistent für Whatnot-Liveshows (Prototyp)

Der Prototyp zeigt den Kern der Kette: Bild oder Video → Artikelwechsel erkennen → Produkt erkennen → Zusammenfassung mit höchstens 150 Zeichen → Chat-Nachricht mit `/announce`. Dazu die Pflichten: Preis nur mit angegebener Quelle, keine doppelten Nachrichten, Unsicher-Fall, Protokoll je Artikel, Korrigieren und Überspringen.

**Whatnot ist simuliert.** Der Prototyp sendet nichts an Whatnot; die Nachricht landet in der Konsole und in einer Datei. Warum, steht in [docs/machbarkeit-whatnot.md](docs/machbarkeit-whatnot.md).

## Start

Voraussetzungen: Python ab 3.9 und [ffmpeg](https://ffmpeg.org) (macOS: `brew install ffmpeg`). Getestet unter macOS mit Python 3.9.6. Windows und Linux sind nicht getestet; unter Windows heißt der Befehl meist `py` statt `python3`. Für den Demo-Modus und die Tests ist kein Paket zu installieren. ffmpeg wird als eigenes Programm aufgerufen, nicht eingebunden; getestet mit ffmpeg 9.0.2. ffmpeg steht unter der LGPL 2.1 oder später. Einige optionale Teile stehen unter der GPL 2 oder später; sind sie im Build enthalten, gilt die GPL für das ganze ffmpeg (Quelle: https://ffmpeg.org/legal.html, abgerufen 02.12.2026).

```bash
python3 -m unittest discover -s tests -v
```

```bash
python3 -m assistent beispiele/bilder --auto --ausgabe ausgabe/bilder
```

```bash
python3 -m assistent beispiele/show.mp4 --auto --ausgabe ausgabe/video
```

Ohne `--auto` fragt der Assistent je neuem Artikel nach. Nur ein leeres Enter sendet; `k` korrigiert, `u` überspringt, jede andere Eingabe fragt neu. Dubletten werden ohne Rückfrage übersprungen.

```bash
python3 -m assistent beispiele/bilder --ausgabe ausgabe/interaktiv
```

Chat und Protokoll liegen danach im jeweiligen Ordner unter `ausgabe/` (`chat.txt`, `protokoll.jsonl`). Ein fertiger Lauf über die Beispielbilder ist eingecheckt: [beispiele/ausgabe/chat.txt](beispiele/ausgabe/chat.txt) und [beispiele/ausgabe/protokoll.jsonl](beispiele/ausgabe/protokoll.jsonl).

## Was die Beispiele zeigen

Sechs selbst gezeichnete Bilder erfundener Produkte, dazu dasselbe als Video (`beispiele/show.mp4`, 18 Sekunden):

| Bild | Ergebnis | zeigt |
|---|---|---|
| 01 Heißluftfritteuse | gesendet, mit „Original-UVP“ | Normalfall |
| 02 dieselbe, leicht verschoben | kein neuer Artikel | Artikelwechsel-Erkennung |
| 03 Kopfhörer | gesendet, mit „Händlerpreis“ | Preisart aus den Produktdaten |
| 04 unscharfes Produkt | **unsicher**, nicht gesendet | Fehlererkennung |
| 05 Thermobecher | gesendet, **ohne Preis** | Preisquelle steht nicht in der Quellenliste |
| 06 Heißluftfritteuse, später noch einmal | **Dublette**, nicht gesendet | keine doppelten Nachrichten |

## Mit eigenen Bildern und Videos

Jeder Ordner mit Bildern (PNG, JPG, WebP, GIF) oder jede Videodatei funktioniert als Quelle. Aus einem Video nimmt der Prototyp ein Bild je Sekunde; ein Artikel, der kürzer als eine Sekunde zu sehen ist, kann deshalb entfallen. Ein defektes oder leeres Bild in einem Ordner bricht den Lauf nicht ab, sondern steht mit Status `fehler` im Protokoll. Ein Video, das sich nicht lesen lässt, beendet den Lauf mit einer Meldung, bevor etwas gesendet wird.

- **Ohne API-Schlüssel (Demo-Modus)** werden nur die Beispielbilder „erkannt“: Der Demo-Modus ordnet ein Bild dem ähnlichsten Beispielbild zu und liest eine vorbereitete Antwort aus `beispiele/erkennung-demo.json`. Jedes andere Bild ist **unsicher** und wird nicht gesendet. Ohne `--auto` lässt es sich mit `k` von Hand korrigieren (`Marke; Modell; Variante`) und danach senden.
- **Mit eigenem API-Schlüssel** erkennt Claude das Produkt im Bild (Abschnitt „Erkennung mit Claude“).
- **Eigene Produktdaten und Preise** stehen in `beispiele/produktdaten.json` (Bezeichnung, Merkmale, Preis, Quellen) oder in einer eigenen Datei, die mit `--produktdaten DATEI` gewählt wird. Ein Preis erscheint nur, wenn seine Quelle (`quelle_url`) unter `quellen` angegeben ist; sonst fehlt er im Text. Der Prototyp prüft nicht, ob der Betrag auf dieser Seite steht.

## Erkennung mit Claude

```bash
cp .env.example .env
```

Den eigenen API-Schlüssel von Anthropic in `.env` eintragen. Die Erkennung braucht Python ab 3.10 und das Paket `anthropic` (Version in `requirements-live.txt`), zum Beispiel mit [uv](https://docs.astral.sh/uv/):

```bash
uv run --no-project --python 3.12 --with-requirements requirements-live.txt python -m assistent beispiele/bilder --erkennung claude
```

Was dabei passiert:

- **Die Bilder gehen an Anthropic.** Jedes Bild, an dem ein neuer Artikel beginnt, wird verkleinert (höchstens 1280 Pixel an der langen Seite) an die Claude-API geschickt. Die übrigen Videobilder bleiben auf dem Rechner.
- **Es braucht einen eigenen Schlüssel, und die Kosten trägt der Schlüsselinhaber.** Was ein Bild kostet, steht in [docs/kosten.md](docs/kosten.md).
- **Höchstens 20 bezahlte Erkennungen je Lauf.** Vor dem ersten Aufruf nennt der Prototyp die Zahl der Erkennungen und die geschätzten Kosten. Sind es mehr als erlaubt, bricht er ab, bevor ein Bild verschickt wird. Die Grenze lässt sich mit `--max-erkennungen` ändern. Mit einer größeren `--schwelle` werden weniger Artikelwechsel erkannt.
- Aus `.env` wird nur `ANTHROPIC_API_KEY` gelesen. Ist in der Umgebung `ANTHROPIC_BASE_URL` gesetzt, sendet das SDK an diese Adresse.
- Ohne Schlüssel bricht der Aufruf mit einem Hinweis ab; ohne `--erkennung claude` läuft der Demo-Modus.

**Die Erkennung mit Claude ist noch nicht mit echten Produktfotos getestet.** Geprüft ist, dass das Bild richtig vorbereitet und die Antwort richtig ausgewertet wird, mit nachgebildeten Antworten. Wie gut Claude die eigenen Produkte erkennt, zeigt erst ein Lauf mit eigenen Fotos.

## Neue Show oder Neustart

Ein Ausgabeordner gehört zu einer Show. Startet der Assistent mit demselben Ordner neu, etwa nach einem Absturz, hängt er an Chat und Protokoll an und übernimmt die schon gesendeten Produkte: Nichts wird ein zweites Mal angekündigt. Für eine neue Show einen neuen Ordner wählen oder `--neu` angeben. `--neu` benennt `chat.txt` und `protokoll.jsonl` mit Zeitstempel um, löscht nichts und beginnt leer; damit endet aber auch der Dublettenschutz der bisherigen Show.

## Architektur

Alles liegt in `assistent/` und kommt im Demo-Modus mit der Standardbibliothek aus. `bilder.py` lässt ffmpeg jedes Bild auf 16 × 16 Farbpunkte verkleinern und meldet einen Artikelwechsel, sobald sich das Bild deutlich vom ersten Bild des laufenden Artikels unterscheidet; bei Videos geschieht das in einem Durchlauf. `erkennung.py` erkennt das Produkt, entweder mit vorbereiteten Antworten (Demo) oder mit Claude; beide haben dieselbe Schnittstelle und sind austauschbar. `produktdaten.py` liefert Bezeichnung, Merkmale und Preis aus einer lokalen Datei. `text.py` setzt die Zusammenfassung im Code zusammen, damit die Zeichengrenze und die Preisregel hart prüfbar sind. `kette.py` steuert den Ablauf je Artikel, `chat.py` schreibt die simulierte Chat-Nachricht und das Protokoll.

| Pflicht | Umsetzung |
|---|---|
| höchstens 150 Zeichen | Merkmale fallen von hinten weg; reicht das nicht, wird der Name gekürzt, ohne ein Zeichen (Emoji, Flagge, Akzent) zu zerteilen; `pruefe()` verweigert alles darüber, auch der Chat selbst |
| keine erfundenen Preise | Preis nur aus dem Preisfeld mit Betrag, Währung EUR, Preisart und angegebener Quelle; preisähnlicher Text in Marke, Bezeichnung oder Merkmalen („nur 99,99 €“, „UVP 120“) fällt weg |
| keine doppelten Nachrichten | Schlüssel aus Marke, Modell und Variante; Schreibweisen wie „Air-Crisp“ und „AirCrisp“ gelten als gleich; gilt auch über einen Neustart |
| uneindeutige Produkte | alles außer Sicherheit „hoch“ mit Marke und Modell gilt als unsicher und wird nie automatisch gesendet, ebenso ein Produkt mit einem unvollständigen Emoji in Marke, Modell oder Variante |
| Protokoll | eine JSON-Zeile je Artikel, auch bei Fehlern: Erkennung, Produktdaten mit Quellen, Text, Status, Dauer je Schritt; wird nie geleert |
| korrigieren oder überspringen | Abfrage in der Konsole; nach einer Korrektur werden Produktdaten und Dublettenschutz neu geprüft, der Stand davor bleibt im Protokoll |
| Befehle im Text | ein Schrägstrich am Wortanfang wird entfernt, damit kein zweiter Chat-Befehl entsteht |

## Im Prototyp

- Artikelwechsel im Video erkennen
- Marke, Modell, Variante erkennen (*)
- sichtbare Merkmale erfassen und protokollieren (*)
- Kurztext aus Name, Eigenschaften, Preis
- höchstens 150 Zeichen
- kein Preis ohne Quelle
- keine doppelte Nachricht für dasselbe erkannte Produkt (Marke, Modell, Variante)
- Unsicheres zurückhalten
- Protokoll
- Korrigieren oder Überspringen
- ohne Rückfrage senden (simuliert), Unsicheres wird nie automatisch gesendet

(*) Über Claude mit eigenem API-Schlüssel. Die Erkennung mit Claude ist noch nicht mit echten Produktfotos getestet.

## So soll es weitergehen

Die sieben Punkte in der Tabelle unten sind im Prototyp nicht enthalten und gehören zum Auftrag. Die Tabelle zeigt, wie der Ablauf gedacht ist; die Einzelheiten werden gemeinsam festgelegt, sobald die offenen Fragen unten geklärt sind.

In einer Show soll es so laufen: Der Assistent sieht das Bild mit, erkennt einen neuen Artikel und sucht die Daten dazu. Er prüft den Preis an der Quelle und schlägt einen Text mit höchstens 150 Zeichen vor. Ist etwas unklar, sendet er nichts und meldet es dem Moderator.

| Punkt | Gedachter Ablauf | Fertig, wenn |
|---|---|---|
| den laufenden Stream anbinden | Der Assistent liest das Bild auf dem Rechner mit, der die Show sendet, nicht bei Whatnot. Wird nur mit dem Handy gesendet, ist der Weg zuerst zu klären. | Die Artikelwechsel einer Testshow kommen ohne Zwischenschritt an. |
| Produktdaten im Netz recherchieren | Erst nach sicherer Erkennung. Gesucht werden Bezeichnung und wichtigste Eigenschaften; Herstellerangaben haben Vorrang. | Jede Angabe hat eine Quelle oder fehlt. |
| UVP und Händlerpreis recherchieren | Beide werden getrennt gesucht und getrennt benannt. Aus einem Händlerpreis wird nie eine UVP. | Die Preisart stimmt bei einer vereinbarten Artikelliste. |
| Preise an der Quelle prüfen | Vor der Übernahme wird nachgesehen, ob der Betrag für genau dieses Modell auf der Seite steht. Sonst entfällt er. | Kein Preis erscheint ohne Fund an der Quelle. |
| im echten Whatnot-Chat senden | Zuerst halbautomatisch: Der Assistent zeigt den Text, der Moderator sendet ihn. Automatisch nur, wenn Whatnot das erlaubt. | Der Moderator kann jeden Text senden, ändern oder überspringen. |
| /announce und Anpinnen, soweit Whatnot es zulässt | Wie beim Senden. | Das Verhalten ist in einer Testshow geprüft. |
| das Tempo im Livebetrieb nachweisen | Das Protokoll hält die Dauer von Erkennung und Produktdaten je Artikel schon fest. In einer Testshow wird gemessen und mit einem vereinbarten Zielwert verglichen. | Die Messwerte liegen vor. |

Vorher zu klären: wie heute gesendet wird, welche Artikel typisch sind, welche Preisart im Chat stehen soll und was Whatnot erlaubt.

## Hinweise für Entwickler und KI-Assistenten

- Whatnot ist simuliert. Es gibt keinen Code, der etwas an Whatnot sendet.
- Die sieben Punkte oben fehlen absichtlich und sind kein Fehler.
- Für Erweiterungen gelten dieselben Regeln: höchstens 150 Zeichen, kein Preis ohne Quelle, nichts erfinden, keine doppelten Nachrichten, Unsicheres nie automatisch senden, Protokoll nie leeren.
- Produktdaten und Erkennung sind austauschbare Bausteine; neue Teile setzen dort an.
- Nach jeder Änderung die Tests ausführen.

## Grenzen

- **Die Artikelwechsel-Erkennung ist einfach.** Sie vergleicht ganze Bilder. Eine Hand im Bild, ein Kameraschwenk oder wechselndes Licht können einen falschen Wechsel auslösen, und mit Claude kostet jeder Wechsel eine Erkennung. Ähnlich aussehende Produkte nacheinander (gleiche Verpackung, nur andere Beschriftung) trennt sie nicht. Die Schwelle (`--schwelle`, zwischen 0 und 1) ist an den Beispielbildern eingestellt, nicht an echten Streams. Bei bewegten Szenen meldet sie viel mehr Wechsel: An einem Testvideo von 930 Sekunden ergab die Schwelle 0,05 insgesamt 462 Wechsel, 0,10 ergab 145 und 0,20 ergab 13. Welche davon echte Artikelwechsel waren, ist nicht ausgezählt, und das Video liegt nicht bei. Die Schwelle deshalb vorher an einem eigenen Video prüfen.
- **Dubletten werden über Marke, Modell und Variante erkannt.** Wird derselbe Artikel einmal mit und einmal ohne Variante erkannt (etwa „schwarz“ und leer) oder einmal ohne das „+“ eines „Galaxy S24+“, wird er ein zweites Mal angekündigt. Selten fallen umgekehrt zwei Produkte zusammen, etwa „1/2“ und „12“ oder Varianten, die sich nur durch ein Symbol unterscheiden.
- **Preisähnlicher Text wird nach Mustern erkannt; die Erkennung ist nicht vollständig.** Als Preis gelten Währungszeichen (€, $, £, ¥, ¢), Zahlen mit Währungswort, „UVP“ und ähnliche Kürzel, Wörter mit „Preis“ vor einer Zahl, „nur“, „ab“, „statt“ und ähnliche Wörter vor einer Zahl sowie Beträge wie „49,99“, „49.99“ oder „199,-“. Nicht erkannt werden etwa andere Währungszeichen, „99 Euros“, „Price from 99“, „nur heute 99“, „VK99“ und Zahlwörter, ebenso unsichtbare Zeichen oder ähnlich aussehende Buchstaben in eigenen Produktdaten.
- **Vorsichtshalber fallen auch Merkmale weg, die kein Preis sind,** etwa „Euro-Stecker, 230 V“, „30 Sek. Timer“, „für 2 Tassen“ oder „ab 1. Klasse“. Modellnamen, die wie ein Betrag aussehen (etwa „Pro 1.50“), werden ohne hinterlegte Bezeichnung vorsichtshalber zurückgehalten, auch nach einer Korrektur von Hand. Mit einer Bezeichnung in der Produktdatei werden sie gesendet.
- **Die Kosten sind geschätzt.** Die 0,008 $ gelten je Bild im Format 16:9. Ein einzelner Aufruf kann im ungünstigsten Fall rund das Zehnfache kosten (etwa 0,085 $), weil die Antwort bis zu 8.000 Token lang sein darf. `--max-erkennungen` begrenzt die Zahl der Aufrufe, nicht die Kosten je Aufruf.
- **Ein Fehler der Claude-API wird nicht wiederholt.** Schlägt eine Anfrage fehl, auch nur vorübergehend, steht der Artikel mit Status `fehler` im Protokoll (ohne `--auto` lässt er sich korrigieren und senden), und der Lauf geht weiter. So schickt der Prototyp höchstens so viele Anfragen, wie `--max-erkennungen` erlaubt.
- **Latenz ist nicht gemessen.** Im Demo-Modus dauert ein Artikel Millisekunden; die echten Zeiten hängen an Modell und Netz.
- **Die Zeichenzählung ist eine Annahme.** Gezählt werden die Unicode-Zeichen des Textes ohne den Befehl `/announce`. Wie Whatnot zählt, ist offen.

## Beispiele neu erzeugen

Nur nötig, wenn die Beispielbilder geändert werden sollen (braucht macOS):

```bash
python3 beispiele/erzeuge_beispiele.py
```

```bash
python3 -m assistent beispiele/bilder --auto --ausgabe ausgabe/beispiele-neu
```

Danach `chat.txt` und `protokoll.jsonl` aus `ausgabe/beispiele-neu` nach `beispiele/ausgabe` kopieren.

Zur Ansicht und zum Testen. Alle Rechte vorbehalten, DatenpflegeNord (Green Vector Energo GmbH).
