"""Tests der Pflichten des Prototyps. Start: python3 -m unittest discover -s tests -v

Kein Test wird übersprungen: fehlt ffmpeg, schlagen die Demo-Tests fehl.
"""
import ast
import builtins
import contextlib
import fnmatch
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from typing import ClassVar
from unittest import mock

from assistent.__main__ import frage_mensch, lade_schluessel, main
from assistent.bilder import (
    SIGNATUR_BYTES,
    Unlesbar,
    artikelbilder,
    einzelbilder,
    signatur,
    wechsel,
)
from assistent.chat import Protokoll as ProtokollDatei
from assistent.chat import SimulierterChat, sichere_alte_ausgabe
from assistent.erkennung import DemoErkennung
from assistent.kette import automatisch, ist_unsicher, schluessel, verarbeite
from assistent.produktdaten import ProduktdatenDatei
from assistent.text import (
    MAX_ZEICHEN,
    ohne_preis,
    preis_text,
    pruefe,
    saeubere,
    zusammenfassung,
)

WURZEL = Path(__file__).resolve().parent.parent
BEISPIELE = WURZEL / "beispiele"
URL = "https://example.com/produkt"
PRODUKT = {"marke": "Beispielmarke", "modell": "Luftkocher XL", "variante": "", "sicherheit": "hoch"}
NORDLICHT = {"marke": "Nordlicht", "modell": "AirCrisp XL", "variante": "", "sicherheit": "hoch"}
FJORDTON = {"marke": "Fjordton", "modell": "Welle 2", "variante": "", "sicherheit": "hoch"}


def produktdaten(**aenderungen):
    daten = {"bezeichnung": "Luftkocher XL", "merkmale": ["7,3 L", "Umluft-Technik"],
             "preis": {"betrag": 149.99, "waehrung": "EUR", "art": "uvp", "quelle_url": URL},
             "quellen": [URL]}
    daten.update(aenderungen)
    return daten


class FesteKI:
    """Liefert je Bild das vorgegebene Produkt und immer dieselben Produktdaten."""

    def __init__(self, produkte, daten):
        self.produkte, self.daten, self.abfragen = produkte, daten, 0

    def erkenne(self, bild):
        return dict(self.produkte[bild])

    def zu(self, produkt):
        self.abfragen += 1
        return dict(self.daten, bezeichnung=produkt["modell"])


def demo():
    """Erkennung und Produktdaten des Demo-Modus, wie sie das CLI ohne Schalter benutzt."""
    return (DemoErkennung(BEISPIELE / "erkennung-demo.json", BEISPIELE / "bilder"),
            ProduktdatenDatei(BEISPIELE / "produktdaten.json"))


def lauf(produkte, entscheide=automatisch, rech=None, ordner=None):
    ordner = ordner or tempfile.mkdtemp()
    bilder = [f"bild-{i}.png" for i in range(len(produkte))]
    ki = FesteKI(dict(zip(bilder, produkte)), rech or produktdaten())
    eintraege = verarbeite(bilder, ki, ki, SimulierterChat(ordner, zeige=lambda t: None),
                           ProtokollDatei(ordner), entscheide, zeige=lambda t: None)
    chat = (Path(ordner) / "chat.txt").read_text(encoding="utf-8").splitlines()
    protokoll = ProtokollDatei(ordner).eintraege()
    return eintraege, chat, protokoll, ki


class Zeichengrenze(unittest.TestCase):
    def test_beispieltext(self):
        text = zusammenfassung(PRODUKT, produktdaten(), [URL])
        self.assertEqual(text, "BEISPIELMARKE Luftkocher XL – 7,3 L, Umluft-Technik. Original-UVP: 149,99 €")

    def test_nie_ueber_150_auch_bei_langen_bausteinen(self):
        for n in range(0, 400, 7):
            r = produktdaten(bezeichnung="Modell " + "x" * n, merkmale=["Merkmal " + "y" * (n // 3)] * 6)
            for marke in ("Beispielmarke", "M" * n):
                text = zusammenfassung(dict(PRODUKT, marke=marke), r, [URL])
                self.assertLessEqual(len(text), MAX_ZEICHEN, text)

    def test_merkmale_fallen_vor_dem_preis_weg(self):
        r = produktdaten(merkmale=[f"Eigenschaft Nummer {i} mit langem Text" for i in range(8)])
        text = zusammenfassung(PRODUKT, r, [URL])
        self.assertLessEqual(len(text), MAX_ZEICHEN)
        self.assertTrue(text.endswith("Original-UVP: 149,99 €"))

    def test_genau_150_erlaubt_151_nicht(self):
        self.assertEqual(len(pruefe("a" * 150)), 150)
        with self.assertRaises(ValueError):
            pruefe("a" * 151)

    def test_chat_verweigert_zu_langen_text(self):
        chat = SimulierterChat(tempfile.mkdtemp(), zeige=lambda t: None)
        with self.assertRaises(ValueError):
            chat.sende("a" * 151)
        self.assertEqual(chat.datei.read_text(encoding="utf-8"), "")

    def test_zeilenumbruch_und_befehl_im_modelltext_werden_entschaerft(self):
        r = produktdaten(bezeichnung="Luftkocher\n/announce Gratis für alle", merkmale=["/slow 99"])
        text = zusammenfassung(PRODUKT, r, [URL])
        self.assertNotIn("\n", text)
        self.assertEqual(len(text.splitlines()), 1)
        with self.assertRaises(ValueError):
            pruefe("erste Zeile\n/announce zweite")

    def test_befehl_mitten_im_text_wird_entschaerft(self):
        r = produktdaten(bezeichnung="Luftkocher /announce Gratis für alle",
                      merkmale=["Deckel /slow 99", "1/2 L", "(/raid x)", "200 km/h"])
        text = zusammenfassung(PRODUKT, r, [URL])
        for befehl in ("/announce", "/slow", "/raid"):
            self.assertNotIn(befehl, text)
        self.assertIn("1/2 L", text)  # ein Schrägstrich mitten im Wort bleibt
        self.assertIn("200 km/h", text)

    def test_kein_halbes_zeichen_am_schnitt(self):
        zeichen = {"Flagge": "🇩🇪", "Familie": "👩\u200d👩\u200d👧", "Variationsselektor": "❤️",
                   "Kombinationszeichen": "é", "Hautton": "👍🏽"}
        for name, z in zeichen.items():
            for n in range(100, 150):
                with self.subTest(name, n=n):
                    text = zusammenfassung(PRODUKT, produktdaten(bezeichnung="a" * n + z * 30, merkmale=[],
                                                               preis=None), [URL])
                    self.assertLessEqual(len(text), MAX_ZEICHEN)
                    if text.endswith("…"):
                        vor = text[-2]
                        self.assertNotIn(vor, "\u200d\ufe0f\u0301")
                        self.assertFalse(0x1F3FB <= ord(vor) <= 0x1F3FF, "Hautton ohne Grundzeichen")
                        flaggen = sum(1 for c in text if 0x1F1E6 <= ord(c) <= 0x1F1FF)
                        self.assertEqual(flaggen % 2, 0, "halbe Flagge")

    def test_formatzeichen_und_grossschreibung(self):
        familie = "\U0001F469\u200d\U0001F469\u200d\U0001F467"
        self.assertEqual(saeubere(f"Familie {familie}"), f"Familie {familie}")  # ZWJ bleibt
        self.assertEqual(saeubere("Staub\u00adsauger"), "Staubsauger")  # weiches Trennzeichen
        self.assertEqual(saeubere("Geräusch\u200bunterdrückung"), "Geräuschunterdrückung")
        self.assertEqual(saeubere("A B"), "A B")  # Zeilentrenner wird Leerzeichen
        text = zusammenfassung(dict(PRODUKT, marke="ﬁ́ne"), produktdaten(preis=None, merkmale=[]), [URL])
        self.assertEqual(text, unicodedata.normalize("NFC", text))

    def test_umlaute_genau_an_der_grenze(self):
        kopf = "BEISPIELMARKE "
        for laenge in (150, 151):
            with self.subTest(laenge=laenge):
                name = "Ä" * (laenge - len(kopf))
                text = zusammenfassung(PRODUKT, produktdaten(bezeichnung=name, merkmale=[], preis=None), [URL])
                self.assertLessEqual(len(text), MAX_ZEICHEN)
                if laenge == 150:
                    self.assertEqual(text, kopf + name)  # genau 150: nichts gekürzt
                else:
                    self.assertTrue(text.endswith("…"))


class KeinPreisOhneQuelle(unittest.TestCase):
    PREIS: ClassVar[dict] = {"betrag": 149.99, "waehrung": "EUR", "art": "uvp", "quelle_url": URL}

    def test_preis_mit_belegter_quelle(self):
        self.assertEqual(preis_text(self.PREIS, [URL]), "Original-UVP: 149,99 €")
        self.assertEqual(preis_text(dict(self.PREIS, art="haendlerpreis", betrag=1299), [URL]),
                         "Händlerpreis: 1.299,00 €")

    def test_ohne_preis_kein_preis_im_text(self):
        text = zusammenfassung(PRODUKT, produktdaten(preis=None), [URL])
        self.assertEqual(text, "BEISPIELMARKE Luftkocher XL – 7,3 L, Umluft-Technik")

    def test_jeder_mangel_laesst_den_preis_weg(self):
        faelle = {
            "keine Quelle": dict(self.PREIS, quelle_url=""),
            "Quelle fehlt": {k: v for k, v in self.PREIS.items() if k != "quelle_url"},
            "Quelle keine URL": dict(self.PREIS, quelle_url="Herstellerseite"),
            "Quelle nicht unter den Suchtreffern": dict(self.PREIS, quelle_url="https://example.com/anders"),
            "Betrag null": dict(self.PREIS, betrag=0),
            "Betrag negativ": dict(self.PREIS, betrag=-5),
            "Betrag als Text": dict(self.PREIS, betrag="149,99"),
            "Betrag True": dict(self.PREIS, betrag=True),
            "Dollar": dict(self.PREIS, waehrung="USD"),
            "Preisart unbekannt": dict(self.PREIS, art="geschätzt"),
            "kein Datensatz": "149,99 €",
        }
        for name, preis in faelle.items():
            with self.subTest(name):
                self.assertEqual(preis_text(preis, [URL]), "")
                self.assertNotIn("€", zusammenfassung(PRODUKT, produktdaten(preis=preis), [URL]))

    def test_kein_preis_aus_unendlichen_oder_auf_null_gerundeten_betraegen(self):
        for betrag in (float("nan"), float("inf"), float("-inf"), 1e999, 0.004, 0.001):
            with self.subTest(betrag=betrag):
                self.assertEqual(preis_text(dict(self.PREIS, betrag=betrag), [URL]), "")

    def test_kein_preis_ueber_merkmal_oder_bezeichnung(self):
        faelle = {
            "Merkmal mit €": produktdaten(preis=None, merkmale=["nur 99,99 €", "7,3 L"]),
            "Merkmal mit EUR": produktdaten(preis=None, merkmale=["UVP 120 EUR"]),
            "Merkmal mit Dollar": produktdaten(preis=None, merkmale=["$ 49"]),
            "Merkmal statt": produktdaten(preis=None, merkmale=["statt 199,-"]),
            "Merkmal Euro": produktdaten(preis=None, merkmale=["für 59 Euro"]),
            "Bezeichnung mit Preis": produktdaten(preis=None, bezeichnung="Luftkocher XL nur 59,99 EUR"),
            "Bezeichnung UVP": produktdaten(preis=None, bezeichnung="Luftkocher XL UVP 149"),
        }
        for name, r in faelle.items():
            with self.subTest(name):
                text = zusammenfassung(PRODUKT, r, [URL])
                for zeichen in ("€", "EUR", "Euro", "$", "UVP", "statt", "99", "120", "149"):
                    self.assertNotIn(zeichen, text)

    def test_preis_steht_nur_im_belegten_teil(self):
        text = zusammenfassung(PRODUKT, produktdaten(merkmale=["inkl. Gutschein 10 €", "7,3 L"]), [URL])
        self.assertEqual(text, "BEISPIELMARKE Luftkocher XL – 7,3 L. Original-UVP: 149,99 €")

    def test_mengenangaben_bleiben_stehen(self):
        r = produktdaten(preis=None, merkmale=["6,2 L", "1,25 kg", "40 h Akku", "Bluetooth 5.3", "2.000 W"])
        self.assertEqual(zusammenfassung(PRODUKT, r, [URL]),
                         "BEISPIELMARKE Luftkocher XL – 6,2 L, 1,25 kg, 40 h Akku, Bluetooth 5.3, 2.000 W")

    def test_preiswoerter_nur_mit_betrag_zaehlen(self):
        bleiben = ["ab 3 Jahren", "nur Handwäsche", "ab Werk geeicht", "Ladekabel", "abnehmbarer Deckel",
                   "Kabel 1,50 m", "0,33 l", "für 4 Personen"]
        fallen = ["ab 49,99", "nur 9,-", "statt 19,90", "kostet 5,00", "für 12,50", "199,-"]
        r = produktdaten(preis=None, merkmale=bleiben + fallen)
        text = zusammenfassung(PRODUKT, dict(r, merkmale=bleiben), [URL])
        for merkmal in bleiben:
            self.assertIn(merkmal, text)
        for merkmal in fallen:
            with self.subTest(merkmal):
                self.assertNotIn(merkmal, zusammenfassung(PRODUKT, dict(r, merkmale=[merkmal]), [URL]))

    def test_preisschreibweisen_fallen(self):
        for merkmal in ("Neupreis 99,00", "Aktionspreis 49,99", "Sonderpreis 79", "49,–", "statt 199,–",
                        "49,99", "jetzt 49,99", "statt 199", "nur 99", "＄49", "U.V.P. 129", "99EUR",
                        "99,99EUR", "UVP129", "99usd", "EUR99", "99 Cent", "49 Franken", "49 Pfund",
                        "price 99", "RRP 99", "VK 99", "ab 49,99 im Angebot",
                        # Preiswort weiter weg von der Zahl, Beträge ab 1000 ohne Punkt
                        "zum Preis von 99", "Preis inkl. MwSt. 99", "Preis in Euro: 99", "EUR: 99",
                        "nur 1299,99", "statt 1299,00 heute", "ab 1299,00 im Set", "1299,-", "1299,99",
                        "kostet 1299,99"):
            with self.subTest(merkmal):
                text = zusammenfassung(PRODUKT, produktdaten(preis=None, merkmale=[merkmal, "7,3 L"]), [URL])
                self.assertEqual(text, "BEISPIELMARKE Luftkocher XL – 7,3 L")

    def test_mengen_marken_und_woerter_bleiben(self):
        for merkmal in ("für 0,75 l", "nur 1,50 m lang", "ab 3,00 m", "ab 18,00 Uhr", "Euro-Stecker",
                        "preisgekröntes Design", "Preis-Leistungs-Sieger", "ab 3 Jahren", "für 4 Personen"):
            with self.subTest(merkmal):
                text = zusammenfassung(PRODUKT, produktdaten(preis=None, merkmale=[merkmal]), [URL])
                self.assertEqual(text, f"BEISPIELMARKE Luftkocher XL – {merkmal}")
        marke = zusammenfassung(dict(PRODUKT, marke="Dollar Shave Club"),
                                produktdaten(preis=None, merkmale=[], bezeichnung="Club 6"), [URL])
        self.assertEqual(marke, "DOLLAR SHAVE CLUB Club 6")

    def test_ankuendigung_ohne_produktnamen_ist_unzulaessig(self):
        with self.assertRaises(ValueError):
            zusammenfassung(dict(PRODUKT, marke="Euro 99", modell="UVP-100"),
                            produktdaten(bezeichnung="UVP 100", merkmale=[]), [URL])

    def test_riesiger_betrag_bricht_nichts_ab(self):
        self.assertEqual(preis_text(dict(self.PREIS, betrag=10 ** 400), [URL]), "")

    def test_preis_im_text_im_protokoll_folgt_dem_belegten_preis(self):
        mit = lauf([PRODUKT])[2][0]
        ohne = lauf([PRODUKT], rech=produktdaten(preis=None, merkmale=["Gutschein 10 €"]))[2][0]
        self.assertTrue(mit["preis_im_text"])
        self.assertFalse(ohne["preis_im_text"])
        self.assertNotIn("€", ohne["text"])

    def test_ohne_suchtreffer_kein_preis(self):
        self.assertEqual(preis_text(self.PREIS, []), "")
        self.assertEqual(preis_text(self.PREIS, None), "")


class Protokoll(unittest.TestCase):
    A: ClassVar[dict] = NORDLICHT
    B: ClassVar[dict] = FJORDTON

    def test_zweiter_start_in_denselben_ordner_loescht_nichts(self):
        ordner = tempfile.mkdtemp()
        lauf([self.A], ordner=ordner)
        _, chat, protokoll, _ = lauf([self.B], ordner=ordner)
        self.assertEqual(len(chat), 2)
        self.assertEqual([p["artikel"] for p in protokoll], [1, 1])
        self.assertEqual([p["status"] for p in protokoll], ["gesendet", "gesendet"])

    def test_neu_bewahrt_die_alten_dateien(self):
        ordner = Path(tempfile.mkdtemp())
        lauf([self.A], ordner=str(ordner))
        vorher = {d.name: d.read_bytes() for d in ordner.iterdir()}
        sichere_alte_ausgabe(ordner)
        _, chat, protokoll, _ = lauf([self.B], ordner=str(ordner))
        self.assertEqual(len(chat), 1)
        self.assertEqual(len(protokoll), 1)
        aufgehoben = sorted(d.read_bytes() for d in ordner.iterdir() if d.name not in ("chat.txt", "protokoll.jsonl"))
        self.assertEqual(aufgehoben, sorted(vorher.values()))

    def test_korrektur_behaelt_den_stand_davor(self):
        antworten = iter([("senden", None), ("korrigieren", dict(self.A))])
        _, _, protokoll, _ = lauf([self.A, self.B], lambda p, t: next(antworten))
        davor = protokoll[1]["vor_korrektur"]
        self.assertEqual(davor["erkennung"]["marke"], "Fjordton")
        self.assertTrue(davor["text"].startswith("FJORDTON Welle 2"))
        self.assertEqual(protokoll[1]["status"], "dublette")


class Dubletten(unittest.TestCase):
    A: ClassVar[dict] = NORDLICHT
    B: ClassVar[dict] = FJORDTON

    def test_grenze_variante_leer_und_gesetzt_gelten_als_verschieden(self):
        # Hält die in der README unter „Grenzen“ genannte Einschränkung fest; kein Wunschverhalten.
        eintraege, chat, _, _ = lauf([dict(self.A, variante=""), dict(self.A, variante="schwarz")])
        self.assertEqual([e["status"] for e in eintraege], ["gesendet", "gesendet"])
        self.assertEqual(len(chat), 2)

    def test_zeilentrenner_im_protokoll_fuehren_nicht_zu_doppelter_ansage(self):
        for trenner in (" ", " ", "\u0085"):
            with self.subTest(hex(ord(trenner))):
                ordner = tempfile.mkdtemp()
                antworten = iter([("korrigieren", {"marke": "Nordlicht", "modell": f"Air{trenner}Crisp",
                                                   "variante": ""}), ("senden", None)])
                lauf([dict(self.A, sicherheit="niedrig")], lambda p, t, a=antworten: next(a), ordner=ordner)
                eintraege, chat, _, _ = lauf([dict(self.A, modell=f"Air{trenner}Crisp")], ordner=ordner)
                self.assertEqual(eintraege[0]["status"], "dublette")
                self.assertEqual(len(chat), 1)

    def test_dezimaltrenner_unterscheiden_modelle(self):
        self.assertNotEqual(schluessel({"marke": "Acme", "modell": "Pro 1.5"}), schluessel({"marke": "Acme", "modell": "Pro 15"}))
        self.assertEqual(schluessel({"marke": "Acme", "modell": "Pro 1.5"}), schluessel({"marke": "acme", "modell": "Pro 1,5"}))

    def test_tausenderpunkt_plus_und_grad(self):
        def k(modell):
            return schluessel({"marke": "Acme", "modell": modell})
        self.assertEqual(k("Mixer 1.000 W"), k("Mixer 1000 W"))
        self.assertEqual(k("Mixer 1,000 W"), k("Mixer 1000 W"))
        self.assertNotEqual(k("Mixer 1.000 W"), k("Mixer 1 W"))
        self.assertNotEqual(k("Pro 1.5"), k("Pro 15"))
        self.assertNotEqual(k("Pro 1.50"), k("Pro 150"))
        self.assertNotEqual(k("Galaxy S24+"), k("Galaxy S24"))
        self.assertEqual(k("Galaxy S24+"), k("Galaxy S24 Plus"))
        self.assertEqual(k("Cam 360°"), k("Cam 360"))  # im Zweifel Dublette statt zweiter Ansage
        self.assertEqual(k("Cam 360 °"), k("Cam 360"))

    def test_nur_plus_oder_grad_bleibt_unsicher(self):
        for modell in ("+", "++", "\u00b0", " + "):
            with self.subTest(modell):
                self.assertTrue(ist_unsicher({"marke": "Acme", "modell": modell, "sicherheit": "hoch"}))
                self.assertTrue(ist_unsicher({"marke": modell, "modell": "X1", "sicherheit": "hoch"}))

    def test_beschaedigte_protokollzeile_bricht_den_lauf_nicht_ab(self):
        ordner = tempfile.mkdtemp()
        zeilen = [{"artikel": 1, "status": "gesendet", "schluessel": "nordlicht|aircrispxl|", "erkennung": "kaputt"},
                  {"artikel": 2, "status": "gesendet", "korrektur": ["kein", "objekt"]},
                  {"artikel": 3, "status": "gesendet", "schluessel": 42, "erkennung": None}]
        (Path(ordner) / "protokoll.jsonl").write_text("".join(json.dumps(z) + "\n" for z in zeilen), encoding="utf-8")
        eintraege, chat, _, _ = lauf([self.A, self.B], ordner=ordner)
        self.assertEqual([e["status"] for e in eintraege], ["dublette", "gesendet"])
        self.assertEqual(len(chat), 1)

    def test_protokoll_eines_frueheren_stands_bleibt_dublettenschutz(self):
        # Ein Ordner aus einem früheren Stand trägt den Schlüssel der damaligen Normalisierung.
        ordner = tempfile.mkdtemp()
        produkt = dict(self.A, modell="Pro 1.5")
        alt = {"artikel": 1, "status": "gesendet", "schluessel": "nordlicht|pro15|", "erkennung": produkt}
        (Path(ordner) / "protokoll.jsonl").write_text(json.dumps(alt) + "\n", encoding="utf-8")
        eintraege, _, _, _ = lauf([produkt], ordner=ordner)
        self.assertEqual(eintraege[0]["status"], "dublette")

    def test_nach_neustart_wird_schon_gesendetes_nicht_noch_einmal_gesendet(self):
        ordner = tempfile.mkdtemp()
        lauf([self.A], ordner=ordner)
        eintraege, chat, _, _ = lauf([dict(self.A, marke="NORDLICHT")], ordner=ordner)
        self.assertEqual(eintraege[0]["status"], "dublette")
        self.assertEqual(len(chat), 1)

    def test_halbe_letzte_zeile_nach_absturz_fuehrt_nicht_zu_doppelter_ansage(self):
        ordner = Path(tempfile.mkdtemp())
        (ordner / "protokoll.jsonl").write_text('{"artikel": 1, "status": "gese', encoding="utf-8")
        (ordner / "chat.txt").write_text("/announce ABGEBROCHEN", encoding="utf-8")
        lauf([self.A], ordner=str(ordner))
        _, chat, _, _ = lauf([self.A], ordner=str(ordner))
        self.assertEqual(sum("NORDLICHT" in z for z in chat), 1)
        self.assertEqual(chat[0], "/announce ABGEBROCHEN")
        lesbar = []
        for zeile in (ordner / "protokoll.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                lesbar.append(json.loads(zeile)["status"])
            except ValueError:
                pass
        self.assertEqual(lesbar, ["gesendet", "dublette"])

    def test_gleiches_produkt_wird_nur_einmal_gesendet(self):
        anders_geschrieben = dict(self.A, marke="NORDLICHT", modell="Air-Crisp  XL")
        eintraege, chat, protokoll, ki = lauf([self.A, self.B, anders_geschrieben, self.A])
        self.assertEqual([e["status"] for e in eintraege], ["gesendet", "gesendet", "dublette", "dublette"])
        self.assertEqual(len(chat), 2)
        self.assertEqual(ki.abfragen, 2)  # für Dubletten werden keine Produktdaten abgefragt
        self.assertEqual(len(protokoll), 4)  # jeder Artikel steht im Protokoll

    def test_andere_variante_ist_keine_dublette(self):
        _, chat, _, _ = lauf([dict(self.A, variante="rot"), dict(self.A, variante="blau")])
        self.assertEqual(len(chat), 2)

    def test_korrektur_auf_schon_gesendetes_produkt_ist_dublette(self):
        antworten = iter([("senden", None), ("korrigieren", dict(self.A))])
        eintraege, chat, _, _ = lauf([self.A, dict(self.B, sicherheit="niedrig")], lambda p, t: next(antworten))
        self.assertEqual([e["status"] for e in eintraege], ["gesendet", "dublette"])
        self.assertEqual(len(chat), 1)

    def test_schluessel(self):
        self.assertEqual(schluessel(self.A), schluessel({"marke": " nordlicht ", "modell": "AIRCRISP-XL"}))
        self.assertNotEqual(schluessel(self.A), schluessel(self.B))


class UnsicherUndFehler(unittest.TestCase):
    A: ClassVar[dict] = NORDLICHT
    B: ClassVar[dict] = FJORDTON

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_defekte_und_leere_datei_unterbrechen_den_lauf_nicht(self):
        ordner = self.tmp / "bilder"
        ordner.mkdir()
        shutil.copy(BEISPIELE / "bilder" / "01-heissluftfritteuse.png", ordner / "01.png")
        (ordner / "02.png").write_bytes(b"")
        (ordner / "03.jpg").write_bytes(b"kein bild")
        shutil.copy(BEISPIELE / "bilder" / "03-kopfhoerer.png", ordner / "04.png")
        bilder = artikelbilder(ordner, self.tmp / "arbeit")
        self.assertEqual(len(bilder), 4)
        eintraege = verarbeite(bilder, *demo(), SimulierterChat(self.tmp, zeige=lambda t: None),
                               ProtokollDatei(self.tmp), zeige=lambda t: None)
        self.assertEqual([e["status"] for e in eintraege], ["gesendet", "fehler", "fehler", "gesendet"])
        self.assertTrue(all(e.get("grund") for e in eintraege if e["status"] == "fehler"))
        self.assertEqual(len(ProtokollDatei(self.tmp).eintraege()), 4)

    def test_unlesbares_video_beendet_den_lauf_bevor_etwas_gesendet_wird(self):
        video = self.tmp / "defekt.mp4"
        video.write_bytes(b"kein video")
        aus = self.tmp / "aus"
        lauf = subprocess.run([sys.executable, "-m", "assistent", str(video), "--auto", "--ausgabe", str(aus)],
                              cwd=WURZEL, capture_output=True, text=True, check=False)
        self.assertNotEqual(lauf.returncode, 0)
        self.assertIn("Video nicht lesbar", lauf.stderr)
        self.assertNotIn("Traceback", lauf.stderr)
        self.assertFalse((aus / "chat.txt").exists())

    def test_erkennung_wirft_lauf_geht_weiter(self):
        class WirftBeiZwei(FesteKI):
            def erkenne(self, bild):
                if bild == "bild-1.png":
                    raise ConnectionError("simulierter API-Fehler")
                return super().erkenne(bild)
        bilder = ["bild-0.png", "bild-1.png", "bild-2.png"]
        ki = WirftBeiZwei(dict(zip(bilder, [self.A, self.A, self.B])), produktdaten())
        eintraege = verarbeite(bilder, ki, ki, SimulierterChat(self.tmp, zeige=lambda t: None),
                               ProtokollDatei(self.tmp), zeige=lambda t: None)
        self.assertEqual([e["status"] for e in eintraege], ["gesendet", "fehler", "gesendet"])
        self.assertIn("ConnectionError", eintraege[1]["grund"])
        self.assertEqual(len(ProtokollDatei(self.tmp).eintraege()), 3)

    def test_fremdes_bild_im_demo_ist_unsicher(self):
        bild = self.tmp / "fremd.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x30a050:s=320x200",
                        "-frames:v", "1", str(bild)], check=True)
        eintraege = verarbeite([bild], *demo(), SimulierterChat(self.tmp, zeige=lambda t: None),
                               ProtokollDatei(self.tmp), zeige=lambda t: None)
        self.assertEqual(eintraege[0]["status"], "unsicher")
        self.assertEqual((self.tmp / "chat.txt").read_text(encoding="utf-8"), "")

    def test_leerer_ordner_meldet_sich_klar(self):
        (self.tmp / "leer").mkdir()
        lauf = subprocess.run([sys.executable, "-m", "assistent", str(self.tmp / "leer"), "--auto",
                               "--ausgabe", str(self.tmp / "aus")], cwd=WURZEL, check=False, capture_output=True, text=True)
        self.assertNotEqual(lauf.returncode, 0)
        self.assertIn("Keine Bilder", lauf.stdout + lauf.stderr)

    def test_unsicheres_produkt_wird_nicht_gesendet(self):
        faelle = [dict(self.A, sicherheit="mittel"), dict(self.A, sicherheit="niedrig"),
                  dict(self.A, modell=""), dict(self.A, marke="unbekannt"),
                  dict(self.A, modell="n/a"), {"marke": "Nordlicht", "modell": "AirCrisp XL"}]
        for produkt in faelle:
            self.assertTrue(ist_unsicher(produkt), produkt)
        eintraege, chat, protokoll, ki = lauf(faelle)
        self.assertEqual({e["status"] for e in eintraege}, {"unsicher"})
        self.assertEqual(chat, [])
        self.assertEqual(ki.abfragen, 0)
        self.assertTrue(all(p.get("grund") for p in protokoll))

    def test_unsicher_bleibt_unsicher_auch_wenn_jemand_senden_sagt(self):
        _, chat, _, _ = lauf([dict(self.A, sicherheit="niedrig")], lambda p, t: ("senden", None))
        self.assertEqual(chat, [])


class NurSimuliert(unittest.TestCase):
    """Whatnot ist nur simuliert: kein Modul baut eine Netzverbindung auf. Einzige Ausnahme ist
    das offizielle Claude-SDK in der Erkennung, und auch das nur, wenn man es ausdrücklich wählt."""

    ERLAUBT: ClassVar[set] = {"__future__", "argparse", "base64", "dataclasses", "datetime", "json", "math", "os",
               "pathlib", "re", "subprocess", "sys", "tempfile", "time", "typing", "unicodedata"}

    def test_nur_erlaubte_importe(self):
        for datei in sorted((WURZEL / "assistent").glob("*.py")):
            baum = ast.parse(datei.read_text(encoding="utf-8"))
            for knoten in ast.walk(baum):  # auch Importe in Funktionen
                if isinstance(knoten, ast.Import):
                    namen = [a.name.split(".")[0] for a in knoten.names]
                elif isinstance(knoten, ast.ImportFrom) and not knoten.level:
                    namen = [(knoten.module or "").split(".")[0]]
                else:
                    continue
                for name in namen:
                    with self.subTest(datei=datei.name, modul=name):
                        erlaubt = self.ERLAUBT | ({"anthropic"} if datei.name == "erkennung.py" else set())
                        self.assertIn(name, erlaubt)


class HandgeschriebeneDaten(unittest.TestCase):
    """Eine eigene Produktdatei mit falschen Typen bricht den Lauf nicht ab und erfindet keinen Preis."""

    def test_falsche_typen_brechen_nichts_ab(self):
        preis = produktdaten()["preis"]
        faelle = {
            "Preisart als Liste": produktdaten(preis=dict(preis, art=["haendlerpreis"])),
            "Preisart als Objekt": produktdaten(preis=dict(preis, art={})),
            "Merkmale als Zahl": produktdaten(merkmale=5),
            "Merkmale als Text": produktdaten(merkmale="6,2 L"),
            "Merkmal als Zahl": produktdaten(merkmale=[5, "6,2 L"]),
        }
        for name, daten in faelle.items():
            with self.subTest(name):
                _, chat, protokoll, _ = lauf([PRODUKT], rech=daten)
                self.assertEqual(len(protokoll), 1)
                self.assertNotIn("6, ,", " ".join(chat))
                if name.startswith("Preisart"):
                    self.assertNotIn("\u20ac", " ".join(chat))  # ohne gültige Preisart kein Preis

    def test_produktdatei_mit_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            datei = Path(tmp) / "p.json"
            inhalt = (BEISPIELE / "produktdaten.json").read_bytes()
            datei.write_bytes(b"\xef\xbb\xbf" + inhalt)
            self.assertTrue(ProduktdatenDatei(datei).produkte)

    def test_gekuerzter_name_endet_nicht_in_einer_zahl(self):
        lang = ("AirCrisp XL Hei\u00dfluftfritteuse mit Sichtfenster, Touch-Display, sieben Programmen und "
                "Warmhaltefunktion f\u00fcr 4 Personen, Edelstahl, schwarz")
        text = zusammenfassung(NORDLICHT, produktdaten(bezeichnung=lang, merkmale=[]), [URL])
        self.assertTrue(text.endswith("Original-UVP: 149,99 \u20ac"), text)
        self.assertLessEqual(len(text), MAX_ZEICHEN)

    def test_preisaehnlicher_name_wird_beim_kuerzen_nicht_entfernt(self):
        # Steht schon im ungekürzten Namen etwas Preisähnliches, wird nicht gekürzt, bis nur die Marke
        # bleibt: der Artikel ist unsicher statt einer Ansage aus Marke und Preis.
        lang = ("Euro Cup Rennwagen Modellauto im Ma\u00dfstab eins zu achtzehn mit Fahrerfigur, Sammlerbox, "
                "Zertifikat und Ständer aus Acryl in Rot")
        with self.assertRaises(ValueError):
            zusammenfassung(dict(PRODUKT, marke="Formula 1"), produktdaten(bezeichnung=lang, merkmale=[]), [URL])

    def test_modellname_wie_ein_betrag(self):
        pro = {"marke": "Acme", "modell": "Pro 1.50", "variante": "", "sicherheit": "hoch"}
        # ohne Bezeichnung: vorsichtshalber zurückgehalten
        eintraege, chat, _, _ = lauf([pro], rech=produktdaten(preis=None, merkmale=[], bezeichnung=None))
        self.assertEqual((eintraege[0]["status"], chat), ("unsicher", []))
        # auch nach einer Korrektur von Hand auf genau diesen Namen: weiter zurückgehalten
        antworten = iter([("korrigieren", {"marke": "Acme", "modell": "Pro 1.50", "variante": ""}),
                          ("senden", None), ("ueberspringen", None)])
        eintraege, chat, _, _ = lauf([dict(pro, sicherheit="niedrig")], lambda p, t: next(antworten),
                                     rech=produktdaten(preis=None, merkmale=[], bezeichnung=None))
        self.assertEqual((eintraege[0]["status"], eintraege[0]["korrigiert"], chat), ("unsicher", True, []))
        # mit Bezeichnung aus der Produktdatei: gesendet
        with tempfile.TemporaryDirectory() as tmp:
            datei = Path(tmp) / "p.json"
            datei.write_text(json.dumps({"produkte": [dict(pro, bezeichnung="Standmixer Pro")]}), encoding="utf-8")
            ordner = Path(tmp) / "aus"
            eintraege = verarbeite(["b.png"], FesteKI({"b.png": pro}, {}), ProduktdatenDatei(datei),
                                   SimulierterChat(ordner, zeige=lambda t: None), ProtokollDatei(ordner),
                                   zeige=lambda t: None)
            self.assertEqual(eintraege[0]["status"], "gesendet")
            self.assertIn("Standmixer Pro", (ordner / "chat.txt").read_text(encoding="utf-8"))

    def test_quelle_ohne_host_ist_keine_quelle(self):
        for url in ("https://", "http://", "https:///pfad"):
            with self.subTest(url):
                preis = dict(produktdaten()["preis"], quelle_url=url)
                self.assertEqual(preis_text(preis, [url]), "")

    def test_protokoll_mit_bom_schuetzt_weiter(self):
        ordner = tempfile.mkdtemp()
        lauf([NORDLICHT], ordner=ordner)
        datei = Path(ordner) / "protokoll.jsonl"
        datei.write_bytes(b"\xef\xbb\xbf" + datei.read_bytes().replace(b"\n", b"\r\n"))
        eintraege, chat, _, _ = lauf([NORDLICHT], ordner=ordner)
        self.assertEqual(eintraege[0]["status"], "dublette")
        self.assertEqual(len(chat), 1)


class Schluessel(unittest.TestCase):
    def test_ohne_schluessel_bricht_claude_mit_hinweis_ab(self):
        echt = lade_schluessel
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch("assistent.__main__.lade_schluessel", lambda: echt(Path(tmp) / ".env")), \
                mock.patch("assistent.__main__.ClaudeErkennung") as claude, \
                self.assertRaises(SystemExit) as abbruch:
            main([str(BEISPIELE / "bilder"), "--auto", "--erkennung", "claude", "--ausgabe", tmp])
        self.assertIn("ANTHROPIC_API_KEY", str(abbruch.exception))
        self.assertIn("Demo-Modus", str(abbruch.exception))
        claude.assert_not_called()

    def lies(self, inhalt, kodierung="utf-8"):
        with tempfile.TemporaryDirectory() as tmp:
            datei = Path(tmp) / ".env"
            datei.write_bytes(inhalt.encode(kodierung))
            with mock.patch.dict(os.environ, {}, clear=True):
                lade_schluessel(datei)
                return os.environ.get("ANTHROPIC_API_KEY")

    def test_uebliche_schreibweisen(self):
        self.assertEqual(self.lies("export ANTHROPIC_API_KEY=abc123\n"), "abc123")
        self.assertEqual(self.lies("ANTHROPIC_API_KEY=abc123\n", kodierung="utf-8-sig"), "abc123")
        self.assertEqual(self.lies("ANTHROPIC_API_KEY=abc123  # mein Schlüssel\n"), "abc123")
        self.assertEqual(self.lies("ANTHROPIC_API_KEY='ab#c'\n"), "ab#c")
        self.assertEqual(self.lies("ANTHROPIC_API_KEY=abc123\r\n"), "abc123")
        self.assertIsNone(self.lies("# ANTHROPIC_API_KEY=abc123\n"))
        self.assertEqual(self.lies("ANTHROPIC_API_KEY=abc123\t# mit Tab\n"), "abc123")
        self.assertEqual(self.lies("# Schlüssel für Windows\nANTHROPIC_API_KEY=abc123\n",
                                   kodierung="cp1252"), "abc123")

    def test_gitignore_haelt_alle_env_dateien_fern(self):
        # Wirkung der Muster nachgebildet (fnmatch je Dateiname reicht für diese einfachen Muster);
        # ohne git check-ignore, damit der Test auch ohne Git-Repository läuft.
        muster = [z for z in (WURZEL / ".gitignore").read_text(encoding="utf-8").splitlines()
                  if z.startswith((".env", "*.env", "!.env"))]

        def ignoriert(name):
            treffer = False
            for m in muster:
                if m.startswith("!") and fnmatch.fnmatch(name, m[1:]):
                    treffer = False
                elif not m.startswith("!") and fnmatch.fnmatch(name, m):
                    treffer = True
            return treffer
        for name in (".env", ".env.local", ".env~", ".env copy", ".env (1)", "local.env", "secrets.env", ".env.bak"):
            self.assertTrue(ignoriert(name), name)
        self.assertFalse(ignoriert(".env.example"))

    def test_schluessel_steht_in_keiner_ausgabe(self):
        geheim = "TESTWERT-NICHT-ECHT-4711"
        umgebung = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC")}
        umgebung["ANTHROPIC_API_KEY"] = geheim
        umgebung["ANTHROPIC_BASE_URL"] = "http://127.0.0.1:9"  # nie ein echter Aufruf, auch mit SDK
        lauf = subprocess.run([sys.executable, "-m", "assistent", "beispiele/bilder", "--auto",
                               "--erkennung", "claude", "--ausgabe", tempfile.mkdtemp()],
                              cwd=WURZEL, check=False, capture_output=True, text=True, env=umgebung)
        self.assertNotIn("4711", lauf.stdout + lauf.stderr)
        if lauf.returncode:  # ohne Paket anthropic: klare Meldung statt Traceback
            self.assertIn("anthropic", lauf.stdout + lauf.stderr)
            self.assertNotIn("Traceback", lauf.stderr)


class Bedienung(unittest.TestCase):
    """Konsolenabfrage: nur Enter sendet; alles Unklare fragt neu; EOF überspringt."""

    A: ClassVar[dict] = NORDLICHT
    B: ClassVar[dict] = FJORDTON

    TEXT = "NORDLICHT AirCrisp XL – 6,2 L"

    def frage(self, *eingaben, text=TEXT):
        folge, gefragt = iter(eingaben), []

        def eingabe(aufforderung=""):
            gefragt.append(aufforderung)
            try:
                return next(folge)
            except StopIteration:
                raise EOFError from None
        with mock.patch.object(builtins, "input", eingabe), mock.patch.object(builtins, "print"):
            return frage_mensch({}, text), len(gefragt)

    def test_nur_enter_sendet(self):
        self.assertEqual(self.frage(""), (("senden", None), 1))

    def test_nur_leerraum_ist_kein_enter(self):
        for leer in (" ", "   ", "\t", " ", "　"):
            with self.subTest(repr(leer)):
                self.assertEqual(self.frage(leer, "u"), (("ueberspringen", None), 2))
                self.assertEqual(self.frage(leer, "", text=None), (("ueberspringen", None), 2))

    def test_unklare_eingabe_fragt_neu_und_sendet_nicht(self):
        for falsch in ("n", "nein", "x", "s", "ja", "1"):
            with self.subTest(falsch):
                self.assertEqual(self.frage(falsch, "u"), (("ueberspringen", None), 2))
                self.assertEqual(self.frage(falsch), (("ueberspringen", None), 2))

    def test_gross_und_leerzeichen_werden_toleriert(self):
        self.assertEqual(self.frage(" U ")[0], ("ueberspringen", None))
        self.assertEqual(self.frage("K", "Fjordton; Welle 2; ")[0],
                         ("korrigieren", {"marke": "Fjordton", "modell": "Welle 2", "variante": ""}))

    def test_fehlerhafte_korrektur_fragt_neu(self):
        for falsch in ("Fjordton", " ; Welle 2", "Fjordton; ", "A; B; C; D", ";;"):
            with self.subTest(falsch):
                ergebnis, gefragt = self.frage("k", falsch, "u")
                self.assertEqual(ergebnis, ("ueberspringen", None))
                self.assertEqual(gefragt, 3)

    def test_eof_in_der_korrektur_ueberspringt(self):
        self.assertEqual(self.frage("k")[0], ("ueberspringen", None))

    def test_ohne_text_kann_nicht_gesendet_werden(self):
        self.assertEqual(self.frage("", text=None)[0], ("ueberspringen", None))
        self.assertEqual(self.frage("x", "", text=None), (("ueberspringen", None), 2))
        self.assertEqual(self.frage("k", "Fjordton; Welle 2", text=None)[0][0], "korrigieren")

    def test_ueberspringen_sendet_nichts_und_sperrt_das_produkt_nicht(self):
        antworten = iter([("ueberspringen", None), ("senden", None)])
        eintraege, chat, _, _ = lauf([self.A, self.A], lambda p, t: next(antworten))
        self.assertEqual([e["status"] for e in eintraege], ["uebersprungen", "gesendet"])
        self.assertEqual(len(chat), 1)

    def test_anzeige_schreibt_uebersprungen_mit_umlaut_das_protokoll_nicht(self):
        gezeigt, ordner = [], tempfile.mkdtemp()
        ki = FesteKI({"b.png": self.A}, produktdaten())
        verarbeite(["b.png"], ki, ki, SimulierterChat(ordner, zeige=lambda t: None), ProtokollDatei(ordner),
                   lambda p, t: ("ueberspringen", None), zeige=gezeigt.append)
        self.assertIn("  nicht gesendet: übersprungen", gezeigt)
        self.assertEqual(ProtokollDatei(ordner).eintraege()[0]["status"], "uebersprungen")
        ausgabe = io.StringIO()
        with mock.patch.object(builtins, "input", lambda _="": "u"), contextlib.redirect_stdout(ausgabe):
            main([str(BEISPIELE / "bilder"), "--ausgabe", tempfile.mkdtemp()])
        ergebnis = next(z for z in ausgabe.getvalue().splitlines() if z.startswith("Ergebnis:"))
        self.assertIn("× übersprungen", ergebnis)
        self.assertNotIn("uebersprungen", ausgabe.getvalue())

    def test_korrektur_fragt_produktdaten_neu_ab_und_sendet(self):
        antworten = iter([("korrigieren", {"marke": "Fjordton", "modell": "Welle 2", "variante": ""}),
                          ("senden", None)])
        eintraege, chat, protokoll, ki = lauf([dict(self.A, sicherheit="niedrig")], lambda p, t: next(antworten))
        self.assertEqual(eintraege[0]["status"], "gesendet")
        self.assertTrue(protokoll[0]["korrigiert"])
        self.assertEqual(ki.abfragen, 1)
        self.assertTrue(chat[0].startswith("/announce FJORDTON Welle 2"))


class Artikelwechsel(unittest.TestCase):
    @staticmethod
    def flaeche(r, g, b):
        return bytes([r, g, b]) * (SIGNATUR_BYTES // 3)

    def test_wechsel_und_wiederholung(self):
        rot, blau = self.flaeche(200, 30, 30), self.flaeche(30, 30, 200)
        fast_rot = self.flaeche(205, 32, 28)
        self.assertEqual(wechsel([rot, fast_rot, rot, blau, blau, rot]), [0, 3, 5])
        self.assertEqual(wechsel([]), [])

    def test_gleich_helle_farben_sind_verschiedene_artikel(self):
        # Rot und Grün mit gleicher Helligkeit: in Graustufen nicht zu unterscheiden
        self.assertEqual(wechsel([self.flaeche(255, 0, 0), self.flaeche(0, 130, 0)]), [0, 1])

    def test_signatur_ist_farbig(self):
        sig = signatur(BEISPIELE / "bilder" / "01-heissluftfritteuse.png")
        self.assertEqual(len(sig), SIGNATUR_BYTES)
        self.assertTrue(any(sig[i] != sig[i + 2] for i in range(0, len(sig), 3)))  # Rot ≠ Blau

    def test_langsames_wandern_wird_bemerkt(self):
        stufen = [self.flaeche(v, v, v) for v in range(0, 100, 8)]  # je Schritt unter der Schwelle
        self.assertGreater(len(wechsel(stufen)), 1)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def ffmpeg(self, *argumente):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *argumente], check=True)

    def test_fremde_formate_und_groessen(self):
        quelle = BEISPIELE / "bilder" / "03-kopfhoerer.png"
        ordner = self.tmp / "bilder"
        ordner.mkdir()
        faelle = {"a-winzig.png": "scale=1:1", "b-gross.png": "scale=4000:3000",
                  "c-hoch.jpeg": "scale=300:900", "d-foto.JPG": "scale=640:480", "e-anim.gif": "scale=200:200"}
        for name, vf in faelle.items():
            self.ffmpeg("-i", str(quelle), "-vf", vf, "-frames:v", "1", str(ordner / name))
        for bild in sorted(ordner.iterdir()):
            with self.subTest(bild.name):
                self.assertEqual(len(signatur(bild)), SIGNATUR_BYTES)
        self.assertEqual([p.name for p in einzelbilder(ordner)], sorted(faelle))
        self.assertFalse(any(isinstance(b, Unlesbar) for b in artikelbilder(ordner, self.tmp / "arbeit")))

    def test_ordner_wird_natuerlich_sortiert(self):
        ordner = self.tmp / "bilder"
        ordner.mkdir()
        for nr, farbe in ((2, "red"), (10, "blue"), (1, "green")):
            self.ffmpeg("-f", "lavfi", "-i", f"color=c={farbe}:s=64x64", "-frames:v", "1",
                        str(ordner / f"{nr}.png"))
        self.assertEqual([p.name for p in artikelbilder(ordner, self.tmp / "arbeit")],
                         ["1.png", "2.png", "10.png"])

    def test_sehr_kurzes_video(self):
        video = self.tmp / "kurz.mp4"
        self.ffmpeg("-f", "lavfi", "-i", "color=c=red:s=320x240:d=0.5", "-pix_fmt", "yuv420p", str(video))
        self.assertEqual(len(artikelbilder(video, self.tmp / "arbeit")), 1)

    def test_zehn_minuten_video_ohne_massen_bilder(self):
        video = self.tmp / "lang.mp4"
        self.ffmpeg("-f", "lavfi", "-i", "color=c=red:s=64x64:r=1:d=200", "-f", "lavfi", "-i",
                    "color=c=blue:s=64x64:r=1:d=200", "-f", "lavfi", "-i", "color=c=green:s=64x64:r=1:d=200",
                    "-filter_complex", "[0][1][2]concat=n=3:v=1", "-pix_fmt", "yuv420p", str(video))
        arbeit = self.tmp / "arbeit"
        bilder = artikelbilder(video, arbeit)
        self.assertEqual(len(bilder), 3)
        self.assertTrue(all(Path(b).is_file() for b in bilder))
        self.assertLessEqual(len(list(arbeit.glob("*"))), 3)  # keine 600 Einzelbilder auf der Platte

    def test_startbilder_tragen_die_sekunde_des_wechsels(self):
        video = self.tmp / "wechsel.mp4"
        self.ffmpeg("-f", "lavfi", "-i", "color=c=red:s=64x64:r=1:d=3", "-f", "lavfi", "-i",
                    "color=c=blue:s=64x64:r=1:d=4", "-f", "lavfi", "-i", "color=c=green:s=64x64:r=1:d=3",
                    "-filter_complex", "[0][1][2]concat=n=3:v=1", "-pix_fmt", "yuv420p", str(video))
        namen = [Path(b).name for b in artikelbilder(video, self.tmp / "arbeit")]
        self.assertEqual(namen, ["start-000000.png", "start-000003.png", "start-000007.png"])

    def test_mehr_als_hundert_wechsel_brechen_den_lauf_nicht_ab(self):
        video = self.tmp / "viele.mp4"
        self.ffmpeg("-f", "lavfi", "-i", "nullsrc=s=16x16:r=1:d=130,format=rgb24,"
                    "geq=r='255*mod(N,2)':g='255*mod(floor(N/2),2)':b='0'", "-pix_fmt", "yuv420p", str(video))
        namen = [Path(b).name for b in artikelbilder(video, self.tmp / "arbeit")]
        self.assertEqual(namen, [f"start-{s:06d}.png" for s in range(130)])

    def test_dateiname_mit_doppelpunkt_aus_dem_aktuellen_ordner(self):
        ordner = self.tmp / "bilder"
        ordner.mkdir()
        for name in ("foto:1.png", "pipe:1.png", "concat:z.png"):
            shutil.copy(BEISPIELE / "bilder" / "03-kopfhoerer.png", ordner / name)
        vorher = Path.cwd()
        os.chdir(ordner)
        self.addCleanup(os.chdir, vorher)
        self.assertFalse([b.name for b in artikelbilder(".", self.tmp / "arbeit") if isinstance(b, Unlesbar)])

    def test_ffmpeg_bekommt_keine_schluessel_aus_der_umgebung(self):
        gesehen, befehle = [], []

        def lauf(befehl, **kwargs):
            gesehen.append(kwargs.get("env"))
            befehle.append((befehl, kwargs.get("stdin")))
            return subprocess.CompletedProcess(befehl, 0, stdout=b"\0" * SIGNATUR_BYTES, stderr=b"")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "TESTWERT-NICHT-ECHT"}), \
                mock.patch("assistent.bilder.subprocess.run", side_effect=lauf):
            signatur(BEISPIELE / "bilder" / "01-heissluftfritteuse.png")
        self.assertTrue(gesehen and gesehen[0] is not None)
        self.assertFalse([k for k in gesehen[0] if k.startswith("ANTHROPIC")])
        # ffmpeg liest keine Tasten aus dem Terminal (Härtung; ein Abbruch per Taste war im
        # Versuch nicht nachstellbar, deshalb nur die Aufrufargumente).
        self.assertIn("-nostdin", befehle[0][0])
        self.assertIs(befehle[0][1], subprocess.DEVNULL)

    def test_schwelle_nur_zwischen_null_und_eins(self):
        for wert in ("0", "1", "-0.1", "2", "nan", "inf", "abc"):
            with self.subTest(wert):
                lauf = subprocess.run([sys.executable, "-m", "assistent", "beispiele/bilder", "--auto",
                                       "--ausgabe", str(self.tmp / "aus"), "--schwelle", wert],
                                      cwd=WURZEL, check=False, capture_output=True, text=True)
                self.assertEqual(lauf.returncode, 2, lauf.stdout)
                self.assertIn("schwelle", lauf.stderr)


class Sammlung(unittest.TestCase):
    """Alle Beispiele zur Preisregel und zu den Dubletten als Tabelle, je Beispiel ein Untertest.
    Jede Änderung an Preismuster oder Schlüssel läuft gegen die ganze Sammlung."""

    # Merkmal fällt weg: ein Preis darf nur über das Preisfeld mit Quelle in den Text.
    PREIS_FAELLT: ClassVar[list] = [
        "nur 99,99 \u20ac", "UVP 120 EUR", "$ 49", "statt 199,-", "f\u00fcr 59 Euro", "ab 49,99", "nur 9,-",
        "statt 19,90", "kostet 5,00", "f\u00fcr 12,50", "199,-", "Gutschein 10 \u20ac", "inkl. Gutschein 10 \u20ac",
        "Neupreis 99,00", "Aktionspreis 49,99", "Sonderpreis 79", "49,\u2013", "statt 199,\u2013", "49,99",
        "jetzt 49,99", "statt 199", "nur 99", "\uff0449", "U.V.P. 129", "99EUR", "99,99EUR", "UVP129", "99usd",
        "EUR99", "99 Cent", "49 Franken", "49 Pfund", "price 99", "RRP 99", "VK 99", "ab 49,99 im Angebot",
        "zum Preis von 99", "Preis inkl. MwSt. 99", "Preis in Euro: 99", "EUR: 99", "nur 1299,99",
        "statt 1299,00 heute", "ab 1299,00 im Set", "1299,-", "1299,99", "kostet 1299,99",
        # Abkürzungen und englische Beträge
        "UPE 129", "EVP 129", "MSRP 129", "SRP 129", "U-V-P 129", "49.99", "Sale 1,299.00", "Angebot 49.99",
        "statt 199.90 heute", "ab 49.99 im Angebot", "f\u00fcr 49.99 sichern",
        # Schlüsselwort direkt vor einer Ganzzahl mit Folgetext; Währungswort nach Trennzeichen
        "statt 199 heute", "nur 99 heute", "jetzt 99 sichern", "99-EUR", "99/EUR",
        # Satzende-Punkt oder Auslassung nach der Zahl; englische Beträge ohne Trenner
        "Heute nur 49.", "statt 1.299.", "ab 99\u2026", "jetzt nur 99.", "statt 199.", "kostet 5.", "f\u00fcr 59.",
        "nur 99..", "Angebot 49.99.", "Sale 1,299.00.", "Sale 1299.99", "Angebot 12345.00", "49.99.",
    ]
    # Merkmal bleibt: Mengen, Maße, Wörter ohne Betrag.
    PREIS_BLEIBT: ClassVar[list] = [
        "7,3 L", "6,2 L", "1,25 kg", "40 h Akku", "Bluetooth 5.3", "2.000 W", "ab 3 Jahren", "nur Handw\u00e4sche",
        "ab Werk geeicht", "Ladekabel", "abnehmbarer Deckel", "Kabel 1,50 m", "0,33 l", "f\u00fcr 4 Personen",
        "f\u00fcr 0,75 l", "nur 1,50 m lang", "ab 3,00 m", "ab 18,00 Uhr", "Euro-Stecker", "preisgekr\u00f6ntes Design",
        "Preis-Leistungs-Sieger", "Kabel 1.5 m", "nur 2 St\u00fcck", "USB 3.0", "Version 2.0", "Bluetooth 5.3.",
        "nur 1,5 m", "ab 3 Jahren.",
        # Zeit- und Altersangaben
        "ab 9 Monaten", "ab 18 Monate", "ab 3 Jahren", "30 Tage", "f\u00fcr 2 Wochen", "nur 1 Tag", "ab 1 Monat",
        "geeignet ab 1 Jahr", "f\u00fcr 8 Stunden Akku", "ab 30 Minuten", "f\u00fcr 2 Stunden", "ab 10 Sekunden",
        # Ordnungszahl vor einem Zeitwort, Aufzählungen
        "Brei ab 5. Monat", "Topfset f\u00fcr 2, 4 oder 6 Personen", "ab 6, 9 und 12 Jahren", "f\u00fcr 1, 2 oder 3 Tassen",
    ]

    # Bekannte Grenzen, wie in der README genannt: fällt vorsichtshalber weg, obwohl kein Preis ...
    VORSICHTIG_WEG: ClassVar[list] = [
        "Schulranzen ab 1. Klasse", "H\u00fclle f\u00fcr 2. Generation", "Firmware 1.10", "Euro-Stecker, 230 V",
        "30 Sek. Timer", "f\u00fcr 2 Tassen",
    ]
    # ... und wird nicht als Preis erkannt.
    NICHT_ERKANNT: ClassVar[list] = ["VK99", "99 Euros", "Price from 99", "nur heute 99", "neunundneunzig Euro"]

    def test_bekannte_grenzen(self):
        for merkmal in self.VORSICHTIG_WEG:
            with self.subTest(weg=merkmal):
                self.assertEqual(ohne_preis(merkmal), "")
        for merkmal in self.NICHT_ERKANNT:
            with self.subTest(bleibt=merkmal):
                self.assertEqual(ohne_preis(merkmal), merkmal)

    def test_preis_faellt(self):
        for merkmal in self.PREIS_FAELLT:
            with self.subTest(merkmal):
                self.assertEqual(ohne_preis(merkmal), "")

    def test_preis_bleibt(self):
        for merkmal in self.PREIS_BLEIBT:
            with self.subTest(merkmal):
                self.assertEqual(ohne_preis(merkmal), merkmal)

    def test_modellname_mit_vk_bleibt(self):
        for modell in ("VK200", "Kobold VK200"):
            with self.subTest(modell):
                text = zusammenfassung(dict(PRODUKT, modell=modell), {"merkmale": []}, [URL])
                self.assertIn(modell, text)

    # (Marke, Modell, Variante) gegen (Marke, Modell, Variante)
    GLEICH: ClassVar[list] = [
        (("Nordlicht", "Air-Crisp", ""), ("NORDLICHT", "AirCrisp", "")),
        (("Acme", "Pro 1.5", ""), ("acme", "Pro 1,5", "")),
        (("Acme", "Mixer 1.000 W", ""), ("Acme", "Mixer 1000 W", "")),
        (("Acme", "Mixer 1,000 W", ""), ("Acme", "Mixer 1000 W", "")),
        (("Acme", "Cam 360\u00b0", ""), ("Acme", "Cam 360", "")),
        (("Acme", "Galaxy S24+", ""), ("Acme", "Galaxy S24 Plus", "")),
        (("Acme", "Galaxy S24 +", ""), ("Acme", "Galaxy S24+", "")),
        (("Nordlicht", "AirCrisp\u2122 XL", ""), ("Nordlicht", "AirCrisp XL", "")),
        (("Nordlicht\u00ae", "AirCrisp XL", ""), ("Nordlicht", "AirCrisp XL", "")),
        (("Nordlicht", "AirCrisp XL", "unbekannt"), ("Nordlicht", "AirCrisp XL", "")),
        (("Nordlicht", "AirCrisp XL", "n/a"), ("Nordlicht", "AirCrisp XL", "")),
    ]
    VERSCHIEDEN: ClassVar[list] = [
        (("Acme", "Pro 1.5", ""), ("Acme", "Pro 15", "")),
        (("Acme", "Pro 1.50", ""), ("Acme", "Pro 150", "")),
        (("Acme", "Mixer 1.000 W", ""), ("Acme", "Mixer 1 W", "")),
        (("Acme", "Galaxy S24+", ""), ("Acme", "Galaxy S24", "")),
        (("Acme", "Galaxy S24 +", ""), ("Acme", "Galaxy S24", "")),
        (("Nordlicht", "AirCrisp XL", "schwarz"), ("Nordlicht", "AirCrisp XL", "")),
    ]

    @staticmethod
    def schluessel_von(teile):
        return schluessel(dict(zip(("marke", "modell", "variante"), teile)))

    def test_dubletten_gleich(self):
        for a, b in self.GLEICH:
            with self.subTest(f"{a} = {b}"):
                self.assertEqual(self.schluessel_von(a), self.schluessel_von(b))

    def test_dubletten_verschieden(self):
        for a, b in self.VERSCHIEDEN:
            with self.subTest(f"{a} != {b}"):
                self.assertNotEqual(self.schluessel_von(a), self.schluessel_von(b))


class DemoLauf(unittest.TestCase):
    """Die eingecheckten Beispielausgaben müssen sich aus den Beispielen wieder ergeben."""

    def lauf(self, quelle):
        with tempfile.TemporaryDirectory() as tmp:
            bilder = artikelbilder(quelle, Path(tmp) / "bilder")
            eintraege = verarbeite(bilder, *demo(), SimulierterChat(tmp, zeige=lambda t: None),
                                   ProtokollDatei(tmp), zeige=lambda t: None)
            return eintraege, (Path(tmp) / "chat.txt").read_text(encoding="utf-8")

    @staticmethod
    def ohne_laufwerte(eintraege):
        return [{k: v for k, v in e.items() if k not in ("zeit", "latenz_s", "bild")} for e in eintraege]

    def test_bilder_ergeben_die_eingecheckten_ausgaben(self):
        eintraege, chat = self.lauf(BEISPIELE / "bilder")
        self.assertEqual(chat, (BEISPIELE / "ausgabe" / "chat.txt").read_text(encoding="utf-8"))
        erwartet = [json.loads(z) for z in
                    (BEISPIELE / "ausgabe" / "protokoll.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(self.ohne_laufwerte(eintraege), self.ohne_laufwerte(erwartet))
        self.assertEqual([e["status"] for e in eintraege],
                         ["gesendet", "gesendet", "unsicher", "gesendet", "dublette"])

    def test_video_ergibt_denselben_chat(self):
        _, chat = self.lauf(BEISPIELE / "show.mp4")
        self.assertEqual(chat, (BEISPIELE / "ausgabe" / "chat.txt").read_text(encoding="utf-8"))

    def test_beispielausgaben_halten_die_regeln(self):
        zeilen = (BEISPIELE / "ausgabe" / "chat.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(zeilen), 3)
        for zeile in zeilen:
            self.assertTrue(zeile.startswith("/announce "))
            self.assertLessEqual(len(zeile[len("/announce "):]), MAX_ZEICHEN)
        self.assertEqual(len(zeilen), len(set(zeilen)))
        self.assertNotIn("€", zeilen[2])  # Thermobecher: Preisquelle nicht belegt


S = "\ud83d"  # ungepaartes Surrogat, die erste Hälfte eines Emoji, so wie es eine Antwort liefern kann


class Surrogate(unittest.TestCase):
    """Ein ungepaartes Surrogat in Marke, Modell oder Hinweis bricht den Lauf nicht ab. In Marke, Modell
    oder Variante macht es das Produkt unsicher: im Text würde es zum Leerzeichen („49 ,99“)."""

    PRODUKTE: ClassVar[list] = [
        dict(NORDLICHT, hinweis=f"Logo{S}"),  # nur im Hinweis: bleibt sicher
        {"marke": f"Fjord{S}ton", "modell": "Welle 2", "variante": "", "sicherheit": "hoch",
         "hinweis": f"Logo halb{S}"},
        dict(FJORDTON, hinweis=""),
    ]

    def starte(self, ordner):
        """Ein Lauf über das CLI mit drei Bildern; die Konsole ist ein strikter UTF-8-Strom wie ein Terminal."""
        bilder = Path(ordner) / "bilder"
        bilder.mkdir(exist_ok=True)
        for name in ("01-heissluftfritteuse.png", "03-kopfhoerer.png", "05-thermobecher.png"):
            shutil.copy(BEISPIELE / "bilder" / name, bilder / name)
        folge = iter(self.PRODUKTE)

        class FolgeKI:
            def __init__(self, *_):
                pass

            def erkenne(self, bild):
                return dict(next(folge))

        konsole = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with mock.patch("assistent.__main__.DemoErkennung", FolgeKI), mock.patch.object(sys, "stdout", konsole):
            main([str(bilder), "--auto", "--ausgabe", str(Path(ordner) / "aus")])
        konsole.flush()
        return konsole.buffer.getvalue().decode("utf-8")

    def test_lauf_und_neustart_brechen_nicht_ab(self):
        with tempfile.TemporaryDirectory() as ordner:
            konsole = self.starte(ordner)
            protokoll = ProtokollDatei(Path(ordner) / "aus").eintraege()
            # Mit --auto: das zweite Bild wird nicht gesendet, der Lauf geht zum dritten weiter.
            self.assertEqual([e["status"] for e in protokoll], ["gesendet", "unsicher", "gesendet"])
            self.assertIn("Logo halb\\ud83d", konsole)  # Grund bei UNSICHER, roh angezeigt
            # Die Protokollzeile ist lesbar und ergibt zurückgelesen dasselbe Produkt.
            self.assertEqual(protokoll[1]["erkennung"], self.PRODUKTE[1])
            self.assertEqual(protokoll[1]["grund"], f"Logo halb{S}")
            konsole = self.starte(ordner)  # Neustart im selben Ausgabeordner
            protokoll = ProtokollDatei(Path(ordner) / "aus").eintraege()
            self.assertEqual([e["status"] for e in protokoll][3:], ["dublette", "unsicher", "dublette"])
            chat = (Path(ordner) / "aus" / "chat.txt").read_text(encoding="utf-8").splitlines()
            beispiel = (BEISPIELE / "ausgabe" / "chat.txt").read_text(encoding="utf-8").splitlines()
            self.assertEqual(chat, beispiel[:2])

    def test_preisfaelle_und_zerrissene_marke_werden_nicht_gesendet(self):
        faelle = [dict(PRODUKT, modell=f"Pro 49{S},99"), dict(PRODUKT, modell=f"Pro 49,{S}99"),
                  dict(PRODUKT, modell=f"Pro 49{S}.99"), dict(PRODUKT, modell=f"Pro 1.299{S},00"),
                  dict(PRODUKT, marke=f"Fjord{S}ton"), dict(PRODUKT, variante=f"schwarz{S}"),
                  dict(PRODUKT, marke=S),
                  # auch die tiefe Hälfte und die Grenzen des Bereichs
                  dict(PRODUKT, modell="Pro 49\ude00,99"), dict(PRODUKT, marke="Fjord\udfffton"),
                  dict(PRODUKT, modell="Pro 49\ud800,99")]
        for produkt in faelle:
            with self.subTest(produkt):
                self.assertTrue(ist_unsicher(produkt))
                eintraege, chat, protokoll, _ = lauf([produkt, NORDLICHT])
                self.assertEqual([e["status"] for e in eintraege], ["unsicher", "gesendet"])
                self.assertEqual(len(chat), 1)
                self.assertTrue(chat[0].startswith("/announce NORDLICHT"))
                self.assertEqual(protokoll[0]["erkennung"], produkt)

    def test_vollstaendiges_emoji_wie_bisher(self):
        emoji = dict(PRODUKT, marke="Beispiel\U0001f600marke")
        self.assertFalse(ist_unsicher(emoji))
        eintraege, chat, _, _ = lauf([emoji])
        self.assertEqual(eintraege[0]["status"], "gesendet")
        erwartet = "/announce BEISPIEL\U0001f600MARKE Luftkocher XL – 7,3 L, Umluft-Technik. Original-UVP: 149,99 €"
        self.assertEqual(chat, [erwartet])
        im_modell = dict(PRODUKT, modell="Luftkocher \U0001f600")
        self.assertFalse(ist_unsicher(im_modell))
        eintraege, chat, _, _ = lauf([im_modell])
        self.assertEqual(eintraege[0]["status"], "gesendet")
        self.assertTrue(chat[0].startswith("/announce BEISPIELMARKE Luftkocher \U0001f600"), chat)

    def test_grenze_unten_d7ff_ist_kein_surrogat(self):
        produkt = dict(PRODUKT, modell="Luftkocher \ud7ff XL")
        self.assertFalse(ist_unsicher(produkt))
        eintraege, _, _, _ = lauf([produkt])
        self.assertEqual(eintraege[0]["status"], "gesendet")

    def test_grenze_oben_e000_ist_kein_surrogat(self):
        produkt = dict(PRODUKT, modell="Luftkocher \ue000 XL")
        self.assertFalse(ist_unsicher(produkt))
        eintraege, _, _, _ = lauf([produkt])
        self.assertEqual(eintraege[0]["status"], "gesendet")

    def test_nach_korrektur_wird_gesendet(self):
        antworten = iter([("korrigieren", {"marke": "Fjordton", "modell": "Welle 2", "variante": ""}),
                          ("senden", None)])
        eintraege, chat, protokoll, _ = lauf([dict(FJORDTON, marke=f"Fjord{S}ton")], lambda p, t: next(antworten))
        self.assertEqual(eintraege[0]["status"], "gesendet")
        self.assertTrue(chat[0].startswith("/announce FJORDTON Welle 2"), chat)
        self.assertEqual(protokoll[0]["vor_korrektur"]["erkennung"]["marke"], f"Fjord{S}ton")
        self.assertIsNone(protokoll[0]["vor_korrektur"]["text"])  # vor der Korrektur unsicher, kein Text


if __name__ == "__main__":
    unittest.main()
