"""Login-Logik: Passwörter ausschließlich aus Streamlit-Secrets, ohne Standardwerte im Code."""
import hmac
import time
import threading
import streamlit as st

MAX_ATTEMPTS = 5          # Fehlversuche ...
WINDOW_SECONDS = 300      # ... innerhalb dieses Zeitfensters führen zur Sperre
LOCKOUT_SECONDS = 300     # Dauer der Sperre

# (user_key, secret_name) – Reihenfolge = Prüfreihenfolge
USER_SECRETS = (("marco", "admin_password"), ("pascal", "pascal_password"))


@st.cache_resource
def _attempt_store():
    """Prozessweiter Speicher der Fehlversuche (gilt für alle Sessions gemeinsam)."""
    return {"fails": [], "locked_until": 0.0, "lock": threading.Lock()}


def configured_users():
    """Nutzer, für die ein nicht-leeres Passwort-Secret hinterlegt ist."""
    users = {}
    for user_key, secret_name in USER_SECRETS:
        try:
            value = str(st.secrets.get(secret_name, "") or "")
        except Exception:
            value = ""
        if value.strip():
            users[user_key] = value
    return users


def lockout_remaining():
    store = _attempt_store()
    with store["lock"]:
        return max(0, int(store["locked_until"] - time.time()))


def verify_login(password):
    """
    Prüft das Passwort (Groß-/Kleinschreibung relevant, Zeitkonstanter Vergleich).
    Rückgabe: (user_key | None, fehlermeldung | None)
    """
    users = configured_users()
    if not users:
        return None, "Login ist nicht eingerichtet (Secrets 'admin_password' / 'pascal_password' fehlen)."

    store = _attempt_store()
    now = time.time()
    with store["lock"]:
        if store["locked_until"] > now:
            return None, f"Zu viele Fehlversuche. Bitte in {int(store['locked_until'] - now)} s erneut versuchen."

    candidate = (password or "").encode("utf-8")
    matched = None
    for user_key, secret in users.items():
        # compare_digest immer für alle Nutzer ausführen (kein vorzeitiger Abbruch)
        if hmac.compare_digest(candidate, secret.encode("utf-8")) and matched is None:
            matched = user_key

    with store["lock"]:
        if matched:
            store["fails"].clear()
            return matched, None
        store["fails"] = [t for t in store["fails"] if now - t < WINDOW_SECONDS] + [now]
        if len(store["fails"]) >= MAX_ATTEMPTS:
            store["locked_until"] = now + LOCKOUT_SECONDS
            store["fails"].clear()
            return None, f"Zu viele Fehlversuche. Login für {LOCKOUT_SECONDS // 60} Minuten gesperrt."
    return None, "Falsches Passwort!"
