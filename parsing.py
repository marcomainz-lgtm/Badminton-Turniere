"""Reine Parser- und Bewertungsfunktionen (ohne Netzwerk, ohne Streamlit) – gut testbar."""
import re
import datetime

from zoneinfo import ZoneInfo


def today_berlin():
    """Heutiges Datum in deutscher Zeit (Server/Runner laufen in UTC)."""
    return datetime.datetime.now(ZoneInfo("Europe/Berlin")).date()


# --- Bewertungsschwellen (zentral, damit sie leicht anpassbar sind) ---
TIER_ORDER = ["Kreisklasse", "Kreisliga", "Bezirksklasse", "Bezirksliga", "Landesliga", "Verbandsliga", "Oberliga"]


HARD_TIERS = {"Bezirksklasse", "Bezirksliga", "Landesliga", "Verbandsliga", "Oberliga"}


SCORE_H2H_CLEAN_WIN = 20      # nur Siege im direkten Vergleich


SCORE_H2H_WIN = 25            # mehr Siege als Niederlagen


SCORE_H2H_SPLIT = 45          # mindestens ein Sieg, aber nicht überlegen


SCORE_H2H_LOSS = 75           # nur Niederlagen


SCORE_UNKNOWN = 10


SCORE_HIGH_TIER = 70


MIN_GAMES_FOR_RATIO = 30


RATIO_STRONG = 0.55


SCORE_STRONG_RATIO = 65


BIG_RECORD_WINS = 100


SCORE_BIG_RECORD = 50


SCORE_EASY = 25


SCORE_BEATABLE = 45


SMALL_SAMPLE_MIN_WINS = 15


def parse_date_safe(date_str):
    if not date_str:
        return None
    try:
        return datetime.datetime.strptime(str(date_str).strip(), "%d.%m.%Y").date()
    except Exception:
        return None


def event_disc_key(event_name):
    if re.search(r'\b(HD|Herrendoppel|MD)\b', event_name, re.I):
        return "hd"
    if re.search(r'\b(HE|Herreneinzel|MS)\b', event_name, re.I):
        return "he"
    if re.search(r'\b(MX|Mixed|XD)\b', event_name, re.I):
        return "mx"
    return None


def clean_player_name(raw_name):
    if not raw_name:
        return ""
    return re.sub(r'\[[A-Za-z]{2,4}\]\s*', '', raw_name).strip()


def is_youth_tournament(title, tag_parts):
    u_pattern = re.compile(r'^u\d+$', re.IGNORECASE)
    for tag in tag_parts:
        if u_pattern.match(tag.strip()):
            return True
    if re.search(r'\b[uU]\d{1,2}\b', title):
        return True
    youth_keywords = ['junior', 'kids', 'küken', 'schüler', 'jugend', 'nachwuchs', 'mini-cup', 'newcomer']
    if any(kw in title.lower() for kw in youth_keywords):
        return True
    return False


def extract_field_name(text):
    t_up = text.upper()
    m_letter = re.search(r'\b([A-E])\b', t_up)
    if m_letter:
        return f"{m_letter.group(1)}-Feld"
    if "PREMIUM" in t_up:
        return "A-Feld"
    if "STANDARD" in t_up:
        return "B-Feld"
    if "BASIC" in t_up or "HOBBY" in t_up or "FUN" in t_up:
        return "C-Feld"
    m_age = re.search(r'\b(O\d{2})\b', t_up)
    if m_age:
        return m_age.group(1)
    return ""


def auto_detect_schedule_and_deadline(description_text):
    detected = {}
    if not description_text:
        return detected

    d_lower = description_text.lower()

    deadline_match = re.search(r'meldeschluss(?:\s*ist)?(?:\s*am)?[:\s]+(?:[a-zäöüß]+,?\s*)?(\d{1,2}\.\d{1,2}\.(?:\d{4})?)', d_lower)
    if deadline_match:
        detected["deadline"] = deadline_match.group(1)

    if re.search(r'(?:samstag|sa\.?)[^\n\.\;]*\b(?:herrendoppel|damendoppel|doppel|hd|dd)\b', d_lower):
        detected["day_hd"] = "Samstag"
    elif re.search(r'(?:sonntag|so\.?)[^\n\.\;]*\b(?:herrendoppel|damendoppel|doppel|hd|dd)\b', d_lower):
        detected["day_hd"] = "Sonntag"

    if re.search(r'(?:samstag|sa\.?)[^\n\.\;]*\b(?:mixed|gemischt|mx)\b', d_lower):
        detected["day_mx"] = "Samstag"
    elif re.search(r'(?:sonntag|so\.?)[^\n\.\;]*\b(?:mixed|gemischt|mx)\b', d_lower):
        detected["day_mx"] = "Sonntag"
    elif re.search(r'(?:freitag|fr\.?)[^\n\.\;]*\b(?:mixed|gemischt|mx)\b', d_lower):
        detected["day_mx"] = "Freitag"

    if re.search(r'(?:samstag|sa\.?)[^\n\.\;]*\b(?:herreneinzel|dameneinzel|einzel|he|de)\b', d_lower):
        detected["day_he"] = "Samstag"
    elif re.search(r'(?:sonntag|so\.?)[^\n\.\;]*\b(?:herreneinzel|dameneinzel|einzel|he|de)\b', d_lower):
        detected["day_he"] = "Sonntag"

    return detected


def is_valid_badminton_set(p1, p2):
    """Gültiger Badminton-Satz: 21:0–19, Verlängerung 22:20 … 29:27 oder 30:28/30:29."""
    hi, lo = max(p1, p2), min(p1, p2)
    if hi == 21:
        return lo <= 19
    if 22 <= hi <= 29:
        return lo == hi - 2
    if hi == 30:
        return lo in (28, 29)
    return False


_NOISE_PATTERNS = [
    re.compile(r'\b\d{1,2}\.\d{1,2}\.(?:\d{2,4})?'),              # Datum 04.07. / 04.07.2026
    re.compile(r'\b\d{1,2}:\d{2}\s*(?:Uhr|h)\b', re.IGNORECASE),    # 10:30 Uhr
    re.compile(r'\b\d{1,2}:\d{2}\b(?=\s*(?:Uhr|h)\b)', re.IGNORECASE),
    re.compile(r'\b(?:Court|Feld|Platz)\s*\d+', re.IGNORECASE),     # Court 21
]


def clean_badminton_scores(text, won):
    """Extrahiert bis zu drei gültige Sätze aus dem Text (Uhrzeiten, Daten und Courts werden ignoriert)."""
    for pat in _NOISE_PATTERNS:
        text = pat.sub(" ", text)
    # Zuerst nur Bindestrich-Paare (21-18); erst wenn keines gültig ist, auch ':' / Leerzeichen
    candidates = [
        re.findall(r'\b(\d{1,2})\s*-\s*(\d{1,2})\b', text),
        re.findall(r'\b(\d{1,2})\s*[-:\s]\s*(\d{1,2})\b', text),
    ]
    for raw_pairs in candidates:
        valid_sets = []
        for s1, s2 in raw_pairs:
            p1, p2 = int(s1), int(s2)
            if p1 != p2 and is_valid_badminton_set(p1, p2):
                valid_sets.append(f"{max(p1, p2)}:{min(p1, p2)}" if won else f"{min(p1, p2)}:{max(p1, p2)}")
        if valid_sets:
            return ", ".join(valid_sets[:3])
    return ""


def detect_league_tier(soup, page_text=""):
    """
    Liga-Stufe aus den Liga-/Team-Links des Profils (häufigste Stufe, bei Gleichstand die höhere).
    Nur wenn die Links keine Stufe nennen, wird – wie früher – der Seitentext durchsucht.
    """
    counts = {}
    for a in soup.find_all('a', href=re.compile(r'league|team|club', re.I)):
        t = a.get_text(" ").lower()
        for tier in TIER_ORDER:
            if tier.lower() in t:
                counts[tier] = counts.get(tier, 0) + 1
    if counts:
        return max(counts, key=lambda k: (counts[k], TIER_ORDER.index(k)))
    low = page_text.lower()
    for tier in reversed(TIER_ORDER):
        if tier.lower() in low:
            return tier
    return ""


_DISC_PATTERNS = [
    ("MX", re.compile(r'\b(?:Mixed|Gemischt)\b', re.I), re.compile(r'\b(?:MX|XD|GD)\b')),
    ("HE", re.compile(r'\b(?:Herreneinzel|Einzel)\b', re.I), re.compile(r'\b(?:HE|MS)\b')),
    ("HD", re.compile(r'\b(?:Herrendoppel|Doppel)\b', re.I), re.compile(r'\b(?:HD|MD)\b')),
]


def detect_tournament_discipline(match_box, my_row, match_text, player_cfg):
    """
    Disziplin eines Turnierspiels: 1) Stichwörter im Spiel-/Überschriftentext,
    2) Struktur (1 Spieler = Einzel), 3) Partner aus der Mixed-Partner-Liste der Config.
    """
    ctx = match_text
    heading = match_box.find_previous(['h2', 'h3', 'h4']) if match_box is not None else None
    if heading is not None:
        ctx += " " + heading.get_text(" ")
    for disc, word_re, abbr_re in _DISC_PATTERNS:
        if word_re.search(ctx) or abbr_re.search(ctx):
            return disc

    names = [clean_player_name(a.get_text().strip()) for a in my_row.find_all('a')]
    if len(names) <= 1:
        return "HE"
    mixed = {n.lower() for n in player_cfg.get("mixed_partners", [])}
    for n in names:
        if n.lower() in mixed and not any(p.search(n) for p in player_cfg["patterns"]):
            return "MX"
    return "HD"


def evaluate_single_player(details, h2h_matches):
    if len(h2h_matches) > 0:
        h2h_wins = sum(1 for m in h2h_matches if m["won"])
        h2h_losses = len(h2h_matches) - h2h_wins
        if h2h_wins > h2h_losses and h2h_losses == 0:
            return "🟢 Pflichtsieg", SCORE_H2H_CLEAN_WIN
        elif h2h_wins > h2h_losses:
            return "🟢 Pflichtsieg", SCORE_H2H_WIN
        elif h2h_wins >= 1:
            return "🟡 Schlagbar", SCORE_H2H_SPLIT
        elif h2h_losses > 0:
            return "🔴 Wird schwer", SCORE_H2H_LOSS

    rec_str = details.get("record", "0:0")
    tier = details.get("league_tier", "")

    if rec_str in ["0:0", "-", ""]:
        return "⚪ Unbekannt", SCORE_UNKNOWN

    w_val, l_val = 0, 0
    if ":" in rec_str:
        try:
            parts = rec_str.split(":")
            w_val, l_val = int(parts[0]), int(parts[1])
        except ValueError:
            pass

    total_games = w_val + l_val

    if tier in HARD_TIERS:
        return "🔴 Wird schwer", SCORE_HIGH_TIER

    if total_games >= MIN_GAMES_FOR_RATIO:
        win_ratio = w_val / total_games if total_games > 0 else 0
        if win_ratio > RATIO_STRONG:
            return "🔴 Wird schwer", SCORE_STRONG_RATIO
        elif w_val < l_val:
            if w_val >= BIG_RECORD_WINS and l_val <= (w_val * 2):
                return "🟡 Schlagbar", SCORE_BIG_RECORD
            else:
                return "🟢 Pflichtsieg", SCORE_EASY
    else:
        if w_val > l_val and w_val >= SMALL_SAMPLE_MIN_WINS:
            return "🟡 Schlagbar", SCORE_BEATABLE
        else:
            return "🟢 Pflichtsieg", SCORE_EASY

    return "🟡 Schlagbar", SCORE_BEATABLE


def parse_deadline(deadline_str, start_date_str=None):
    """
    Meldeschluss-Text ("04.07." oder "04.07.2026") -> date. Fehlt das Jahr, wird es aus dem
    Turnierstart abgeleitet (liegt der Meldeschluss dann nach dem Start, gilt das Vorjahr).
    """
    m = re.search(r'(\d{1,2})\.(\d{1,2})\.(\d{4})?', str(deadline_str or ""))
    if not m:
        return None
    day, month, year = int(m.group(1)), int(m.group(2)), m.group(3)
    start = parse_date_safe(start_date_str) if start_date_str else None
    if isinstance(start, datetime.datetime):
        start = start.date()
    try:
        if year:
            return datetime.date(int(year), month, day)
        base_year = start.year if start else today_berlin().year
        dl = datetime.date(base_year, month, day)
        if start and dl > start:
            dl = datetime.date(base_year - 1, month, day)
        return dl
    except ValueError:
        return None


def parse_update_timestamp(text):
    """"20.12.2026 um 06:05 Uhr" / "20.12.2026, 06:05 Uhr" -> Datum/Zeit (Europe/Berlin) oder None."""
    m = re.search(r'(\d{2})\.(\d{2})\.(\d{4}).*?(\d{2}):(\d{2})', str(text or ""))
    if not m:
        return None
    d, mo, y, h, mi = map(int, m.groups())
    try:
        return datetime.datetime(y, mo, d, h, mi, tzinfo=ZoneInfo("Europe/Berlin"))
    except ValueError:
        return None


STALE_AFTER_HOURS = 48


def is_stale(update_text, now=None, max_hours=STALE_AFTER_HOURS):
    """True, wenn der Stand älter als max_hours ist (unbekannte Zeit gilt NICHT als veraltet)."""
    ts = parse_update_timestamp(update_text)
    if ts is None:
        return False
    now = now or datetime.datetime.now(ZoneInfo("Europe/Berlin"))
    return (now - ts) > datetime.timedelta(hours=max_hours)


def is_registered(t):
    """True, wenn der Spieler für das Turnier (in irgendeiner Disziplin) gemeldet ist."""
    return bool(t.get("registered")) or any(t.get(k) for k in ("reg_he", "reg_hd", "reg_mx"))
