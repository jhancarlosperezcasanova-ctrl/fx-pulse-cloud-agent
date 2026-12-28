"""Cloud worker entrypoint for evaluating FX-Pulse signals and routing protected orders."""

import argparse
import logging
import time
from typing import Callable, List

from src.broker_client import BrokerClient, OrderRequest, OrderResult, create_broker_client
from src.config import AgentConfig
from src.fx_pair import resolve_fx_order_plan
from src.notifier import Notifier
from src.risk_guard import OpportunitySignal, RiskGuard
from src.signal_feed import load_signals_from_feed

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
)
logger = logging.getLogger("FXCloudAgent")


def sample_fx_pulse_signals() -> List[OpportunitySignal]:
    """
    Placeholder signal feed illustrating the schema produced by fx-pulse.
    Replace with live feed from fx-pulse or market API before Demo testing.
    """
    return [
        OpportunitySignal(
            origen="USD",
            destino="EUR",
            score_compuesto=0.81,
            signal_emoji="🟢",
            spread_bps=1.2,
            entry_price=1.0850,
            volatility_annual_pct=7.4,
        )
    ]


class TradingAgent:
    def __init__(
        self,
        config: AgentConfig,
        broker: BrokerClient,
        risk_guard: RiskGuard,
        notifier: Notifier,
        signal_provider: Callable[[], List[OpportunitySignal]] = sample_fx_pulse_signals,
    ):
        self.config = config
        self.broker = broker
        self.risk_guard = risk_guard
        self.notifier = notifier
        self.signal_provider = signal_provider

    def run_cycle(self) -> List[OrderResult]:
        results: List[OrderResult] = []
        try:
            open_symbols = self.broker.get_open_symbols()
            daily_pnl_pct = self.broker.get_daily_pnl_pct()
            signals = self.signal_provider()
            self.risk_guard.record_api_success()
        except Exception as exc:
            self.risk_guard.record_api_error(str(exc))
            self.notifier.send(f"⚠️ Error leyendo estado del broker/señales: {exc}")
            return results

        for sig in signals:
            plan = resolve_fx_order_plan(sig.origen, sig.destino)
            decision = self.risk_guard.evaluate(
                signal=sig,
                plan=plan,
                daily_pnl_pct=daily_pnl_pct,
                open_positions=open_symbols,
            )
            if not decision.approved:
                logger.info("Operación omitida (%s): %s", plan.pair_symbol, decision.reason)
                continue

            order = OrderRequest(
                pair_symbol=plan.pair_symbol,
                side=plan.side,
                lot_size=decision.lot_size,
                entry_price=sig.entry_price,
                stop_loss=decision.stop_loss_price,
                take_profit=decision.take_profit_price,
            )
            try:
                res = self.broker.place_order(order)
                self.risk_guard.record_api_success()
                self.risk_guard.mark_executed(plan.pair_symbol)
                open_symbols.append(plan.pair_symbol)
                results.append(res)
                self.notifier.send(f"✅ {res.message} | {plan.human_summary}")
            except Exception as exc:
                self.risk_guard.record_api_error(str(exc))
                self.notifier.send(f"❌ Error enviando orden en {plan.pair_symbol}: {exc}")

        return results


def main() -> None:
    parser = argparse.ArgumentParser(description="FX-Pulse Cloud Trading Agent")
    parser.add_argument("--once", action="store_true", help="Ejecuta un único ciclo y termina.")
    args = parser.parse_args()

    config = AgentConfig.from_env()
    broker = create_broker_client(config)
    guard = RiskGuard(config)
    notifier = Notifier(config.telegram_bot_token, config.telegram_chat_id)

    def _provider() -> List[OpportunitySignal]:
        live_signals = load_signals_from_feed(
            feed_path=config.fx_signals_path,
            feed_url=config.fx_signals_url,
            min_news_score_6h=config.min_news_score_6h,
        )
        return live_signals if live_signals is not None else sample_fx_pulse_signals()

    agent = TradingAgent(config, broker, guard, notifier, signal_provider=_provider)

    logger.info(
        "Agente iniciado | modo=%s | dry_run=%s | broker=%s",
        config.execution_mode,
        config.dry_run,
        config.broker_provider,
    )

    if args.once:
        agent.run_cycle()
        return

    while True:
        agent.run_cycle()
        time.sleep(config.poll_interval_seconds)


if __name__ == "__main__":
    main()
