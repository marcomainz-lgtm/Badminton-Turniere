import os
import json
import re
import time
import copy
import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
from requests.adapters import HTTPAdapter
from bs4 import BeautifulSoup
import urllib.parse
from gist_db import load_gist_file, save_gist_file
import datetime
from zoneinfo import ZoneInfo

try:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    GCAL_AVAILABLE = True
except ImportError:
    GCAL_AVAILABLE = False

NTFY_TOPIC = "my_badminton_tournaments_40764_v2"
DB_FILE = "known_tournaments.json"
OPPONENTS_FILE = "opponent_history.json"
PLAYER_RECORDS_FILE = "player_records.json"
PASCAL_OVERLAY_FILE = "player_data_pascal.json"

UUID_PATTERN = re.compile(r'([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})')

PLAYERS_CONFIG = {
    "marco": {
        "key": "marco",
        "display_name": "Marco Mainz",
        "first_name": "Marco",
        "last_name": "Mainz",
        "club": "FC Langenfeld",
        "member_id": "01-166428",
        "org_code": "E3B0DC28-EDDE-426A-9DD9-600D26DCF680",
        "profile_url": "https://dbv.turnier.de/player-profile/68c830e9-afd8-4adb-bb6a-22a84a98a64b",
        "patterns": [
            re.compile(r'\bMarco\s+Mainz\b', re.IGNORECASE),
            re.compile(r'\bMainz[,\s]+Marco\b', re.IGNORECASE)
        ],
        "league_urls": [
            "https://dbv.turnier.de/sport/league/player?id=925D6245-1FA1-496D-9810-1439487E5801&player=18943",
            "https://dbv.turnier.de/sport/league/player?id=066F2F48-EF43-47A8-999F-A2021BE81D09&player=21844"
        ],
        "tournament_profile_urls": [
            "https://dbv.turnier.de/player-profile/68c830e9-afd8-4adb-bb6a-22a84a98a64b/tournaments",
            "https://dbv.turnier.de/player-profile/68c830e9-afd8-4adb-bb6a-22a84a98a64b/tournaments/2025"
        ],
        "opponents_file": "opponent_history.json",
        "last_update_file": "last_update.json",
        "enable_gcal": True,
        "ntfy_topic": NTFY_TOPIC,
    },
    "pascal": {
        "key": "pascal",
        "display_name": "Pascal Ziehe",
        "first_name": "Pascal",
        "last_name": "Ziehe",
        "club": "FC Langenfeld",
        "member_id": "",
        "org_code": "E3B0DC28-EDDE-426A-9DD9-600D26DCF680",
        "profile_url": "https://dbv.turnier.de/player-profile/6c7076f7-d154-4a45-ad71-0b6e2d747b2b",
        "patterns": [
            re.compile(r'\bPascal\s+Ziehe\b', re.IGNORECASE),
            re.compile(r'\bZiehe[,\s]+Pascal\b', re.IGNORECASE)
        ],
        "league_urls": [],
        "tournament_profile_urls": [
            "https://dbv.turnier.de/player-profile/6c7076f7-d154-4a45-ad71-0b6e2d747b2b/tournaments",
            "https://dbv.turnier.de/player-profile/6c7076f7-d154-4a45-ad71-0b6e2d747b2b/tournaments/2025"
        ],
        "overlay_file": PASCAL_OVERLAY_FILE,
        "opponents_file": "opponent_history_pascal.json",
        "last_update_file": "last_update_pascal.json",
        "enable_gcal": False,
        "ntfy_topic": "",
    }
}

PLAYER_CONFIG = PLAYERS_CONFIG["marco"]

IGNORE_OPPONENT_WORDS = {
    'gruppe', 'group', 'starterliste', 'status', 'auslosung', 'verein', 'verband',
    'club', 'team', 'punkte', 'setzplatz', 'seed', 'court', 'feld', 'runde',
    'hd', 'he', 'mx', 'dd', 'de', 'herrendoppel', 'herreneinzel', 'mixed',
    'damendoppel', 'dameneinzel', 'turnier', 'meisterschaft', 'liga', 'bezirksklasse',
    'kreisliga', 'bezirksliga', 'landesliga', 'verbandsliga', 'nrw', 'export calendar', 'h2h',
    'playoff', 'nachrückerliste'
}


def parse_date_safe(date_str):
    if not date_str:
        return None
    try:
        return datetime.datetime.strptime(str(date_str).strip(), "%d.%m.%Y").date()
    except Exception:
        return None


def clean_player_name(raw_name):
    if not raw_name:
        return ""
    return re.sub(r'\[[A-Za-z]{2,4}\]\s*', '', raw_name).strip()


def is_real_player_name(name, player_cfg=None):
    if player_cfg is None:
        player_cfg = PLAYER_CONFIG
    c_name = clean_player_name(name)
    if not c_name or len(c_name) < 4:
        return False
    n_low = c_name.lower()
    if any(re.search(rf'\b{w}\b', n_low) for w in IGNORE_OPPONENT_WORDS):
        return False
    if any(p.search(c_name) for p in player_cfg["patterns"]):
        return False
    return True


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


def get_headers():
    return {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Accept-Language": "de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7"
    }


def init_session():
    session = requests.Session()
    adapter = HTTPAdapter(pool_connections=30, pool_maxsize=30)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    headers = get_headers()
    try:
        post_data = {
            'ReturnUrl': '/',
            'SettingsOpen': 'false',
            'CookiePurposes': ['1', '2', '4', '16']
        }
        session.post('https://dbv.turnier.de/cookiewall/Save', data=post_data, headers=headers, timeout=8)
    except Exception as e:
        print(f"Hinweis Cookie-Wall Init: {e}")
    return session


def auto_discover_player_meta(session, player_cfg):
    """Ermittelt automatisch Mitglieds-ID, Verein und Liga-URLs aus dem turnier.de-Spielerprofil."""
    prof_url = player_cfg.get("profile_url", "").rstrip("/")
    if not prof_url:
        return
    if player_cfg.get("member_id") and player_cfg.get("league_urls"):
        return

    headers = get_headers()
    found_leagues = set(player_cfg.get("league_urls", []))

    for check_url in [prof_url, f"{prof_url}/leagues"]:
        try:
            r = session.get(check_url, headers=headers, timeout=9)
            if r.status_code != 200:
                continue

            if not player_cfg.get("member_id"):
                m_mem = re.search(r'\((\d{2}-\d{4,8})\)', r.text)
                if m_mem:
                    player_cfg["member_id"] = m_mem.group(1)

            soup = BeautifulSoup(r.content, 'html.parser')

            for a in soup.find_all('a', href=re.compile(r'/sport/league/player', re.I)):
                l_full = urllib.parse.urljoin("https://dbv.turnier.de", a['href'])
                found_leagues.add(l_full)

            if check_url == prof_url:
                for a in soup.find_all('a', href=re.compile(r'/club/|/team/|club\.aspx|team\.aspx', re.I)):
                    c_txt = a.get_text().strip()
                    if len(c_txt) > 3 and not re.search(r'ausrichter|suche|find|deutschland|verband', c_txt, re.I):
                        player_cfg["club"] = re.sub(r'\s*\d+$', '', c_txt).strip()
                        break
        except Exception as e:
            print(f"Hinweis Profil-Erkennung ({check_url}): {e}")

    player_cfg["league_urls"] = sorted(found_leagues)


def get_tournament_description(session, tournament_url):
    try:
        match = UUID_PATTERN.search(tournament_url)
        if match:
            tournament_url = f"https://dbv.turnier.de/tournament/{match.group(1).upper()}"

        r = session.get(tournament_url, headers=get_headers(), timeout=10)
        if r.status_code == 200:
            soup = BeautifulSoup(r.content, 'html.parser')
            alert_box = soup.find(class_=re.compile(r'alert--info|alert__body|alert'))
            if alert_box:
                return alert_box.get_text(separator="\n").strip()

            for selector in ['#main', '.media__body', '.content']:
                el = soup.select_one(selector)
                if el:
                    text = el.get_text(separator="\n").strip()
                    if len(text) > 50:
                        return text[:1200]

            return soup.get_text(separator="\n").strip()[:500]
    except Exception as e:
        print(f"Fehler beim Laden der Beschreibung: {e}")
    return ""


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


def clean_badminton_scores(text, won):
    raw_pairs = re.findall(r'\b(\d{1,2})\s*[-:\s]\s*(\d{1,2})\b', text)
    valid_sets = []
    for s1, s2 in raw_pairs:
        p1, p2 = int(s1), int(s2)
        if (20 <= p1 <= 30 or 20 <= p2 <= 30) and p1 != p2 and max(p1, p2) <= 30:
            if won:
                valid_sets.append(f"{max(p1, p2)}:{min(p1, p2)}")
            else:
                valid_sets.append(f"{min(p1, p2)}:{max(p1, p2)}")
    return ", ".join(valid_sets[:3])


def fetch_player_profile_details(session, player_name, tournament_id=None, tournament_player_id=None, cache=None, cache_lock=None, known_profile_url=None):
    if cache is None:
        cache = {}

    c_name = clean_player_name(player_name)
    now_ts = time.time()

    if cache_lock:
        with cache_lock:
            cached = cache.get(c_name)
    else:
        cached = cache.get(c_name)

    if isinstance(cached, dict):
        fetched_at = cached.get("_fetched_at", 0)
        has_valid_record = cached.get("record") not in ["0:0", "-", ""]
        has_member_id = bool(cached.get("member_id"))
        if (has_valid_record and has_member_id) or (has_member_id and (now_ts - fetched_at) < 30 * 86400) or (now_ts - fetched_at) < 14 * 86400:
            return cached

    known_profiles = {
        "Michael Hansen": "https://dbv.turnier.de/player-profile/E3A6AB74-B6AB-4D7D-9F06-D0C75DCCA67C",
        "Marco Mainz": "https://dbv.turnier.de/player-profile/68c830e9-afd8-4adb-bb6a-22a84a98a64b",
        "Pascal Ziehe": "https://dbv.turnier.de/player-profile/6c7076f7-d154-4a45-ad71-0b6e2d747b2b"
    }

    profile_url = known_profile_url or known_profiles.get(c_name) or (cached.get("profile_url") if isinstance(cached, dict) else "")

    if not profile_url and tournament_id and tournament_player_id:
        try:
            t_p_url = f"https://dbv.turnier.de/tournament/{tournament_id}/player/{tournament_player_id}"
            r_tp = session.get(t_p_url, headers=get_headers(), timeout=7)
            if r_tp.status_code == 200:
                soup_tp = BeautifulSoup(r_tp.content, 'html.parser')
                prof_a = soup_tp.find('a', href=re.compile(r'/player/[0-9a-fA-F-]+/[A-Za-z0-9_=+-]+', re.I))
                if prof_a:
                    profile_url = urllib.parse.urljoin("https://dbv.turnier.de", prof_a['href'])
        except Exception:
            pass

    if not profile_url:
        try:
            search_url = "https://dbv.turnier.de/find/player/DoSearch"
            post_headers = {**get_headers(), 'X-Requested-With': 'XMLHttpRequest', 'Referer': 'https://dbv.turnier.de/find/player'}
            payload = {'Query': c_name, 'SportID': '2', 'Page': '1'}
            r_s = session.post(search_url, data=payload, headers=post_headers, timeout=7)
            if r_s.status_code == 200:
                soup_s = BeautifulSoup(r_s.content, 'html.parser')
                parts = [p.lower() for p in c_name.split() if len(p) >= 2]
                for a in soup_s.find_all('a', href=re.compile(r'/player-profile/[0-9a-fA-F-]+', re.I)):
                    txt = a.get_text().lower()
                    if all(p in txt for p in parts):
                        profile_url = urllib.parse.urljoin("https://dbv.turnier.de", a['href'])
                        break
        except Exception:
            pass

    record_str = "0:0"
    club_name = "-"
    club_url = ""
    member_id = ""
    detected_tier = ""

    if profile_url:
        try:
            r = session.get(profile_url, headers=get_headers(), timeout=7)
            if r.status_code == 200:
                profile_url = r.url

                m_mem = re.search(r'\((\d{2}-\d{4,8})\)', r.text)
                if m_mem:
                    member_id = m_mem.group(1)

                m = re.search(r'Karriere[^\d]*?(\d+)\s*/\s*(\d+)', r.text, re.I)
                if m:
                    record_str = f"{m.group(1)}:{m.group(2)}"

                soup_p = BeautifulSoup(r.content, 'html.parser')

                for a in soup_p.find_all('a', href=re.compile(r'/club/|/team/|club\.aspx|team\.aspx', re.I)):
                    c_txt = a.get_text().strip()
                    if len(c_txt) > 3 and not re.search(r'ausrichter|suche|find|deutschland|verband', c_txt, re.I):
                        club_name = re.sub(r'\s*\d+$', '', c_txt).strip()
                        club_url = urllib.parse.urljoin("https://dbv.turnier.de", a['href'])
                        break

                if club_name == "-":
                    for el in soup_p.find_all(class_=re.compile(r'media__title|media__sub', re.I)):
                        t = el.get_text().strip()
                        if len(t) > 3 and not re.search(r'ligen|karriere|verband|points', t, re.I):
                            club_name = re.sub(r'\s*\d+$', '', t).strip()
                            break

                txt_low = r.text.lower()
                if "landesliga" in txt_low: detected_tier = "Landesliga"
                elif "bezirksliga" in txt_low: detected_tier = "Bezirksliga"
                elif "bezirksklasse" in txt_low: detected_tier = "Bezirksklasse"
                elif "kreisliga" in txt_low: detected_tier = "Kreisliga"
                elif "kreisklasse" in txt_low: detected_tier = "Kreisklasse"
        except Exception:
            pass

    details = {
        "record": record_str,
        "club": club_name if club_name else "-",
        "club_url": club_url,
        "profile_url": profile_url or "",
        "member_id": member_id,
        "league_tier": detected_tier,
        "_fetched_at": time.time()
    }
    if cache_lock:
        with cache_lock:
            cache[c_name] = details
    else:
        cache[c_name] = details
    return details


def harvest_opponent_history(session, player_cfg=None, opp_profile_urls=None):
    if player_cfg is None:
        player_cfg = PLAYER_CONFIG
    if opp_profile_urls is None:
        opp_profile_urls = {}

    history = {}
    seen_matches = set()
    headers = get_headers()

    for l_url in player_cfg.get("league_urls", []):
        try:
            r = session.get(l_url, headers=headers, timeout=10)
            if r.status_code == 200:
                soup = BeautifulSoup(r.content, 'html.parser')
                for tr in soup.find_all('tr'):
                    tds = tr.find_all('td')
                    if len(tds) >= 7:
                        match_code = tds[1].get_text().strip().upper()
                        league_name = tds[2].get_text().strip()
                        t1_text = tds[3].get_text(separator=' ')
                        t2_text = tds[5].get_text(separator=' ')
                        score_text = tds[6].get_text().strip()

                        in_t1 = any(p.search(t1_text) for p in player_cfg["patterns"])
                        in_t2 = any(p.search(t2_text) for p in player_cfg["patterns"])
                        if not in_t1 and not in_t2:
                            continue

                        disc = "HD"
                        if any(k in match_code for k in ['HE', 'EINZEL']): disc = "HE"
                        elif any(k in match_code for k in ['GD', 'MX', 'MIXED']): disc = "MX"

                        opp_td = tds[3] if in_t2 else tds[5]
                        opponents = []
                        for a in opp_td.find_all('a'):
                            href = a.get('href', '')
                            if 'player.aspx' in href.lower() or '/player-profile/' in href.lower():
                                opp_name = clean_player_name(a.get_text().strip())
                                if is_real_player_name(opp_name, player_cfg):
                                    opponents.append(opp_name)
                                    if '/player-profile/' in href.lower():
                                        opp_profile_urls[opp_name] = urllib.parse.urljoin("https://dbv.turnier.de", href)

                        opp_team_name = ""
                        tm_link = opp_td.find('a', href=re.compile(r'team', re.I))
                        if tm_link:
                            opp_team_name = re.sub(r'\s*\d+$', '', tm_link.get_text().strip())

                        set_pairs = re.findall(r'(\d{1,2})\s*-\s*(\d{1,2})', score_text)
                        my_sets = 0
                        opp_sets = 0
                        formatted_sets = []
                        for s1, s2 in set_pairs:
                            pts_t1, pts_t2 = int(s1), int(s2)
                            my_pts = pts_t2 if in_t2 else pts_t1
                            opp_pts = pts_t1 if in_t2 else pts_t2
                            if my_pts > opp_pts: my_sets += 1
                            else: opp_sets += 1
                            formatted_sets.append(f"{my_pts}:{opp_pts}")

                        won = (my_sets > opp_sets)
                        score_str = ", ".join(formatted_sets)

                        l_tier = "Kreisklasse"
                        if "bezirksliga" in league_name.lower(): l_tier = "Bezirksliga"
                        elif "bezirksklasse" in league_name.lower(): l_tier = "Bezirksklasse"
                        elif "kreisliga" in league_name.lower(): l_tier = "Kreisliga"
                        elif "landesliga" in league_name.lower(): l_tier = "Landesliga"

                        for opp in opponents:
                            sig = (opp, disc, score_str)
                            if sig in seen_matches:
                                continue
                            seen_matches.add(sig)

                            history.setdefault(opp, []).append({
                                "opponent": opp,
                                "competition": f"Liga ({l_tier})",
                                "discipline": disc,
                                "league_tier": l_tier,
                                "club": opp_team_name,
                                "score": score_str,
                                "won": won
                            })
        except Exception as e:
            print(f"Fehler bei Liga-Erfassung: {e}")

    for t_url in player_cfg.get("tournament_profile_urls", []):
        try:
            r = session.get(t_url, headers=headers, timeout=10)
            if r.status_code == 200:
                soup = BeautifulSoup(r.content, 'html.parser')
                for match_box in soup.find_all(class_=re.compile(r'\bmatch\b')):
                    txt = match_box.get_text(separator=' ')
                    if any(p.search(txt) for p in player_cfg["patterns"]):
                        rows = [el for el in match_box.find_all('div') if el.get('class') and 'match__row' in el.get('class') and 'match__row-wrapper' not in el.get('class') and 'match__row-title' not in el.get('class')]
                        if len(rows) >= 2:
                            r0_txt = rows[0].get_text(separator=' ')
                            me_in_r0 = any(p.search(r0_txt) for p in player_cfg["patterns"])
                            my_row = rows[0] if me_in_r0 else rows[1]
                            opp_row = rows[1] if me_in_r0 else rows[0]

                            my_row_txt = ' ' + my_row.get_text(separator=' ') + ' '
                            won = bool(' W ' in my_row_txt or 'match__row--winner' in (my_row.get('class') or []))
                            if ' L ' in my_row_txt:
                                won = False

                            opp_links = []
                            for a in opp_row.find_all('a'):
                                opp_name = clean_player_name(a.get_text().strip())
                                if is_real_player_name(opp_name, player_cfg):
                                    opp_links.append(opp_name)
                                    href = a.get('href', '')
                                    if '/player-profile/' in href.lower():
                                        opp_profile_urls[opp_name] = urllib.parse.urljoin("https://dbv.turnier.de", href)

                            score_str = clean_badminton_scores(txt, won)

                            if not score_str or len(score_str.split(':')) < 2:
                                continue

                            disc = "HD"
                            if any(k in txt.lower() for k in ['vanessa', 'joppien', 'thea', 'sommer', 'mixed', 'mx']):
                                disc = "MX"
                            elif len(my_row.find_all('a')) == 1:
                                disc = "HE"

                            core_score = ", ".join(score_str.split(', ')[:2])

                            for opp in opp_links:
                                sig = (opp, disc, core_score)
                                if sig in seen_matches:
                                    continue
                                seen_matches.add(sig)

                                history.setdefault(opp, []).append({
                                    "opponent": opp,
                                    "competition": "Turnier",
                                    "discipline": disc,
                                    "league_tier": "",
                                    "club": "",
                                    "score": core_score,
                                    "won": won
                                })
        except Exception as e:
            print(f"Fehler bei Turnier-Erfassung: {e}")

    return history


def enrich_all_opponents_records(session, opp_history, player_records, player_cache_lock, player_cfg, opp_profile_urls=None):
    """Lädt für ALLE historischen Gegner fehlende Profil-URLs und DTB-Mitglieds-IDs parallel nach (für direkte H2H-Links)."""
    if opp_profile_urls is None:
        opp_profile_urls = {}

    # Eigenes Spielerprofil (z. B. Pascal Ziehe) ebenfalls sicher in player_records hinterlegen
    own_name = player_cfg.get("display_name", "")
    if own_name:
        with player_cache_lock:
            own_rec = player_records.get(own_name, {})
        if not own_rec.get("member_id"):
            fetch_player_profile_details(
                session, own_name, cache=player_records, cache_lock=player_cache_lock,
                known_profile_url=player_cfg.get("profile_url")
            )

    if not opp_history:
        return 0

    now_ts = time.time()
    to_resolve = []

    for opp_name in opp_history.keys():
        c_name = clean_player_name(opp_name)
        with player_cache_lock:
            rec = player_records.get(c_name)

        if isinstance(rec, dict):
            has_mid = bool(rec.get("member_id"))
            fetched_at = rec.get("_fetched_at", 0)
            if has_mid or (now_ts - fetched_at) < 14 * 86400:
                continue

        to_resolve.append(c_name)

    if not to_resolve:
        return 0

    def _resolve_one(name):
        return fetch_player_profile_details(
            session, name, cache=player_records, cache_lock=player_cache_lock,
            known_profile_url=opp_profile_urls.get(name)
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_resolve_one, to_resolve))

    return len(to_resolve)


def evaluate_single_player(details, h2h_matches):
    if len(h2h_matches) > 0:
        h2h_wins = sum(1 for m in h2h_matches if m["won"])
        h2h_losses = len(h2h_matches) - h2h_wins
        if h2h_wins > h2h_losses and h2h_losses == 0:
            return "🟢 Pflichtsieg", 20
        elif h2h_wins > h2h_losses:
            return "🟢 Pflichtsieg", 25
        elif h2h_wins >= 1:
            return "🟡 Schlagbar", 45
        elif h2h_losses > 0:
            return "🔴 Wird schwer", 75

    rec_str = details.get("record", "0:0")
    tier = details.get("league_tier", "")

    if rec_str in ["0:0", "-", ""]:
        return "⚪ Unbekannt", 10

    w_val, l_val = 0, 0
    if ":" in rec_str:
        try:
            parts = rec_str.split(":")
            w_val, l_val = int(parts[0]), int(parts[1])
        except ValueError:
            pass

    total_games = w_val + l_val

    if tier in ["Bezirksklasse", "Bezirksliga", "Landesliga", "Verbandsliga"]:
        return "🔴 Wird schwer", 70

    if total_games >= 30:
        win_ratio = w_val / total_games if total_games > 0 else 0
        if win_ratio > 0.55:
            return "🔴 Wird schwer", 65
        elif w_val < l_val:
            if w_val >= 100 and l_val <= (w_val * 2):
                return "🟡 Schlagbar", 50
            else:
                return "🟢 Pflichtsieg", 25
    else:
        if w_val > l_val and w_val >= 15:
            return "🟡 Schlagbar", 45
        else:
            return "🟢 Pflichtsieg", 25

    return "🟡 Schlagbar", 45


def fetch_tournament_pages(session, t_id, existing_entry, today):
    headers = get_headers()
    ev_responses = []
    soup_win = None

    events_url = f"https://dbv.turnier.de/sport/events.aspx?id={t_id}"
    try:
        r_events = session.get(events_url, headers=headers, timeout=9)
        if r_events.status_code == 200 and 'cookiewall' not in r_events.url:
            soup_all = BeautifulSoup(r_events.content, 'html.parser')
            event_links = soup_all.find_all('a', href=lambda h: h and 'event.aspx' in h)

            valid_events = []
            for a_el in event_links:
                event_name = a_el.get_text().strip()
                if event_name.startswith(('DD', 'DE', 'Damendoppel', 'Dameneinzel')):
                    continue
                ev_href = a_el.get('href')
                full_ev_url = urllib.parse.urljoin("https://dbv.turnier.de/sport/", ev_href)
                valid_events.append((event_name, full_ev_url))

            def fetch_ev(ev_tuple):
                ev_name, ev_url = ev_tuple
                try:
                    resp = session.get(ev_url, headers=headers, timeout=8)
                    return ev_name, resp
                except Exception:
                    return ev_name, None

            if valid_events:
                with ThreadPoolExecutor(max_workers=min(5, len(valid_events))) as ev_pool:
                    ev_responses = list(ev_pool.map(fetch_ev, valid_events))
    except Exception as e:
        print(f"Fehler beim Laden der Konkurrenzen ({t_id}): {e}")

    s_dt = parse_date_safe(existing_entry.get("start_date"))
    if s_dt is None or s_dt <= today:
        winners_url = f"https://dbv.turnier.de/sport/winners.aspx?id={t_id}"
        try:
            r_win = session.get(winners_url, headers=headers, timeout=8)
            if r_win.status_code == 200:
                soup_win = BeautifulSoup(r_win.content, 'html.parser')
        except Exception as e:
            print(f"Fehler bei Winners-Laden ({t_id}): {e}")

    return ev_responses, soup_win


def extract_player_updates_from_pages(session, t_id, existing_entry, player_cfg, ev_responses, soup_win, opp_history=None, player_records=None, player_cache_lock=None):
    if not opp_history or not isinstance(opp_history, dict):
        opp_history = {}
    if player_records is None:
        player_records = {}

    updates = {}

    for event_name, r_ev in ev_responses:
        if r_ev and r_ev.status_code == 200 and any(p.search(r_ev.text) for p in player_cfg["patterns"]):
            updates["registered"] = True
            field_name = extract_field_name(event_name)
            soup_ev = BeautifulSoup(r_ev.content, 'html.parser')

            for tr in soup_ev.find_all('tr'):
                tr_txt = tr.get_text(separator=' | ')
                if any(p.search(tr_txt) for p in player_cfg["patterns"]):
                    p_links = [clean_player_name(a.get_text().strip()) for a in tr.find_all('a', href=re.compile(r'player', re.I))]
                    partner_cands = [n for n in p_links if is_real_player_name(n, player_cfg)]
                    found_partner = partner_cands[0] if partner_cands else ""

                    if re.search(r'\b(HD|Herrendoppel|MD)\b', event_name, re.I):
                        updates["reg_hd"] = True
                        if field_name: updates["field_hd"] = field_name
                        if found_partner: updates["partner_hd"] = found_partner

                    elif re.search(r'\b(HE|Herreneinzel|MS)\b', event_name, re.I):
                        updates["reg_he"] = True
                        if field_name: updates["field_he"] = field_name

                    elif re.search(r'\b(MX|Mixed|XD)\b', event_name, re.I):
                        updates["reg_mx"] = True
                        if field_name: updates["field_mx"] = field_name
                        if found_partner: updates["partner_mx"] = found_partner

            tables = soup_ev.find_all('table')
            target_table = None
            for tbl in tables:
                h_txt = tbl.get_text().lower()
                if 'spieler' in h_txt:
                    target_table = tbl
                    break
            if not target_table and len(tables) >= 2:
                target_table = tables[1]
            elif not target_table and tables:
                target_table = tables[0]

            raw_teams = []
            seen_team_keys = set()
            seeds_count = 0

            if target_table:
                for tr in target_table.find_all('tr'):
                    tds = tr.find_all('td')
                    if len(tds) >= 2:
                        status_txt = tds[0].get_text().strip().lower()
                        if 'starterliste' not in status_txt:
                            continue

                        p_tags = tds[1].find_all('a', href=re.compile(r'player', re.I))
                        team_players_raw = []
                        for a in p_tags:
                            p_name = clean_player_name(a.get_text().strip())
                            m_pid = re.search(r'player=(\d+)', a.get('href', ''))
                            pid = m_pid.group(1) if m_pid else None
                            if p_name:
                                team_players_raw.append({"name": p_name, "pid": pid})

                        if not team_players_raw:
                            continue

                        player_names = [p["name"] for p in team_players_raw]
                        team_key = tuple(sorted(player_names))
                        if team_key in seen_team_keys:
                            continue
                        seen_team_keys.add(team_key)

                        is_my_team = any(any(p.search(pl) for p in player_cfg["patterns"]) for pl in player_names)

                        seed_str = ""
                        if len(tds) >= 3:
                            seed_raw = tds[2].get_text().strip()
                            seed_str = re.sub(r'\[|\]', '', seed_raw).strip()
                        if seed_str:
                            seeds_count += 1

                        raw_teams.append({
                            "players": team_players_raw,
                            "seed": seed_str,
                            "is_my_team": is_my_team
                        })

            unique_players_to_fetch = {}
            for t_item in raw_teams:
                for p_obj in t_item["players"]:
                    if p_obj["name"] not in unique_players_to_fetch:
                        unique_players_to_fetch[p_obj["name"]] = p_obj["pid"]

            fetched_profiles = {}
            if unique_players_to_fetch:
                def _load_prof(item):
                    p_n, p_id = item
                    return p_n, fetch_player_profile_details(
                        session, p_n, tournament_id=t_id, tournament_player_id=p_id,
                        cache=player_records, cache_lock=player_cache_lock
                    )
                with ThreadPoolExecutor(max_workers=6) as p_pool:
                    for p_n, p_det in p_pool.map(_load_prof, unique_players_to_fetch.items()):
                        fetched_profiles[p_n] = p_det

            scored_teams = []
            overall_h2h_wins = 0
            overall_h2h_losses = 0

            for t_item in raw_teams:
                players_info = []
                team_evals = []
                max_player_score = 0
                team_has_loss = False
                team_has_win = False
                is_mine = t_item["is_my_team"]

                for p_obj in t_item["players"]:
                    p_name = p_obj["name"]
                    is_me = any(pat.search(p_name) for pat in player_cfg["patterns"])
                    p_details = fetched_profiles.get(p_name, {})

                    p_h2h = opp_history.get(p_name, []) if not is_me else []
                    p_w = sum(1 for m in p_h2h if m["won"])
                    p_l = len(p_h2h) - p_w
                    if not is_mine:
                        overall_h2h_wins += p_w
                        overall_h2h_losses += p_l
                        if p_l > 0: team_has_loss = True
                        if p_w > 0: team_has_win = True

                    p_h2h_str = f"{p_w}-{p_l}" if (len(p_h2h) > 0 and not is_me) else "-"

                    h2h_link = ""
                    opp_mid = p_details.get("member_id", "")
                    if opp_mid and player_cfg.get("member_id") and not is_me:
                        h2h_link = f"https://dbv.turnier.de/head-2-head?OrganizationCode={player_cfg['org_code']}&T1P1MemberID={opp_mid}&T2P1MemberID={player_cfg['member_id']}"

                    if is_mine:
                        badge, p_score = ("👤 Dein Team", 0)
                    else:
                        badge, p_score = evaluate_single_player(p_details, p_h2h)

                    team_evals.append((badge, p_score))
                    if p_score > max_player_score:
                        max_player_score = p_score

                    club_found = p_details.get("club", "-")
                    if club_found in ["-", ""]:
                        if is_me:
                            club_found = player_cfg.get("club", "-")
                        else:
                            for m in p_h2h:
                                if m.get("club"):
                                    club_found = m["club"]
                                    break

                    players_info.append({
                        "name": p_name,
                        "profile_url": p_details.get("profile_url", ""),
                        "club": club_found,
                        "club_url": p_details.get("club_url", ""),
                        "record": p_details.get("record", "0:0"),
                        "h2h_str": p_h2h_str,
                        "h2h_link": h2h_link,
                        "is_me": is_me
                    })

                team_final_score = max_player_score
                if t_item["seed"] == "1": team_final_score += 35
                elif t_item["seed"] == "2": team_final_score += 25
                elif t_item["seed"] in ["3", "4", "3/4"]: team_final_score += 18

                badges_in_team = [e[0] for e in team_evals]

                if is_mine:
                    team_badge = "👤 Dein Team"
                elif team_has_loss and not team_has_win:
                    team_badge = "🔴 Wird schwer"
                elif team_has_win and not team_has_loss:
                    team_badge = "🟢 Pflichtsieg"
                elif team_has_win and team_has_loss:
                    team_badge = "🟡 Schlagbar"
                elif "🔴 Wird schwer" in badges_in_team:
                    team_badge = "🔴 Wird schwer"
                elif "🟡 Schlagbar" in badges_in_team:
                    team_badge = "🟡 Schlagbar"
                elif "🟢 Pflichtsieg" in badges_in_team:
                    team_badge = "🟢 Pflichtsieg"
                else:
                    team_badge = "⚪ Unbekannt"

                scored_teams.append({
                    "players_info": players_info,
                    "seed": t_item["seed"],
                    "threat_score": team_final_score,
                    "danger_badge": team_badge,
                    "is_my_team": is_mine
                })

            def get_seed_rank(seed_val):
                s = str(seed_val).strip()
                if not s:
                    return 9999
                m = re.search(r'\d+', s)
                return int(m.group(0)) if m else 9999

            scored_teams.sort(key=lambda t: (get_seed_rank(t.get("seed", "")), -t.get("threat_score", 0)))

            for st in scored_teams:
                if not st["is_my_team"] and (st["threat_score"] >= 45 or st["seed"] in ["1", "2"]):
                    st["danger_badge"] = "👑 Top-Favorit"
                    break

            top_fav_name = "Ausgeglichen"
            for st in scored_teams:
                if "👑" in st["danger_badge"]:
                    top_fav_name = " / ".join([p["name"] for p in st["players_info"]])
                    break

            teams_total = len(scored_teams)

            h2h_known_count = sum(1 for t in scored_teams if not t["is_my_team"] and any(p["h2h_str"] != "-" for p in t["players_info"]))
            if h2h_known_count == 0:
                matchup_badge = "⚪ Unbekanntes Feld"
                matchup_desc = "Noch keine bisherigen Duelle"
            elif overall_h2h_wins > overall_h2h_losses:
                matchup_badge = "🟢 Günstig"
                matchup_desc = f"{overall_h2h_wins} Siege / {overall_h2h_losses} Niederlagen"
            elif overall_h2h_wins == overall_h2h_losses:
                matchup_badge = "🟡 Ausgeglichen"
                matchup_desc = f"{overall_h2h_wins} Siege / {overall_h2h_losses} Niederlagen"
            else:
                matchup_badge = "🔴 Schwer"
                matchup_desc = f"{overall_h2h_wins} Siege / {overall_h2h_losses} Niederlagen"

            updates["field_analysis"] = {
                "event_name": event_name,
                "teams_count": teams_total,
                "seeds_count": seeds_count,
                "top_favorite": top_fav_name,
                "h2h_known_count": h2h_known_count,
                "matchup_badge": matchup_badge,
                "matchup_desc": matchup_desc,
                "teams": scored_teams
            }

            for tr in soup_ev.find_all('tr'):
                tr_txt = tr.get_text(separator=' ')
                if any(p.search(tr_txt) for p in player_cfg["patterns"]):
                    p_links = [clean_player_name(a.get_text().strip()) for a in tr.find_all('a', href=re.compile(r'player', re.I))]
                    cur_partner = updates.get("partner_hd") or updates.get("partner_mx") or existing_entry.get("partner_hd", "")
                    opponents = [n for n in p_links if is_real_player_name(n, player_cfg) and n != cur_partner]

                    score_m = re.search(r'\b\d{1,2}-\d{1,2}\b(?:\s+\d{1,2}-\d{1,2})*', tr_txt)
                    time_m = re.search(r'\b(?:Mo|Di|Mi|Do|Fr|Sa|So)?\s*\d{1,2}\.\d{1,2}\.?\s+\d{1,2}:\d{2}\b', tr_txt)
                    court_m = re.search(r'Court\s*\d+|Feld\s*\d+', tr_txt, re.I)

                    opp_str = " / ".join(opponents[:2]) if opponents else "Noch offen"
                    score_str = score_m.group(0) if score_m else ""
                    time_str = time_m.group(0) if time_m else ""
                    court_str = court_m.group(0) if court_m else ""

                    if score_str:
                        updates["last_match_result"] = f"{score_str} vs. {opp_str}"
                    elif opp_str != "Noch offen":
                        t_info = f" ({time_str}" if time_str else ""
                        c_info = f", {court_str})" if (court_str and t_info) else (f" ({court_str})" if court_str else ")")
                        suffix = f"{t_info}{c_info}" if (t_info or c_info != ")") else ""
                        updates["next_opponent"] = f"vs. {opp_str}{suffix}"

    if soup_win is not None:
        win_text = soup_win.get_text()
        if any(p.search(win_text) for p in player_cfg["patterns"]):
            for table in soup_win.find_all('table'):
                t_text = table.get_text()
                if any(p.search(t_text) for p in player_cfg["patterns"]):
                    disc_key = "hd"
                    if re.search(r'\b(Einzel|HE|MS)\b', t_text, re.I): disc_key = "he"
                    elif re.search(r'\b(Mixed|MX|XD)\b', t_text, re.I): disc_key = "mx"

                    for row in table.find_all('tr'):
                        row_t = row.get_text()
                        if any(p.search(row_t) for p in player_cfg["patterns"]):
                            if re.search(r'\b1\b|Winner|Sieger', row_t, re.I): updates[f"placement_{disc_key}"] = "🥇 1. Platz"
                            elif re.search(r'\b2\b|Runner|Zweiter', row_t, re.I): updates[f"placement_{disc_key}"] = "🥈 2. Platz"
                            elif re.search(r'\b3\b|3/4|Semi|Dritter', row_t, re.I): updates[f"placement_{disc_key}"] = "🥉 3. Platz"

    return updates


def check_player_subpages(session, t_id, existing_entry, player_cfg=None, opp_history=None, player_records=None, player_cache_lock=None, today=None):
    if player_cfg is None:
        player_cfg = PLAYER_CONFIG
    if today is None:
        today = datetime.date.today()
    ev_responses, soup_win = fetch_tournament_pages(session, t_id, existing_entry, today)
    return extract_player_updates_from_pages(
        session, t_id, existing_entry, player_cfg, ev_responses, soup_win,
        opp_history=opp_history, player_records=player_records, player_cache_lock=player_cache_lock
    )


def scrape_tournaments(s):
    url = "https://dbv.turnier.de/find/tournament/DoSearch"
    headers = {
        **get_headers(),
        "Referer": "https://dbv.turnier.de/find",
        "X-Requested-With": "XMLHttpRequest"
    }

    tournaments = []
    seen_ids = set()
    page = 1
    max_pages = 25

    today = datetime.date.today()
    start_filter = (today - datetime.timedelta(days=30)).strftime("%Y-%m-%dT00:00")
    end_filter = f"{max(today.year + 1, 2027)}-12-31T23:59"

    while page <= max_pages:
        print(f"Scraping Seite {page} ({start_filter} bis {end_filter})...")
        payload = {
            "Page": str(page),
            "TournamentExtendedFilter.SportID": "2",
            "TournamentFilter.Q": "",
            "TournamentFilter.DateFilterType": "0",
            "TournamentFilter.StartDate": start_filter,
            "TournamentFilter.EndDate": end_filter,
            "TournamentFilter.PostalCode": "40764",
            "TournamentFilter.Distance": "100"
        }

        try:
            response = s.post(url, data=payload, headers=headers, timeout=15)
            response.raise_for_status()
        except Exception as e:
            print(f"Fehler beim Laden von Seite {page}: {e}")
            break

        soup = BeautifulSoup(response.content, 'html.parser')
        page_tournaments_count = 0

        for link in soup.find_all('a', href=True):
            href = link['href']
            match = UUID_PATTERN.search(href)
            if not match or not ('/tournament' in href or '/sport/' in href):
                continue

            title = link.text.strip()
            if not title:
                continue

            t_id = match.group(1).upper()
            if t_id in seen_ids:
                continue

            full_link = f"https://dbv.turnier.de/tournament/{t_id}"
            container = link.find_parent(['li', 'tr']) or link.find_parent('div')

            tag_parts = []
            city = "Unbekannt"
            distance = None
            organizer = "Unbekannt"
            start_date = None
            end_date = None
            logo_url = ""

            if container:
                raw_text = container.get_text(separator=' | ').strip()
                cleaned_parts = [p.strip() for p in raw_text.split('|') if p.strip() and p.strip() != title]

                img_el = container.find('img')
                if img_el and img_el.get('src'):
                    logo_url = urllib.parse.urljoin("https://dbv.turnier.de", img_el['src'])

                dates = re.findall(r'\b\d{2}\.\d{2}\.\d{4}\b', raw_text)
                if len(dates) >= 2:
                    start_date = dates[0]
                    end_date = dates[1]
                elif len(dates) == 1:
                    start_date = dates[0]
                    end_date = dates[0]

                for part in cleaned_parts:
                    if 'km' in part.lower():
                        dist_match = re.search(r'(\d+)\s*km', part.lower())
                        if dist_match:
                            distance = int(dist_match.group(1))

                        cleaned = re.sub(r'\(.*?\)|\[.*?\]|\d+\s*km', '', part, flags=re.IGNORECASE)
                        clean_city = cleaned.strip(' -|,\t\n')
                        if clean_city:
                            city = clean_city
                        break

                non_meta_parts = [p for p in cleaned_parts if not re.search(r'\b\d{2}\.\d{2}\.\d{4}\b', p) and 'km' not in p.lower()]
                if non_meta_parts:
                    organizer = non_meta_parts[0]

                for part in cleaned_parts:
                    if not re.search(r'\b\d{2}\.\d{2}\.\d{4}\b', part):
                        if len(part) < 15 or part.lower().startswith(('u', 'o')) or part == 'Open':
                            tag_parts.append(part)

                tags = ", ".join(tag_parts) if tag_parts else ""
            else:
                tags = ""

            if is_youth_tournament(title, tag_parts):
                continue

            seen_ids.add(t_id)
            tournaments.append({
                "id": t_id,
                "title": title,
                "link": full_link,
                "logo_url": logo_url,
                "organizer": organizer,
                "city": city,
                "distance": distance,
                "start_date": start_date,
                "end_date": end_date,
                "tags": tags,
                "registered": False,
                "reg_he": False,
                "reg_hd": False,
                "reg_mx": False,
                "full_he": False,
                "full_hd": False,
                "full_mx": False,
                "partner_hd": "",
                "partner_mx": "",
                "day_he": "",
                "day_hd": "",
                "day_mx": "",
                "notes": "",
                "placement_he": "",
                "field_he": "",
                "placement_hd": "",
                "field_hd": "",
                "placement_mx": "",
                "field_mx": "",
                "description": "",
                "deadline": "",
                "next_opponent": "",
                "last_match_result": "",
                "field_analysis": {}
            })
            page_tournaments_count += 1

        if page_tournaments_count == 0:
            break

        has_more = response.headers.get('HasMoreResults')
        if has_more and has_more.lower() == 'false':
            break

        page += 1

    print(f"Scraped {len(tournaments)} Turniere über {page} Seiten hinweg.")
    return tournaments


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

    is_reg = bool(t_item.get("registered", False))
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


def sync_single_tournament_to_gcal(t_item):
    service, cal_id, sync_mode, err = get_gcal_service()
    if err or not service:
        return False
    if sync_mode == "registered" and not t_item.get("registered"):
        return False

    body = build_gcal_event_body(t_item)
    if not body:
        return False

    body_hash = hashlib.md5(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
    if t_item.get("gcal_event_id") and t_item.get("gcal_hash") == body_hash:
        return False

    try:
        ev_id = t_item.get("gcal_event_id")
        if ev_id:
            try:
                service.events().patch(calendarId=cal_id, eventId=ev_id, body=body).execute()
                t_item["gcal_hash"] = body_hash
                return True
            except Exception:
                pass
        created = service.events().insert(calendarId=cal_id, body=body).execute()
        t_item["gcal_event_id"] = created.get("id", "")
        t_item["gcal_hash"] = body_hash
        return True
    except Exception as e:
        print(f"Google Kalender Fehler bei {t_item.get('title')}: {e}")
        return False


def sync_tournaments_to_gcal(known_tournaments):
    service, cal_id, sync_mode, err = get_gcal_service()
    if err:
        return f"ℹ️ Google Kalender Sync übersprungen: {err}"

    today = datetime.date.today()
    created_cnt = 0
    updated_cnt = 0

    for t_id, t_item in known_tournaments.items():
        e_dt = parse_date_safe(t_item.get("end_date")) or parse_date_safe(t_item.get("start_date"))
        if not e_dt:
            continue
        if e_dt < (today - datetime.timedelta(days=7)) and not t_item.get("gcal_event_id"):
            continue
        if sync_mode == "registered" and not t_item.get("registered"):
            continue

        body = build_gcal_event_body(t_item)
        if not body:
            continue

        body_hash = hashlib.md5(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
        if t_item.get("gcal_event_id") and t_item.get("gcal_hash") == body_hash:
            continue

        try:
            ev_id = t_item.get("gcal_event_id")
            if ev_id:
                try:
                    service.events().patch(calendarId=cal_id, eventId=ev_id, body=body).execute()
                    t_item["gcal_hash"] = body_hash
                    updated_cnt += 1
                    continue
                except Exception:
                    pass
            created = service.events().insert(calendarId=cal_id, body=body).execute()
            t_item["gcal_event_id"] = created.get("id", "")
            t_item["gcal_hash"] = body_hash
            created_cnt += 1
        except Exception as e:
            print(f"Google Kalender Sync-Fehler ({t_item.get('title')}): {e}")

    return f"📅 Google Kalender synchronisiert: {created_cnt} neu eingetragen, {updated_cnt} aktualisiert."


def send_push_notification(new_items, ntfy_topic=NTFY_TOPIC):
    if not new_items or not ntfy_topic:
        return

    count = len(new_items)
    summary_lines = [f"- {item['title']} in {item['city']} ({item['start_date']})" for item in new_items[:5]]

    if count > 5:
        summary_lines.append(f"... sowie {count - 5} weitere neue Turniere.")

    summary_lines.append("\nDashboard öffnen: https://turniere.streamlit.app")
    message = "\n".join(summary_lines)

    try:
        requests.post(
            f"https://ntfy.sh/{ntfy_topic}",
            data=message.encode('utf-8'),
            headers={
                "Title": f"{count} neue(s) Badminton-Turnier(e) gefunden!",
                "Priority": "high",
                "Tags": "badminton,sports,tada"
            },
            timeout=10
        )
    except Exception as e:
        print(f"Fehler beim Senden der Push-Nachricht: {e}")


def mirror_shared_doubles_to_pascal(known_tournaments, pascal_overlay):
    """Überträgt alle gemeinsamen Herrendoppel-Turniere & Platzierungen aus Marcos Profil auf Pascal."""
    synced = 0
    for t_id, m_entry in known_tournaments.items():
        partner = str(m_entry.get("partner_hd", "")).lower()
        if (m_entry.get("reg_hd") or m_entry.get("placement_hd")) and "pascal" in partner and "ziehe" in partner:
            p_entry = pascal_overlay.setdefault(t_id, {})
            changed = False
            for field, val in [
                ("registered", True),
                ("reg_hd", True),
                ("partner_hd", "Marco Mainz"),
                ("day_hd", m_entry.get("day_hd", "")),
                ("placement_hd", m_entry.get("placement_hd", "")),
                ("field_hd", m_entry.get("field_hd", "")),
            ]:
                if val and not p_entry.get(field):
                    p_entry[field] = val
                    changed = True
            if changed:
                synced += 1
    return synced


def check_for_updates(player_key="marco"):
    for _ in check_for_updates_generator(player_key=player_key):
        pass


def check_for_updates_generator(player_key="marco"):
    yield "Verbinde mit zentraler Cloud-Datenbank (GitHub Gist)..."

    try:
        known_tournaments = load_gist_file(DB_FILE)
        if not isinstance(known_tournaments, dict):
            known_tournaments = {}
        yield f"✅ Gemeinsame Turnierdatenbank geladen ({len(known_tournaments)} Turniere)."
    except Exception as e:
        yield f"🚨 KRITISCHER DATENBANKFEHLER: {e}"
        return

    try:
        pascal_overlay = load_gist_file(PASCAL_OVERLAY_FILE)
        if not isinstance(pascal_overlay, dict):
            pascal_overlay = {}
    except Exception:
        pascal_overlay = {}

    session = init_session()
    marco_cfg = copy.deepcopy(PLAYERS_CONFIG["marco"])
    pascal_cfg = copy.deepcopy(PLAYERS_CONFIG["pascal"])
    auto_discover_player_meta(session, pascal_cfg)

    try:
        player_records = load_gist_file(PLAYER_RECORDS_FILE) or {}
    except Exception:
        player_records = {}

    today = datetime.date.today()
    player_cache_lock = threading.Lock()

    # --- MODUS PASCAL-ONLY (ohne Turnier-Crawl) ---
    if player_key == "pascal":
        yield "Lade persönliche Match-Historie (Liga & Turniere) für Pascal Ziehe..."
        pascal_opp_urls = {}
        try:
            pascal_opp_history = harvest_opponent_history(session, pascal_cfg, opp_profile_urls=pascal_opp_urls)
            save_gist_file(pascal_cfg["opponents_file"], pascal_opp_history)
            yield f"🎯 Match-Archiv aktiv (Pascal): {len(pascal_opp_history)} Konkurrenten erfasst!"
        except Exception as e:
            yield f"Hinweis Match-Archiv (Pascal): {e}."
            try:
                pascal_opp_history = load_gist_file(pascal_cfg["opponents_file"]) or {}
            except Exception:
                pascal_opp_history = {}

        resolved_cnt = enrich_all_opponents_records(
            session, pascal_opp_history, player_records, player_cache_lock, pascal_cfg, opp_profile_urls=pascal_opp_urls
        )
        if resolved_cnt:
            yield f"🆔 {resolved_cnt} neue Gegner-IDs für direkte H2H-Links nachgeladen."

        tasks = []
        for t_id, base_t in known_tournaments.items():
            end_dt = parse_date_safe(base_t.get("end_date"))
            p_old = pascal_overlay.get(t_id, {})
            already_finished_long_ago = bool(end_dt and end_dt < (today - datetime.timedelta(days=14)))
            if (p_old.get("post_event_synced") and end_dt and end_dt < (today - datetime.timedelta(days=2))) or already_finished_long_ago:
                continue
            tasks.append((t_id, base_t))

        yield f"Prüfe {len(tasks)} relevante Turniere aus gemeinsamer Datenbank für Pascal Ziehe..."

        def process_pascal_only(task_tuple):
            t_id, base_t = task_tuple
            p_entry = copy.deepcopy(pascal_overlay.get(t_id, {}))
            sub_updates = check_player_subpages(
                session, t_id, base_t, pascal_cfg, pascal_opp_history, player_records,
                player_cache_lock=player_cache_lock, today=today
            )
            logs = []
            if sub_updates.get("registered") and not p_entry.get("registered"):
                disc_info = []
                if sub_updates.get("reg_hd"): disc_info.append(f"HD ({sub_updates.get('field_hd', '')})")
                if sub_updates.get("reg_he"): disc_info.append(f"HE ({sub_updates.get('field_he', '')})")
                if sub_updates.get("reg_mx"): disc_info.append(f"MX ({sub_updates.get('field_mx', '')})")
                logs.append(f"🎯 Treffer bei '{base_t.get('title')}': Pascal gemeldet für {', '.join(disc_info)}!")

            for k, val in sub_updates.items():
                if val:
                    p_entry[k] = val

            end_dt = parse_date_safe(base_t.get("end_date"))
            if end_dt and end_dt < (today - datetime.timedelta(days=2)):
                p_entry["post_event_synced"] = True

            return t_id, p_entry, logs

        if tasks:
            with ThreadPoolExecutor(max_workers=5) as executor:
                futures = [executor.submit(process_pascal_only, tk) for tk in tasks]
                for fut in as_completed(futures):
                    try:
                        t_id, p_entry, t_logs = fut.result()
                        if p_entry:
                            pascal_overlay[t_id] = p_entry
                        for msg in t_logs:
                            yield msg
                    except Exception as e:
                        print(f"Fehler bei Pascal-Prüfung: {e}")

        synced_cnt = mirror_shared_doubles_to_pascal(known_tournaments, pascal_overlay)
        if synced_cnt:
            yield f"🤝 {synced_cnt} gemeinsame Doppel-Ergebnisse von Marco auf Pascal übertragen."

        try:
            save_gist_file(PASCAL_OVERLAY_FILE, pascal_overlay)
            save_gist_file(PLAYER_RECORDS_FILE, player_records)
            now_str = datetime.datetime.now(ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y um %H:%M Uhr")
            save_gist_file(pascal_cfg["last_update_file"], {"timestamp": now_str})
            yield "💾 Pascals Daten erfolgreich in GitHub Gist gespeichert."
        except Exception as e:
            yield f"🚨 FEHLER BEIM SPEICHERN IM GIST: {e}"
            return

        yield "Fertig! Alle Meldungen & Statistiken für Pascal Ziehe synchronisiert."
        return

    # --- MODUS MARCO / KOMPLETT-SYNC ---
    yield "Lade persönliche Match-Historien (Marco & Pascal)..."
    marco_opp_urls = {}
    pascal_opp_urls = {}
    try:
        marco_opp_history = harvest_opponent_history(session, marco_cfg, opp_profile_urls=marco_opp_urls)
        save_gist_file(marco_cfg["opponents_file"], marco_opp_history)
        with open(OPPONENTS_FILE, 'w', encoding='utf-8') as f:
            json.dump(marco_opp_history, f, indent=2, ensure_ascii=False)
        yield f"🎯 Match-Archiv Marco: {len(marco_opp_history)} Konkurrenten erfasst!"
    except Exception as e:
        yield f"Hinweis Match-Archiv Marco: {e}."
        try:
            marco_opp_history = load_gist_file(marco_cfg["opponents_file"]) or {}
        except Exception:
            marco_opp_history = {}

    try:
        pascal_opp_history = harvest_opponent_history(session, pascal_cfg, opp_profile_urls=pascal_opp_urls)
        save_gist_file(pascal_cfg["opponents_file"], pascal_opp_history)
        yield f"🎯 Match-Archiv Pascal: {len(pascal_opp_history)} Konkurrenten erfasst!"
    except Exception as e:
        yield f"Hinweis Match-Archiv Pascal: {e}."
        try:
            pascal_opp_history = load_gist_file(pascal_cfg["opponents_file"]) or {}
        except Exception:
            pascal_opp_history = {}

    # Alle historischen Gegner-IDs für direkte Head-to-Head-Links vervollständigen
    yield "Vervollständige Spieler-IDs für direkte Head-to-Head-Links..."
    res_m = enrich_all_opponents_records(
        session, marco_opp_history, player_records, player_cache_lock, marco_cfg, opp_profile_urls=marco_opp_urls
    )
    res_p = enrich_all_opponents_records(
        session, pascal_opp_history, player_records, player_cache_lock, pascal_cfg, opp_profile_urls=pascal_opp_urls
    )
    if res_m or res_p:
        yield f"🆔 {res_m + res_p} fehlende Gegner-IDs einmalig nachgeladen."

    yield "Suche nach aktuellen & kommenden Turnieren auf turnier.de..."
    try:
        current_list = scrape_tournaments(session)
        yield f"Gefunden: {len(current_list)} Turniere im 100km-Umkreis um Langenfeld."
    except Exception as e:
        yield f"Fehler beim Scraping: {e}"
        return

    new_tournaments = []
    tasks = []
    seen_task_ids = set()

    for t in current_list:
        t_id = t["id"]
        seen_task_ids.add(t_id)
        is_new = t_id not in known_tournaments
        tasks.append((t_id, t, is_new))

    for t_id, old_t in known_tournaments.items():
        if t_id not in seen_task_ids and (old_t.get("registered") or pascal_overlay.get(t_id, {}).get("registered")):
            end_dt = parse_date_safe(old_t.get("end_date"))
            if not (end_dt and end_dt < (today - datetime.timedelta(days=14))):
                if not old_t.get("post_event_synced") or not pascal_overlay.get(t_id, {}).get("post_event_synced"):
                    tasks.append((t_id, old_t, False))
                    seen_task_ids.add(t_id)

    yield "Gleiche Konkurrenzen, Starterlisten & H2H-Duelle für Marco & Pascal in einem Durchgang ab..."

    def process_shared_tournament(task_tuple):
        t_id, t_scraped, is_new = task_tuple
        logs = []

        if is_new:
            marco_entry = copy.deepcopy(t_scraped)
            marco_entry["description"] = get_tournament_description(session, marco_entry["link"])
            if marco_entry["description"]:
                sch = auto_detect_schedule_and_deadline(marco_entry["description"])
                for k in ["day_he", "day_hd", "day_mx", "deadline"]:
                    if sch.get(k) and not marco_entry.get(k):
                        marco_entry[k] = sch[k]
            need_marco = True
            need_pascal = True
        else:
            marco_entry = copy.deepcopy(known_tournaments[t_id])
            if t_scraped is not known_tournaments[t_id]:
                desc = marco_entry.get('description', '') or get_tournament_description(session, t_scraped["link"])
                marco_entry.update({
                    "title": t_scraped["title"],
                    "link": t_scraped["link"],
                    "logo_url": t_scraped.get("logo_url") or marco_entry.get("logo_url", ""),
                    "organizer": t_scraped["organizer"],
                    "city": t_scraped["city"],
                    "distance": t_scraped["distance"],
                    "start_date": t_scraped["start_date"],
                    "end_date": t_scraped["end_date"],
                    "tags": t_scraped["tags"],
                    "description": desc
                })
                if desc:
                    sch = auto_detect_schedule_and_deadline(desc)
                    for k in ["day_he", "day_hd", "day_mx", "deadline"]:
                        if sch.get(k) and not marco_entry.get(k):
                            marco_entry[k] = sch[k]

            end_dt = parse_date_safe(marco_entry.get("end_date"))
            already_finished_long_ago = bool(end_dt and end_dt < (today - datetime.timedelta(days=14)))
            p_old = pascal_overlay.get(t_id, {})
            need_marco = not ((marco_entry.get("post_event_synced") and end_dt and end_dt < (today - datetime.timedelta(days=2))) or already_finished_long_ago)
            need_pascal = not ((p_old.get("post_event_synced") and end_dt and end_dt < (today - datetime.timedelta(days=2))) or already_finished_long_ago)

        pascal_entry = copy.deepcopy(pascal_overlay.get(t_id, {}))

        if need_marco or need_pascal:
            ev_responses, soup_win = fetch_tournament_pages(session, t_id, marco_entry, today)
            end_dt = parse_date_safe(marco_entry.get("end_date"))

            if need_marco:
                m_up = extract_player_updates_from_pages(
                    session, t_id, marco_entry, marco_cfg, ev_responses, soup_win,
                    opp_history=marco_opp_history, player_records=player_records, player_cache_lock=player_cache_lock
                )
                if m_up.get("registered") and (is_new or not marco_entry.get("registered")):
                    disc_info = []
                    if m_up.get("reg_hd"): disc_info.append(f"HD ({m_up.get('field_hd', '')})")
                    if m_up.get("reg_he"): disc_info.append(f"HE ({m_up.get('field_he', '')})")
                    if m_up.get("reg_mx"): disc_info.append(f"MX ({m_up.get('field_mx', '')})")
                    logs.append(f"🎯 Marco bei '{marco_entry['title']}': Gemeldet für {', '.join(disc_info)}!")
                for k, val in m_up.items():
                    if val:
                        marco_entry[k] = val
                if end_dt and end_dt < (today - datetime.timedelta(days=2)):
                    marco_entry["post_event_synced"] = True

            if need_pascal:
                p_up = extract_player_updates_from_pages(
                    session, t_id, marco_entry, pascal_cfg, ev_responses, soup_win,
                    opp_history=pascal_opp_history, player_records=player_records, player_cache_lock=player_cache_lock
                )
                if p_up.get("registered") and not pascal_entry.get("registered"):
                    disc_info = []
                    if p_up.get("reg_hd"): disc_info.append(f"HD ({p_up.get('field_hd', '')})")
                    if p_up.get("reg_he"): disc_info.append(f"HE ({p_up.get('field_he', '')})")
                    if p_up.get("reg_mx"): disc_info.append(f"MX ({p_up.get('field_mx', '')})")
                    logs.append(f"🎯 Pascal bei '{marco_entry['title']}': Gemeldet für {', '.join(disc_info)}!")
                for k, val in p_up.items():
                    if val:
                        pascal_entry[k] = val
                if end_dt and end_dt < (today - datetime.timedelta(days=2)):
                    pascal_entry["post_event_synced"] = True

        return t_id, marco_entry, pascal_entry, is_new, logs

    if tasks:
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(process_shared_tournament, t_task) for t_task in tasks]
            for fut in as_completed(futures):
                try:
                    t_id, m_entry, p_entry, is_new, t_logs = fut.result()
                    known_tournaments[t_id] = m_entry
                    if p_entry:
                        pascal_overlay[t_id] = p_entry
                    if is_new:
                        new_tournaments.append(m_entry)
                    for msg in t_logs:
                        yield msg
                except Exception as e:
                    print(f"Fehler bei Turnier-Verarbeitung: {e}")

    gcal_msg = sync_tournaments_to_gcal(known_tournaments)
    yield gcal_msg

    synced_cnt = mirror_shared_doubles_to_pascal(known_tournaments, pascal_overlay)
    if synced_cnt:
        yield f"🤝 {synced_cnt} gemeinsame Doppel-Ergebnisse von Marco auf Pascal übertragen."

    try:
        save_gist_file(DB_FILE, known_tournaments)
        save_gist_file(PASCAL_OVERLAY_FILE, pascal_overlay)
        save_gist_file(PLAYER_RECORDS_FILE, player_records)
        now_str = datetime.datetime.now(ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y um %H:%M Uhr")
        save_gist_file(marco_cfg["last_update_file"], {"timestamp": now_str})
        save_gist_file(pascal_cfg["last_update_file"], {"timestamp": now_str})
        yield "💾 Änderungen für Marco & Pascal erfolgreich in GitHub Gist gespeichert."
    except Exception as e:
        yield f"🚨 FEHLER BEIM SPEICHERN IM GIST: {e}"
        return

    if new_tournaments:
        yield f"Fertig! {len(new_tournaments)} neue(s) Turnier(e) gefunden."
        send_push_notification(new_tournaments, marco_cfg["ntfy_topic"])
    else:
        yield "Fertig! Gemeinsame Turniere, Starterlisten, Kalender & Duelle synchronisiert."


if __name__ == "__main__":
    check_for_updates()