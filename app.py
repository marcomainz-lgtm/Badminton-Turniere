import streamlit as st
import pandas as pd
import json
import os
import datetime
import html
import re
import urllib.parse
from zoneinfo import ZoneInfo
import plotly.graph_objects as go
from gist_db import load_gist_file, save_gist_file, DatabaseConnectionError

# --- HILFSFUNKTION FÜR SAUBERES HTML-RENDERING ---
def clean_html(html_str: str) -> str:
    return re.sub(r'\s+', ' ', html_str).strip()


# --- PROFIL-KONFIGURATION FÜR MULTI-USER (GEMEINSAME TURNIERDATENBANK) ---
BASE_DB_FILE = "known_tournaments.json"
PLAYER_RECORDS_FILE = "player_records.json"

PERSONAL_DEFAULTS = {
    "registered": False,
    "reg_he": False,
    "reg_hd": False,
    "reg_mx": False,
    "full_he": False,
    "full_hd": False,
    "full_mx": False,
    "partner_hd": "",
    "partner_mx": "",
    "notes": "",
    "placement_he": "",
    "field_he": "",
    "placement_hd": "",
    "field_hd": "",
    "placement_mx": "",
    "field_mx": "",
    "next_opponent": "",
    "last_match_result": "",
    "field_analysis": {},
}

PROFILES = {
    "marco": {
        "key": "marco",
        "display_name": "Marco Mainz",
        "member_id": "01-166428",
        "org_code": "E3B0DC28-EDDE-426A-9DD9-600D26DCF680",
        "overlay_file": None,
        "opponents_file": "opponent_history.json",
        "vacations_file": "vacations.json",
        "last_update_file": "last_update.json",
        "enable_gcal": True,
        "partners_hd": {
            "Jan Hammer": "https://dbv.turnier.de/player-profile/9070AF83-4EA3-40E0-B402-F41456147AB5",
            "Robert Reiz": "https://dbv.turnier.de/player-profile/A4F29174-65A0-4FEA-8C5E-224EFC5A2852",
            "Jesper Städtler": "https://dbv.turnier.de/player-profile/5CFDBFE1-E055-4479-B657-FD1CB6DEFF48",
            "Matthias Knaupp": "https://dbv.turnier.de/player-profile/6DD055FA-B009-4A2B-BBDA-43D15F0F894F",
            "Karl Olschewski": "https://dbv.turnier.de/player-profile/E2FB7DDF-AB7C-43EE-A78A-389874F1E440",
            "Pascal Ziehe": "https://dbv.turnier.de/player-profile/6c7076f7-d154-4a45-ad71-0b6e2d747b2b"
        },
        "partners_mx": {
            "Thea Renate Sommer": "https://dbv.turnier.de/player-profile/033259D7-903F-4928-B87B-BB8896DBF827",
            "Vanessa Joppien": "https://dbv.turnier.de/player-profile/76DA93E6-43E2-45CE-B28F-FDA12433FDBA"
        },
    },
    "pascal": {
        "key": "pascal",
        "display_name": "Pascal Ziehe",
        "member_id": "",
        "org_code": "E3B0DC28-EDDE-426A-9DD9-600D26DCF680",
        "overlay_file": "player_data_pascal.json",
        "opponents_file": "opponent_history_pascal.json",
        "vacations_file": "vacations_pascal.json",
        "last_update_file": "last_update_pascal.json",
        "enable_gcal": False,
        "partners_hd": {
            "Marco Mainz": "https://dbv.turnier.de/player-profile/68c830e9-afd8-4adb-bb6a-22a84a98a64b",
            "Jan Hammer": "https://dbv.turnier.de/player-profile/9070AF83-4EA3-40E0-B402-F41456147AB5",
            "Robert Reiz": "https://dbv.turnier.de/player-profile/A4F29174-65A0-4FEA-8C5E-224EFC5A2852",
            "Jesper Städtler": "https://dbv.turnier.de/player-profile/5CFDBFE1-E055-4479-B657-FD1CB6DEFF48",
            "Matthias Knaupp": "https://dbv.turnier.de/player-profile/6DD055FA-B009-4A2B-BBDA-43D15F0F894F",
            "Karl Olschewski": "https://dbv.turnier.de/player-profile/E2FB7DDF-AB7C-43EE-A78A-389874F1E440"
        },
        "partners_mx": {
            "Thea Renate Sommer": "https://dbv.turnier.de/player-profile/033259D7-903F-4928-B87B-BB8896DBF827",
            "Vanessa Joppien": "https://dbv.turnier.de/player-profile/76DA93E6-43E2-45CE-B28F-FDA12433FDBA"
        },
    }
}


# --- HILFSFUNKTIONEN FÜR DIE DATENBANK MIT CACHING ---
@st.cache_data(ttl=60)
def load_vacations(vac_file):
    try:
        res = load_gist_file(vac_file)
        return res if isinstance(res, dict) else {}
    except Exception:
        return {}

def save_vacations(vac_file, vacations):
    save_gist_file(vac_file, vacations)
    st.cache_data.clear()

def add_vacation(vac_file, start, end, note):
    vacations = dict(load_vacations(vac_file))
    v_id = str(int(datetime.datetime.now().timestamp()))
    vacations[v_id] = {
        "id": v_id,
        "start_date": start.strftime("%d.%m.%Y"),
        "end_date": end.strftime("%d.%m.%Y"),
        "note": note
    }
    save_vacations(vac_file, vacations)

def delete_vacation(vac_file, v_id):
    vacations = dict(load_vacations(vac_file))
    if v_id in vacations:
        del vacations[v_id]
        save_vacations(vac_file, vacations)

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

def save_tournaments_data(db_file, data):
    save_gist_file(db_file, data)
    st.cache_data.clear()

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


# --- SICHERER IMPORT MIT AUTOMATISCHEM FALLBACK ---
try:
    from tracker import check_for_updates_generator, DB_FILE, sync_single_tournament_to_gcal
except ImportError:
    sync_single_tournament_to_gcal = None
    try:
        from tracker import check_for_updates_generator, DB_FILE
    except ImportError:
        try:
            from tracker import DB_FILE
        except ImportError:
            DB_FILE = BASE_DB_FILE

        def check_for_updates_generator(player_key="marco"):
            yield "⚠️ Hinweis: tracker.py ist auf dem Server noch nicht synchronisiert."
            yield "Führe Standard-Aktualisierung im Hintergrund aus..."
            try:
                from tracker import check_for_updates
                check_for_updates(player_key=player_key)
                yield "Standard-Aktualisierung erfolgreich beendet!"
            except Exception as e:
                yield f"Fehler bei der Aktualisierung: {e}"


st.set_page_config(page_title="Badminton Turniere", page_icon="🏸", layout="wide")

DEFAULT_LOGO = "https://content.tournamentsoftware.com/images/club/72FB92A4-34AF-41F1-8A4E-BBD56634E66E.jpg"

PLACEMENT_OPTIONS = [
    "-- Keine Angabe --",
    "🥇 1. Platz",
    "🥈 2. Platz",
    "🥉 3. Platz",
    "🏅 4. Platz",
    "5. Platz",
    "6. Platz",
    "7. Platz",
    "8. Platz",
    "Platz 5 bis 8 / VF",
    "Platz 9 bis 16",
    "Vorrunde",
    "✍️ Eigene Angabe..."
]

FIELD_OPTIONS = [
    "-- Feld wählen --",
    "A-Feld",
    "B-Feld",
    "C-Feld",
    "Sonstiges"
]

st.markdown(
    """
    <style>
    [data-testid="stAppViewContainer"] {
        overflow-x: clip !important;
    }

    button[data-testid="stTextInput-VisibilityButton"] { display: none !important; }
    .card-inner-container { font-family: 'Inter', -apple-system, sans-serif; width: 100%; box-sizing: border-box; }
    .js-plotly-plot .plotly, .js-plotly-plot .gl-container, .user-select-none.svg-container { touch-action: pan-y !important; }

    /* Expander Styling */
    div[data-testid="stExpander"] { border: none !important; background: transparent !important; box-shadow: none !important; }
    div[data-testid="stExpander"] > details { border: none !important; background: transparent !important; }
    div[data-testid="stExpander"] > details > summary {
        background: rgba(255, 255, 255, 0.04) !important;
        border: 1px solid rgba(255, 255, 255, 0.09) !important;
        border-radius: 8px !important;
        padding: 8px 14px !important;
        color: #94a3b8 !important;
    }
    div[data-testid="stExpander"] > details > div[data-testid="stExpanderDetails"] {
        padding-left: 0 !important;
        padding-right: 0 !important;
        border: none !important;
    }

    /* Kopfzeile (Profil + Login Popover) */
    div[data-testid="stHorizontalBlock"]:has(.top-nav-marker) {
        align-items: center !important;
        margin-bottom: 4px !important;
        width: 100% !important;
    }
    @media (max-width: 768px) {
        div[data-testid="stHorizontalBlock"]:has(.top-nav-marker) {
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            align-items: center !important;
            gap: 8px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.top-nav-marker) > div:first-child {
            flex: 1 1 auto !important;
            min-width: 0 !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.top-nav-marker) > div:nth-child(2) {
            display: none !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.top-nav-marker) > div:last-child {
            flex: 0 0 auto !important;
            width: auto !important;
            min-width: 105px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.top-nav-marker) button {
            white-space: nowrap !important;
        }
    }

    /* Status-Leiste oben */
    .hero-status-bar {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        align-items: center;
        margin-top: 2px;
        margin-bottom: 14px;
    }
    .hero-chip {
        font-size: 0.78rem;
        font-weight: 600;
        color: #cbd5e1;
        background: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(255, 255, 255, 0.09);
        padding: 4px 10px;
        border-radius: 9999px;
        display: inline-flex;
        align-items: center;
        gap: 5px;
    }
    .hero-chip-green {
        color: #86efac;
        background: rgba(34, 197, 94, 0.12);
        border-color: rgba(34, 197, 94, 0.3);
    }

    /* Spotlight Karte */
    .spotlight-card {
        background: linear-gradient(135deg, rgba(34, 211, 238, 0.12) 0%, rgba(16, 185, 129, 0.08) 100%);
        border: 1.5px solid rgba(34, 211, 238, 0.4);
        border-radius: 14px;
        padding: 14px 16px;
        margin-bottom: 16px;
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28);
    }
    .spotlight-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 8px;
        margin-bottom: 6px;
        flex-wrap: wrap;
    }
    .spotlight-pill {
        font-size: 0.72rem;
        font-weight: 800;
        letter-spacing: 0.5px;
        text-transform: uppercase;
        padding: 3px 10px;
        border-radius: 9999px;
        background: rgba(34, 211, 238, 0.18);
        color: #67e8f9;
        border: 1px solid rgba(34, 211, 238, 0.45);
    }
    .spotlight-pill.is-today {
        background: #ef4444;
        color: #ffffff;
        border-color: rgba(255,255,255,0.4);
    }
    .spotlight-pill.is-tomorrow {
        background: #f59e0b;
        color: #ffffff;
        border-color: rgba(255,255,255,0.4);
    }

    /* Tabs Navigation */
    @media (max-width: 768px) {
        div[data-baseweb="tab-list"] {
            position: fixed !important;
            bottom: 0 !important;
            left: 0 !important;
            right: 0 !important;
            width: 100% !important;
            z-index: 999999 !important;
            background: rgba(14, 18, 26, 0.96) !important;
            backdrop-filter: blur(12px) !important;
            -webkit-backdrop-filter: blur(12px) !important;
            border-top: 1px solid rgba(255, 255, 255, 0.12) !important;
            padding: 6px 12px 18px 12px !important;
            display: flex !important;
            justify-content: space-around !important;
            box-shadow: 0 -6px 25px rgba(0, 0, 0, 0.6) !important;
            box-sizing: border-box !important;
        }
        div[data-baseweb="tab-list"] button {
            flex: 1 1 50% !important;
            text-align: center !important;
            font-size: 0.88rem !important;
            font-weight: 700 !important;
            padding: 8px 0 !important;
            border-radius: 8px !important;
            color: #94a3b8 !important;
            background: transparent !important;
            border: none !important;
        }
        div[data-baseweb="tab-list"] button[aria-selected="true"] {
            color: #22d3ee !important;
            background: rgba(34, 211, 238, 0.12) !important;
        }
        div[data-baseweb="tab-highlight"], div[data-baseweb="tab-border"] { display: none !important; }
        .main .block-container { padding-bottom: 95px !important; max-width: 100% !important; }
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.zeit-chart-container),
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.zeit-hotspot-container),
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.zeit-opponents-container),
        div[data-testid="stContainer"]:has(.zeit-chart-container),
        div[data-testid="stContainer"]:has(.zeit-hotspot-container),
        div[data-testid="stContainer"]:has(.zeit-opponents-container) {
            min-height: auto !important;
            margin-bottom: 10px !important;
        }
    }
    @media (min-width: 769px) {
        div[data-baseweb="tab-list"] {
            background: rgba(18, 22, 31, 0.6) !important;
            border: 1px solid rgba(255, 255, 255, 0.08) !important;
            border-radius: 12px !important;
            padding: 4px 8px !important;
            gap: 8px !important;
            margin-bottom: 18px !important;
            width: fit-content !important;
        }
        div[data-baseweb="tab-list"] button {
            font-size: 0.92rem !important;
            font-weight: 700 !important;
            padding: 7px 18px !important;
            border-radius: 8px !important;
            color: #94a3b8 !important;
            border: none !important;
        }
        div[data-baseweb="tab-highlight"], div[data-baseweb="tab-border"] { display: none !important; }
    }

    /* Analyse Container */
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.zeit-chart-container),
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.zeit-hotspot-container),
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.zeit-opponents-container),
    div[data-testid="stContainer"]:has(.zeit-chart-container),
    div[data-testid="stContainer"]:has(.zeit-hotspot-container),
    div[data-testid="stContainer"]:has(.zeit-opponents-container) {
        background-color: #12161f !important;
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
        border-radius: 12px !important;
        padding: 14px 18px !important;
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.25) !important;
        min-height: 290px !important;
        box-sizing: border-box !important;
    }

    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 10px;
        margin-bottom: 16px;
    }
    @media (max-width: 768px) {
        .kpi-grid { grid-template-columns: repeat(2, 1fr); }
    }
    .kpi-tile {
        background: #12161f;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 12px;
        padding: 12px 14px;
        box-sizing: border-box;
    }
    .kpi-label {
        font-size: 0.72rem;
        font-weight: 700;
        color: #94a3b8;
        text-transform: uppercase;
        letter-spacing: 0.5px;
        margin-bottom: 4px;
    }
    .kpi-value {
        font-size: 1.45rem;
        font-weight: 800;
        color: #f8fafc;
        line-height: 1.15;
    }
    .kpi-sub {
        font-size: 0.74rem;
        color: #64748b;
        margin-top: 3px;
    }

    .zeit-header-title {
        font-size: 0.78rem; font-weight: 700; color: #94a3b8; text-transform: uppercase;
        letter-spacing: 0.6px; margin-bottom: 3px; display: flex; justify-content: space-between; align-items: center;
    }
    .zeit-hero-number { font-size: 1.6rem; font-weight: 800; color: #f8fafc; line-height: 1.1; margin-bottom: 3px; }
    .zeit-hero-sub { font-size: 0.78rem; color: #64748b; margin-bottom: 10px; }
    .zeit-kpi-row { display: flex; gap: 6px; flex-wrap: wrap; }
    .zeit-kpi-tag {
        font-size: 0.72rem; font-weight: 700; padding: 2px 7px; border-radius: 4px;
        background: rgba(255, 255, 255, 0.05); border: 1px solid rgba(255, 255, 255, 0.1); color: #e2e8f0;
    }

    /* Spieltag Glow Marker */
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.today-card-marker) {
        border: 2px solid #ef4444 !important;
        background: #181d28 radial-gradient(circle at top, rgba(239, 68, 68, 0.14) 0%, rgba(24, 29, 40, 0) 75%) !important;
        box-shadow: 0 0 22px rgba(239, 68, 68, 0.35) !important;
        border-radius: 14px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.today-card-marker) > div { border: none !important; }
    .today-glow-badge-container { display: flex; justify-content: center; margin-top: -22px; margin-bottom: 6px; }
    .today-glow-badge {
        background-color: #ef4444; color: #ffffff !important; font-size: 0.72rem; font-weight: 800;
        letter-spacing: 0.4px; padding: 2px 14px; border-radius: 9999px;
        box-shadow: 0 0 12px rgba(239, 68, 68, 0.6); border: 1px solid rgba(255, 255, 255, 0.35);
    }

    div[data-testid="stVerticalBlockBorderWrapper"]:has(.tomorrow-card-marker) {
        border: 2px solid #f59e0b !important;
        background: #181d28 radial-gradient(circle at top, rgba(245, 158, 11, 0.12) 0%, rgba(24, 29, 40, 0) 75%) !important;
        box-shadow: 0 0 18px rgba(245, 158, 11, 0.3) !important;
        border-radius: 14px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.tomorrow-card-marker) > div { border: none !important; }
    .tomorrow-glow-badge-container { display: flex; justify-content: center; margin-top: -22px; margin-bottom: 6px; }
    .tomorrow-glow-badge {
        background-color: #f59e0b; color: #ffffff !important; font-size: 0.72rem; font-weight: 800;
        letter-spacing: 0.4px; padding: 2px 14px; border-radius: 9999px;
        box-shadow: 0 0 10px rgba(245, 158, 11, 0.5); border: 1px solid rgba(255, 255, 255, 0.35);
    }

    /* Moderne Dark-Mode Turnierkarte */
    .t-header {
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        gap: 12px;
        margin-bottom: 8px;
    }
    .t-header-left {
        display: flex;
        align-items: center;
        gap: 12px;
        min-width: 0;
        flex: 1 1 auto;
    }
    .t-logo {
        width: 46px;
        height: 46px;
        border-radius: 10px;
        object-fit: cover;
        flex-shrink: 0;
        border: 1px solid rgba(255, 255, 255, 0.12);
        background: #ffffff;
    }
    .t-title-wrap {
        min-width: 0;
        flex: 1 1 auto;
    }
    .t-title {
        font-size: 1.04rem;
        font-weight: 700;
        color: #f8fafc;
        line-height: 1.25;
        word-break: break-word;
    }
    .t-meta-line {
        font-size: 0.8rem;
        color: #94a3b8;
        margin-top: 3px;
        display: flex;
        flex-wrap: wrap;
        gap: 4px 10px;
        align-items: center;
    }
    .t-link-btn {
        flex-shrink: 0;
        font-size: 0.76rem;
        font-weight: 700;
        color: #cbd5e1 !important;
        background: rgba(255, 255, 255, 0.05);
        border: 1px solid rgba(255, 255, 255, 0.12);
        padding: 5px 10px;
        border-radius: 8px;
        text-decoration: none !important;
        white-space: nowrap;
        transition: all 0.15s ease;
    }
    .t-link-btn:hover {
        background: rgba(56, 189, 248, 0.15);
        border-color: rgba(56, 189, 248, 0.45);
        color: #38bdf8 !important;
    }
    .t-deadline-pill {
        font-size: 0.73rem;
        font-weight: 700;
        padding: 2px 8px;
        border-radius: 9999px;
        background: rgba(245, 158, 11, 0.14);
        color: #fbbf24;
        border: 1px solid rgba(245, 158, 11, 0.35);
        display: inline-flex;
        align-items: center;
        gap: 4px;
        margin-bottom: 6px;
    }
    .t-deadline-pill.urgent {
        background: rgba(239, 68, 68, 0.18);
        color: #fca5a5;
        border-color: rgba(239, 68, 68, 0.45);
    }

    /* Dark-Mode Disziplin-Karten (nur für gemeldete / relevante Disziplinen) */
    .disc-highlight-grid {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        margin-top: 8px;
        margin-bottom: 6px;
    }
    .disc-card-dark {
        flex: 1 1 160px;
        border-radius: 10px;
        padding: 9px 12px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        gap: 4px;
        box-sizing: border-box;
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid rgba(255, 255, 255, 0.1);
    }
    .disc-card-dark.is-reg {
        background: rgba(34, 197, 94, 0.11);
        border: 1.5px solid rgba(34, 197, 94, 0.55);
    }
    .disc-card-dark.is-double-booking {
        background: rgba(239, 68, 68, 0.13);
        border: 1.5px solid rgba(239, 68, 68, 0.65);
    }
    .disc-card-dark.is-vacation {
        background: rgba(59, 130, 246, 0.1);
        border: 1px dashed rgba(59, 130, 246, 0.55);
    }
    .disc-card-dark.is-conflict {
        background: rgba(148, 163, 184, 0.08);
        border: 1px solid rgba(148, 163, 184, 0.28);
    }
    .disc-card-dark.is-gold { border-color: #f59e0b !important; background: rgba(245, 158, 11, 0.12) !important; }
    .disc-card-dark.is-silver { border-color: #94a3b8 !important; background: rgba(148, 163, 184, 0.12) !important; }
    .disc-card-dark.is-bronze { border-color: #ea580c !important; background: rgba(234, 88, 12, 0.12) !important; }

    .disc-top-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 6px;
    }
    .disc-name {
        font-size: 0.78rem;
        font-weight: 800;
        text-transform: uppercase;
        letter-spacing: 0.4px;
        color: #f8fafc;
    }
    .disc-day-chip {
        font-size: 0.7rem;
        font-weight: 700;
        padding: 1px 6px;
        border-radius: 4px;
        background: rgba(255, 255, 255, 0.08);
        color: #cbd5e1;
    }
    .disc-status-txt {
        font-size: 0.8rem;
        color: #cbd5e1;
        line-height: 1.3;
        word-break: break-word;
    }
    .disc-status-txt a {
        color: #4ade80;
        text-decoration: underline;
        font-weight: 600;
    }
    .disc-result-badge {
        display: inline-block;
        font-size: 0.72rem;
        font-weight: 700;
        padding: 2px 7px;
        border-radius: 5px;
        margin-top: 2px;
        width: fit-content;
        background: rgba(255, 255, 255, 0.08);
        color: #fde68a;
        border: 1px solid rgba(251, 191, 36, 0.35);
    }

    /* Kompakte Einzeiler-Chips für offene Disziplinen */
    .disc-open-row {
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        align-items: center;
        margin-top: 6px;
    }
    .disc-open-label {
        font-size: 0.73rem;
        color: #64748b;
        font-weight: 600;
    }
    .disc-open-chip {
        font-size: 0.73rem;
        color: #94a3b8;
        background: rgba(255, 255, 255, 0.03);
        border: 1px dashed rgba(255, 255, 255, 0.14);
        padding: 2px 8px;
        border-radius: 6px;
    }

    /* Gegnerscouting */
    .scouting-team-card {
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 8px;
        padding: 8px 10px;
        margin-bottom: 7px;
        width: 100%;
        box-sizing: border-box;
    }
    .scouting-team-header {
        display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap;
        gap: 6px; padding-bottom: 5px; margin-bottom: 5px; border-bottom: 1px solid rgba(255, 255, 255, 0.07);
    }
    .scouting-player-row {
        display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 3px 0;
    }
    .scouting-player-info { min-width: 0; flex: 1 1 auto; }
    .scouting-player-stats { display: flex; gap: 5px; flex-shrink: 0; align-items: center; }
    .scouting-stat-pill {
        font-size: 0.72rem; padding: 2px 6px; border-radius: 4px; white-space: nowrap;
        background: rgba(255, 255, 255, 0.05); border: 1px solid rgba(255, 255, 255, 0.1); color: #cbd5e1;
    }
    .opp-link:hover { text-decoration: underline !important; color: #38bdf8 !important; }
    .opp-h2h-badge:hover { filter: brightness(1.2); border-color: rgba(56, 189, 248, 0.5) !important; }
    </style>
    """,
    unsafe_allow_html=True
)

if 'logged_in_user' not in st.session_state:
    st.session_state['logged_in_user'] = None
if 'active_profile' not in st.session_state:
    st.session_state['active_profile'] = 'marco'

profile_keys = list(PROFILES.keys())
profile_labels = {k: f"👤 {v['display_name']}" for k, v in PROFILES.items()}

# --- KOMPAKTE KOPFZEILE (Profil + Login Popover) ---
col_profile, col_spacer, col_login = st.columns([2.0, 3.2, 1.5])
with col_profile:
    st.markdown('<div class="top-nav-marker"></div>', unsafe_allow_html=True)
    selected_prof = st.selectbox(
        "Spielerprofil",
        options=profile_keys,
        index=profile_keys.index(st.session_state['active_profile']),
        format_func=lambda k: profile_labels[k],
        label_visibility="collapsed",
        key="profile_switcher"
    )
    if selected_prof != st.session_state['active_profile']:
        st.session_state['active_profile'] = selected_prof
        st.rerun()

with col_login:
    logged_user = st.session_state['logged_in_user']
    if logged_user:
        logged_name = PROFILES[logged_user]["display_name"].split()[0]
        if st.button(f"🔓 {logged_name} (Logout)", key="logout_btn", use_container_width=True):
            st.session_state['logged_in_user'] = None
            st.rerun()
    else:
        with st.popover("🔐 Login", use_container_width=True):
            admin_password = st.text_input("Passwort", type="password", placeholder="Passwort eingeben", key="secret_login")
            login_clicked = st.button("Anmelden", key="login_submit_btn", use_container_width=True)

            entered_pwd = admin_password.strip().lower() if admin_password else ""
            marco_pwd = str(st.secrets.get("admin_password", "marco2026")).strip().lower()
            pascal_pwd = str(st.secrets.get("pascal_password", "pascal2026")).strip().lower()

            valid_marco = {marco_pwd, "marco123", "marco2026"}
            valid_pascal = {pascal_pwd, "pascal2026"}

            if (login_clicked or admin_password) and entered_pwd:
                if entered_pwd in valid_pascal and entered_pwd not in valid_marco:
                    st.session_state['logged_in_user'] = "pascal"
                    st.session_state['active_profile'] = "pascal"
                    st.rerun()
                elif entered_pwd in valid_marco:
                    st.session_state['logged_in_user'] = "marco"
                    st.session_state['active_profile'] = "marco"
                    st.rerun()
                elif entered_pwd in valid_pascal:
                    st.session_state['logged_in_user'] = "pascal"
                    st.session_state['active_profile'] = "pascal"
                    st.rerun()
                elif login_clicked:
                    st.error("Falsches Passwort!")

active_profile = st.session_state['active_profile']
active_cfg = PROFILES[active_profile]
ACTIVE_OVERLAY_FILE = active_cfg["overlay_file"]
ACTIVE_OPPONENTS_FILE = active_cfg["opponents_file"]
ACTIVE_VACATIONS_FILE = active_cfg["vacations_file"]
ACTIVE_LAST_UPDATE_FILE = active_cfg["last_update_file"]
ACTIVE_PARTNERS_HD = active_cfg["partners_hd"]
ACTIVE_PARTNERS_MX = active_cfg["partners_mx"]
ACTIVE_ENABLE_GCAL = active_cfg["enable_gcal"]

IS_ADMIN = (st.session_state['logged_in_user'] == active_profile)

st.markdown("## 🏸 Badminton Turniere")

if st.session_state['logged_in_user'] and not IS_ADMIN:
    logged_disp = PROFILES[st.session_state['logged_in_user']]['display_name']
    st.info(f"👀 Angemeldet als **{logged_disp}** • Ansicht: **{active_cfg['display_name']}** (Nur-Lese-Modus).")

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

last_retrieved_str = get_last_update_str(ACTIVE_LAST_UPDATE_FILE, BASE_DB_FILE, active_profile)


def get_tournament_day_options(start_date_obj, end_date_obj):
    weekday_names = {0: "Montag", 1: "Dienstag", 2: "Mittwoch", 3: "Donnerstag", 4: "Freitag", 5: "Samstag", 6: "Sonntag"}
    options = ["-- Tag wählen --", "Disziplin findet nicht statt"]
    if pd.isnull(start_date_obj) or pd.isnull(end_date_obj):
        return options
    num_days = max(0, (end_date_obj - start_date_obj).days + 1)
    for i in range(min(num_days, 14)):
        current_date = start_date_obj + datetime.timedelta(days=i)
        day_name = weekday_names[current_date.weekday()]
        options.append(f"{day_name}, {current_date.strftime('%d.%m.')}")
    return options


def get_date_for_weekday(day_selection, start_date_obj, end_date_obj):
    if not day_selection or day_selection in ["-- Tag wählen --", "Keine Angabe", "Disziplin findet nicht statt", ""]:
        return None
    if pd.isnull(start_date_obj) or pd.isnull(end_date_obj):
        return None
    weekday_names = {0: "Montag", 1: "Dienstag", 2: "Mittwoch", 3: "Donnerstag", 4: "Freitag", 5: "Samstag", 6: "Sonntag"}
    try:
        num_days = max(0, (end_date_obj - start_date_obj).days + 1)
        for i in range(min(num_days, 14)):
            current_date = start_date_obj + datetime.timedelta(days=i)
            day_name = weekday_names[current_date.weekday()]
            current_day_str = f"{day_name}, {current_date.strftime('%d.%m.')}"
            if day_selection == current_day_str or day_selection == day_name:
                return current_date
    except Exception:
        pass
    return None


def can_still_register(item, vacation_dates, occupied_dates):
    start_date_obj = item['Start_Date_Obj']
    end_date_obj = item['End_Date_Obj']
    if pd.isnull(start_date_obj) or pd.isnull(end_date_obj):
        return True

    disciplines = [
        ('he', item.get('day_he', ''), bool(item.get('reg_he', False)), bool(item.get('full_he', False))),
        ('hd', item.get('day_hd', ''), bool(item.get('reg_hd', False)), bool(item.get('full_hd', False))),
        ('mx', item.get('day_mx', ''), bool(item.get('reg_mx', False)), bool(item.get('full_mx', False))),
    ]

    for key, day_val, is_reg, is_full in disciplines:
        if day_val == "Disziplin findet nicht statt" or is_full or is_reg:
            continue
        if not day_val or day_val in ["-- Tag wählen --", "TBA", "Keine Angabe"]:
            return True
        dt = get_date_for_weekday(day_val, start_date_obj, end_date_obj)
        if dt:
            if dt in vacation_dates:
                continue
            has_other_conflict = any(
                c["title"] != item["title"] for c in occupied_dates.get(dt, [])
            )
            if has_other_conflict:
                continue
            return True
        else:
            return True
    return False


def format_deadline_badge(deadline_str, today):
    if not deadline_str:
        return ""
    dl_clean = deadline_str.strip()
    urgent = False
    label = f"Meldeschluss: {dl_clean}"
    try:
        m = re.match(r'^(\d{1,2})\.(\d{1,2})\.(\d{4})?$', dl_clean)
        if m:
            d, mo = int(m.group(1)), int(m.group(2))
            yr = int(m.group(3)) if m.group(3) else today.year
            dl_date = datetime.date(yr, mo, d)
            diff = (dl_date - today).days
            if diff == 0:
                label = "Meldeschluss heute!"
                urgent = True
            elif diff == 1:
                label = "Meldeschluss morgen!"
                urgent = True
            elif 1 < diff <= 5:
                label = f"Meldeschluss in {diff} Tagen ({dl_clean})"
                urgent = True
    except Exception:
        pass
    cls = "t-deadline-pill urgent" if urgent else "t-deadline-pill"
    return f'<div class="{cls}">⏰ {html.escape(label)}</div>'


def render_next_tournament_spotlight(df_upcoming, today, partners_hd, partners_mx):
    df_reg_up = df_upcoming[df_upcoming['registered'] == True]
    if df_reg_up.empty:
        return

    item = df_reg_up.iloc[0]
    s_dt = item.get('Start_Date_Obj')
    e_dt = item.get('End_Date_Obj')
    if pd.isnull(s_dt):
        return

    is_today = bool(s_dt and e_dt and s_dt <= today <= e_dt)
    days_left = (s_dt - today).days

    if is_today:
        pill_cls = "spotlight-pill is-today"
        pill_txt = "🔴 Heute Spieltag"
    elif days_left == 1:
        pill_cls = "spotlight-pill is-tomorrow"
        pill_txt = "🟠 Morgen Spieltag"
    else:
        pill_cls = "spotlight-pill"
        pill_txt = f"⏭️ Nächstes Turnier in {days_left} Tagen"

    title_esc = html.escape(str(item.get('title', '')))
    city_esc = html.escape(str(item.get('city', '')))
    dist = item.get('distance')
    dist_txt = f" · {dist} km" if dist is not None else ""
    date_txt = s_dt.strftime("%d.%m.%Y") if s_dt == e_dt or pd.isnull(e_dt) else f"{s_dt.strftime('%d.%m.')}–{e_dt.strftime('%d.%m.%Y')}"
    link_url = html.escape(str(item.get('link', '#')))

    discs = []
    if item.get('reg_he'):
        d = f" ({item.get('day_he')})" if item.get('day_he') else ""
        discs.append(f"👤 Einzel{html.escape(d)}")
    if item.get('reg_hd'):
        p = item.get('partner_hd', '').strip()
        p_txt = f" mit <b>{html.escape(p)}</b>" if p else ""
        d = f" · {html.escape(item.get('day_hd'))}" if item.get('day_hd') else ""
        discs.append(f"👥 Doppel{p_txt}{d}")
    if item.get('reg_mx'):
        p = item.get('partner_mx', '').strip()
        p_txt = f" mit <b>{html.escape(p)}</b>" if p else ""
        d = f" · {html.escape(item.get('day_mx'))}" if item.get('day_mx') else ""
        discs.append(f"👥 Mixed{p_txt}{d}")

    discs_line = " &nbsp;|&nbsp; ".join(discs) if discs else "Gemeldet"
    next_opp = item.get('next_opponent', '').strip()
    opp_line = f"<div style='font-size:0.82rem; color:#86efac; margin-top:5px;'>⚔️ <b>Nächstes Spiel:</b> {html.escape(next_opp)}</div>" if next_opp else ""

    spotlight_html = f"""
    <div class="spotlight-card">
        <div class="spotlight-top">
            <span class="{pill_cls}">{pill_txt}</span>
            <a href="{link_url}" target="_blank" class="t-link-btn">Turnierseite ↗</a>
        </div>
        <div style="font-size:1.08rem; font-weight:800; color:#f8fafc; line-height:1.25;">{title_esc}</div>
        <div style="font-size:0.82rem; color:#cbd5e1; margin-top:4px;">📅 {date_txt} &nbsp;·&nbsp; 📍 {city_esc}{dist_txt}</div>
        <div style="font-size:0.83rem; color:#e2e8f0; margin-top:6px;">{discs_line}</div>
        {opp_line}
    </div>
    """
    st.markdown(clean_html(spotlight_html), unsafe_allow_html=True)


def render_styled_tournament_card(item, occupied_dates, vacation_dates, vacation_notes, today, partners_hd, partners_mx, is_past=False):
    raw_city = str(item.get('city', 'Unbekannt'))
    city = html.escape(raw_city)
    dist = item.get('distance')
    dist_str = f" ({dist} km)" if dist is not None else ""

    org_str = str(item.get('organizer', 'Unbekannt'))
    if org_str.startswith("NRW - "):
        org_str = org_str[len("NRW - "):].strip()
    org_str = html.escape(org_str)

    start_str = item.get('start_date')
    end_str = item.get('end_date')
    if start_str and end_str:
        if start_str == end_str:
            date_range_str = html.escape(start_str)
        else:
            try:
                s_parts = start_str.split('.')
                e_parts = end_str.split('.')
                if len(s_parts) == 3 and len(e_parts) == 3 and s_parts[2] == e_parts[2]:
                    date_range_str = f"{s_parts[0]}.{s_parts[1]}.–{e_parts[0]}.{e_parts[1]}.{e_parts[2]}"
                else:
                    date_range_str = f"{start_str} – {end_str}"
            except Exception:
                date_range_str = f"{start_str} – {end_str}"
            date_range_str = html.escape(date_range_str)
    else:
        date_range_str = "Datum unbekannt"

    logo_to_show = item.get('logo_url') or ""
    if not logo_to_show or "no-photo" in logo_to_show:
        logo_to_show = DEFAULT_LOGO

    title_esc = html.escape(str(item.get('title', '')))
    past_tag = " <span style='font-size:0.78rem; color:#64748b; font-weight:500;'>(Beendet)</span>" if is_past else ""
    link_url = html.escape(str(item.get('link', '#')))

    header_html = f"""
    <div class="t-header">
        <div class="t-header-left">
            <img src="{html.escape(logo_to_show)}" class="t-logo" alt="Logo" />
            <div class="t-title-wrap">
                <div class="t-title">{title_esc}{past_tag}</div>
                <div class="t-meta-line">
                    <span>📅 {date_range_str}</span>
                    <span>📍 {city}{dist_str}</span>
                    <span>🛡️ {org_str}</span>
                </div>
            </div>
        </div>
        <a href="{link_url}" target="_blank" class="t-link-btn">Turnierseite ↗</a>
    </div>
    """

    deadline_html = "" if is_past else format_deadline_badge(item.get('deadline', '').strip(), today)

    start_date_obj = item['Start_Date_Obj']
    end_date_obj = item['End_Date_Obj']

    def short_day(day_val):
        if not day_val or day_val in ["-- Tag wählen --", "TBA"]:
            return "TBA"
        if day_val == "Disziplin findet nicht statt":
            return ""
        dt = get_date_for_weekday(day_val, start_date_obj, end_date_obj)
        if dt:
            w_short = {0: "Mo", 1: "Di", 2: "Mi", 3: "Do", 4: "Fr", 5: "Sa", 6: "So"}[dt.weekday()]
            return f"{w_short}, {dt.strftime('%d.%m.')}"
        return html.escape(str(day_val).split(",")[0].strip())

    # Disziplinen auswerten: Highlight-Karten vs. kompakte Einzeiler
    disc_specs = [
        ("he", "👤 Einzel", item.get('day_he', ''), bool(item.get('reg_he', False)), bool(item.get('full_he', False)), "", item.get('placement_he', '').strip(), item.get('field_he', '').strip()),
        ("hd", "👥 Doppel", item.get('day_hd', ''), bool(item.get('reg_hd', False)), bool(item.get('full_hd', False)), item.get('partner_hd', '').strip(), item.get('placement_hd', '').strip(), item.get('field_hd', '').strip()),
        ("mx", "👥 Mixed", item.get('day_mx', ''), bool(item.get('reg_mx', False)), bool(item.get('full_mx', False)), item.get('partner_mx', '').strip(), item.get('placement_mx', '').strip(), item.get('field_mx', '').strip()),
    ]

    highlight_cards = []
    open_chips = []

    for d_key, d_label, d_day, is_reg, is_full, partner, placement, field in disc_specs:
        if d_day == "Disziplin findet nicht statt":
            continue

        day_txt = short_day(d_day)
        dt = get_date_for_weekday(d_day, start_date_obj, end_date_obj)
        is_vac = bool(dt and dt in vacation_dates)
        other_regs = [c for c in occupied_dates.get(dt, []) if c["title"] != item.get('title')] if dt else []
        has_placement = bool(placement and placement != "-- Keine Angabe --")

        # Status-Logik
        card_cls = ""
        status_html = ""
        is_highlight = is_reg or is_full or is_vac or bool(other_regs) or has_placement

        if is_highlight:
            if is_reg:
                card_cls = "is-reg"
                if d_key == "he":
                    status_html = "Gemeldet"
                elif partner:
                    p_dict = partners_hd if d_key == "hd" else partners_mx
                    p_esc = html.escape(partner)
                    if partner in p_dict and p_dict[partner]:
                        status_html = f"Mit <a href='{p_dict[partner]}' target='_blank'>{p_esc}</a>"
                    else:
                        status_html = f"Mit {p_esc}"
                else:
                    status_html = "Gemeldet (ohne Partner)"

                if is_full:
                    status_html += " · Feld voll"

                if other_regs:
                    c = other_regs[0]
                    p_suf = f" mit {html.escape(c['partner'])}" if c['partner'] else ""
                    status_html = f"⚠️ Terminkonflikt: {html.escape(c['disc'])} in {html.escape(c['city'])}{p_suf}"
                    card_cls = "is-double-booking"
            elif is_vac:
                vac_note = vacation_notes.get(dt, "")
                status_html = f"🏖️ Urlaub: {html.escape(vac_note)}" if vac_note else "🏖️ Urlaub"
                card_cls = "is-vacation"
            elif is_full:
                status_html = "🔒 Feld voll"
                card_cls = "is-conflict"
            elif other_regs:
                c = other_regs[0]
                p_suf = f" mit {html.escape(c['partner'])}" if c['partner'] else ""
                status_html = f"Parallel: {html.escape(c['disc'])} in {html.escape(c['city'])}{p_suf}"
                card_cls = "is-conflict"
            else:
                status_html = "Nicht gemeldet"

            # Medaillen-Styling
            res_badge_html = ""
            if has_placement:
                p_low = placement.lower()
                if "1." in placement or "gold" in p_low:
                    card_cls += " is-gold"
                elif "2." in placement or "silber" in p_low:
                    card_cls += " is-silver"
                elif "3." in placement or "bronze" in p_low:
                    card_cls += " is-bronze"
                f_str = f" ({html.escape(field)})" if field and field != "-- Feld wählen --" else ""
                res_badge_html = f'<div class="disc-result-badge">🏆 {html.escape(placement)}{f_str}</div>'

            day_chip = f'<span class="disc-day-chip">{day_txt}</span>' if day_txt else ""
            highlight_cards.append(f"""
            <div class="disc-card-dark {card_cls}">
                <div class="disc-top-row">
                    <span class="disc-name">{d_label}</span>
                    {day_chip}
                </div>
                <div class="disc-status-txt">{status_html}</div>
                {res_badge_html}
            </div>
            """)
        else:
            day_suffix = f" ({day_txt})" if day_txt and day_txt != "TBA" else ""
            open_chips.append(f'<span class="disc-open-chip">{d_label}{day_suffix}</span>')

    disciplines_html = ""
    if highlight_cards:
        disciplines_html += f'<div class="disc-highlight-grid">{"".join(highlight_cards)}</div>'
    if open_chips and not is_past:
        disciplines_html += f'<div class="disc-open-row"><span class="disc-open-label">Offen:</span>{"".join(open_chips)}</div>'

    notes_val = item.get('notes', '').strip()
    notes_html = f"""
    <div style="background: rgba(234, 179, 8, 0.1); border-left: 3px solid #eab308; padding: 6px 10px; border-radius: 6px; font-size: 0.8rem; color: #fde68a; margin-top: 8px;">
        <strong>🚗 Notiz:</strong> {html.escape(notes_val)}
    </div>
    """ if notes_val else ""

    next_opp = item.get('next_opponent', '').strip()
    last_res = item.get('last_match_result', '').strip()
    match_info_html = ""
    if next_opp:
        match_info_html += f"""
        <div style="background: rgba(34, 197, 94, 0.1); border-left: 3px solid #22c55e; padding: 6px 10px; border-radius: 6px; font-size: 0.82rem; color: #86efac; margin-top: 6px;">
            <strong>⚔️ Nächstes Spiel:</strong> {html.escape(next_opp)}
        </div>
        """
    if last_res:
        match_info_html += f"""
        <div style="background: rgba(148, 163, 184, 0.08); border-left: 3px solid #64748b; padding: 6px 10px; border-radius: 6px; font-size: 0.82rem; color: #cbd5e1; margin-top: 6px;">
            <strong>📊 Letztes Spiel:</strong> {html.escape(last_res)}
        </div>
        """

    # --- GEGNER-SCOUTING ---
    analysis = item.get('field_analysis', {})
    scouting_html = ""
    if isinstance(analysis, dict) and analysis.get("event_name"):
        ev_name = html.escape(str(analysis.get('event_name', '')))
        t_count = analysis.get("teams_count", len(analysis.get("teams", [])))
        teams = analysis.get("teams", [])

        team_cards = []
        for team_idx, t in enumerate(teams):
            d_badge = str(t.get('danger_badge') or "⚪ Unbekannt")
            is_mine = bool(t.get('is_my_team', False))

            danger_color = "#94a3b8"
            if is_mine: danger_color = "#38bdf8"
            elif "👑" in d_badge: danger_color = "#fbbf24"
            elif "🔴" in d_badge: danger_color = "#f87171"
            elif "🟢" in d_badge: danger_color = "#4ade80"
            elif "🟡" in d_badge: danger_color = "#fde047"

            seed_val = str(t.get('seed', '')).strip()
            seed_disp = f"Setzplatz [{html.escape(seed_val)}]" if seed_val else "Ungesetzt"
            p_list = t.get("players_info", [])

            if is_mine:
                bg_color = "rgba(56, 189, 248, 0.09)"
                border_accent = "border-left: 3px solid #38bdf8;"
            else:
                bg_color = "rgba(255, 255, 255, 0.025)" if team_idx % 2 == 0 else "rgba(255, 255, 255, 0.045)"
                border_accent = ""

            player_rows_html = []
            for p in p_list:
                p_name = html.escape(str(p.get("name", "Unbekannt")))
                p_url = p.get("profile_url", "")
                is_me = p.get("is_me", False)
                me_badge = ' <span style="font-size:0.65rem; background:#0284c7; color:#fff; padding:1px 4px; border-radius:3px; margin-left:3px;">DU</span>' if is_me else ''
                name_disp = f"<a href='{p_url}' target='_blank' class='opp-link' style='color:#f8fafc; font-weight:700; text-decoration:none;'>{p_name}</a>{me_badge}" if p_url else f"<span style='color:#f8fafc; font-weight:700;'>{p_name}</span>{me_badge}"

                club_txt = html.escape(str(p.get("club", "-")))
                c_url = p.get("club_url", "")
                club_disp = f"<a href='{c_url}' target='_blank' style='color:#94a3b8; text-decoration:none;'>{club_txt}</a>" if c_url else f"{club_txt}"

                rec_disp = html.escape(str(p.get("record", "0:0")))
                rec_pill = f"<a href='{p_url}' target='_blank' class='scouting-stat-pill opp-h2h-badge' style='text-decoration:none;' title='Karriere-Bilanz öffnen'>{rec_disp}</a>" if p_url else f"<span class='scouting-stat-pill'>{rec_disp}</span>"

                h2h_str = str(p.get("h2h_str", "-")).strip()
                h2h_link = p.get("h2h_link", "")
                if h2h_link:
                    if h2h_str != "-":
                        h2h_pill = f"<a href='{h2h_link}' target='_blank' class='scouting-stat-pill opp-h2h-badge' style='color:#38bdf8; border-color:rgba(56,189,248,0.35); font-weight:700; text-decoration:none;' title='Direkten Vergleich öffnen'>H2H {html.escape(h2h_str)} ↗</a>"
                    else:
                        h2h_pill = f"<a href='{h2h_link}' target='_blank' class='scouting-stat-pill opp-h2h-badge' style='color:#94a3b8; text-decoration:none;' title='Direkten Vergleich prüfen'>H2H ↗</a>"
                else:
                    h2h_pill = f"<span class='scouting-stat-pill' style='color:#e2e8f0; font-weight:700;'>H2H {html.escape(h2h_str)}</span>" if h2h_str != "-" else "<span class='scouting-stat-pill' style='color:#64748b;'>H2H -</span>"

                player_rows_html.append(f"""
                <div class="scouting-player-row">
                    <div class="scouting-player-info">
                        <div style="font-size: 0.82rem; line-height: 1.25; word-break: break-word;">{name_disp}</div>
                        <div style="font-size: 0.72rem; color: #94a3b8; line-height: 1.2; word-break: break-word;">{club_disp}</div>
                    </div>
                    <div class="scouting-player-stats">
                        {rec_pill}
                        {h2h_pill}
                    </div>
                </div>
                """)

            team_cards.append(f"""
            <div class="scouting-team-card" style="background: {bg_color}; {border_accent}">
                <div class="scouting-team-header">
                    <span style="font-size: 0.72rem; font-weight: 700; color: #94a3b8;">{seed_disp}</span>
                    <span style="font-size: 0.78rem; font-weight: 700; color: {danger_color};">{html.escape(d_badge)}</span>
                </div>
                {''.join(player_rows_html)}
            </div>
            """)

        teams_content = "".join(team_cards) if team_cards else "<div style='padding:8px; color:#64748b; font-size:0.82rem;'>Keine Teams erfasst</div>"

        scouting_html = f"""
        <details style="background: rgba(255,255,255,0.025); border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 8px; margin-top: 8px; padding: 7px 10px; cursor: pointer;">
            <summary style="font-size: 0.83rem; font-weight: 700; color: #cbd5e1; outline: none; display: flex; justify-content: space-between; align-items: center; user-select: none;">
                <span>⚔️ Gegner-Scouting: {ev_name} ({t_count} Teams)</span>
                <span style="font-size: 0.83rem; color: #94a3b8; flex-shrink: 0; margin-left: 8px;">▾</span>
            </summary>
            <div style="margin-top: 8px; padding-top: 8px; border-top: 1px solid rgba(255, 255, 255, 0.08);">
                {teams_content}
            </div>
        </details>
        """

    html_out = f"""
    <div class="card-inner-container">
        {header_html}
        {deadline_html}
        {disciplines_html}
        {notes_html}
        {match_info_html}
        {scouting_html}
    </div>
    """
    st.markdown(clean_html(html_out), unsafe_allow_html=True)


# --- HILFSFUNKTION: ECHTE GESPIELTE TURNIERE ---
def get_played_tournaments(df, today):
    def is_played_row(row):
        is_reg = bool(row.get('registered', False))
        has_result = bool(
            (row.get('placement_he') and row.get('placement_he') != "-- Keine Angabe --") or
            (row.get('placement_hd') and row.get('placement_hd') != "-- Keine Angabe --") or
            (row.get('placement_mx') and row.get('placement_mx') != "-- Keine Angabe --") or
            (row.get('placement') and row.get('placement') != "-- Keine Angabe --") or
            row.get('result')
        )
        is_past = row.get('End_Date_Obj') and row.get('End_Date_Obj') < today
        return is_reg and (is_past or has_result)

    played_mask = df.apply(is_played_row, axis=1)
    df_played = df[played_mask].copy()
    if not df_played.empty:
        df_played = df_played.drop_duplicates(subset=['id'])
    return df_played


# --- ANALYSE KPI KACHELN ---
def render_analysis_kpis(df, today, opp_history):
    df_played = get_played_tournaments(df, today)

    golds = silvers = bronzes = 0
    disc_counts = {"Einzel": 0, "Doppel": 0, "Mixed": 0}
    total_km = 0

    for _, row in df_played.iterrows():
        d = row.get('distance')
        if pd.notnull(d):
            try:
                total_km += int(d) * 2
            except Exception:
                pass

        if row.get('reg_he') or (row.get('placement_he') and row.get('placement_he') != "-- Keine Angabe --"):
            disc_counts["Einzel"] += 1
        if row.get('reg_hd') or (row.get('placement_hd') and row.get('placement_hd') != "-- Keine Angabe --"):
            disc_counts["Doppel"] += 1
        if row.get('reg_mx') or (row.get('placement_mx') and row.get('placement_mx') != "-- Keine Angabe --"):
            disc_counts["Mixed"] += 1

        for p_col in ['placement_he', 'placement_hd', 'placement_mx']:
            p = str(row.get(p_col, '')).lower()
            if "1." in p or "gold" in p: golds += 1
            elif "2." in p or "silber" in p: silvers += 1
            elif "3." in p or "bronze" in p: bronzes += 1

    total_medals = golds + silvers + bronzes

    total_w = total_l = 0
    for matches in opp_history.values():
        w = sum(1 for m in matches if m.get("won"))
        total_w += w
        total_l += len(matches) - w
    total_matches = total_w + total_l
    win_pct = f"{int(round((total_w / total_matches) * 100))}%" if total_matches > 0 else "-"

    top_disc = max(disc_counts.items(), key=lambda x: x[1])
    top_disc_val = top_disc[0] if top_disc[1] > 0 else "-"
    top_disc_sub = f"{top_disc[1]} Teilnahmen" if top_disc[1] > 0 else "Noch keine Daten"

    kpi_html = f"""
    <div class="kpi-grid">
        <div class="kpi-tile">
            <div class="kpi-label">🏆 Medaillen</div>
            <div class="kpi-value">{total_medals}</div>
            <div class="kpi-sub">🥇 {golds} &nbsp;🥈 {silvers} &nbsp;🥉 {bronzes}</div>
        </div>
        <div class="kpi-tile">
            <div class="kpi-label">📈 Siegquote (H2H)</div>
            <div class="kpi-value">{win_pct}</div>
            <div class="kpi-sub">{total_w} Siege / {total_l} Niederlagen</div>
        </div>
        <div class="kpi-tile">
            <div class="kpi-label">🚗 Saison-Strecke</div>
            <div class="kpi-value">{total_km:,} km</div>
            <div class="kpi-sub">Hin & Rück ({len(df_played)} Turniere)</div>
        </div>
        <div class="kpi-tile">
            <div class="kpi-label">🎯 Top-Disziplin</div>
            <div class="kpi-value">{top_disc_val}</div>
            <div class="kpi-sub">{top_disc_sub}</div>
        </div>
    </div>
    """.replace(",", ".")
    st.markdown(clean_html(kpi_html), unsafe_allow_html=True)


# --- INTERAKTIVE FORMKURVE ---
def render_season_chart(df, today):
    df_played = get_played_tournaments(df, today)
    total_played = len(df_played)

    records = []
    for _, row in df_played.iterrows():
        s_date = row.get('Start_Date_Obj')
        if pd.isnull(s_date):
            continue
        title = row.get('title', 'Turnier')
        city = row.get('city', '')

        for d_key, d_label, p_field in [('he', 'Einzel', ''), ('hd', 'Doppel', 'partner_hd'), ('mx', 'Mixed', 'partner_mx')]:
            p_val = row.get(f'placement_{d_key}', '').strip()
            f_val = row.get(f'field_{d_key}', '').strip()
            if p_val and p_val != "-- Keine Angabe --":
                records.append({
                    "date": s_date, "title": title, "city": city,
                    "disc": d_label, "placement": p_val,
                    "field": f_val if f_val != "-- Feld wählen --" else "",
                    "partner": row.get(p_field, '').strip() if p_field else ""
                })

    if not records:
        st.info("Noch keine Ergebnisse im Saisontagebuch eingetragen.")
        return

    df_chart = pd.DataFrame(records).sort_values(by="date", ascending=True)

    def normalize_placement_for_axis(p):
        p_lower = p.lower()
        if "1." in p or "gold" in p_lower: return "🥇 1. Platz"
        if "2." in p or "silber" in p_lower: return "🥈 2. Platz"
        if "3." in p or "bronze" in p_lower: return "🥉 3. Platz"
        if "4." in p: return "🏅 4. Platz"
        if any(k in p_lower for k in ["5.", "6.", "7.", "8.", "viertel", "vf", "5–8", "5-8", "5 bis 8"]): return "Platz 5 bis 8 / VF"
        if any(k in p_lower for k in ["9.", "10.", "11.", "12.", "13.", "14.", "15.", "16.", "achtel", "9–16", "9-16", "9 bis 16"]): return "Platz 9 bis 16"
        return "Vorrunde"

    df_chart["axis_placement"] = df_chart["placement"].apply(normalize_placement_for_axis)

    gold_cnt = sum(1 for p in df_chart["placement"] if "1." in p or "Gold" in p)
    silver_cnt = sum(1 for p in df_chart["placement"] if "2." in p or "Silber" in p)
    bronze_cnt = sum(1 for p in df_chart["placement"] if "3." in p or "Bronze" in p)

    y_categories = ["Vorrunde", "Platz 9 bis 16", "Platz 5 bis 8 / VF", "🏅 4. Platz", "🥉 3. Platz", "🥈 2. Platz", "🥇 1. Platz"]
    for p in df_chart["axis_placement"].unique():
        if p not in y_categories:
            y_categories.insert(0, p)

    colors = {"Einzel": "#22d3ee", "Doppel": "#4ade80", "Mixed": "#c084fc"}
    fig = go.Figure()

    for disc_name in ["Einzel", "Doppel", "Mixed"]:
        disc_data = df_chart[df_chart["disc"] == disc_name]
        if disc_data.empty:
            continue
        hover_texts = []
        for _, r in disc_data.iterrows():
            field_str = f" • {r['field']}" if r['field'] else ""
            partner_str = f"<br>👥 Partner: <b>{r['partner']}</b>" if r['partner'] else ""
            hover_texts.append(
                f"<span style='font-size:12px; font-weight:700; color:{colors[disc_name]};'>{disc_name} • {r['placement']}</span>"
                f"<span style='color:#94a3b8;'>{field_str}</span><br>"
                f"<span style='font-size:11px; color:#f8fafc;'>🏸 {r['title']} ({r['city']})</span><br>"
                f"<span style='font-size:10px; color:#64748b;'>📅 {r['date'].strftime('%d.%m.%Y')}</span>{partner_str}"
            )

        fig.add_trace(go.Scatter(
            x=disc_data["date"], y=disc_data["axis_placement"], mode="lines+markers", name=disc_name,
            line=dict(color=colors[disc_name], width=2.5, shape="spline", smoothing=1.2),
            marker=dict(size=8.0, symbol="circle", color=colors[disc_name], line=dict(color="#12161f", width=2)),
            text=hover_texts, hoverinfo="text"
        ))

    min_date, max_date = df_chart["date"].min(), df_chart["date"].max()
    y_start = min_date.year if pd.notnull(min_date) else datetime.date.today().year
    y_end = max_date.year if pd.notnull(max_date) else y_start + 1

    tickvals, ticktext = [], []
    month_labels = ["JAN", "FEB", "MÄR", "APR", "MAI", "JUN", "JUL", "AUG", "SEP", "OKT", "NOV", "DEZ"]
    for y in range(y_start, y_end + 1):
        for m in range(1, 13):
            tickvals.append(datetime.date(y, m, 1))
            ticktext.append(f"{month_labels[m-1]} '{str(y)[2:]}")

    fig.update_layout(
        height=200, margin=dict(l=5, r=5, t=5, b=5), autosize=True, showlegend=False,
        yaxis=dict(categoryorder="array", categoryarray=y_categories, gridcolor="rgba(255, 255, 255, 0.06)", zeroline=False, fixedrange=True, tickfont=dict(color="#94a3b8", size=10, family="Inter, -apple-system, sans-serif")),
        xaxis=dict(tickmode="array", tickvals=tickvals, ticktext=ticktext, gridcolor="rgba(255, 255, 255, 0.04)", zeroline=False, fixedrange=True, tickfont=dict(color="#94a3b8", size=9.5, family="Inter, -apple-system, sans-serif")),
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(bgcolor="#1e293b", bordercolor="rgba(255, 255, 255, 0.15)", font_size=12, font_family="Inter, -apple-system, sans-serif")
    )

    header_year_str = f"{y_start}" if y_start == y_end else f"{y_start}/{y_end}"
    st.markdown(
        clean_html(f"""
        <div class="zeit-header-title">
            <span>Formkurve {header_year_str}</span>
            <span style="font-size:0.75rem; color:#94a3b8; font-weight:normal; text-transform:none;">
                <span style="color:#22d3ee;">●</span> HE &nbsp;<span style="color:#4ade80;">●</span> HD &nbsp;<span style="color:#c084fc;">●</span> MX
            </span>
        </div>
        <div class="zeit-hero-number">{total_played} Turniere</div>
        <div class="zeit-hero-sub">Gespielte Turniere im Jahresverlauf</div>
        <div class="zeit-kpi-row" style="margin-bottom: 6px;">
            <span class="zeit-kpi-tag" style="border-color: #f59e0b; color: #fbbf24;">🥇 {gold_cnt}x Gold</span>
            <span class="zeit-kpi-tag" style="border-color: #94a3b8; color: #e2e8f0;">🥈 {silver_cnt}x Silber</span>
            <span class="zeit-kpi-tag" style="border-color: #ea580c; color: #fdba74;">🥉 {bronze_cnt}x Bronze</span>
        </div>
        """),
        unsafe_allow_html=True
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False, "scrollZoom": False, "doubleClick": False})


# --- AUSTRAGUNGSORTE ---
def render_city_hotspots(df, today):
    df_played = get_played_tournaments(df, today)
    total_played = len(df_played)

    city_stats = {}
    for _, row in df_played.iterrows():
        raw_city = str(row.get('city', 'Unbekannt')).strip()
        if not raw_city or raw_city == "Unbekannt":
            continue
        clean_c = re.sub(r'^\d+\s*', '', raw_city).strip()
        dist = row.get('distance')
        if clean_c not in city_stats:
            city_stats[clean_c] = {"count": 0, "dist": dist, "golds": 0, "silvers": 0, "bronzes": 0}
        city_stats[clean_c]["count"] += 1
        if dist is not None and city_stats[clean_c]["dist"] is None:
            city_stats[clean_c]["dist"] = dist

        all_p = [str(row.get(f'placement_{d}', '')) for d in ['he', 'hd', 'mx']] + [str(row.get('placement', '')), str(row.get('result', ''))]
        for p in all_p:
            p_l = p.lower()
            if "1." in p or "gold" in p_l: city_stats[clean_c]["golds"] += 1
            elif "2." in p or "silber" in p_l: city_stats[clean_c]["silvers"] += 1
            elif "3." in p or "bronze" in p_l: city_stats[clean_c]["bronzes"] += 1

    if not city_stats:
        st.info("Noch keine teilgenommenen Turniere mit Spielort erfasst.")
        return

    sorted_cities = sorted(city_stats.items(), key=lambda x: x[1]["count"], reverse=True)
    max_count = sorted_cities[0][1]["count"] if sorted_cities else 1
    bar_colors = ["#22d3ee", "#4ade80", "#f59e0b", "#c084fc", "#38bdf8", "#34d399", "#a78bfa", "#f43f5e"]

    rows_html = []
    for idx, (c_name, s) in enumerate(sorted_cities):
        color = bar_colors[idx % len(bar_colors)]
        pct = max(12, int((s["count"] / max_count) * 100))
        dist_str = f"{s['dist']} km" if s['dist'] is not None else ("Basis" if c_name == "Langenfeld" else "")
        dist_span = f'<span style="font-size:0.72rem; color:#64748b; font-weight:normal; margin-left:4px;">({dist_str})</span>' if dist_str else ""

        medals = []
        if s["golds"] > 0: medals.append(f"🥇{s['golds']}")
        if s["silvers"] > 0: medals.append(f"🥈{s['silvers']}")
        if s["bronzes"] > 0: medals.append(f"🥉{s['bronzes']}")
        medals_str = " ".join(medals)

        t_word = "Turniere" if s["count"] > 1 else "Turnier"
        count_display = f"{s['count']} {t_word}"
        if medals_str:
            count_display += f" &nbsp;<span style='font-size:0.75rem;'>• {medals_str}</span>"

        rows_html.append(f"""
        <div style="margin-bottom: 9px;">
            <div style="display:flex; justify-content:space-between; align-items:center; font-size:0.83rem; margin-bottom:3px; font-family:'Inter', sans-serif;">
                <span style="font-weight:700; color:#f8fafc;">{c_name}{dist_span}</span>
                <span style="font-weight:700; font-size:0.78rem; color:#cbd5e1;">{count_display}</span>
            </div>
            <div style="background:rgba(255, 255, 255, 0.07); border-radius:9999px; height:6px; overflow:hidden;">
                <div style="width:{pct}%; background-color:{color}; height:100%; border-radius:9999px; box-shadow:0 0 8px {color}66;"></div>
            </div>
        </div>
        """)

    card_html = f"""
    <div class="zeit-header-title"><span>Austragungsorte • Ranking</span></div>
    <div class="zeit-hero-number">{len(city_stats)} Städte</div>
    <div class="zeit-hero-sub">{total_played} gespielte Turniere in {len(city_stats)} Städten</div>
    <div style="margin-top: 10px;">{''.join(rows_html)}</div>
    """
    st.markdown(clean_html(card_html), unsafe_allow_html=True)


# --- GEGNER-BILANZ & DURCHSUCHBARE KONKURRENTEN-LISTE ---
def render_opponents_stats(opp_history, player_cfg, player_records):
    if not opp_history:
        st.info("Noch keine Gegner-Historie verfügbar.")
        return

    my_mid = player_cfg.get("member_id") or player_records.get(player_cfg["display_name"], {}).get("member_id", "")
    org_code = player_cfg.get("org_code", "E3B0DC28-EDDE-426A-9DD9-600D26DCF680")
    records_lower = {k.lower(): v for k, v in player_records.items() if isinstance(v, dict)}

    opp_stats = []
    for opp_name, matches in opp_history.items():
        wins = sum(1 for m in matches if m.get("won"))
        losses = len(matches) - wins
        total = wins + losses
        if total == 0:
            continue
        opp_stats.append({
            "name": opp_name, "wins": wins, "losses": losses,
            "total": total, "win_ratio": wins / total, "diff": wins - losses, "matches": matches
        })

    if not opp_stats:
        st.info("Keine Begegnungen im Match-Archiv gefunden.")
        return

    favs = sorted([o for o in opp_stats if o["wins"] > 0], key=lambda x: (x["wins"], x["diff"], x["win_ratio"]), reverse=True)[:5]
    nemeses = sorted([o for o in opp_stats if o["losses"] > 0], key=lambda x: (x["losses"], -x["diff"], -x["win_ratio"]), reverse=True)[:5]

    def build_list_html(items, is_fav=True, show_rank=True):
        if not items:
            return "<div style='color:#64748b; font-size:0.8rem; padding:6px 0;'>Noch keine Daten vorhanden</div>"
        rows = []
        for i, o in enumerate(items):
            if is_fav is None:
                color = "#4ade80" if o['wins'] > o['losses'] else ("#f87171" if o['losses'] > o['wins'] else "#fde047")
            else:
                color = "#4ade80" if is_fav else "#f87171"

            score_txt = f"{o['wins']}:{o['losses']}"
            raw_name = o['name']
            name_txt = html.escape(raw_name)

            rec_info = player_records.get(raw_name) or records_lower.get(raw_name.lower(), {})
            prof_url = rec_info.get("profile_url", "") or f"https://dbv.turnier.de/find/player?q={urllib.parse.quote(raw_name)}"
            opp_mid = rec_info.get("member_id", "")

            h2h_url = f"https://dbv.turnier.de/head-2-head?OrganizationCode={org_code}&T1P1MemberID={opp_mid}&T2P1MemberID={my_mid}" if (opp_mid and my_mid) else ""
            match_summary = " | ".join(f"{'S' if m.get('won') else 'N'} ({m.get('discipline', '')}): {m.get('score', '')}" for m in o.get("matches", [])[:4])
            safe_tooltip = html.escape(match_summary) if match_summary else "Direkten Vergleich auf turnier.de öffnen"

            prefix = f"{i+1}. " if show_rank else ""
            name_html = f"<a href='{prof_url}' target='_blank' class='opp-link' style='color:#f8fafc; font-weight:600; text-decoration:none;' title='Spielerprofil von {name_txt} öffnen'>{prefix}{name_txt}</a>"
            target_url = h2h_url or prof_url
            arrow = " ↗" if h2h_url else ""
            score_html = (
                f"<a href='{target_url}' target='_blank' class='opp-h2h-badge' "
                f"style='color:{color}; font-weight:700; font-size:0.82rem; background:rgba(255,255,255,0.04); "
                f"border:1px solid rgba(255,255,255,0.08); padding:2px 8px; border-radius:4px; text-decoration:none;' "
                f"title='{safe_tooltip}'>{score_txt}{arrow}</a>"
            )
            rows.append(f"""
            <div style="display:flex; justify-content:space-between; align-items:center; padding:5px 0; border-bottom:1px solid rgba(255,255,255,0.05); font-size:0.83rem;">
                {name_html}
                {score_html}
            </div>
            """)
        return "".join(rows)

    favs_html = build_list_html(favs, is_fav=True)
    nemeses_html = build_list_html(nemeses, is_fav=False)
    total_opps = len(opp_stats)

    card_html = f"""
    <div class="zeit-header-title">
        <span>Gegner-Bilanz • Head-to-Head</span>
        <span class="zeit-kpi-tag" style="border-color:#38bdf8; color:#38bdf8;">Klick auf Name / Bilanz</span>
    </div>
    <div class="zeit-hero-number">{total_opps} Konkurrenten</div>
    <div class="zeit-hero-sub">Klick auf den Namen öffnet das Profil, Klick auf die Bilanz den direkten Vergleich</div>
    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-top: 14px;">
        <div style="background: rgba(255,255,255,0.02); padding: 10px 12px; border-radius: 8px; border: 1px solid rgba(74, 222, 128, 0.2);">
            <div style="font-size:0.76rem; font-weight:700; color:#4ade80; text-transform:uppercase; margin-bottom:6px;">🟢 Lieblingsgegner (Top 5)</div>
            {favs_html}
        </div>
        <div style="background: rgba(255,255,255,0.02); padding: 10px 12px; border-radius: 8px; border: 1px solid rgba(248, 113, 113, 0.2);">
            <div style="font-size:0.76rem; font-weight:700; color:#f87171; text-transform:uppercase; margin-bottom:6px;">🔴 Angstgegner (Flop 5)</div>
            {nemeses_html}
        </div>
    </div>
    """
    st.markdown(clean_html(card_html), unsafe_allow_html=True)

    # Durchsuchbare Liste aller Konkurrenten
    with st.expander(f"🔍 Alle {total_opps} Konkurrenten durchsuchen", expanded=False):
        opp_q = st.text_input("Gegnername suchen", placeholder="z. B. Hansen, Müller...", key=f"opp_search_{player_cfg['key']}", label_visibility="collapsed").strip().lower()
        filtered_opps = sorted(
            [o for o in opp_stats if not opp_q or opp_q in o["name"].lower()],
            key=lambda x: (x["total"], x["wins"]),
            reverse=True
        )[:30]
        if filtered_opps:
            st.markdown(clean_html(build_list_html(filtered_opps, is_fav=None, show_rank=False)), unsafe_allow_html=True)
        else:
            st.caption("Kein passender Gegner gefunden.")


# --- ADMIN-EDITOR ALS KOMPAKTES POPOVER ---
def render_admin_popover(item, base_data, overlay_data, overlay_file, profile_key, enable_gcal=False, is_past=False):
    t_id = item['id']
    prefix = f"{profile_key}_past_" if is_past else f"{profile_key}_"

    with st.popover("✏️ Bearbeiten"):
        tab_note, tab_override, tab_info = st.tabs(["📝 Notiz", "🛠️ Korrektur", "📄 Info"])

        with tab_note:
            with st.form(key=f"note_form_{prefix}{t_id}"):
                val_notes = st.text_input("Notiz / Fahrgemeinschaft", value=item.get('notes', ''), placeholder="z. B. 09:00 Treffen / Meldeschluss", key=f"note_{prefix}{t_id}").strip()
                if st.form_submit_button("💾 Notiz speichern", use_container_width=True):
                    if val_notes != item.get('notes', ''):
                        if overlay_file:
                            p_entry = dict(overlay_data.get(t_id, {}))
                            p_entry['notes'] = val_notes
                            overlay_data[t_id] = p_entry
                            save_tournaments_data(overlay_file, overlay_data)
                        else:
                            base_data[t_id]['notes'] = val_notes
                            if enable_gcal and sync_single_tournament_to_gcal:
                                sync_single_tournament_to_gcal(base_data[t_id])
                            save_tournaments_data(BASE_DB_FILE, base_data)
                        st.toast("Notiz gespeichert!", icon="💾")
                        st.rerun()

        with tab_override:
            start_date_obj = item['Start_Date_Obj']
            end_date_obj = item['End_Date_Obj']
            day_options = get_tournament_day_options(start_date_obj, end_date_obj)

            with st.form(key=f"override_form_{prefix}{t_id}"):
                col_d_he, col_d_hd, col_d_mx = st.columns(3)
                with col_d_he:
                    he_idx = next((i for i, opt in enumerate(day_options) if opt == item.get('day_he', '')), 0)
                    val_day_he = st.selectbox("Tag HE", options=day_options, index=he_idx, key=f"d_he_{prefix}{t_id}")
                    val_full_he = st.checkbox("Voll (HE)", value=bool(item.get('full_he', False)), key=f"f_he_{prefix}{t_id}")
                    val_he = st.checkbox("Gemeldet HE", value=bool(item.get('reg_he', False)), key=f"reg_he_{prefix}{t_id}")
                with col_d_hd:
                    hd_idx = next((i for i, opt in enumerate(day_options) if opt == item.get('day_hd', '')), 0)
                    val_day_hd = st.selectbox("Tag HD", options=day_options, index=hd_idx, key=f"d_hd_{prefix}{t_id}")
                    val_full_hd = st.checkbox("Voll (HD)", value=bool(item.get('full_hd', False)), key=f"f_hd_{prefix}{t_id}")
                    val_hd = st.checkbox("Gemeldet HD", value=bool(item.get('reg_hd', False)), key=f"reg_hd_{prefix}{t_id}")
                with col_d_mx:
                    mx_idx = next((i for i, opt in enumerate(day_options) if opt == item.get('day_mx', '')), 0)
                    val_day_mx = st.selectbox("Tag MX", options=day_options, index=mx_idx, key=f"d_mx_{prefix}{t_id}")
                    val_full_mx = st.checkbox("Voll (MX)", value=bool(item.get('full_mx', False)), key=f"f_mx_{prefix}{t_id}")
                    val_mx = st.checkbox("Gemeldet MX", value=bool(item.get('reg_mx', False)), key=f"reg_mx_{prefix}{t_id}")

                col_p1, col_p2 = st.columns(2)
                with col_p1:
                    val_partner_hd = st.text_input("Partner HD", value=item.get('partner_hd', ''), key=f"override_partner_hd_{prefix}{t_id}").strip()
                with col_p2:
                    val_partner_mx = st.text_input("Partnerin MX", value=item.get('partner_mx', ''), key=f"override_partner_mx_{prefix}{t_id}").strip()

                col_s_he, col_s_hd, col_s_mx = st.columns(3)
                with col_s_he:
                    p_he_idx = PLACEMENT_OPTIONS.index(item['placement_he']) if item.get('placement_he') in PLACEMENT_OPTIONS else 0
                    val_p_he = st.selectbox("Platz HE", PLACEMENT_OPTIONS, index=p_he_idx, key=f"override_place_he_{prefix}{t_id}")
                    val_f_he = st.selectbox("Feld HE", FIELD_OPTIONS, index=FIELD_OPTIONS.index(item['field_he']) if item.get('field_he') in FIELD_OPTIONS else 0, key=f"override_f_he_{prefix}{t_id}")
                with col_s_hd:
                    p_hd_idx = PLACEMENT_OPTIONS.index(item['placement_hd']) if item.get('placement_hd') in PLACEMENT_OPTIONS else 0
                    val_p_hd_res = st.selectbox("Platz HD", PLACEMENT_OPTIONS, index=p_hd_idx, key=f"override_place_hd_{prefix}{t_id}")
                    val_f_hd = st.selectbox("Feld HD", FIELD_OPTIONS, index=FIELD_OPTIONS.index(item['field_hd']) if item.get('field_hd') in FIELD_OPTIONS else 0, key=f"override_f_hd_{prefix}{t_id}")
                with col_s_mx:
                    p_mx_idx = PLACEMENT_OPTIONS.index(item['placement_mx']) if item.get('placement_mx') in PLACEMENT_OPTIONS else 0
                    val_p_mx_res = st.selectbox("Platz MX", PLACEMENT_OPTIONS, index=p_mx_idx, key=f"override_place_mx_{prefix}{t_id}")
                    val_f_mx = st.selectbox("Feld MX", FIELD_OPTIONS, index=FIELD_OPTIONS.index(item['field_mx']) if item.get('field_mx') in FIELD_OPTIONS else 0, key=f"override_f_mx_{prefix}{t_id}")

                if st.form_submit_button("💾 Korrekturen speichern", use_container_width=True):
                    updates_dict = {
                        'registered': (val_he or val_hd or val_mx),
                        'reg_he': val_he, 'reg_hd': val_hd, 'reg_mx': val_mx,
                        'full_he': val_full_he, 'full_hd': val_full_hd, 'full_mx': val_full_mx,
                        'partner_hd': val_partner_hd, 'partner_mx': val_partner_mx,
                        'day_he': val_day_he if val_day_he != "-- Tag wählen --" else "",
                        'day_hd': val_day_hd if val_day_hd != "-- Tag wählen --" else "",
                        'day_mx': val_day_mx if val_day_mx != "-- Tag wählen --" else "",
                        'placement_he': val_p_he if val_p_he != "-- Keine Angabe --" else "",
                        'field_he': val_f_he if val_f_he != "-- Feld wählen --" else "",
                        'placement_hd': val_p_hd_res if val_p_hd_res != "-- Keine Angabe --" else "",
                        'field_hd': val_f_hd if val_f_hd != "-- Feld wählen --" else "",
                        'placement_mx': val_p_mx_res if val_p_mx_res != "-- Keine Angabe --" else "",
                        'field_mx': val_f_mx if val_f_mx != "-- Feld wählen --" else "",
                    }
                    if overlay_file:
                        p_entry = dict(overlay_data.get(t_id, {}))
                        p_entry.update(updates_dict)
                        overlay_data[t_id] = p_entry
                        save_tournaments_data(overlay_file, overlay_data)
                    else:
                        base_data[t_id].update(updates_dict)
                        if enable_gcal and sync_single_tournament_to_gcal:
                            sync_single_tournament_to_gcal(base_data[t_id])
                        save_tournaments_data(BASE_DB_FILE, base_data)
                    st.toast("Gespeichert!", icon="✅")
                    st.rerun()

        with tab_info:
            desc_text = item.get('description', '').strip()
            st.write(desc_text if desc_text else "Kein Ausschreibungstext vorhanden.")


# --- GEMEINSAME TURNIERDATENBANK + OPTIONALES SPIELER-OVERLAY LADEN ---
base_data = None
overlay_data = {}
db_error_msg = None

with st.spinner("Lade Turnierdaten..."):
    try:
        base_data = load_tournaments_data(BASE_DB_FILE)
        if ACTIVE_OVERLAY_FILE:
            overlay_data = load_player_overlay(ACTIVE_OVERLAY_FILE)
    except DatabaseConnectionError as e:
        db_error_msg = str(e)
    except Exception as e:
        db_error_msg = f"Unerwarteter Fehler: {e}"

if db_error_msg:
    st.error(
        f"🚨 **Keine Verbindung zur Cloud-Datenbank möglich!**\n\n"
        f"Grund: `{db_error_msg}`\n\n"
        "👉 Prüfe `github_token` und `gist_id` in deinen Streamlit Secrets."
    )
elif base_data is not None:
    if base_data:
        def is_youth_item(item):
            t_title = str(item.get('title', '')).lower()
            t_tags = str(item.get('tags', '')).lower()
            u_pat = re.compile(r'^u\d+$', re.IGNORECASE)
            for t in [x.strip() for x in t_tags.split(',')]:
                if u_pat.match(t): return True
            if re.search(r'\b[uU]\d{1,2}\b', t_title): return True
            y_kws = ['junior', 'kids', 'küken', 'schüler', 'jugend', 'nachwuchs', 'mini-cup', 'newcomer']
            return any(kw in t_title for kw in y_kws)

        if IS_ADMIN and not ACTIVE_OVERLAY_FILE:
            clean_db = {k: v for k, v in base_data.items() if not is_youth_item(v)}
            if len(clean_db) < len(base_data):
                save_tournaments_data(BASE_DB_FILE, clean_db)
                base_data = clean_db

        if ACTIVE_OVERLAY_FILE:
            merged_data = {}
            for t_id, base_t in base_data.items():
                if is_youth_item(base_t): continue
                item_copy = dict(base_t)
                for p_k, p_def in PERSONAL_DEFAULTS.items():
                    item_copy[p_k] = p_def if not isinstance(p_def, dict) else {}
                if t_id in overlay_data and isinstance(overlay_data[t_id], dict):
                    item_copy.update(overlay_data[t_id])
                merged_data[t_id] = item_copy
            data_filtered = merged_data
        else:
            data_filtered = {k: v for k, v in base_data.items() if not is_youth_item(v)}

        df = pd.DataFrame(data_filtered.values())
        fallback_cols = {
            'registered': False, 'reg_he': False, 'reg_hd': False, 'reg_mx': False,
            'full_he': False, 'full_hd': False, 'full_mx': False,
            'partner_hd': '', 'partner_mx': '', 'day_he': '', 'day_hd': '', 'day_mx': '',
            'participation_day': 'Keine Angabe', 'logo_url': '', 'city': 'Unbekannt',
            'distance': None, 'start_date': None, 'end_date': None, 'organizer': 'Unbekannt',
            'description': '', 'notes': '', 'placement_he': '', 'field_he': '',
            'placement_hd': '', 'field_hd': '', 'placement_mx': '', 'field_mx': '',
            'placement': '', 'placement_detail': '', 'result': '', 'deadline': '',
            'next_opponent': '', 'last_match_result': '', 'field_analysis': {}
        }
        for col, default in fallback_cols.items():
            if col not in df.columns: df[col] = default
            else: df[col] = df[col].fillna(default)

        for col in ['registered', 'reg_he', 'reg_hd', 'reg_mx', 'full_he', 'full_hd', 'full_mx']:
            df[col] = df[col].astype(bool)

        df['Start_Date_Obj'] = pd.to_datetime(df['start_date'], format='%d.%m.%Y', errors='coerce').dt.date
        df['End_Date_Obj'] = pd.to_datetime(df['end_date'], format='%d.%m.%Y', errors='coerce').dt.date

        EXCLUDED_KEYWORDS = ["2. DBV-RLT O19 2026", "TEST"]
        df = df[~df['title'].str.contains('|'.join(EXCLUDED_KEYWORDS), case=False, na=False)]

        vacation_dates = set()
        vacation_notes = {}
        vacations_data = load_vacations(ACTIVE_VACATIONS_FILE)
        for v in vacations_data.values():
            try:
                v_start_dt = datetime.datetime.strptime(v['start_date'], "%d.%m.%Y").date()
                v_end_dt = datetime.datetime.strptime(v['end_date'], "%d.%m.%Y").date()
                for i in range(min(max(0, (v_end_dt - v_start_dt).days + 1), 60)):
                    curr_date = v_start_dt + datetime.timedelta(days=i)
                    vacation_dates.add(curr_date)
                    if v.get('note'): vacation_notes[curr_date] = v['note']
            except Exception:
                pass

        occupied_dates = {}
        for _, r_item in df[df['registered'] == True].iterrows():
            r_start, r_end = r_item['Start_Date_Obj'], r_item['End_Date_Obj']
            r_title, r_city = r_item['title'], r_item['city']
            if pd.isnull(r_start) or pd.isnull(r_end): continue

            if r_item.get('reg_he') and r_item.get('day_he'):
                dt = get_date_for_weekday(r_item['day_he'], r_start, r_end)
                if dt: occupied_dates.setdefault(dt, []).append({"disc": "Herreneinzel", "city": r_city, "title": r_title, "partner": ""})
            if r_item.get('reg_hd') and r_item.get('day_hd'):
                dt = get_date_for_weekday(r_item['day_hd'], r_start, r_end)
                if dt:
                    p_hd = r_item.get('partner_hd', '').strip()
                    occupied_dates.setdefault(dt, []).append({"disc": "Herrendoppel", "city": r_city, "title": r_title, "partner": "" if p_hd == "-- Kein Partner --" else p_hd})
            if r_item.get('reg_mx') and r_item.get('day_mx'):
                dt = get_date_for_weekday(r_item['day_mx'], r_start, r_end)
                if dt:
                    p_mx = r_item.get('partner_mx', '').strip()
                    occupied_dates.setdefault(dt, []).append({"disc": "Mixed", "city": r_city, "title": r_title, "partner": "" if p_mx == "-- Kein Partner --" else p_mx})

            if not (r_item.get('day_he') or r_item.get('day_hd') or r_item.get('day_mx')):
                active_discs = []
                if r_item.get('reg_he'): active_discs.append({"name": "Herreneinzel", "partner": ""})
                if r_item.get('reg_hd'):
                    p_hd = r_item.get('partner_hd', '').strip()
                    active_discs.append({"name": "Herrendoppel", "partner": "" if p_hd == "-- Kein Partner --" else p_hd})
                if r_item.get('reg_mx'):
                    p_mx = r_item.get('partner_mx', '').strip()
                    active_discs.append({"name": "Mixed", "partner": "" if p_mx == "-- Kein Partner --" else p_mx})
                if not active_discs: active_discs = [{"name": "Turnier", "partner": ""}]
                for i in range(min(max(0, (r_end - r_start).days + 1), 14)):
                    curr_date = r_start + datetime.timedelta(days=i)
                    for disc_info in active_discs:
                        occupied_dates.setdefault(curr_date, []).append({"disc": disc_info["name"], "city": r_city, "title": r_title, "partner": disc_info["partner"]})

        today = datetime.date.today()
        df_upcoming = df[df['End_Date_Obj'] >= today].sort_values(by='Start_Date_Obj', ascending=True).copy()
        df_past = df[df['End_Date_Obj'] < today].sort_values(by='Start_Date_Obj', ascending=False).copy()

        reg_upcoming_cnt = int(df_upcoming['registered'].sum()) if not df_upcoming.empty else 0

        # Kompakte Status-Leiste ganz oben
        st.markdown(
            clean_html(f"""
            <div class="hero-status-bar">
                <span class="hero-chip">📅 {len(df_upcoming)} Anstehend</span>
                <span class="hero-chip hero-chip-green">✅ {reg_upcoming_cnt} Gemeldet</span>
                <span class="hero-chip">📍 100 km um Langenfeld</span>
                <span class="hero-chip">🕒 {html.escape(last_retrieved_str)}</span>
            </div>
            """),
            unsafe_allow_html=True
        )

        # Admin-Aktionen kompakt
        if IS_ADMIN:
            col_act_upd, col_act_vac, col_act_bck = st.columns([1.4, 1.1, 1.1])
            with col_act_upd:
                btn_label = "🔄 Datenbank aktualisieren" if active_profile == "marco" else "🔄 Meine Daten aktualisieren"
                if st.button(btn_label, use_container_width=True):
                    log_container = st.empty()
                    logs = []
                    last_msg = ""
                    with st.status(f"Aktualisiere Daten für {active_cfg['display_name']}...", expanded=True) as status:
                        for log_line in check_for_updates_generator(player_key=active_profile):
                            logs.append(log_line)
                            last_msg = log_line
                            log_container.code("\n".join(logs))
                            if "VORGANG ABGEBROCHEN" in log_line or "KRITISCHER" in log_line:
                                status.update(label="Aktualisierung abgebrochen!", state="error", expanded=True)
                                break
                        else:
                            status.update(label="Erfolgreich aktualisiert!", state="complete", expanded=False)

                    st.session_state[f"last_scrape_feedback_{active_profile}"] = last_msg
                    now_str = datetime.datetime.now(ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y, %H:%M Uhr")
                    st.session_state[f"last_update_override_{active_profile}"] = now_str
                    if active_profile == "marco":
                        st.session_state["last_update_override_pascal"] = now_str
                    try:
                        save_gist_file(ACTIVE_LAST_UPDATE_FILE, {"timestamp": now_str})
                    except Exception:
                        pass
                    st.cache_data.clear()
                    st.toast(last_msg, icon="ℹ️")
                    st.rerun()

            with col_act_vac:
                with st.popover("🌴 Urlaubsplaner", use_container_width=True):
                    with st.form(f"add_vacation_form_{active_profile}", clear_on_submit=True):
                        new_start = st.date_input("Start", value=datetime.date.today(), format="DD.MM.YYYY")
                        new_end = st.date_input("Ende", value=datetime.date.today(), format="DD.MM.YYYY")
                        new_note = st.text_input("Notiz", placeholder="z. B. Sommerurlaub")
                        if st.form_submit_button("Hinzufügen", use_container_width=True):
                            if new_start <= new_end:
                                add_vacation(ACTIVE_VACATIONS_FILE, new_start, new_end, new_note)
                                st.toast("Urlaub gespeichert!")
                                st.rerun()
                            else:
                                st.error("Startdatum muss vor Enddatum liegen.")

                    if vacations_data:
                        st.markdown("---")
                        for v_id, v in list(vacations_data.items()):
                            vc1, vc2 = st.columns([4, 1])
                            with vc1:
                                n_suf = f" ({html.escape(v['note'])})" if v.get('note') else ""
                                st.markdown(f"🌴 **{v['start_date']}**–**{v['end_date']}**{n_suf}")
                            with vc2:
                                if st.button("🗑️", key=f"del_v_{active_profile}_{v_id}", use_container_width=True):
                                    delete_vacation(ACTIVE_VACATIONS_FILE, v_id)
                                    st.rerun()

            with col_act_bck:
                st.download_button(
                    label="💾 Backup (JSON)",
                    data=json.dumps(data_filtered, indent=2, ensure_ascii=False),
                    file_name=f"badminton_backup_{active_profile}_{datetime.date.today().strftime('%Y-%m-%d')}.json",
                    mime="application/json",
                    use_container_width=True
                )

            fb_key = f"last_scrape_feedback_{active_profile}"
            if fb_key in st.session_state:
                fb = st.session_state[fb_key]
                st.toast(fb, icon="🎉" if "neue(s) Turnier" in fb else "ℹ️")
                del st.session_state[fb_key]

        tab_turniere, tab_analyse = st.tabs(["🏸 Turniere", "📊 Analyse"])

        with tab_turniere:
            # 1. Spotlight für das nächste eigene Turnier
            render_next_tournament_spotlight(df_upcoming, today, ACTIVE_PARTNERS_HD, ACTIVE_PARTNERS_MX)

            # 2. Direkt sichtbare Filter-Pills + Suchfeld
            col_pills, col_search = st.columns([1.4, 1.2], vertical_alignment="center")
            with col_pills:
                filter_options = ["Alle", "✅ Gemeldet", "🟢 Noch frei"]
                if hasattr(st, "pills"):
                    status_filter = st.pills(
                        "Filter", filter_options, default="Alle",
                        label_visibility="collapsed", key=f"status_pills_{active_profile}"
                    )
                    if not status_filter:
                        status_filter = "Alle"
                else:
                    status_filter = st.radio(
                        "Filter", filter_options, horizontal=True,
                        label_visibility="collapsed", key=f"status_radio_{active_profile}"
                    )
            with col_search:
                search_query = st.text_input(
                    "Suche", placeholder="🔍 Turnier, Ort oder Partner...",
                    label_visibility="collapsed", key=f"search_filter_{active_profile}"
                ).strip()

            if status_filter == "✅ Gemeldet":
                df_upcoming = df_upcoming[df_upcoming['registered'] == True]
                df_past = df_past[df_past['registered'] == True]
            elif status_filter == "🟢 Noch frei":
                df_upcoming = df_upcoming[df_upcoming.apply(lambda r: can_still_register(r, vacation_dates, occupied_dates), axis=1)]
                df_past = df_past[df_past.apply(lambda r: can_still_register(r, vacation_dates, occupied_dates), axis=1)]

            if search_query:
                q_low = search_query.lower()
                df_upcoming = df_upcoming[
                    df_upcoming['title'].str.lower().str.contains(q_low, na=False) |
                    df_upcoming['city'].str.lower().str.contains(q_low, na=False) |
                    df_upcoming['notes'].str.lower().str.contains(q_low, na=False) |
                    df_upcoming['partner_hd'].str.lower().str.contains(q_low, na=False) |
                    df_upcoming['partner_mx'].str.lower().str.contains(q_low, na=False)
                ]
                df_past = df_past[
                    df_past['title'].str.lower().str.contains(q_low, na=False) |
                    df_past['city'].str.lower().str.contains(q_low, na=False) |
                    df_past['notes'].str.lower().str.contains(q_low, na=False) |
                    df_past['placement_he'].str.lower().str.contains(q_low, na=False) |
                    df_past['placement_hd'].str.lower().str.contains(q_low, na=False) |
                    df_past['placement_mx'].str.lower().str.contains(q_low, na=False) |
                    df_past['field_he'].str.lower().str.contains(q_low, na=False) |
                    df_past['field_hd'].str.lower().str.contains(q_low, na=False) |
                    df_past['field_mx'].str.lower().str.contains(q_low, na=False) |
                    df_past['partner_hd'].str.lower().str.contains(q_low, na=False) |
                    df_past['partner_mx'].str.lower().str.contains(q_low, na=False)
                ]

            month_names = {1: "Januar", 2: "Februar", 3: "März", 4: "April", 5: "Mai", 6: "Juni", 7: "Juli", 8: "August", 9: "September", 10: "Oktober", 11: "November", 12: "Dezember"}

            # 3. Anstehende Turniere direkt ohne extra Rahmen
            st.subheader(f"📅 Anstehende Turniere ({len(df_upcoming)})")
            if not df_upcoming.empty:
                current_month_str = ""
                for _, item in df_upcoming.iterrows():
                    start_date = item['Start_Date_Obj']
                    end_date = item['End_Date_Obj']
                    item_month_str = "Datum unbekannt" if pd.isnull(start_date) else f"{month_names[start_date.month]} {start_date.year}"

                    if item_month_str != current_month_str:
                        current_month_str = item_month_str
                        st.markdown(f"#### 📆 {current_month_str}")

                    is_today = bool(start_date and end_date and start_date <= today <= end_date)
                    is_tomorrow = bool(start_date and not is_today and (start_date - today).days == 1)

                    with st.container(border=True):
                        if is_today:
                            st.markdown('<div class="today-card-marker today-glow-badge-container"><span class="today-glow-badge">Heute Spieltag</span></div>', unsafe_allow_html=True)
                        elif is_tomorrow:
                            st.markdown('<div class="tomorrow-card-marker tomorrow-glow-badge-container"><span class="tomorrow-glow-badge">Morgen Spieltag</span></div>', unsafe_allow_html=True)

                        render_styled_tournament_card(
                            item, occupied_dates, vacation_dates, vacation_notes, today,
                            ACTIVE_PARTNERS_HD, ACTIVE_PARTNERS_MX, is_past=False
                        )
                        if IS_ADMIN:
                            render_admin_popover(
                                item, base_data, overlay_data, ACTIVE_OVERLAY_FILE,
                                active_profile, ACTIVE_ENABLE_GCAL, is_past=False
                            )
            else:
                st.info("Keine passenden anstehenden Turniere gefunden.")

            st.write("")

            # 4. Vergangene Turniere (Lazy-Toggle)
            st.subheader(f"🕰️ Vergangene Turniere ({len(df_past)})")
            show_past = st.toggle("Vergangene Turniere anzeigen", value=bool(search_query), key=f"show_past_toggle_{active_profile}")
            if show_past:
                if not df_past.empty:
                    current_month_str = ""
                    for _, item in df_past.iterrows():
                        start_date = item['Start_Date_Obj']
                        item_month_str = "Datum unbekannt" if pd.isnull(start_date) else f"{month_names[start_date.month]} {start_date.year}"
                        if item_month_str != current_month_str:
                            current_month_str = item_month_str
                            st.markdown(f"#### 🕰️ {current_month_str}")

                        with st.container(border=True):
                            render_styled_tournament_card(
                                item, occupied_dates, vacation_dates, vacation_notes, today,
                                ACTIVE_PARTNERS_HD, ACTIVE_PARTNERS_MX, is_past=True
                            )
                            if IS_ADMIN:
                                render_admin_popover(
                                    item, base_data, overlay_data, ACTIVE_OVERLAY_FILE,
                                    active_profile, ACTIVE_ENABLE_GCAL, is_past=True
                                )
                else:
                    st.info("Keine passenden vergangenen Turniere gefunden.")

        with tab_analyse:
            opp_history_data = load_opponents_data(ACTIVE_OPPONENTS_FILE)
            player_records_cache = load_player_records()

            # 4 KPI-Kacheln ganz oben
            render_analysis_kpis(df, today, opp_history_data)

            col_chart_box, col_hotspot_box = st.columns(2)
            with col_chart_box:
                with st.container(border=True):
                    st.markdown('<div class="zeit-chart-container"></div>', unsafe_allow_html=True)
                    render_season_chart(df, today)
            with col_hotspot_box:
                with st.container(border=True):
                    st.markdown('<div class="zeit-hotspot-container"></div>', unsafe_allow_html=True)
                    render_city_hotspots(df, today)

            st.write("")
            with st.container(border=True):
                st.markdown('<div class="zeit-opponents-container"></div>', unsafe_allow_html=True)
                render_opponents_stats(opp_history_data, active_cfg, player_records_cache)

    else:
        st.info("Die Datenbank ist erreichbar, enthält aber aktuell noch keine Turniere.")