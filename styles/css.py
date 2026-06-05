import streamlit as st


def inject_global_css():
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Syne:wght@400;500;600;700;800&family=DM+Sans:wght@300;400;500;600;700&family=DM+Mono:wght@300;400;500&display=swap');

        :root {
            --bg-base: #080b11;
            --bg-surface: #0d1117;
            --bg-elevated: #131923;
            --bg-hover: #192030;
            --bg-input: #111620;

            --text-primary: #e8edf3;
            --text-secondary: #7d92a8;
            --text-muted: #3d5068;

            --blue: #38bdf8;
            --green: #34d399;
            --red: #f87171;
            --amber: #fbbf24;
            --purple: #a78bfa;

            --blue-dim: rgba(56,189,248,0.08);
            --green-dim: rgba(52,211,153,0.10);
            --red-dim: rgba(248,113,113,0.10);
            --amber-dim: rgba(251,191,36,0.10);
            --purple-dim: rgba(167,139,250,0.10);

            --blue-border: rgba(56,189,248,0.22);
            --green-border: rgba(52,211,153,0.22);
            --red-border: rgba(248,113,113,0.22);
            --amber-border: rgba(251,191,36,0.22);
            --purple-border: rgba(167,139,250,0.22);

            --border-subtle: rgba(255,255,255,0.055);
            --border-default: rgba(255,255,255,0.09);
            --border-strong: rgba(255,255,255,0.14);

            --font-display: 'Syne', sans-serif;
            --font-body: 'DM Sans', sans-serif;
            --font-mono: 'DM Mono', monospace;

            --r-sm: 6px;
            --r-md: 10px;
            --r-lg: 14px;
            --r-xl: 20px;

            --space-xs: 6px;
            --space-sm: 10px;
            --space-md: 14px;
            --space-lg: 20px;
        }

        html, body, .stApp {
            background: var(--bg-base) !important;
            color: var(--text-primary) !important;
            font-family: var(--font-body) !important;
        }

        #MainMenu, footer, header {
            visibility: hidden;
        }

        .stDeployButton {
            display: none !important;
        }

        .block-container {
            padding: 24px 28px 36px !important;
            max-width: 100% !important;
        }

        hr {
            border-color: var(--border-subtle) !important;
            margin: var(--space-lg) 0 !important;
        }

        /* ---------- Streamlit layout rhythm ---------- */

        [data-testid="stVerticalBlock"] > [data-testid="stVerticalBlock"] {
            gap: 0.45rem !important;
        }

        [data-testid="column"] {
            gap: 0.5rem !important;
        }

        [data-testid="stMetric"] {
            background: var(--bg-surface) !important;
            border: 1px solid var(--border-subtle) !important;
            border-radius: var(--r-md) !important;
            padding: 10px 12px !important;
        }

        [data-testid="stMetricLabel"] {
            font-family: var(--font-mono) !important;
            font-size: 10px !important;
            color: var(--text-muted) !important;
            text-transform: uppercase !important;
            letter-spacing: 0.08em !important;
        }

        [data-testid="stMetricValue"] {
            font-family: var(--font-display) !important;
            font-size: 1.35rem !important;
        }

        [data-testid="stPlotlyChart"] {
            margin-top: 0 !important;
            margin-bottom: 0 !important;
        }

        .stTabs [data-baseweb="tab-list"] {
            gap: 4px !important;
            background: transparent !important;
            border-bottom: 1px solid var(--border-subtle) !important;
            margin-bottom: var(--space-md) !important;
        }

        .stTabs [data-baseweb="tab"] {
            font-family: var(--font-mono) !important;
            font-size: 11px !important;
            letter-spacing: 0.06em !important;
            text-transform: uppercase !important;
            color: var(--text-muted) !important;
            padding: 8px 14px !important;
            background: transparent !important;
        }

        .stTabs [aria-selected="true"] {
            color: var(--text-primary) !important;
            border-bottom: 2px solid var(--blue) !important;
        }

        /* ---------- Inputs ---------- */

        .stTextInput > label,
        .stSelectbox > label,
        .stNumberInput > label,
        .stDateInput > label {
            font-family: var(--font-mono) !important;
            font-size: 10px !important;
            color: var(--text-muted) !important;
            text-transform: uppercase !important;
            letter-spacing: 0.10em !important;
        }

        .stTextInput input,
        .stNumberInput input,
        .stDateInput input,
        .stSelectbox > div > div {
            background: var(--bg-input) !important;
            border: 1px solid var(--border-default) !important;
            border-radius: var(--r-md) !important;
            color: var(--text-primary) !important;
        }

        /* ---------- Buttons ---------- */

        .stButton > button {
            border-radius: var(--r-md) !important;
            font-family: var(--font-body) !important;
            font-weight: 500 !important;
            border: 1px solid var(--border-default) !important;
        }

        .stButton > button[kind="primary"] {
            background: linear-gradient(135deg, #38bdf8, #3b82f6) !important;
            color: white !important;
            border: none !important;
        }

        .stButton > button[kind="secondary"] {
            background: var(--bg-elevated) !important;
            color: var(--text-secondary) !important;
        }

        .stButton > button:hover {
            transform: translateY(-1px);
        }

        /* ---------- Sidebar ---------- */

        [data-testid="stSidebar"] {
            background: var(--bg-surface) !important;
            border-right: 1px solid var(--border-subtle) !important;
        }

        [data-testid="stSidebarContent"] {
            padding: 0 !important;
        }

        .sb-brand {
            display: flex;
            align-items: center;
            gap: 11px;
            padding: 20px 16px 16px;
            border-bottom: 1px solid var(--border-subtle);
        }

        .sb-brand-mark {
            width: 32px;
            height: 32px;
            border-radius: 8px;
            background: linear-gradient(135deg, #38bdf8, #3b82f6);
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-family: var(--font-display);
            font-weight: 800;
        }

        .sb-brand-name {
            font-family: var(--font-display);
            font-size: 14px;
            font-weight: 700;
            color: var(--text-primary);
        }

        .sb-brand-tag {
            font-family: var(--font-mono);
            font-size: 9px;
            color: var(--text-muted);
            text-transform: uppercase;
            letter-spacing: 0.12em;
        }

        .sb-micro-label {
            font-family: var(--font-mono) !important;
            font-size: 9px !important;
            color: var(--text-muted) !important;
            letter-spacing: 0.14em !important;
            text-transform: uppercase !important;
            padding: 14px 16px 4px !important;
            margin: 0 !important;
        }

        .sb-hairline {
            height: 1px;
            background: var(--border-subtle);
            margin: 12px 16px;
        }

        /* ---------- Sidebar Stats Card ---------- */

        .sb-stats-card {
            background: linear-gradient(
                180deg,
                rgba(15,23,42,.92),
                rgba(9,12,20,.96)
            );
            border: 1px solid rgba(255,255,255,.06);
            border-radius: 22px;
            padding: 18px;
            margin: 4px 12px;
            box-shadow:
                0 10px 30px rgba(0,0,0,.28),
                inset 0 1px 0 rgba(255,255,255,.03);
        }

        .sb-stats-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
        }

        .sb-stats-row--main {
            margin-bottom: 14px;
        }

        .sb-stats-label {
            font-size: 10px;
            letter-spacing: .14em;
            text-transform: uppercase;
            color: var(--text-muted);
            font-family: var(--font-mono);
        }

        .sb-stats-value {
            font-size: 24px;
            font-weight: 700;
            color: white;
            margin-top: 4px;
            font-family: var(--font-display);
        }

        .sb-stats-sub {
            border-top: 1px solid rgba(255,255,255,.06);
            padding-top: 12px;
        }

        .sb-stats-sublabel {
            color: var(--text-muted);
            font-size: 12px;
        }

        .sb-stats-subvalue {
            color: white;
            font-size: 13px;
            font-weight: 600;
        }

        /* ---------- KPI Cards ---------- */

        .kpi-card {
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            border-radius: var(--r-lg);
            padding: 16px 18px 14px;
            min-height: 118px;
        }

        .kpi-card.accent-blue { border-top: 2px solid var(--blue); }
        .kpi-card.accent-green { border-top: 2px solid var(--green); }
        .kpi-card.accent-amber { border-top: 2px solid var(--amber); }
        .kpi-card.accent-purple { border-top: 2px solid var(--purple); }
        .kpi-card.accent-red { border-top: 2px solid var(--red); }

        .kpi-label {
            font-family: var(--font-mono);
            font-size: 10px;
            color: var(--text-muted);
            text-transform: uppercase;
            letter-spacing: 0.11em;
            margin-bottom: 8px;
        }

        .kpi-value {
            font-family: var(--font-display);
            font-size: 24px;
            font-weight: 700;
            color: var(--text-primary);
            line-height: 1.15;
        }

        .kpi-value.positive {
            color: var(--green);
        }

        .kpi-value.negative {
            color: var(--red);
        }

        .kpi-sub {
            margin-top: 6px;
            font-family: var(--font-mono);
            font-size: 10.5px;
            color: var(--text-muted);
        }

        /* ---------- Panels ---------- */

        .glass-panel {
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            border-radius: var(--r-lg);
            padding: 16px 18px;
            margin-bottom: 12px;
        }

        .panel-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 12px;
        }

        .panel-title {
            font-family: var(--font-display);
            font-size: 14px;
            font-weight: 600;
            color: var(--text-primary);
        }

        .panel-meta {
            font-family: var(--font-mono);
            font-size: 10.5px;
            color: var(--text-muted);
        }

        .section-title {
            font-family: var(--font-display);
            font-size: 14px;
            font-weight: 600;
            color: var(--text-primary);
            margin-bottom: 10px;
        }

        /* ---------- Insight Cards ---------- */

        .insight-card {
            display: flex;
            gap: 12px;
            background: var(--bg-elevated);
            border: 1px solid var(--border-subtle);
            border-radius: var(--r-lg);
            padding: 12px 14px;
            margin-bottom: 8px;
        }

        .insight-card.success { border-left: 3px solid var(--green); }
        .insight-card.warning { border-left: 3px solid var(--amber); }
        .insight-card.danger { border-left: 3px solid var(--red); }
        .insight-card.info { border-left: 3px solid var(--blue); }

        .insight-icon {
            width: 32px;
            height: 32px;
            border-radius: 8px;
            display: flex;
            align-items: center;
            justify-content: center;
        }

        .insight-icon.success { background: var(--green-dim); color: var(--green); }
        .insight-icon.warning { background: var(--amber-dim); color: var(--amber); }
        .insight-icon.danger { background: var(--red-dim); color: var(--red); }
        .insight-icon.info { background: var(--blue-dim); color: var(--blue); }

        .insight-title {
            font-size: 13.5px;
            font-weight: 600;
            margin-bottom: 4px;
        }

        .insight-body {
            font-size: 12.5px;
            color: var(--text-secondary);
            line-height: 1.55;
        }

        /* ---------- Dataframes ---------- */

        .stDataFrame {
            border: 1px solid var(--border-subtle) !important;
            border-radius: var(--r-lg) !important;
            overflow: hidden !important;
        }

        [data-testid="stDataFrame"] thead tr th {
            background: var(--bg-elevated) !important;
            color: var(--text-muted) !important;
            font-family: var(--font-mono) !important;
            font-size: 10.5px !important;
            text-transform: uppercase !important;
            letter-spacing: 0.08em !important;
        }

        [data-testid="stDataFrame"] tbody tr td {
            background: var(--bg-surface) !important;
            color: var(--text-primary) !important;
            font-size: 12.5px !important;
            padding-top: 6px !important;
            padding-bottom: 6px !important;
        }

        [data-testid="stDataFrame"] tbody tr:hover td {
            background: var(--bg-elevated) !important;
        }

        /* ---------- Page Header ---------- */

        .page-header {
            display: flex;
            justify-content: space-between;
            align-items: flex-end;
            padding-bottom: 14px;
            margin-bottom: 16px;
            border-bottom: 1px solid var(--border-subtle);
        }

        .page-title {
            font-family: var(--font-display);
            font-size: 24px;
            font-weight: 700;
            color: var(--text-primary);
            line-height: 1.1;
        }

        .page-subtitle {
            font-size: 12px;
            color: var(--text-muted);
            margin-top: 4px;
        }

        .page-badge {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 5px 12px;
            border-radius: 20px;
            font-family: var(--font-mono);
            font-size: 10.5px;
            background: var(--blue-dim);
            color: var(--blue);
            border: 1px solid var(--blue-border);
        }

        .status-dot {
            width: 6px;
            height: 6px;
            border-radius: 50%;
            background: var(--green);
            display: inline-block;
        }

        /* ---------- Export cards ---------- */

        .export-card {
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            border-radius: var(--r-lg);
            padding: 14px 16px 10px;
            margin-bottom: 8px;
        }

        .export-card-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            margin-bottom: 6px;
        }

        .export-card-title {
            font-family: var(--font-display);
            font-size: 14px;
            font-weight: 600;
            color: var(--text-primary);
        }

        .export-card-meta {
            font-family: var(--font-mono);
            font-size: 10px;
            color: var(--text-muted);
            white-space: nowrap;
        }

        .export-card-desc {
            font-size: 12px;
            color: var(--text-secondary);
            line-height: 1.45;
            margin-bottom: 0;
        }

        /* ---------- Utility ---------- */

        .gap-sm { height: 6px; }
        .gap-md { height: 12px; }
        .gap-lg { height: 18px; }

        ::-webkit-scrollbar {
            width: 5px;
            height: 5px;
        }

        ::-webkit-scrollbar-thumb {
            background: rgba(255,255,255,0.12);
            border-radius: 4px;
        }

        </style>
        """,
        unsafe_allow_html=True,
    )