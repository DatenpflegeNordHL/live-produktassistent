"""Simulierter Whatnot-Chat und Protokoll. Hier gibt es keinen Netzwerkcode.

Ein Ausgabeordner gehört zu einer Show: ein Neustart hängt an, statt zu leeren, damit das
Protokoll einen Absturz übersteht und schon Angekündigtes nicht noch einmal gesendet wird.
"""
import json
from datetime import datetime
from pathlib import Path

from .text import pruefe


def haenge_an(datei, zeile):
    """Hängt eine Zeile an. Endet die Datei ohne Zeilenumbruch (Absturz mitten im Schreiben),
    kommt zuerst einer dazu – sonst klebte die neue Zeile an der halben und ginge mit ihr verloren."""
    ohne_ende = False
    with datei.open("rb") as f:
        if f.seek(0, 2) > 0:
            f.seek(-1, 2)
            ohne_ende = f.read(1) != b"\n"
    # Ein ungepaartes Surrogat (halbes Emoji, etwa aus einer Modellantwort) ist in UTF-8 nicht
    # darstellbar. Es wird als \ud83d geschrieben; im JSON ist das eine Escape-Folge, die Python beim
    # Zurücklesen wieder zu diesem Zeichen macht. Der Chat-Text enthält keine Surrogate (saeubere).
    with datei.open("a", encoding="utf-8", errors="backslashreplace") as f:
        f.write(("\n" if ohne_ende else "") + zeile + "\n")


class SimulierterChat:
    """Schreibt, was ein Moderator bei Whatnot eintippen würde: „/announce <Text>“."""

    def __init__(self, ordner, zeige=print):
        self.datei = Path(ordner) / "chat.txt"
        self.datei.parent.mkdir(parents=True, exist_ok=True)
        self.datei.touch()
        self.zeige = zeige

    def sende(self, text):
        zeile = "/announce " + pruefe(text)
        haenge_an(self.datei, zeile)
        self.zeige(f"  [Whatnot-Simulation] {zeile}  ({len(text)} Zeichen)")


class Protokoll:
    """Eine JSON-Zeile je Artikel: was erkannt, an Produktdaten gefunden und gesendet wurde."""

    def __init__(self, ordner):
        self.datei = Path(ordner) / "protokoll.jsonl"
        self.datei.parent.mkdir(parents=True, exist_ok=True)
        self.datei.touch()
        self.unlesbar = 0

    def eintraege(self):
        """Die bisherigen Einträge dieses Ordners. Unlesbare Zeilen werden übergangen und in
        self.unlesbar gezählt, damit ein Lauf sie melden kann."""
        eintraege, self.unlesbar = [], 0
        for zeile in self.datei.read_text(encoding="utf-8-sig", errors="replace").split("\n"):  # -sig: BOM aus Editoren
            try:
                eintrag = json.loads(zeile)
            except ValueError:
                eintrag = None
            if isinstance(eintrag, dict):
                eintraege.append(eintrag)
            elif zeile.strip():
                self.unlesbar += 1
        return eintraege

    def schreibe(self, eintrag):
        haenge_an(self.datei, json.dumps(eintrag, ensure_ascii=False))


def sichere_alte_ausgabe(ordner, jetzt=None):
    """Für --neu: benennt vorhandene chat.txt und protokoll.jsonl mit Zeitstempel um.
    Gelöscht wird nichts; der nächste Lauf beginnt mit leeren Dateien."""
    stempel = (jetzt or datetime.now()).strftime("%Y%m%d-%H%M%S")
    for name in ("chat.txt", "protokoll.jsonl"):
        alt = Path(ordner) / name
        if not alt.is_file() or alt.stat().st_size == 0:
            continue
        ziel, nr = alt.with_name(f"{alt.stem}-{stempel}{alt.suffix}"), 1
        while ziel.exists():
            nr += 1
            ziel = alt.with_name(f"{alt.stem}-{stempel}-{nr}{alt.suffix}")
        alt.rename(ziel)
