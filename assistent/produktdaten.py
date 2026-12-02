"""Produktdaten zu einem erkannten Produkt – austauschbar: jede Klasse mit zu(produkt) passt.

Daten: {bezeichnung, merkmale, preis: {betrag, waehrung, art, quelle_url} | None, quellen}
Ein Preis kommt nur in den Text, wenn seine quelle_url unter `quellen` steht (Quelle angegeben).
Ob der Betrag auf dieser Seite wirklich steht, prüft der Prototyp nicht.
"""
import json
from pathlib import Path

from .kette import schluessel

OHNE_DATEN: "dict[str, object]" = {"bezeichnung": "", "merkmale": [], "preis": None, "quellen": []}


class ProduktdatenDatei:
    """Liest Produktdaten aus einer lokalen JSON-Datei: {"produkte": [{marke, modell, variante,
    bezeichnung, merkmale, preis, quellen}, …]}. Gefunden wird über Marke, Modell und Variante,
    unabhängig von Groß- und Kleinschreibung und Bindestrichen."""

    def __init__(self, datei):
        inhalt = json.loads(Path(datei).read_text(encoding="utf-8-sig"))  # BOM aus Windows-Editoren
        self.produkte = {schluessel(p): p for p in inhalt.get("produkte", [])}

    def zu(self, produkt):
        eintrag = self.produkte.get(schluessel(produkt))
        if not eintrag:
            return dict(OHNE_DATEN)
        daten = {k: eintrag.get(k, OHNE_DATEN[k]) for k in OHNE_DATEN}
        daten["quellen"] = list(daten["quellen"] or [])
        return daten
