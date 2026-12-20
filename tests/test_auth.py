import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import streamlit as st
import auth


def setup(monkeypatch, secrets):
    monkeypatch.setattr(st, "secrets", secrets, raising=False)
    store = auth._attempt_store()
    store["fails"].clear()
    store["locked_until"] = 0.0


def test_ohne_secrets_kein_login(monkeypatch):
    setup(monkeypatch, {})
    for pw in ("marco123", "marco2026", "pascal2026", ""):
        user, err = auth.verify_login(pw)
        assert user is None


def test_alte_standardpasswoerter_gelten_nicht_mehr(monkeypatch):
    setup(monkeypatch, {"admin_password": "Geheim-123", "pascal_password": "Anders-456"})
    for pw in ("marco123", "marco2026", "pascal2026"):
        assert auth.verify_login(pw)[0] is None


def test_richtige_passwoerter_case_sensitiv(monkeypatch):
    setup(monkeypatch, {"admin_password": "Geheim-123", "pascal_password": "Anders-456"})
    assert auth.verify_login("Geheim-123")[0] == "marco"
    assert auth.verify_login("Anders-456")[0] == "pascal"
    assert auth.verify_login("geheim-123")[0] is None


def test_sperre_nach_fehlversuchen(monkeypatch):
    setup(monkeypatch, {"admin_password": "Geheim-123"})
    for _ in range(auth.MAX_ATTEMPTS):
        auth.verify_login("falsch")
    user, err = auth.verify_login("Geheim-123")   # selbst das richtige Passwort wird jetzt abgewiesen
    assert user is None and "gesperrt" in (err or "") or "Fehlversuche" in (err or "")
    assert auth.lockout_remaining() > 0
