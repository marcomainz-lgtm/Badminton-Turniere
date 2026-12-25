"""Analyse-Tab: KPIs, Saisonverlauf, Städte, Gegnerstatistik."""
import datetime
import plotly.graph_objects as go
import html
import pandas as pd
import re
import streamlit as st
import urllib.parse
from parsing import today_berlin
from ui_common import clean_html, safe_url


# --- HILFSFUNKTION: ECHTE GESPIELTE TURNIERE ---
def get_played_tournaments(df, today):
    def is_played_row(row):
        is_reg = bool(row.get('registered', False))
        has_result = bool(
            (row.get('placement_he') and row.get('placement_he') != "-- Keine Angabe --") or
            (row.get('placement_hd') and row.get('placement_hd') != "-- Keine Angabe --") or
            (row.get('placement_mx') and row.get('placement_mx') != "-- Keine Angabe --") or
            (row.get('placement') and row.get('placement') != "-- Keine Angabe --") or
            row.get('result')
        )
        is_past = row.get('End_Date_Obj') and row.get('End_Date_Obj') < today
        return is_reg and (is_past or has_result)

    played_mask = df.apply(is_played_row, axis=1)
    df_played = df[played_mask].copy()
    if not df_played.empty:
        df_played = df_played.drop_duplicates(subset=['id'])
    return df_played


# --- ANALYSE KPI KACHELN ---
def render_analysis_kpis(df, today, opp_history):
    df_played = get_played_tournaments(df, today)

    golds = silvers = bronzes = 0
    disc_counts = {"Einzel": 0, "Doppel": 0, "Mixed": 0}
    total_km = 0

    for _, row in df_played.iterrows():
        d = row.get('distance')
        if pd.notnull(d):
            try:
                total_km += int(d) * 2
            except Exception:
                pass

        if row.get('reg_he') or (row.get('placement_he') and row.get('placement_he') != "-- Keine Angabe --"):
            disc_counts["Einzel"] += 1
        if row.get('reg_hd') or (row.get('placement_hd') and row.get('placement_hd') != "-- Keine Angabe --"):
            disc_counts["Doppel"] += 1
        if row.get('reg_mx') or (row.get('placement_mx') and row.get('placement_mx') != "-- Keine Angabe --"):
            disc_counts["Mixed"] += 1

        for p_col in ['placement_he', 'placement_hd', 'placement_mx']:
            p = str(row.get(p_col, '')).lower()
            if "1." in p or "gold" in p: golds += 1
            elif "2." in p or "silber" in p: silvers += 1
            elif "3." in p or "bronze" in p: bronzes += 1

    total_medals = golds + silvers + bronzes

    total_w = total_l = 0
    for matches in opp_history.values():
        w = sum(1 for m in matches if m.get("won"))
        total_w += w
        total_l += len(matches) - w
    total_matches = total_w + total_l
    win_pct = f"{int(round((total_w / total_matches) * 100))}%" if total_matches > 0 else "-"

    top_disc = max(disc_counts.items(), key=lambda x: x[1])
    top_disc_val = top_disc[0] if top_disc[1] > 0 else "-"
    top_disc_sub = f"{top_disc[1]} Teilnahmen" if top_disc[1] > 0 else "Noch keine Daten"

    kpi_html = f"""
    <div class="kpi-grid">
        <div class="kpi-tile">
            <div class="kpi-label">🏆 Medaillen</div>
            <div class="kpi-value">{total_medals}</div>
            <div class="kpi-sub">🥇 {golds} &nbsp;🥈 {silvers} &nbsp;🥉 {bronzes}</div>
        </div>
        <div class="kpi-tile">
            <div class="kpi-label">📈 Siegquote (H2H)</div>
            <div class="kpi-value">{win_pct}</div>
            <div class="kpi-sub">{total_w} Siege / {total_l} Niederlagen</div>
        </div>
        <div class="kpi-tile">
            <div class="kpi-label">🚗 Saison-Strecke</div>
            <div class="kpi-value">{total_km:,} km</div>
            <div class="kpi-sub">Hin & Rück ({len(df_played)} Turniere)</div>
        </div>
        <div class="kpi-tile">
            <div class="kpi-label">🎯 Top-Disziplin</div>
            <div class="kpi-value">{top_disc_val}</div>
            <div class="kpi-sub">{top_disc_sub}</div>
        </div>
    </div>
    """.replace(",", ".")
    st.markdown(clean_html(kpi_html), unsafe_allow_html=True)


# --- INTERAKTIVE FORMKURVE ---
def render_season_chart(df, today):
    df_played = get_played_tournaments(df, today)
    total_played = len(df_played)

    records = []
    for _, row in df_played.iterrows():
        s_date = row.get('Start_Date_Obj')
        if pd.isnull(s_date):
            continue
        title = row.get('title', 'Turnier')
        city = row.get('city', '')

        for d_key, d_label, p_field in [('he', 'Einzel', ''), ('hd', 'Doppel', 'partner_hd'), ('mx', 'Mixed', 'partner_mx')]:
            p_val = row.get(f'placement_{d_key}', '').strip()
            f_val = row.get(f'field_{d_key}', '').strip()
            if p_val and p_val != "-- Keine Angabe --":
                records.append({
                    "date": s_date, "title": title, "city": city,
                    "disc": d_label, "placement": p_val,
                    "field": f_val if f_val != "-- Feld wählen --" else "",
                    "partner": row.get(p_field, '').strip() if p_field else ""
                })

    if not records:
        st.info("Noch keine Ergebnisse im Saisontagebuch eingetragen.")
        return

    df_chart = pd.DataFrame(records).sort_values(by="date", ascending=True)

    def normalize_placement_for_axis(p):
        p_lower = p.lower()
        if "1." in p or "gold" in p_lower: return "🥇 1. Platz"
        if "2." in p or "silber" in p_lower: return "🥈 2. Platz"
        if "3." in p or "bronze" in p_lower: return "🥉 3. Platz"
        if "4." in p: return "🏅 4. Platz"
        if any(k in p_lower for k in ["5.", "6.", "7.", "8.", "viertel", "vf", "5–8", "5-8", "5 bis 8"]): return "Platz 5 bis 8 / VF"
        if any(k in p_lower for k in ["9.", "10.", "11.", "12.", "13.", "14.", "15.", "16.", "achtel", "9–16", "9-16", "9 bis 16"]): return "Platz 9 bis 16"
        return "Vorrunde"

    df_chart["axis_placement"] = df_chart["placement"].apply(normalize_placement_for_axis)

    gold_cnt = sum(1 for p in df_chart["placement"] if "1." in p or "Gold" in p)
    silver_cnt = sum(1 for p in df_chart["placement"] if "2." in p or "Silber" in p)
    bronze_cnt = sum(1 for p in df_chart["placement"] if "3." in p or "Bronze" in p)

    y_categories = ["Vorrunde", "Platz 9 bis 16", "Platz 5 bis 8 / VF", "🏅 4. Platz", "🥉 3. Platz", "🥈 2. Platz", "🥇 1. Platz"]
    for p in df_chart["axis_placement"].unique():
        if p not in y_categories:
            y_categories.insert(0, p)

    colors = {"Einzel": "#22d3ee", "Doppel": "#4ade80", "Mixed": "#c084fc"}
    fig = go.Figure()

    for disc_name in ["Einzel", "Doppel", "Mixed"]:
        disc_data = df_chart[df_chart["disc"] == disc_name]
        if disc_data.empty:
            continue
        hover_texts = []
        for _, r in disc_data.iterrows():
            field_str = f" • {r['field']}" if r['field'] else ""
            partner_str = f"<br>👥 Partner: <b>{r['partner']}</b>" if r['partner'] else ""
            hover_texts.append(
                f"<span style='font-size:12px; font-weight:700; color:{colors[disc_name]};'>{disc_name} • {r['placement']}</span>"
                f"<span style='color:#94a3b8;'>{field_str}</span><br>"
                f"<span style='font-size:11px; color:#f8fafc;'>🏸 {r['title']} ({r['city']})</span><br>"
                f"<span style='font-size:10px; color:#64748b;'>📅 {r['date'].strftime('%d.%m.%Y')}</span>{partner_str}"
            )

        fig.add_trace(go.Scatter(
            x=disc_data["date"], y=disc_data["axis_placement"], mode="lines+markers", name=disc_name,
            line=dict(color=colors[disc_name], width=2.5, shape="spline", smoothing=1.2),
            marker=dict(size=8.0, symbol="circle", color=colors[disc_name], line=dict(color="#12161f", width=2)),
            text=hover_texts, hoverinfo="text"
        ))

    min_date, max_date = df_chart["date"].min(), df_chart["date"].max()
    y_start = min_date.year if pd.notnull(min_date) else today_berlin().year
    y_end = max_date.year if pd.notnull(max_date) else y_start + 1

    tickvals, ticktext = [], []
    month_labels = ["JAN", "FEB", "MÄR", "APR", "MAI", "JUN", "JUL", "AUG", "SEP", "OKT", "NOV", "DEZ"]
    for y in range(y_start, y_end + 1):
        for m in range(1, 13):
            tickvals.append(datetime.date(y, m, 1))
            ticktext.append(f"{month_labels[m-1]} '{str(y)[2:]}")

    fig.update_layout(
        height=200, margin=dict(l=5, r=5, t=5, b=5), autosize=True, showlegend=False,
        yaxis=dict(categoryorder="array", categoryarray=y_categories, gridcolor="rgba(255, 255, 255, 0.06)", zeroline=False, fixedrange=True, tickfont=dict(color="#94a3b8", size=10, family="Inter, -apple-system, sans-serif")),
        xaxis=dict(tickmode="array", tickvals=tickvals, ticktext=ticktext, gridcolor="rgba(255, 255, 255, 0.04)", zeroline=False, fixedrange=True, tickfont=dict(color="#94a3b8", size=9.5, family="Inter, -apple-system, sans-serif")),
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(bgcolor="#1e293b", bordercolor="rgba(255, 255, 255, 0.15)", font_size=12, font_family="Inter, -apple-system, sans-serif")
    )

    header_year_str = f"{y_start}" if y_start == y_end else f"{y_start}/{y_end}"
    st.markdown(
        clean_html(f"""
        <div class="zeit-header-title">
            <span>Formkurve {header_year_str}</span>
            <span style="font-size:0.75rem; color:#94a3b8; font-weight:normal; text-transform:none;">
                <span style="color:#22d3ee;">●</span> HE &nbsp;<span style="color:#4ade80;">●</span> HD &nbsp;<span style="color:#c084fc;">●</span> MX
            </span>
        </div>
        <div class="zeit-hero-number">{total_played} Turniere</div>
        <div class="zeit-hero-sub">Gespielte Turniere im Jahresverlauf</div>
        <div class="zeit-kpi-row" style="margin-bottom: 6px;">
            <span class="zeit-kpi-tag" style="border-color: #f59e0b; color: #fbbf24;">🥇 {gold_cnt}x Gold</span>
            <span class="zeit-kpi-tag" style="border-color: #94a3b8; color: #e2e8f0;">🥈 {silver_cnt}x Silber</span>
            <span class="zeit-kpi-tag" style="border-color: #ea580c; color: #fdba74;">🥉 {bronze_cnt}x Bronze</span>
        </div>
        """),
        unsafe_allow_html=True
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False, "scrollZoom": False, "doubleClick": False})


# --- AUSTRAGUNGSORTE ---
def render_city_hotspots(df, today):
    df_played = get_played_tournaments(df, today)
    total_played = len(df_played)

    city_stats = {}
    for _, row in df_played.iterrows():
        raw_city = str(row.get('city', 'Unbekannt')).strip()
        if not raw_city or raw_city == "Unbekannt":
            continue
        clean_c = re.sub(r'^\d+\s*', '', raw_city).strip()
        dist = row.get('distance')
        if clean_c not in city_stats:
            city_stats[clean_c] = {"count": 0, "dist": dist, "golds": 0, "silvers": 0, "bronzes": 0}
        city_stats[clean_c]["count"] += 1
        if dist is not None and city_stats[clean_c]["dist"] is None:
            city_stats[clean_c]["dist"] = dist

        all_p = [str(row.get(f'placement_{d}', '')) for d in ['he', 'hd', 'mx']] + [str(row.get('placement', '')), str(row.get('result', ''))]
        for p in all_p:
            p_l = p.lower()
            if "1." in p or "gold" in p_l: city_stats[clean_c]["golds"] += 1
            elif "2." in p or "silber" in p_l: city_stats[clean_c]["silvers"] += 1
            elif "3." in p or "bronze" in p_l: city_stats[clean_c]["bronzes"] += 1

    if not city_stats:
        st.info("Noch keine teilgenommenen Turniere mit Spielort erfasst.")
        return

    sorted_cities = sorted(city_stats.items(), key=lambda x: x[1]["count"], reverse=True)
    max_count = sorted_cities[0][1]["count"] if sorted_cities else 1
    bar_colors = ["#22d3ee", "#4ade80", "#f59e0b", "#c084fc", "#38bdf8", "#34d399", "#a78bfa", "#f43f5e"]

    rows_html = []
    for idx, (c_name, s) in enumerate(sorted_cities):
        color = bar_colors[idx % len(bar_colors)]
        pct = max(12, int((s["count"] / max_count) * 100))
        dist_str = f"{s['dist']} km" if s['dist'] is not None else ("Basis" if c_name == "Langenfeld" else "")
        dist_span = f'<span style="font-size:0.72rem; color:#64748b; font-weight:normal; margin-left:4px;">({dist_str})</span>' if dist_str else ""

        medals = []
        if s["golds"] > 0: medals.append(f"🥇{s['golds']}")
        if s["silvers"] > 0: medals.append(f"🥈{s['silvers']}")
        if s["bronzes"] > 0: medals.append(f"🥉{s['bronzes']}")
        medals_str = " ".join(medals)

        t_word = "Turniere" if s["count"] > 1 else "Turnier"
        count_display = f"{s['count']} {t_word}"
        if medals_str:
            count_display += f" &nbsp;<span style='font-size:0.75rem;'>• {medals_str}</span>"

        rows_html.append(f"""
        <div style="margin-bottom: 9px;">
            <div style="display:flex; justify-content:space-between; align-items:center; font-size:0.83rem; margin-bottom:3px; font-family:'Inter', sans-serif;">
                <span style="font-weight:700; color:#f8fafc;">{c_name}{dist_span}</span>
                <span style="font-weight:700; font-size:0.78rem; color:#cbd5e1;">{count_display}</span>
            </div>
            <div style="background:rgba(255, 255, 255, 0.07); border-radius:9999px; height:6px; overflow:hidden;">
                <div style="width:{pct}%; background-color:{color}; height:100%; border-radius:9999px; box-shadow:0 0 8px {color}66;"></div>
            </div>
        </div>
        """)

    card_html = f"""
    <div class="zeit-header-title"><span>Austragungsorte • Ranking</span></div>
    <div class="zeit-hero-number">{len(city_stats)} Städte</div>
    <div class="zeit-hero-sub">{total_played} gespielte Turniere in {len(city_stats)} Städten</div>
    <div style="margin-top: 10px;">{''.join(rows_html)}</div>
    """
    st.markdown(clean_html(card_html), unsafe_allow_html=True)


# --- GEGNER-BILANZ & DURCHSUCHBARE KONKURRENTEN-LISTE ---
def render_opponents_stats(opp_history, player_cfg, player_records):
    if not opp_history:
        st.info("Noch keine Gegner-Historie verfügbar.")
        return

    my_mid = player_cfg.get("member_id") or player_records.get(player_cfg["display_name"], {}).get("member_id", "")
    org_code = player_cfg.get("org_code", "E3B0DC28-EDDE-426A-9DD9-600D26DCF680")
    records_lower = {k.lower(): v for k, v in player_records.items() if isinstance(v, dict)}

    opp_stats = []
    for opp_name, matches in opp_history.items():
        wins = sum(1 for m in matches if m.get("won"))
        losses = len(matches) - wins
        total = wins + losses
        if total == 0:
            continue
        opp_stats.append({
            "name": opp_name, "wins": wins, "losses": losses,
            "total": total, "win_ratio": wins / total, "diff": wins - losses, "matches": matches
        })

    if not opp_stats:
        st.info("Keine Begegnungen im Match-Archiv gefunden.")
        return

    favs = sorted([o for o in opp_stats if o["wins"] > 0], key=lambda x: (x["wins"], x["diff"], x["win_ratio"]), reverse=True)[:5]
    nemeses = sorted([o for o in opp_stats if o["losses"] > 0], key=lambda x: (x["losses"], -x["diff"], -x["win_ratio"]), reverse=True)[:5]

    def build_list_html(items, is_fav=True, show_rank=True):
        if not items:
            return "<div style='color:#64748b; font-size:0.8rem; padding:6px 0;'>Noch keine Daten vorhanden</div>"
        rows = []
        for i, o in enumerate(items):
            if is_fav is None:
                color = "#4ade80" if o['wins'] > o['losses'] else ("#f87171" if o['losses'] > o['wins'] else "#fde047")
            else:
                color = "#4ade80" if is_fav else "#f87171"

            score_txt = f"{o['wins']}:{o['losses']}"
            raw_name = o['name']
            name_txt = html.escape(raw_name)

            rec_info = player_records.get(raw_name) or records_lower.get(raw_name.lower(), {})
            prof_url = rec_info.get("profile_url", "") or f"https://dbv.turnier.de/find/player?q={urllib.parse.quote(raw_name)}"
            opp_mid = rec_info.get("member_id", "")

            h2h_url = f"https://dbv.turnier.de/head-2-head?OrganizationCode={org_code}&T1P1MemberID={opp_mid}&T2P1MemberID={my_mid}" if (opp_mid and my_mid) else ""
            match_summary = " | ".join(f"{'S' if m.get('won') else 'N'} ({m.get('discipline', '')}): {m.get('score', '')}" for m in o.get("matches", [])[:4])
            safe_tooltip = html.escape(match_summary) if match_summary else "Direkten Vergleich auf turnier.de öffnen"

            prefix = f"{i+1}. " if show_rank else ""
            name_html = f"<a href='{safe_url(prof_url)}' target='_blank' class='opp-link' style='color:#f8fafc; font-weight:600; text-decoration:none;' title='Spielerprofil von {name_txt} öffnen'>{prefix}{name_txt}</a>"
            target_url = safe_url(h2h_url or prof_url)
            arrow = " ↗" if h2h_url else ""
            score_html = (
                f"<a href='{target_url}' target='_blank' class='opp-h2h-badge' "
                f"style='color:{color}; font-weight:700; font-size:0.82rem; background:rgba(255,255,255,0.04); "
                f"border:1px solid rgba(255,255,255,0.08); padding:2px 8px; border-radius:4px; text-decoration:none;' "
                f"title='{safe_tooltip}'>{score_txt}{arrow}</a>"
            )
            rows.append(f"""
            <div style="display:flex; justify-content:space-between; align-items:center; padding:5px 0; border-bottom:1px solid rgba(255,255,255,0.05); font-size:0.83rem;">
                {name_html}
                {score_html}
            </div>
            """)
        return "".join(rows)

    favs_html = build_list_html(favs, is_fav=True)
    nemeses_html = build_list_html(nemeses, is_fav=False)
    total_opps = len(opp_stats)

    card_html = f"""
    <div class="zeit-header-title">
        <span>Gegner-Bilanz • Head-to-Head</span>
        <span class="zeit-kpi-tag" style="border-color:#22d3ee; color:#22d3ee;">Klick auf Name / Bilanz</span>
    </div>
    <div class="zeit-hero-number">{total_opps} Konkurrenten</div>
    <div class="zeit-hero-sub">Klick auf den Namen öffnet das Profil, Klick auf die Bilanz den direkten Vergleich</div>
    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-top: 14px;">
        <div style="background: rgba(255,255,255,0.02); padding: 10px 12px; border-radius: 8px; border: 1px solid rgba(74, 222, 128, 0.2);">
            <div style="font-size:0.76rem; font-weight:700; color:#4ade80; text-transform:uppercase; margin-bottom:6px;">🟢 Lieblingsgegner (Top 5)</div>
            {favs_html}
        </div>
        <div style="background: rgba(255,255,255,0.02); padding: 10px 12px; border-radius: 8px; border: 1px solid rgba(248, 113, 113, 0.2);">
            <div style="font-size:0.76rem; font-weight:700; color:#f87171; text-transform:uppercase; margin-bottom:6px;">🔴 Angstgegner (Flop 5)</div>
            {nemeses_html}
        </div>
    </div>
    """
    st.markdown(clean_html(card_html), unsafe_allow_html=True)

    with st.expander(f"🔍 Alle {total_opps} Konkurrenten durchsuchen", expanded=False):
        opp_q = st.text_input("Gegnername suchen", placeholder="Name eingeben...", key=f"opp_search_{player_cfg['key']}", label_visibility="collapsed").strip().lower()
        filtered_opps = sorted(
            [o for o in opp_stats if not opp_q or opp_q in o["name"].lower()],
            key=lambda x: (x["total"], x["wins"]),
            reverse=True
        )[:30]
        if filtered_opps:
            st.markdown(clean_html(build_list_html(filtered_opps, is_fav=None, show_rank=False)), unsafe_allow_html=True)
        else:
            st.caption("Kein passender Gegner gefunden.")
