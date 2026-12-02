"""Bilder und Video einlesen und Artikelwechsel erkennen. Braucht das Programm ffmpeg."""
import os
import re
import subprocess
from pathlib import Path

BILD_ENDUNGEN = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
SIGNATUR_BYTES = 16 * 16 * 3
SIGNATUR_FILTER = "scale=16:16,format=rgb24"
# Anteil der maximal möglichen Farbabweichung, ab dem ein Bild als neuer Artikel gilt.
# Startwert aus den Beispielbildern; für echte Streams über --schwelle einstellen.
SCHWELLE = 0.05


class BildFehler(Exception):
    """ffmpeg konnte eine Datei nicht lesen. Betrifft nur diese eine Datei, nicht den Lauf."""


class Unlesbar:
    """Platzhalter für ein Bild, das nicht gelesen werden konnte. Die Kette protokolliert es
    als eigenen Artikel mit Status „fehler“, statt den ganzen Lauf abzubrechen."""

    def __init__(self, pfad, grund):
        self.pfad, self.grund = Path(pfad), grund
        self.name = self.pfad.name


def _pfad(datei):
    """Absoluter Pfad für ffmpeg: ein relativer Name wie „foto:1.png“ oder „pipe:1.png“
    würde sonst als Protokoll gelesen statt als Datei."""
    return str(Path(datei).resolve())


def _ffmpeg(*argumente):
    # -nostdin und kein stdin: ffmpeg liest sonst Tasten aus dem Terminal (ein „q“ beendet die
    # Analyse still mit Exit 0). Die Umgebung ohne ANTHROPIC_*: der Schlüssel geht nur an die API.
    umgebung = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC")}
    try:
        return subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *argumente],
                              check=True, capture_output=True, stdin=subprocess.DEVNULL,
                              env=umgebung).stdout
    except FileNotFoundError:
        raise SystemExit("ffmpeg fehlt. Installation z. B. mit: brew install ffmpeg") from None
    except subprocess.CalledProcessError as fehler:
        meldung = fehler.stderr.decode(errors="replace").strip().splitlines()
        raise BildFehler(meldung[-1] if meldung else f"ffmpeg-Exit {fehler.returncode}") from None


def signatur(bild):
    """Das Bild als 16×16 Farbpunkte (768 Bytes) – grob genug, um Rauschen zu ignorieren."""
    sig = _ffmpeg("-i", _pfad(bild), "-frames:v", "1", "-vf", SIGNATUR_FILTER, "-f", "rawvideo", "-")
    if len(sig) != SIGNATUR_BYTES:
        raise BildFehler(f"unerwartete Bilddaten ({len(sig)} statt {SIGNATUR_BYTES} Bytes)")
    return sig


def als_png(bild, rand):
    """Das Bild als PNG-Bytes für ein Modell: transparente Flächen auf Weiß (nicht Schwarz),
    langer Rand höchstens `rand` Pixel, rgb24. Nimmt jedes Format, das ffmpeg lesen kann."""
    skaliert = f"scale='min({rand},iw)':'min({rand},ih)':force_original_aspect_ratio=decrease"
    return _ffmpeg("-i", _pfad(bild), "-filter_complex",
                   f"[0]{skaliert},format=rgba[v];color=white,format=rgba[w];"
                   "[w][v]scale2ref[w2][v2];[w2][v2]overlay=shortest=1,format=rgb24",
                   "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-")


def abstand(a, b):
    """0 = gleich, 1 = größtmöglicher Unterschied."""
    return sum(abs(x - y) for x, y in zip(a, b)) / (SIGNATUR_BYTES * 255)


def wechsel(signaturen, schwelle=SCHWELLE):
    """Indizes, an denen ein neuer Artikel beginnt. Verglichen wird mit dem ersten Bild
    des laufenden Artikels, damit langsames Verschieben nicht unbemerkt bleibt."""
    starts, anker = [], None
    for i, sig in enumerate(signaturen):
        if anker is None or abstand(sig, anker) > schwelle:
            starts.append(i)
            anker = sig
    return starts


def _natuerlich(pfad):
    """Sortierschlüssel, der Zahlen als Zahlen liest: 2.png vor 10.png."""
    return [int(teil) if teil.isdigit() else teil.lower() for teil in re.split(r"(\d+)", pfad.name)]


def einzelbilder(ordner):
    """Die Bilder eines Ordners in natürlicher Reihenfolge."""
    bilder = sorted((p for p in Path(ordner).iterdir() if p.suffix.lower() in BILD_ENDUNGEN),
                    key=_natuerlich)
    if not bilder:
        raise SystemExit(f"Keine Bilder in {ordner} (erlaubt: {', '.join(sorted(BILD_ENDUNGEN))}).")
    return bilder


def _summe(terme):
    """a+b+c… als ausgeglichener Klammerbaum. Der Ausdrucksparser von ffmpeg hat eine feste
    Verschachtelungstiefe; eine flache Kette scheitert ab 101 Termen, der Baum hat nur
    log2(n) Ebenen. Kommas in den Termen werden für den Filter maskiert."""
    if len(terme) == 1:
        return terme[0].replace(",", "\\,")
    mitte = len(terme) // 2
    return f"({_summe(terme[:mitte])}+{_summe(terme[mitte:])})"


def _videoartikel(video, arbeitsordner, schwelle):
    """Ein Bild je Sekunde: alle Signaturen in einem ffmpeg-Lauf, danach werden nur die
    Startbilder der Artikel als Datei geschrieben (keine tausende Einzelbilder auf der Platte)."""
    try:
        roh = _ffmpeg("-i", _pfad(video), "-vf", f"fps=1,{SIGNATUR_FILTER}", "-f", "rawvideo", "-")
    except BildFehler as fehler:
        raise SystemExit(f"Video nicht lesbar: {video} ({fehler})") from None
    signaturen = [roh[i:i + SIGNATUR_BYTES] for i in range(0, len(roh) - SIGNATUR_BYTES + 1, SIGNATUR_BYTES)]
    if not signaturen:
        raise SystemExit(f"Video enthält keine lesbaren Bilder: {video}")
    starts = wechsel(signaturen, schwelle)
    ziel = Path(arbeitsordner)
    ziel.mkdir(parents=True, exist_ok=True)
    try:
        _ffmpeg("-i", _pfad(video), "-vf", f"fps=1,select='{_summe([f'eq(n,{i})' for i in starts])}'",
                "-fps_mode", "vfr", _pfad(ziel / "roh-%06d.png"))
    except BildFehler as fehler:
        raise SystemExit(f"Video: Startbilder nicht lesbar: {video} ({fehler})") from None
    geschrieben = sorted(ziel.glob("roh-*.png"), key=_natuerlich)
    if len(geschrieben) != len(starts):
        raise SystemExit(f"Video: {len(starts)} Artikel erkannt, aber {len(geschrieben)} Startbilder geschrieben")
    # Bei einem Bild je Sekunde ist der Index die Sekunde des Wechsels; sie steht im Namen,
    # damit ein Lauf die Wechsel zeitlich zuordnen kann (start-000007.png = ab Sekunde 7).
    # Abgetastet wird einmal je Sekunde: der echte Wechsel liegt bis zu 1 s davor.
    return [roh.rename(ziel / f"start-{sekunde:06d}.png") for roh, sekunde in zip(geschrieben, starts)]


def artikelbilder(quelle, arbeitsordner, schwelle=SCHWELLE):
    """Je erkanntem Artikelwechsel das erste Bild des neuen Artikels, in Bildreihenfolge.
    Ein unlesbares Bild erscheint an seiner Stelle als Unlesbar; es zählt nicht für den
    Artikelwechsel, der laufende Artikel geht danach weiter."""
    quelle = Path(quelle)
    if quelle.is_file():
        return _videoartikel(quelle, arbeitsordner, schwelle)
    if not quelle.is_dir():
        raise SystemExit(f"Quelle nicht gefunden: {quelle}")
    bilder = einzelbilder(quelle)
    lesbar, unlesbar = [], {}
    for i, bild in enumerate(bilder):
        try:
            lesbar.append((i, signatur(bild)))
        except BildFehler as fehler:
            unlesbar[i] = Unlesbar(bild, f"Datei nicht lesbar: {fehler}")
    starts = {lesbar[j][0] for j in wechsel([sig for _, sig in lesbar], schwelle)}
    return [unlesbar.get(i, bild) for i, bild in enumerate(bilder) if i in starts or i in unlesbar]
