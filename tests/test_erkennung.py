"""Erkennung: austauschbare Schnittstelle, Demo und Claude mit nachgebildeten Antworten.

Kein Netz, kein Schlüssel: ClaudeErkennung bekommt einen Stellvertreter-Client. Ob die echte API
so antwortet, ist damit nicht geprüft.
"""
import base64
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from assistent.__main__ import MAX_ERKENNUNGEN, main
from assistent.chat import Protokoll, SimulierterChat
from assistent.erkennung import (
    MAX_BASE64,
    MAX_RAND,
    MODELL,
    ClaudeErkennung,
    DemoErkennung,
    json_aus,
    neuer_client,
)
from assistent.kette import ist_unsicher, verarbeite
from assistent.produktdaten import ProduktdatenDatei

BEISPIELE = Path(__file__).resolve().parent.parent / "beispiele"
BILD = BEISPIELE / "bilder" / "01-heissluftfritteuse.png"
PRODUKT = {"marke": "Nordlicht", "modell": "AirCrisp XL", "variante": "", "merkmale_sichtbar": [],
           "sicherheit": "hoch", "hinweis": ""}
# Ein WebP mit 1x1 Pixel (verlustfrei, 34 Bytes). ffmpeg kann WebP hier lesen, aber nicht schreiben.
WEBP_1X1 = base64.b64decode("UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA==")


def antwort(daten, stop="end_turn"):
    return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=json.dumps(daten))])


class ClaudeMitStellvertreter(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def erkennung(self, *antworten):
        folge, self.anfragen = iter(antworten), []

        def create(**anfrage):
            self.anfragen.append(anfrage)
            return next(folge)
        return ClaudeErkennung(client=SimpleNamespace(messages=SimpleNamespace(create=create)))

    def gesendetes_bild(self):
        quelle = self.anfragen[0]["messages"][0]["content"][0]["source"]
        self.assertEqual((quelle["type"], quelle["media_type"]), ("base64", "image/png"))
        png = self.tmp / "gesendet.png"
        png.write_bytes(base64.b64decode(quelle["data"]))
        return png

    def groesse(self, bild):
        aus = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=width,height,pix_fmt", "-of", "csv=p=0", str(bild)],
                             capture_output=True, text=True, check=True).stdout.strip().split(",")
        return int(aus[0]), int(aus[1]), aus[2]

    def ffmpeg(self, *argumente):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *argumente], check=True)

    def test_anfrage_ohne_werkzeuge_mit_schema(self):
        produkt = self.erkennung(antwort(PRODUKT)).erkenne(BILD)
        anfrage = self.anfragen[0]
        self.assertEqual(anfrage["model"], MODELL)
        self.assertEqual(set(anfrage), {"model", "max_tokens", "messages", "output_config"})  # nichts sonst
        self.assertEqual(anfrage["output_config"]["format"]["type"], "json_schema")
        self.assertEqual(produkt["marke"], "Nordlicht")
        self.assertFalse(ist_unsicher(produkt))

    def test_jedes_format_geht_als_png(self):
        (self.tmp / "x.webp").write_bytes(WEBP_1X1)
        self.ffmpeg("-i", str(BILD), "-frames:v", "1", str(self.tmp / "x.jpg"))
        self.ffmpeg("-i", str(BILD), "-frames:v", "1", str(self.tmp / "x.gif"))
        for name in ("x.webp", "x.jpg", "x.gif"):
            with self.subTest(name):
                self.erkennung(antwort(PRODUKT)).erkenne(self.tmp / name)
                breite, hoehe, _ = self.groesse(self.gesendetes_bild())
                self.assertGreater(breite * hoehe, 0)

    def test_grosses_bild_wird_auf_den_rand_verkleinert(self):
        self.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=4000x3000", "-frames:v", "1", str(self.tmp / "gross.png"))
        self.erkennung(antwort(PRODUKT)).erkenne(self.tmp / "gross.png")
        self.assertEqual(self.groesse(self.gesendetes_bild()), (MAX_RAND, 960, "rgb24"))

    def test_rauschbild_bleibt_unter_der_grenze(self):
        rausch = self.tmp / "rausch.png"
        self.ffmpeg("-f", "lavfi", "-i",
                    "nullsrc=s=1280x1280,geq=r='random(1)*255':g='random(2)*255':b='random(3)*255'",
                    "-frames:v", "1", str(rausch))
        self.erkennung(antwort(PRODUKT)).erkenne(rausch)
        daten = self.anfragen[0]["messages"][0]["content"][0]["source"]["data"]
        self.assertLess(len(daten), MAX_BASE64)

    def test_transparenter_rand_wird_weiss(self):
        bild = self.tmp / "frei.png"
        self.ffmpeg("-f", "lavfi", "-i", "color=c=red@0.0:s=300x200,format=rgba", "-frames:v", "1", str(bild))
        self.erkennung(antwort(PRODUKT)).erkenne(bild)
        ecke = subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.gesendetes_bild()), "-vf",
                               "crop=1:1:0:0,format=rgb24", "-f", "rawvideo", "-"],
                              capture_output=True, check=True).stdout
        self.assertTrue(all(wert > 240 for wert in ecke), list(ecke))

    def test_verweigerung_oder_abbruch_ergibt_unsicher(self):
        for stop in ("refusal", "max_tokens"):
            with self.subTest(stop):
                produkt = self.erkennung(antwort(PRODUKT, stop=stop)).erkenne(BILD)
                self.assertEqual(len(self.anfragen), 1)
                self.assertTrue(ist_unsicher(produkt))
                self.assertIn(stop, produkt["hinweis"])

    def test_kaputte_antwort_ergibt_none(self):
        leer = SimpleNamespace(stop_reason="end_turn", content=[])
        kein_json = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="kein json")])
        self.assertIsNone(json_aus(leer))
        self.assertIsNone(json_aus(kein_json))



class ClientOhneWiederholung(unittest.TestCase):
    def test_client_wird_ohne_wiederholungen_gebaut(self):
        gebaut = []
        attrappe = SimpleNamespace(Anthropic=lambda **kw: gebaut.append(kw) or "client")
        with mock.patch.dict(sys.modules, {"anthropic": attrappe}):
            self.assertEqual(neuer_client(), "client")
        self.assertEqual(gebaut, [{"max_retries": 0}])


class MerkmaleImProtokoll(unittest.TestCase):
    """Sichtbare Merkmale aus der Antwort von Claude landen unverändert im Protokoll."""

    def test_zwei_merkmale_stehen_genau_so_in_der_protokollzeile(self):
        merkmale = ["Sichtfenster am Korb", "Digitalanzeige mit 8 Programmen"]
        produkt = dict(PRODUKT, merkmale_sichtbar=merkmale)
        client = SimpleNamespace(messages=SimpleNamespace(create=lambda **anfrage: antwort(produkt)))
        with tempfile.TemporaryDirectory() as tmp:
            protokoll = Protokoll(tmp)
            verarbeite([BILD], ClaudeErkennung(client=client), ProduktdatenDatei(BEISPIELE / "produktdaten.json"),
                       SimulierterChat(tmp, zeige=lambda t: None), protokoll, zeige=lambda t: None)
            zeilen = (Path(tmp) / "protokoll.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(zeilen), 1)
        self.assertEqual(json.loads(zeilen[0])["erkennung"]["merkmale_sichtbar"], merkmale)


class Demo(unittest.TestCase):
    def test_beispielbild_wird_zugeordnet_fremdes_nicht(self):
        demo = DemoErkennung(BEISPIELE / "erkennung-demo.json", BEISPIELE / "bilder")
        self.assertEqual(demo.erkenne(BILD)["modell"], "AirCrisp XL")
        with tempfile.TemporaryDirectory() as tmp:
            webp = Path(tmp) / "x.webp"
            webp.write_bytes(WEBP_1X1)
            self.assertTrue(ist_unsicher(demo.erkenne(webp)))



class Obergrenze(unittest.TestCase):
    """Bezahlte Erkennungen je Lauf sind begrenzt; über der Grenze geht kein Bild an die API."""

    def lauf(self, *optionen, erkennung="claude"):
        aufrufe = []

        class Gezaehlt:
            def erkenne(self, bild):
                aufrufe.append(bild)
                return dict(PRODUKT)
        ausgabe = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "TESTWERT-NICHT-ECHT-4711"}), \
                mock.patch("assistent.__main__.ClaudeErkennung", Gezaehlt), \
                contextlib.redirect_stdout(ausgabe):
            try:
                main([str(BEISPIELE / "bilder"), "--auto", "--erkennung", erkennung,
                      "--ausgabe", str(Path(tmp) / "aus"), *optionen])
                abbruch = None
            except SystemExit as fehler:
                abbruch = str(fehler)
            geschrieben = sorted(p.name for p in (Path(tmp) / "aus").glob("*")) if (Path(tmp) / "aus").exists() else []
        return aufrufe, ausgabe.getvalue(), abbruch, geschrieben

    def test_vorgabe_ist_zwanzig(self):
        self.assertEqual(MAX_ERKENNUNGEN, 20)
        aufrufe, text, abbruch, _ = self.lauf()
        self.assertIsNone(abbruch)
        self.assertEqual(len(aufrufe), 5)
        self.assertIn("höchstens 20", text)

    def test_an_der_grenze_laeuft_es_und_nennt_zahl_und_kosten_vorher(self):
        aufrufe, text, abbruch, _ = self.lauf("--max-erkennungen", "5")
        self.assertIsNone(abbruch)
        self.assertEqual(len(aufrufe), 5)
        zeile = next(z for z in text.splitlines() if "bezahlte" in z)
        self.assertIn("5 ", zeile)
        self.assertIn("0,04 $", zeile)
        self.assertLess(text.index(zeile), text.index("Artikel 1"))

    def test_einer_darueber_kein_aufruf_und_eine_klare_meldung(self):
        aufrufe, _, abbruch, geschrieben = self.lauf("--max-erkennungen", "4")
        self.assertEqual(aufrufe, [])
        self.assertIsNotNone(abbruch)
        for teil in ("5", "4", "--max-erkennungen", "--schwelle", "0,04 $"):
            self.assertIn(teil, abbruch)
        self.assertEqual(geschrieben, [])  # weder Protokoll noch Chat angelegt

    def test_neu_raeumt_bei_abbruch_nichts_weg(self):
        with tempfile.TemporaryDirectory() as tmp:
            aus = Path(tmp) / "aus"
            aus.mkdir()
            (aus / "chat.txt").write_text("/announce alt\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "TESTWERT-NICHT-ECHT-4711"}), \
                    mock.patch("assistent.__main__.ClaudeErkennung", lambda: None), \
                    contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
                main([str(BEISPIELE / "bilder"), "--auto", "--erkennung", "claude", "--neu",
                      "--max-erkennungen", "1", "--ausgabe", str(aus)])
            self.assertEqual(sorted(p.name for p in aus.iterdir()), ["chat.txt"])

    def test_ein_bild_heisst_eine_erkennung(self):
        with tempfile.TemporaryDirectory() as tmp:
            ordner = Path(tmp) / "eins"
            ordner.mkdir()
            shutil.copy(BILD, ordner / "a.png")
            ausgabe = io.StringIO()
            with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "TESTWERT-NICHT-ECHT-4711"}), \
                    mock.patch("assistent.__main__.ClaudeErkennung", lambda: SimpleNamespace(erkenne=lambda b: dict(PRODUKT))), \
                    contextlib.redirect_stdout(ausgabe):
                main([str(ordner), "--auto", "--erkennung", "claude", "--ausgabe", str(Path(tmp) / "aus")])
        self.assertIn("1 bezahlte Erkennung (", ausgabe.getvalue())

    def test_hilfe_nennt_die_grenze(self):
        ausgabe = io.StringIO()
        with contextlib.redirect_stdout(ausgabe), self.assertRaises(SystemExit):
            main(["--help"])
        beschreibung = ausgabe.getvalue().split("Aufruf:", 1)[1]
        self.assertIn("[--max-erkennungen N]", beschreibung)

    def test_grenze_nur_ganze_zahl_ab_eins(self):
        for wert in ("0", "-1", "2.5", "x"):
            with self.subTest(wert), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main([str(BEISPIELE / "bilder"), "--max-erkennungen", wert])

    def test_im_demo_modus_keine_grenze_und_keine_kosten(self):
        aufrufe, text, abbruch, _ = self.lauf("--max-erkennungen", "1", erkennung="demo")
        self.assertIsNone(abbruch)
        self.assertEqual(aufrufe, [])
        self.assertNotIn("$", text)
        self.assertNotIn("bezahlte", text)


if __name__ == "__main__":
    unittest.main()
