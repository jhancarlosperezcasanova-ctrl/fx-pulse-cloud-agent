"""Validated configuration loader with strict live-trading safety guardrails."""

import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def _parse_bool(value: str, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


@dataclass(frozen=True)
class AgentConfig:
    execution_mode: str = "demo"
    dry_run: bool = True
    allow_live_trading: str = "false"
    broker_provider: str = "dry_run"

    ctrader_client_id: str = ""
    ctrader_client_secret: str = ""
    ctrader_access_token: str = ""
    ctrader_account_id: str = ""

    account_balance_usd: float = 1000.0
    max_risk_per_trade_pct: float = 0.5
    max_daily_loss_pct: float = 2.0
    max_open_positions: int = 2
    max_lot_size: float = 0.05
    max_spread_bps: float = 12.0
    min_conviction_score: float = 0.75
    cooldown_minutes: int = 240
    default_stop_loss_pct: float = 1.5
    default_take_profit_pct: float = 3.0
    poll_interval_seconds: int = 3600

    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    fx_signals_path: str = ""
    fx_signals_url: str = ""
    min_news_score_6h: float = -5.0

    def validate(self) -> None:
        if self.execution_mode not in {"demo", "live"}:
            raise ValueError("EXECUTION_MODE debe ser 'demo' o 'live'.")
        if self.execution_mode == "live" and self.allow_live_trading != "I_UNDERSTAND_THE_RISKS":
            raise PermissionError(
                "Bloqueo de seguridad: para usar EXECUTION_MODE=live debes establecer "
                "ALLOW_LIVE_TRADING=I_UNDERSTAND_THE_RISKS."
            )
        if self.broker_provider not in {"dry_run", "ctrader"}:
            raise ValueError("BROKER_PROVIDER debe ser 'dry_run' o 'ctrader'.")
        if not (0.05 <= self.max_risk_per_trade_pct <= 5.0):
            raise ValueError("MAX_RISK_PER_TRADE_PCT debe estar entre 0.05 y 5.0.")
        if not (0.5 <= self.max_daily_loss_pct <= 10.0):
            raise ValueError("MAX_DAILY_LOSS_PCT debe estar entre 0.5 y 10.0.")
        if self.max_lot_size <= 0 or self.max_lot_size > 1.0:
            raise ValueError("MAX_LOT_SIZE debe estar entre 0.01 y 1.0 para seguridad inicial.")
        if self.default_stop_loss_pct <= 0 or self.default_take_profit_pct <= 0:
            raise ValueError("DEFAULT_STOP_LOSS_PCT y DEFAULT_TAKE_PROFIT_PCT deben ser positivos.")

    @classmethod
    def from_env(cls) -> "AgentConfig":
        cfg = cls(
            execution_mode=os.getenv("EXECUTION_MODE", "demo").strip().lower(),
            dry_run=_parse_bool(os.getenv("DRY_RUN", "true"), default=True),
            allow_live_trading=os.getenv("ALLOW_LIVE_TRADING", "false").strip(),
            broker_provider=os.getenv("BROKER_PROVIDER", "dry_run").strip().lower(),
            ctrader_client_id=os.getenv("CTRADER_CLIENT_ID", "").strip(),
            ctrader_client_secret=os.getenv("CTRADER_CLIENT_SECRET", "").strip(),
            ctrader_access_token=os.getenv("CTRADER_ACCESS_TOKEN", "").strip(),
            ctrader_account_id=os.getenv("CTRADER_ACCOUNT_ID", "").strip(),
            account_balance_usd=float(os.getenv("ACCOUNT_BALANCE_USD", "1000.0")),
            max_risk_per_trade_pct=float(os.getenv("MAX_RISK_PER_TRADE_PCT", "0.5")),
            max_daily_loss_pct=float(os.getenv("MAX_DAILY_LOSS_PCT", "2.0")),
            max_open_positions=int(os.getenv("MAX_OPEN_POSITIONS", "2")),
            max_lot_size=float(os.getenv("MAX_LOT_SIZE", "0.05")),
            max_spread_bps=float(os.getenv("MAX_SPREAD_BPS", "12.0")),
            min_conviction_score=float(os.getenv("MIN_CONVICTION_SCORE", "0.75")),
            cooldown_minutes=int(os.getenv("COOLDOWN_MINUTES", "240")),
            default_stop_loss_pct=float(os.getenv("DEFAULT_STOP_LOSS_PCT", "1.5")),
            default_take_profit_pct=float(os.getenv("DEFAULT_TAKE_PROFIT_PCT", "3.0")),
            poll_interval_seconds=int(os.getenv("POLL_INTERVAL_SECONDS", "3600")),
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
            fx_signals_path=os.getenv("FX_SIGNALS_PATH", "").strip(),
            fx_signals_url=os.getenv("FX_SIGNALS_URL", "").strip(),
            min_news_score_6h=float(os.getenv("MIN_NEWS_SCORE_6H", "-5.0")),
        )
        cfg.validate()
        return cfg
