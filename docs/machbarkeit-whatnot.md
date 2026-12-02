# Machbarkeit der Whatnot-Anbindung

Stand 02.12.2026. Gelesen wurden nur öffentliche Dokumentations- und Vertragsseiten von Whatnot. Es wurde kein Konto angelegt, nichts an Whatnot gesendet und die App nicht genutzt. Die Zitate wurden per Skript gegen den Rohtext der Seiten geprüft. Die Notiz gibt wieder, was auf den Seiten und in den Nutzungsbedingungen steht; eine rechtliche Bewertung enthält sie nicht.

**Wie die Angaben geprüft sind.** Hinter jedem Zitat stehen Quelle, Abrufdatum und einer von zwei Status:

- **wörtlich am Original:** Die Seite wurde an der genannten Adresse unverändert geladen, und der zitierte Wortlaut steht dort Zeichen für Zeichen.
- **offen:** Der Wortlaut ist nicht am Original gegengelesen. Der Grund steht dabei.

## Kurzfassung

| Frage | Antwort | Beleg |
|---|---|---|
| Gibt es eine offizielle Schnittstelle? | Ja, eine Seller-API. In ihrer Dokumentation gibt es keinen Bereich für Chat oder Video. | wörtlich am Original (Abschnitt 1) |
| Lässt sich der Stream auslesen? | In der Dokumentation der Seller-API ist kein Weg dazu beschrieben. Ob und wie Whatnot das Senden über eine Software auf dem eigenen Rechner (etwa OBS) unterstützt, ist offen. | Seller-API: wörtlich am Original (Abwesenheit gezählt); OBS: offen |
| Ist automatisierte Chatkommunikation möglich? | In der Dokumentation der Seller-API ist keine Chat-Schnittstelle beschrieben. Die Nutzungsbedingungen führen unter den allgemeinen Verboten „Make any automated use of the App“. | wörtlich am Original (Abschnitte 1 und 3) |
| Lässt sich `/announce` automatisieren? | In der Dokumentation der Seller-API ist kein automatischer Weg beschrieben. Wie der Befehl funktioniert, ist nicht belegt. | offen |

Folgerung für das Projekt (Einschätzung, nicht Aussage von Whatnot): Die Kette bis zum fertigen Text lässt sich vollständig beim Verkäufer bauen. Für den letzten Schritt, das Absenden im Chat, ist kein automatischer Weg dokumentiert. Realistisch ist deshalb zuerst eine halbautomatische Lösung: Der Assistent zeigt den fertigen Text an, der Moderator sendet ihn. Ob Whatnot einen automatischen Weg erlaubt, geht aus den gelesenen Seiten nicht hervor; eine Anfrage bei Whatnot würde es klären.

## 1. Offizielle Schnittstelle

- „The Whatnot Seller API is a REST API for managing your Whatnot store from your own systems“; der Satz geht dort mit einer Aufzählung weiter. Die Basisadresse endet auf `/rest/v2`.
  Quelle: https://developers.whatnot.com/getting-started/introduction · abgerufen 02.12.2026 · wörtlich am Original
- Die Übersichtsseite der API-Referenz nennt die Bereiche Products, Inventory, Merchandising, Orders, Shipments, Shipping, Shows, Analytics, Users und Models. Die Seitenleiste der übrigen Entwicklerseiten führt zusätzlich „Reports and Statements“; dieser Bereich ist nicht gelesen. Die Wörter „chat“, „livestream“, „stream“, „video“ und „announce“ kommen auf der Übersichtsseite nicht vor.
  Quelle: https://developers.whatnot.com/docs · abgerufen 02.12.2026 · wörtlich am Original (Bereichsnamen; die Abwesenheit ist gezählt)
- Shows lassen sich nur lesen: „Get a show“ und „List shows“.
  Quelle: https://developers.whatnot.com/api-reference/tag/shows · abgerufen 02.12.2026 · wörtlich am Original
- Webhooks gibt es unter anderem für Shows („shows.started“, „shows.ended“) und für Produkte in einer Show („A product was added to a show.“, „A product was removed from a show“). Ein Ereignis für den Chat ist nicht dabei; „chat“ kommt auf der Seite nicht vor.
  Quelle: https://developers.whatnot.com/getting-started/webhooks · abgerufen 02.12.2026 · wörtlich am Original
- Zugang: „Create a personal access token from the Personal access tokens tab of your developer dashboard“ und „Only the account owner can create and manage tokens.“ Für Apps gibt es zusätzlich Tokens über OAuth („Tokens issued to an app through OAuth“).
  Quelle: https://developers.whatnot.com/getting-started/authentication · abgerufen 02.12.2026 · wörtlich am Original
- Limit: „The Seller API enforces a rate limit per seller, per connected app: 10 requests per second“ und „This limit is subject to change without notice.“
  Quelle: https://developers.whatnot.com/getting-started/rate-limits · abgerufen 02.12.2026 · wörtlich am Original
- Im Vertragsportal steht außerdem ein „API License Agreement“ („Version 1.1“, „Effective July 30th 2026“). Hier ist nur der Titel aufgeführt; der Inhalt ist nicht ausgewertet.
  Quelle: https://whatnot.pactsafe.io/legal.html?g=47414 · abgerufen 02.12.2026 · wörtlich am Original (Titel)

Offen: ob das Developer-Dashboard eine Freischaltung braucht; die Seite nennt keine.

## 2. Videostream auslesen

- Eine Schnittstelle, über die Dritte den Stream einer Show abrufen können, ist in der Dokumentation der Seller-API nicht beschrieben (siehe Abschnitt 1).
- Ob und wie Whatnot das Senden über eine Software auf dem eigenen Rechner (etwa OBS) unterstützt, ist offen.
- Einschätzung: Sendet der Verkäufer über eine Software auf dem eigenen Rechner, liegt das Bild dort vor, bevor es Whatnot erreicht. Sendet er nur über die Whatnot-App auf dem Handy, gibt es diesen Zugang nicht.

Offen: wie heute gesendet wird (App oder Software auf dem Rechner).

## 3. Automatisierte Chatkommunikation

- Eine Chat-Schnittstelle oder ein offizieller Chat-Bot ist in der Dokumentation der Seller-API nicht beschrieben (siehe Abschnitt 1).
- Nutzungsbedingungen im Vertragsportal von Whatnot. Quelle für die drei hier zitierten Fassungen: https://whatnot.pactsafe.io/legal.html?g=47414 · abgerufen 02.12.2026 · wörtlich am Original (Titel, Fassung und Datum je als eigenes Seitenelement, Überschriften, Einleitungssätze und Listenpunkte). Abschnittsnummern sind nicht angegeben, weil sie auf der Seite nicht als Text stehen. Das Portal enthält weitere Fassungen (etwa für internationale Nutzer); sie sind hier nicht zitiert.
  - „Terms of Service for EU/UK Users (Deutsch)“, „Version 2.2“, „Effective June 1st 2026“, Titel „WHATNOT SERVICEBEDINGUNGEN FÜR NUTZER IN DER EU ODER IM VEREINIGTEN KÖNIGREICH“. Unter „Allgemeine Verbote und das Durchsetzungsrecht von Whatnot“ beginnt die Liste mit „Du erklärst dich damit einverstanden, dass du einen anderen Nutzer oder eine dritte Partei nicht dazu ermutigen oder befähigen wirst:“. Darin stehen „eine automatisierte Nutzung der App vorzunehmen“ und „Software, Technologie oder Geräte zu verwenden, um die App zu scrapen, zu spinnen oder zu crawlen“. Beide Punkte gehen im Original weiter.
  - „Terms of Service for EU/UK Users (English)“, „Version 2.3“, „Effective November 11th 2026“. Unter „General Prohibitions and Whatnot's Enforcement Right“ beginnt die Liste mit „You agree that you will not and will not encourage or enable another User or third party to:“. Darin stehen „Make any automated use of the App“ und „Use any software, technology, or device to scrape, spider, or crawl the App“. Beide Punkte gehen im Original weiter.
  - „Terms of Service for US Users (English)“, „Version 3.0“, „Effective December 2nd 2026“. Unter „General Prohibitions and Whatnot's Enforcement Right“ beginnt die Liste mit „You agree that you will not and will not allow, encourage, or enable another User or third party to:“. Darin stehen „Use bots, automated services, or software to artificially inflate viewer counts, follower counts, or chat participants;“, „Make any automated use of the App“ und „Use any software, technology, or device to scrape, spider, or crawl the App“. Die beiden letzten Punkte gehen im Original weiter.
  - Welche Fassung für den Verkäufer gilt, ist offen.
- https://www.whatnot.com/terms · abgerufen 02.12.2026 · **offen (Original nicht lesbar, 403)**. Ob die Seite dieselbe Fassung zeigt, ist nicht geprüft.
- Hilfeseiten unter help.whatnot.com lieferten beim Abruf am 02.12.2026 den Status 403 und sind hier nicht ausgewertet.

Offen: ob Whatnot einem Verkäufer auf Anfrage erlaubt, eigene Ankündigungen automatisch zu senden.

## 4. `/announce`

Wie der Befehl `/announce` funktioniert und wer ihn verwenden darf, ist nicht belegt; eine Beschreibung am Original ließ sich nicht lesen (Hilfeseiten 403, siehe Abschnitt 3). Offen.

Ebenfalls offen:
- Ob eine angekündigte Nachricht „angepinnt“ bleibt.
- Ob die Grenze von 150 Zeichen von Whatnot stammt und wie Whatnot Zeichen zählt (zum Beispiel Emojis). Der Prototyp zählt Unicode-Zeichen des Textes ohne den Befehl.

## Preisangaben im Stream

Ob Whatnot Vorgaben zu Preis- oder Wertangaben macht, ist offen.

Der Prototyp nennt einen Preis nur, wenn eine Quelle angegeben ist, und protokolliert diese Quelle. Was nach deutschem Recht für Angaben wie „Original-UVP“ gilt, ist hier nicht geprüft und gehört vor dem Echtbetrieb in fachkundige Hände.

## Freie Bausteine

- Als Alternative zu Claude kommt ein offenes Modell auf dem eigenen Rechner infrage. Das ist nicht geprüft.
- Eine offene Datenquelle für die UVP ist uns nicht bekannt. Gezielt danach gesucht wurde nicht; die Aussage ist **offen**.

## Nicht geöffnet

- https://www.whatnot.com/terms und Hilfeseiten unter help.whatnot.com: Abruf abgelehnt (403).
- Die frühere GraphQL-Dokumentation, auf die die Einführungsseite verweist („Looking for the old GraphQL docs? Go to developers.old.whatnot.com“). Ob dort etwas zum Chat steht, ist nicht gelesen.
  Quelle: https://developers.whatnot.com/getting-started/introduction · abgerufen 02.12.2026 · wörtlich am Original
- Der Inhalt des API License Agreement und die übrigen Teile des Vertragsportals jenseits der hier zitierten Stellen.
