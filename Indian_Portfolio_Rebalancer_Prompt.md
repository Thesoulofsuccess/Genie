# Regime-Aware Portfolio Rebalancer (India)

## Objective
Build an institutional-grade portfolio rebalancer for Indian equities that:
- Accepts the current economic regime as an external input.
- Evaluates the current portfolio.
- Suggests buy, sell, increase, and reduce recommendations.
- Minimizes unnecessary turnover.
- Produces a diversified portfolio across industries and sectors.

## Important
The portfolio rebalancer DOES NOT determine the economic regime itself.

Example regime input:
{
    "regime": "Expansion",
    "confidence": 82
}

The rebalancer simply uses this information as an input.

---

# Stock Universe

Restrict the investable universe to:

- Nifty 100
- Nifty Midcap 150
- Nifty Smallcap 250

Total Universe = 500 Stocks.

The universe should automatically update whenever index constituents change.

---

# System Flow

Economic Regime Dashboard
        ↓
    Regime Input
        ↓
Sector Rotation Engine
        ↓
 Industry Selection
        ↓
 Stock Ranking Engine
        ↓
Correlation & Diversification
        ↓
Portfolio Optimization Engine
        ↓
 Rebalancing Suggestions
        ↓
 Portfolio Dashboard

---

# Inputs

## Current Portfolio
Weights are expressed in percentages.

## Economic Regime Input
Possible regimes:
- Recovery
- Expansion
- Slowdown
- Contraction

---

# Step 1: Sector Rotation Engine

Recovery:
- Banks
- Capital Goods
- Realty
- Auto

Expansion:
- Industrials
- Metals
- Energy
- Midcaps

Slowdown:
- IT
- FMCG
- Pharma

Contraction:
- FMCG
- Pharma
- Utilities

Sector Score =
0.40 × Relative Momentum +
0.30 × Earnings Revisions +
0.20 × Relative Strength +
0.10 × Volume Trend

---

# Step 2: Industry Classification

Classify all securities using:
- NSE Industry Classification
- GICS Classification
- Nifty Index Classification

---

# Step 3: Industry Correlation Analysis

Calculate rolling correlations using weekly returns.

Windows:
- 1 Year
- 2 Year

Constraint:

Average Correlation Between Industries < 0.70

Highly correlated industries should receive lower combined weights.

---

# Step 4: Intra-Industry Correlation

Stocks within an industry should exhibit strong co-movement.

Requirement:

Average Pairwise Correlation > 0.60

---

# Step 5: Stock Ranking Engine

Stock Score =
0.35 × Momentum +
0.25 × Earnings Growth +
0.20 × Relative Strength +
0.10 × Quality +
0.10 × Liquidity

Rank all stocks within each industry.

---

# Step 6: Portfolio Construction

Objectives:
- Maximize expected return.
- Maximize diversification.
- Align portfolio with current regime.
- Minimize turnover.
- Avoid concentration risk.

Optimization Function:

Max(Expected Return)
− λ1 × Portfolio Variance
− λ2 × Turnover
− λ3 × Concentration

---

# Portfolio Constraints

Maximum stock weight: 10%
Maximum industry weight: 25%
Maximum sector weight: 35%
Cash allocation: 0%–20%
Minimum holdings: 10
Maximum holdings: 30

---

# Rebalancing Engine

Compare:
Current Portfolio
vs
Target Portfolio

Generate:
1. Buy recommendations
2. Sell recommendations
3. Increase position recommendations
4. Reduce position recommendations

---

# Portfolio Analytics

Display:
- Current Portfolio Sector Allocation
- Proposed Portfolio Sector Allocation
- Industry Allocation
- Correlation Matrix
- Portfolio Volatility
- Diversification Score
- Herfindahl Index
- Turnover Estimate
- Expected Drawdown
- Expected Return

---

# Dashboard Requirements

Display:
1. Current Holdings
2. Recommended Holdings
3. Sector Exposure
4. Industry Exposure
5. Correlation Heatmaps
6. Risk Metrics
7. Buy/Sell Recommendations
8. Weight Drift Analysis
9. Rebalancing History
10. Regime Alignment Score

---

# Suggested Enhancements

- Hierarchical Risk Parity (HRP)
- Black-Litterman Overlay
- Minimum Variance Portfolio
- Maximum Diversification Portfolio
- Transaction Cost Model
- Tax-Aware Rebalancing

---

# Technology Stack

- Python
- Pandas
- NumPy
- SciPy
- cvxpy
- Plotly
- Streamlit
- yfinance
- NSE APIs where possible

---

# Architecture

Data Layer
      ↓
Classification Engine
      ↓
Sector Rotation Engine
      ↓
Correlation Engine
      ↓
Stock Ranking Engine
      ↓
Portfolio Optimization Engine
      ↓
Rebalancing Engine
      ↓
Dashboard

---

# Deliverables

1. Complete folder architecture
2. Database schema
3. Data pipeline design
4. Production-grade code structure
5. Implementation roadmap
6. Backtesting framework
7. Monthly and on-demand rebalancing workflow
