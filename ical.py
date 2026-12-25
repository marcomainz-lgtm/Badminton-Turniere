"""iCal-Feed (.ics) mit den Turnieren, für die ein Spieler gemeldet ist – zum Abonnieren in Google/Apple Kalender."""
import datetime
import re

from config import PERSONAL_DEFAULTS
from parsing import parse_date_safe, is_registered


def personal_view(base_t, overlay_t):
    """Turnier aus Spielersicht: Basisdaten + persönliche Felder (Defaults, dann Overlay) – wie in der App."""
    item = dict(base_t)
    for k, default in PERSONAL_DEFAULTS.items():
        item[k] = {} if isinstance(default, dict) else default
    if isinstance(overlay_t, dict):
        item.update(overlay_t)
    return item


def feed_entries(known_tournaments, overlay):
    """Alle Turniere, für die der Spieler (laut Overlay) gemeldet ist."""
    out = {}
    for t_id, base_t in known_tournaments.items():
        if not isinstance(base_t, dict):
            continue
        item = personal_view(base_t, (overlay or {}).get(t_id))
        if is_registered(item):
            out[t_id] = item
    return out


def _escape(text):
    return (str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\n").replace("\n", "\\n"))


def _fold(line):
    """Zeilen auf max. 75 Byte kürzen (RFC 5545), ohne UTF-8-Zeichen zu zerschneiden."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    parts, cur, cur_len = [], "", 0
    limit = 75
    for ch in line:
        n = len(ch.encode("utf-8"))
        if cur_len + n > limit:
            parts.append(cur)
            cur, cur_len, limit = "", 0, 74   # Folgezeilen beginnen mit einem Leerzeichen
        cur += ch
        cur_len += n
    parts.append(cur)
    return "\r\n ".join(parts)


def _description(t):
    lines = []
    reg = []
    if t.get("reg_he"):
        reg.append("Einzel" + (f" ({t['day_he']})" if t.get("day_he") else ""))
    if t.get("reg_hd"):
        reg.append("Doppel" + (f" mit {t['partner_hd']}" if t.get("partner_hd") else "")
                   + (f" ({t['day_hd']})" if t.get("day_hd") else ""))
    if t.get("reg_mx"):
        reg.append("Mixed" + (f" mit {t['partner_mx']}" if t.get("partner_mx") else "")
                   + (f" ({t['day_mx']})" if t.get("day_mx") else ""))
    if reg:
        lines.append("Gemeldet: " + " | ".join(reg))
    if t.get("organizer") and t.get("organizer") != "Unbekannt":
        lines.append(f"Ausrichter: {t['organizer']}")
    if t.get("distance") is not None:
        lines.append(f"Entfernung: {t['distance']} km")
    if t.get("notes"):
        lines.append(f"Notiz: {t['notes']}")
    if t.get("link"):
        lines.append(f"Turnierseite: {t['link']}")
    return "\n".join(lines)


def build_ics(entries, calendar_name, now=None):
    """Erzeugt den Kalendertext. Ganztägige Termine (Start bis Ende), stabile UIDs pro Turnier."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    out = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Badminton-Turniere//DE",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape(calendar_name)}",
        "X-WR-TIMEZONE:Europe/Berlin",
        "REFRESH-INTERVAL;VALUE=DURATION:PT6H",
        "X-PUBLISHED-TTL:PT6H",
    ]
    for t_id, t in sorted(entries.items(), key=lambda kv: parse_date_safe(kv[1].get("start_date")) or datetime.date.max):
        s_dt = parse_date_safe(t.get("start_date"))
        if not s_dt:
            continue
        e_dt = parse_date_safe(t.get("end_date")) or s_dt
        city = str(t.get("city", "")).strip()
        out += [
            "BEGIN:VEVENT",
            f"UID:{re.sub(r'[^A-Za-z0-9_-]', '', str(t_id))}@badminton-turniere",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{s_dt.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{(e_dt + datetime.timedelta(days=1)).strftime('%Y%m%d')}",
            f"SUMMARY:{_escape('🏸 ' + str(t.get('title', 'Badminton Turnier')))}",
        ]
        if city and city != "Unbekannt":
            out.append(f"LOCATION:{_escape(city)}")
        desc = _description(t)
        if desc:
            out.append(f"DESCRIPTION:{_escape(desc)}")
        if str(t.get("link", "")).startswith("http"):
            out.append(f"URL:{t['link']}")
        out += ["STATUS:CONFIRMED", "TRANSP:TRANSPARENT", "END:VEVENT"]
    out.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in out) + "\r\n"


def same_content(a, b):
    """Vergleicht zwei Feeds ohne die (bei jedem Lauf neue) DTSTAMP-Zeit."""
    strip = lambda s: re.sub(r"DTSTAMP:\S+", "", s or "")
    return strip(a) == strip(b)
