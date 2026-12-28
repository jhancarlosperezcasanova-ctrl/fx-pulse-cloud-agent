"""
Trade journal and online policy learner for fx-pulse-cloud-agent.
Allows the agent to simulate trades without investing real capital (DRY_RUN),
evaluate outcomes against subsequent market prices, and adapt its conviction threshold.
"""

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List

logger = logging.getLogger("FXTradeLearner")


class TradeLearner:
    """Records simulated/demo trades, evaluates PnL, and adapts min_conviction_score."""

    def __init__(
        self,
        journal_path: str = "data/trade_journal.json",
        policy_path: str = "data/agent_policy.json",
        base_min_conviction: float = 0.75,
    ):
        self.journal_path = journal_path
        self.policy_path = policy_path
        self.base_min_conviction = base_min_conviction

    def _load_json(self, path: str, default: Any) -> Any:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return default
        return default

    def _save_json(self, path: str, data: Any) -> None:
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def get_policy(self) -> Dict[str, Any]:
        """Loads adaptive trading policy (min_conviction_score, wins, losses)."""
        default = {
            "min_conviction_score": self.base_min_conviction,
            "total_closed": 0,
            "wins": 0,
            "losses": 0,
            "win_rate_pct": 0.0,
        }
        policy = self._load_json(self.policy_path, default)
        for k, v in default.items():
            policy.setdefault(k, v)
        return policy

    def record_trade(
        self,
        pair_symbol: str,
        side: str,
        entry_price: float,
        stop_loss: float,
        take_profit: float,
        score_compuesto: float,
        mode: str,
    ) -> None:
        """Appends a new simulated or demo trade to the journal."""
        journal: List[Dict[str, Any]] = self._load_json(self.journal_path, [])
        journal.append({
            "pair_symbol": pair_symbol,
            "side": side,
            "entry_price": float(entry_price),
            "stop_loss": float(stop_loss),
            "take_profit": float(take_profit),
            "score_compuesto": float(score_compuesto),
            "mode": mode,
            "status": "OPEN",
            "opened_at": datetime.now(timezone.utc).isoformat(),
            "closed_at": None,
            "pnl_pct": 0.0,
            "win": None,
        })
        self._save_json(self.journal_path, journal)

    def evaluate_open_trades(self, current_prices: Dict[str, float]) -> Dict[str, Any]:
        """
        Evaluates OPEN simulated/demo trades against `current_prices` (pair or currency)
        and adapts `min_conviction_score` based on realized win/loss outcomes.
        """
        journal: List[Dict[str, Any]] = self._load_json(self.journal_path, [])
        policy = self.get_policy()
        closed_now = 0

        for trade in journal:
            if trade.get("status") != "OPEN":
                continue
            pair = trade["pair_symbol"]
            price = current_prices.get(pair)
            if price is None or trade["entry_price"] <= 0:
                continue

            side = trade["side"].upper()
            sl = trade["stop_loss"]
            tp = trade["take_profit"]
            hit_tp = (price >= tp) if side == "BUY" else (price <= tp)
            hit_sl = (price <= sl) if side == "BUY" else (price >= sl)

            if not (hit_tp or hit_sl):
                continue

            raw_ret = (price / trade["entry_price"] - 1.0) * 100.0
            pnl_pct = raw_ret if side == "BUY" else -raw_ret
            win = pnl_pct > 0

            trade["status"] = "CLOSED"
            trade["closed_at"] = datetime.now(timezone.utc).isoformat()
            trade["pnl_pct"] = round(pnl_pct, 3)
            trade["win"] = win
            closed_now += 1

            policy["total_closed"] += 1
            if win:
                policy["wins"] += 1
                policy["min_conviction_score"] = round(
                    max(0.65, policy["min_conviction_score"] - 0.01), 3
                )
            else:
                policy["losses"] += 1
                policy["min_conviction_score"] = round(
                    min(0.92, policy["min_conviction_score"] + 0.02), 3
                )

        if policy["total_closed"] > 0:
            policy["win_rate_pct"] = round((policy["wins"] / policy["total_closed"]) * 100.0, 1)

        if closed_now > 0:
            self._save_json(self.journal_path, journal)
            self._save_json(self.policy_path, policy)
            logger.info(
                "Entrenamiento del agente: %d ops cerradas | Win Rate=%.1f%% | nuevo min_conviction=%.2f",
                closed_now,
                policy["win_rate_pct"],
                policy["min_conviction_score"],
            )
        return policy
