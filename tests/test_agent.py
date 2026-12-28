"""Unit tests for FX-Pulse Cloud Agent safety guardrails and execution flow."""

import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from src.agent import TradingAgent
from src.broker_client import DryRunBrokerClient, create_broker_client
from src.config import AgentConfig
from src.fx_pair import resolve_fx_order_plan
from src.notifier import Notifier
from src.risk_guard import OpportunitySignal, RiskGuard


class TestCloudAgent(unittest.TestCase):
    def setUp(self):
        self.cfg = AgentConfig()
        self.cfg.validate()

    def test_live_mode_blocked_without_explicit_ack(self):
        unsafe = AgentConfig(execution_mode="live", allow_live_trading="false")
        with self.assertRaises(PermissionError):
            unsafe.validate()

    def test_ctrader_requires_credentials_when_not_dry_run(self):
        cfg = AgentConfig(dry_run=False, broker_provider="ctrader")
        with self.assertRaises(EnvironmentError):
            create_broker_client(cfg)

    def test_fx_pair_resolution_buy_and_sell(self):
        eur = resolve_fx_order_plan("USD", "EUR")
        self.assertEqual(eur.pair_symbol, "EUR/USD")
        self.assertEqual(eur.side, "BUY")

        jpy = resolve_fx_order_plan("USD", "JPY")
        self.assertEqual(jpy.pair_symbol, "USD/JPY")
        self.assertEqual(jpy.side, "SELL")

    def test_risk_guard_blocks_high_spread_and_activates_kill_switch(self):
        guard = RiskGuard(self.cfg)
        plan = resolve_fx_order_plan("USD", "EUR")

        wide_spread = OpportunitySignal("USD", "EUR", 0.85, "🟢", 25.0, 1.08, 8.0)
        dec1 = guard.evaluate(wide_spread, plan, daily_pnl_pct=0.0, open_positions=[])
        self.assertFalse(dec1.approved)

        good_sig = OpportunitySignal("USD", "EUR", 0.85, "🟢", 1.5, 1.08, 8.0)
        dec2 = guard.evaluate(good_sig, plan, daily_pnl_pct=-2.5, open_positions=[])
        self.assertFalse(dec2.approved)
        self.assertTrue(guard.kill_switch_active)

    def test_cooldown_prevents_duplicate_orders(self):
        guard = RiskGuard(self.cfg)
        plan = resolve_fx_order_plan("USD", "JPY")
        sig = OpportunitySignal("USD", "JPY", 0.82, "🟢", 1.5, 152.0, 9.0)
        t0 = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)

        dec1 = guard.evaluate(sig, plan, daily_pnl_pct=0.0, open_positions=[], now=t0)
        self.assertTrue(dec1.approved)
        guard.mark_executed(plan.pair_symbol, now=t0)

        dec2 = guard.evaluate(
            sig, plan, daily_pnl_pct=0.0, open_positions=[], now=t0 + timedelta(minutes=30)
        )
        self.assertFalse(dec2.approved)

    def test_dry_run_agent_cycle_executes_protected_order(self):
        broker = DryRunBrokerClient()
        guard = RiskGuard(self.cfg)
        notifier = Notifier()
        agent = TradingAgent(self.cfg, broker, guard, notifier)

        results = agent.run_cycle()
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].executed)
        self.assertEqual(results[0].mode, "dry_run")
        self.assertEqual(broker.get_open_symbols(), ["EUR/USD"])

    def test_from_env_defaults_are_safe(self):
        with patch.dict(os.environ, {}, clear=True):
            cfg = AgentConfig.from_env()
            self.assertTrue(cfg.dry_run)
            self.assertEqual(cfg.execution_mode, "demo")

    def test_news_radar_veto_blocks_high_risk_signal(self):
        from src.signal_feed import parse_combined_signals

        payload = {
            "signals": [
                {"origen": "USD", "destino": "TRY", "score_compuesto": 0.85, "news_score_6h": -6.2, "entry_price": 0.03},
                {"origen": "USD", "destino": "EUR", "score_compuesto": 0.82, "news_score_6h": 3.4, "entry_price": 1.085},
            ]
        }
        parsed = parse_combined_signals(payload, min_news_score_6h=-5.0)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0].destino, "EUR")

    def test_trade_learner_adapts_after_simulated_trade(self):
        import tempfile
        from src.trade_learner import TradeLearner

        with tempfile.TemporaryDirectory() as tmp:
            learner = TradeLearner(
                journal_path=os.path.join(tmp, "journal.json"),
                policy_path=os.path.join(tmp, "policy.json"),
                base_min_conviction=0.75,
            )
            learner.record_trade("EUR/USD", "BUY", 1.00, 0.985, 1.03, 0.80, "dry_run")
            # Simular que el precio tocó Take Profit (1.035)
            policy = learner.evaluate_open_trades({"EUR/USD": 1.035})
            self.assertEqual(policy["wins"], 1)
            self.assertEqual(policy["win_rate_pct"], 100.0)
            self.assertLess(policy["min_conviction_score"], 0.75)


if __name__ == "__main__":
    unittest.main()
