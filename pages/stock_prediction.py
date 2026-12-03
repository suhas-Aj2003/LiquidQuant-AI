from __future__ import annotations

import pandas as pd
import streamlit as st

from app.db.models import Prediction
from app.services.forecasting import generate_forecast, sync_model_performance_to_db
from ui.charts import plot_forecast_models
from ui.runtime import (
    db_session,
    get_cached_ml_bundle,
    memoized_compute,
    safe_service_call,
)
from ui.sidebar import render_top_status_bar
from ui.theme import (
    format_inr,
    render_badge,
    render_beginner_guide,
    render_disclaimer_banner,
    render_kpi_card,
    render_page_header,
)


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Market & Asset Forecasting (4-Model ML Ensemble)",
        "Generates probabilistic price direction and return forecasts using trained Random Forest, XGBoost, Keras LSTM, and Linear Regression (Ridge) models.",
        feature_num=2,
        status_text="4 Trained ML Models Loaded",
    )

    sym = st.session_state.get("selected_symbol", "RELIANCE.NS")
    nonce = int(st.session_state.get("market_refresh_nonce", 0))

    # Warm / verify cached ML bundle
    bundle, ml_err = safe_service_call(get_cached_ml_bundle)
    if ml_err:
        st.error(f"ML model artifacts could not be loaded: {ml_err}")
        return

    c1, c2 = st.columns([2, 1])
    with c1:
        horizon_days = st.radio(
            "Prediction Horizon (Trading Days)",
            options=[1, 5, 10, 20],
            index=1,
            horizontal=True,
        )
    with c2:
        run_btn = st.button("Run / Refresh ML Forecast", type="primary", use_container_width=True)

    def _compute():
        with db_session() as db:
            return generate_forecast(db, sym, horizon_days=int(horizon_days))

    forecast, fc_err = memoized_compute(
        "page_forecast",
        (sym, int(horizon_days), nonce),
        _compute,
        force=run_btn,
    )

    if fc_err:
        st.error(f"Forecast generation failed for `{sym}`: {fc_err}")
        return

    if forecast:
        band = forecast["prediction_band"]
        ret_pct = forecast["ensemble_return_pct"]
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Current Price", format_inr(forecast["current_price"]), subtext=f"Data Mode: {forecast['data_mode']}")
        with k2:
            render_kpi_card(
                f"Ensemble Target ({forecast['horizon_days']}D)",
                format_inr(forecast["ensemble_predicted_price"]),
                delta=f"{ret_pct:+.2f}%",
                tone="positive" if ret_pct >= 0 else "negative",
            )
        with k3:
            render_kpi_card("Confidence Score", f"{forecast['confidence_score']}%", delta=f"Model {forecast['model_version']}", tone="neutral")
        with k4:
            render_kpi_card(
                "90% Prediction Range",
                f"{format_inr(band['lower_bound'])} – {format_inr(band['upper_bound'])}",
                subtext=band["level"],
            )

        st.markdown("")
        st.success(forecast["explanation"])
        st.plotly_chart(plot_forecast_models(forecast), use_container_width=True)

        st.subheader("Individual Model Forecasts & Out-of-Sample Metrics")
        st.dataframe(
            [
                {
                    "Model": m["model_name"],
                    "Predicted Price (₹)": m["predicted_price"],
                    "Predicted Return (%)": m["predicted_return_pct"],
                    "OOS Directional Accuracy (%)": m["directional_accuracy_pct"],
                    "OOS RMSE": m["rmse"],
                    "OOS MAE": m["mae"],
                }
                for m in forecast["models"]
            ],
            use_container_width=True,
            hide_index=True,
        )

        # Persisted ModelPerformance & Metadata
        meta = bundle["metadata"]
        with st.expander("Trained Model Bundle Metadata & Persisted Performance Ledger"):
            st.markdown(
                f"{render_badge('Version: ' + meta['model_version'], 'blue')}"
                f"{render_badge('Train Samples: ' + str(meta['train_samples']), 'slate')}"
                f"{render_badge('Test Samples: ' + str(meta['test_samples']), 'slate')}"
                f"{render_badge('LSTM Sequence: ' + str(meta['sequence_length']) + 'd', 'indigo')}",
                unsafe_allow_html=True,
            )
            st.caption(f"Trained at: {meta['trained_at']} | Features: {', '.join(meta['feature_columns'])}")

            def _load_perf():
                with db_session() as db:
                    rows = sync_model_performance_to_db(db)
                    recent_preds = (
                        db.query(Prediction).order_by(Prediction.id.desc()).limit(10).all()
                    )
                    return rows, recent_preds

            perf_res, _ = safe_service_call(_load_perf)
            if perf_res:
                rows, recent_preds = perf_res
                st.dataframe(
                    [
                        {
                            "Model": r.model_name,
                            "Version": r.model_version,
                            "MAE": r.mae,
                            "RMSE": r.rmse,
                            "MAPE (%)": r.mape,
                            "Directional Acc (%)": r.directional_accuracy,
                            "Samples": r.sample_count,
                        }
                        for r in rows
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
                if recent_preds:
                    st.markdown("**Recent Persisted Forecasts (Database History)**")
                    st.dataframe(
                        [
                            {
                                "ID": p.id,
                                "Horizon (D)": p.horizon_days,
                                "Current (₹)": p.current_price,
                                "Predicted (₹)": p.ensemble_predicted_price,
                                "Return %": p.ensemble_return_pct,
                                "Confidence %": p.confidence_score,
                                "Timestamp": p.created_at.isoformat()[:19],
                            }
                            for p in recent_preds
                        ],
                        use_container_width=True,
                        hide_index=True,
                    )

        render_disclaimer_banner(forecast["disclaimer"], tone="warning")

    render_beginner_guide(
        what="Runs four separate ML models (Random Forest, XGBoost, LSTM neural network, and Ridge Linear Regression) on 12 technical/statistical features and combines them weighted by historical accuracy.",
        why="No single algorithm works in every market condition; combining tree models, linear regression, and sequential LSTM captures different patterns.",
        impact="Displays a statistical 90% prediction band alongside the point forecast so uncertainty is never hidden.",
        helps="Check whether all 4 models agree or disagree before making any position decision.",
        limits="Historical patterns cannot predict sudden earnings surprises, policy shocks, or macro black-swan events.",
    )


if __name__ == "__main__":
    render()
