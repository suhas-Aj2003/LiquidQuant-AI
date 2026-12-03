from __future__ import annotations

import streamlit as st

from app.services.governance_service import get_provenance_payload
from ui.runtime import db_session, safe_service_call
from ui.sidebar import render_top_status_bar
from ui.theme import render_badge, render_beginner_guide, render_kpi_card, render_page_header


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Data Provenance & Integrity Verification",
        "Tracks data origin, retrieval & processing timestamps, data/model/feature versions, SHA-256 payload checksums, and OHLCV anomaly flags.",
        feature_num=14,
        status_text="SHA-256 Provenance Ledger",
    )

    c1, c2, c3 = st.columns([1.2, 1.0, 0.8])
    with c1:
        entity_filter = st.selectbox(
            "Filter by Entity Type",
            options=["All", "market_ohlcv", "prediction", "technical_indicators"],
        )
    with c2:
        limit = st.slider("Records to Fetch", min_value=10, max_value=200, value=50, step=10)
    with c3:
        st.markdown("<br>", unsafe_allow_html=True)
        refresh = st.button("Refresh Provenance", type="primary", use_container_width=True)

    def _load():
        with db_session() as db:
            return get_provenance_payload(
                db,
                limit=int(limit),
                entity_type=None if entity_filter == "All" else entity_filter,
            )

    payload, err = safe_service_call(_load)
    if err:
        st.error(f"Could not fetch provenance records: {err}")
        return

    records = (payload or {}).get("records", [])
    verified_cnt = sum(1 for r in records if r["calculation_status"] == "verified")
    degraded_cnt = sum(1 for r in records if r["calculation_status"] != "verified")
    anomaly_cnt = sum(len(r.get("anomalies") or []) for r in records)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Records Loaded", str(len(records)))
    with k2:
        render_kpi_card("Verified Calculations", str(verified_cnt), tone="positive")
    with k3:
        render_kpi_card("Degraded / Flagged", str(degraded_cnt), tone="negative" if degraded_cnt > 0 else "neutral")
    with k4:
        render_kpi_card("Total Anomalies Logged", str(anomaly_cnt))

    st.markdown("")
    if not records:
        st.info("No provenance records stored yet. Run a market lookup, technical indicator analysis, or ML forecast.")
    else:
        st.dataframe(
            [
                {
                    "ID": r["id"],
                    "Entity Type": r["entity_type"],
                    "Ref": r["entity_ref"],
                    "Source": r["data_source"],
                    "Status": r["calculation_status"],
                    "Data Ver": r["data_version"],
                    "Model Ver": r["model_version"] or "—",
                    "Feature Ver": r["feature_version"],
                    "Retrieved": r["retrieval_timestamp"][:19],
                    "Integrity SHA-256": r["integrity_hash"],
                    "Anomalies": "; ".join(r["anomalies"]) if r["anomalies"] else "None",
                }
                for r in records
            ],
            use_container_width=True,
            hide_index=True,
        )

        with st.expander("Inspect Full SHA-256 Checksums & Anomaly Details"):
            for r in records[:15]:
                tone = "green" if r["calculation_status"] == "verified" else "amber"
                st.markdown(
                    f"{render_badge(r['calculation_status'].upper(), tone)} "
                    f"**#{r['id']} {r['entity_type']} • {r['entity_ref']}** — `{r['integrity_hash_full']}`",
                    unsafe_allow_html=True,
                )
                st.caption(f"Source: {r['data_source']} | Retrieved: {r['retrieval_timestamp']} | Anomalies: {r['anomalies'] or 'None'}")

    render_beginner_guide(
        what="Every market bar download, indicator snapshot, and ML forecast writes a SHA-256 fingerprint recording where the data came from, when it was fetched, and whether any cleaning anomalies occurred.",
        why="AI outputs are only as trustworthy as their underlying input data.",
        impact="Degraded or anomalous data is flagged explicitly and blocks unsafe recalibration (#16) or conformal gating (#18).",
        helps="Lets you verify data freshness and integrity instead of trusting a black box.",
        limits="Tracks system ingestion integrity; it does not audit upstream exchange corporate-action announcements.",
    )


if __name__ == "__main__":
    render()
