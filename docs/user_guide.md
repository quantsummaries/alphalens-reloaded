# Alphalens Reloaded User Guide

This guide covers the essentials of the core analysis modules in `src/alphalens/*.py` and how they fit together in a typical factor-research workflow.
Code repository: https://github.com/quantsummaries/alphalens-reloaded

## Table of contents

- [Data model](#data-model)
- [performance](#performance)
  - [Dependency-based reading roadmap](#dependency-based-reading-roadmap)
  - [`factor_information_coefficient`](#factor_information_coefficient)
  - [`factor_weights`](#factor_weights)
  - [`factor_returns`](#factor_returns)
  - [`common_start_returns`](#common_start_returns)
  - [`cumulative_returns`](#cumulative_returns)
  - [`positions`](#positions)
- [plotting](#plotting)
- [tears](#tears)
- [utils](#utils)
  - [Dependency-based reading roadmap for utils](#dependency-based-reading-roadmap-for-utils)
  - [`get_forward_returns_columns`](#get_forward_returns_columns)

## Data model
[Back to TOC](#table-of-contents)

Most functions in Alphalens operate on a **MultiIndex `pandas` object** keyed by:

- level 0: `date`, expected to be datetime-like timestamps (typically pd.Timestamp values in a DatetimeIndex level).
- level 1: `asset`, expected to be an asset identifier label (commonly ticker strings, but generally any hashable label type).

In practice, the central input is usually a `pd.DataFrame` (often called `factor_data`) with:

- a `factor` column (signal values),
- one or more forward-return columns (for example `1D`, `5D`, `10D`),
- `factor_quantile`,
- and optionally `group`.

This structure is typically produced by `alphalens.utils.get_clean_factor_and_forward_returns(...)` and then passed into `performance`, `plotting`, and `tears`.

Example:

```python
import pandas as pd

idx = pd.MultiIndex.from_tuples(
    [
        ("2026-01-02", "AAPL"),
        ("2026-01-02", "MSFT"),
        ("2026-01-03", "AAPL"),
        ("2026-01-03", "MSFT"),
    ],
    names=["date", "asset"],
)

factor_data = pd.DataFrame(
    {
        "factor": [0.8, -0.3, 0.6, -0.1],
        "1D": [0.012, -0.004, 0.006, 0.001],
        "5D": [0.025, -0.010, 0.018, 0.004],
        "factor_quantile": [5, 2, 4, 3],
        "group": ["Tech", "Tech", "Tech", "Tech"],
    },
    index=idx,
)
```

## performance
[Back to TOC](#table-of-contents)

`alphalens.performance` contains the core analytics computations used after factor data is prepared.

Essential functions include:
- `factor_weights`: turns factor values into portfolio weights.
- `factor_returns`: computes factor-weighted forward returns.
- `factor_alpha_beta`: estimates alpha and beta from factor returns.
- `factor_information_coefficient` / `mean_information_coefficient`: computes signal-quality statistics.
- `mean_return_by_quantile`, `compute_mean_returns_spread`: quantile return summaries.
- `quantile_turnover`, `factor_rank_autocorrelation`: persistence and turnover diagnostics.
- `factor_cumulative_returns`, `factor_positions`, `create_pyfolio_input`: portfolio simulation outputs and pyfolio-ready data.

Use this module when you need numbers and tabular outputs for performance, risk, and signal stability.

### Dependency-based reading roadmap
[Back to TOC](#table-of-contents)

Read `alphalens.performance` in the order below so each stage builds on prior outputs.

| Stage | Functions to read | What to understand |
| --- | --- | --- |
| 1. Foundations | `factor_weights`, `cumulative_returns`, `positions` | How factor signals become normalized exposures, how simple returns are compounded, and how overlapping allocations become positions. |
| 2. First derived results | `factor_returns`, `factor_information_coefficient`, `common_start_returns` | How weighted returns, IC, and aligned event windows are computed from the foundational primitives. |
| 3. Summaries and simulations | `factor_alpha_beta`, `mean_information_coefficient`, `average_cumulative_return_by_quantile`, `factor_cumulative_returns`, `factor_positions` | How regression/statistical summaries and portfolio simulations build on stage-2 outputs. |
| 4. Combined output | `create_pyfolio_input` | How returns and positions are packaged into pyfolio-ready strategy inputs. |

Read these independent diagnostics after stage 1 whenever needed: `mean_return_by_quantile`, `compute_mean_returns_spread`, `quantile_turnover`, and `factor_rank_autocorrelation`.

The graph below shows direct calls, with arrows pointing from a prerequisite to its caller:

```mermaid
flowchart TD
    Freq["_reindex_to_freq"] --> IC["factor_information_coefficient"]
    IC --> MeanIC["mean_information_coefficient"]
    Freq --> Ret["factor_returns"]
    Weights["factor_weights"] --> Ret
    Ret --> AB["factor_alpha_beta"]
    Ret --> Cum["factor_cumulative_returns"]
    Compound["cumulative_returns"] --> Cum
    Compound --> Events["common_start_returns"]
    Events --> AvgEvents["average_cumulative_return_by_quantile"]
    Compound --> AvgEvents
    Weights --> Holdings["factor_positions"]
    Pos["positions"] --> Holdings
    Cum --> Pyfolio["create_pyfolio_input"]
    Holdings --> Pyfolio
```

### `factor_information_coefficient`
[Back to TOC](#table-of-contents)

**Signature:** `factor_information_coefficient(factor_data: pd.DataFrame, group_adjust: bool = False, by_group: bool = False, ic_type: str = "spearman") -> pd.DataFrame`

Compute the Information Coefficient (IC) between factor values and each forward-return horizon.

**Behavior**

- Computes horizon-wise IC using:
  - Spearman rank correlation (`ic_type="spearman"`, default), or
  - Pearson linear correlation (`ic_type="pearson"`).
- `group_adjust=True`: demeans forward returns within `(date, group)` before IC computation, so that the result reflects factor skill beyond group-level
        effects and ICs across groups can be compared. Defaults to False as forward returns are often residual returns,
        which are already group-neutral.
- `by_group=True`: computes and returns IC separately per group (same formula, different breakout). It does not change the IC computation method; it changes how results are broken out and displayed. Defaults to False unless the factor data has the `group` column.
- Drops missing factor/return pairs per horizon and returns `NaN` for horizons with fewer than two valid pairs or constant inputs.
- Raises `ValueError` for unsupported `ic_type` values.

**Returns**

A `pd.DataFrame` of IC values:
- index by `date` when `by_group=False`;
- index by `(date, group)` when `by_group=True`.

### `factor_weights`
[Back to TOC](#table-of-contents)

**Signature:** `factor_weights(factor_data: pd.DataFrame, demeaned: bool = True, group_adjust: bool = False, equal_weight: bool = False) -> pd.Series`

Compute asset weights from factor values.

**Behavior**

- Factor values are normalized to gross leverage of 1 when exposure is nonzero.
- When `demeaned=True` and `equal_weight=False`, subtracts the mean factor before normalization to create dollar-neutral long-short weights.
- When `equal_weight=True`, uses factor signs instead of magnitudes. With `demeaned=True`, it first subtracts the median, then balances long and short sides before final normalization.
- When `group_adjust=True`, it constructs weights within each date/group, then normalizes again across the full date so active groups contribute equally in gross terms. 

**Purpose of input arguments**

- `demeaned`: center factor values before normalization to target long/short balance.
- `group_adjust`: make group-level gross contributions equal on each date.
- `equal_weight`: use sign-based buckets rather than magnitude-weighted factor values.

**Returns**

A `pd.Series` of weights indexed by `(date, asset)`.

**Worked examples with `group_adjust=False` (all four combinations of `demeaned` and `equal_weight`)**

Assume one date with factors `(A, B, C) = (2.0, 1.0, -1.0)`.

| | `demeaned=False` | `demeaned=True` |
| --- | --- | --- |
| `equal_weight=False` | Normalize raw factors: `(2, 1, -1) / 4`. **Weights: `(0.50, 0.25, -0.25)`**. Long exposure `0.75`, short exposure `0.25`, net exposure `+0.50`. | Subtract mean `2/3`: `(4/3, 1/3, -5/3)`, then divide by gross `10/3`. **Weights: `(0.40, 0.10, -0.50)`**. Long exposure `0.50`, short exposure `0.50`, net exposure `0`. |
| `equal_weight=True` | Take signs: `(+1, +1, -1)`, then normalize by gross `3`. **Weights: `(+1/3, +1/3, -1/3)`**. Long exposure `2/3`, short exposure `1/3`, net exposure `+1/3`. | Subtract median `1`: `(1, 0, -2)`, map to signs `(+1, 0, -1)`, balance sides, then normalize. **Weights: `(0.50, 0, -0.50)`**. Long exposure `0.50`, short exposure `0.50`, net exposure `0`. |

**Worked examples with `group_adjust=True` (all four combinations of `demeaned` and `equal_weight`)**

Assume one date with two groups:
- `G1`: `A=2.0`, `B=1.0`
- `G2`: `C=-1.0`, `D=-2.0`

Within each group, weights are built first; then all assets are rescaled across the date so total gross exposure is `1`.

| | `demeaned=False` | `demeaned=True` |
| --- | --- | --- |
| `equal_weight=False` | First pass: `G1 -> (2/3, 1/3)`, `G2 -> (-1/3, -2/3)`. Second pass date-level rescale by `2`. **Weights: `(A, B, C, D) = (1/3, 1/6, -1/6, -1/3)`**. | First pass (demeaned per group): `G1 -> (+0.5, -0.5)`, `G2 -> (+0.5, -0.5)`. Second pass rescale by `2`. **Weights: `(A, B, C, D) = (+0.25, -0.25, +0.25, -0.25)`**. |
| `equal_weight=True` | First pass signs: `G1 -> (+0.5, +0.5)`, `G2 -> (-0.5, -0.5)`. Second pass rescale by `2`. **Weights: `(A, B, C, D) = (+0.25, +0.25, -0.25, -0.25)`**. | First pass median-demeaned signs: `G1 -> (+0.5, -0.5)`, `G2 -> (+0.5, -0.5)`. Second pass rescale by `2`. **Weights: `(A, B, C, D) = (+0.25, -0.25, +0.25, -0.25)`**. |

### `factor_returns`
[Back to TOC](#table-of-contents)

**Signature:** `factor_returns(factor_data: pd.DataFrame, demeaned: bool = True, group_adjust: bool = False, equal_weight: bool = False, by_asset: bool = False) -> pd.DataFrame`

Compute forward returns for a factor-weighted portfolio.

**How `demeaned`, `group_adjust`, and `equal_weight` are consumed**

`factor_returns()` passes these three inputs directly to `factor_weights()`:

`weights = factor_weights(factor_data, demeaned, group_adjust, equal_weight)`

So they affect `factor_returns` only through weight construction:

- `demeaned`: controls whether factor values are centered before normalization.
- `group_adjust`: controls whether weights are built within each group and then re-normalized across the date.
- `equal_weight`: controls whether sign-based equal weighting is used instead of magnitude weighting.

Once weights are built, `factor_returns()`:

1. selects forward-return columns with `utils.get_forward_returns_columns(...)`;
2. multiplies each asset's forward return by its weight;
3. returns either:
   - per-asset weighted return contributions (`by_asset=True`), or
   - date-level aggregated returns by summing across assets (`by_asset=False`, default).

**Example**

If one date has weights `(A, B, C) = (0.50, -0.25, -0.25)` and `1D` forward returns
`(0.020, -0.010, 0.000)`, then date-level factor return is:

`0.50*0.020 + (-0.25)*(-0.010) + (-0.25)*0.000 = 0.0125` (1.25%).

### `common_start_returns`
[Back to TOC](#table-of-contents)

**Signature:** `common_start_returns(factor: pd.DataFrame, returns: pd.DataFrame, before: int, after: int, cumulative: bool = False, mean_by_date: bool = False, demean_by: Optional[pd.DataFrame] = None) -> pd.DataFrame`

Align return windows around common event dates.

**Behavior**

- For each event date in `factor`, extracts a per-asset window from `returns` spanning `before` rows before and `after` rows after the event.
- If `cumulative=False` (default), first compounds each asset's simple returns via `cumulative_returns`; if `True`, treats input as already cumulative wealth.
- Rebases each window to event time zero with `wealth[t] / wealth[event_date] - 1`.
- If `demean_by` is provided, subtracts the cross-sectional mean path of the `demean_by` universe at each relative time.
- If `mean_by_date=True`, averages assets within each event date before concatenation.
- Skips event dates not present in the `returns` index and truncates windows at data boundaries.

**Returns**

A `pd.DataFrame` indexed by relative event time (`-before` ... `after`, as available), with one column per event/asset path (or per event-date average when `mean_by_date=True`).

**Example**

With `before=1` and `after=2`, each event contributes up to four aligned rows:
`[-1, 0, 1, 2]`, where `0` is the event date.

### `cumulative_returns`
[Back to TOC](#table-of-contents)

**Signature:** `cumulative_returns(returns: pd.Series) -> pd.Series`

Convert simple returns into cumulative returns (wealth index).

This is a thin wrapper around `empyrical.cum_returns()` with `starting_value=1`, so the output starts from a capital base of `1` and compounds each observation in sequence.

For simple returns `r`, wealth at observation `t` is:

`wealth[t] = (1 + r[0]) * (1 + r[1]) * ... * (1 + r[t])`

Example:

| Observation | Simple return | Compounded wealth |
| --- | ---: | ---: |
| 1 | +10% | `1 * 1.10 = 1.10` |
| 2 | -10% | `1.10 * 0.90 = 0.99` |

Returned series values: `[1.10, 0.99]`.

### `positions`
[Back to TOC](#table-of-contents)

**Signature:** `positions(weights: pd.Series, period: Union[pd.Timedelta, str], freq: Optional[pd.DateOffset] = None) -> pd.DataFrame`

Build a time series of portfolio positions from factor weights.

**Behavior**

- Treats each weight observation as active for the specified holding `period`.
- Uses `freq` (or index frequency metadata) as the trading calendar; falls back to `BDay` if missing.
- Includes both trade timestamps and expiry timestamps in the output index.
- Sums active overlapping allocations, then normalizes to gross exposure `1` when nonzero.
- Fills missing timestamps/assets with `0`.

**Input example**

```python
import pandas as pd
from pandas.tseries.offsets import BDay

allocations = pd.DataFrame(
    {"A": [0.50, 0.50], "B": [-0.50, 0.00], "C": [0.00, -0.50]},
    index=pd.DatetimeIndex(["2026-01-05", "2026-01-06"], name="date"),
)
allocations.columns.name = "asset"
weights = allocations.stack()  # MultiIndex: (date, asset)
portfolio = positions(weights, period="2D", freq=BDay())
```

**Output example (illustrative)**

| Timestamp | A | B | C |
| --- | ---: | ---: | ---: |
| 2026-01-05 | +0.50 | -0.50 | 0.00 |
| 2026-01-06 | +0.50 | -0.25 | -0.25 |
| 2026-01-07 | +0.50 | 0.00 | -0.50 |
| 2026-01-08 | 0.00 | 0.00 | 0.00 |

**How overlap creates blending/dilution**

On `2026-01-06`, both Monday and Tuesday allocations are active:

- Monday: `(A, B, C) = (0.50, -0.50, 0.00)`
- Tuesday: `(A, B, C) = (0.50, 0.00, -0.50)`

Raw overlap sum before normalization:

`(1.00, -0.50, -0.50)`

Gross exposure of the raw sum is:

`|1.00| + |−0.50| + |−0.50| = 2.00`

So `positions()` divides by `2.00`, producing:

`(0.50, -0.25, -0.25)`

This is the blending/dilution effect: overlapping vintages are combined first,
then rescaled to gross 1, which dilutes each component's standalone magnitude.

## plotting
[Back to TOC](#table-of-contents)

`alphalens.plotting` provides visualization helpers for outputs from `performance` and cleaned factor data from `utils`.

Essential capabilities include:
- table displays (`plot_returns_table`, `plot_turnover_table`, `plot_information_table`)
- return plots (quantile bars, spread time series, cumulative returns)
- IC plots (time series, histograms, QQ, heatmaps)
- turnover and autocorrelation charts
- event-study visualizations

Use this module when you want publication-ready charts and summary tables for analysis reports.

## tears
[Back to TOC](#table-of-contents)

`alphalens.tears` orchestrates end-to-end tear sheets by combining calculations from `performance` with charts from `plotting`.

Common entry points:
- `create_summary_tear_sheet`
- `create_returns_tear_sheet`
- `create_information_tear_sheet`
- `create_turnover_tear_sheet`
- `create_event_returns_tear_sheet`
- `create_full_tear_sheet`

Use this module when you want a complete, multi-panel diagnostic report from one call.

## utils
[Back to TOC](#table-of-contents)

`alphalens.utils` is the data-preparation and shared-helpers layer that most workflows start with.

Core responsibilities:
- forward return construction (`compute_forward_returns`)
- factor cleaning/alignment (`get_clean_factor`, `get_clean_factor_and_forward_returns`)
- factor bucketing and quantization (`quantize_factor`)
- trading-calendar and timedelta utilities
- shared helpers used across modules (e.g., forward-return column detection and table display)

Use this module first to build correctly formatted `(date, asset)` factor data before running `performance`, `plotting`, or `tears`.

### Dependency-based reading roadmap for utils
[Back to TOC](#table-of-contents)

Read `alphalens.utils` in this order to follow the end-to-end data pipeline.

| Stage | Functions to read | What to understand |
| --- | --- | --- |
| 1. Time/calendar primitives | `timedelta_to_string`, `add_custom_calendar_timedelta`, `make_naive_ts`, `diff_custom_calendar_timedeltas`, `infer_trading_calendar` | How horizons are represented and how calendar-aware offsets/differences are computed. |
| 2. Forward-return construction | `compute_forward_returns` | How price data is transformed into aligned forward-return columns for each `(date, asset)`. |
| 3. Factor bucketing and cleaning | `non_unique_bin_edges_error`, `quantize_factor`, `get_clean_factor` | How factors are binned and merged with returns/group labels, with max-loss checks. |
| 4. End-to-end entry point | `get_clean_factor_and_forward_returns` | How forward-return computation and factor cleaning are orchestrated into one call. |
| 5. Analysis helpers | `get_forward_returns_columns`, `demean_forward_returns`, `rate_of_return`, `std_conversion`, `ic_autocor_adj`, `backshift_returns_series` | Utility transforms used by performance/statistics workflows after cleaning. |

The graph below shows direct calls, with arrows pointing from a prerequisite to its caller:

```mermaid
flowchart TD
    Rethrow["rethrow"] --> NonUnique["non_unique_bin_edges_error"]
    NonUnique --> Quantize["quantize_factor"]
    Quantize --> Clean["get_clean_factor"]
    InferCal["infer_trading_calendar"] --> Compute["compute_forward_returns"]
    DiffCal["diff_custom_calendar_timedeltas"] --> Compute
    ToStr["timedelta_to_string"] --> Compute
    Compute --> CleanAll["get_clean_factor_and_forward_returns"]
    Clean --> CleanAll
    MakeNaive["make_naive_ts"] --> DiffCal
    FwdCols["get_forward_returns_columns"] --> Demean["demean_forward_returns"]
```

### `get_forward_returns_columns`
[Back to TOC](#table-of-contents)

**Signature:** `get_forward_returns_columns(columns: pd.Index, require_exact_day_multiple: bool = False, warn_on_drop: bool = True) -> pd.Index`

Identify forward-return horizon columns from a `pandas.Index` of labels.

**Behavior**

- Matches `Timedelta`-style string labels such as `1D`, `5D`, `30m`, `1h30m`, and `3D12h`.
- With `require_exact_day_multiple=False` (default), keeps any supported combination of `D/h/m/s/ms/us/ns` units.
- With `require_exact_day_multiple=True`, keeps only exact day multiples (for example `1D`, `5D`) and drops intraday/mixed labels (for example `30m`, `3D12h`).
- If `warn_on_drop=True`, emits a warning the first time non-day-multiple labels are dropped in exact-day mode.

**Example**

Input columns:
`Index(["factor", "1D", "5D", "3D12h", "30m", "group"])`

- default mode -> `Index(["1D", "5D", "3D12h", "30m"])`
- exact-day mode -> `Index(["1D", "5D"])`
