from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import networkx as nx
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

BG_TRANSPARENT = "rgba(0,0,0,0)"
GRID_COLOR = "rgba(148, 163, 184, 0.14)"
TEXT_COLOR = "#e2e8f0"
GREEN = "#22c55e"
RED = "#ef4444"
BLUE = "#38bdf8"
INDIGO = "#818cf8"
AMBER = "#f59e0b"
PALETTE = [
    "#38bdf8", "#818cf8", "#22c55e", "#f59e0b", "#f472b6",
    "#2dd4bf", "#fb7185", "#60a5fa", "#a78bfa", "#4ade80",
]


def _apply_dark_layout(fig: go.Figure, *, title: str = "", height: int = 380) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=14, color="#f8fafc")) if title else None,
        paper_bgcolor=BG_TRANSPARENT,
        plot_bgcolor="rgba(15, 23, 42, 0.55)",
        font=dict(color=TEXT_COLOR, family="Inter, sans-serif", size=12),
        height=height,
        margin=dict(l=36, r=24, t=44 if title else 24, b=36),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            bgcolor="rgba(15,23,42,0.5)",
        ),
        xaxis=dict(gridcolor=GRID_COLOR, zerolinecolor=GRID_COLOR),
        yaxis=dict(gridcolor=GRID_COLOR, zerolinecolor=GRID_COLOR),
    )
    return fig


def plot_price_history(bars: List[Dict[str, Any]], symbol: str, chart_mode: str = "Candlestick") -> go.Figure:
    df = pd.DataFrame(bars)
    if df.empty:
        return _apply_dark_layout(go.Figure(), title=f"{symbol} — No Historical Bars", height=320)

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.06,
        row_heights=[0.74, 0.26],
    )

    if chart_mode == "Candlestick":
        fig.add_trace(
            go.Candlestick(
                x=df["date"],
                open=df["open"],
                high=df["high"],
                low=df["low"],
                close=df["close"],
                name=symbol,
                increasing_line_color=GREEN,
                decreasing_line_color=RED,
            ),
            row=1,
            col=1,
        )
    else:
        fig.add_trace(
            go.Scatter(
                x=df["date"],
                y=df["close"],
                mode="lines",
                name="Close",
                line=dict(color=BLUE, width=2.2),
                fill="tozeroy",
                fillcolor="rgba(56, 189, 248, 0.14)",
            ),
            row=1,
            col=1,
        )

    vol_colors = [GREEN if c >= o else RED for c, o in zip(df["close"], df["open"])]
    fig.add_trace(
        go.Bar(x=df["date"], y=df["volume"], name="Volume", marker_color=vol_colors, opacity=0.7),
        row=2,
        col=1,
    )

    _apply_dark_layout(fig, title=f"{symbol} — Price & Volume History", height=430)
    fig.update_layout(xaxis_rangeslider_visible=False, showlegend=False)
    fig.update_yaxes(title_text="Price (₹)", row=1, col=1, gridcolor=GRID_COLOR)
    fig.update_yaxes(title_text="Vol", row=2, col=1, gridcolor=GRID_COLOR)
    fig.update_xaxes(gridcolor=GRID_COLOR)
    return fig


def plot_technical_indicators(series: List[Dict[str, Any]], symbol: str) -> go.Figure:
    df = pd.DataFrame(series)
    if df.empty:
        return _apply_dark_layout(go.Figure(), title=f"{symbol} Technicals", height=420)

    fig = make_subplots(
        rows=3,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.06,
        row_heights=[0.52, 0.24, 0.24],
        subplot_titles=("Price, SMA 20/50, Bollinger Bands & VWAP", "Wilder RSI (14)", "MACD & Signal"),
    )

    fig.add_trace(
        go.Scatter(x=df["date"], y=df["bb_upper"], name="BB Upper", line=dict(color="rgba(129,140,248,0.6)", dash="dot")),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=df["date"],
            y=df["bb_lower"],
            name="BB Lower",
            line=dict(color="rgba(129,140,248,0.6)", dash="dot"),
            fill="tonexty",
            fillcolor="rgba(129, 140, 248, 0.08)",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(go.Scatter(x=df["date"], y=df["sma_20"], name="SMA 20", line=dict(color=BLUE, width=1.6)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["date"], y=df["sma_50"], name="SMA 50", line=dict(color=AMBER, width=1.6)), row=1, col=1)
    if "vwap_20" in df.columns:
        fig.add_trace(
            go.Scatter(x=df["date"], y=df["vwap_20"], name="VWAP 20", line=dict(color="#2dd4bf", width=1.3, dash="dash")),
            row=1,
            col=1,
        )
    fig.add_trace(go.Scatter(x=df["date"], y=df["close"], name="Close", line=dict(color="#f8fafc", width=2.2)), row=1, col=1)

    # RSI
    fig.add_trace(go.Scatter(x=df["date"], y=df["rsi_14"], name="RSI-14", line=dict(color=INDIGO, width=1.8)), row=2, col=1)
    fig.add_hline(y=70, line_dash="dash", line_color=RED, opacity=0.6, row=2, col=1)
    fig.add_hline(y=30, line_dash="dash", line_color=GREEN, opacity=0.6, row=2, col=1)

    # MACD
    macd_hist = df["macd"] - df["macd_signal"]
    hist_colors = [GREEN if v >= 0 else RED for v in macd_hist.fillna(0)]
    fig.add_trace(go.Bar(x=df["date"], y=macd_hist, name="MACD Hist", marker_color=hist_colors, opacity=0.65), row=3, col=1)
    fig.add_trace(go.Scatter(x=df["date"], y=df["macd"], name="MACD", line=dict(color=BLUE, width=1.6)), row=3, col=1)
    fig.add_trace(go.Scatter(x=df["date"], y=df["macd_signal"], name="Signal", line=dict(color=AMBER, width=1.4)), row=3, col=1)

    _apply_dark_layout(fig, title=f"{symbol} — Multi-Indicator Technical Analysis", height=640)
    fig.update_yaxes(gridcolor=GRID_COLOR)
    fig.update_xaxes(gridcolor=GRID_COLOR)
    return fig


def plot_forecast_models(forecast: Dict[str, Any]) -> go.Figure:
    models = forecast.get("models", [])
    names = [m["model_name"] for m in models] + ["Ensemble"]
    prices = [m["predicted_price"] for m in models] + [forecast["ensemble_predicted_price"]]
    rets = [m["predicted_return_pct"] for m in models] + [forecast["ensemble_return_pct"]]
    colors = [BLUE, INDIGO, "#2dd4bf", "#a78bfa", GREEN if forecast["ensemble_return_pct"] >= 0 else RED]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=names,
            y=prices,
            marker_color=colors,
            text=[f"₹{p:,.2f}<br>({r:+.2f}%)" for p, r in zip(prices, rets)],
            textposition="outside",
            name="Predicted Price",
        )
    )
    curr_px = float(forecast["current_price"])
    band = forecast["prediction_band"]
    fig.add_hline(y=curr_px, line_dash="dash", line_color="#cbd5e1", annotation_text=f"Current ₹{curr_px:,.2f}")
    fig.add_hrect(
        y0=band["lower_bound"],
        y1=band["upper_bound"],
        fillcolor="rgba(56, 189, 248, 0.10)",
        line_width=0,
        annotation_text="90% Statistical Range",
        annotation_position="top left",
    )
    all_vals = prices + [curr_px, band["lower_bound"], band["upper_bound"]]
    y_min = min(all_vals) * 0.97
    y_max = max(all_vals) * 1.03
    _apply_dark_layout(
        fig,
        title=f"{forecast['display_symbol']} — {forecast['horizon_days']}D Model Forecasts & 90% Band",
        height=390,
    )
    fig.update_layout(showlegend=False, yaxis_range=[y_min, y_max])
    return fig


def plot_news_sentiment(articles: List[Dict[str, Any]]) -> go.Figure:
    if not articles:
        return _apply_dark_layout(go.Figure(), title="News Sentiment Breakdown", height=300)

    counts = {"positive": 0, "neutral": 0, "negative": 0}
    for a in articles:
        lbl = a.get("sentiment_label", "neutral")
        counts[lbl] = counts.get(lbl, 0) + 1

    fig = go.Figure(
        data=[
            go.Pie(
                labels=["Positive", "Neutral", "Negative"],
                values=[counts["positive"], counts["neutral"], counts["negative"]],
                hole=0.58,
                marker=dict(colors=[GREEN, "#64748b", RED]),
                textinfo="label+value",
            )
        ]
    )
    _apply_dark_layout(fig, title="Headline Sentiment Distribution", height=320)
    return fig


def plot_portfolio_allocations(allocations: List[Dict[str, Any]], title: str = "Portfolio Weight Allocation") -> go.Figure:
    if not allocations:
        return _apply_dark_layout(go.Figure(), title=title, height=340)
    labels = [a.get("display_symbol") or a["symbol"].replace(".NS", "") for a in allocations]
    weights = [a["weight_pct"] for a in allocations]

    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=weights,
                hole=0.55,
                marker=dict(colors=PALETTE[: len(labels)]),
                textinfo="label+percent",
            )
        ]
    )
    _apply_dark_layout(fig, title=title, height=360)
    return fig


def plot_efficient_frontier(opt_data: Dict[str, Any]) -> go.Figure:
    frontier = opt_data.get("efficient_frontier", [])
    if not frontier:
        return _apply_dark_layout(go.Figure(), title="Efficient Frontier", height=360)

    vols = [p["volatility_pct"] for p in frontier]
    rets = [p["expected_return_pct"] for p in frontier]
    sharpes = [p["sharpe"] for p in frontier]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=vols,
            y=rets,
            mode="lines+markers",
            name="Efficient Frontier",
            line=dict(color=BLUE, width=2),
            marker=dict(size=9, color=sharpes, colorscale="Viridis", showscale=True, colorbar=dict(title="Sharpe")),
            text=[f"Sharpe: {s:.2f}" for s in sharpes],
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[opt_data["expected_volatility_pct"]],
            y=[opt_data["expected_return_pct"]],
            mode="markers",
            name=f"Selected ({opt_data['objective']})",
            marker=dict(size=15, color=GREEN, symbol="star", line=dict(width=1.5, color="#ffffff")),
        )
    )
    _apply_dark_layout(fig, title="Markowitz Efficient Frontier (SciPy SLSQP)", height=380)
    fig.update_xaxes(title_text="Annualized Volatility (%)")
    fig.update_yaxes(title_text="Historical Expected Return (%)")
    return fig


def plot_virtual_holdings(holdings: List[Dict[str, Any]], cash_balance: float) -> go.Figure:
    labels = ["Virtual Cash"] + [h["symbol"].replace(".NS", "") for h in holdings]
    values = [max(0.0, cash_balance)] + [max(0.0, h["market_value"]) for h in holdings]
    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hole=0.55,
                marker=dict(colors=["#64748b"] + PALETTE[: len(holdings)]),
                textinfo="label+percent",
            )
        ]
    )
    _apply_dark_layout(fig, title="Virtual Portfolio Capital Mix", height=330)
    return fig


def plot_dependency_network(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]]) -> go.Figure:
    if not nodes:
        return _apply_dark_layout(go.Figure(), title="Inter-Asset Dependency Network", height=440)

    G = nx.DiGraph()
    for n in nodes:
        G.add_node(n["id"], **n)
    for e in edges:
        G.add_edge(e["source"], e["target"], **e)

    pos = nx.circular_layout(G)
    fig = go.Figure()

    for e in edges:
        src, dst = e["source"], e["target"]
        if src not in pos or dst not in pos:
            continue
        x0, y0 = pos[src]
        x1, y1 = pos[dst]
        color = "rgba(56, 189, 248, 0.55)" if e.get("sign") == "positive" else "rgba(239, 68, 68, 0.6)"
        width = max(1.2, float(e.get("weight", 0.3)) * 5.0)
        fig.add_trace(
            go.Scatter(
                x=[x0, x1, None],
                y=[y0, y1, None],
                mode="lines",
                line=dict(width=width, color=color),
                hoverinfo="text",
                text=f"{src} → {dst} | w={e['weight']} | corr={e['correlation']:+.2f}",
                showlegend=False,
            )
        )

    node_x, node_y, node_text, node_sizes, node_colors = [], [], [], [], []
    for n in nodes:
        x, y = pos[n["id"]]
        node_x.append(x)
        node_y.append(y)
        cent = float(n.get("centrality", 0.2))
        node_sizes.append(22 + cent * 26)
        node_colors.append(float(n.get("volatility_pct", 20.0)))
        node_text.append(
            f"{n['label']} ({n['sector']})<br>Centrality: {cent:.2f}<br>Ann. Vol: {n['volatility_pct']}%"
        )

    fig.add_trace(
        go.Scatter(
            x=node_x,
            y=node_y,
            mode="markers+text",
            text=[n["label"] for n in nodes],
            textposition="middle center",
            textfont=dict(color="#f8fafc", size=10, family="Inter, sans-serif"),
            hovertext=node_text,
            hoverinfo="text",
            marker=dict(
                size=node_sizes,
                color=node_colors,
                colorscale="Blues",
                showscale=True,
                colorbar=dict(title="Vol %"),
                line=dict(width=2, color="#38bdf8"),
            ),
            showlegend=False,
        )
    )
    _apply_dark_layout(fig, title="Inter-Asset Dependency Graph (NetworkX)", height=460)
    fig.update_xaxes(showgrid=False, zeroline=False, showticklabels=False)
    fig.update_yaxes(showgrid=False, zeroline=False, showticklabels=False)
    return fig


def plot_shock_propagation(affected_assets: List[Dict[str, Any]]) -> go.Figure:
    if not affected_assets:
        return _apply_dark_layout(go.Figure(), title="Shock Propagation Impact", height=340)
    labels = [a["label"] for a in affected_assets]
    vals = [a["estimated_impact_pct"] for a in affected_assets]
    colors = [AMBER if a.get("is_source") else (RED if v < 0 else GREEN) for a, v in zip(affected_assets, vals)]

    fig = go.Figure(
        go.Bar(
            x=vals,
            y=labels,
            orientation="h",
            marker_color=colors,
            text=[f"{v:+.2f}%" for v in vals],
            textposition="outside",
        )
    )
    _apply_dark_layout(fig, title="Propagated Shock Impact by Asset (%)", height=380)
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(title_text="Estimated Return Impact (%)")
    return fig


def plot_stress_test(all_assets: List[Dict[str, Any]]) -> go.Figure:
    if not all_assets:
        return _apply_dark_layout(go.Figure(), title="Stress Test Asset Losses", height=340)
    sorted_a = sorted(all_assets, key=lambda x: x["loss_amount"])
    labels = [a["label"] for a in sorted_a]
    losses = [a["loss_amount"] for a in sorted_a]
    colors = [RED if v < 0 else GREEN for v in losses]

    fig = go.Figure(
        go.Bar(
            x=labels,
            y=losses,
            marker_color=colors,
            text=[f"₹{v:,.0f}" for v in losses],
            textposition="outside",
        )
    )
    _apply_dark_layout(fig, title="Estimated Scenario P&L Impact per Asset (₹)", height=370)
    fig.update_yaxes(title_text="Estimated P&L (₹)")
    return fig


def plot_recalibration_weights(weights: Dict[str, float]) -> go.Figure:
    if not weights:
        return _apply_dark_layout(go.Figure(), title="Calibrated Ensemble Weights", height=320)
    fig = go.Figure(
        data=[
            go.Pie(
                labels=list(weights.keys()),
                values=[round(v * 100.0, 2) for v in weights.values()],
                hole=0.55,
                marker=dict(colors=PALETTE[: len(weights)]),
                textinfo="label+percent",
            )
        ]
    )
    _apply_dark_layout(fig, title="Calibrated 4-Model Ensemble Weights", height=330)
    return fig


def plot_edge_reweighting(modifications: List[Dict[str, Any]]) -> go.Figure:
    if not modifications:
        return _apply_dark_layout(go.Figure(), title="Edge Weight Adjustments", height=350)
    top = modifications[:10]
    labels = [f"{m['source_label']}→{m['target_label']}" for m in top]
    prev_w = [m["previous_weight"] for m in top]
    new_w = [m["updated_weight"] for m in top]

    fig = go.Figure()
    fig.add_trace(go.Bar(name="Previous Weight", x=labels, y=prev_w, marker_color="#64748b"))
    fig.add_trace(go.Bar(name="Updated Weight", x=labels, y=new_w, marker_color=BLUE))
    fig.update_layout(barmode="group")
    _apply_dark_layout(fig, title="Top Error-Attributed Edge Weight Updates", height=370)
    fig.update_yaxes(title_text="Edge Weight", range=[0, 1.05])
    return fig


def plot_conformal_band(conformal: Dict[str, Any]) -> go.Figure:
    low = float(conformal["lower_loss_pct"])
    pt = float(conformal["point_loss_estimate_pct"])
    high = float(conformal["upper_loss_pct"])

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=[pt],
            y=[conformal["display_symbol"]],
            error_x=dict(
                type="data",
                symmetric=False,
                array=[high - pt],
                arrayminus=[pt - low],
                color=BLUE,
                thickness=4,
                width=12,
            ),
            mode="markers",
            marker=dict(size=14, color=AMBER),
            name=f"{conformal['coverage_level_pct']}% Conformal Band",
        )
    )
    fig.add_vline(x=0, line_dash="dash", line_color="#94a3b8")
    _apply_dark_layout(
        fig,
        title=f"Calibrated Conformal Shock Loss Band [{low:+.2f}%, {high:+.2f}%]",
        height=240,
    )
    fig.update_xaxes(title_text="Estimated 5-Day Shock Return Range (%)")
    return fig


def plot_behavioral_gauge(behavioral: Dict[str, Any]) -> go.Figure:
    stress = float(behavioral["simulated_stress_score"])
    thresh = float(behavioral["capitulation_threshold"])
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number+delta",
            value=stress,
            delta={"reference": thresh, "increasing": {"color": RED}, "decreasing": {"color": GREEN}},
            title={"text": f"Simulated Stress vs Threshold ({thresh:.0f})", "font": {"color": "#f8fafc", "size": 14}},
            gauge={
                "axis": {"range": [0, 100], "tickcolor": "#94a3b8"},
                "bar": {"color": RED if stress >= thresh else (AMBER if thresh - stress <= 12 else BLUE)},
                "bgcolor": "rgba(15,23,42,0.7)",
                "steps": [
                    {"range": [0, max(0, thresh - 15)], "color": "rgba(34, 197, 94, 0.16)"},
                    {"range": [max(0, thresh - 15), thresh], "color": "rgba(245, 158, 11, 0.20)"},
                    {"range": [thresh, 100], "color": "rgba(239, 68, 68, 0.25)"},
                ],
                "threshold": {"line": {"color": "#f8fafc", "width": 3}, "thickness": 0.8, "value": thresh},
            },
        )
    )
    _apply_dark_layout(fig, height=300)
    return fig


def plot_propagation_delay_ccf(estimate: Dict[str, Any]) -> go.Figure:
    profile = estimate.get("lag_profile", [])
    n_samples = max(int(estimate.get("historical_sample_count", 35)), 1)
    sig_bound = 1.96 / math.sqrt(n_samples)

    if not profile:
        return _apply_dark_layout(go.Figure(), title="Cross-Correlation Lag Profile", height=320)

    lags = [p["lag_days"] for p in profile]
    corrs = [p["correlation"] for p in profile]
    peak = estimate.get("peak_lag_days")
    colors = [AMBER if l == peak else (GREEN if abs(c) >= sig_bound else "#64748b") for l, c in zip(lags, corrs)]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=[f"Lag {l}d" for l in lags],
            y=corrs,
            marker_color=colors,
            text=[f"{c:+.2f}" for c in corrs],
            textposition="outside",
        )
    )
    fig.add_hline(y=sig_bound, line_dash="dash", line_color=BLUE, annotation_text=f"+95% Fisher ({sig_bound:.2f})")
    fig.add_hline(y=-sig_bound, line_dash="dash", line_color=BLUE, annotation_text=f"-95% Fisher (-{sig_bound:.2f})")
    _apply_dark_layout(
        fig,
        title=f"CCF Lag Profile: {estimate['source_symbol'].replace('.NS', '')} → {estimate['target_label']}",
        height=350,
    )
    fig.update_yaxes(title_text="Cross-Correlation", range=[-1.0, 1.0])
    return fig


def plot_arbitration_layers(layers: List[Dict[str, Any]], arbitrated_score: float) -> go.Figure:
    if not layers:
        return _apply_dark_layout(go.Figure(), title="5-Layer Graph Arbitration", height=340)
    names = [l["layer"] for l in layers]
    scores = [l["risk_score"] for l in layers]
    rels = [l["reliability"] for l in layers]
    colors = [RED if s >= 65 else (AMBER if s >= 35 else GREEN) for s in scores]

    fig = go.Figure(
        go.Bar(
            x=scores,
            y=names,
            orientation="h",
            marker_color=colors,
            text=[f"{s:.1f} (rel {r:.2f})" for s, r in zip(scores, rels)],
            textposition="outside",
        )
    )
    fig.add_vline(x=arbitrated_score, line_dash="dash", line_color=BLUE, annotation_text=f"Arbitrated {arbitrated_score:.1f}")
    _apply_dark_layout(fig, title="5-Layer Risk Signals & Reliability Weights", height=360)
    fig.update_xaxes(title_text="Risk Score (0–100)", range=[0, 115])
    fig.update_yaxes(autorange="reversed")
    return fig


def plot_action_ranking(rankings: List[Dict[str, Any]]) -> go.Figure:
    if not rankings:
        return _apply_dark_layout(go.Figure(), title="Action Ranking Simulation", height=350)
    names = [f"#{r['rank']} {r['action']}" for r in rankings]
    scores = [r["score"] for r in rankings]
    colors = [GREEN if r["rank"] == 1 else BLUE for r in rankings]

    fig = go.Figure(
        go.Bar(
            x=scores,
            y=names,
            orientation="h",
            marker_color=colors,
            text=[f"{s:.1f} | Risk {r['estimated_risk_pct']}%" for s, r in zip(scores, rankings)],
            textposition="outside",
        )
    )
    _apply_dark_layout(fig, title="Simulated Action Ranking (Utility Score with Friction)", height=360)
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(title_text="Utility Score", range=[0, max(scores + [60]) * 1.25])
    return fig
