"""Erzeugt die Beispielbilder und das Testvideo neu. Nur nötig, wenn die Beispiele geändert
werden sollen – die fertigen Dateien liegen im Repo.

Alles ist selbst erstellt: einfache Zeichnungen erfundener Produkte, keine Fotos Dritter.
Braucht macOS (qlmanage wandelt SVG in PNG) und ffmpeg (baut das Video).

Aufruf: python3 beispiele/erzeuge_beispiele.py
"""
import subprocess
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
BILDER = HIER / "bilder"

# Datei, Hintergrund, Kartonfarbe, Verschiebung, Zeilen auf der Verpackung, Unschärfe
MOTIVE = [
    ("01-heissluftfritteuse", "#e9e4da", "#1f5f8b", 0, ["NORDLICHT", "AirCrisp XL", "Heißluftfritteuse 6,2 L"], 0),
    ("02-heissluftfritteuse-nah", "#e9e4da", "#1f5f8b", 14, ["NORDLICHT", "AirCrisp XL", "Heißluftfritteuse 6,2 L"], 0),
    ("03-kopfhoerer", "#2b2b33", "#f2c14e", 0, ["FJORDTON", "Welle 2", "Bluetooth-Kopfhörer"], 0),
    ("04-unklar", "#7a8f7a", "#c9c9c9", 0, ["…ORD…", "Serie 3", ""], 9),
    ("05-thermobecher", "#f4f1ee", "#b3392f", 0, ["KÜSTENGLUT", "Thermobecher", "Edelstahl 450 ml"], 0),
    ("06-heissluftfritteuse-wieder", "#3d4a5c", "#1f5f8b", 0, ["NORDLICHT", "AirCrisp XL", "Heißluftfritteuse 6,2 L"], 0),
]

SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="800" height="800">
<defs><filter id="u"><feGaussianBlur stdDeviation="{unschaerfe}"/></filter></defs>
<rect width="800" height="800" fill="{hintergrund}"/>
<rect x="0" y="640" width="800" height="160" fill="#00000022"/>
<g transform="translate({dx},{dx})" filter="url(#u)">
<rect x="170" y="150" width="460" height="500" rx="18" fill="{karton}"/>
<rect x="170" y="150" width="460" height="70" rx="18" fill="#ffffff33"/>
<text x="400" y="330" font-family="Helvetica" font-weight="bold" font-size="58" fill="#fff" text-anchor="middle">{z1}</text>
<text x="400" y="410" font-family="Helvetica" font-size="46" fill="#fff" text-anchor="middle">{z2}</text>
<text x="400" y="480" font-family="Helvetica" font-size="30" fill="#fff" text-anchor="middle">{z3}</text>
</g></svg>
"""


def main():
    BILDER.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for name, hintergrund, karton, dx, (z1, z2, z3), unschaerfe in MOTIVE:
            svg = tmp / f"{name}.svg"
            svg.write_text(SVG.format(hintergrund=hintergrund, karton=karton, dx=dx, z1=z1,
                                      z2=z2, z3=z3, unschaerfe=unschaerfe), encoding="utf-8")
            subprocess.run(["qlmanage", "-t", "-s", "800", "-o", str(tmp), str(svg)],
                           check=True, capture_output=True)
            (tmp / f"{name}.svg.png").replace(BILDER / f"{name}.png")
        # Video: jedes Bild drei Sekunden, harte Schnitte
        liste = tmp / "liste.txt"
        liste.write_text("".join(f"file '{BILDER / (m[0] + '.png')}'\nduration 3\n" for m in MOTIVE),
                         encoding="utf-8")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i",
                        str(liste), "-vf", "scale=480:480,fps=10", "-pix_fmt", "yuv420p",
                        str(HIER / "show.mp4")], check=True)
    print(f"{len(MOTIVE)} Bilder in {BILDER} und {HIER / 'show.mp4'} erzeugt.")


if __name__ == "__main__":
    main()
