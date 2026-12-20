import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, ROOT)

import config
import tracker


def test_spielerkonfig_wird_aus_config_gebaut():
    for key, p in config.PLAYERS.items():
        c = tracker.PLAYERS_CONFIG[key]
        assert c["display_name"] == p["display_name"]
        assert c["partners_mx"] == p["partners_mx"]
        assert c["mixed_partners"] == list(p["partners_mx"])
    marco = tracker.PLAYERS_CONFIG["marco"]
    assert any(pt.search("Mainz, Marco") for pt in marco["patterns"])
    assert any(pt.search("marco mainz") for pt in marco["patterns"])
    assert not any(pt.search("Pascal Ziehe") for pt in marco["patterns"])


def test_app_und_tracker_nutzen_dieselben_dateinamen():
    assert tracker.DB_FILE == config.DB_FILE
    assert tracker.PASCAL_OVERLAY_FILE == config.PASCAL_OVERLAY_FILE
    assert config.PLAYERS["pascal"]["overlay_file"] == config.PASCAL_OVERLAY_FILE


def test_parsing_ist_frei_von_netzwerk_und_streamlit():
    code = "import sys; sys.path.insert(0, %r); import parsing; " \
           "bad = [m for m in ('streamlit', 'requests') if m in sys.modules]; " \
           "sys.exit(1 if bad else 0)" % ROOT
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


def test_alte_oeffentliche_namen_bleiben_am_tracker_erreichbar():
    for name in ("clean_badminton_scores", "evaluate_single_player", "parse_date_safe",
                 "sync_single_tournament_to_gcal", "check_for_updates_generator"):
        assert hasattr(tracker, name), name
