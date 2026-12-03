from __future__ import annotations

import streamlit as st

from app.services.governance_service import (
    add_admin_oversight_note_service,
    get_audit_logs_payload,
    get_feature_status_matrix,
)
from ui.runtime import db_session, get_active_user, safe_service_call
from ui.sidebar import render_top_status_bar
from ui.theme import render_badge, render_beginner_guide, render_kpi_card, render_page_header


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Tamper-Evident Audit & Human Oversight",
        "Append-only SHA-256 database hash chain verifying every forecast, trade simulation, gate decision, recalibration, and admin oversight action.",
        feature_num=15,
        status_text="SHA-256 Hash Chain",
    )

    c1, c2 = st.columns([2, 1])
    with c1:
        limit = st.slider("Audit Log Entries to Inspect", min_value=10, max_value=200, value=50, step=10)
    with c2:
        st.markdown("<br>", unsafe_allow_html=True)
        st.button("Verify & Refresh Hash Chain", type="primary", use_container_width=True)

    def _load():
        with db_session() as db:
            return get_audit_logs_payload(db, limit=int(limit))

    audit, err = safe_service_call(_load)
    if err:
        st.error(f"Could not verify audit chain: {err}")
        return

    if audit:
        ver = audit["verification"]
        valid = bool(ver["chain_valid"])
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Chain Integrity", "CHAIN VALID" if valid else "BROKEN", tone="positive" if valid else "negative")
        with k2:
            render_kpi_card("Total Chained Records", str(ver["total_records"]))
        with k3:
            render_kpi_card("Latest Sequence #", str(ver.get("latest_seq", "—")))
        with k4:
            render_kpi_card("Broken At Seq", str(ver.get("broken_at_seq") or "None"))

        st.info(f"**Verification Mechanism:** {ver['mechanism']}")
        if ver.get("latest_hash"):
            st.caption(f"Latest Chain Head SHA-256: `{ver['latest_hash']}`")

        st.subheader("Append-Only Audit Trail")
        logs = audit.get("logs", [])
        if logs:
            event_types = ["All"] + sorted({l["event_type"] for l in logs})
            ev_filter = st.selectbox("Filter by Event Type", options=event_types)
            filtered = logs if ev_filter == "All" else [l for l in logs if l["event_type"] == ev_filter]
            st.dataframe(
                [
                    {
                        "Seq #": l["seq_num"],
                        "Event Type": l["event_type"],
                        "Actor": l["actor"],
                        "Summary": l["summary"],
                        "Prev Hash": l["prev_hash"],
                        "Record Hash": l["record_hash"],
                        "Timestamp": l["created_at"][:19],
                    }
                    for l in filtered
                ],
                use_container_width=True,
                hide_index=True,
            )

    st.markdown("---")

    # Human / Admin Oversight Note (Protected by Admin Role or API_ADMIN_KEY)
    st.subheader("Human & Admin Oversight Note (Protected Action)")
    active_user = get_active_user()
    is_admin_user = bool(active_user and str(active_user.get("role", "")).lower() == "admin")

    with st.form("admin_oversight_form"):
        note_text = st.text_area("Oversight Note (minimum 3 characters)", placeholder="e.g., Reviewed model drift after RBI policy announcement; keeping cautious limits active.")
        admin_key_input = ""
        if not is_admin_user:
            admin_key_input = st.text_input("Admin Oversight Key (`API_ADMIN_KEY`)", type="password", help="Required unless signed in with an Admin account.")
        else:
            st.success(f"Authorized via Admin session ({active_user['email']}).")
        submit_note = st.form_submit_button("Append Signed Oversight Note to Hash Chain", type="primary")

    if submit_note:
        def _add_note():
            with db_session() as db:
                # Re-load user ORM if signed in
                u_obj = None
                if active_user:
                    from app.db.models import User
                    u_obj = db.query(User).filter(User.id == int(active_user["id"])).first()
                return add_admin_oversight_note_service(
                    db,
                    note=note_text,
                    admin_key=admin_key_input,
                    user=u_obj,
                )

        res, note_err = safe_service_call(_add_note)
        if note_err:
            st.error(f"Oversight note rejected: {note_err}")
        elif res:
            st.success(f"Appended oversight note at Sequence **#{res['seq_num']}** (Hash `{res['record_hash'][:16]}...`).")
            st.rerun()

    st.markdown("---")
    st.subheader("22-Feature Operational Matrix")
    matrix = get_feature_status_matrix()
    st.dataframe(matrix["features"], use_container_width=True, hide_index=True)

    render_beginner_guide(
        what="Every critical system action is hashed with the previous record's SHA-256 digest, forming a tamper-evident database log.",
        why="If any historical audit record is altered or deleted out-of-band, the hash chain breaks immediately upon verification.",
        impact="Supports authorized human/admin oversight notes so decisions remain accountable.",
        helps="Proves that AI recommendations, risk checks, and paper trades are transparently logged.",
        limits="This is an append-only SHA-256 database hash chain (not a public distributed blockchain).",
    )


if __name__ == "__main__":
    render()
