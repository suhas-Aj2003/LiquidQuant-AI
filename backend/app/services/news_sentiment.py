from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List

import feedparser
import httpx
import yfinance as yf
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import NewsSentiment, StockInstrument
from app.services.market_data import get_or_create_instrument

settings = get_settings()

POSITIVE_LEXICON = {
    "surge": 0.7, "soar": 0.8, "rally": 0.7, "profit": 0.6, "beat": 0.7, "growth": 0.6,
    "strong": 0.5, "record": 0.6, "upgrade": 0.8, "buy": 0.5, "bullish": 0.8, "expansion": 0.6,
    "dividend": 0.5, "outperform": 0.7, "gain": 0.5, "partnership": 0.5, "contract": 0.5,
    "approval": 0.6, "recovery": 0.5, "robust": 0.6, "upside": 0.6, "win": 0.6,
}

NEGATIVE_LEXICON = {
    "drop": -0.6, "fall": -0.5, "plunge": -0.8, "loss": -0.7, "miss": -0.7, "decline": -0.6,
    "weak": -0.5, "downgrade": -0.8, "sell": -0.5, "bearish": -0.8, "probe": -0.7, "penalty": -0.7,
    "fraud": -0.9, "lawsuit": -0.7, "cut": -0.5, "risk": -0.4, "slowdown": -0.6, "slump": -0.7,
    "debt": -0.4, "crash": -0.9, "warning": -0.6, "deficit": -0.5, "volatile": -0.4,
}


def score_financial_text(text: str) -> tuple[str, float]:
    tokens = re.findall(r"[a-zA-Z]+", text.lower())
    if not tokens:
        return "neutral", 0.0
    score = 0.0
    hits = 0
    for tok in tokens:
        if tok in POSITIVE_LEXICON:
            score += POSITIVE_LEXICON[tok]
            hits += 1
        elif tok in NEGATIVE_LEXICON:
            score += NEGATIVE_LEXICON[tok]
            hits += 1
    if hits == 0:
        return "neutral", 0.0
    normalized = max(-1.0, min(1.0, score / max(hits ** 0.6, 1.0)))
    if normalized >= 0.15:
        return "positive", round(normalized, 3)
    if normalized <= -0.15:
        return "negative", round(normalized, 3)
    return "neutral", round(normalized, 3)


def _make_hash(title: str, source: str) -> str:
    clean = re.sub(r"\W+", " ", title.lower()).strip()
    return hashlib.sha256(f"{clean}|{source.lower().strip()}".encode("utf-8")).hexdigest()


def analyze_stock_news(db: Session, symbol: str, limit: int = 12, force_refresh: bool = False) -> Dict[str, Any]:
    inst: StockInstrument = get_or_create_instrument(db, symbol)
    now = datetime.now(timezone.utc)
    duplicates_filtered = 0

    existing_recent = (
        db.query(NewsSentiment)
        .filter(NewsSentiment.instrument_id == inst.id)
        .order_by(NewsSentiment.retrieved_at.desc())
        .first()
    )
    skip_fetch = False
    if existing_recent and not force_refresh:
        ret_at = existing_recent.retrieved_at
        if ret_at.tzinfo is None:
            ret_at = ret_at.replace(tzinfo=timezone.utc)
        if (now - ret_at).total_seconds() < max(settings.MARKET_DATA_CACHE_SECONDS * 15, 900):
            skip_fetch = True

    raw_items: List[Dict[str, Any]] = []

    if not skip_fetch:
        # 1. Permitted Yahoo Finance ticker news feed
        try:
            tk = yf.Ticker(inst.symbol)
            news_list = tk.news or []
            for item in news_list:
                content = item.get("content") if isinstance(item.get("content"), dict) else item
                title = content.get("title") or item.get("title") or ""
                if not title:
                    continue
                provider = (
                    (content.get("provider") or {}).get("displayName")
                    if isinstance(content.get("provider"), dict)
                    else item.get("publisher")
                ) or "Yahoo Finance"
                pub_raw = content.get("pubDate") or item.get("providerPublishTime")
                if isinstance(pub_raw, (int, float)):
                    pub_dt = datetime.fromtimestamp(pub_raw, tz=timezone.utc)
                elif isinstance(pub_raw, str):
                    try:
                        pub_dt = datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
                        if pub_dt.tzinfo is None:
                            pub_dt = pub_dt.replace(tzinfo=timezone.utc)
                        else:
                            pub_dt = pub_dt.astimezone(timezone.utc)
                    except Exception:
                        pub_dt = now
                else:
                    pub_dt = now
                url = (
                    (content.get("canonicalUrl") or {}).get("url")
                    if isinstance(content.get("canonicalUrl"), dict)
                    else item.get("link")
                ) or ""
                raw_items.append({"title": title, "source": provider, "published_at": pub_dt, "url": url})
        except Exception:
            pass

        # 2. Permitted Google News RSS search for Indian stock context (bounded timeout)
        if settings.NEWS_RSS_ENABLED:
            try:
                query = f"{inst.display_symbol} {inst.exchange} stock".replace(" ", "+")
                rss_url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
                resp = httpx.get(rss_url, timeout=5.0, follow_redirects=True)
                if resp.status_code == 200 and resp.text:
                    feed = feedparser.parse(resp.text)
                    for entry in feed.entries[:10]:
                        title = getattr(entry, "title", "")
                        if not title:
                            continue
                        src_obj = getattr(entry, "source", None)
                        src = getattr(src_obj, "title", "Google News RSS") if src_obj else "Google News RSS"
                        pub_str = getattr(entry, "published", "")
                        try:
                            pub_dt = parsedate_to_datetime(pub_str)
                            if pub_dt.tzinfo is None:
                                pub_dt = pub_dt.replace(tzinfo=timezone.utc)
                            else:
                                pub_dt = pub_dt.astimezone(timezone.utc)
                        except Exception:
                            pub_dt = now
                        raw_items.append({
                            "title": title,
                            "source": src,
                            "published_at": pub_dt,
                            "url": getattr(entry, "link", ""),
                        })
            except Exception:
                pass

        # Deduplicate globally against uq_news_content_hash and persist
        candidate_hashes = {_make_hash(item["title"], item["source"]) for item in raw_items}
        seen_hashes = (
            {
                r[0]
                for r in db.query(NewsSentiment.content_hash)
                .filter(NewsSentiment.content_hash.in_(candidate_hashes))
                .all()
            }
            if candidate_hashes
            else set()
        )
        session_hashes = set()

        for item in raw_items:
            c_hash = _make_hash(item["title"], item["source"])
            if c_hash in session_hashes:
                duplicates_filtered += 1
                continue
            session_hashes.add(c_hash)
            if c_hash in seen_hashes:
                continue

            label, score = score_financial_text(item["title"])
            age_hours = max(0.0, (now - item["published_at"]).total_seconds() / 3600.0)
            recency_weight = round(float(max(0.2, min(1.0, 1.0 / (1.0 + age_hours / 48.0)))), 3)
            name_hit = 1.0 if (inst.display_symbol.lower() in item["title"].lower() or inst.company_name.split()[0].lower() in item["title"].lower()) else 0.7
            relevance = round(min(1.0, 0.5 * recency_weight + 0.5 * name_hit), 3)

            if label == "positive":
                expl = f"Positive tone detected in headline; may support short-term investor optimism around {inst.display_symbol}."
            elif label == "negative":
                expl = f"Cautious or negative wording detected; could trigger short-term selling pressure or higher caution for {inst.display_symbol}."
            else:
                expl = f"Neutral informational coverage for {inst.display_symbol}; limited immediate directional sentiment bias."

            rec = NewsSentiment(
                instrument_id=inst.id,
                title=item["title"][:400],
                source=item["source"][:120],
                url=(item["url"] or "")[:600],
                published_at=item["published_at"],
                sentiment_label=label,
                sentiment_score=score,
                relevance_score=relevance,
                explanation=expl,
                content_hash=c_hash,
            )
            db.add(rec)
            seen_hashes.add(c_hash)

        db.commit()

    articles = (
        db.query(NewsSentiment)
        .filter(NewsSentiment.instrument_id == inst.id)
        .order_by(NewsSentiment.published_at.desc())
        .limit(limit)
        .all()
    )

    if not articles:
        return {
            "symbol": inst.symbol,
            "display_symbol": inst.display_symbol,
            "overall_sentiment": "neutral",
            "weighted_score": 0.0,
            "duplicates_filtered": duplicates_filtered,
            "article_count": 0,
            "articles": [],
            "explanation": f"No recent permitted news articles were retrieved for {inst.display_symbol} right now.",
        }

    total_w = sum(a.relevance_score for a in articles) or 1.0
    weighted_score = round(sum(a.sentiment_score * a.relevance_score for a in articles) / total_w, 3)
    overall = "positive" if weighted_score >= 0.12 else ("negative" if weighted_score <= -0.12 else "neutral")

    return {
        "symbol": inst.symbol,
        "display_symbol": inst.display_symbol,
        "overall_sentiment": overall,
        "weighted_score": weighted_score,
        "duplicates_filtered": duplicates_filtered,
        "article_count": len(articles),
        "articles": [
            {
                "id": a.id,
                "title": a.title,
                "source": a.source,
                "url": a.url,
                "published_at": a.published_at.isoformat(),
                "sentiment_label": a.sentiment_label,
                "sentiment_score": a.sentiment_score,
                "relevance_score": a.relevance_score,
                "explanation": a.explanation,
            }
            for a in articles
        ],
        "explanation": (
            f"Overall news mood for {inst.display_symbol} is {overall.upper()} (score {weighted_score:+.2f} across {len(articles)} recent articles). "
            "News sentiment reflects media tone, not guaranteed price direction."
        ),
    }
