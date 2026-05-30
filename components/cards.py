import streamlit as st


# ─────────────────────────────────────────────────────────────
#  ACCENT MAP  (pass as accent= kwarg)
#  "blue" | "green" | "amber" | "purple" | "red"
# ─────────────────────────────────────────────────────────────
_ACCENT_COLORS = {
    "blue":   "#38bdf8",
    "green":  "#34d399",
    "amber":  "#fbbf24",
    "purple": "#a78bfa",
    "red":    "#f87171",
}


def hero_card(title: str, value: str, subtitle: str, accent: str = "blue") -> None:
    """
    Premium KPI metric card.

    Parameters
    ----------
    title    : short metric label  (e.g. "Portfolio Value")
    value    : formatted number    (e.g. "$182,400.00")
    subtitle : secondary line      (e.g. "Total account value")
    accent   : colour key — "blue" | "green" | "amber" | "purple" | "red"
    """
    # Determine value colour from sign (for P&L cards)
    val_class = ""
    if value.startswith("+") or (value.startswith("$") and not value.startswith("$-")):
        if "profit" in title.lower() or "p&l" in title.lower() or "gain" in title.lower():
            val_class = "positive"
    if value.startswith("-") or value.startswith("$-"):
        val_class = "negative"

    st.markdown(
        f"""
        <div class="kpi-card accent-{accent}">
            <div class="kpi-label">{title}</div>
            <div class="kpi-value {val_class}">{value}</div>
            <div class="kpi-sub">{subtitle}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def insight_card(title: str, message: str, severity: str = "info") -> None:
    """
    Insight / alert card with left accent border.

    severity : "success" | "warning" | "danger" | "info"
    """
    icons = {
        "success": "✓",
        "warning": "⚠",
        "danger":  "!",
        "info":    "i",
    }
    icon = icons.get(severity, "i")
    sev  = severity if severity in icons else "info"

    st.markdown(
        f"""
        <div class="insight-card {sev}">
            <div class="insight-icon {sev}">{icon}</div>
            <div>
                <div class="insight-title {sev}">{title}</div>
                <div class="insight-body">{message}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )