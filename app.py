"""Badminton Turniere – Streamlit-Einstieg (Profilwahl, Login, Seitenaufbau)."""
import copy
import datetime
import html
import json
import pandas as pd
import re
import streamlit as st
from auth import configured_users, verify_login
from config import ICAL_FEEDS, PLAYERS
from data_access import BASE_DB_FILE, load_ical_feed_url, add_vacation, delete_vacation, get_last_update_str, load_opponents_data, load_player_overlay, load_player_records, load_tournaments_data, load_vacations
from gist_db import DatabaseConnectionError, save_gist_file
from parsing import STALE_AFTER_HOURS, is_stale, today_berlin
from styles import APP_CSS
from tracker import check_for_updates_generator
from ui_admin import render_admin_popover
from ui_analysis import render_analysis_kpis, render_city_hotspots, render_opponents_stats, render_season_chart
from ui_cards import render_next_tournament_spotlight, render_styled_tournament_card
from ui_common import PERSONAL_DEFAULTS, can_still_register, clean_html, get_date_for_weekday
from zoneinfo import ZoneInfo


# Spielerprofile stammen aus config.py (gemeinsame Quelle mit dem Scraper)
PROFILES = copy.deepcopy(PLAYERS)


st.set_page_config(page_title="Badminton Turniere", page_icon="🏸", layout="wide")


st.markdown(APP_CSS, unsafe_allow_html=True)

if 'logged_in_user' not in st.session_state:
    st.session_state['logged_in_user'] = None
if 'active_profile' not in st.session_state:
    st.session_state['active_profile'] = 'marco'

profile_keys = list(PROFILES.keys())
profile_labels = {k: f"👤 {v['display_name']}" for k, v in PROFILES.items()}

# --- KOPFZEILE ---
col_profile, col_spacer, col_login = st.columns([2.0, 3.2, 1.4])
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
        if st.button(f"🔓 {logged_name}", key="logout_btn", use_container_width=True):
            st.session_state['logged_in_user'] = None
            st.rerun()
    else:
        with st.popover("🔐 Login", use_container_width=True):
            if not configured_users():
                st.warning("Login nicht eingerichtet: Die Secrets 'admin_password' und 'pascal_password' fehlen.")
            else:
                with st.form("login_form", clear_on_submit=True):
                    admin_password = st.text_input("Passwort", type="password", placeholder="Passwort eingeben", key="secret_login")
                    login_clicked = st.form_submit_button("Anmelden", use_container_width=True)
                if login_clicked:
                    user_key, login_err = verify_login(admin_password)
                    if user_key:
                        st.session_state['logged_in_user'] = user_key
                        st.session_state['active_profile'] = user_key
                        st.rerun()
                    else:
                        st.error(login_err)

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


last_retrieved_str = get_last_update_str(ACTIVE_LAST_UPDATE_FILE, BASE_DB_FILE, active_profile)
short_update_str = re.sub(r'(\d{2}\.\d{2}\.)\d{4}(?:\s*um|\s*,)?\s*(\d{2}:\d{2})\s*Uhr', r'\1 \2', last_retrieved_str)

st.markdown(
    clean_html(f"""
    <div class="app-title-wrap">
        <span class="app-title-text">🏸 Badminton Turniere</span>
        <span class="app-update-caption">Stand: {html.escape(short_update_str)}</span>
    </div>
    """),
    unsafe_allow_html=True
)

if is_stale(last_retrieved_str):
    st.warning(
        f"⚠️ Die Daten sind älter als {STALE_AFTER_HOURS} Stunden (Stand: {last_retrieved_str}). "
        "Der tägliche Abruf läuft möglicherweise nicht mehr – bitte unter GitHub → Actions prüfen."
    )

if st.session_state['logged_in_user'] and not IS_ADMIN:
    logged_disp = PROFILES[st.session_state['logged_in_user']]['display_name']
    st.info(f"Angemeldet als **{logged_disp}** · Ansicht: **{active_cfg['display_name']}** (Nur-Lese-Modus)")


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
    st.error(f"Keine Verbindung zur Cloud-Datenbank möglich: `{db_error_msg}`")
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

        # Jugendturniere werden unten nur ausgeblendet; die Datenbank wird beim Seitenaufruf
        # bewusst NICHT mehr komplett überschrieben (Konfliktgefahr mit dem Scraper).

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

        today = today_berlin()
        df_upcoming = df[df['End_Date_Obj'] >= today].sort_values(by='Start_Date_Obj', ascending=True).copy()
        df_past = df[df['End_Date_Obj'] < today].sort_values(by='Start_Date_Obj', ascending=False).copy()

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
                    st.toast(last_msg)
                    st.rerun()

            with col_act_vac:
                with st.popover("🌴 Urlaubsplaner", use_container_width=True):
                    with st.form(f"add_vacation_form_{active_profile}", clear_on_submit=True):
                        new_start = st.date_input("Start", value=today_berlin(), format="DD.MM.YYYY")
                        new_end = st.date_input("Ende", value=today_berlin(), format="DD.MM.YYYY")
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
                    file_name=f"badminton_backup_{active_profile}_{today_berlin().strftime('%Y-%m-%d')}.json",
                    mime="application/json",
                    use_container_width=True
                )

            fb_key = f"last_scrape_feedback_{active_profile}"
            if fb_key in st.session_state:
                st.toast(st.session_state[fb_key])
                del st.session_state[fb_key]

        if IS_ADMIN:
            with st.expander("📅 Kalender-Abo für Pascal (iCal)", expanded=False):
                feed_url, feed_state = load_ical_feed_url(ICAL_FEEDS["pascal"])
                if feed_state == "ok":
                    st.markdown("Dieser Link enthält alle Turniere, für die Pascal gemeldet ist, und aktualisiert sich automatisch:")
                    st.code(feed_url, language=None)
                    st.markdown(
                        "- **Google Kalender (Browser):** „Weitere Kalender“ (+) → „Per URL“ → Link einfügen. Google lädt neue Stände mit Verzögerung (oft mehrere Stunden).\n"
                        "- **iPhone:** Einstellungen → Kalender → Accounts → Account hinzufügen → Andere → „Kalenderabo hinzufügen“.\n"
                        "- **Wichtig:** Wer den Link kennt, sieht Pascals Turniere. Bitte nicht öffentlich teilen."
                    )
                elif feed_state == "not_configured":
                    st.info("Noch nicht eingerichtet: Es fehlt das Secret `ical_gist_id` (ID eines separaten, geheimen Gists nur für Kalender-Feeds).")
                elif feed_state == "not_yet":
                    st.info("Der Feed wird beim nächsten täglichen Lauf (oder per „Datenbank aktualisieren“) erzeugt.")
                else:
                    st.warning(f"Feed-Link konnte nicht ermittelt werden ({feed_state}).")

        tab_turniere, tab_analyse = st.tabs(["🏸 Turniere", "📊 Analyse"])

        with tab_turniere:
            render_next_tournament_spotlight(df_upcoming, today)

            with st.expander("🔍 Filter & Suche", expanded=False):
                search_query = st.text_input(
                    "Suche", placeholder="Turnier, Ort oder Partner...",
                    label_visibility="collapsed", key=f"search_filter_{active_profile}"
                ).strip()
                only_registered = st.checkbox("Nur meine Meldungen", value=False, key=f"only_reg_{active_profile}")
                only_available = st.checkbox("Nur noch anmeldbare Turniere", value=False, key=f"only_avail_{active_profile}")

            if only_registered or only_available:
                def row_passes_filter(row):
                    is_reg = bool(row.get('registered', False))
                    is_avail = can_still_register(row, vacation_dates, occupied_dates)
                    if only_registered and only_available: return is_reg or is_avail
                    if only_registered: return is_reg
                    return is_avail

                df_upcoming = df_upcoming[df_upcoming.apply(row_passes_filter, axis=1)]
                df_past = df_past[df_past.apply(row_passes_filter, axis=1)]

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

            if not df_upcoming.empty:
                current_month_str = ""
                for _, item in df_upcoming.iterrows():
                    start_date = item['Start_Date_Obj']
                    end_date = item['End_Date_Obj']
                    item_month_str = "Datum unbekannt" if pd.isnull(start_date) else f"{month_names[start_date.month]} {start_date.year}"

                    if item_month_str != current_month_str:
                        current_month_str = item_month_str
                        st.markdown(f'<div class="month-heading">{current_month_str}</div>', unsafe_allow_html=True)

                    is_today = bool(start_date and end_date and start_date <= today <= end_date)
                    is_tomorrow = bool(start_date and not is_today and (start_date - today).days == 1)
                    is_reg_card = bool(item.get('registered', False))

                    with st.container(border=True):
                        if is_today:
                            st.markdown('<div class="today-card-marker"></div>', unsafe_allow_html=True)
                        elif is_tomorrow:
                            st.markdown('<div class="tomorrow-card-marker"></div>', unsafe_allow_html=True)
                        elif is_reg_card:
                            st.markdown('<div class="reg-card-marker"></div>', unsafe_allow_html=True)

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
            show_past = st.toggle(f"🕰️ Vergangene Turniere anzeigen ({len(df_past)})", value=bool(search_query), key=f"show_past_toggle_{active_profile}")
            if show_past:
                if not df_past.empty:
                    current_month_str = ""
                    for _, item in df_past.iterrows():
                        start_date = item['Start_Date_Obj']
                        item_month_str = "Datum unbekannt" if pd.isnull(start_date) else f"{month_names[start_date.month]} {start_date.year}"
                        if item_month_str != current_month_str:
                            current_month_str = item_month_str
                            st.markdown(f'<div class="month-heading">{current_month_str}</div>', unsafe_allow_html=True)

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