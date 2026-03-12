"""Tests for StrategyRiskEngine."""
import pytest
from unittest.mock import MagicMock
from datetime import date, timedelta

from option_strategy_recognizer import StrategyGroup, PositionRecord
from option_risk_engine import (
    StrategyRiskEngine, AccountSummary, AlertTemplates, LLMConfig, BetaProvider,
)


def _account(nlv=500_000, cushion=0.30, maint=50_000):
    return AccountSummary(
        net_liquidation=nlv, gross_position_value=0,
        init_margin_req=0, maint_margin_req=maint,
        excess_liquidity=0, available_funds=0, cushion=cushion,
    )


def _near_exp(days=7):
    return (date.today() + timedelta(days=days)).strftime("%Y%m%d")


def _naked_put_group(strike=180, dte_days=7, itm_pct=3.0, contracts=5):
    mark = strike * (1 - itm_pct / 100)
    p = PositionRecord(
        symbol=f"AAPL  P{strike:.0f}", asset_category="OPT", put_call="P",
        strike=float(strike), expiry=_near_exp(dte_days), multiplier=100,
        position=-contracts, cost_basis_price=3.0, mark_price=float(mark),
        unrealized_pnl=-(mark * 100 * contracts), delta=-0.7, gamma=0.05,
        theta=-0.1, vega=0.2, underlying_symbol="AAPL",
    )
    return StrategyGroup(
        underlying="AAPL", strategy_type="Naked Put", intent="income",
        legs=[p], expiry=p.expiry, dte=dte_days,
        max_loss=None, net_credit=3.0 * 100 * contracts,
    )


def _engine(lang="zh", beta_provider=None):
    return StrategyRiskEngine(
        templates=AlertTemplates(language=lang),
        beta_provider=beta_provider,
    )


# ------------------------------------------------------------------ #
# Rule 1: assignment risk
# ------------------------------------------------------------------ #

def test_rule1_assignment_imminent_zh():
    sg = _naked_put_group(strike=180, dte_days=5, itm_pct=3.0)
    report = _engine().analyze([sg], _account())
    reds = [a for a in report.alerts if a.severity == "red" and a.rule_id == 1]
    assert reds, "Rule 1 must fire for ITM naked put DTE ≤ 7"
    assert "指派" in reds[0].title


def test_rule1_assignment_imminent_en():
    sg = _naked_put_group(strike=180, dte_days=5, itm_pct=3.0)
    report = _engine(lang="en").analyze([sg], _account())
    reds = [a for a in report.alerts if a.severity == "red" and a.rule_id == 1]
    assert reds
    assert "assignment" in reds[0].title.lower()


def test_rule1_no_fire_otm():
    sg = _naked_put_group(strike=180, dte_days=5, itm_pct=0.5)  # OTM
    report = _engine().analyze([sg], _account())
    assert not [a for a in report.alerts if a.rule_id == 1]


def test_rule1_no_fire_dte_ok():
    sg = _naked_put_group(strike=180, dte_days=14, itm_pct=3.0)  # DTE > 7
    report = _engine().analyze([sg], _account())
    assert not [a for a in report.alerts if a.rule_id == 1]


# ------------------------------------------------------------------ #
# Rule 4: margin critical
# ------------------------------------------------------------------ #

def test_rule4_margin_critical():
    report = _engine().analyze([], _account(cushion=0.07))
    reds = [a for a in report.alerts if a.rule_id == 4 and a.severity == "red"]
    assert reds


def test_rule4_no_fire_healthy_cushion():
    report = _engine().analyze([], _account(cushion=0.30))
    assert not [a for a in report.alerts if a.rule_id == 4]


def test_rule14_margin_yellow():
    report = _engine().analyze([], _account(cushion=0.15))
    yellows = [a for a in report.alerts if a.rule_id == 14 and a.severity == "yellow"]
    assert yellows


# ------------------------------------------------------------------ #
# Rule 6: naked short expiring ITM
# ------------------------------------------------------------------ #

def test_rule6_naked_short_itm():
    sg = _naked_put_group(strike=180, dte_days=10, itm_pct=1.0)
    report = _engine().analyze([sg], _account())
    rule6 = [a for a in report.alerts if a.rule_id == 6]
    assert rule6, "Rule 6 should fire for naked put DTE ≤ 14 and ITM"


def test_rule6_no_fire_spread():
    """Spread (with modifier) should not trigger rule 6."""
    near = (date.today() + timedelta(days=10)).strftime("%Y%m%d")
    sp = PositionRecord(
        symbol="AAPL  P180", asset_category="OPT", put_call="P",
        strike=180, expiry=near, multiplier=100, position=-5,
        cost_basis_price=3.0, mark_price=178.0, unrealized_pnl=0,
        delta=-0.5, gamma=0.01, theta=-0.1, vega=0.1, underlying_symbol="AAPL",
    )
    lp = PositionRecord(
        symbol="AAPL  P170", asset_category="OPT", put_call="P",
        strike=170, expiry=near, multiplier=100, position=5,
        cost_basis_price=1.0, mark_price=170.0, unrealized_pnl=0,
        delta=-0.2, gamma=0.01, theta=-0.05, vega=0.05, underlying_symbol="AAPL",
    )
    sg = StrategyGroup(
        underlying="AAPL", strategy_type="Bull Put Spread", intent="income",
        legs=[sp, lp], expiry=near, dte=10,
        modifiers=[lp],  # has modifier → rule 6 skipped
    )
    report = _engine().analyze([sg], _account())
    assert not [a for a in report.alerts if a.rule_id == 6]


# ------------------------------------------------------------------ #
# Rule 7: profit target
# ------------------------------------------------------------------ #

def test_rule7_profit_target():
    near = (date.today() + timedelta(days=30)).strftime("%Y%m%d")
    sp = PositionRecord(
        symbol="AAPL  P180", asset_category="OPT", put_call="P",
        strike=180, expiry=near, multiplier=100, position=-5,
        cost_basis_price=3.0, mark_price=0.5,  # very cheap → >75% captured
        unrealized_pnl=0, delta=-0.1, gamma=0.01, theta=-0.05, vega=0.05,
        underlying_symbol="AAPL",
    )
    sg = StrategyGroup(
        underlying="AAPL", strategy_type="Naked Put", intent="income",
        legs=[sp], expiry=near, net_credit=3.0 * 100 * 5,
    )
    report = _engine().analyze([sg], _account())
    assert [a for a in report.alerts if a.rule_id == 7]


# ------------------------------------------------------------------ #
# Rule 11: stress test
# ------------------------------------------------------------------ #

def test_rule11_stress_test():
    sg = _naked_put_group(strike=180, dte_days=30, itm_pct=0.0, contracts=50)
    # Force high delta exposure to trigger stress alert
    for p in sg.legs:
        p.delta = -0.5
    mock_beta = MagicMock()
    mock_beta.get_beta.return_value = 1.5
    report = StrategyRiskEngine(beta_provider=mock_beta).analyze([sg], _account(nlv=50_000))
    # stress test runs; result in summary_stats
    assert "stress_test" in report.summary_stats
    assert "drop_10pct" in report.summary_stats["stress_test"]


def test_stress_test_no_beta_provider():
    """Without beta_provider, stress test runs with beta=1.0."""
    sg = _naked_put_group(strike=180, dte_days=30, itm_pct=0.0)
    report = _engine().analyze([sg], _account())
    assert "stress_test" in report.summary_stats


# ------------------------------------------------------------------ #
# Concentration rules
# ------------------------------------------------------------------ #

def test_rule5_concentration_red():
    near = (date.today() + timedelta(days=30)).strftime("%Y%m%d")
    sp = PositionRecord(
        symbol="NVDA  P800", asset_category="OPT", put_call="P",
        strike=800, expiry=near, multiplier=100, position=-10,
        cost_basis_price=5.0, mark_price=790.0, unrealized_pnl=0,
        delta=-0.4, gamma=0.01, theta=-0.1, vega=0.2, underlying_symbol="NVDA",
    )
    sg = StrategyGroup(underlying="NVDA", strategy_type="Naked Put", intent="income",
                       legs=[sp], expiry=near)
    # notional = 10 * 800 * 100 = 800_000 >> NLV 500_000 → ratio > 40%
    report = _engine().analyze([sg], _account(nlv=500_000))
    conc = [a for a in report.alerts if a.rule_id == 5]
    assert conc


# ------------------------------------------------------------------ #
# Top actions
# ------------------------------------------------------------------ #

def test_top_actions_max_5():
    groups = [_naked_put_group(strike=180 - i * 5, dte_days=3, itm_pct=3.0)
              for i in range(10)]
    report = _engine().analyze(groups, _account(cushion=0.05))
    assert len(report.top_actions) <= 5


def test_top_actions_only_red():
    sg = _naked_put_group(strike=180, dte_days=5, itm_pct=3.0)
    report = _engine().analyze([sg], _account())
    assert all(a.severity == "red" for a in report.top_actions)


# ------------------------------------------------------------------ #
# LLM off by default
# ------------------------------------------------------------------ #

def test_llm_disabled_by_default():
    sg = _naked_put_group(strike=180, dte_days=5, itm_pct=3.0)
    report = _engine().analyze([sg], _account())
    for alert in report.alerts:
        assert alert.ai_suggestion == ""


# ------------------------------------------------------------------ #
# AlertTemplates
# ------------------------------------------------------------------ #

def test_alert_templates_english():
    engine = StrategyRiskEngine(templates=AlertTemplates.english())
    report = engine.analyze([], _account(cushion=0.05))
    red = next((a for a in report.alerts if a.rule_id == 4), None)
    assert red is not None
    assert red.title == "Margin critical"


def test_alert_templates_chinese():
    engine = StrategyRiskEngine(templates=AlertTemplates.chinese())
    report = engine.analyze([], _account(cushion=0.05))
    red = next((a for a in report.alerts if a.rule_id == 4), None)
    assert red is not None
    assert "保证金" in red.title
