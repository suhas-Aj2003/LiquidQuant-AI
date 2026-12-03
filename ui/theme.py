from __future__ import annotations

import html
from typing import Optional
import streamlit as st

COLORS = {
    "bg_navy": "#060b16",
    "bg_card": "#0f172a",
    "bg_card_soft": "#162038",
    "border": "rgba(148, 163, 184, 0.18)",
    "text_primary": "#f8fafc",
    "text_muted": "#94a3b8",
    "green": "#22c55e",
    "red": "#ef4444",
    "blue": "#38bdf8",
    "indigo": "#818cf8",
    "amber": "#f59e0b",
}


def format_inr(value: Optional[float], decimals: int = 2) -> str:
    if value is None:
        return "—"
    try:
        num = float(value)
    except (TypeError, ValueError):
        return "—"
    sign = "-" if num < 0 else ""
    num = abs(num)
    if decimals == 0:
        return f"{sign}₹{num:,.0f}"
    return f"{sign}₹{num:,.{decimals}f}"


def inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;600&display=swap');

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        }
        .stApp {
            background: radial-gradient(circle at 12% 14%, rgba(56, 189, 248, 0.10), transparent 36%),
                        radial-gradient(circle at 88% 12%, rgba(129, 140, 248, 0.10), transparent 40%),
                        linear-gradient(170deg, #050914 0%, #0a1224 55%, #060b16 100%);
            color: #f8fafc;
        }
        section[data-testid="stSidebar"] {
            background: linear-gradient(180deg, #080f1f 0%, #0b1428 100%);
            border-right: 1px solid rgba(148, 163, 184, 0.14);
        }
        .lq-card {
            background: linear-gradient(145deg, rgba(20, 30, 54, 0.92), rgba(13, 21, 38, 0.92));
            border: 1px solid rgba(148, 163, 184, 0.18);
            border-radius: 16px;
            padding: 16px 18px;
            margin-bottom: 12px;
            box-shadow: 0 12px 32px -12px rgba(0, 0, 0, 0.55);
        }
        .lq-kpi {
            background: rgba(17, 26, 46, 0.88);
            border: 1px solid rgba(148, 163, 184, 0.16);
            border-radius: 14px;
            padding: 14px 16px;
            height: 100%;
        }
        .lq-kpi-label {
            font-size: 0.75rem;
            color: #94a3b8;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            margin-bottom: 4px;
        }
        .lq-kpi-val {
            font-family: 'JetBrains Mono', monospace;
            font-size: 1.32rem;
            font-weight: 700;
            color: #f8fafc;
            font-variant-numeric: tabular-nums;
        }
        .lq-kpi-delta-pos { color: #22c55e; font-size: 0.82rem; font-weight: 600; font-family: 'JetBrains Mono', monospace; }
        .lq-kpi-delta-neg { color: #ef4444; font-size: 0.82rem; font-weight: 600; font-family: 'JetBrains Mono', monospace; }
        .lq-kpi-delta-neu { color: #38bdf8; font-size: 0.82rem; font-weight: 500; }
        .lq-badge {
            display: inline-block;
            padding: 3px 10px;
            border-radius: 9999px;
            font-size: 0.72rem;
            font-weight: 600;
            margin-right: 6px;
            margin-bottom: 4px;
            border: 1px solid transparent;
        }
        .lq-badge-blue { background: rgba(56,189,248,0.14); color: #7dd3fc; border-color: rgba(56,189,248,0.35); }
        .lq-badge-green { background: rgba(34,197,94,0.14); color: #86efac; border-color: rgba(34,197,94,0.35); }
        .lq-badge-red { background: rgba(239,68,68,0.14); color: #fca5a5; border-color: rgba(239,68,68,0.35); }
        .lq-badge-amber { background: rgba(245,158,11,0.14); color: #fcd34d; border-color: rgba(245,158,11,0.35); }
        .lq-badge-indigo { background: rgba(129,140,248,0.16); color: #c7d2fe; border-color: rgba(129,140,248,0.40); }
        .lq-badge-slate { background: rgba(148,163,184,0.14); color: #cbd5e1; border-color: rgba(148,163,184,0.30); }
        .lq-header-box {
            background: linear-gradient(135deg, rgba(22, 34, 61, 0.92), rgba(14, 22, 42, 0.95));
            border: 1px solid rgba(56, 189, 248, 0.22);
            border-radius: 16px;
            padding: 18px 20px;
            margin-bottom: 16px;
        }
        .lq-header-title {
            font-size: 1.45rem;
            font-weight: 700;
            color: #f8fafc;
            margin: 6px 0 4px 0;
            letter-spacing: -0.01em;
        }
        .lq-header-sub {
            font-size: 0.88rem;
            color: #cbd5e1;
            margin: 0;
        }
        div[data-testid="stMetric"] {
            background: rgba(17, 26, 46, 0.88);
            border: 1px solid rgba(148, 163, 184, 0.16);
            border-radius: 14px;
            padding: 12px 14px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_badge(text: str, tone: str = "blue") -> str:
    safe_text = html.escape(str(text))
    tone_cls = {
        "blue": "lq-badge-blue",
        "sky": "lq-badge-blue",
        "green": "lq-badge-green",
        "emerald": "lq-badge-green",
        "red": "lq-badge-red",
        "rose": "lq-badge-red",
        "amber": "lq-badge-amber",
        "indigo": "lq-badge-indigo",
        "slate": "lq-badge-slate",
    }.get(tone, "lq-badge-blue")
    return f'<span class="lq-badge {tone_cls}">{safe_text}</span>'


def render_page_header(
    title: str,
    subtitle: str,
    *,
    feature_num: Optional[int] = None,
    priority: bool = False,
    status_text: str = "Engine Active",
) -> None:
    badges = []
    if feature_num is not None:
        badges.append(render_badge(f"Feature #{feature_num}", "slate"))
    if priority:
        badges.append(render_badge("Highest Priority Engine", "indigo"))
    badges.append(render_badge(status_text, "green"))

    st.markdown(
        f"""
        <div class="lq-header-box">
            <div>{''.join(badges)}</div>
            <div class="lq-header-title">{html.escape(title)}</div>
            <p class="lq-header-sub">{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str,
    *,
    delta: Optional[str] = None,
    tone: str = "neutral",
    subtext: Optional[str] = None,
) -> None:
    delta_cls = {
        "positive": "lq-kpi-delta-pos",
        "negative": "lq-kpi-delta-neg",
    }.get(tone, "lq-kpi-delta-neu")
    delta_html = f'<div class="{delta_cls}">{html.escape(delta)}</div>' if delta else ""
    sub_html = f'<div style="font-size:0.74rem;color:#94a3b8;margin-top:4px;">{html.escape(subtext)}</div>' if subtext else ""
    st.markdown(
        f"""
        <div class="lq-kpi">
            <div class="lq-kpi-label">{html.escape(label)}</div>
            <div class="lq-kpi-val">{html.escape(value)}</div>
            {delta_html}
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_beginner_guide(
    *,
    what: str,
    why: str,
    impact: str,
    helps: str,
    limits: str,
) -> None:
    if not st.session_state.get("beginner_mode", True):
        return
    with st.expander("Beginner Guide: What does this mean & how does it help?", expanded=False):
        c1, c2 = st.columns(2)
        with c1:
            st.markdown(f"**What it means:** {what}")
            st.markdown(f"**Possible impact:** {impact}")
        with c2:
            st.markdown(f"**Why it matters:** {why}")
            st.markdown(f"**How it helps you:** {helps}")
        st.warning(f"**Limitations:** {limits}")


def render_disclaimer_banner(text: str, tone: str = "info") -> None:
    if tone == "warning":
        st.warning(text)
    else:
        st.info(text)
