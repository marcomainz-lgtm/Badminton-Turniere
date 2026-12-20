"""Globales CSS der App (aus app.py ausgelagert)."""

APP_CSS = """
    <style>
    [data-testid="stAppViewContainer"] {
        overflow-x: clip !important;
    }

    button[data-testid="stTextInput-VisibilityButton"] { display: none !important; }
    .card-inner-container { font-family: 'Inter', -apple-system, sans-serif; width: 100%; box-sizing: border-box; }
    .js-plotly-plot .plotly, .js-plotly-plot .gl-container, .user-select-none.svg-container { touch-action: pan-y !important; }

    /* Lebendiger Titel & Monats-Akzent */
    .app-title-wrap {
        display: flex;
        align-items: baseline;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 8px;
        margin: 4px 0 8px 0;
    }
    .app-title-text {
        font-size: 1.65rem;
        font-weight: 800;
        background: linear-gradient(90deg, #f8fafc 0%, #67e8f9 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        line-height: 1.2;
    }
    .app-update-caption {
        font-size: 0.75rem;
        color: #64748b;
    }
    .month-heading {
        font-size: 0.88rem;
        font-weight: 800;
        text-transform: uppercase;
        letter-spacing: 0.9px;
        color: #e2e8f0;
        border-left: 3.5px solid #22d3ee;
        padding-left: 10px;
        margin: 22px 0 10px 0;
    }

    /* Expander Styling */
    div[data-testid="stExpander"] { border: none !important; background: transparent !important; box-shadow: none !important; }
    div[data-testid="stExpander"] > details { border: none !important; background: transparent !important; }
    div[data-testid="stExpander"] > details > summary {
        background: rgba(34, 211, 238, 0.04) !important;
        border: 1px solid rgba(34, 211, 238, 0.16) !important;
        border-radius: 10px !important;
        padding: 7px 13px !important;
        color: #cbd5e1 !important;
        font-size: 0.85rem !important;
    }
    div[data-testid="stExpander"] > details > div[data-testid="stExpanderDetails"] {
        padding-left: 0 !important;
        padding-right: 0 !important;
        border: none !important;
    }

    /* Kopfzeile (Profil + Login Popover) */
    div[data-testid="stHorizontalBlock"]:has(.top-nav-marker) {
        align-items: center !important;
        margin-bottom: 2px !important;
        width: 100% !important;
    }
    @media (max-width: 768px) {
        div[data-testid="stHorizontalBlock"]:has(.top-nav-marker) {
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            align-items: center !important;
            gap: 8px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.top-nav-marker) > div:first-child {
            flex: 1 1 auto !important;
            min-width: 0 !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.top-nav-marker) > div:nth-child(2) {
            display: none !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.top-nav-marker) > div:last-child {
            flex: 0 0 auto !important;
            width: auto !important;
            min-width: 96px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.top-nav-marker) button {
            white-space: nowrap !important;
        }
    }

    /* Frisches Spotlight */
    .spotlight-fresh {
        background: linear-gradient(135deg, rgba(34, 211, 238, 0.14) 0%, rgba(16, 185, 129, 0.1) 100%);
        border: 1.5px solid rgba(34, 211, 238, 0.38);
        border-radius: 12px;
        padding: 12px 15px;
        margin: 6px 0 12px 0;
        box-shadow: 0 6px 20px rgba(0, 0, 0, 0.25);
    }
    .spotlight-label {
        font-size: 0.72rem;
        font-weight: 800;
        text-transform: uppercase;
        letter-spacing: 0.6px;
        color: #67e8f9;
        margin-bottom: 3px;
    }
    .spotlight-label.is-today { color: #fca5a5; }
    .spotlight-label.is-tomorrow { color: #fcd34d; }

    div[data-baseweb="tab-list"] { gap: 8px !important; margin-bottom: 10px !important; }

    /* Analyse Container */
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.zeit-chart-container),
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.zeit-hotspot-container),
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.zeit-opponents-container),
    div[data-testid="stContainer"]:has(.zeit-chart-container),
    div[data-testid="stContainer"]:has(.zeit-hotspot-container),
    div[data-testid="stContainer"]:has(.zeit-opponents-container) {
        background-color: #12161f !important;
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
        border-radius: 12px !important;
        padding: 14px 18px !important;
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.25) !important;
        min-height: 290px !important;
        box-sizing: border-box !important;
    }
    @media (max-width: 768px) {
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.zeit-chart-container),
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.zeit-hotspot-container),
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.zeit-opponents-container),
        div[data-testid="stContainer"]:has(.zeit-chart-container),
        div[data-testid="stContainer"]:has(.zeit-hotspot-container),
        div[data-testid="stContainer"]:has(.zeit-opponents-container) {
            min-height: auto !important;
            margin-bottom: 10px !important;
        }
    }

    .kpi-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 14px; }
    @media (max-width: 768px) { .kpi-grid { grid-template-columns: repeat(2, 1fr); } }
    .kpi-tile { background: linear-gradient(180deg, #151b26 0%, #11151e 100%); border: 1px solid rgba(255, 255, 255, 0.09); border-radius: 12px; padding: 12px 14px; box-sizing: border-box; }
    .kpi-label { font-size: 0.72rem; font-weight: 700; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 4px; }
    .kpi-value { font-size: 1.45rem; font-weight: 800; color: #f8fafc; line-height: 1.15; }
    .kpi-sub { font-size: 0.74rem; color: #64748b; margin-top: 3px; }

    .zeit-header-title { font-size: 0.78rem; font-weight: 700; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.6px; margin-bottom: 3px; display: flex; justify-content: space-between; align-items: center; }
    .zeit-hero-number { font-size: 1.6rem; font-weight: 800; color: #f8fafc; line-height: 1.1; margin-bottom: 3px; }
    .zeit-hero-sub { font-size: 0.78rem; color: #64748b; margin-bottom: 10px; }
    .zeit-kpi-row { display: flex; gap: 6px; flex-wrap: wrap; }
    .zeit-kpi-tag { font-size: 0.72rem; font-weight: 700; padding: 2px 7px; border-radius: 4px; background: rgba(255, 255, 255, 0.05); border: 1px solid rgba(255, 255, 255, 0.1); color: #e2e8f0; }

    /* Karten-Akzente für Gemeldet / Spieltag */
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.reg-card-marker) {
        border: 1.5px solid rgba(16, 185, 129, 0.5) !important;
        background: linear-gradient(180deg, rgba(16, 185, 129, 0.07) 0%, rgba(17, 21, 30, 0) 65%) !important;
        border-radius: 14px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.reg-card-marker) > div { border: none !important; }

    div[data-testid="stVerticalBlockBorderWrapper"]:has(.today-card-marker) {
        border: 2px solid #ef4444 !important;
        background: linear-gradient(180deg, rgba(239, 68, 68, 0.14) 0%, rgba(17, 21, 30, 0) 70%) !important;
        box-shadow: 0 0 20px rgba(239, 68, 68, 0.3) !important;
        border-radius: 14px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.today-card-marker) > div { border: none !important; }

    div[data-testid="stVerticalBlockBorderWrapper"]:has(.tomorrow-card-marker) {
        border: 2px solid #f59e0b !important;
        background: linear-gradient(180deg, rgba(245, 158, 11, 0.12) 0%, rgba(17, 21, 30, 0) 70%) !important;
        border-radius: 14px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.tomorrow-card-marker) > div { border: none !important; }

    /* Lebendige Turnierkarte */
    .t-header {
        display: flex;
        align-items: center;
        gap: 14px;
        margin-bottom: 12px;
    }
    .t-logo {
        width: 58px;
        height: 58px;
        border-radius: 12px;
        object-fit: contain;
        padding: 4px;
        flex-shrink: 0;
        border: 1px solid rgba(255, 255, 255, 0.16);
        background: #f8fafc;
        box-shadow: 0 3px 10px rgba(0, 0, 0, 0.35);
        box-sizing: border-box;
    }
    @media (max-width: 768px) {
        .t-logo { width: 50px; height: 50px; }
    }
    .t-title-wrap { min-width: 0; flex: 1 1 auto; }
    .t-title {
        font-size: 1.03rem;
        font-weight: 700;
        color: #f8fafc;
        line-height: 1.3;
        word-break: break-word;
    }
    .t-meta-clean {
        font-size: 0.8rem;
        color: #94a3b8;
        margin-top: 3px;
        line-height: 1.35;
    }
    .t-badge-inline {
        font-size: 0.68rem;
        font-weight: 800;
        text-transform: uppercase;
        padding: 2px 7px;
        border-radius: 9999px;
        margin-left: 6px;
        vertical-align: middle;
        display: inline-block;
    }
    .badge-dabei {
        background: rgba(16, 185, 129, 0.2);
        color: #6ee7b7;
        border: 1px solid rgba(16, 185, 129, 0.45);
    }

    /* Die 3 Disziplin-Kacheln nebeneinander – frisch & farbig abgestimmt */
    .disc-trio {
        display: grid;
        grid-template-columns: repeat(3, 1fr);
        gap: 8px;
        margin-top: 4px;
    }
    @media (max-width: 768px) {
        .disc-trio { gap: 6px; }
    }
    .disc-box {
        background: rgba(56, 189, 248, 0.045);
        border: 1px solid rgba(56, 189, 248, 0.18);
        border-radius: 10px;
        padding: 9px 6px;
        text-align: center;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        min-height: 78px;
        box-sizing: border-box;
        transition: transform 0.15s ease, border-color 0.15s ease;
    }
    .disc-box:hover {
        transform: translateY(-1px);
        border-color: rgba(56, 189, 248, 0.35);
    }
    .disc-box.is-reg {
        background: linear-gradient(180deg, rgba(16, 185, 129, 0.18) 0%, rgba(16, 185, 129, 0.08) 100%);
        border: 1.5px solid #10b981;
        box-shadow: 0 2px 10px rgba(16, 185, 129, 0.15);
    }
    .disc-box.is-double {
        background: rgba(239, 68, 68, 0.14);
        border: 1.5px solid #ef4444;
    }
    .disc-box.is-vac {
        background: rgba(59, 130, 246, 0.1);
        border: 1px dashed rgba(96, 165, 250, 0.5);
    }
    .disc-box.is-muted {
        background: rgba(255, 255, 255, 0.015);
        border: 1px solid rgba(255, 255, 255, 0.06);
        opacity: 0.6;
    }
    .disc-box.is-gold {
        border: 1.5px solid #f59e0b !important;
        background: linear-gradient(180deg, rgba(245, 158, 11, 0.2) 0%, rgba(245, 158, 11, 0.07) 100%) !important;
    }
    .disc-box.is-silver {
        border: 1.5px solid #cbd5e1 !important;
        background: linear-gradient(180deg, rgba(148, 163, 184, 0.18) 0%, rgba(148, 163, 184, 0.06) 100%) !important;
    }
    .disc-box.is-bronze {
        border: 1.5px solid #f97316 !important;
        background: linear-gradient(180deg, rgba(249, 115, 22, 0.18) 0%, rgba(249, 115, 22, 0.06) 100%) !important;
    }

    .disc-box-title {
        font-size: 0.68rem;
        font-weight: 800;
        text-transform: uppercase;
        letter-spacing: 0.5px;
        color: #7dd3fc;
    }
    .disc-box.is-reg .disc-box-title { color: #6ee7b7; }
    .disc-box.is-muted .disc-box-title { color: #64748b; }
    .disc-box.is-vac .disc-box-title { color: #93c5fd; }

    .disc-box-day {
        font-size: 0.74rem;
        font-weight: 700;
        color: #f1f5f9;
        margin: 3px 0;
    }
    .disc-box-day.is-tba { color: #64748b; font-weight: 500; }

    .disc-box-status {
        font-size: 0.72rem;
        color: #7dd3fc;
        font-weight: 600;
        line-height: 1.25;
        word-break: break-word;
    }
    .disc-box.is-muted .disc-box-status { color: #64748b; font-weight: 500; }
    .disc-box.is-reg .disc-box-status { color: #4ade80; font-weight: 700; }
    .disc-box.is-reg .disc-box-status a { color: #6ee7b7; text-decoration: underline; }
    .disc-box.is-double .disc-box-status { color: #fca5a5; font-weight: 700; }
    .disc-box.is-vac .disc-box-status { color: #93c5fd; }
    .disc-box.is-gold .disc-box-status { color: #fde68a; }
    .disc-box.is-silver .disc-box-status { color: #e2e8f0; }
    .disc-box.is-bronze .disc-box-status { color: #fdba74; }

    .t-footer-clean {
        display: flex;
        justify-content: flex-end;
        align-items: center;
        margin-top: 10px;
    }
    .t-link-accent {
        font-size: 0.75rem;
        font-weight: 700;
        color: #38bdf8 !important;
        text-decoration: none !important;
        padding: 2px 8px;
        border-radius: 6px;
        background: rgba(56, 189, 248, 0.08);
        border: 1px solid rgba(56, 189, 248, 0.22);
        transition: all 0.15s ease;
    }
    .t-link-accent:hover {
        background: rgba(56, 189, 248, 0.18);
        border-color: rgba(56, 189, 248, 0.5);
    }

    /* Gegnerscouting */
    .scouting-team-card { border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 8px; padding: 8px 10px; margin-bottom: 7px; width: 100%; box-sizing: border-box; }
    .scouting-team-header { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px; padding-bottom: 5px; margin-bottom: 5px; border-bottom: 1px solid rgba(255, 255, 255, 0.07); }
    .scouting-player-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 3px 0; }
    .scouting-player-info { min-width: 0; flex: 1 1 auto; }
    .scouting-player-stats { display: flex; gap: 5px; flex-shrink: 0; align-items: center; }
    .scouting-stat-pill {
        font-size: 0.72rem; padding: 2px 6px; border-radius: 4px; white-space: nowrap;
        background: rgba(255, 255, 255, 0.05); border: 1px solid rgba(255, 255, 255, 0.1); color: #cbd5e1;
    }
    .opp-link:hover { text-decoration: underline !important; color: #22d3ee !important; }
    .opp-h2h-badge:hover { filter: brightness(1.2); border-color: rgba(34, 211, 238, 0.5) !important; }
    </style>
    """
