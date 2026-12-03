"""Aufruf: python3 -m assistent QUELLE [--auto] [--erkennung demo|claude] [--produktdaten DATEI]
[--ausgabe ORDNER] [--neu] [--schwelle WERT] [--max-erkennungen N]"""
import argparse
import math
import os
import re
import sys
import tempfile
from pathlib import Path

from .bilder import SCHWELLE, Unlesbar, artikelbilder
from .chat import Protokoll, SimulierterChat, sichere_alte_ausgabe
from .erkennung import ClaudeErkennung, DemoErkennung
from .kette import ANZEIGE, automatisch, verarbeite
from .produktdaten import ProduktdatenDatei

WURZEL = Path(__file__).resolve().parent.parent


# Höchstzahl bezahlter Erkennungen je Lauf mit --erkennung claude (über --max-erkennungen änderbar).
# Ein falsch eingestellter --schwelle-Wert oder ein langes Video soll nicht unbemerkt teuer werden.
MAX_ERKENNUNGEN = 20
# Geschätzte Kosten je Bild (docs/kosten.md: ein Videobild 1280 × 720 mit Sonnet 5.5).
KOSTEN_JE_BILD = 0.008


def lade_schluessel(datei=WURZEL / ".env"):
    """Liest aus .env nur ANTHROPIC_API_KEY – nichts sonst, damit eine fremde .env
    keine anderen Einstellungen (z. B. die Zieladresse) verändern kann."""
    if os.environ.get("ANTHROPIC_API_KEY") or not datei.is_file():
        return
    # -sig: BOM aus Windows-Editoren; errors="replace": ein Umlaut in cp1252 im Kommentar bricht nichts ab
    for zeile in datei.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        zeile = zeile.strip()
        if zeile.startswith("export "):
            zeile = zeile[len("export "):].lstrip()
        name, _, wert = zeile.partition("=")
        wert = wert.strip()
        if wert[:1] in ("'", '"') and wert[1:].find(wert[0]) >= 0:
            wert = wert[1:1 + wert[1:].find(wert[0])]  # in Anführungszeichen gilt # nicht als Kommentar
        else:
            wert = re.split(r"\s#", wert, maxsplit=1)[0].strip()  # Kommentar nach Leerzeichen oder Tab
        if name.strip() == "ANTHROPIC_API_KEY" and wert:
            os.environ["ANTHROPIC_API_KEY"] = wert


def frage_mensch(produkt, text):
    """Abfrage in der Konsole: senden, korrigieren oder überspringen.

    Senden ist der Schritt, der sich nicht zurücknehmen lässt; deshalb sendet nur ein leeres
    Enter. Jede andere unklare Eingabe fragt neu, Dateiende (EOF) überspringt."""
    frage = ("  [Enter] senden · k korrigieren · u überspringen: " if text
             else "  k korrigieren · [Enter] überspringen: ")
    try:
        while True:
            roh = input(frage)
            if roh == "":  # nur ein wirklich leeres Enter; Leerzeichen oder Tab davor fragt neu
                return ("senden", None) if text else ("ueberspringen", None)
            antwort = roh.strip().lower()
            if antwort == "u":
                return "ueberspringen", None
            if antwort == "k":
                korrektur = lies_korrektur(input("  Richtig ist (Marke; Modell; Variante): "))
                if korrektur:
                    return "korrigieren", korrektur
                print("  Bitte Marke und Modell angeben, getrennt durch „;“ (Variante optional).")
                continue
            print("  Bitte nur Enter, k oder u eingeben.")
    except EOFError:
        return "ueberspringen", None


def schwelle(text):
    """--schwelle: eine endliche Zahl echt zwischen 0 und 1. Bei 0 oder weniger wäre jedes Bild
    ein neuer Artikel (live je Bild ein bezahlter Aufruf), ab 1 oder bei nan nie einer."""
    try:
        wert = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"keine Zahl: {text!r}") from None
    if not math.isfinite(wert) or not 0 < wert < 1:
        raise argparse.ArgumentTypeError(f"muss zwischen 0 und 1 liegen: {text!r}")
    return wert


def anzahl(text):
    """--max-erkennungen: eine ganze Zahl ab 1."""
    try:
        wert = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"keine ganze Zahl: {text!r}") from None
    if wert < 1:
        raise argparse.ArgumentTypeError(f"muss mindestens 1 sein: {text!r}")
    return wert


def dollar(betrag):
    return f"{betrag:.2f}".replace(".", ",") + " $"


def lies_korrektur(eingabe):
    """„Marke; Modell; Variante“ → Produkt, oder None, wenn Marke oder Modell fehlt oder es
    mehr als drei Teile sind."""
    teile = [t.strip() for t in eingabe.split(";")]
    if not 2 <= len(teile) <= 3 or not teile[0] or not teile[1]:
        return None
    return {"marke": teile[0], "modell": teile[1], "variante": teile[2] if len(teile) == 3 else ""}


def main(argv=None, produktdaten=None):
    """produktdaten: optional ein Erzeuger (ohne Argumente) für eine andere Produktdaten-Quelle
    als die Datei aus --produktdaten."""
    p = argparse.ArgumentParser(prog="python3 -m assistent", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("quelle", help="Ordner mit Bildern oder eine Videodatei")
    p.add_argument("--auto", action="store_true", help="ohne Rückfrage; Unsicheres wird übersprungen")
    p.add_argument("--erkennung", choices=("demo", "claude"), default="demo",
                   help="demo: vorbereitete Antworten, kein Netz (Vorgabe); claude: Bild geht an die "
                        "Claude-API, braucht einen eigenen API-Schlüssel")
    p.add_argument("--produktdaten", default=str(WURZEL / "beispiele" / "produktdaten.json"),
                   help="JSON-Datei mit Produktdaten und Preisquellen")
    p.add_argument("--ausgabe", default="ausgabe", help="Ordner für chat.txt und protokoll.jsonl")
    p.add_argument("--neu", action="store_true",
                   help="neue Show: vorhandene chat.txt/protokoll.jsonl mit Zeitstempel aufheben, leer beginnen")
    p.add_argument("--schwelle", type=schwelle, default=SCHWELLE,
                   help="Empfindlichkeit Artikelwechsel, zwischen 0 und 1 (ohne beide Grenzen)")
    p.add_argument("--max-erkennungen", type=anzahl, default=MAX_ERKENNUNGEN,
                   help=f"nur mit --erkennung claude: höchstens so viele bezahlte Erkennungen je Lauf "
                        f"(Vorgabe {MAX_ERKENNUNGEN}); darüber startet keine")
    a = p.parse_args(argv)
    # Die Konsole zeigt Marke, Modell und Hinweis roh. Ein ungepaartes Surrogat darin (halbes Emoji
    # aus einer Modellantwort) erscheint als \ud83d, statt den Lauf mit UnicodeEncodeError zu beenden.
    if hasattr(sys.stdout, "reconfigure"):  # nicht jeder Ersatzstrom (StringIO) kann das
        sys.stdout.reconfigure(errors="backslashreplace")

    if a.erkennung == "claude":
        lade_schluessel()
        if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
            raise SystemExit("Für --erkennung claude fehlt ANTHROPIC_API_KEY (Umgebung oder .env). "
                             "Ohne Schlüssel läuft der Demo-Modus (ohne --erkennung).")
        erkennung = ClaudeErkennung()
        print("Erkennung: Claude (Bilder gehen an die Claude-API). Whatnot bleibt simuliert.")
    else:
        erkennung = DemoErkennung(WURZEL / "beispiele" / "erkennung-demo.json", WURZEL / "beispiele" / "bilder")
        print("Erkennung: DEMO (vorbereitete Antworten, kein Netz). Whatnot ist simuliert.")
    daten = produktdaten() if produktdaten else ProduktdatenDatei(a.produktdaten)

    with tempfile.TemporaryDirectory() as arbeitsordner:
        bilder = artikelbilder(a.quelle, arbeitsordner, a.schwelle)
        print(f"{len(bilder)} Artikelwechsel erkannt.")
        if a.erkennung == "claude":
            # Geprüft, bevor ein Bild an die API geht und bevor --neu etwas umbenennt.
            zahl = sum(1 for b in bilder if not isinstance(b, Unlesbar))
            kosten = dollar(zahl * KOSTEN_JE_BILD)
            if zahl > a.max_erkennungen:
                raise SystemExit(
                    f"Abbruch vor der ersten Erkennung: {zahl} bezahlte Erkennungen (geschätzt {kosten}) "
                    f"übersteigen die Grenze von {a.max_erkennungen}. Grenze anheben mit "
                    f"--max-erkennungen {zahl}, oder mit einer größeren --schwelle weniger "
                    f"Artikelwechsel erkennen lassen.")
            print(f"{zahl} bezahlte Erkennung{'' if zahl == 1 else 'en'} (höchstens {a.max_erkennungen} erlaubt), geschätzt {kosten} "
                  f"(docs/kosten.md, {str(KOSTEN_JE_BILD).replace('.', ',')} $ je Bild im Format 16:9).")
        print()
        if a.neu:
            sichere_alte_ausgabe(a.ausgabe)
        protokoll = Protokoll(a.ausgabe)
        eintraege = verarbeite(bilder, erkennung, daten, SimulierterChat(a.ausgabe), protokoll,
                               automatisch if a.auto else frage_mensch)

    if protokoll.unlesbar:
        print(f"\nHinweis: {protokoll.unlesbar} unlesbare Zeile(n) im vorhandenen Protokoll übergangen.")
    zahl = {}
    for e in eintraege:
        zahl[e["status"]] = zahl.get(e["status"], 0) + 1
    print("\nErgebnis: " + ", ".join(f"{n}× {ANZEIGE.get(s, s)}" for s, n in sorted(zahl.items())))
    print(f"Chat: {a.ausgabe}/chat.txt · Protokoll: {a.ausgabe}/protokoll.jsonl")


if __name__ == "__main__":
    main()
