# Indian Market Regime Dashboard – Claude Prompt

You are an expert macroeconomist, quantitative researcher, and full-stack data engineer.

Build a professional **Indian Economic Regime Dashboard** that classifies the Indian economy into market regimes (**Expansion, Slowdown, Contraction, Recovery**) using leading economic indicators.

The dashboard should be institutional quality, similar to what a hedge fund or asset management firm would use.

---

# Objective

Determine:

1. Current economic regime.
2. Probability of regime transition.
3. Generate a composite Leading Economic Index (LEI) for India.
4. Generate a Risk-On / Risk-Off signal.
5. Display historical regime changes and transition probabilities.

---

# Economic Regimes

## Expansion
- Growth accelerating
- Inflation stable
- Risk assets generally outperform

## Slowdown
- Growth decelerating
- Inflation still elevated
- Defensive sectors generally outperform

## Contraction
- GDP falling
- Credit contracting
- Liquidity deteriorating

## Recovery
- Growth bottoming
- Liquidity improving
- Cyclicals begin outperforming

---

# Indian Leading Indicators to Use

## Financial Indicators

### Yield Curve
Data:
- India 10Y Government Bond Yield
- RBI Repo Rate
- 91-Day T-Bill

Indicators:
- 10Y Yield – Repo Rate
- 10Y Yield – 91D T-Bill

Interpretation:
- Positive spread = bullish
- Flattening/Inversion = recession risk

---

### Equity Market

Data:
- Nifty 100
- Nifty Midcap 150
- Nifty Smallcap 250

Metrics:
- 200 DMA
- 6M Momentum
- 12M Momentum
- Breadth
- Percentage at 52-week highs

---

### Banking & Credit

Data:
- Bank Credit Growth
- Non-food Credit Growth
- Corporate Loan Growth

Metrics:
- YoY Growth
- 3M Momentum
- 6M Momentum

---

### Financial Conditions Index

Build an India Financial Conditions Index using:
- USDINR
- India VIX
- Corporate Bond Spread
- G-Sec Yield
- Nifty Drawdown

---

# Non-Financial Leading Indicators

## PMI
Data:
- Manufacturing PMI
- Services PMI

Interpretation:
- PMI > 50 = expansion
- PMI < 50 = contraction

---

## GST Collections
Metrics:
- YoY Growth
- 3M Moving Average

---

## E-Way Bills
Metrics:
- YoY Growth
- 6M Trend

---

## Auto Sales
Data:
- Passenger Vehicles
- Commercial Vehicles
- Two Wheelers

Metrics:
- YoY Growth
- 3M Momentum

---

## Power Demand
Data:
- Electricity Consumption
- Peak Power Demand

Metrics:
- YoY Growth
- Z-score

---

## Railway Freight
Metrics:
- YoY Growth
- 3M Average

---

## Core Sector Growth
Data:
- Steel
- Cement
- Coal
- Electricity
- Fertilizer

---

## Housing
Data:
- Cement Sales
- Steel Consumption
- Housing Registrations
- Home Loan Growth

---

## Employment
Data:
- CMIE Unemployment Rate
- EPFO Payroll Additions

---

## Consumer Indicators
Data:
- Consumer Confidence
- Rural Wage Growth
- FMCG Volume Growth

---

## External Sector
Data:
- Exports Growth
- Imports Growth
- Container Traffic
- Baltic Dry Index

---

# Market-Based Leading Indicators

## Sector Rotation
Track performance of:
- Banks
- Capital Goods
- Realty
- Auto
- IT
- FMCG
- Pharma
- Metals
- PSU Banks

---

## Market Breadth
Indicators:
- Advance Decline Ratio
- Percentage Above 200 DMA
- New Highs/New Lows

---

## Liquidity Indicators
Data:
- RBI Liquidity Deficit/Surplus
- M3 Growth
- Forex Reserves
- FII Flows
- Mutual Fund SIP Flows

---

# Composite Leading Economic Index (India LEI)

## Methodology

Convert every indicator into a rolling Z-score:

Z = (Current Value − Rolling Mean) / Rolling Standard Deviation

Use a **5-year or 10-year rolling window** instead of the full historical sample because India's economy has undergone major structural changes, including:
- GST implementation
- COVID shock
- Digitalisation
- Manufacturing expansion
- Inflation regime changes

This makes the indicators adaptive and more useful for real-time regime detection.

---

## Standardize and Weight Indicators

Suggested weights:

- Financial Indicators: 35%
- PMI & Industrial Activity: 25%
- Credit Growth: 20%
- Consumption Indicators: 10%
- External Sector: 10%

Calculate:

Composite LEI = Σ(weight × indicator z-score)

---

## LEI Interpretation

- LEI > +1.0 → Strong Expansion
- 0 to +1.0 → Expansion
- 0 to -1.0 → Slowdown
- LEI < -1.0 → Contraction

---

# Regime Classification Model

Examples:

### Expansion
- LEI > 0
- PMI > 50
- Credit Growth Rising
- Yield Curve Steepening
- Nifty Above 200 DMA

### Contraction
- LEI Falling
- PMI < 50
- Credit Growth Falling
- Yield Curve Flattening
- Market Breadth Deteriorating

---

# Dashboard Output

The dashboard should determine:

1. Current Economic Regime
2. Probability of Each Regime
3. Regime Transition Risk
4. Composite LEI Score
5. Risk-On / Risk-Off Signal
6. Historical Regime Timeline

---

# Charts

1. LEI Over Time
2. Economic Cycle Clock
3. Yield Curve
4. PMI Trend
5. Credit Growth
6. Market Breadth
7. Sector Rotation
8. Financial Conditions Index
9. Regime Probability Chart
10. Historical Regime Timeline

---

# Advanced Models

Implement:

1. Hidden Markov Model (HMM) for regime detection.
2. Recession probability model.
3. Machine learning model for predicting the next regime.
4. Backtest of Nifty performance under each regime.
5. Risk-On / Risk-Off signal engine.

---

# Technology Stack

Use:
- Python
- Pandas
- NumPy
- Plotly
- Streamlit
- yfinance
- NSE/BSE APIs where possible
- RBI Database APIs
- MOSPI APIs
- FRED for global data

The dashboard should:
- Auto-update monthly
- Store historical data
- Allow manual refresh
- Export reports and regime history
- Be production-grade and modular

Provide:
1. Complete folder architecture
2. Database schema
3. Data pipeline design
4. Full implementation roadmap
5. Production-quality code structure
