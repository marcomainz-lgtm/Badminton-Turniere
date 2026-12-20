# 🏸 Badminton-Turniere

Streamlit-App, die Turniere im Umkreis von turnier.de (DBV) sammelt, Gegner analysiert, Meldungen verwaltet
und mit Google Kalender / ntfy-Push synchronisiert. Daten liegen in einem **privaten GitHub Gist**; ein täglicher
GitHub-Actions-Lauf aktualisiert sie.

## Aufbau

| Datei | Aufgabe |
|---|---|
| `app.py` | Streamlit-Oberfläche (Karten, Analyse, Admin-Bereich) |
| `styles.py` | Globales CSS der App |
| `auth.py` | Login (Passwörter nur aus Secrets, Sperre nach Fehlversuchen) |
| `config.py` | **Einzige Quelle** für Spieler (Marco/Pascal), Partner und Dateinamen |
| `tracker.py` | Scraper: turnier.de lesen, Meldungen/Gegner erkennen, in den Gist schreiben |
| `parsing.py` | Reine Parser- und Bewertungsfunktionen (ohne Netzwerk, gut testbar) |
| `gcal.py` | Google-Kalender-Synchronisation |
| `gist_db.py` | Lesen/Schreiben der JSON-Dateien im Gist (inkl. Read-Modify-Write gegen frischen Stand) |
| `tools/` | Einmal-/Diagnose-Skripte (`gist_setup.py`, `diagnose.py`, `gcal_diagnose.py`) – aus dem Repo-Root starten |
| `tests/` | `pytest` |

## Secrets

Vorlage: `.streamlit/secrets.toml.example`. Ohne `admin_password`/`pascal_password` ist der Login deaktiviert.
Für die GitHub Action: Repository-Secrets `GIST_TOKEN`, `GIST_ID`, `NTFY_TOPIC` (und optional die Kalender-Zugangsdaten).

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
