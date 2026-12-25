import datetime
import sys, os

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import gcal
import gist_db
import ical
import parsing
import ui_common


# ---------- is_registered ----------
def test_is_registered():
    assert parsing.is_registered({"registered": True})
    assert parsing.is_registered({"reg_hd": True})
    assert not parsing.is_registered({"registered": False, "reg_he": False})
    assert not parsing.is_registered({})


# ---------- Google Kalender: nur eigene Meldungen ----------
class _Exec:
    def __init__(self, fn): self.fn = fn
    def execute(self): return self.fn()


class FakeEvents:
    def __init__(self):
        self.calls = []
    def insert(self, **kw):
        def run():
            self.calls.append("insert")
            return {"id": "ev1"}
        return _Exec(run)
    def patch(self, **kw):
        def run():
            self.calls.append("patch")
            return {}
        return _Exec(run)
    def delete(self, **kw):
        def run():
            self.calls.append("delete")
            return {}
        return _Exec(run)


class FakeService:
    def __init__(self): self.ev = FakeEvents()
    def events(self): return self.ev


@pytest.fixture
def fake_cal(monkeypatch):
    svc = FakeService()
    monkeypatch.setattr(gcal, "get_gcal_service", lambda: (svc, "cal", "all", None))
    monkeypatch.setattr(gcal, "today_berlin", lambda: datetime.date(2026, 12, 23))
    return svc


T = {"title": "Cup", "city": "Köln", "start_date": "10.01.2027", "end_date": "10.01.2027"}


def test_nur_gemeldete_turniere_kommen_in_den_kalender(fake_cal):
    data = {"a": dict(T, registered=True), "b": dict(T), "c": dict(T, reg_hd=True)}
    msg = gcal.sync_tournaments_to_gcal(data)
    assert fake_cal.ev.calls.count("insert") == 2          # a und c, nicht b
    assert "2 neu" in msg and data["b"].get("gcal_event_id") is None


def test_abmeldung_entfernt_das_event(fake_cal):
    data = {"a": dict(T, registered=False, gcal_event_id="ev9", gcal_hash="x")}
    msg = gcal.sync_tournaments_to_gcal(data)
    assert fake_cal.ev.calls == ["delete"]
    assert data["a"]["gcal_event_id"] == "" and data["a"]["gcal_hash"] == ""
    assert "1 entfernt" in msg


def test_einzel_sync_loescht_bei_abmeldung_und_ignoriert_ungemeldete(fake_cal):
    item = dict(T, registered=False, gcal_event_id="ev9")
    assert gcal.sync_single_tournament_to_gcal(item) is True
    assert fake_cal.ev.calls == ["delete"]
    assert gcal.sync_single_tournament_to_gcal(dict(T)) is False     # nie angelegt, nichts zu tun
    assert fake_cal.ev.calls == ["delete"]


# ---------- iCal-Feed ----------
BASE = {
    "t1": dict(T, title="Köln, Cup; Teil 1", link="https://turnier.de/x", reg_hd=True, partner_hd="Marco Mainz"),
    "t2": dict(T, title="Nur Marco", registered=True, reg_he=True, start_date="05.02.2027", end_date="06.02.2027"),
}
OVERLAY = {"t1": {"registered": True, "reg_hd": True, "partner_hd": "Marco Mainz", "notes": "Treffen 9 Uhr"}}


def test_feed_enthaelt_nur_pascals_meldungen_und_keine_fremden_flags():
    entries = ical.feed_entries(BASE, OVERLAY)
    assert list(entries) == ["t1"]            # t2: nur Marco gemeldet -> nicht im Feed
    assert entries["t1"]["notes"] == "Treffen 9 Uhr"
    # Wenn Pascal im Overlay nichts hat, zählen Marcos Flags nicht
    assert ical.feed_entries(BASE, {}) == {}


def test_ics_struktur_escape_und_enddatum():
    now = datetime.datetime(2026, 12, 23, 6, 0, tzinfo=datetime.timezone.utc)
    ics = ical.build_ics(ical.feed_entries(BASE, OVERLAY), "Badminton – Pascal", now=now)
    assert ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n")
    assert "DTSTART;VALUE=DATE:20270110" in ics
    assert "DTEND;VALUE=DATE:20270111" in ics                     # Ende exklusiv
    assert "UID:t1@badminton-turniere" in ics
    unfolded = ics.replace("\r\n ", "")
    assert "SUMMARY:🏸 Köln\\, Cup\\; Teil 1" in unfolded       # Komma/Semikolon maskiert
    assert "Notiz: Treffen 9 Uhr" in unfolded
    assert all(len(line.encode("utf-8")) <= 75 for line in ics.split("\r\n"))


def test_langer_text_wird_gefaltet_ohne_zeichen_zu_zerstoeren():
    t = dict(BASE["t1"], title="Ä" * 80)
    ics = ical.build_ics({"x": t}, "K")
    assert "Ä" * 80 in ics.replace("\r\n ", "")
    assert all(len(line.encode("utf-8")) <= 75 for line in ics.split("\r\n"))


def test_gleicher_inhalt_ignoriert_zeitstempel():
    a = ical.build_ics({"x": BASE["t1"]}, "K", now=datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc))
    b = ical.build_ics({"x": BASE["t1"]}, "K", now=datetime.datetime(2026, 6, 1, tzinfo=datetime.timezone.utc))
    assert a != b and ical.same_content(a, b)
    c = ical.build_ics({"x": dict(BASE["t1"], title="Anders")}, "K")
    assert not ical.same_content(a, c)


# ---------- Gist-Hilfen für den Feed ----------
def test_feed_url_ohne_revisions_hash(monkeypatch):
    sha = "a" * 40
    monkeypatch.setattr(gist_db, "get_gist_secrets", lambda: ("tok", "id"))
    monkeypatch.setattr(gist_db, "_fetch_gist_files", lambda t, g, use_cache=True: {
        "k.ics": {"raw_url": f"https://gist.githubusercontent.com/u/G/raw/{sha}/k.ics"}})
    assert gist_db.get_gist_file_url("k.ics", "G") == "https://gist.githubusercontent.com/u/G/raw/k.ics"
    assert gist_db.get_gist_file_url("fehlt.ics", "G") is None


def test_save_gist_text_schreibt_nicht_bei_unveraendertem_inhalt(monkeypatch):
    monkeypatch.setattr(gist_db, "get_gist_secrets", lambda: ("tok", "id"))
    monkeypatch.setattr(gist_db, "_fetch_gist_files", lambda t, g, use_cache=True: {"k.ics": {"content": "DTSTAMP:1\nX"}})
    def boom(*a, **k): raise AssertionError("darf nicht schreiben")
    monkeypatch.setattr(gist_db.requests, "patch", boom)
    assert gist_db.save_gist_text("k.ics", "DTSTAMP:2\nX", "G", same_fn=ical.same_content) == "unchanged"


# ---------- Urlaub ----------
D = datetime.date


def test_urlaubstage_formatieren():
    assert ui_common.format_vacation_overlap([D(2026, 7, 12), D(2026, 7, 13), D(2026, 7, 14)]) == "12.–14.07."
    assert ui_common.format_vacation_overlap([D(2026, 7, 12), D(2026, 7, 20)]) == "12.07., 20.07."
    assert ui_common.format_vacation_overlap([D(2026, 7, 31), D(2026, 8, 1)]) == "31.07.–01.08."
    assert ui_common.format_vacation_overlap([]) == ""


def _item(day="", reg=False):
    return {"Start_Date_Obj": D(2027, 1, 9), "End_Date_Obj": D(2027, 1, 10), "title": "Cup",
            "day_he": day, "reg_he": reg, "full_he": False}


def test_anmeldbar_bei_unbekanntem_tag_nur_wenn_nicht_komplett_urlaub():
    vac_all = {D(2027, 1, 9), D(2027, 1, 10)}
    assert ui_common.can_still_register(_item(), set(), {}) is True
    assert ui_common.can_still_register(_item(), {D(2027, 1, 9)}, {}) is True       # nur ein Tag Urlaub
    assert ui_common.can_still_register(_item(), vac_all, {}) is False              # alles Urlaub
