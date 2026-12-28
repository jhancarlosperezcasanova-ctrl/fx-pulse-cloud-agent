"""
Signal feed adapter connecting FX-Data-Analysis (combined_signals.json)
with fx-pulse-cloud-agent, including News Radar high-risk veto filtering.
"""

import json
import logging
import os
from typing import List, Optional
from urllib.request import urlopen

from src.risk_guard import OpportunitySignal

logger = logging.getLogger("FXSignalFeed")


def parse_combined_signals(
    payload: dict,
    min_news_score_6h: float = -5.0,
    default_spread_bps: float = 2.0,
) -> List[OpportunitySignal]:
    """
    Parses combined_signals.json from FX-Data-Analysis into OpportunitySignal objects.
    Filters out currencies flagged as HIGH RISK by News Radar (news_score_6h <= min_news_score_6h).
    """
    signals: List[OpportunitySignal] = []
    for item in payload.get("signals", []):
        news_6h = float(item.get("news_score_6h", 0.0))
        dest = str(item.get("destino", "")).upper()
        if news_6h <= min_news_score_6h:
            logger.warning(
                "Señal bloqueada por News Radar (%s): news_score_6h=%.2f <= %.2f (RIESGO ALTO)",
                dest,
                news_6h,
                min_news_score_6h,
            )
            continue

        signals.append(
            OpportunitySignal(
                origen=str(item.get("origen", "USD")),
                destino=dest,
                score_compuesto=float(item.get("score_compuesto", 0.0)),
                signal_emoji=str(item.get("signal_emoji", "🟡")),
                spread_bps=float(item.get("spread_bps", default_spread_bps)),
                entry_price=float(item.get("entry_price", 1.0)),
                volatility_annual_pct=float(item.get("volatility_annual_pct", 10.0)),
            )
        )
    return signals


def load_signals_from_feed(
    feed_path: Optional[str] = None,
    feed_url: Optional[str] = None,
    min_news_score_6h: float = -5.0,
) -> Optional[List[OpportunitySignal]]:
    """Loads combined signals from local JSON path or HTTP URL."""
    if feed_path and os.path.exists(feed_path):
        with open(feed_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        return parse_combined_signals(payload, min_news_score_6h=min_news_score_6h)

    if feed_url:
        with urlopen(feed_url, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        return parse_combined_signals(payload, min_news_score_6h=min_news_score_6h)

    return None
