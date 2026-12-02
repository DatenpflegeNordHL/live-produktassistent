"""Charakterisierung: hält fest, wie sich die Bedienung heute verhält.

Ein Test hier beschreibt das vorhandene Verhalten, nicht das gewünschte. Ändert sich ein
Verhalten absichtlich, wird der passende Test im selben Schritt angepasst.
"""
import builtins
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assistent.__main__ import frage_mensch, lade_schluessel

WURZEL = Path(__file__).resolve().parent.parent


def antworte(*eingaben):
    """Stellvertreter für input(): gibt die Eingaben der Reihe nach zurück, danach EOF."""
    folge = iter(eingaben)

    def eingabe(_aufforderung=""):
        try:
            return next(folge)
        except StopIteration:
            raise EOFError from None
    return mock.patch.object(builtins, "input", eingabe)


class KonsolenAbfrage(unittest.TestCase):
    TEXT = "NORDLICHT AirCrisp XL – 6,2 L"

    def frage(self, *eingaben, text=TEXT):
        with antworte(*eingaben), mock.patch.object(builtins, "print"):
            return frage_mensch({}, text)

    def test_enter_sendet(self):
        self.assertEqual(self.frage(""), ("senden", None))

    def test_u_ueberspringt(self):
        self.assertEqual(self.frage("u"), ("ueberspringen", None))

    def test_k_mit_marke_modell_variante_korrigiert(self):
        self.assertEqual(self.frage("k", "Fjordton; Welle 2; schwarz"),
                         ("korrigieren", {"marke": "Fjordton", "modell": "Welle 2", "variante": "schwarz"}))

    def test_k_ohne_modell_ueberspringt(self):
        self.assertEqual(self.frage("k", "Fjordton"), ("ueberspringen", None))

    def test_eof_ueberspringt(self):
        self.assertEqual(self.frage(), ("ueberspringen", None))

    def test_ohne_text_enter_ueberspringt(self):
        self.assertEqual(self.frage("", text=None), ("ueberspringen", None))


class SchluesselAusEnv(unittest.TestCase):
    def lies(self, inhalt):
        with tempfile.TemporaryDirectory() as tmp:
            datei = Path(tmp) / ".env"
            datei.write_text(inhalt, encoding="utf-8")
            with mock.patch.dict(os.environ, {}, clear=True):
                lade_schluessel(datei)
                return os.environ.get("ANTHROPIC_API_KEY"), os.environ.get("ANTHROPIC_BASE_URL")

    def test_einfach_und_in_anfuehrungszeichen(self):
        self.assertEqual(self.lies("ANTHROPIC_API_KEY=abc123\n")[0], "abc123")
        self.assertEqual(self.lies('ANTHROPIC_API_KEY="abc123"\n')[0], "abc123")

    def test_andere_variablen_werden_nicht_gelesen(self):
        self.assertEqual(self.lies("ANTHROPIC_BASE_URL=http://fremd\nANTHROPIC_API_KEY=k\n"), ("k", None))

    def test_gesetzte_umgebung_hat_vorrang(self):
        with tempfile.TemporaryDirectory() as tmp:
            datei = Path(tmp) / ".env"
            datei.write_text("ANTHROPIC_API_KEY=aus-datei\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "aus-umgebung"}, clear=True):
                lade_schluessel(datei)
                self.assertEqual(os.environ["ANTHROPIC_API_KEY"], "aus-umgebung")


class Kommandozeile(unittest.TestCase):
    def test_demo_lauf_ueber_bilder_ergibt_den_eingecheckten_chat(self):
        with tempfile.TemporaryDirectory() as tmp:
            lauf = subprocess.run([sys.executable, "-m", "assistent", "beispiele/bilder", "--auto",
                                   "--ausgabe", tmp], cwd=WURZEL, check=False, capture_output=True, text=True)
            self.assertEqual(lauf.returncode, 0, lauf.stderr)
            self.assertEqual((Path(tmp) / "chat.txt").read_text(encoding="utf-8"),
                             (WURZEL / "beispiele" / "ausgabe" / "chat.txt").read_text(encoding="utf-8"))
            self.assertIn("Erkennung: DEMO", lauf.stdout)


if __name__ == "__main__":
    unittest.main()
