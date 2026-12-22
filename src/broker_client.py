"""Broker client abstraction for Dry-Run simulation and Pepperstone cTrader Open API."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, List

from src.config import AgentConfig


@dataclass(frozen=True)
class OrderRequest:
    pair_symbol: str
    side: str
    lot_size: float
    entry_price: float
    stop_loss: float
    take_profit: float
    comment: str = "fx-pulse-cloud-agent"


@dataclass(frozen=True)
class OrderResult:
    executed: bool
    mode: str
    order_id: str
    message: str


class BrokerClient(ABC):
    @abstractmethod
    def get_open_symbols(self) -> List[str]:
        """Returns currently open pair symbols (e.g. ['EUR/USD'])."""

    @abstractmethod
    def get_daily_pnl_pct(self) -> float:
        """Returns today's PnL percentage relative to starting equity."""

    @abstractmethod
    def place_order(self, order: OrderRequest) -> OrderResult:
        """Places an order with mandatory server-side Stop Loss and Take Profit."""


class DryRunBrokerClient(BrokerClient):
    """Safe in-memory broker simulator for cloud testing without touching real funds."""

    def __init__(self):
        self._open_symbols: List[str] = []
        self._daily_pnl_pct: float = 0.0
        self._counter: int = 0

    def get_open_symbols(self) -> List[str]:
        return list(self._open_symbols)

    def get_daily_pnl_pct(self) -> float:
        return self._daily_pnl_pct

    def place_order(self, order: OrderRequest) -> OrderResult:
        if order.stop_loss <= 0 or order.take_profit <= 0:
            raise ValueError("Toda orden requiere Stop Loss y Take Profit obligatorios.")
        self._counter += 1
        self._open_symbols.append(order.pair_symbol)
        oid = f"DRY-{self._counter:04d}"
        return OrderResult(
            executed=True,
            mode="dry_run",
            order_id=oid,
            message=(
                f"[SIMULACIÓN] Orden {oid}: {order.side} {order.lot_size} lotes en "
                f"{order.pair_symbol} @ {order.entry_price} (SL={order.stop_loss}, TP={order.take_profit})"
            ),
        )


class CTraderOpenAPIBrokerClient(BrokerClient):
    """
    Adapter for Pepperstone cTrader Open API (Demo / Live).
    Uses cTrader Demo host by default unless EXECUTION_MODE=live is explicitly unlocked.
    """

    DEMO_ENDPOINT = "demo.ctraderapi.com:5035"
    LIVE_ENDPOINT = "live.ctraderapi.com:5035"

    def __init__(self, config: AgentConfig):
        self.config = config
        self.endpoint = (
            self.LIVE_ENDPOINT if config.execution_mode == "live" else self.DEMO_ENDPOINT
        )
        missing = [
            name
            for name, val in [
                ("CTRADER_CLIENT_ID", config.ctrader_client_id),
                ("CTRADER_CLIENT_SECRET", config.ctrader_client_secret),
                ("CTRADER_ACCESS_TOKEN", config.ctrader_access_token),
                ("CTRADER_ACCOUNT_ID", config.ctrader_account_id),
            ]
            if not val
        ]
        if missing:
            raise EnvironmentError(
                f"Faltan credenciales de cTrader Open API: {', '.join(missing)}. "
                "Configúralas en tu gestor de secretos o usa BROKER_PROVIDER=dry_run."
            )

    def get_open_symbols(self) -> List[str]:
        raise NotImplementedError(
            f"Conecta el cliente Protobuf/WebSocket hacia {self.endpoint} para consultar posiciones reales."
        )

    def get_daily_pnl_pct(self) -> float:
        raise NotImplementedError(
            f"Conecta el cliente Protobuf/WebSocket hacia {self.endpoint} para consultar PnL diario real."
        )

    def place_order(self, order: OrderRequest) -> OrderResult:
        if order.stop_loss <= 0 or order.take_profit <= 0:
            raise ValueError("Toda orden hacia Pepperstone requiere Stop Loss y Take Profit.")
        raise NotImplementedError(
            f"Transporte Protobuf/Twisted hacia {self.endpoint} pendiente de vincular con tu cuenta "
            f"{self.config.ctrader_account_id}."
        )


def create_broker_client(config: AgentConfig) -> BrokerClient:
    if config.dry_run or config.broker_provider == "dry_run":
        return DryRunBrokerClient()
    return CTraderOpenAPIBrokerClient(config)
