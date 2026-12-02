"""Produkterkennung im Bild – austauschbar: jede Klasse mit erkenne(bild) -> Produkt passt.

Produkt: {marke, modell, variante, merkmale_sichtbar, sicherheit: hoch|mittel|niedrig, hinweis}

DemoErkennung liest vorbereitete Antworten (kein Netz). ClaudeErkennung schickt das Bild an die
Claude-API; dafür braucht es einen eigenen API-Schlüssel, und das Bild verlässt den Rechner.
"""
import base64
import json
from pathlib import Path

from .bilder import abstand, als_png, signatur
from .kette import KEINE_ERKENNUNG

MODELL = "claude-sonnet-5-5"
# Langer Rand nach dem Verkleinern: hält ein 16:9-Bild bei höchstens 1.196 Bild-Token
# (docs/kosten.md). Die API selbst nimmt bis 10 MB base64 je Bild an (Claude-Doku „Vision“,
# abgerufen am 02.12.2026: „10 MB (base64-encoded) on the Claude API“).
MAX_RAND = 1280
MAX_BASE64 = 10_000_000
# Obergrenze der Antwort einschließlich Denken; die JSON-Antwort selbst ist kurz.
ANTWORT_TOKENS = 8000
# Ein Bild gilt im Demo-Modus nur dann als Beispielbild, wenn es diesem so ähnlich ist.
DEMO_ABSTAND = 0.05

PRODUKT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["marke", "modell", "variante", "merkmale_sichtbar", "sicherheit", "hinweis"],
    "properties": {
        "marke": {"type": "string"}, "modell": {"type": "string"},
        "variante": {"type": "string"},
        "merkmale_sichtbar": {"type": "array", "items": {"type": "string"}},
        "sicherheit": {"type": "string", "enum": ["hoch", "mittel", "niedrig"]},
        "hinweis": {"type": "string"},
    },
}
ERKENNEN = (
    "Das Bild stammt aus einem Verkaufs-Livestream. Bestimme das gezeigte Produkt nur aus dem, "
    "was sichtbar ist (Aufdruck, Verpackung, Typenschild). Rate nicht: Ist Marke oder Modell "
    "nicht lesbar oder kommen mehrere Produkte in Frage, setze sicherheit auf mittel oder "
    "niedrig, lass das Feld leer und nenne im hinweis, was fehlt.")


def unsicher(hinweis):
    return dict(KEINE_ERKENNUNG, hinweis=hinweis)


class DemoErkennung:
    """Liest vorbereitete Antworten aus einer JSON-Datei. Das ist keine Erkennung: Ein Bild
    wird nur dem ähnlichsten Beispielbild zugeordnet; jedes andere Bild ist unsicher."""

    def __init__(self, antworten_datei, bilder_ordner):
        self.daten = json.loads(Path(antworten_datei).read_text(encoding="utf-8"))
        self.vorlagen = {name: signatur(Path(bilder_ordner) / name)
                         for name in self.daten["erkennung"]}

    def erkenne(self, bild):
        sig = signatur(bild)
        name = min(self.vorlagen, key=lambda n: abstand(sig, self.vorlagen[n]))
        if abstand(sig, self.vorlagen[name]) > DEMO_ABSTAND:
            return unsicher("Demo-Modus: kein Beispielbild – ohne API-Schlüssel wird nichts erkannt")
        return dict(self.daten["erkennung"][name])


def neuer_client():
    """Der Client des offiziellen SDK; der Schlüssel kommt aus der Umgebung."""
    try:
        import anthropic  # nur für die Claude-Erkennung nötig
    except ImportError:
        raise SystemExit("Für --erkennung claude fehlt das Paket anthropic (Python ab 3.10). "
                         "Start siehe README, Abschnitt „Erkennung mit Claude“.") from None
    # Ohne Wiederholungen: jede Anfrage kann bezahlt sein, und --max-erkennungen soll echte Aufrufe
    # begrenzen. Ein vorübergehender Fehler wird für diesen Artikel zu Status „fehler“.
    return anthropic.Anthropic(max_retries=0)


def json_aus(antwort):
    """Die strukturierte Antwort oder None, wenn das Modell nicht regulär fertig wurde."""
    if antwort.stop_reason != "end_turn":
        return None
    texte = [b.text for b in antwort.content if b.type == "text"]
    try:
        return json.loads(texte[-1])
    except (IndexError, ValueError):
        return None


class ClaudeErkennung:
    """Erkennung über Claude. Das Bild wird vorher auf höchstens MAX_RAND Pixel verkleinert und
    als PNG gesendet. Verweigerung oder Abbruch des Modells ergeben „unsicher“."""

    def __init__(self, client=None, modell=MODELL):
        self.client = client or neuer_client()
        self.modell = modell

    def erkenne(self, bild):
        daten = base64.standard_b64encode(als_png(bild, MAX_RAND)).decode("ascii")
        if len(daten) > MAX_BASE64:
            return unsicher(f"Bild auch verkleinert zu groß für die API ({len(daten)} Zeichen)")
        antwort = self.client.messages.create(
            model=self.modell, max_tokens=ANTWORT_TOKENS,
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": daten}},
                {"type": "text", "text": ERKENNEN}]}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": PRODUKT_SCHEMA}})
        return json_aus(antwort) or unsicher(f"Modell: {antwort.stop_reason}")
