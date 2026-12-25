"""Turnierkarten und Next-Tournament-Spotlight."""
import html
import pandas as pd
import streamlit as st
from ui_common import DEFAULT_LOGO, clean_html, format_vacation_overlap, get_date_for_weekday, safe_url, tournament_days


def render_next_tournament_spotlight(df_upcoming, today):
    df_reg_up = df_upcoming[df_upcoming['registered'] == True]
    if df_reg_up.empty:
        return

    item = df_reg_up.iloc[0]
    s_dt = item.get('Start_Date_Obj')
    e_dt = item.get('End_Date_Obj')
    if pd.isnull(s_dt):
        return

    is_today = bool(s_dt and e_dt and s_dt <= today <= e_dt)
    days_left = (s_dt - today).days

    if is_today:
        lbl_cls = "spotlight-label is-today"
        lbl_txt = "🔴 Heute Spieltag"
    elif days_left == 1:
        lbl_cls = "spotlight-label is-tomorrow"
        lbl_txt = "🟠 Morgen Spieltag"
    else:
        lbl_cls = "spotlight-label"
        lbl_txt = f"⏭️ Nächstes Turnier · in {days_left} Tagen"

    title_esc = html.escape(str(item.get('title', '')))
    city_esc = html.escape(str(item.get('city', '')))
    date_txt = s_dt.strftime("%d.%m.%Y") if s_dt == e_dt or pd.isnull(e_dt) else f"{s_dt.strftime('%d.%m.')}–{e_dt.strftime('%d.%m.%Y')}"

    discs = []
    if item.get('reg_he'): discs.append("Einzel")
    if item.get('reg_hd'):
        p = item.get('partner_hd', '').strip()
        discs.append(f"Doppel mit {html.escape(p)}" if p else "Doppel")
    if item.get('reg_mx'):
        p = item.get('partner_mx', '').strip()
        discs.append(f"Mixed mit {html.escape(p)}" if p else "Mixed")

    sub_parts = [f"📅 {date_txt}", f"📍 {city_esc}"] + ([f"🏸 {' / '.join(discs)}"] if discs else [])
    spotlight_html = f"""
    <div class="spotlight-fresh">
        <div class="{lbl_cls}">{lbl_txt}</div>
        <div style="font-size:1.0rem; font-weight:800; color:#f8fafc;">{title_esc}</div>
        <div style="font-size:0.81rem; color:#cbd5e1; margin-top:3px;">{" &nbsp;·&nbsp; ".join(sub_parts)}</div>
    </div>
    """
    st.markdown(clean_html(spotlight_html), unsafe_allow_html=True)


def render_styled_tournament_card(item, occupied_dates, vacation_dates, vacation_notes, today, partners_hd, partners_mx, is_past=False):
    raw_city = str(item.get('city', 'Unbekannt'))
    city = html.escape(raw_city)
    dist = item.get('distance')
    dist_str = f" ({dist} km)" if dist is not None else ""

    start_str = item.get('start_date')
    end_str = item.get('end_date')
    if start_str and end_str:
        if start_str == end_str:
            date_range_str = html.escape(start_str)
        else:
            try:
                s_parts = start_str.split('.')
                e_parts = end_str.split('.')
                if len(s_parts) == 3 and len(e_parts) == 3 and s_parts[2] == e_parts[2]:
                    date_range_str = f"{s_parts[0]}.{s_parts[1]}.–{e_parts[0]}.{e_parts[1]}.{e_parts[2]}"
                else:
                    date_range_str = f"{start_str} – {end_str}"
            except Exception:
                date_range_str = f"{start_str} – {end_str}"
            date_range_str = html.escape(date_range_str)
    else:
        date_range_str = "Datum unbekannt"

    logo_to_show = item.get('logo_url') or ""
    if not logo_to_show or "no-photo" in logo_to_show:
        logo_to_show = DEFAULT_LOGO

    title_esc = html.escape(str(item.get('title', '')))
    link_url = html.escape(str(item.get('link', '#')))

    start_date_obj = item['Start_Date_Obj']
    end_date_obj = item['End_Date_Obj']
    is_today = bool(not is_past and start_date_obj and end_date_obj and start_date_obj <= today <= end_date_obj)
    is_tomorrow = bool(not is_past and start_date_obj and not is_today and (start_date_obj - today).days == 1)
    is_reg_any = bool(item.get('registered', False))

    status_tag = ""
    if is_today:
        status_tag = '<span class="t-badge-inline" style="background:#ef4444; color:#fff;">Heute</span>'
    elif is_tomorrow:
        status_tag = '<span class="t-badge-inline" style="background:#f59e0b; color:#fff;">Morgen</span>'
    elif is_reg_any and not is_past:
        status_tag = '<span class="t-badge-inline badge-dabei">Dabei</span>'

    deadline_str = item.get('deadline', '').strip()
    dl_suffix = f" &nbsp;·&nbsp; <span style='color:#fbbf24;'>⏰ {html.escape(deadline_str)}</span>" if (deadline_str and not is_past) else ""

    vac_suffix = ""
    if not is_past:
        vac_days = [d for d in tournament_days(start_date_obj, end_date_obj) if d in vacation_dates]
        if vac_days:
            vac_text = html.escape(format_vacation_overlap(vac_days))
            if is_reg_any:
                vac_suffix = f" &nbsp;·&nbsp; <span style='color:#f87171;'>⚠️ Gemeldet, aber Urlaub: {vac_text}</span>"
            else:
                vac_suffix = f" &nbsp;·&nbsp; <span style='color:#fb923c;'>🏖️ Urlaub: {vac_text}</span>"

    header_html = f"""
    <div class="t-header">
        <img src="{html.escape(logo_to_show)}" class="t-logo" alt="Logo" />
        <div class="t-title-wrap">
            <div class="t-title">{title_esc}{status_tag}</div>
            <div class="t-meta-clean">📅 {date_range_str} &nbsp;·&nbsp; 📍 {city}{dist_str}{dl_suffix}{vac_suffix}</div>
        </div>
    </div>
    """

    def short_day(day_val):
        if not day_val or day_val in ["-- Tag wählen --", "TBA"]:
            return "TBA"
        if day_val == "Disziplin findet nicht statt":
            return ""
        dt = get_date_for_weekday(day_val, start_date_obj, end_date_obj)
        if dt:
            w_short = {0: "Mo", 1: "Di", 2: "Mi", 3: "Do", 4: "Fr", 5: "Sa", 6: "So"}[dt.weekday()]
            return f"{w_short}, {dt.strftime('%d.%m.')}"
        return html.escape(str(day_val).split(",")[0].strip())

    disc_specs = [
        ("he", "👤 Einzel", item.get('day_he', ''), bool(item.get('reg_he', False)), bool(item.get('full_he', False)), "", item.get('placement_he', '').strip(), item.get('field_he', '').strip()),
        ("hd", "👥 Doppel", item.get('day_hd', ''), bool(item.get('reg_hd', False)), bool(item.get('full_hd', False)), item.get('partner_hd', '').strip(), item.get('placement_hd', '').strip(), item.get('field_hd', '').strip()),
        ("mx", "⚡ Mixed", item.get('day_mx', ''), bool(item.get('reg_mx', False)), bool(item.get('full_mx', False)), item.get('partner_mx', '').strip(), item.get('placement_mx', '').strip(), item.get('field_mx', '').strip()),
    ]

    disc_boxes_html = []
    for d_key, d_label, d_day, is_reg, is_full, partner, placement, field in disc_specs:
        if d_day == "Disziplin findet nicht statt":
            disc_boxes_html.append(f"""
            <div class="disc-box is-muted">
                <div class="disc-box-title">{d_label}</div>
                <div class="disc-box-day is-tba">—</div>
                <div class="disc-box-status">Entfällt</div>
            </div>
            """)
            continue

        day_txt = short_day(d_day)
        day_cls = "disc-box-day is-tba" if day_txt == "TBA" else "disc-box-day"

        dt = get_date_for_weekday(d_day, start_date_obj, end_date_obj)
        is_vac = bool(dt and dt in vacation_dates)
        other_regs = [c for c in occupied_dates.get(dt, []) if c["title"] != item.get('title')] if dt else []
        has_placement = bool(placement and placement != "-- Keine Angabe --")

        box_cls = "disc-box"
        status_txt = "Frei"

        if is_reg:
            box_cls += " is-reg"
            if d_key == "he":
                status_txt = "✓ Gemeldet"
            elif partner:
                p_dict = partners_hd if d_key == "hd" else partners_mx
                p_esc = html.escape(partner)
                if partner in p_dict and p_dict[partner]:
                    status_txt = f"<a href='{safe_url(p_dict[partner])}' target='_blank'>{p_esc}</a>"
                else:
                    status_txt = p_esc
            else:
                status_txt = "✓ Gemeldet"

            if other_regs:
                box_cls = "disc-box is-double"
                status_txt = f"Konflikt ({html.escape(other_regs[0]['city'])})"
        elif is_vac:
            box_cls += " is-vac"
            status_txt = "🏖️ Urlaub"
        elif is_full:
            box_cls += " is-muted"
            status_txt = "Voll"
        elif other_regs:
            box_cls += " is-muted"
            status_txt = f"Belegt ({html.escape(other_regs[0]['city'])})"

        if has_placement:
            p_low = placement.lower()
            if "1." in placement or "gold" in p_low: box_cls += " is-gold"
            elif "2." in placement or "silber" in p_low: box_cls += " is-silver"
            elif "3." in placement or "bronze" in p_low: box_cls += " is-bronze"
            f_str = f" ({html.escape(field)})" if field and field != "-- Feld wählen --" else ""
            status_txt = f"{html.escape(placement)}{f_str}"

        disc_boxes_html.append(f"""
        <div class="{box_cls}">
            <div class="disc-box-title">{d_label}</div>
            <div class="{day_cls}">{day_txt}</div>
            <div class="disc-box-status">{status_txt}</div>
        </div>
        """)

    trio_html = f'<div class="disc-trio">{"".join(disc_boxes_html)}</div>'

    notes_val = item.get('notes', '').strip()
    notes_html = f"<div style='font-size:0.78rem; color:#fde68a; margin-top:8px;'>🚗 {html.escape(notes_val)}</div>" if notes_val else ""

    next_opp = item.get('next_opponent', '').strip()
    last_res = item.get('last_match_result', '').strip()
    match_info_html = ""
    if next_opp:
        match_info_html += f"<div style='font-size:0.79rem; color:#86efac; margin-top:6px;'>⚔️ Nächstes Spiel: {html.escape(next_opp)}</div>"
    if last_res:
        match_info_html += f"<div style='font-size:0.79rem; color:#cbd5e1; margin-top:4px;'>📊 Letztes Spiel: {html.escape(last_res)}</div>"

    analysis = item.get('field_analysis', {})
    scouting_html = ""
    if isinstance(analysis, dict) and analysis.get("event_name"):
        ev_name = html.escape(str(analysis.get('event_name', '')))
        t_count = analysis.get("teams_count", len(analysis.get("teams", [])))
        teams = analysis.get("teams", [])

        team_cards = []
        for team_idx, t in enumerate(teams):
            d_badge = str(t.get('danger_badge') or "⚪ Unbekannt")
            is_mine = bool(t.get('is_my_team', False))

            danger_color = "#94a3b8"
            if is_mine: danger_color = "#38bdf8"
            elif "👑" in d_badge: danger_color = "#fbbf24"
            elif "🔴" in d_badge: danger_color = "#f87171"
            elif "🟢" in d_badge: danger_color = "#4ade80"
            elif "🟡" in d_badge: danger_color = "#fde047"

            seed_val = str(t.get('seed', '')).strip()
            seed_disp = f"[{html.escape(seed_val)}]" if seed_val else "Ungesetzt"
            p_list = t.get("players_info", [])

            bg_color = "rgba(56, 189, 248, 0.08)" if is_mine else ("rgba(255, 255, 255, 0.02)" if team_idx % 2 == 0 else "rgba(255, 255, 255, 0.04)")
            border_accent = "border-left: 3px solid #38bdf8;" if is_mine else ""

            player_rows_html = []
            for p in p_list:
                p_name = html.escape(str(p.get("name", "Unbekannt")))
                p_url = safe_url(p.get("profile_url", ""))
                is_me = p.get("is_me", False)
                me_badge = ' <span style="font-size:0.65rem; background:#0284c7; color:#fff; padding:1px 4px; border-radius:3px; margin-left:3px;">DU</span>' if is_me else ''
                name_disp = f"<a href='{p_url}' target='_blank' class='opp-link' style='color:#f8fafc; font-weight:700; text-decoration:none;'>{p_name}</a>{me_badge}" if p_url else f"<span style='color:#f8fafc; font-weight:700;'>{p_name}</span>{me_badge}"

                club_txt = html.escape(str(p.get("club", "-")))
                c_url = safe_url(p.get("club_url", ""))
                club_disp = f"<a href='{c_url}' target='_blank' style='color:#94a3b8; text-decoration:none;'>{club_txt}</a>" if c_url else f"{club_txt}"

                rec_disp = html.escape(str(p.get("record", "0:0")))
                rec_pill = f"<a href='{p_url}' target='_blank' class='scouting-stat-pill opp-h2h-badge' style='text-decoration:none;'>{rec_disp}</a>" if p_url else f"<span class='scouting-stat-pill'>{rec_disp}</span>"

                h2h_str = str(p.get("h2h_str", "-")).strip()
                h2h_link = safe_url(p.get("h2h_link", ""))
                if h2h_link:
                    if h2h_str != "-":
                        h2h_pill = f"<a href='{h2h_link}' target='_blank' class='scouting-stat-pill opp-h2h-badge' style='color:#38bdf8; border-color:rgba(56,189,248,0.35); font-weight:700; text-decoration:none;'>H2H {html.escape(h2h_str)} ↗</a>"
                    else:
                        h2h_pill = f"<a href='{h2h_link}' target='_blank' class='scouting-stat-pill opp-h2h-badge' style='color:#94a3b8; text-decoration:none;'>H2H ↗</a>"
                else:
                    h2h_pill = f"<span class='scouting-stat-pill' style='color:#e2e8f0; font-weight:700;'>H2H {html.escape(h2h_str)}</span>" if h2h_str != "-" else "<span class='scouting-stat-pill' style='color:#64748b;'>H2H -</span>"

                player_rows_html.append(f"""
                <div class="scouting-player-row">
                    <div class="scouting-player-info">
                        <div style="font-size: 0.82rem; line-height: 1.25; word-break: break-word;">{name_disp}</div>
                        <div style="font-size: 0.72rem; color: #94a3b8; line-height: 1.2; word-break: break-word;">{club_disp}</div>
                    </div>
                    <div class="scouting-player-stats">
                        {rec_pill}
                        {h2h_pill}
                    </div>
                </div>
                """)

            team_cards.append(f"""
            <div class="scouting-team-card" style="background: {bg_color}; {border_accent}">
                <div class="scouting-team-header">
                    <span style="font-size: 0.72rem; font-weight: 700; color: #94a3b8;">{seed_disp}</span>
                    <span style="font-size: 0.78rem; font-weight: 700; color: {danger_color};">{html.escape(d_badge)}</span>
                </div>
                {''.join(player_rows_html)}
            </div>
            """)

        teams_content = "".join(team_cards) if team_cards else "<div style='padding:8px; color:#64748b; font-size:0.82rem;'>Keine Teams erfasst</div>"

        scouting_html = f"""
        <details style="background: rgba(56, 189, 248, 0.03); border: 1px solid rgba(56, 189, 248, 0.14); border-radius: 8px; margin-top: 10px; padding: 6px 10px; cursor: pointer;">
            <summary style="font-size: 0.8rem; font-weight: 600; color: #cbd5e1; outline: none; display: flex; justify-content: space-between; align-items: center; user-select: none;">
                <span>⚔️ Gegner-Scouting: {ev_name} ({t_count} Teams)</span>
                <span style="color: #94a3b8;">▾</span>
            </summary>
            <div style="margin-top: 8px; padding-top: 8px; border-top: 1px solid rgba(255, 255, 255, 0.07);">
                {teams_content}
            </div>
        </details>
        """

    footer_html = f"""
    <div class="t-footer-clean">
        <a href="{link_url}" target="_blank" class="t-link-accent">Turnierseite ↗</a>
    </div>
    """

    html_out = f"""
    <div class="card-inner-container">
        {header_html}
        {trio_html}
        {notes_html}
        {match_info_html}
        {scouting_html}
        {footer_html}
    </div>
    """
    st.markdown(clean_html(html_out), unsafe_allow_html=True)
