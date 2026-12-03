from __future__ import annotations

import platform
import sys

import streamlit as st

from app.core.config import get_settings
from app.core.security import verify_admin_secret
from app.db.session import get_db_diagnostics, reinitialize_database_engine
from app.services.auth_service import (
    authenticate_user_account,
    register_user_account,
    update_user_preferences_service,
)
from app.services.forecasting import ARTIFACTS_DIR
from ui.runtime import (
    clear_authenticated_session,
    db_session,
    get_active_user,
    get_cached_ml_bundle,
    initialize_application_once,
    run_db_schema_upgrade_once,
    safe_service_call,
    set_authenticated_session,
)
from ui.sidebar import render_top_status_bar
from ui.theme import render_badge, render_kpi_card, render_page_header


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Settings, Account Authentication & System Diagnostics",
        "Manage investor registration/login (bcrypt + JWT), saved preferences, Admin authorization, PostgreSQL diagnostics, and ML artifact health.",
        status_text="Auth, Secrets & Diagnostics",
    )

    user = get_active_user()
    settings = get_settings()

    tab_auth, tab_prefs, tab_admin, tab_diag = st.tabs(
        ["Account (Login / Register)", "Investor Preferences", "Admin Oversight & DB Setup", "System & Cloud Readiness"]
    )

    # 1. Authentication Tab
    with tab_auth:
        if user:
            st.success(f"Authenticated as **{user['full_name']}** (`{user['email']}`) | Role: **{user['role']}**")
            st.json(
                {
                    "id": user["id"],
                    "email": user["email"],
                    "full_name": user["full_name"],
                    "role": user["role"],
                    "beginner_mode": user.get("beginner_mode", True),
                    "preferred_exchange": user.get("preferred_exchange", "NSE"),
                }
            )
            if st.button("Sign Out of Current Session", type="secondary"):
                clear_authenticated_session()
                st.success("Signed out cleanly.")
                st.rerun()
        else:
            c_login, c_reg = st.columns(2)
            with c_login:
                st.subheader("Sign In")
                with st.form("login_form"):
                    login_email = st.text_input("Email Address", key="login_email")
                    login_pw = st.text_input("Password", type="password", key="login_pw")
                    login_btn = st.form_submit_button("Sign In", type="primary", use_container_width=True)

                if login_btn:
                    def _do_login():
                        with db_session() as db:
                            return authenticate_user_account(db, email=login_email, password=login_pw)

                    auth_res, err = safe_service_call(_do_login)
                    if err:
                        st.error(f"Sign in failed: {err}")
                    elif auth_res:
                        set_authenticated_session(auth_res)
                        st.success(f"Welcome back, {auth_res['user']['full_name']}!")
                        st.rerun()

            with c_reg:
                st.subheader("Create Investor Account")
                with st.form("register_form"):
                    reg_name = st.text_input("Full Name", key="reg_name")
                    reg_email = st.text_input("Email Address", key="reg_email")
                    reg_pw = st.text_input("Password (minimum 8 characters)", type="password", key="reg_pw")
                    reg_btn = st.form_submit_button("Register Account", type="primary", use_container_width=True)

                if reg_btn:
                    def _do_register():
                        with db_session() as db:
                            return register_user_account(db, email=reg_email, full_name=reg_name, password=reg_pw)

                    auth_res, err = safe_service_call(_do_register)
                    if err:
                        st.error(f"Registration failed: {err}")
                    elif auth_res:
                        set_authenticated_session(auth_res)
                        st.success(f"Account created for {auth_res['user']['full_name']}!")
                        st.rerun()

    # 2. Protected User Preferences Tab
    with tab_prefs:
        if not user:
            st.warning("Sign in on the **Account** tab to persist preferences (`beginner_mode`, `preferred_exchange`) to the database.")
        else:
            with st.form("prefs_form"):
                bm = st.toggle("Enable Beginner Guide Explanations", value=bool(st.session_state.get("beginner_mode", True)))
                curr_ex = st.session_state.get("preferred_exchange", "NSE")
                ex_idx = 1 if curr_ex == "BSE" else 0
                exch = st.selectbox("Preferred Default Exchange", options=["NSE", "BSE"], index=ex_idx)
                save_prefs = st.form_submit_button("Save Preferences to Database", type="primary")

            if save_prefs:
                def _save_p():
                    with db_session() as db:
                        return update_user_preferences_service(
                            db,
                            user_id=int(user["id"]),
                            beginner_mode=bm,
                            preferred_exchange=exch,
                        )

                p_res, p_err = safe_service_call(_save_p)
                if p_err:
                    st.error(p_err)
                elif p_res:
                    st.session_state["beginner_mode"] = p_res["beginner_mode"]
                    st.session_state["preferred_exchange"] = p_res["preferred_exchange"]
                    user["beginner_mode"] = p_res["beginner_mode"]
                    user["preferred_exchange"] = p_res["preferred_exchange"]
                    st.success("Preferences updated in database.")

    # 3. Admin Oversight & Controlled DB Migration Tab
    with tab_admin:
        st.subheader("Administrative Authorization (`API_ADMIN_KEY`)")
        if st.session_state.get("admin_verified"):
            st.success("Admin oversight session is verified.")
            if st.button("Lock Admin Session"):
                st.session_state["admin_verified"] = False
                st.rerun()
        else:
            with st.form("admin_auth_form"):
                ak = st.text_input("Enter API Admin Key", type="password")
                verify_btn = st.form_submit_button("Authorize Admin Actions")
            if verify_btn:
                if verify_admin_secret(ak):
                    st.session_state["admin_verified"] = True
                    st.success("Admin authorization granted for this session.")
                    st.rerun()
                else:
                    st.error("Invalid Admin Key.")

        st.markdown("---")
        st.subheader("Controlled Database Schema Migration (Alembic)")
        st.caption(
            "Alembic migrations never run automatically on every Streamlit rerun. "
            "Run `python scripts/init_db.py` (or `cd backend && alembic upgrade head`) during deployment, or trigger once here with Admin authorization."
        )
        upgrade_notice = st.session_state.pop("db_upgrade_notice", None)
        if upgrade_notice:
            st.success(upgrade_notice)
        if st.button(
            "Run Controlled Alembic Upgrade (`alembic upgrade head`)",
            disabled=not st.session_state.get("admin_verified", False),
        ):
            ok, msg = run_db_schema_upgrade_once()
            if ok:
                st.session_state["db_upgrade_notice"] = msg
                st.rerun()
            else:
                st.error(msg)

    # 4. System Diagnostics & Cloud Readiness
    with tab_diag:
        diag = get_db_diagnostics()
        py_ver = platform.python_version()
        py_ok = (3, 10) <= sys.version_info[:2] <= (3, 13)
        if not py_ok:
            st.error(
                f"Incompatible Python Runtime detected (`{py_ver}`). `tensorflow-cpu==2.21.0`, `numpy==2.2.5`, and `pandas==2.2.3` require Python `3.12` (recommended) or `3.13`. "
                "On Streamlit Community Cloud, delete and redeploy the app while selecting Python `3.12` under Advanced settings."
            )

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Database Backend", diag["backend"].upper(), tone="positive" if diag["connected"] else "negative")
        with k2:
            render_kpi_card("Strict Postgres Mode", "ENABLED" if diag["strict_postgres_mode"] else "DEV FALLBACK", tone="positive" if diag["strict_postgres_mode"] else "neutral")
        with k3:
            render_kpi_card("Tables Detected", str(diag["tables_count"]))
        with k4:
            render_kpi_card("Alembic Revision", str(diag["alembic_revision"] or "None"))

        if diag.get("error"):
            st.error(f"Database status notice: {diag['error']}")

        if st.button("Re-test Database Connection"):
            reinitialize_database_engine()
            initialize_application_once.clear()
            st.rerun()

        st.subheader("ML Model Artifacts Status")
        expected = [
            "scaler.joblib",
            "linear_regression.joblib",
            "random_forest.joblib",
            "xgboost.joblib",
            "lstm_model.keras",
            "metadata.json",
        ]
        st.dataframe(
            [
                {
                    "Artifact": fname,
                    "Exists": (ARTIFACTS_DIR / fname).exists(),
                    "Size (KB)": round((ARTIFACTS_DIR / fname).stat().st_size / 1024.0, 2)
                    if (ARTIFACTS_DIR / fname).exists()
                    else 0.0,
                }
                for fname in expected
            ],
            use_container_width=True,
            hide_index=True,
        )
        bundle, ml_err = safe_service_call(get_cached_ml_bundle)
        if ml_err:
            st.error(f"ML Bundle Error: {ml_err}")
        else:
            st.success(f"All 4 ML models & scaler loaded via `@st.cache_resource` (Version {bundle['metadata']['model_version']}).")

        st.subheader("Streamlit Cloud Real-Time & Scheduler Adaptation")
        st.info(
            "Streamlit Community Cloud runs single-process Python scripts rather than a separate FastAPI WebSocket daemon or APScheduler thread. "
            "Market updates are served via validated `@st.cache_data(ttl=60)` + optional 60s Streamlit `@st.fragment` polling and DB freshness caching (`market_data.py`). "
            "The original FastAPI REST & WebSocket server remains preserved under `backend/app/` for optional standalone hosting."
        )
        st.caption(
            f"Python Runtime: `{py_ver}` ({'Supported: 3.10–3.13' if py_ok else 'Unsupported >=3.14'}) | "
            f"Runtime Environment: `{settings.ENVIRONMENT}` | Cache TTL: `{settings.MARKET_DATA_CACHE_SECONDS}s`"
        )


if __name__ == "__main__":
    render()
