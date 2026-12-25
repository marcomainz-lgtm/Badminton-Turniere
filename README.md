# 🏸 Badminton-Turniere

Streamlit-App, die Turniere im Umkreis von turnier.de (DBV) sammelt, Gegner analysiert, Meldungen verwaltet
und mit Google Kalender / ntfy-Push synchronisiert. Daten liegen in einem **privaten GitHub Gist**; ein täglicher
GitHub-Actions-Lauf aktualisiert sie.

## Aufbau

| Datei | Aufgabe |
|---|---|
| `app.py` | Streamlit-Einstieg: Profilwahl, Login, Seitenaufbau |
| `data_access.py` | Laden (gecacht) und gezieltes Speichern der Gist-Daten, Feed-URL |
| `ui_common.py` | Hilfsfunktionen und Auswahllisten (Urlaubstage, Anmeldbarkeit, HTML-Helfer) |
| `ui_cards.py` | Turnierkarten und Next-Tournament-Spotlight |
| `ui_analysis.py` | Analyse-Tab: KPIs, Saisonverlauf, Städte, Gegnerstatistik |
| `ui_admin.py` | Bearbeiten-Popover (Notiz, Korrekturen) pro Turnier |
| `styles.py` | Globales CSS der App |
| `auth.py` | Login (Passwörter nur aus Secrets, Sperre nach Fehlversuchen) |
| `config.py` | **Einzige Quelle** für Spieler (Marco/Pascal), Partner, Dateinamen, persönliche Felder |
| `tracker.py` | Scraper: turnier.de lesen, Meldungen/Gegner erkennen, in den Gist schreiben, Erinnerungen |
| `parsing.py` | Reine Parser- und Bewertungsfunktionen (ohne Netzwerk, gut testbar) |
| `gcal.py` | Google Kalender: nur Turniere, für die du gemeldet bist (Abmeldung entfernt das Event) |
| `ical.py` | iCal-Feed (.ics) mit Pascals Meldungen zum Abonnieren |
| `gist_db.py` | Lesen/Schreiben der JSON-/Textdateien im Gist (inkl. Read-Modify-Write gegen frischen Stand) |
| `tools/` | Einmal-/Diagnose-Skripte (`gist_setup.py`, `diagnose.py`, `gcal_diagnose.py`) – aus dem Repo-Root starten |
| `tests/` | `pytest` |

## Secrets

Vorlage: `.streamlit/secrets.toml.example`. Ohne `admin_password`/`pascal_password` ist der Login deaktiviert.
Für die GitHub Action: Repository-Secrets `GIST_TOKEN`, `GIST_ID`, `NTFY_TOPIC` (und optional die Kalender-Zugangsdaten).

### Kalender-Feed für Pascal (iCal)

Der Feed liegt in einem **separaten, geheimen Gist** (nicht im Daten-Gist, sonst würde der Link die Gist-ID mit allen Daten verraten).

1. Auf gist.github.com einen neuen **secret** Gist anlegen, Dateiname `kalender_pascal.ics`, Inhalt z. B. `leer`.
2. Die Gist-ID (langer Hex-Code in der URL) als Secret `ical_gist_id` in Streamlit und als GitHub-Secret `ICAL_GIST_ID` eintragen.
3. Nach dem nächsten Lauf zeigt die App unter „📅 Kalender-Abo für Pascal" den Abo-Link.

## Entwicklung

```bash
pip install -r requirements-dev.txt
python -m pytest -q tests
streamlit run app.py
python tracker.py          # Scraper-Lauf (schreibt in den Gist, wenn Secrets gesetzt sind)
```

## Betrieb

- `.github/workflows/scrape.yml`: täglicher Lauf (06:00 UTC), mit `concurrency`, Timeout, Keepalive gegen die
  60-Tage-Deaktivierung und ntfy-Push bei Fehlern. Läuft der Scraper in einen Fehler (z. B. keine Turniere gefunden,
  Gist nicht erreichbar), wird die Action rot.
- `.github/workflows/tests.yml`: `pytest` bei jedem Push.
- Abhängigkeiten sind in `requirements.txt` gepinnt; Dependabot schlägt monatlich Updates vor.

## Datenmodell

Manuelle Korrekturen in der App werden pro Feld unter `manual_fields` gesperrt; der Scraper überschreibt sie nicht.
Beim Speichern wird immer gegen den frischen Gist-Stand gemergt (siehe `gist_db.update_gist_file`).
