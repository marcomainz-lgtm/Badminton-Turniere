"""Gemeinsame Hilfsfunktionen und Auswahllisten der Oberfläche."""
import datetime
import html
import pandas as pd
import re
from config import PERSONAL_DEFAULTS  # noqa: F401  (re-export für die App)


# --- HILFSFUNKTION FÜR SAUBERES HTML-RENDERING ---
def clean_html(html_str: str) -> str:
    return re.sub(r'\s+', ' ', html_str).strip()


def safe_url(url) -> str:
    """Erlaubt nur http(s)-Links und escaped sie für die Verwendung in HTML-Attributen."""
    u = str(url or "").strip()
    if not re.match(r'^https?://', u, re.IGNORECASE):
        return ""
    return html.escape(u, quote=True)


DEFAULT_LOGO = "https://content.tournamentsoftware.com/images/club/72FB92A4-34AF-41F1-8A4E-BBD56634E66E.jpg"


PLACEMENT_OPTIONS = [
    "-- Keine Angabe --",
    "🥇 1. Platz",
    "🥈 2. Platz",
    "🥉 3. Platz",
    "🏅 4. Platz",
    "5. Platz",
    "6. Platz",
    "7. Platz",
    "8. Platz",
    "Platz 5 bis 8 / VF",
    "Platz 9 bis 16",
    "Vorrunde",
    "✍️ Eigene Angabe..."
]


FIELD_OPTIONS = [
    "-- Feld wählen --",
    "A-Feld",
    "B-Feld",
    "C-Feld",
    "Sonstiges"
]


def get_tournament_day_options(start_date_obj, end_date_obj):
    weekday_names = {0: "Montag", 1: "Dienstag", 2: "Mittwoch", 3: "Donnerstag", 4: "Freitag", 5: "Samstag", 6: "Sonntag"}
    options = ["-- Tag wählen --", "Disziplin findet nicht statt"]
    if pd.isnull(start_date_obj) or pd.isnull(end_date_obj):
        return options
    num_days = max(0, (end_date_obj - start_date_obj).days + 1)
    for i in range(min(num_days, 14)):
        current_date = start_date_obj + datetime.timedelta(days=i)
        day_name = weekday_names[current_date.weekday()]
        options.append(f"{day_name}, {current_date.strftime('%d.%m.')}")
    return options


def get_date_for_weekday(day_selection, start_date_obj, end_date_obj):
    if not day_selection or day_selection in ["-- Tag wählen --", "Keine Angabe", "Disziplin findet nicht statt", ""]:
        return None
    if pd.isnull(start_date_obj) or pd.isnull(end_date_obj):
        return None
    weekday_names = {0: "Montag", 1: "Dienstag", 2: "Mittwoch", 3: "Donnerstag", 4: "Freitag", 5: "Samstag", 6: "Sonntag"}
    try:
        num_days = max(0, (end_date_obj - start_date_obj).days + 1)
        for i in range(min(num_days, 14)):
            current_date = start_date_obj + datetime.timedelta(days=i)
            day_name = weekday_names[current_date.weekday()]
            current_day_str = f"{day_name}, {current_date.strftime('%d.%m.')}"
            if day_selection == current_day_str or day_selection == day_name:
                return current_date
    except Exception:
        pass
    return None


def tournament_days(start_date_obj, end_date_obj, limit=14):
    """Alle Tage eines Turniers (max. limit)."""
    if pd.isnull(start_date_obj) or pd.isnull(end_date_obj):
        return []
    return [start_date_obj + datetime.timedelta(days=i)
            for i in range(min(max(0, (end_date_obj - start_date_obj).days + 1), limit))]


def format_vacation_overlap(days):
    """[12.7., 13.7., 14.7., 20.7.] -> "12.–14.07., 20.07." (zusammenhängende Tage werden gruppiert)."""
    days = sorted(set(days))
    if not days:
        return ""
    groups, cur = [], [days[0]]
    for d in days[1:]:
        if (d - cur[-1]).days == 1:
            cur.append(d)
        else:
            groups.append(cur)
            cur = [d]
    groups.append(cur)
    parts = []
    for g in groups:
        if len(g) == 1:
            parts.append(g[0].strftime("%d.%m."))
        elif g[0].month == g[-1].month:
            parts.append(f"{g[0].strftime('%d.')}–{g[-1].strftime('%d.%m.')}")
        else:
            parts.append(f"{g[0].strftime('%d.%m.')}–{g[-1].strftime('%d.%m.')}")
    return ", ".join(parts)


def can_still_register(item, vacation_dates, occupied_dates):
    start_date_obj = item['Start_Date_Obj']
    end_date_obj = item['End_Date_Obj']
    if pd.isnull(start_date_obj) or pd.isnull(end_date_obj):
        return True

    disciplines = [
        ('he', item.get('day_he', ''), bool(item.get('reg_he', False)), bool(item.get('full_he', False))),
        ('hd', item.get('day_hd', ''), bool(item.get('reg_hd', False)), bool(item.get('full_hd', False))),
        ('mx', item.get('day_mx', ''), bool(item.get('reg_mx', False)), bool(item.get('full_mx', False))),
    ]

    for key, day_val, is_reg, is_full in disciplines:
        if day_val == "Disziplin findet nicht statt" or is_full or is_reg:
            continue
        if not day_val or day_val in ["-- Tag wählen --", "TBA", "Keine Angabe"]:
            # Tag noch unbekannt: nur dann "frei", wenn nicht das ganze Turnier im Urlaub liegt
            all_days = tournament_days(start_date_obj, end_date_obj)
            if all_days and all(d in vacation_dates for d in all_days):
                continue
            return True
        dt = get_date_for_weekday(day_val, start_date_obj, end_date_obj)
        if dt:
            if dt in vacation_dates:
                continue
            has_other_conflict = any(c["title"] != item["title"] for c in occupied_dates.get(dt, []))
            if has_other_conflict:
                continue
            return True
        else:
            all_days = tournament_days(start_date_obj, end_date_obj)
            if all_days and all(d in vacation_dates for d in all_days):
                continue
            return True
    return False
