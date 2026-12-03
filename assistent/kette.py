"""Die Kette je Artikel: erkennen → unsicher? → Dublette? → Produktdaten → Text → senden."""
import re
import time
import unicodedata
from datetime import datetime
from pathlib import Path

from .bilder import Unlesbar
from .text import preis_text, zusammenfassung

PLATZHALTER = {"", "unbekannt", "unknown", "na", "keineangabe", "none", "null"}
# Statuswerte im Protokoll bleiben ASCII (maschinenlesbar, stabil). In der Anzeige erscheinen sie als
# Statuswort, nur „uebersprungen“ wird mit Umlaut geschrieben.
ANZEIGE = {"uebersprungen": "übersprungen"}
KEINE_ERKENNUNG = {"marke": "", "modell": "", "variante": "", "merkmale_sichtbar": [],
                   "sicherheit": "niedrig", "hinweis": ""}


def _norm(wert):
    """Klein, ohne Satz- und Leerzeichen; ein Dezimaltrenner zwischen Ziffern bleibt als „p“,
    damit „Pro 1.5“ und „Pro 15“ verschiedene Produkte sind („1.5“ und „1,5“ aber gleich)."""
    # Marken- und Schutzzeichen zählen nicht: NFKC machte sonst aus „\u2122“ die Buchstaben „tm“.
    wert = re.sub("[\u2122\u2120\u00ae]", "", str(wert or ""))
    wert = unicodedata.normalize("NFKC", wert).casefold()
    wert = re.sub(r"(?<=\d)[.,](?=\d{3}(?!\d))", "", wert)  # Tausenderpunkt: „1.000 W“ = „1000 W“
    wert = re.sub(r"(?<=\d)[.,](?=\d)", "p", wert)
    # „S24+“ ist nicht „S24“; ein „+“ allein bleibt leer und damit ein Platzhalter. Das Gradzeichen
    # fällt weg: „360°“ und „360“ gelten im Zweifel als dasselbe Produkt (keine zweite Ansage).
    wert = re.sub(r"(?<=[^\W_])\s*\+", "plus", wert)  # auch „S24 +“
    return "".join(z for z in wert if z.isalnum())


def schluessel(produkt):
    """Gleiches Produkt = gleiche Marke, gleiches Modell, gleiche Variante."""
    # Eine Variante wie „unbekannt“ oder „n/a“ ist keine Variante.
    variante = _norm(produkt.get("variante"))
    return "|".join([_norm(produkt.get("marke")), _norm(produkt.get("modell")),
                     "" if variante in PLATZHALTER else variante])


def ist_unsicher(produkt):
    """Unsicher ist alles, was nicht ausdrücklich sicher ist."""
    if produkt.get("sicherheit") != "hoch":
        return True
    # Ein ungepaartes Surrogat (halbes Emoji) zeigt eine beschädigte Antwort. Im Text würde es zum
    # Leerzeichen, und aus „49\ud83d,99“ würde ein ungeprüftes „49 ,99“ oder aus einer Marke zwei Wörter.
    if any(0xD800 <= ord(z) <= 0xDFFF for f in ("marke", "modell", "variante") for z in str(produkt.get(f) or "")):
        return True
    return any(_norm(produkt.get(f)) in PLATZHALTER for f in ("marke", "modell"))


def automatisch(produkt, text):
    """Entscheidung ohne Mensch: senden, wenn ein Text vorliegt, sonst überspringen."""
    return ("senden", None) if text else ("ueberspringen", None)


def verarbeite(bilder, erkennung, produktdaten, chat, protokoll, entscheide=automatisch, zeige=print):
    """Verarbeitet die Bilder der Artikelwechsel der Reihe nach. Gibt die Protokolleinträge zurück.

    erkennung: hat erkenne(bild) -> Produkt; produktdaten: hat zu(produkt) -> Daten."""
    # Gespeicherter UND heute berechneter Schlüssel: ein Protokoll aus einem früheren Stand trägt
    # den Schlüssel der damaligen Normalisierung und soll trotzdem vor einer zweiten Ansage schützen.
    # Eine beschädigte, aber gültige JSON-Zeile (Feld ohne Objekt) bricht den Lauf nicht ab.
    gesendet = set()
    for e in protokoll.eintraege():
        if e.get("status") == "gesendet":
            quelle = e.get("korrektur") or e.get("erkennung")
            if isinstance(quelle, dict):
                gesendet.add(schluessel(quelle))
            if isinstance(e.get("schluessel"), str) and e["schluessel"]:
                gesendet.add(e["schluessel"])
    eintraege = []
    for nr, bild in enumerate(bilder, 1):
        zeit = datetime.now().isoformat(timespec="seconds")
        if isinstance(bild, Unlesbar):
            eintrag = {"artikel": nr, "bild": bild.name, "zeit": zeit, "status": "fehler",
                       "grund": bild.grund}
            zeige(f"Artikel {nr} ({bild.name}): FEHLER – {bild.grund}")
            protokoll.schreibe(eintrag)
            eintraege.append(eintrag)
            continue
        eintrag = {"artikel": nr, "bild": Path(bild).name, "zeit": zeit, "latenz_s": {}}
        start = time.perf_counter()
        try:
            produkt = erkennung.erkenne(bild)
        except Exception as fehler:  # noqa: BLE001 - Netz, Überlast, Schlüssel: der Lauf geht weiter
            produkt = dict(KEINE_ERKENNUNG, hinweis=f"Erkennung fehlgeschlagen ({type(fehler).__name__})")
            eintrag["fehler"] = True
        eintrag["latenz_s"]["erkennung"] = round(time.perf_counter() - start, 2)
        eintrag["erkennung"] = produkt
        eintrag["korrigiert"] = False

        while True:
            text = daten = None
            if ist_unsicher(produkt):
                grund = produkt.get("hinweis") or "Produkt nicht eindeutig erkannt"
            elif schluessel(produkt) in gesendet:
                eintrag["status"] = "dublette"
                zeige(f"Artikel {nr} ({eintrag['bild']}): {produkt.get('marke')} "
                      f"{produkt.get('modell')} wurde schon angekündigt")
                break
            else:
                start = time.perf_counter()
                try:
                    daten = produktdaten.zu(produkt)
                except Exception as fehler:  # noqa: BLE001 - ohne Produktdaten: Text ohne Merkmale und Preis
                    daten = {}
                    eintrag["hinweis_daten"] = f"Produktdaten fehlgeschlagen ({type(fehler).__name__})"
                eintrag["latenz_s"]["produktdaten"] = round(time.perf_counter() - start, 2)
                try:
                    text = zusammenfassung(produkt, daten, daten.get("quellen"))
                except ValueError as fehler:
                    grund = str(fehler)

            zeige(f"Artikel {nr} ({eintrag['bild']}): "
                  + (text or f"UNSICHER – {grund}"))
            aktion, wert = entscheide(produkt, text)
            if aktion == "korrigieren" and wert:
                eintrag.setdefault("vor_korrektur", {"erkennung": produkt, "produktdaten": daten,
                                                     "text": text})
                produkt = {**wert, "sicherheit": "hoch"}
                eintrag["korrigiert"] = True
                eintrag["korrektur"] = wert
                continue
            if aktion == "senden" and text:
                gesendet.add(schluessel(produkt))
                eintrag["status"], eintrag["schluessel"] = "gesendet", schluessel(produkt)
            else:
                eintrag["status"] = "uebersprungen" if text else (
                    "fehler" if eintrag.get("fehler") else "unsicher")
                if not text:
                    eintrag["grund"] = grund
            break

        if daten:
            eintrag["produktdaten"] = daten
        if text:
            eintrag["text"], eintrag["zeichen"] = text, len(text)
            preis = preis_text((daten or {}).get("preis"), (daten or {}).get("quellen"))
            eintrag["preis_im_text"] = bool(preis) and text.endswith(preis)
        if eintrag["status"] != "gesendet":
            zeige(f"  nicht gesendet: {ANZEIGE.get(eintrag['status'], eintrag['status'])}")
        # Erst protokollieren, dann senden: bricht der Lauf dazwischen ab, fehlt höchstens eine
        # Ansage – doppelt gesendet wird nach einem Neustart nichts.
        protokoll.schreibe(eintrag)
        if eintrag["status"] == "gesendet":
            chat.sende(text)
        eintraege.append(eintrag)
    return eintraege
