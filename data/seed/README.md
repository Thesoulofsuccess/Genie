# Seed / manual-override CSVs

This folder holds committed CSV inputs for indicators that have **no free
programmatic feed** and for the RBI/MOSPI series whose official source is a
manual CSV/Excel extract. The ingestion layer reads them via
`genie.ingestion.csv_override` and `genie.ingestion.rbi_mospi_client`.

## Long format (default — one series per file)

File name = the indicator `code`. Header is **required**.

```csv
date,value
2026-01-01,54.2
2026-02-01,55.9
```

- `date` — any pandas-parseable date; `YYYY-MM-DD` recommended. For monthly
  series use month-start (`2026-01-01`). Normalised to midnight, tz-naive.
- `value` — numeric. Rows with a non-numeric/blank value or unparseable date are
  dropped (the count is reported in `df.attrs["dropped"]`).
- Extra columns are preserved but ignored by the LEI join.

Read with:

```python
from genie.ingestion.csv_override import read_indicator_csv
df = read_indicator_csv("pmi_mfg")           # -> data/seed/pmi_mfg.csv
```

## Wide format (multiple series in one file)

```csv
date,pmi_mfg,pmi_svc,gst
2026-01-01,54.2,56.1,1720000
```

Read + melt to long with:

```python
from genie.ingestion.csv_override import read_wide_csv
df = read_wide_csv("activity")               # -> [date, code, value]
```

## RBI / MOSPI indicator files

`rbi_mospi_client` expects these stems (one `date,value` file each). Drop the
monthly extract here; missing files are skipped (never block the LEI):

| code            | meaning                         | category    |
|-----------------|---------------------------------|-------------|
| `repo_rate`     | RBI repo rate (%)               | financial   |
| `tbill_91d`     | 91-day T-bill yield (%)         | financial   |
| `gsec_10y`      | 10-year G-Sec yield (%)         | financial   |
| `m3`            | M3 money supply (Rs cr)         | credit      |
| `fx_reserves`   | FX reserves (USD bn)            | external    |
| `liquidity_laf` | system liquidity / LAF (Rs cr)  | financial   |
| `iip`           | Index of Industrial Production  | pmi         |
| `cpi`           | CPI inflation (YoY %)           | consumption |

Sample files shipped for testing: `pmi_mfg.csv`, `repo_rate.csv`, `cpi.csv`.
Values are illustrative — replace with official figures before any live use.
