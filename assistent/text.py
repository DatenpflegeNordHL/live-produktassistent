"""Zusammenfassung mit harter Zeichengrenze und der Regel „kein Preis ohne Quelle“.

Das Modell liefert nur Bausteine (Name, Merkmale, Preis mit Quelle). Den Text setzt
dieser Code zusammen, damit beide Regeln prüfbar sind und nicht vom Modell abhängen.
"""
import math
import re
import unicodedata

MAX_ZEICHEN = 150
PREIS_ARTEN = {"uvp": "Original-UVP", "haendlerpreis": "Händlerpreis"}
# Was nach einem Preis aussieht. Ein Baustein (Marke, Name, Merkmal) mit so etwas fällt weg,
# denn ein Preis darf nur aus dem geprüften Preisfeld in den Text kommen. Geprüft wird nach
# NFKC (Vollbreiten-Zeichen wie ＄ werden zu $). Grenzen stehen ohne \b, weil zwischen Ziffer und
# Buchstabe keine Wortgrenze liegt („99EUR“).
_BUCHSTABE = r"[^\W\d_]"
# Einheiten nach einer Zahl: dann ist es eine Menge, kein Preis („1,50 m“, „0,75 l“, „18,00 Uhr“).
_EINHEIT = (r"\s*(?:mm|cm|dm|km|m|ml|cl|dl|l|mg|kg|g|t|kwh|wh|kw|w|mah|ah|v|a|hz|khz|ghz|db|gb|tb|mb"
            r"|h|min|s|uhr|zoll|grad|liter|meter|stück|stk|personen|jahre|jahren|monate|tage|x|%|°)"
            rf"(?!{_BUCHSTABE})")
# Weitere Zeitangaben, nur nach einer Zahl ohne Betragsformat hinter einem Schlüsselwort („ab 9 Monaten“,
# auch als Ordnungszahl „ab 5. Monat“); ein Betrag wie „49,99 Monaten“ bleibt ein Preis.
_ZEIT = (r"\s*(?:jahr|monat|monaten|woche|wochen|tag|tagen|stunde|stunden|minute|minuten|sekunde|sekunden)"
         rf"(?!{_BUCHSTABE})")
_BETRAG = r"\d+(?:\.\d{3})*(?:,(?:\d\d|[-–]))"  # 49,99 · 1299,99 · 1.299,00 · 199,- · 49,–
PREISMUSTER = re.compile(
    r"[€$£¥¢]"                                                             # Währungszeichen
    rf"|\d[\d.,]*[\s/-]*(?:eur|euro|usd|dollar|chf|gbp|cent|ct|franken|pfund|kr|sek)(?!{_BUCHSTABE})"
    rf"|(?<!{_BUCHSTABE})(?:eur|euro|usd|chf|gbp)\s*\d"                    # Währungswort an Zahl
    rf"|(?<!{_BUCHSTABE})u[.-]?\s?v[.-]?\s?p\.?(?!{_BUCHSTABE})"           # UVP in jeder Schreibweise
    rf"|(?:{_BUCHSTABE}*preis|(?<!{_BUCHSTABE})(?:price|rrp|upe|evp|msrp|srp))\W{{0,3}}\d"  # Preiswort
    rf"|(?<!{_BUCHSTABE})vk\W{{1,3}}\d"                     # „VK 99“, aber nicht der Modellname „VK200“
    rf"|(?<!{_BUCHSTABE})(?:ab|nur|statt|kostet|kosten|für|jetzt)\s+"      # Schlüsselwort mit Betrag
    rf"(?:{_BETRAG}(?!{_EINHEIT})|\d+(?:\.\d+)*(?!\d)(?![.,]\d)(?!,\s*\d)(?!{_EINHEIT})(?!\.?{_ZEIT}))"   # oder Zahl ohne Einheit
    rf"|(?<![\d.,]){_BETRAG}(?!\d)(?!{_EINHEIT})"                          # Betrag ohne Einheit
    rf"|(?<![\d.,])(?:\d{{1,3}}(?:,\d{{3}})+|\d+)\.\d\d(?!\d)(?!\.\d)(?!{_EINHEIT})",      # englisch: 49.99, 1,299.00
    re.IGNORECASE)
# Nur je Baustein: ein Preis- oder Währungswort und irgendwo danach eine Zahl („zum Preis von 99“,
# „EUR: 99“). Über den ganzen Text wäre das zu streng, dort stehen mehrere Bausteine hintereinander.
PREISWORT_MIT_ZAHL = re.compile(
    rf"(?:preis|(?<!{_BUCHSTABE})(?:eur|euro|usd|chf|gbp)(?!{_BUCHSTABE})).*\d", re.IGNORECASE)


def saeubere(text):
    """NFC, ohne Steuerzeichen und Zeilenumbrüche, einfache Leerzeichen, und kein „/“ am
    Wortanfang – ein eingeschleuster Befehl wie „/announce“ wird so zu einfachem Text.
    Ein Schrägstrich mitten im Wort (1/2 L) bleibt."""
    text = unicodedata.normalize("NFC", str(text or ""))
    text = "".join(_ersatz(z) for z in text)
    return " ".join(re.sub(r"(?<!\w)/+", "", " ".join(text.split())).split())


def _ersatz(zeichen):
    """Steuer-, Zeilen- und Absatztrenner werden Leerzeichen. Unsichtbare Formatzeichen
    (weiches Trennzeichen, Null-Breiten-Leerzeichen) fallen weg; nur der Verbinder (ZWJ) in
    Emoji-Folgen bleibt, sonst zerfiele ein zusammengesetztes Emoji."""
    art = unicodedata.category(zeichen)
    if art == "Cf":
        return zeichen if zeichen == "\u200d" else ""
    return " " if art.startswith("C") or art in ("Zl", "Zp") else zeichen


def _haengt_an(zeichen):
    """Gehört zum Zeichen davor: Verbinder (ZWJ), Variationsselektor, Hautton, Kombinationszeichen."""
    code = ord(zeichen)
    return (zeichen == "\u200d" or 0xFE00 <= code <= 0xFE0F or 0x1F3FB <= code <= 0x1F3FF
            or unicodedata.combining(zeichen) or unicodedata.category(zeichen) in ("Mn", "Me"))


def schneide(text, laenge):
    """Kürzt auf höchstens `laenge` Codepunkte, ohne ein zusammengesetztes Zeichen (Emoji mit
    Verbinder, Flagge, Hautton, Akzent) zu zerteilen; im Zweifel fällt das ganze Zeichen weg."""
    vorne, hinten = text[:laenge], text[laenge:]
    while vorne and ((hinten and _haengt_an(hinten[0])) or vorne[-1] == "\u200d"):
        vorne, hinten = vorne[:-1], vorne[-1] + hinten
    while vorne and _haengt_an(vorne[-1]):
        vorne = vorne[:-1]
    flaggenteile = len(vorne) - len(vorne.rstrip("".join(chr(c) for c in range(0x1F1E6, 0x1F200))))
    if flaggenteile % 2:
        vorne = vorne[:-1]
    return vorne.rstrip()


def preis_text(preis, quellen):
    """Gibt z. B. „Original-UVP: 129,99 €“ zurück oder "" – im Zweifel immer ""."""
    if not isinstance(preis, dict):
        return ""
    betrag, url = preis.get("betrag"), preis.get("quelle_url")
    if isinstance(betrag, bool) or not isinstance(betrag, (int, float)):
        return ""
    try:
        if not math.isfinite(betrag) or round(betrag, 2) <= 0:  # NaN, unendlich, 0,00 €
            return ""
    except OverflowError:  # ganze Zahl jenseits von float, z. B. aus einer handgeschriebenen Datei
        return ""
    art = preis.get("art")
    if preis.get("waehrung") != "EUR" or not isinstance(art, str) or art not in PREIS_ARTEN:
        return ""
    if not isinstance(url, str) or not re.match(r"https?://[^/\s?#]+", url):  # mit Host
        return ""
    if url not in (quellen or []):
        return ""
    zahl = f"{betrag:,.2f}".replace(",", "#").replace(".", ",").replace("#", ".")
    return f"{PREIS_ARTEN[preis['art']]}: {zahl} €"


def ohne_preis(baustein):
    """Der gesäuberte Baustein, oder "" wenn er nach einem Preis aussieht."""
    baustein = saeubere(baustein)
    normal = unicodedata.normalize("NFKC", baustein)
    return "" if PREISMUSTER.search(normal) or PREISWORT_MIT_ZAHL.search(normal) else baustein


def zusammenfassung(produkt, daten, quellen):
    """„MARKE Name – Merkmal, Merkmal. Original-UVP: 129,99 €“, höchstens 150 Zeichen."""
    marke = unicodedata.normalize("NFC", ohne_preis(produkt.get("marke")).upper())
    name = ohne_preis(daten.get("bezeichnung")) or ohne_preis(produkt.get("modell"))
    if not name:  # sonst bliebe eine Ankündigung ohne Produkt, im schlimmsten Fall nur ein Preis
        raise ValueError("Kein Produktname nach dem Entfernen preisähnlicher Angaben")
    roh = daten.get("merkmale")  # nur eine Liste; ein Text würde sonst Zeichen für Zeichen gelesen
    merkmale = [m for m in (ohne_preis(m) for m in (roh if isinstance(roh, list) else [])) if m]
    preis = preis_text(daten.get("preis"), quellen)

    def baue(kopf, merkmale, preis):
        text = kopf + (" – " + ", ".join(merkmale) if merkmale else "")
        return text + (". " + preis if preis else "")

    kopf = f"{marke} {name}".strip()
    while len(baue(kopf, merkmale, preis)) > MAX_ZEICHEN and merkmale:
        merkmale.pop()
    if len(baue(kopf, merkmale, preis)) > MAX_ZEICHEN:
        platz = MAX_ZEICHEN - len(baue("", [], preis))
        if platz < 20:  # Preis frisst fast alles: lieber den Preis weglassen
            preis, platz = "", MAX_ZEICHEN
        if len(kopf) > platz:
            if PREISMUSTER.search(kopf):  # schon ungekürzt preisähnlich: nicht bis auf die Marke kürzen
                raise ValueError("Text enthält eine Preisangabe außerhalb des belegten Preises")
            gekuerzt = schneide(kopf, platz - 1)
            # Ein angeschnittenes Ende wie „für 4 Person“ sähe wie ein Preis aus: ganze Wörter weg.
            while PREISMUSTER.search(gekuerzt) and " " in gekuerzt:
                gekuerzt = gekuerzt.rsplit(" ", 1)[0]
            kopf = gekuerzt + "…"
    text = pruefe(baue(kopf, merkmale, preis))
    if PREISMUSTER.search(text[: len(text) - len(preis)] if preis else text):
        raise ValueError("Text enthält eine Preisangabe außerhalb des belegten Preises")
    return text


def pruefe(text):
    """Letzte Schranke vor dem Chat: wirft, statt einen unzulässigen Text durchzulassen."""
    if not text or text != saeubere(text):
        raise ValueError("Text ist leer oder enthält unzulässige Zeichen")
    if len(text) > MAX_ZEICHEN:
        raise ValueError(f"Text hat {len(text)} Zeichen, erlaubt sind {MAX_ZEICHEN}")
    return text
