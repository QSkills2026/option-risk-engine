"""Broker-agnostic data models for risk analysis."""
from dataclasses import dataclass, field
from typing import List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from option_strategy_recognizer import StrategyGroup


@dataclass
class AccountSummary:
    """Account-level metrics from any broker.

    All monetary values in the account's base currency (usually USD).
    cushion = excess_liquidity / net_liquidation (0.0–1.0).
    """
    net_liquidation: float
    gross_position_value: float
    init_margin_req: float
    maint_margin_req: float
    excess_liquidity: float
    available_funds: float
    cushion: float   # 0.0–1.0; below 0.10 = danger zone


@dataclass
class StrategyRiskAlert:
    rule_id: int
    severity: str                       # "red" | "yellow" | "watch"
    strategy_ref: Optional[object]      # StrategyGroup | None
    underlying: str
    title: str
    technical: str                      # e.g. "AAPL Naked Put 180 — DTE 5, ITM 3.2%"
    plain: str                          # plain-language explanation
    options: List[str] = field(default_factory=list)
    ai_suggestion: str = ""
    urgency: bool = False


@dataclass
class StrategyRiskReport:
    account_id: str
    report_date: str
    net_liquidation: float
    total_pnl: float
    cushion: float
    strategies: List[object] = field(default_factory=list)   # List[StrategyGroup]
    alerts: List[StrategyRiskAlert] = field(default_factory=list)
    summary_stats: dict = field(default_factory=dict)
    portfolio_summary: str = ""
    top_actions: List[StrategyRiskAlert] = field(default_factory=list)
