import datetime
import sys, os
import pytest
from bs4 import BeautifulSoup
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import tracker

CFG = tracker.PLAYERS_CONFIG["marco"]


# ---------- Ergebniserkennung ----------
@pytest.mark.parametrize("text", [
    "Sa 04.07. 10:30",             # Uhrzeit darf kein Ergebnis sein (früher: 30:10)
    "Start 21:15 Uhr",             # sieht wie 21:15 aus, ist aber eine Uhrzeit
    "Court 21 18",                 # Court-Nummer
    "04.07.2026 09:00",
])
def test_uhrzeiten_und_courts_sind_keine_ergebnisse(text):
    assert tracker.clean_badminton_scores(text, True) == ""


def test_normale_ergebnisse_werden_erkannt():
    assert tracker.clean_badminton_scores("Sa 04.07. 10:30 Uhr 21-18 21-15", True) == "21:18, 21:15"
    assert tracker.clean_badminton_scores("17-21 18-21", False) == "17:21, 18:21"
    assert tracker.clean_badminton_scores("22-20 30-29", True) == "22:20, 30:29"


@pytest.mark.parametrize("a,b,ok", [
    (21, 0, True), (21, 19, True), (21, 20, False), (22, 20, True), (23, 20, False),
    (29, 27, True), (30, 28, True), (30, 29, True), (30, 27, False), (25, 3, False), (10, 30, False),
])
def test_satzregeln(a, b, ok):
    assert tracker.is_valid_badminton_set(a, b) is ok


# ---------- Disziplin ----------
def box(html):
    soup = BeautifulSoup(f"<div>{html}</div>", "html.parser")
    b = soup.find(class_="match")
    rows = [d for d in b.find_all("div") if "match__row" in (d.get("class") or [])]
    return b, rows[0]


def test_disziplin_per_stichwort():
    b, my = box('<div class="match"><div class="match__row">Marco Mainz <a>Jan Hammer</a></div><div class="match__row">Mixed Doppel</div></div>')
    assert tracker.detect_tournament_discipline(b, my, b.get_text(" "), CFG) == "MX"


def test_gegnername_sommer_loest_kein_mixed_aus():
    b, my = box('<div class="match"><div class="match__row"><a>Marco Mainz</a> <a>Jan Hammer</a></div>'
                '<div class="match__row"><a>Tom Sommer</a> <a>Theo Thea</a></div></div>')
    assert tracker.detect_tournament_discipline(b, my, b.get_text(" "), CFG) == "HD"


def test_einzel_und_mixed_per_struktur():
    b, my = box('<div class="match"><div class="match__row"><a>Marco Mainz</a></div><div class="match__row"><a>X Y</a></div></div>')
    assert tracker.detect_tournament_discipline(b, my, b.get_text(" "), CFG) == "HE"
    b, my = box('<div class="match"><div class="match__row"><a>Marco Mainz</a> <a>Vanessa Joppien</a></div><div class="match__row"><a>A B</a><a>C D</a></div></div>')
    assert tracker.detect_tournament_discipline(b, my, b.get_text(" "), CFG) == "MX"


# ---------- Liga-Stufe ----------
def test_liga_stufe_aus_links_nicht_aus_beliebigem_text():
    html = ('<html><body><p>Ranglisten Landesliga Info</p>'
            '<a href="/sport/league/player?id=1">Kreisklasse Gruppe 2</a>'
            '<a href="/sport/team?id=2">Kreisklasse Gruppe 2</a></body></html>')
    soup = BeautifulSoup(html, "html.parser")
    assert tracker.detect_league_tier(soup, html) == "Kreisklasse"


def test_liga_stufe_bei_gleichstand_die_hoehere():
    html = '<a href="/league/1">Kreisliga</a><a href="/league/2">Bezirksliga</a>'
    assert tracker.detect_league_tier(BeautifulSoup(html, "html.parser"), html) == "Bezirksliga"


def test_liga_stufe_fallback_text():
    html = "<p>Spielt in der Kreisklasse</p>"
    assert tracker.detect_league_tier(BeautifulSoup(html, "html.parser"), html) == "Kreisklasse"


# ---------- Zeitzone ----------
def test_today_berlin():
    assert tracker.today_berlin() == datetime.datetime.now(ZoneInfo("Europe/Berlin")).date()


# ---------- Kalender ohne Duplikate ----------
class _Exec:
    def __init__(self, fn): self.fn = fn
    def execute(self): return self.fn()


class FakeEvents:
    def __init__(self, patch_error=None):
        self.patch_error, self.inserted = patch_error, 0
    def patch(self, **kw):
        def run():
            if self.patch_error: raise self.patch_error
            return {}
        return _Exec(run)
    def insert(self, **kw):
        def run():
            self.inserted += 1
            return {"id": "neu123"}
        return _Exec(run)


class FakeService:
    def __init__(self, ev): self._ev = ev
    def events(self): return self._ev


def http_error(status):
    import httplib2
    from googleapiclient.errors import HttpError
    return HttpError(httplib2.Response({"status": status}), b"x")


def test_gcal_netzwerkfehler_erzeugt_kein_duplikat():
    ev = FakeEvents(patch_error=http_error(500))
    item = {"gcal_event_id": "alt"}
    with pytest.raises(Exception):
        tracker._upsert_gcal_event(FakeService(ev), "cal", item, {}, "h")
    assert ev.inserted == 0


def test_gcal_geloeschtes_event_wird_neu_angelegt():
    ev = FakeEvents(patch_error=http_error(404))
    item = {"gcal_event_id": "alt"}
    assert tracker._upsert_gcal_event(FakeService(ev), "cal", item, {}, "h") == "created"
    assert ev.inserted == 1 and item["gcal_event_id"] == "neu123"
