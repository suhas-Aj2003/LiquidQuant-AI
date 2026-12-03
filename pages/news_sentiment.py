from __future__ import annotations

import streamlit as st

from app.services.news_sentiment import analyze_stock_news
from ui.charts import plot_news_sentiment
from ui.runtime import db_session, memoized_compute
from ui.sidebar import render_top_status_bar
from ui.theme import render_badge, render_beginner_guide, render_kpi_card, render_page_header


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "News Sentiment in Stock Analysis",
        "Collects Yahoo Finance & Google News RSS headlines, removes duplicate stories via SHA-256 hashing, and scores financial sentiment weighted by recency & relevance.",
        feature_num=3,
        status_text="Live Feed + Lexicon Scorer",
    )

    sym = st.session_state.get("selected_symbol", "RELIANCE.NS")
    nonce = int(st.session_state.get("market_refresh_nonce", 0))

    c1, c2 = st.columns([2, 1])
    with c1:
        limit = st.slider("Maximum Recent Articles to Display", min_value=5, max_value=30, value=12, step=1)
    with c2:
        run_btn = st.button("Collect & Analyze News", type="primary", use_container_width=True)

    def _compute():
        with db_session() as db:
            return analyze_stock_news(db, sym, limit=limit, force_refresh=run_btn)

    news, err = memoized_compute("page_news", (sym, limit, nonce), _compute, force=run_btn)
    if err:
        st.error(f"News analysis failed: {err}")
        return

    if news:
        score = news["weighted_score"]
        overall = news["overall_sentiment"]
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card(
                "Overall Sentiment",
                overall.upper(),
                tone="positive" if overall == "positive" else ("negative" if overall == "negative" else "neutral"),
            )
        with k2:
            render_kpi_card(
                "Weighted Score (-1 to +1)",
                f"{score:+.3f}",
                tone="positive" if score >= 0.12 else ("negative" if score <= -0.12 else "neutral"),
            )
        with k3:
            render_kpi_card("Articles Analyzed", str(news["article_count"]))
        with k4:
            render_kpi_card("Duplicates Filtered", str(news["duplicates_filtered"]))

        st.markdown("")
        st.info(news["explanation"])

        articles = news.get("articles", [])
        if not articles:
            st.warning(f"No permitted news articles were retrieved for `{sym}` right now (RSS/feed may be empty or offline).")
        else:
            col_chart, col_list = st.columns([0.9, 1.4])
            with col_chart:
                st.plotly_chart(plot_news_sentiment(articles), use_container_width=True)
            with col_list:
                st.subheader(f"Scored Headlines ({len(articles)})")
                for a in articles:
                    lbl = a["sentiment_label"]
                    tone = "green" if lbl == "positive" else ("red" if lbl == "negative" else "slate")
                    score_txt = f"Score {a['sentiment_score']:+.2f}"
                    rel_txt = f"Rel {a['relevance_score']*100:.0f}%"
                    st.markdown(
                        f"{render_badge(lbl.upper(), tone)} "
                        f"{render_badge(score_txt, 'blue')} "
                        f"{render_badge(rel_txt, 'slate')}",
                        unsafe_allow_html=True,
                    )
                    if a.get("url"):
                        st.markdown(f"**[{a['title']}]({a['url']})**")
                    else:
                        st.markdown(f"**{a['title']}**")
                    st.caption(f"{a['source']} • {a['published_at'][:16]} — {a['explanation']}")
                    st.markdown("---")

    render_beginner_guide(
        what="Scores recent news headlines using a domain financial lexicon, filters duplicate articles, and weights fresher, company-specific headlines higher.",
        why="Sudden positive or negative headlines often drive short-term price swings before fundamentals change.",
        impact="Deduplication ensures a single syndicated story isn't counted multiple times.",
        helps="Gives fast context behind unusual price moves without scanning dozens of sites.",
        limits="Headline sentiment reflects media tone, not intrinsic valuation or guaranteed future returns.",
    )


if __name__ == "__main__":
    render()
