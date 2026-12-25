"""Google-Kalender-Synchronisation der Turniere."""
import os
import json
import hashlib
import datetime

from parsing import parse_date_safe, today_berlin, is_registered

try:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    GCAL_AVAILABLE = True
except ImportError:
    HttpError = Exception
    GCAL_AVAILABLE = False


# --- GOOGLE KALENDER INTEGRATION ---
def get_gcal_config():
    creds_raw = (
        os.environ.get("GOOGLE_CALENDAR_CREDENTIALS")
        or os.environ.get("GCP_SERVICE_ACCOUNT")
        or os.environ.get("GOOGLE_SERVICE_ACCOUNT")
        or os.environ.get("GOOGLE_CREDENTIALS")
        or os.environ.get("SERVICE_ACCOUNT_JSON")
        or ""
    )
    cal_id = (
        os.environ.get("GOOGLE_CALENDAR_ID")
        or os.environ.get("GCAL_ID")
        or os.environ.get("CALENDAR_ID")
        or ""
    )
    sync_mode = os.environ.get("GCAL_SYNC_MODE", "all").lower()

    try:
        import streamlit as st
        if not creds_raw:
            for key in [
                "google_calendar_credentials",
                "gcp_service_account",
                "google_service_account",
                "google_credentials",
                "service_account",
            ]:
                if key in st.secrets:
                    val = st.secrets[key]
                    creds_raw = dict(val) if hasattr(val, "items") else val
                    break
        if not cal_id:
            for key in ["google_calendar_id", "gcal_id", "calendar_id"]:
                if key in st.secrets and st.secrets[key]:
                    cal_id = str(st.secrets[key]).strip()
                    break
        if "gcal_sync_mode" in st.secrets:
            sync_mode = str(st.secrets["gcal_sync_mode"]).lower()
    except Exception:
        pass

    return creds_raw, cal_id, sync_mode


def get_gcal_service():
    if not GCAL_AVAILABLE:
        return None, None, "all", "Pakete 'google-api-python-client' / 'google-auth' nicht installiert."

    creds_raw, cal_id, sync_mode = get_gcal_config()
    if not creds_raw or not cal_id:
        return None, None, sync_mode, "Zugangsdaten fehlen (CALENDAR_ID / Service-Account)."

    try:
        scopes = ["https://www.googleapis.com/auth/calendar"]
        if isinstance(creds_raw, dict):
            creds_info = dict(creds_raw)
            if isinstance(creds_info.get("private_key"), str):
                creds_info["private_key"] = creds_info["private_key"].replace("\\n", "\n")
            credentials = service_account.Credentials.from_service_account_info(creds_info, scopes=scopes)
        elif isinstance(creds_raw, str) and creds_raw.strip().startswith("{"):
            creds_info = json.loads(creds_raw)
            if isinstance(creds_info.get("private_key"), str):
                creds_info["private_key"] = creds_info["private_key"].replace("\\n", "\n")
            credentials = service_account.Credentials.from_service_account_info(creds_info, scopes=scopes)
        elif isinstance(creds_raw, str) and os.path.exists(creds_raw):
            credentials = service_account.Credentials.from_service_account_file(creds_raw, scopes=scopes)
        else:
            return None, None, sync_mode, "Ungültiges Format für Google-Credentials."

        service = build("calendar", "v3", credentials=credentials, cache_discovery=False)
        return service, cal_id, sync_mode, None
    except Exception as e:
        return None, None, sync_mode, f"Google Kalender Auth-Fehler: {e}"


def build_gcal_event_body(t_item):
    s_dt = parse_date_safe(t_item.get("start_date"))
    e_dt = parse_date_safe(t_item.get("end_date")) or s_dt
    if not s_dt:
        return None

    is_reg = is_registered(t_item)
    reg_parts = []
    if t_item.get("reg_he"):
        d = f" ({t_item.get('day_he')})" if t_item.get('day_he') else ""
        reg_parts.append(f"Einzel{d}")
    if t_item.get("reg_hd"):
        p = f" mit {t_item.get('partner_hd')}" if t_item.get('partner_hd') else ""
        d = f" ({t_item.get('day_hd')})" if t_item.get('day_hd') else ""
        reg_parts.append(f"Doppel{p}{d}")
    if t_item.get("reg_mx"):
        p = f" mit {t_item.get('partner_mx')}" if t_item.get('partner_mx') else ""
        d = f" ({t_item.get('day_mx')})" if t_item.get('day_mx') else ""
        reg_parts.append(f"Mixed{p}{d}")

    prefix = "✅ 🏸 " if is_reg else "🏸 "
    summary = f"{prefix}{t_item.get('title', 'Badminton Turnier')}"

    city = str(t_item.get("city", "")).strip()
    location = city if city and city != "Unbekannt" else ""

    desc_lines = [f"Turnierseite: {t_item.get('link', '')}"]
    if t_item.get("organizer") and t_item.get("organizer") != "Unbekannt":
        desc_lines.append(f"Ausrichter: {t_item['organizer']}")
    if t_item.get("distance") is not None:
        desc_lines.append(f"Entfernung: {t_item['distance']} km")
    if t_item.get("deadline"):
        desc_lines.append(f"Meldeschluss: {t_item['deadline']}")
    if reg_parts:
        desc_lines.append("Gemeldet: " + " | ".join(reg_parts))
    if t_item.get("notes"):
        desc_lines.append(f"Notiz: {t_item['notes']}")

    return {
        "summary": summary,
        "location": location,
        "description": "\n".join(desc_lines),
        "start": {"date": s_dt.strftime("%Y-%m-%d")},
        "end": {"date": (e_dt + datetime.timedelta(days=1)).strftime("%Y-%m-%d")},
    }


def _upsert_gcal_event(service, cal_id, t_item, body, body_hash):
    """
    Aktualisiert das bekannte Event oder legt es neu an. Neu angelegt wird NUR, wenn das Event
    nicht mehr existiert (404/410) – bei anderen Fehlern (Netzwerk, Quota) wird der Fehler
    weitergereicht, damit keine Duplikate entstehen.
    """
    ev_id = t_item.get("gcal_event_id")
    if ev_id:
        try:
            service.events().patch(calendarId=cal_id, eventId=ev_id, body=body).execute()
            t_item["gcal_hash"] = body_hash
            return "updated"
        except HttpError as e:
            status = getattr(getattr(e, "resp", None), "status", None)
            if status not in (404, 410):
                raise
    created = service.events().insert(calendarId=cal_id, body=body).execute()
    t_item["gcal_event_id"] = created.get("id", "")
    t_item["gcal_hash"] = body_hash
    return "created"


def _remove_gcal_event(service, cal_id, t_item):
    """Löscht das zuvor angelegte Event (z. B. nach Abmeldung). True, wenn etwas entfernt wurde."""
    ev_id = t_item.get("gcal_event_id")
    if not ev_id:
        return False
    try:
        service.events().delete(calendarId=cal_id, eventId=ev_id).execute()
    except HttpError as e:
        status = getattr(getattr(e, "resp", None), "status", None)
        if status not in (404, 410):   # bereits gelöscht ist ok
            raise
    t_item["gcal_event_id"] = ""
    t_item["gcal_hash"] = ""
    return True


def sync_single_tournament_to_gcal(t_item):
    """Nur Turniere, für die du selbst gemeldet bist, stehen im Kalender."""
    service, cal_id, sync_mode, err = get_gcal_service()
    if err or not service:
        return False
    if not is_registered(t_item):
        try:
            return _remove_gcal_event(service, cal_id, t_item)
        except Exception as e:
            print(f"Google Kalender Fehler beim Entfernen von {t_item.get('title')}: {e}")
            return False

    body = build_gcal_event_body(t_item)
    if not body:
        return False

    body_hash = hashlib.md5(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
    if t_item.get("gcal_event_id") and t_item.get("gcal_hash") == body_hash:
        return False

    try:
        _upsert_gcal_event(service, cal_id, t_item, body, body_hash)
        return True
    except Exception as e:
        print(f"Google Kalender Fehler bei {t_item.get('title')}: {e}")
        return False


def sync_tournaments_to_gcal(known_tournaments):
    service, cal_id, sync_mode, err = get_gcal_service()
    if err:
        return f"ℹ️ Google Kalender Sync übersprungen: {err}"

    today = today_berlin()
    created_cnt = 0
    updated_cnt = 0
    removed_cnt = 0

    for t_id, t_item in known_tournaments.items():
        # Nur eigene Meldungen gehören in den Kalender; bei Abmeldung wird das Event wieder entfernt
        if not is_registered(t_item):
            if t_item.get("gcal_event_id"):
                try:
                    if _remove_gcal_event(service, cal_id, t_item):
                        removed_cnt += 1
                except Exception as e:
                    print(f"Google Kalender Fehler beim Entfernen ({t_item.get('title')}): {e}")
            continue

        e_dt = parse_date_safe(t_item.get("end_date")) or parse_date_safe(t_item.get("start_date"))
        if not e_dt:
            continue
        if e_dt < (today - datetime.timedelta(days=7)) and not t_item.get("gcal_event_id"):
            continue
        body = build_gcal_event_body(t_item)
        if not body:
            continue

        body_hash = hashlib.md5(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
        if t_item.get("gcal_event_id") and t_item.get("gcal_hash") == body_hash:
            continue

        try:
            if _upsert_gcal_event(service, cal_id, t_item, body, body_hash) == "created":
                created_cnt += 1
            else:
                updated_cnt += 1
        except Exception as e:
            print(f"Google Kalender Sync-Fehler ({t_item.get('title')}): {e}")

    return (f"📅 Google Kalender (nur gemeldete Turniere): {created_cnt} neu eingetragen, "
            f"{updated_cnt} aktualisiert, {removed_cnt} entfernt.")
