import os
import re
import json
import time
import threading
import requests
import streamlit as st


class DatabaseConnectionError(Exception):
    """Wird ausgelöst, wenn keine sichere Verbindung zur Cloud-Datenbank besteht."""
    pass


# Kurzzeitiger In-Memory-Cache für den gesamten Gist: Ein einziger GET liefert alle
# Dateien, statt pro Datei einen eigenen Abruf auszulösen.
_GIST_CACHE_TTL = 10  # Sekunden
_gist_cache = {"key": None, "ts": 0.0, "files": None}
_gist_lock = threading.RLock()


def get_gist_secrets():
    """Liest die Gist-Geheimnisse aus den Streamlit Secrets oder den Umgebungsvariablen."""
    token = os.environ.get("GIST_TOKEN")
    gist_id = os.environ.get("GIST_ID")

    if not token or not gist_id:
        try:
            if "github_token" in st.secrets:
                token = st.secrets["github_token"]
            if "gist_id" in st.secrets:
                gist_id = st.secrets["gist_id"]
        except Exception:
            pass

    return token, gist_id


def _secrets_valid(token, gist_id):
    return bool(token and gist_id and gist_id not in ("", "DEINE_GIST_ID_HIER"))


def _headers(token):
    return {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json",
    }


def _invalidate_cache():
    with _gist_lock:
        _gist_cache.update({"key": None, "ts": 0.0, "files": None})


def _fetch_gist_files(token, gist_id, use_cache=True):
    """Holt alle Dateien des Gists mit einem einzigen API-Aufruf (kurz gecacht)."""
    key = (token, gist_id)
    with _gist_lock:
        if (
            use_cache
            and _gist_cache["key"] == key
            and _gist_cache["files"] is not None
            and (time.time() - _gist_cache["ts"]) < _GIST_CACHE_TTL
        ):
            return _gist_cache["files"]

    r = requests.get(f"https://api.github.com/gists/{gist_id}", headers=_headers(token), timeout=12)

    if r.status_code == 200:
        files = r.json().get("files", {}) or {}
        with _gist_lock:
            _gist_cache.update({"key": key, "ts": time.time(), "files": files})
        return files
    if r.status_code in (401, 403):
        raise DatabaseConnectionError(f"GitHub Auth-Fehler ({r.status_code}): Token ungültig, abgelaufen oder ohne 'gist'-Scope.")
    if r.status_code == 404:
        raise DatabaseConnectionError(f"GitHub Gist-ID '{gist_id}' existiert nicht (404 Not Found).")
    raise DatabaseConnectionError(f"GitHub API meldet Fehler {r.status_code}: {r.text}")


def _read_file_info(file_info, filename, token):
    content = file_info.get("content")
    # Große Dateien werden von GitHub gekürzt -> raw_url laden
    if content is None or file_info.get("truncated", False):
        raw_url = file_info.get("raw_url")
        if not raw_url:
            raise DatabaseConnectionError(f"Datei '{filename}' im Gist hat keinen lesbaren Inhalt.")
        raw_r = requests.get(raw_url, headers=_headers(token), timeout=12)
        if raw_r.status_code != 200:
            raise DatabaseConnectionError(f"Datei '{filename}' konnte nicht geladen werden (HTTP {raw_r.status_code}).")
        try:
            return raw_r.json()
        except ValueError as e:
            raise DatabaseConnectionError(f"Datei '{filename}' enthält kein gültiges JSON: {e}")
    try:
        return json.loads(content)
    except ValueError as e:
        raise DatabaseConnectionError(f"Datei '{filename}' enthält kein gültiges JSON: {e}")


def _load_local(filename):
    with open(filename, "r", encoding="utf-8") as f:
        return json.load(f)


def load_gist_file(filename, use_cache=True):
    """
    Lädt eine JSON-Datei aus dem privaten GitHub Gist.
    Wirft DatabaseConnectionError bei fehlenden Secrets oder Verbindungsabbrüchen.
    """
    token, gist_id = get_gist_secrets()

    if not _secrets_valid(token, gist_id):
        if os.path.exists(filename):
            try:
                return _load_local(filename)
            except Exception as e:
                raise DatabaseConnectionError(f"Lokale Datei '{filename}' beschädigt: {e}")
        raise DatabaseConnectionError(
            f"FEHLENDE SECRETS: Weder 'github_token' noch 'gist_id' gefunden und keine lokale Datei '{filename}' vorhanden."
        )

    try:
        files = _fetch_gist_files(token, gist_id, use_cache=use_cache)
        file_info = files.get(filename)
        if not file_info:
            # Datei existiert im Gist noch nicht (z. B. initialer Start)
            return {}
        return _read_file_info(file_info, filename, token)
    except requests.exceptions.RequestException as e:
        # Falls Internet/GitHub ausfällt, lokalen Cache als Notfalloption probieren
        if os.path.exists(filename):
            try:
                print(f"⚠️ Netzwerkfehler ({e}). Verwende lokalen Notfall-Cache.")
                return _load_local(filename)
            except Exception:
                pass
        raise DatabaseConnectionError(f"Netzwerkverbindung zum GitHub Gist fehlgeschlagen: {e}")


def save_gist_file(filename, data):
    """Speichert die JSON-Daten im privaten Gist und aktualisiert den lokalen Cache."""
    token, gist_id = get_gist_secrets()
    if not _secrets_valid(token, gist_id):
        raise DatabaseConnectionError("Speichern unmöglich: Keine Gist-Zugangsdaten konfiguriert!")

    # Lokale Spiegelung (nur Notfall-Cache; auf Streamlit Cloud flüchtig)
    try:
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
    except Exception as e:
        print(f"Warnung lokaler Cache: {e}")

    payload = {"files": {filename: {"content": json.dumps(data, ensure_ascii=False, indent=4)}}}

    try:
        r = requests.patch(f"https://api.github.com/gists/{gist_id}", headers=_headers(token), json=payload, timeout=12)
        if r.status_code != 200:
            raise DatabaseConnectionError(f"Fehler beim Speichern im Gist ({r.status_code}): {r.text}")
    except requests.exceptions.RequestException as e:
        raise DatabaseConnectionError(f"Netzwerkfehler beim Speichern im Gist: {e}")
    finally:
        _invalidate_cache()


def update_gist_file(filename, mutate_fn):
    """
    Read-Modify-Write gegen den FRISCHEN Stand des Gists (ohne Cache).

    `mutate_fn(data)` erhält den aktuellen Inhalt (dict), ändert ihn in-place oder
    gibt ein neues dict zurück. So überschreiben App-Edits nicht mehr den Stand, den
    der Scraper in der Zwischenzeit geschrieben hat – und umgekehrt. Das Zeitfenster
    für Konflikte schrumpft von Minuten auf Millisekunden. (Die Gist-API bietet keine
    echte Transaktion, ein Restrisiko bei exakt gleichzeitigen Schreibvorgängen bleibt.)

    Gibt den neu gespeicherten Inhalt zurück.
    """
    data = load_gist_file(filename, use_cache=False)
    if not isinstance(data, dict):
        data = {}
    result = mutate_fn(data)
    if result is None:
        result = data
    save_gist_file(filename, result)
    return result


def get_ical_gist_id():
    """ID des separaten Feed-Gists (secret env ICAL_GIST_ID bzw. Streamlit-Secret ical_gist_id)."""
    gid = os.environ.get("ICAL_GIST_ID", "").strip()
    if not gid:
        try:
            gid = str(st.secrets.get("ical_gist_id", "") or "").strip()
        except Exception:
            gid = ""
    return gid


def save_gist_text(filename, text, gist_id, same_fn=None):
    """
    Schreibt eine Textdatei (z. B. .ics) in den angegebenen Gist. Ist der Inhalt unverändert
    (same_fn(alt, neu) -> True), wird nichts geschrieben. Rückgabe: "unchanged" oder "saved".
    """
    token, _ = get_gist_secrets()
    if not _secrets_valid(token, gist_id):
        raise DatabaseConnectionError("Speichern unmöglich: Kein Token oder keine Feed-Gist-ID konfiguriert.")
    try:
        files = _fetch_gist_files(token, gist_id, use_cache=False)
        old = (files.get(filename) or {}).get("content")
        if old is not None and not (files.get(filename) or {}).get("truncated") and \
                (same_fn(old, text) if same_fn else old == text):
            return "unchanged"
        r = requests.patch(f"https://api.github.com/gists/{gist_id}", headers=_headers(token),
                           json={"files": {filename: {"content": text}}}, timeout=12)
        if r.status_code != 200:
            raise DatabaseConnectionError(f"Fehler beim Speichern im Feed-Gist ({r.status_code}): {r.text}")
        return "saved"
    except requests.exceptions.RequestException as e:
        raise DatabaseConnectionError(f"Netzwerkfehler beim Speichern im Feed-Gist: {e}")
    finally:
        _invalidate_cache()


def get_gist_file_url(filename, gist_id):
    """Dauerhafte Raw-URL einer Gist-Datei (immer die neueste Version) oder None."""
    token, _ = get_gist_secrets()
    if not _secrets_valid(token, gist_id):
        return None
    files = _fetch_gist_files(token, gist_id)
    raw = (files.get(filename) or {}).get("raw_url")
    if not raw:
        return None
    return re.sub(r"/raw/[0-9a-f]{40}/", "/raw/", raw)
