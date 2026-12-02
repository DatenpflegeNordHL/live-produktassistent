# Laufende Kosten

Stand 02.12.2026. Preise in US-Dollar, wie die Anbieter sie nennen. Umsatzsteuer ist nicht eingerechnet; ob die Anbieter sie zusätzlich berechnen, ist nicht geprüft.

## Preise der Anbieter

Jede Zeile wurde an der genannten Seite abgerufen. Status „wörtlich am Original“ heißt: Der Wortlaut in der Spalte „am Original“ steht dort Zeichen für Zeichen.

| Posten | Preis | am Original | Quelle | abgerufen | Status |
|---|---|---|---|---|---|
| Claude Sonnet 5.5, Eingabe | 2 $ je 1 Mio. Token | „$2 / MTok“ | https://platform.claude.com/docs/en/about-claude/pricing | 02.12.2026 | wörtlich am Original |
| Claude Sonnet 5.5, Ausgabe | 10 $ je 1 Mio. Token | „$10 / MTok“ | https://platform.claude.com/docs/en/about-claude/pricing | 02.12.2026 | wörtlich am Original |
| Claude Haiku 5.5, Anfragen bis 100.000 Token | 0,10 $ Eingabe, 0,50 $ Ausgabe je 1 Mio. Token | „$0.10 / MTok for prompts up to 100,000 tokens“, „$0.50 / MTok“ | https://platform.claude.com/docs/en/about-claude/pricing | 02.12.2026 | wörtlich am Original |
| Claude Haiku 5.5, Anfragen über 100.000 Token | 0,50 $ Eingabe, 2,50 $ Ausgabe je 1 Mio. Token | „$0.50 / MTok for prompts over 100,000 tokens“, „$2.50 / MTok“ | https://platform.claude.com/docs/en/about-claude/pricing | 02.12.2026 | wörtlich am Original |
| Bild als Eingabe | ⌈Breite ÷ 28⌉ × ⌈Höhe ÷ 28⌉ Token | „⌈width / 28⌉ × ⌈height / 28⌉ visual tokens“ | https://platform.claude.com/docs/en/build-with-claude/vision | 02.12.2026 | wörtlich am Original |
| Bildgrenzen der API | JPEG, PNG, GIF, WebP; höchstens 8000 × 8000 Pixel und 10 MB (base64) je Bild | „JPEG, PNG, GIF, and WebP“, „8000x8000 px“, „10 MB (base64-encoded) on the Claude API“ | https://platform.claude.com/docs/en/build-with-claude/vision | 02.12.2026 | wörtlich am Original |

## Bildkosten bei 1280 Pixeln

Der Prototyp verkleinert jedes Bild vor dem Senden auf höchstens 1280 Pixel an der langen Seite. Nach der Formel oben kostet ein Bild damit höchstens:

| Format | Größe nach dem Verkleinern | Token |
|---|---|---|
| 16:9 (Videobild) | 1280 × 720 | 46 × 26 = 1.196 |
| 4:3 | 1280 × 960 | 46 × 35 = 1.610 |
| 1:1 (quadratisch) | 1280 × 1280 | 46 × 46 = 2.116 |

Die Rechnung unten nimmt Videobilder im Format 16:9 an.

## Laufende Kosten je Show-Stunde

Die Rechnung beruht auf Annahmen. Die Tokenzahlen sind geschätzt, nicht gemessen. Ein Probelauf mit echten Artikeln ersetzt sie.

Annahmen je neuem Artikel:

| Schritt | Annahme | Kosten |
|---|---|---|
| Erkennung (ein Bild 1280 × 720, Claude Sonnet 5.5) | 1.500 Token Eingabe, 500 Token Ausgabe | 0,008 $ |
| Recherche der Produktdaten und der UVP mit Quellen | Annahme, nicht gemessen | 0,07 $ |
| Summe je Artikel | | 0,078 $ |

Die Erkennung von Artikelwechseln läuft lokal und kostet nichts. Für Dubletten und unsichere Artikel fällt nur die Erkennung an (0,008 $). Jeder erkannte Artikelwechsel löst eine Erkennung aus, auch ein falscher: Bewegte Szenen (etwa eine Hand im Bild oder ein Kameraschwenk) können Wechsel melden, die es nicht gab, und jeder davon kostet einen Aufruf. Der Prototyp lässt deshalb mit der Erkennung über Claude je Lauf höchstens 20 bezahlte Erkennungen zu. Erkennt er mehr Artikelwechsel, bricht er vor der ersten Erkennung ab und sendet nichts. Die Grenze lässt sich per Option ändern.

| Artikel je Stunde (Annahme) | Kosten je Show-Stunde |
|---|---|
| 20 | 1,56 $ |
| 40 | 3,12 $ |

Die Recherche macht rund neun Zehntel der Kosten aus und ist damit der Posten, an dem sich am meisten sparen lässt. Legt man die Erkennung auf Claude Haiku 5.5, kostet sie nach denselben Tokenannahmen 0,0004 $ statt 0,008 $ je Bild; ob Haiku 5.5 die Produkte gut genug erkennt, ist nicht geprüft.

Server: Läuft der Assistent auf dem Rechner, der ohnehin den Stream sendet, entstehen keine Serverkosten. Preise für einen gemieteten Server sind hier nicht recherchiert.
