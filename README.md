# option-risk-engine

> Strategy-aware options portfolio risk analysis. Identifies assignment risk, margin pressure,
> concentration, and tail risk — with prioritized alerts and plain-language explanations.

```
pip install option-risk-engine
```

Requires: [option-strategy-recognizer](https://github.com/QSkills2026/option-strategy-recognizer)

---

## What it does

Given a list of recognized strategy groups (from `option-strategy-recognizer`) and basic account
metrics, this library applies 11 risk rules and returns a prioritized list of alerts — each with
a technical description, plain-language explanation, and A/B/C/D action options.

**Input:** `List[StrategyGroup]` + `AccountSummary`
**Output:** `StrategyRiskReport` with severity-ranked alerts and optional stress test

---

## Quick start

```python
from option_strategy_recognizer import OptionStrategyRecognizer
from option_risk_engine import StrategyRiskEngine, AccountSummary, AlertTemplates

# Step 1: recognize strategies (see option-strategy-recognizer docs)
groups = OptionStrategyRecognizer().recognize(positions)

# Step 2: define account metrics
account = AccountSummary(
    net_liquidation=250_000,
    gross_position_value=180_000,
    init_margin_req=45_000,
    maint_margin_req=38_000,
    excess_liquidity=62_000,
    available_funds=55_000,
    cushion=0.248,    # excess_liquidity / net_liquidation
)

# Step 3: analyze
engine = StrategyRiskEngine(templates=AlertTemplates.english())
report = engine.analyze(groups, account)

# Step 4: read alerts
for alert in report.top_actions:
    print(f"[{alert.severity.upper()}] {alert.underlying}: {alert.title}")
    print(f"  {alert.technical}")
    print(f"  {alert.plain}")
    print()
```

---

## Real-world example: full portfolio risk review

This is how [ai-monitor](https://github.com/samque1983/ai-monitor) runs a daily risk report
on a real IBKR account:

```python
from option_strategy_recognizer import OptionStrategyRecognizer
from option_risk_engine import StrategyRiskEngine, AccountSummary, AlertTemplates

# Load and convert positions from IB Flex XML
ib_positions = flex_client.fetch()
positions = [ib_to_oss(p) for p in ib_positions]   # your adapter
account = ib_account_to_oss(ib_summary)

# Recognize strategies
groups = OptionStrategyRecognizer().recognize(positions)

# Run risk engine (English alerts)
engine = StrategyRiskEngine(templates=AlertTemplates.english())
report = engine.analyze(groups, account)

print(f"Portfolio: ${report.net_liquidation:,.0f} NLV | "
      f"Cushion: {report.cushion:.1%} | "
      f"Total P&L: ${report.total_pnl:+,.0f}")
print(f"\n{len(report.alerts)} alerts ({sum(1 for a in report.alerts if a.severity == 'red')} red)\n")

for alert in report.alerts:
    icon = {"red": "[!]", "yellow": "[~]", "watch": "[ ]"}[alert.severity]
    print(f"{icon} {alert.underlying:8s} | {alert.title}")
    print(f"     {alert.technical}")
    print(f"     {alert.plain}")
    if alert.options:
        for opt in alert.options:
            print(f"     {opt}")
    print()
```

Sample output:

```
Portfolio: $250,000 NLV | Cushion: 24.8% | Total P&L: -$1,240

4 alerts (1 red)

[!] TSLA     | Assignment risk
     TSLA Naked Put 240 — DTE 5, ITM 3.8%
     Your TSLA put has only 5 days to expiry and is 3.8% in-the-money. The broker may
     force you to buy 100 shares at $240, requiring ~$24,000. Decide now:
     A. Close position immediately (lock in loss)
     B. Accept assignment (buy shares at strike price)
     C. Roll to next month at a lower strike
     D. Wait and hope for a recovery before expiry

[~] NVDA     | Concentration: elevated
     NVDA notional $87,500 (35.0% NLV)
     NVDA is 35.0% of portfolio, above the recommended 20%.
     A. Trim NVDA position
     B. Buy put hedge
     C. Set stop-loss
     D. Accept elevated concentration

[~] PORTFOLIO | Tail risk elevated
     Market -10% estimated loss: $41,200 (16.5% NLV)
     A 10% market decline is estimated to cost $41,200 (16.5% of NLV).

[ ] AAPL     | Profit target reached
     AAPL Bull Put Spread — 78% profit captured
```

---

## Risk rules

| # | Rule | Severity |
|---|------|----------|
| 1 | Short put DTE ≤ 7 AND ITM > 2% | red |
| 6 | Naked short DTE ≤ 14 AND ITM | red |
| 4 | Account cushion < 10% | red |
| 5 | Single position notional > 40% NLV | red |
| 7 | Income strategy profit captured > 75% | yellow |
| 8 | Protective hedge expiring within 21 days | yellow |
| 10 | Single position notional > 20% NLV | yellow |
| 14 | Account cushion < 20% | yellow |
| 11 | Stress test: -10% market drop > 15% NLV loss | red/yellow |
| 15 | Net portfolio delta > 80% NLV | watch |

---

## Alert templates (i18n)

Alert text supports English and Simplified Chinese out of the box:

```python
# English
engine = StrategyRiskEngine(templates=AlertTemplates.english())

# Simplified Chinese
engine = StrategyRiskEngine(templates=AlertTemplates.chinese())
```

---

## Stress test (optional)

By default the stress test uses beta=1.0 for all positions. Inject a `BetaProvider` for
more accurate results:

```python
from option_risk_engine import StrategyRiskEngine, AlertTemplates, BetaProvider

class YFinanceBetaProvider:
    def get_beta(self, ticker: str) -> float:
        import yfinance as yf
        return float(yf.Ticker(ticker).info.get("beta") or 1.0)

engine = StrategyRiskEngine(
    templates=AlertTemplates.english(),
    beta_provider=YFinanceBetaProvider(),
)
```

Without a provider: stress test still runs, all positions treated as beta=1.0.

---

## LLM suggestions (opt-in, off by default)

LLM enrichment is disabled by default — no API calls, no SDK dependency. Enable explicitly:

```python
import os
from option_risk_engine import StrategyRiskEngine, AlertTemplates, LLMConfig

engine = StrategyRiskEngine(
    templates=AlertTemplates.english(),
    llm=LLMConfig(
        enabled=True,
        provider="anthropic",                      # "anthropic" | "openai"
        api_key=os.environ["ANTHROPIC_API_KEY"],
        model="claude-haiku-4-5-20251001",
    ),
)

report = engine.analyze(groups, account)

print(report.top_actions[0].ai_suggestion)
# "Given TSLA's elevated IV and only 5 days remaining, rolling to next month's 230P
#  offers the best risk/reward. Recommended: Option C."
```

When `enabled=False` (default), `alert.ai_suggestion` is always `""` and no SDK is imported.
LLM errors are silently caught and never crash the risk report.

**Soft dependency:** install separately only when needed:
```
pip install anthropic   # for Anthropic Claude
pip install openai      # for OpenAI GPT
```

---

## StrategyRiskReport fields

| Field | Description |
|-------|-------------|
| `alerts` | All alerts, sorted by severity (red first) |
| `top_actions` | Red alerts only, max 5 |
| `summary_stats` | Includes `stress_test: {drop_10pct, drop_20pct}` |
| `portfolio_summary` | Optional LLM-generated summary |
| `cushion` | Account cushion at time of analysis |
| `total_pnl` | Sum of unrealized P&L across all strategies |

---

## Requirements

- Python 3.10+
- `option-strategy-recognizer >= 0.1.0`

Optional:
- Any beta data source (yfinance, polygon, etc.) for stress test accuracy
- `anthropic` or `openai` SDK for LLM suggestions

---

## License

MIT

---

## Related

- [option-strategy-recognizer](https://github.com/QSkills2026/option-strategy-recognizer) — strategy recognition (required dependency)
