"""Datenzugriff der App: Laden (gecacht) und gezieltes Speichern der Gist-Dateien."""
import datetime
import json
import os
import pandas as pd
import streamlit as st
from config import DB_FILE, PLAYER_RECORDS_FILE
from gist_db import get_gist_file_url, get_ical_gist_id, load_gist_file, update_gist_file
from zoneinfo import ZoneInfo


# --- PROFIL-KONFIGURATION FÜR MULTI-USER (GEMEINSAME TURNIERDATENBANK) ---
BASE_DB_FILE = DB_FILE


# --- HILFSFUNKTIONEN FÜR DIE DATENBANK MIT CACHING ---
@st.cache_data(ttl=60)
def load_vacations(vac_file):
    try:
        res = load_gist_file(vac_file)
        return res if isinstance(res, dict) else {}
    except Exception:
        return {}


def add_vacation(vac_file, start, end, note):
    v_id = str(int(datetime.datetime.now().timestamp()))
    entry = {
        "id": v_id,
        "start_date": start.strftime("%d.%m.%Y"),
        "end_date": end.strftime("%d.%m.%Y"),
        "note": note
    }

    def mutate(data):
        data[v_id] = entry
        return data

    update_gist_file(vac_file, mutate)  # auf Basis des frischen Gist-Stands
    load_vacations.clear()


def delete_vacation(vac_file, v_id):
    def mutate(data):
        data.pop(v_id, None)
        return data

    update_gist_file(vac_file, mutate)
    load_vacations.clear()


@st.cache_data(ttl=60)
def load_tournaments_data(db_file):
    return load_gist_file(db_file)


@st.cache_data(ttl=60)
def load_player_overlay(overlay_file):
    if not overlay_file:
        return {}
    try:
        res = load_gist_file(overlay_file)
        return res if isinstance(res, dict) else {}
    except Exception:
        return {}


# Felder, die der Scraper automatisch setzt. Werden sie manuell geändert, werden sie
# unter "manual_fields" gesperrt und vom Scraper nicht mehr überschrieben.
SCRAPER_MANAGED_FIELDS = {
    "reg_he", "reg_hd", "reg_mx", "partner_hd", "partner_mx",
    "day_he", "day_hd", "day_mx",
    "placement_he", "placement_hd", "placement_mx",
    "field_he", "field_hd", "field_mx",
}


def _norm_val(v):
    if isinstance(v, bool):
        return v
    if v is None:
        return ""
    try:
        if pd.isnull(v):
            return ""
    except (TypeError, ValueError):
        pass
    return str(v).strip()


def save_tournament_fields(db_file, t_id, fields, manual_keys=(), release_lock=False, must_exist=False):
    """
    Schreibt NUR die übergebenen Felder eines Turniers, und zwar auf Basis des frisch
    geladenen Gist-Stands. Parallele Scraper-Läufe oder andere Edits gehen so nicht verloren.
    """
    def mutate(data):
        if must_exist and t_id not in data:
            return data
        entry = dict(data.get(t_id) or {})
        entry.update(fields)
        if release_lock:
            entry.pop("manual_fields", None)
        elif manual_keys:
            entry["manual_fields"] = sorted(set(entry.get("manual_fields", [])) | set(manual_keys))
        data[t_id] = entry
        return data

    result = update_gist_file(db_file, mutate)
    load_tournaments_data.clear()
    load_player_overlay.clear()
    return result.get(t_id, {})


@st.cache_data(ttl=60)
def load_last_update_cached(last_update_file):
    try:
        up_data = load_gist_file(last_update_file)
        if isinstance(up_data, dict) and "timestamp" in up_data:
            return up_data["timestamp"]
    except Exception:
        pass
    return None


@st.cache_data(ttl=60)
def load_opponents_data(opponents_file):
    try:
        res = load_gist_file(opponents_file)
        if isinstance(res, dict):
            return res
    except Exception:
        pass
    if os.path.exists(opponents_file):
        try:
            with open(opponents_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return {}


@st.cache_data(ttl=60)
def load_player_records():
    try:
        res = load_gist_file(PLAYER_RECORDS_FILE)
        return res if isinstance(res, dict) else {}
    except Exception:
        return {}


def get_last_update_str(last_update_file, db_file, profile_key):
    override_key = f"last_update_override_{profile_key}"
    if override_key in st.session_state:
        return st.session_state[override_key]
    cached_ts = load_last_update_cached(last_update_file)
    if cached_ts:
        return cached_ts
    shared_ts = load_last_update_cached("last_update.json")
    if shared_ts:
        return shared_ts
    if os.path.exists(db_file):
        try:
            last_modified = os.path.getmtime(db_file)
            last_retrieved_dt = datetime.datetime.fromtimestamp(last_modified, tz=ZoneInfo("Europe/Berlin"))
            return last_retrieved_dt.strftime("%d.%m.%Y, %H:%M Uhr")
        except Exception:
            pass
    return "Unbekannt"


@st.cache_data(ttl=600)
def load_ical_feed_url(filename):
    """(url, status) des iCal-Feeds; status: ok | not_configured | not_yet | error:<text>."""
    gist_id = get_ical_gist_id()
    if not gist_id:
        return None, "not_configured"
    try:
        url = get_gist_file_url(filename, gist_id)
    except Exception as e:
        return None, f"error: {e}"
    return (url, "ok") if url else (None, "not_yet")
