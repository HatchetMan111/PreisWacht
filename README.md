# PreisWacht – Agrarpreise & Prognosen für Proxmox

Repo: <https://github.com/HatchetMan111/PreisWacht>

![Vorschaubild der Web-UI von PreisWacht](docs/preview.png)

Selbst gehostete Übersichtsseite für Agrarpreise: Getreide, Ölsaaten, Vieh und Fleisch, Milch und Eier, Dünger und Energie, Futtermittel, Obst und Gemüse, Lebensmittel – mit Verlauf, Veränderung, statistischen Prognosen und kuratiertem Langfrist-Ausblick. Alle Preise stammen aus offenen oder amtlichen Quellen (Husfarm, EU-Agri-food Data Portal, VEZG, World Bank Pink Sheet), jede Zahl nennt Quelle, Markt, Einheit und Meldetag. Ein One-Liner erstellt einen schlanken Debian-13-LXC und startet die App als systemd-Service.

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

Der Installer legt einen unprivilegierten Container mit Hostname `preiswacht` an, wählt automatisch ein Storage mit Platzreserve und ein Debian-13/12-Template für die Host-Architektur, installiert die App in eine Python-venv (kein Node nötig, das Frontend ist vorgebaut), lädt beim Erststart die Daten (Husfarm, EU-Agridata, VEZG, Weltbank), aktiviert den systemd-Service und prüft die Web-UI vom Host aus.

### Optionen

| Option | Bedeutung | Default |
|---|---|---|
| `--id ID` | Container-ID | nächste freie ID ab 200 |
| `--hostname NAME` | CT-Hostname | `preiswacht` |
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

- **Übersicht `/`:** acht Leitpreise als KPI-Karten mit Wert, Veränderung, Sparkline und Kurzbeschreibung (Weizen, Raps, Mais, Schlachtschwein, Ferkel, Milch, Calcium-Ammonium-Nitrat, Harnstoff), Kategorie-Boards mit allen Produkten (aufklappbar), Prognose- und Ausblick-Teaser.
- **Alle Preise `/preise`:** durchsuchbare, nach Kategorie filterbare und sortierbare Tabelle (Desktop) bzw. Karten (Mobil) mit Wert, Einheit, Änderung, Markt, Meldetag, Quelle und Stale-Kennzeichnung; Favoriten (localStorage); CSV-Export (`/api/export.csv`, Semikolon-getrennt mit BOM).
- **Produktdetail `/produkt/:slug`:** interaktiver Preisverlauf (1M/3M/1J/5J/Max) mit Tooltip, Prognosen mit 80-%-Band, alle Marktnotierungen des Produkts, Quellen- und Methodenhinweis. Reicht die Historie der Leitnotierung nicht (z. B. VEZG-Wochenpreis), wird automatisch eine aussagekräftige Verlaufsreihe als Chart gezeigt und das kenntlich gemacht.
- **Prognosen `/prognosen`:** alle verfügbaren Husfarm-Prognosen (wöchentlich 1–12 Wochen bzw. monatlich 1–3 Perioden) mit Bandbreite, erwarteter Veränderung, Backtest-Fehler (4/12 Wochen bzw. 1/3 Monate) und Methodenhinweis.
- **Ausblick `/ausblick`:** kuratierte Langfristprojektionen (EU Agricultural Outlook 2026–2035, OECD-FAO Agricultural Outlook 2026–2035, Thünen-Baseline 2034, World Bank Commodity Markets Outlook Okt. 2026) mit Quelle, Stand und Kernaussagen.
- **Quellen `/quellen`:** Quellenstatus, letzter erfolgreicher Abruf, Fehlerhinweise, Abrufprotokoll, Lizenzen/Attribution, Methodik und API-Übersicht.
- **Design:** Hell/Dunkel-Umschalter, responsive 320–1920 px, Sidebar am Desktop, Bottom-Navigation am Smartphone, Tastaturfokus sichtbar.
- **PWA:** Manifest, Icons 192/512/maskable, Apple-Touch-Icon, Service Worker mit App-Shell-Precache, API-GETs network-first mit Cache-Fallback (**teilweise offline**: letzter Stand mit Offline-Banner, keine erfundenen Daten).

### API

| Endpunkt | Inhalt |
|---|---|
| `GET /health` | Status, Version, DB-Status, Datenmengen, Quellenstatus |
| `GET /api/meta` | Version, Datenmengen, Quellenstatus, Prognose-Metadaten |
| `GET /api/overview` | KPI-Karten (inkl. Sparklines), Kategorien, Teaser |
| `GET /api/products?category=&q=&country=` | Alle Produkte mit Leitnotierung |
| `GET /api/products/{slug}?range=1m\|3m\|1y\|5y\|max` | Produktdetail mit Chart, Notierungen, Prognosen |
| `GET /api/forecasts?q=&frequency=&category=` | Alle Prognosen |
| `GET /api/outlook` | Langfrist-Ausblick |
| `GET /api/sources` | Quellen, Status, Abrufprotokoll |
| `GET /api/export.csv` | CSV-Export aller aktuellen Notierungen |

## Datenquellen, Aktualisierung und Lizenzen

| Quelle | Inhalt | Lizenz / Attribution | Abruf |
|---|---|---|---|
| **Husfarm API v1** (`husfarm.com/v1/`) | Großhandels-/Agrarpreise DE/AT/CH + EEX/MATIF/CME/ICE, Dänemark, EU-Benchmarks; Wochen-/Monatsprognosen mit 80-%-Band und Backtest | CC BY 4.0 – „Source: Husfarm (husfarm.com)" | stündlich; Historien täglich; ETag/If-Modified-Since, sequenziell, Backoff bei 429/503/`Retry-After` |
| **EU Agri-food Data Portal** (`api.tech.ec.europa.eu/agrifood/api/`) | Amtliche Preismeldungen Deutschland: Getreide, Schwein/Ferkel, Rohmilch, Eier, Molkereiprodukte; Dünger (EU-Ø) | Europäische Kommission – CC BY 4.0 | alle 6 Stunden |
| **VEZG** (`vezg.de/preisinfo-schweine.html`) | Wöchentliche Leitpreise: Schlachtschwein, Ferkel, Sauen, Kühe O3, Jungbullen R3 | VEZG – öffentliche Preisinformation | alle 6 Stunden |
| **World Bank Pink Sheet** (`CMO-Historical-Data-Monthly.xlsx`) | Monatliche Weltmarktpreise (USD): Getreide, Ölsaaten, Dünger, Rohöl, Erdgas, Zucker | CC BY 4.0 – „World Bank Commodity Price Data (The Pink Sheet)" | täglich |
| **Langfrist-Ausblick** (`data/outlook.json`) | Kuratierte Kernaussagen aus EU Agricultural Outlook 2026–2035, OECD-FAO 2026–2035, Thünen-Baseline 2034, World Bank CMO Okt. 2026 | Quellenangabe je Eintrag (Link) | manuell/jährlich kuratiert |

**Verhalten bei Quellenfehlern:** Die Daten bleiben mit dem letzten guten Stand sichtbar und werden als „veraltet" gekennzeichnet (Quellenstatus `stale`/`error` mit Zeitstempel und Fehlertext). Es werden keine Werte erfunden. Fehler einer Quelle blockieren die anderen Quellen nicht.

**Normalisierung:** Preise werden in der Einheit der Quelle angezeigt (z. B. €/t, €/kg SG, €/Stück, €/100 kg, USD/t) und zusätzlich intern auf `EUR/kg` umgerechnet, damit Produkte vergleichbar bleiben. Die Auswahl der Leitnotierung je Produkt ist eine redaktionelle Heuristik (deutsche amtliche Meldung bzw. VEZG vor anderen Märkten, keine Bio-Notierung als Leitpreis) und keine Empfehlung.

## Grenzen und Hinweise

- **Keine Anlage- oder Handelsberatung.** Prognosen sind statistische Schätzungen (saisonale Muster, Backtest-Filter) und sagen keine Ernten, Wetterlagen, Politik oder Tierseuchen voraus. Der Langfrist-Ausblick ist eine kuratierte Zusammenfassung offizieller Projektionen.
- **Bewusst API-first:** agrarheute, agri.markets, proplanta & Co. werden nicht gescrapt. Nicht enthalten sind daher kostenpflichtige Börsen-/Analyseplattformen und Prognosen, die nur auf deren Websites stehen; Husfarm-Prognosen decken laut API 1–12 Wochen bzw. 1–3 Monate ab.
- **Erstabruf dauert 1–3 Minuten** (ca. 110 höfliche Einzelabrufe mit Pausen). Der Installer lädt die Daten vor dem Servicestart; danach aktualisiert der eingebaute Scheduler im Hintergrund. Bis der erste Abruf fertig ist, meldet `/health` `ready: false`.
- **Kein Login** (bewusst, v1): Die Oberfläche ist schreibgeschützt und nur zum Lesen gedacht. Nur im vertrauenswürdigen LAN betreiben oder per Reverse Proxy mit Authentifizierung absichern.
- **Husfarm-Drosselung:** Bei zu schnellen Abrufen antwortet Husfarm mit 429/503 und `Retry-After`; der Client wartet sequenziell (0,7 s), nutzt ETag/If-Modified-Since und wiederholt mit Backoff.
- **Weltmarktpreise** sind USD-Notierungen der Weltbank ohne Umrechnung in EUR.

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
│   ├── sources/{husfarm,eu_agridata,vezg,worldbank}.py
│   └── tests/                     # pytest (91 Tests, Fixtures offline)
├── app/frontend/                  # React 18 + Vite, dist/ vorgebaut
├── data/outlook.json              # kuratierter Langfrist-Ausblick
├── harness/{run.sh,ui_check.py}   # Mock-PVE-Harness + Playwright-UI-Check
├── docs/{preview.png,preview-mobile.png}
└── README.md
```

## Tests und Verifikation

| Prüfung | Ergebnis |
|---|---|
| `pytest` (Backend, offline mit Fixtures) | **91 passed** |
| `bash -n` + `shellcheck -S warning` (Installer, Harness) | **0 Fehler** |
| Mock-PVE-Harness (`bash harness/run.sh`) | **200 passed / 0 failed** |
| Playwright-UI-Check (`harness/ui_check.py`, 7 Routen × 320–1920 px, PWA, Offline) | **217 passed / 0 failed** (6 Hinweise: kleine Inline-Textlinks) |
| Live-Test auf ProxSmartHome (10.120.1.11) | _wird nach dem Live-Test ergänzt_ |

### Community-Scripts-Check (Phase 1)

Am 27.12.2026 geprüft: `community-scripts/ProxmoxVE` enthält kein Agrarpreis-/Preisvergleichs-Dashboard. Der einzige Treffer zum Thema Preise ist `ct/pricebuddy.sh` (Preisvergleichs-Tool für Produkte, andere App). Daher eigener Installer nach Community-Scripts-Vorbild.

### Live-Test

_wird nach dem Live-Test auf ProxSmartHome mit Datum, Commit, CT-ID, IP, Reboot-/Update-Ergebnis und UI/PWA-/Offline-Nachweis ergänzt._

## Lizenz

MIT – siehe [LICENSE](LICENSE). Daten unterliegen den Lizenzen der jeweiligen Quellen (siehe Tabelle oben).
