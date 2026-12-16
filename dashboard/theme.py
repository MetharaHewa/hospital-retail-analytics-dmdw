"""Visual theme: colours, Plotly template, CSS and small UI helpers."""

from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

ACCENT = "#00C0FF"
GOOD = "#4ADE80"
WARN = "#FBBF24"
BAD = "#F87171"
MUTED = "#94A3B8"
CARD_BG = "#161B26"

# Categorical palette - distinct hues that stay readable on a dark background
PALETTE = ["#00C0FF", "#FF8A5B", "#7BD389", "#C792EA", "#FFD166", "#FF6B9D", "#4DD0E1", "#BCAAA4"]
SEVERITY_COLORS = {"Low": GOOD, "Medium": WARN, "High": "#FB923C", "Critical": BAD}
SENTIMENT_COLORS = {"Positive": GOOD, "Neutral": MUTED, "Negative": BAD}
RISK_COLORS = {"Low": GOOD, "Medium": WARN, "High": BAD}


def register_plotly_template() -> None:
    template = go.layout.Template(pio.templates["plotly_dark"])
    template.layout.update(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        colorway=PALETTE,
        font=dict(family="Inter, Segoe UI, sans-serif", size=13, color="#E2E8F0"),
        title=dict(font=dict(size=16), x=0, xanchor="left", y=0.98, yanchor="top"),
        margin=dict(l=10, r=10, t=85, b=10),
        hoverlabel=dict(font_size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text=""),
        xaxis=dict(gridcolor="rgba(148,163,184,0.12)", zeroline=False),
        yaxis=dict(gridcolor="rgba(148,163,184,0.12)", zeroline=False),
    )
    pio.templates["dmdw"] = template
    pio.templates.default = "dmdw"


CSS = f"""
<style>
.block-container {{ padding-top: 2.2rem; padding-bottom: 2rem; }}
[data-testid="stMetric"] {{
    background: {CARD_BG};
    border: 1px solid rgba(148,163,184,0.15);
    border-left: 4px solid {ACCENT};
    border-radius: 10px;
    padding: 14px 16px;
}}
[data-testid="stMetricLabel"] p {{ color: {MUTED}; font-size: 0.85rem; }}
[data-testid="stMetricValue"] {{ font-size: 1.6rem; }}
.page-subtitle {{ color: {MUTED}; margin-top: -0.6rem; margin-bottom: 1.2rem; }}
.pill {{
    display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 0.8rem;
    background: rgba(0,192,255,0.12); color: {ACCENT}; border: 1px solid rgba(0,192,255,0.35);
    margin-right: 6px;
}}
.risk-card {{
    background: {CARD_BG}; border-radius: 12px; padding: 18px 20px;
    border: 1px solid rgba(148,163,184,0.15);
}}
.risk-card .big {{ font-size: 2.4rem; font-weight: 700; line-height: 1.1; }}
</style>
"""


def apply_theme() -> None:
    register_plotly_template()
    st.markdown(CSS, unsafe_allow_html=True)


def page_header(title: str, subtitle: str) -> None:
    st.title(title)
    st.markdown(f'<p class="page-subtitle">{subtitle}</p>', unsafe_allow_html=True)


def show(fig: go.Figure, height: int | None = None) -> None:
    if height:
        fig.update_layout(height=height)
    # theme=None keeps our own Plotly template instead of Streamlit's default styling
    st.plotly_chart(fig, theme=None, config={"displaylogo": False})


def money(value: float, currency: str = "LKR") -> str:
    """Compact currency with ~3 significant digits: LKR 1.35B, LKR 468M, LKR 93.5K."""
    for div, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= div:
            scaled = value / div
            decimals = 0 if abs(scaled) >= 100 else 1 if abs(scaled) >= 10 else 2
            return f"{currency} {scaled:,.{decimals}f}{suffix}"
    return f"{currency} {value:,.0f}"
