"""Admin-Bereich: Bearbeiten von Notizen und Korrekturen pro Turnier."""
import streamlit as st
from data_access import BASE_DB_FILE, SCRAPER_MANAGED_FIELDS, _norm_val, save_tournament_fields
from gcal import sync_single_tournament_to_gcal
from ui_common import FIELD_OPTIONS, PLACEMENT_OPTIONS, get_tournament_day_options


# --- ADMIN-EDITOR ALS KOMPAKTES POPOVER ---
def _persist_gcal_state(t_id, entry):
    """Synchronisiert einen Marco-Eintrag mit Google Kalender und speichert Event-ID/Hash gezielt."""
    if not (entry and sync_single_tournament_to_gcal):
        return
    before = (entry.get("gcal_event_id"), entry.get("gcal_hash"))
    try:
        sync_single_tournament_to_gcal(entry)
    except Exception as e:
        st.toast(f"Kalender-Sync fehlgeschlagen: {e}", icon="⚠️")
        return
    after = (entry.get("gcal_event_id"), entry.get("gcal_hash"))
    if after != before:
        save_tournament_fields(BASE_DB_FILE, t_id, {"gcal_event_id": after[0], "gcal_hash": after[1]}, must_exist=True)


def render_admin_popover(item, base_data, overlay_data, overlay_file, profile_key, enable_gcal=False, is_past=False):
    t_id = item['id']
    prefix = f"{profile_key}_past_" if is_past else f"{profile_key}_"
    target_file = overlay_file if overlay_file else BASE_DB_FILE
    locked_raw = item.get('manual_fields')
    locked_fields = list(locked_raw) if isinstance(locked_raw, (list, tuple)) else []

    with st.popover("✏️ Bearbeiten"):
        tab_note, tab_override, tab_info = st.tabs(["📝 Notiz", "🛠️ Korrektur", "📄 Info"])

        with tab_note:
            with st.form(key=f"note_form_{prefix}{t_id}"):
                val_notes = st.text_input(
                    "Notiz / Fahrgemeinschaft", value=item.get('notes', ''),
                    placeholder="z. B. 09:00 Treffen / Meldeschluss", key=f"note_{prefix}{t_id}"
                )
                if st.form_submit_button("💾 Speichern", use_container_width=True):
                    if val_notes != item.get('notes', ''):
                        saved = save_tournament_fields(target_file, t_id, {'notes': val_notes}, must_exist=not overlay_file)
                        if not overlay_file and enable_gcal:
                            _persist_gcal_state(t_id, saved)
                        st.toast("Notiz gespeichert!", icon="💾")
                        st.rerun()

        with tab_override:
            start_date_obj = item['Start_Date_Obj']
            end_date_obj = item['End_Date_Obj']
            day_options = get_tournament_day_options(start_date_obj, end_date_obj)

            with st.form(key=f"override_form_{prefix}{t_id}"):
                col_d_he, col_d_hd, col_d_mx = st.columns(3)
                with col_d_he:
                    he_idx = next((i for i, opt in enumerate(day_options) if opt == item.get('day_he', '')), 0)
                    val_day_he = st.selectbox("Tag HE", options=day_options, index=he_idx, key=f"d_he_{prefix}{t_id}")
                    val_full_he = st.checkbox("Voll (HE)", value=bool(item.get('full_he', False)), key=f"f_he_{prefix}{t_id}")
                    val_he = st.checkbox("Gemeldet HE", value=bool(item.get('reg_he', False)), key=f"reg_he_{prefix}{t_id}")
                with col_d_hd:
                    hd_idx = next((i for i, opt in enumerate(day_options) if opt == item.get('day_hd', '')), 0)
                    val_day_hd = st.selectbox("Tag HD", options=day_options, index=hd_idx, key=f"d_hd_{prefix}{t_id}")
                    val_full_hd = st.checkbox("Voll (HD)", value=bool(item.get('full_hd', False)), key=f"f_hd_{prefix}{t_id}")
                    val_hd = st.checkbox("Gemeldet HD", value=bool(item.get('reg_hd', False)), key=f"reg_hd_{prefix}{t_id}")
                with col_d_mx:
                    mx_idx = next((i for i, opt in enumerate(day_options) if opt == item.get('day_mx', '')), 0)
                    val_day_mx = st.selectbox("Tag MX", options=day_options, index=mx_idx, key=f"d_mx_{prefix}{t_id}")
                    val_full_mx = st.checkbox("Voll (MX)", value=bool(item.get('full_mx', False)), key=f"f_mx_{prefix}{t_id}")
                    val_mx = st.checkbox("Gemeldet MX", value=bool(item.get('reg_mx', False)), key=f"reg_mx_{prefix}{t_id}")

                col_p1, col_p2 = st.columns(2)
                with col_p1:
                    val_partner_hd = st.text_input("Partner HD", value=item.get('partner_hd', ''), key=f"override_partner_hd_{prefix}{t_id}").strip()
                with col_p2:
                    val_partner_mx = st.text_input("Partnerin MX", value=item.get('partner_mx', ''), key=f"override_partner_mx_{prefix}{t_id}").strip()

                col_s_he, col_s_hd, col_s_mx = st.columns(3)
                with col_s_he:
                    p_he_idx = PLACEMENT_OPTIONS.index(item['placement_he']) if item.get('placement_he') in PLACEMENT_OPTIONS else 0
                    val_p_he = st.selectbox("Platz HE", PLACEMENT_OPTIONS, index=p_he_idx, key=f"override_place_he_{prefix}{t_id}")
                    f_he_idx = FIELD_OPTIONS.index(item['field_he']) if item.get('field_he') in FIELD_OPTIONS else 0
                    val_f_he = st.selectbox("Feld HE", FIELD_OPTIONS, index=f_he_idx, key=f"override_field_he_{prefix}{t_id}")
                with col_s_hd:
                    p_hd_idx = PLACEMENT_OPTIONS.index(item['placement_hd']) if item.get('placement_hd') in PLACEMENT_OPTIONS else 0
                    val_p_hd_res = st.selectbox("Platz HD", PLACEMENT_OPTIONS, index=p_hd_idx, key=f"override_place_hd_{prefix}{t_id}")
                    f_hd_idx = FIELD_OPTIONS.index(item['field_hd']) if item.get('field_hd') in FIELD_OPTIONS else 0
                    val_f_hd = st.selectbox("Feld HD", FIELD_OPTIONS, index=f_hd_idx, key=f"override_field_hd_{prefix}{t_id}")
                with col_s_mx:
                    p_mx_idx = PLACEMENT_OPTIONS.index(item['placement_mx']) if item.get('placement_mx') in PLACEMENT_OPTIONS else 0
                    val_p_mx_res = st.selectbox("Platz MX", PLACEMENT_OPTIONS, index=p_mx_idx, key=f"override_place_mx_{prefix}{t_id}")
                    f_mx_idx = FIELD_OPTIONS.index(item['field_mx']) if item.get('field_mx') in FIELD_OPTIONS else 0
                    val_f_mx = st.selectbox("Feld MX", FIELD_OPTIONS, index=f_mx_idx, key=f"override_field_mx_{prefix}{t_id}")

                val_release = False
                if locked_fields:
                    st.caption("🔒 Manuell gesetzt (der Scraper überschreibt das nicht): " + ", ".join(locked_fields))
                    val_release = st.checkbox(
                        "🔓 Automatik wieder zulassen (hebt alle Sperren auf)",
                        value=False, key=f"release_{prefix}{t_id}"
                    )

                if st.form_submit_button("💾 Korrekturen speichern", use_container_width=True):
                    updates_dict = {
                        'registered': (val_he or val_hd or val_mx),
                        'reg_he': val_he, 'reg_hd': val_hd, 'reg_mx': val_mx,
                        'full_he': val_full_he, 'full_hd': val_full_hd, 'full_mx': val_full_mx,
                        'partner_hd': val_partner_hd, 'partner_mx': val_partner_mx,
                        'day_he': val_day_he if val_day_he != "-- Tag wählen --" else "",
                        'day_hd': val_day_hd if val_day_hd != "-- Tag wählen --" else "",
                        'day_mx': val_day_mx if val_day_mx != "-- Tag wählen --" else "",
                        'placement_he': val_p_he if val_p_he != "-- Keine Angabe --" else "",
                        'field_he': val_f_he if val_f_he != "-- Feld wählen --" else "",
                        'placement_hd': val_p_hd_res if val_p_hd_res != "-- Keine Angabe --" else "",
                        'field_hd': val_f_hd if val_f_hd != "-- Feld wählen --" else "",
                        'placement_mx': val_p_mx_res if val_p_mx_res != "-- Keine Angabe --" else "",
                        'field_mx': val_f_mx if val_f_mx != "-- Feld wählen --" else "",
                    }
                    # Nur tatsächlich geänderte, vom Scraper verwaltete Felder werden gesperrt
                    changed_keys = [
                        k for k in SCRAPER_MANAGED_FIELDS
                        if _norm_val(updates_dict[k]) != _norm_val(item.get(k, ""))
                    ]
                    saved = save_tournament_fields(
                        target_file, t_id, updates_dict,
                        manual_keys=changed_keys, release_lock=val_release,
                        must_exist=not overlay_file
                    )
                    if not overlay_file and enable_gcal:
                        _persist_gcal_state(t_id, saved)
                    st.toast("Gespeichert!", icon="✅")
                    st.rerun()

        with tab_info:
            desc_text = item.get('description', '').strip()
            st.write(desc_text if desc_text else "Kein Ausschreibungstext vorhanden.")
