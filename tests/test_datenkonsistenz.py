import datetime
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import tracker
import gist_db


# ---------- apply_player_updates ----------
def test_manual_fields_werden_nicht_ueberschrieben():
    entry = {"reg_he": False, "manual_fields": ["reg_he"], "registered": False}
    tracker.apply_player_updates(entry, {"registered": True, "reg_he": True})
    assert entry["reg_he"] is False          # gesperrt
    assert entry["registered"] is False      # reg_* gesperrt -> registered ebenfalls


def test_scraper_darf_ungesperrte_felder_setzen_und_zuruecksetzen():
    entry = {"reg_hd": True, "registered": True, "partner_hd": "A"}
    tracker.apply_player_updates(entry, {"reg_hd": False, "registered": False})
    assert entry["reg_hd"] is False and entry["registered"] is False
    tracker.apply_player_updates(entry, {"registered": True, "reg_he": True, "field_he": "B-Feld"})
    assert entry["reg_he"] and entry["registered"] and entry["field_he"] == "B-Feld"


# ---------- merge_user_edits ----------
def test_merge_uebernimmt_app_edits():
    scraped = {"T1": {"notes": "", "reg_he": True, "title": "neu"}}
    fresh = {
        "T1": {"notes": "Treffen 9 Uhr", "reg_he": False, "manual_fields": ["reg_he"], "full_hd": True},
        "T2": {"title": "nur frisch"},
    }
    out = tracker.merge_user_edits(scraped, fresh)
    assert out["T1"]["notes"] == "Treffen 9 Uhr"
    assert out["T1"]["reg_he"] is False
    assert out["T1"]["manual_fields"] == ["reg_he"]
    assert out["T1"]["full_hd"] is True
    assert out["T1"]["title"] == "neu"       # Scraper-Daten bleiben
    assert "T2" in out                       # nichts geht verloren


# ---------- Abmelde-Erkennung ----------
class FakeResp:
    def __init__(self, text, status=200):
        self.text, self.status_code, self.content = text, status, text.encode()


CFG = tracker.PLAYERS_CONFIG["marco"]
FUTURE = (datetime.date.today() + datetime.timedelta(days=5)).strftime("%d.%m.%Y")


def run(ev, own, **kw):
    existing = {"end_date": FUTURE, "start_date": FUTURE}
    existing.update(own)
    return tracker.extract_player_updates_from_pages(None, "X", existing, CFG, ev, None, own_entry=existing, **kw)


def test_abmeldung_wird_erkannt():
    ev = [("HD A", FakeResp("<html>keine Treffer</html>"))]
    up = run(ev, {"reg_hd": True, "registered": True})
    assert up["reg_hd"] is False and up["registered"] is False


def test_kein_reset_wenn_seite_nicht_ladbar():
    ev = [("HD A", FakeResp("", 500))]
    up = run(ev, {"reg_hd": True, "registered": True})
    assert "reg_hd" not in up


def test_kein_reset_wenn_spieler_noch_drin():
    ev = [("HD A", FakeResp("<html>Marco Mainz</html>"))]
    up = run(ev, {"reg_hd": True, "registered": True})
    assert up.get("reg_hd") is not False and up.get("registered") is True


def test_kein_reset_bei_vergangenem_turnier():
    past = (datetime.date.today() - datetime.timedelta(days=5)).strftime("%d.%m.%Y")
    existing = {"end_date": past, "start_date": past, "reg_hd": True, "registered": True}
    ev = [("HD A", FakeResp("<html></html>"))]
    up = tracker.extract_player_updates_from_pages(None, "X", existing, CFG, ev, None)
    assert "reg_hd" not in up


# ---------- gist_db.update_gist_file ----------
def test_update_gist_file_liest_frisch(monkeypatch):
    store = {"d": {"A": {"notes": "alt"}}}
    seen = {}

    def fake_load(fn, use_cache=True):
        seen["use_cache"] = use_cache
        return dict(store["d"])

    def fake_save(fn, data):
        store["d"] = data

    monkeypatch.setattr(gist_db, "load_gist_file", fake_load)
    monkeypatch.setattr(gist_db, "save_gist_file", fake_save)

    def mutate(d):
        d["A"]["notes"] = "neu"
        return d

    gist_db.update_gist_file("x.json", mutate)
    assert seen["use_cache"] is False
    assert store["d"]["A"]["notes"] == "neu"
