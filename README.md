# PreisWacht – Agrarpreise & Prognosen für Proxmox

Repo: <https://github.com/HatchetMan111/PreisWacht>

![Vorschaubild der Web-UI von PreisWacht](docs/preview.png)

Selbst gehostete Übersichtsseite für Agrarpreise: Getreide, Ölsaaten, Vieh und Fleisch, Milch und Eier, Dünger und Energie, Futtermittel, Obst und Gemüse, Lebensmittel – mit Verlauf, Veränderung, Vorjahresvergleich, statistischen Prognosen und kuratiertem Langfrist-Ausblick. Alle Preise stammen aus offenen oder amtlichen Quellen (Husfarm, EU-Agri-food Data Portal, VEZG, World Bank Pink Sheet, EZB-Referenzkurse), jede Zahl nennt Quelle, Markt, Einheit und Meldetag. Ein One-Liner erstellt einen schlanken Debian-13-LXC und startet die App als systemd-Service.

<details>
<summary>Mobile Ansicht (390 × 844)</summary>

![Mobile Ansicht von PreisWacht](docs/preview-mobile.png)

</details>

## Installation

Auf dem Proxmox-VE-Host als `root`:

```bash
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/PreisWacht/main/install/preiswacht.sh)"
```

Mit Optionen direkt hinter dem schließenden Anführungszeichen:

```bash
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/PreisWacht/main/install/preiswacht.sh)" -- --id 230 --ip 10.120.1.50/24 --gateway 10.120.1.1
```

Der Installer legt einen unprivilegierten Container mit Hostname `AgrarPreis` an, wählt automatisch ein Storage mit Platzreserve und ein Debian-13/12-Template für die Host-Architektur, installiert die App in eine Python-venv (kein Node nötig, das Frontend ist vorgebaut), lädt beim Erststart die Daten (EZB-Kurse, Husfarm, EU-Agridata, VEZG, Weltbank), aktiviert den systemd-Service und prüft die Web-UI vom Host aus.

### Optionen

| Option | Bedeutung | Default |
|---|---|---|
| `--id ID` | Container-ID | nächste freie ID ab 200 |
| `--hostname NAME` | CT-Hostname | `AgrarPreis` |
| `--port PORT` | Web-UI/API-Port | `8850` |
| `--storage NAME` | Storage für das rootfs | automatisch (Thin-Pool mit Reserve bevorzugt) |
| `--rootfs GB` | Disk-Größe | `4` |
| `--cores N` | vCPUs | `1` |
| `--memory MB` | RAM | `1024` |
| `--swap MB` | Swap | `512` |
| `--bridge BR` | Netzwerk-Bridge | `vmbr0` |
| `--ip CIDR` / `--gateway GW` | statische IP statt DHCP | DHCP |
| `--password PW` | Root-Passwort des CTs | automatisch generiert |
| `--sshkey PFAD\|URL` | SSH-Public-Key für `root` im CT | – |
| `--unprivileged` / `--privileged` | Container-Modus | unprivileged |
| `--tz ZONE` | Zeitzone | `Europe/Berlin` |
| `--force` | vorhandenen CT gleichen Hostnamens neu anlegen | – |
| `--update` | Code aktualisieren, Daten und Konfiguration behalten | – |
| `--status` | Container-, Service- und Web-Status anzeigen | – |
| `--uninstall` | Container stoppen und löschen | – |
| `--yes`, `--non-interactive` | ohne Rückfragen | – |
| `--debug` | `bash -x`-Trace | – |

Nicht-interaktiv per Umgebungsvariablen: `CTID`, `CPU`, `RAM`, `DISK`, `SWAP`, `UNPRIV`, `BRIDGE`, `STATIC_IP`, `GATEWAY`, `STORAGE`, `CT_PASSWORD`, `SSHKEY`, `PORT`, `TZ_NAME`, `SOURCE_TARBALL_URL`.

### Update, Status, Deinstall

```bash
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/PreisWacht/main/install/preiswacht.sh)" -- --update
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/PreisWacht/main/install/preiswacht.sh)" -- --status
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/PreisWacht/main/install/preiswacht.sh)" -- --uninstall
```

Das Update ersetzt Backend, Frontend und `data/outlook.json`, behält aber `/var/lib/preiswacht` (SQLite-Datenbank mit Historie und Prognosen) und eigene Variablen in `/opt/preiswacht/.env.runtime`. Ein gestoppter CT wird vor dem Update gestartet.

## Funktionen

- **Übersicht `/`:** acht Leitpreise als KPI-Karten mit Wert, Veränderung, Vorjahresvergleich, Sparkline und Kurzbeschreibung (Weizen, Raps, Mais, Schlachtschwein, Ferkel, Milch, Calcium-Ammonium-Nitrat, Harnstoff), **Meine Preise** (Favoriten), Kategorie-Boards mit allen Produkten (aufklappbar), Prognose- und Ausblick-Teaser.
- **Alle Preise `/preise`:** durchsuchbare, nach Kategorie filterbare und sortierbare Tabelle (Desktop) bzw. Karten (Mobil) mit Wert, Einheit, Änderung, **Vorjahr**, Markt, Meldetag, Quelle und Stale-Kennzeichnung; Favoriten (localStorage); **Terminmärkte-Filter**; CSV-Export (`/api/export.csv`, Semikolon-getrennt mit BOM).
- **Produktdetail `/produkt/:slug`:** interaktiver Preisverlauf (1M/3M/1J/5J/Max) mit Tooltip, Prognosen mit 80-%-Band, Vorjahresvergleich, alle Marktnotierungen des Produkts mit **Terminmarkt-Kennzeichnung/Filter**, Quellen- und Methodenhinweis. Reicht die Historie der Leitnotierung nicht (z. B. VEZG-Wochenpreis), wird automatisch eine aussagekräftige Verlaufsreihe als Chart gezeigt und das kenntlich gemacht.
- **Prognosen `/prognosen`:** alle verfügbaren Husfarm-Prognosen (wöchentlich 1–12 Wochen bzw. monatlich 1–3 Perioden) mit Bandbreite, erwarteter Veränderung, Backtest-Fehler (4/12 Wochen bzw. 1/3 Monate) und Methodenhinweis.
- **Ausblick `/ausblick`:** kuratierte Langfristprojektionen (EU Agricultural Outlook 2026–2035, OECD-FAO Agricultural Outlook 2026–2035, Thünen-Baseline 2034, World Bank Commodity Markets Outlook Okt. 2026) mit Quelle, Stand und Kernaussagen.
- **Quellen `/quellen`:** Quellenstatus (inkl. EZB-Referenzkurse mit Kurstag/Währungszahl), gespeicherter Datenbestand, Abrufprotokoll, Lizenzen/Attribution, Methodik und API-Übersicht.
- **Design:** Hell/Dunkel-Umschalter, responsive 320–1920 px, Sidebar am Desktop, Bottom-Navigation am Smartphone, Tastaturfokus sichtbar.
- **PWA:** Manifest, Icons 192/512/maskable, Apple-Touch-Icon, Service Worker mit App-Shell-Precache, API-GETs network-first mit Cache-Fallback (**teilweise offline**: letzter Stand mit Offline-Banner, keine erfundenen Daten).

### Bugfix- und UI-Pass (v1.0.1, 29.12.2026)

**Daten und Backend**
- **CSV-Export korrigiert:** eigene Spalten `Vorwert` und `Vorwert-Datum`; zuvor stand in der Spalte „Vortag" nur das Datum und der Vorwert fehlte. Header und Zeilen sind jetzt konsistent (14 Spalten inkl. Quelle, URL und Status).
- **Einheiten bereinigt und migriert:** `EUR/1 m³` → `EUR/m³`, `EUR/1 piece` → `EUR/Stück`, `EUR/1 stacked m³` → `EUR/Ster`, `EUR/bunch` → `EUR/Bund`, `USD/US gallon` → `USD/gal`; `normalize_unit` kennt zusätzlich m³/Ster/Stück/Bund/gal/bbl/mmbtu/Dutzend. Beim Start werden bestehende Serien einmalig idempotent normalisiert (Live-Datenbank: 180 Serien).
- **Amtliche EU-Reihen als Leitnotierung:** `eu-agridata-de` (105) bzw. `eu-agridata-eu` (60) stehen vor der Husfarm-Spiegelung; VEZG bleibt für Schwein/Ferkel führend. Dadurch zeigen Getreide, Milch und Fleisch die amtliche deutsche Reihe statt des Mirrors.
- **VEZG-Veränderung aus `meta.change`:** Einzelpunkt-Quellen (VEZG) zeigen die gemeldete Wochenveränderung (z. B. Ferkel +3,2 %) statt leerer Änderung.
- **Prognose-Teaser auf der Übersicht:** Leitsorten zuerst, höchstens eine Prognose je Produkt, vollständige Prognosepunkte statt der ersten drei.
- **Prognosen-API:** `category_name` in Deutsch; Kategorie „Fleisch, Vieh & Fisch" enthält auch Karpfen/Forelle; Produktdetail nutzt die tatsächlich gezeichnete Chartreihe für Quellenangabe/URL/Markt (z. B. EU-Agridata Klasse E beim Schweine-Fallback).
- **Quellen-API:** gespeicherter Datenbestand je Quelle (`total_series`, `total_observations`) zusätzlich zum letzten Abrufzähler.
- **EU-Agridata-Dünger:** Abfragejahre werden dynamisch gebildet (aktuelles Jahr minus 3 bis aktuelles Jahr) statt fester Liste 2023–2026.
- **CSV im Service Worker:** `/api/export.csv` wird nie gecacht und liefert offline einen klaren Hinweis.

**UI/UX und Barrierefreiheit**
- **`/preise`:** Suche und Kategorie sind mit der URL synchron (`?q=…&category=…`, teilbar, Zurück/Vorwärts funktioniert, Replace ohne Scrollsprung); „Suche löschen" setzt die URL zurück.
- **Tastatur:** Favoriten-Button in Tabellenzeilen reagiert mit Enter/Space nur auf den Favoriten (navigiert nicht mehr in die Zeile); Zeilen selbst öffnen mit Enter/Space; Preis-Chart ist per Tab fokussierbar und mit Pfeiltasten/Home/End/Escape ablesbar.
- **Mobil:** Preis-Karten nutzen einen gestreckten Link (ganze Karte klickbar), der Favoritenstern liegt darüber und bleibt separat bedienbar (kein `<button>` mehr in `<a>`).
- **Produktdetail:** Beim Zeitraumwechsel bleibt die bisherige Ansicht stehen (dezente Lade-Deckkraft statt Vollflächen-Spinner); Chartquelle wird korrekt genannt.
- **Prognosen:** Kategorienfilter zeigt deutsche Namen; leere Trefferliste bietet „Filter zurücksetzen"; Link zum Ausblick nutzt den internen Router.
- **Übersicht/Quellen/Ausblick:** Tausendertrennung bei großen Zahlen; Quellenkarte zeigt Datenbestand (Werte · Reihen) und letzten Abruf; Ausblick-Datum im deutschen Format.
- **App-Rahmen:** Skip-Link „Zum Inhalt springen", `ErrorBoundary` mit verständlichem Fallback, sicheres URL-Decoding, Theme-Initialisierung vor dem ersten Rendern (kein Hell/Dunkel-Aufblitzen), Meta-Aktualisierung alle 5 Minuten und beim Tab-Wechsel, Offline-Pill zeigt „Offline".
- **Barrierefreie Details:** sichtbarer Fokus für Chart/Skip-Link, `aria-busy` beim Laden, SR-only-Label der Sortierung.

### Neues in v1.1.0 (29.12.2026)

- **EZB-Währungsumrechnung:** Neue keylose Quelle `ecb_fx` lädt täglich die Euro-Referenzkurse (`eurofxref-daily.xml`) und rechnet USD-, CHF-, DKK- und weitere Fremdwährungsreihen in `EUR/kg`-Äquivalente um. Live sind damit 98 von 115 Produkten €/kg-vergleichbar; Reihen ohne Massebezug (m³, Stück ohne kg, Barrel, mmbtu, gal) bleiben bewusst ohne Äquivalent. Die Umrechnung läuft idempotent beim Start und nach jedem Quellenabruf.
- **Vorjahresvergleich (YoY):** Für Produktlisten, KPI-Karten und das Produktdetail wird die nächstgelegene Beobachtung um den 1-Jahres-Stichtag (± 45 Tage) gesucht und `yoy_pct`/`yoy_value`/`yoy_date` ausgeliefert. In der Oberfläche: KPI-Karten, Sortierung/Spalte „Vorjahr“ in `/preise` und eine Vorjahres-Spalte in der Markttabelle des Produktdetails. Live haben 89 Produkte einen Vorjahreswert.
- **Meine Preise (Favoriten):** Die auf `/preise` gemerkten Produkte (localStorage) erscheinen als eigene Karten mit Wert, Veränderung, Vorjahr, Markt und Datum direkt auf der Übersicht; Favoriten lassen sich dort per Stern wieder entfernen. Ohne Favoriten erklärt ein Hinweis den Weg dorthin.
- **Terminmärkte:** EEX-, MATIF-, ICE- und CME-Kontrakte sind als `is_futures`/`exchange` gekennzeichnet. `/preise` hat einen eigenen Filter `Terminmärkte (8)` (`?futures=1`, teilbar), das Produktdetail filtert die Markttabelle auf Terminkontrakte und zeigt den Börsenplatz (z. B. MATIF) als Tag. Die API unterstützt `/api/products?futures=true`.
- **LXC-Name:** Der Container heißt standardmäßig und dauerhaft **AgrarPreis** (Hostname inkl. `--hostname AgrarPreis`; Live-CT 133 entsprechend umbenannt). Dienst- und Benutzername `preiswacht` sowie die Datenpfade bleiben unverändert.

### API

| Endpunkt | Inhalt |
|---|---|
| `GET /health` | Status, Version, DB-Status, Datenmengen, Quellenstatus |
| `GET /api/meta` | Version, Datenmengen, Quellenstatus, Prognose-Metadaten |
| `GET /api/overview` | KPI-Karten (inkl. Sparklines), Kategorien, Teaser |
| `GET /api/products?category=&q=&country=&futures=` | Alle Produkte mit Leitnotierung, Vorjahr, Terminmarkt-Kennzeichnung |
| `GET /api/products/{slug}?range=1m\|3m\|1y\|5y\|max` | Produktdetail mit Chart, Notierungen inkl. Vorjahr/Terminmarkt, Prognosen |
| `GET /api/forecasts?q=&frequency=&category=` | Alle Prognosen |
| `GET /api/outlook` | Langfrist-Ausblick |
| `GET /api/sources` | Quellen, Status, Abrufprotokoll |
| `GET /api/export.csv` | CSV-Export aller aktuellen Notierungen |

## Datenquellen, Aktualisierung und Lizenzen

| Quelle | Inhalt | Lizenz / Attribution | Abruf |
|---|---|---|---|
| **EZB – Euro-Referenzkurse** (`eurofxref-daily.xml`) | Tägliche Fremdwährungskurse (USD, CHF, DKK, GBP, …) zur EUR/kg-Umrechnung | EZB – frei nutzbar mit Quellenangabe | alle 12 Stunden |
| **Husfarm API v1** (`husfarm.com/v1/`) | Großhandels-/Agrarpreise DE/AT/CH + EEX/MATIF/CME/ICE, Dänemark, EU-Benchmarks; Wochen-/Monatsprognosen mit 80-%-Band und Backtest | CC BY 4.0 – „Source: Husfarm (husfarm.com)" | stündlich; Historien täglich; ETag/If-Modified-Since, sequenziell, Backoff bei 429/503/`Retry-After` |
| **EU Agri-food Data Portal** (`api.tech.ec.europa.eu/agrifood/api/`) | Amtliche Preismeldungen Deutschland: Getreide, Schwein/Ferkel, Rohmilch, Eier, Molkereiprodukte; Dünger (EU-Ø) | Europäische Kommission – CC BY 4.0 | alle 6 Stunden |
| **VEZG** (`vezg.de/preisinfo-schweine.html`) | Wöchentliche Leitpreise: Schlachtschwein, Ferkel, Sauen, Kühe O3, Jungbullen R3 | VEZG – öffentliche Preisinformation | alle 6 Stunden |
| **World Bank Pink Sheet** (`CMO-Historical-Data-Monthly.xlsx`) | Monatliche Weltmarktpreise (USD): Getreide, Ölsaaten, Dünger, Rohöl, Erdgas, Zucker | CC BY 4.0 – „World Bank Commodity Price Data (The Pink Sheet)" | täglich |
| **Langfrist-Ausblick** (`data/outlook.json`) | Kuratierte Kernaussagen aus EU Agricultural Outlook 2026–2035, OECD-FAO 2026–2035, Thünen-Baseline 2034, World Bank CMO Okt. 2026 | Quellenangabe je Eintrag (Link) | manuell/jährlich kuratiert |

**Verhalten bei Quellenfehlern:** Die Daten bleiben mit dem letzten guten Stand sichtbar und werden als „veraltet" gekennzeichnet (Quellenstatus `stale`/`error` mit Zeitstempel und Fehlertext). Es werden keine Werte erfunden. Fehler einer Quelle blockieren die anderen Quellen nicht.

**Normalisierung:** Preise werden in der Einheit der Quelle angezeigt (z. B. €/t, €/kg SG, €/Stück, €/100 kg, USD/t) und zusätzlich intern auf `EUR/kg` umgerechnet, damit Produkte vergleichbar bleiben. Fremdwährungen (USD, CHF, DKK, …) werden über die täglichen EZB-Referenzkurse umgerechnet; Einheiten ohne Massebezug (z. B. Stück ohne kg-Angabe, m³, Barrel) haben weiterhin kein €/kg-Äquivalent. Die Auswahl der Leitnotierung je Produkt ist eine redaktionelle Heuristik (deutsche amtliche Meldung bzw. VEZG vor anderen Märkten, keine Bio-Notierung als Leitpreis) und keine Empfehlung.

## Grenzen und Hinweise

- **Keine Anlage- oder Handelsberatung.** Prognosen sind statistische Schätzungen (saisonale Muster, Backtest-Filter) und sagen keine Ernten, Wetterlagen, Politik oder Tierseuchen voraus. Der Langfrist-Ausblick ist eine kuratierte Zusammenfassung offizieller Projektionen.
- **Bewusst API-first:** agrarheute, agri.markets, proplanta & Co. werden nicht gescrapt. Nicht enthalten sind daher kostenpflichtige Börsen-/Analyseplattformen und Prognosen, die nur auf deren Websites stehen; Husfarm-Prognosen decken laut API 1–12 Wochen bzw. 1–3 Monate ab.
- **Erstabruf dauert 3–8 Minuten** (ca. 110 höfliche Einzelabrufe mit Pausen; Husfarm-Historien sind der größte Posten). Der Installer lädt die Daten vor dem Servicestart; danach aktualisiert der eingebaute Scheduler im Hintergrund. Bis der erste Abruf fertig ist, meldet `/health` `ready: false`.
- **Kein Login** (bewusst, v1): Die Oberfläche ist schreibgeschützt und nur zum Lesen gedacht. Nur im vertrauenswürdigen LAN betreiben oder per Reverse Proxy mit Authentifizierung absichern.
- **Husfarm-Drosselung:** Bei zu schnellen Abrufen antwortet Husfarm mit 429/503 und `Retry-After`; der Client wartet sequenziell (0,7 s), nutzt ETag/If-Modified-Since und wiederholt mit Backoff.
- **Weltmarktpreise** sind USD-Notierungen der Weltbank; das €/kg-Äquivalent wird mit dem aktuellen EZB-Tageskurs berechnet und ist kein historischer Wechselkurs. Die Umrechnung dient der Vergleichbarkeit, nicht der Abrechnung.

## PWA, Offline und HTTPS

- **Im LAN per HTTP** (`http://<CT-IP>:8850`): Manifest, Icons und „Zum Home-Bildschirm hinzufügen" funktionieren auf iOS (Web-Clip). Chrome/Edge installieren die PWA und den Service Worker nur in einem **Secure Context** – also über **HTTPS** oder `localhost`.
- **Offline (teilweise):** Nach einmaligem Online-Laden (am besten über HTTPS oder `localhost`) cached der Service Worker App-Shell und zuletzt geladene API-Antworten. Ohne Netz zeigt die App den letzten Stand mit Offline-Banner; Schreibaktionen gibt es nicht. Alle Daten liegen auf dem Server und werden beim nächsten Online-Laden aktualisiert.
- **Test über SSH-Tunnel:**
  ```bash
  ssh -L 8850:127.0.0.1:8850 root@<PVE-HOST>
  # dann im Browser: http://localhost:8850  (Service Worker + Offline-Test möglich)
  ```
- **HTTPS für Handy-Installation/Offline:** Reverse Proxy (Caddy/nginx) mit interner CA oder z. B. Tailscale in den CT zeigen lassen und an `http://<CT-IP>:8850` weiterleiten. Der Server liefert sichere Standard-Header (CSP, X-Content-Type-Options, Referrer-Policy, Permissions-Policy) und funktioniert hinter einem TLS-Proxy ohne weitere Anpassung.

## Sicherheit, Backup, Stolpersteine

- Der Dienst läuft als Systemuser `preiswacht` mit gehärteter Unit (`ProtectSystem=strict`, `ReadWritePaths=/var/lib/preiswacht`, `PrivateDevices`, `RestrictAddressFamilies`, `NoNewPrivileges`).
- `.env.runtime` gehört `root:preiswacht` (0640); die SQLite-DB liegt in `/var/lib/preiswacht` (0750).
- **Backup:** vor Experimenten `vzdump <CTID> --storage <backup-storage>` bzw. Snapshot; regelmäßig per PBS/vzdump sichern. Die DB ist WAL-basiert (`preiswacht.sqlite3` + `-wal`/`-shm`), im laufenden Betrieb am besten mit `sqlite3 ... ".backup ..."` oder CT-Backup sichern.
- **Stolpersteine:**
  - Kein Internet/DNS im CT → Installer setzt Fallback-Nameserver und prüft die Auflösung vor der Installation.
  - Storage voll/Reserve unterschritten → Installer bricht vor `pct create` ab; mit `--storage` und `--rootfs` steuern.
  - Port belegt/firewall → CT-Firewall und PVE-Firewall prüfen (`pct exec <ID> -- ss -tlnp`).
  - PWA-Installationsknopf fehlt im LAN → kein Fehler, sondern Secure-Context-Regel (HTTPS/localhost, siehe oben).
  - Erstdaten fehlen nach sehr langsamer Verbindung → `pct exec <ID> -- journalctl -u preiswacht -f` und `/health` prüfen; der Scheduler lädt fehlende Quellen automatisch nach.

## Projektstruktur

```
PreisWacht-Proxmox/
├── install/preiswacht.sh          # Proxmox-One-Liner-Installer (LXC)
├── deploy/preiswacht.service      # systemd-Unit (Quelle der Wahrheit)
├── app/backend/preiswacht/        # FastAPI + Scheduler + Store + Adapter
│   ├── sources/{husfarm,eu_agridata,vezg,worldbank,ecb_fx}.py
│   └── tests/                     # pytest (108 Tests, Fixtures offline)
├── app/frontend/                  # React 18 + Vite, dist/ vorgebaut
├── data/outlook.json              # kuratierter Langfrist-Ausblick
├── harness/{run.sh,ui_check.py}   # Mock-PVE-Harness + Playwright-UI-Check
├── docs/{preview.png,preview-mobile.png}
└── README.md
```

## Tests und Verifikation

| Prüfung | Ergebnis |
|---|---|
| `pytest` (Backend, offline mit Fixtures) | **108 passed** |
| `bash -n` + `shellcheck -S warning` (Installer, Harness) | **0 Fehler** |
| Mock-PVE-Harness (`bash harness/run.sh`) | **200 passed / 0 failed** |
| Playwright-UI-Check (`harness/ui_check.py`, 7 Routen × 320–1920 px, PWA, Offline) | **217 passed / 0 failed / 0 Hinweise** (lokal und live) |
| Gezielter Playwright-Audit (Bestand: URL-Sync, Tastatur/Favoriten, Einheiten, Quellen, Kategorien, Mobile-Karten) | **25/25 passed** |
| Gezielter Playwright-Audit v1.1.0 (Vorjahr, Meine Preise, Terminmärkte, EZB-Karte, Mobil) | **20/20 passed** |
| Live-Test auf ProxSmartHome (10.120.1.11) | **grün** – siehe unten |

### Community-Scripts-Check (Phase 1)

Am 27.12.2026 geprüft: `community-scripts/ProxmoxVE` enthält kein Agrarpreis-/Preisvergleichs-Dashboard. Der einzige Treffer zum Thema Preise ist `ct/pricebuddy.sh` (Preisvergleichs-Tool für Produkte, andere App). Daher eigener Installer nach Community-Scripts-Vorbild.

### Live-Test auf ProxSmartHome

**Real auf Proxmox VE 9.1.1 getestet (27.–28.12.2026, ProxSmartHome 10.120.1.11):**

- **Frischer Install** über den veröffentlichten One-Liner (`raw.githubusercontent.com/HatchetMan111/PreisWacht/main/install/preiswacht.sh`, Raw-URL 200, SHA-256 geprüft) mit `-- --non-interactive --id 133 --storage local-lvm --rootfs 4` → **Exit 0**.
  - `--storage local-lvm` war nötig, weil `local` nur ~3,6 GB frei hatte und der Thin-Pool `local-lvm` (94 % belegt) die automatische 25-%-Reserve-Regel nicht erfüllt; die explizite Wahl umgeht die Reserveprüfung bewusst.
- **CT 133 `AgrarPreis` @ `10.120.1.201:8850`** (DHCP), Debian-13-Template, `unprivileged: 1`, `onboot: 1`, `rootfs: local-lvm,size=4G`, `features: nesting=1,keyctl=1`; `pct config` und `--status` geprüft.
- **Erststart:** Husfarm-Historien luden im Installer-Skript ~4,5 Minuten (173.943 Beobachtungen); danach startete der Dienst, der Scheduler lud EU-Agridata, VEZG und World Bank nach. Endstand: **1.245 Serien, 115 Produkte, 193.052 Beobachtungen, 75 Prognosen**, Quellen alle `ok` (Husfarm 173.943 · EU-Agridata 8.103 · VEZG 5 · World Bank 12.249). `/health` = HTTP 200, `ready: true`.
- **Reboot-Test:** `pct reboot 133` → Uptime 29 s, `systemctl is-active preiswacht` = `active`, HTTP 200, IP unverändert `10.120.1.201`, Datenbestand unverändert.
- **Update-Test:** derselbe veröffentlichte One-Liner mit `-- --update` → **Exit 0**, dreimal ausgeführt (nach Scheduler-Retry/Logging `195775e`, EU-Agridata-Fallback `74f1a7e` und Service-Worker-Cache-Fix `f243e3a`). Daten und Konfiguration blieben erhalten (gleiche Serien-/Beobachtungszahlen vor/nach Update, eigene Variablen in `.env.runtime` erhalten), Service und HTTP danach grün.
- **Update-Test v1.0.1 (29.12.2026, Bugfix-/UI-Pass `425bc05`):** derselbe veröffentlichte One-Liner mit `-- --update --non-interactive` → **Exit 0**, Version **v1.0.1**. Daten und Konfiguration blieben erhalten (**1.245 Serien, 115 Produkte, 193.052 Beobachtungen, 69 Prognosen**; alle vier Quellen `ok`). Beim Start normalisierte die Migration **180 Serien-Einheiten** (`EUR/1 m³` → `EUR/m³`, `EUR/1 piece` → `EUR/Stück`, `EUR/1 stacked m³` → `EUR/Ster`, `EUR/bunch` → `EUR/Bund`, `USD/US gallon` → `USD/gal`). Live-UI-Check danach **217 passed / 0 failed / 0 Hinweise** (inkl. Offline über SSH-Tunnel), gezielter Playwright-Audit **25/25**, Vorschaubilder aus der Live-UI neu erzeugt.
- **Update-Test v1.1.0 (29.12.2026, Feature-Release `2700874`):** derselbe veröffentlichte One-Liner mit `-- --update --non-interactive` → **Exit 0**, Version **v1.1.0**, CT-Auflösung über den neuen Default-Hostnamen **AgrarPreis** funktioniert (davor CT 133 per `pct set --hostname AgrarPreis` und `/etc/hostname`/`/etc/hosts` umbenannt). Daten erhalten: **1.245 Serien, 115 Produkte, 193.052 Beobachtungen, 69 Prognosen**, alle fünf Quellen `ok`. Der Scheduler lud direkt nach dem Update die EZB-Kurse vom 2026-12-28 (**29 Währungen, 15.116 Werte umgerechnet**). Ergebnis live: **98 von 115 Produkten** mit €/kg-Äquivalent, **89 Produkte** mit Vorjahresvergleich, **8 Produkte** mit Terminmarkt-Filter. Reboot-Test: `pct reboot 133` → Hostname `AgrarPreis` bleibt, `systemctl is-active preiswacht` = `active`, `/health` 200 `ready: true`; `--status` findet `Container: 133 (AgrarPreis)`. Live-UI-Check danach **217 passed / 0 failed / 0 Hinweise** inkl. Offline über SSH-Tunnel; gezielte Playwright-Audits **25/25** (Bestand) und **20/20** (v1.1.0: Vorjahr, Meine Preise, Terminmärkte, EZB-Karte, Mobil). Vorschaubilder aus der Live-UI neu erzeugt.
- **UI-Check live:** `python3 harness/ui_check.py --base http://10.120.1.201:8850 --localhost-base <SSH-Tunnel> --save-previews docs` → **217 passed / 0 failed / 0 Hinweise** über 7 Routen, Mobile 320/360/375/390/414/430 px, Tablet 768 px, Desktop 1024/1280/1440/1920 px; keine Konsolenfehler, keine 404-Antworten, Interaktionen (Suche, Kategorie-Chip, Zeitraumwechsel, Theme-Umschalter) geprüft; Screenshots bei 320/390/768/1440 angesehen.
- **PWA live:** `/manifest.webmanifest`, `/sw.js`, Icons 192/512/maskable und Apple-Touch-Icon liefern HTTP 200 mit korrekten Content-Types; Service Worker über `http://localhost:18850` (SSH-Tunnel) registriert und aktiv.
- **Offline live (SSH-Tunnel, `set_offline(True)`):** Reload zeigt App-Shell, Offline-Banner und den zwischengespeicherten Weizen-Preis inkl. Markt und Datum („EU-Preismeldungen Deutschland · 17.12.2026“); keine weiße Seite, keine Fake-Daten. Im LAN-HTTP-Modus (`http://<CT-IP>:8850`) funktionieren Manifest/Icons/iOS-Web-Clip, Chrome-Installierbarkeit und Service Worker benötigen HTTPS oder `localhost` (siehe Abschnitt PWA/Offline).
- **Vorschaubilder** aus der Live-UI: `docs/preview.png` (1440×900) und `docs/preview-mobile.png` (390×844), im README oben eingebunden und mitgepusht.

## Lizenz

MIT – siehe [LICENSE](LICENSE). Daten unterliegen den Lizenzen der jeweiligen Quellen (siehe Tabelle oben).
