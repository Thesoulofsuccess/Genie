"""Genie Streamlit frontend package.

Owns everything user-facing: the Streamlit entry (`Home.py`), multipage
views under `pages/`, the Plotly chart library (`charts.py`), reusable UI
`components/`, report `export.py`, and a thin data-access shim
(`data_access.py`) that is the ONLY contract boundary to the services layer.

Nothing in this package may import from `ingestion/`, `indicators/`,
`portfolio/`, or `core/` directly. All data flows through `data_access.py`.
"""
