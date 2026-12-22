"""Risk management guardrails, kill switch, and position sizing."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from src.config import AgentConfig
from src.fx_pair import FXOrderPlan


@dataclass(frozen=True)
class OpportunitySignal:
    origen: str
    destino: str
    score_compuesto: float
    signal_emoji: str
    spread_bps: float
    entry_price: float
    volatility_annual_pct: float


@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    reason: str
    lot_size: float = 0.0
    stop_loss_price: float = 0.0
    take_profit_price: float = 0.0


class RiskGuard:
    """Enforces strict capital preservation rules before any broker order."""

    def __init__(self, config: AgentConfig):
        self.config = config
        self.consecutive_errors = 0
        self.kill_switch_active = False
        self.kill_switch_reason = ""
        self.last_trade_by_symbol: Dict[str, datetime] = {}

    def record_api_error(self, message: str) -> None:
        self.consecutive_errors += 1
        if self.consecutive_errors >= 3:
            self.kill_switch_active = True
            self.kill_switch_reason = (
                f"Kill Switch activado por 3 errores seguidos de API: {message}"
            )

    def record_api_success(self) -> None:
        self.consecutive_errors = 0

    def calculate_lot_size(self, account_balance_usd: float, stop_loss_pct: float) -> float:
        """
        Computes conservative lot size capped by config.max_lot_size.
        1 standard lot ~= 100,000 USD notional; 0.01 micro-lot ~= 1,000 USD.
        """
        risk_usd = account_balance_usd * (self.config.max_risk_per_trade_pct / 100.0)
        notional_usd = risk_usd / (stop_loss_pct / 100.0)
        raw_lots = round(notional_usd / 100_000.0, 2)
        capped = min(self.config.max_lot_size, max(0.01, raw_lots))
        return round(capped, 2)

    def compute_sl_tp_prices(self, side: str, entry_price: float) -> tuple[float, float]:
        sl_frac = self.config.default_stop_loss_pct / 100.0
        tp_frac = self.config.default_take_profit_pct / 100.0
        if side == "BUY":
            sl = round(entry_price * (1.0 - sl_frac), 5)
            tp = round(entry_price * (1.0 + tp_frac), 5)
        else:
            sl = round(entry_price * (1.0 + sl_frac), 5)
            tp = round(entry_price * (1.0 - tp_frac), 5)
        return sl, tp

    def evaluate(
        self,
        signal: OpportunitySignal,
        plan: FXOrderPlan,
        daily_pnl_pct: float,
        open_positions: List[str],
        now: Optional[datetime] = None,
    ) -> RiskDecision:
        current_time = now or datetime.now(timezone.utc)

        if self.kill_switch_active:
            return RiskDecision(False, self.kill_switch_reason)

        if daily_pnl_pct <= -abs(self.config.max_daily_loss_pct):
            self.kill_switch_active = True
            self.kill_switch_reason = (
                f"Kill Switch: pérdida diaria ({daily_pnl_pct:.2f}%) alcanzó el límite "
                f"(-{self.config.max_daily_loss_pct:.2f}%)."
            )
            return RiskDecision(False, self.kill_switch_reason)

        if signal.signal_emoji != "🟢":
            return RiskDecision(False, f"Señal no favorable ({signal.signal_emoji}); solo se operan señales 🟢.")

        if signal.score_compuesto < self.config.min_conviction_score:
            return RiskDecision(
                False,
                f"Convicción insuficiente ({signal.score_compuesto:.2f} < {self.config.min_conviction_score:.2f}).",
            )

        if signal.spread_bps > self.config.max_spread_bps:
            return RiskDecision(
                False,
                f"Spread demasiado alto ({signal.spread_bps} bps > {self.config.max_spread_bps} bps).",
            )

        if len(open_positions) >= self.config.max_open_positions:
            return RiskDecision(
                False,
                f"Tope de posiciones abiertas alcanzado ({len(open_positions)}/{self.config.max_open_positions}).",
            )

        if plan.pair_symbol in open_positions:
            return RiskDecision(False, f"Ya existe una posición abierta en {plan.pair_symbol}.")

        last_ts = self.last_trade_by_symbol.get(plan.pair_symbol)
        if last_ts is not None:
            cooldown = timedelta(minutes=self.config.cooldown_minutes)
            if current_time - last_ts < cooldown:
                return RiskDecision(False, f"Par {plan.pair_symbol} en enfriamiento (cooldown).")

        if signal.entry_price <= 0:
            return RiskDecision(False, "Precio de entrada inválido.")

        lots = self.calculate_lot_size(
            self.config.account_balance_usd,
            self.config.default_stop_loss_pct,
        )
        sl, tp = self.compute_sl_tp_prices(plan.side, signal.entry_price)
        return RiskDecision(
            approved=True,
            reason="Aprobado por todos los filtros de riesgo.",
            lot_size=lots,
            stop_loss_price=sl,
            take_profit_price=tp,
        )

    def mark_executed(self, pair_symbol: str, now: Optional[datetime] = None) -> None:
        self.last_trade_by_symbol[pair_symbol] = now or datetime.now(timezone.utc)
