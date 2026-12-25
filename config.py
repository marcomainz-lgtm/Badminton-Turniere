"""Zentrale Konfiguration: Spieler, Dateinamen im Gist. Einzige Quelle für App UND Scraper."""

DB_FILE = "known_tournaments.json"
OPPONENTS_FILE = "opponent_history.json"
PLAYER_RECORDS_FILE = "player_records.json"
PASCAL_OVERLAY_FILE = "player_data_pascal.json"

ORG_CODE = "E3B0DC28-EDDE-426A-9DD9-600D26DCF680"
PROFILE_BASE = "https://dbv.turnier.de/player-profile"

# Doppelpartner-Profile (werden in beiden Spielerprofilen wiederverwendet)
_JAN = f"{PROFILE_BASE}/9070AF83-4EA3-40E0-B402-F41456147AB5"
_ROBERT = f"{PROFILE_BASE}/A4F29174-65A0-4FEA-8C5E-224EFC5A2852"
_JESPER = f"{PROFILE_BASE}/5CFDBFE1-E055-4479-B657-FD1CB6DEFF48"
_MATTHIAS = f"{PROFILE_BASE}/6DD055FA-B009-4A2B-BBDA-43D15F0F894F"
_KARL = f"{PROFILE_BASE}/E2FB7DDF-AB7C-43EE-A78A-389874F1E440"
_THEA = f"{PROFILE_BASE}/033259D7-903F-4928-B87B-BB8896DBF827"
_VANESSA = f"{PROFILE_BASE}/76DA93E6-43E2-45CE-B28F-FDA12433FDBA"
_MARCO_ID = "68c830e9-afd8-4adb-bb6a-22a84a98a64b"
_PASCAL_ID = "6c7076f7-d154-4a45-ad71-0b6e2d747b2b"

_MIXED_PARTNERS = {"Thea Renate Sommer": _THEA, "Vanessa Joppien": _VANESSA}

PLAYERS = {
    "marco": {
        "key": "marco",
        "display_name": "Marco Mainz",
        "first_name": "Marco",
        "last_name": "Mainz",
        "club": "FC Langenfeld",
        "member_id": "01-166428",
        "org_code": ORG_CODE,
        "profile_url": f"{PROFILE_BASE}/{_MARCO_ID}",
        "league_urls": [
            "https://dbv.turnier.de/sport/league/player?id=925D6245-1FA1-496D-9810-1439487E5801&player=18943",
            "https://dbv.turnier.de/sport/league/player?id=066F2F48-EF43-47A8-999F-A2021BE81D09&player=21844",
        ],
        "tournament_profile_urls": [
            f"{PROFILE_BASE}/{_MARCO_ID}/tournaments",
            f"{PROFILE_BASE}/{_MARCO_ID}/tournaments/2025",
        ],
        "overlay_file": None,
        "opponents_file": OPPONENTS_FILE,
        "vacations_file": "vacations.json",
        "last_update_file": "last_update.json",
        "enable_gcal": True,
        "partners_hd": {
            "Jan Hammer": _JAN,
            "Robert Reiz": _ROBERT,
            "Jesper Städtler": _JESPER,
            "Matthias Knaupp": _MATTHIAS,
            "Karl Olschewski": _KARL,
            "Pascal Ziehe": f"{PROFILE_BASE}/{_PASCAL_ID}",
        },
        "partners_mx": dict(_MIXED_PARTNERS),
    },
    "pascal": {
        "key": "pascal",
        "display_name": "Pascal Ziehe",
        "first_name": "Pascal",
        "last_name": "Ziehe",
        "club": "FC Langenfeld",
        "member_id": "",
        "org_code": ORG_CODE,
        "profile_url": f"{PROFILE_BASE}/{_PASCAL_ID}",
        "league_urls": [],
        "tournament_profile_urls": [
            f"{PROFILE_BASE}/{_PASCAL_ID}/tournaments",
            f"{PROFILE_BASE}/{_PASCAL_ID}/tournaments/2025",
        ],
        "overlay_file": PASCAL_OVERLAY_FILE,
        "opponents_file": "opponent_history_pascal.json",
        "vacations_file": "vacations_pascal.json",
        "last_update_file": "last_update_pascal.json",
        "enable_gcal": False,
        "partners_hd": {
            "Marco Mainz": f"{PROFILE_BASE}/{_MARCO_ID}",
            "Jan Hammer": _JAN,
            "Robert Reiz": _ROBERT,
            "Jesper Städtler": _JESPER,
            "Matthias Knaupp": _MATTHIAS,
            "Karl Olschewski": _KARL,
        },
        "partners_mx": dict(_MIXED_PARTNERS),
    },
}

# Doppelpartnerinnen im Mixed (für die Disziplin-Erkennung im Scraper)
for _p in PLAYERS.values():
    _p["mixed_partners"] = list(_p["partners_mx"].keys())


# Persönliche Felder pro Spieler (werden für Overlay-Profile wie Pascal auf diese Werte zurückgesetzt)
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

# iCal-Feeds (Dateiname im separaten Feed-Gist)
ICAL_FEEDS = {"pascal": "kalender_pascal.ics"}
