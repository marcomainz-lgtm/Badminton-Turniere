import datetime
import sys, os
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import parsing
import tracker

TODAY = datetime.date(2026, 12, 23)


# ---------- Meldeschluss parsen ----------
def test_deadline_mit_und_ohne_jahr():
    assert parsing.parse_deadline("26.12.2026") == datetime.date(2026, 12, 26)
    assert parsing.parse_deadline("26.12.", "10.01.2027") == datetime.date(2026, 12, 26)   # Jahreswechsel
    assert parsing.parse_deadline("04.07.", "11.07.2026") == datetime.date(2026, 7, 4)
    assert parsing.parse_deadline("", "11.07.2026") is None
    assert parsing.parse_deadline("31.02.2026") is None


# ---------- Erinnerungen finden ----------
def T(**kw):
    base = {"title": "Cup", "city": "Köln", "start_date": "10.01.2027", "deadline": "26.12.", "registered": False}
    base.update(kw)
    return base


def test_erinnerung_im_dreitagesfenster():
    due = tracker.find_deadline_reminders({"a": T()}, TODAY)
    assert [x[0] for x in due] == ["a"] and due[0][3] == 3


def test_keine_erinnerung_zu_frueh_zu_spaet_oder_gemeldet():
    assert not tracker.find_deadline_reminders({"a": T(deadline="30.12.")}, TODAY)      # noch 7 Tage
    assert not tracker.find_deadline_reminders({"a": T(deadline="20.12.")}, TODAY)      # vorbei
    assert not tracker.find_deadline_reminders({"a": T(registered=True)}, TODAY)
    assert not tracker.find_deadline_reminders({"a": T(reg_hd=True)}, TODAY)
    assert not tracker.find_deadline_reminders({"a": T(deadline="")}, TODAY)


def test_nur_einmal_pro_frist_aber_neue_frist_erinnert_erneut():
    assert not tracker.find_deadline_reminders({"a": T(deadline_reminder_sent="26.12.")}, TODAY)
    assert tracker.find_deadline_reminders({"a": T(deadline="25.12.", deadline_reminder_sent="26.12.")}, TODAY)


def test_push_ohne_topic_sendet_nichts():
    assert tracker.send_deadline_reminder([("a", T(), datetime.date(2026, 12, 26), 3)], "") is False


# ---------- Veraltet-Warnung ----------
NOW = datetime.datetime(2026, 12, 23, 12, 0, tzinfo=ZoneInfo("Europe/Berlin"))


def test_zeitstempel_formate():
    assert parsing.parse_update_timestamp("20.12.2026 um 06:05 Uhr").hour == 6
    assert parsing.parse_update_timestamp("20.12.2026, 06:05 Uhr").minute == 5
    assert parsing.parse_update_timestamp("Unbekannt") is None


def test_veraltet_nach_48_stunden():
    assert parsing.is_stale("20.12.2026 um 06:05 Uhr", now=NOW)
    assert not parsing.is_stale("22.12.2026 um 06:05 Uhr", now=NOW)
    assert not parsing.is_stale("Unbekannt", now=NOW)
