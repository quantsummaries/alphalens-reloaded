# Alphalens Reloaded User Guide

This guide covers the essentials of the core analysis modules in `src/alphalens/*.py` and how they fit together in a typical factor-research workflow.
Code repository: https://github.com/quantsummaries/alphalens-reloaded

## Table of contents

- [Data model](#data-model)
- [performance.py](#performancepy)
  - [Dependency-based reading roadmap](#dependency-based-reading-roadmap)
  - [Functional categorization of documented functions](#functional-categorization-of-documented-functions)
  - [`factor_information_coefficient`](#factor_information_coefficient)
  - [`mean_information_coefficient`](#mean_information_coefficient)
  - [`mean_return_by_quantile`](#mean_return_by_quantile)
  - [`compute_mean_returns_spread`](#compute_mean_returns_spread)
  - [`quantile_turnover`](#quantile_turnover)
  - [`factor_rank_autocorrelation`](#factor_rank_autocorrelation)
  - [`factor_weights`](#factor_weights)
  - [`factor_returns`](#factor_returns)
  - [`factor_alpha_beta`](#factor_alpha_beta)
  - [`common_start_returns`](#common_start_returns)
  - [`average_cumulative_return_by_quantile`](#average_cumulative_return_by_quantile)
  - [`factor_cumulative_returns`](#factor_cumulative_returns)
  - [`factor_positions`](#factor_positions)
  - [`create_pyfolio_input`](#create_pyfolio_input)
  - [`cumulative_returns`](#cumulative_returns)
  - [`positions`](#positions)
- [plotting.py](#plottingpy)
  - [Dependency-based reading roadmap for plotting](#dependency-based-reading-roadmap-for-plotting)
  - [`plot_information_table`](#plot_information_table)
- [tears.py](#tearspy)
  - [Dependency-based reading roadmap for tears](#dependency-based-reading-roadmap-for-tears)
  - [Functional categorization of documented functions](#functional-categorization-of-documented-functions-1)
  - [`create_summary_tear_sheet`](#create_summary_tear_sheet)
  - [`create_returns_tear_sheet`](#create_returns_tear_sheet)
  - [`create_information_tear_sheet`](#create_information_tear_sheet)
  - [`create_turnover_tear_sheet`](#create_turnover_tear_sheet)
  - [`create_full_tear_sheet`](#create_full_tear_sheet)
  - [`create_event_returns_tear_sheet`](#create_event_returns_tear_sheet)
  - [`create_event_study_tear_sheet`](#create_event_study_tear_sheet)
- [utils.py](#utilspy)
  - [Dependency-based reading roadmap for utils](#dependency-based-reading-roadmap-for-utils)
  - [`get_forward_returns_columns`](#get_forward_returns_columns)
  - [`demean_forward_returns`](#demean_forward_returns)
- [wrapper.py](#wrapperpy)
  - [Dependency-based reading roadmap for wrapper](#dependency-based-reading-roadmap-for-wrapper)
  - [`factor_data_to_port_rets`](#factor_data_to_port_rets)
  - [`return_analysis_wrapper`](#return_analysis_wrapper)
  - [`information_analysis_wrapper`](#information_analysis_wrapper)
  - [`turnover_analysis_wrapper`](#turnover_analysis_wrapper)
  - [`full_tear_sheet_wrapper`](#full_tear_sheet_wrapper)
- [Appendix: Summary of flags](#appendix-summary-of-flags)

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

## performance.py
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

### Functional categorization of documented functions
[Back to TOC](#table-of-contents)

The documented `performance` functions can be grouped by analytical purpose:

- **Signal quality (IC):** `factor_information_coefficient`, `mean_information_coefficient`
- **Quantile return summaries:** `mean_return_by_quantile`, `compute_mean_returns_spread`
- **Portfolio construction + returns engine:** `factor_weights`, `factor_returns`, `factor_alpha_beta`
- **Event-study analytics:** `common_start_returns`, `average_cumulative_return_by_quantile`
- **Portfolio path simulation:** `factor_cumulative_returns`, `factor_positions`, `create_pyfolio_input`
- **Compounding/holdings primitives:** `cumulative_returns`, `positions`
- **Persistence/turnover diagnostics:** `quantile_turnover`, `factor_rank_autocorrelation`

Typical workflows: evaluate signal quality, build weights/returns, summarize skill and spreads, simulate paths/positions, then evaluate persistence.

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

**Example output**

When `by_group=False`, output may look like:

| date | 1D | 5D |
| --- | ---: | ---: |
| 2026-01-02 | 0.12 | 0.08 |
| 2026-01-03 | -0.05 | 0.02 |
| 2026-01-06 | 0.09 | 0.11 |

When `by_group=True`, the index becomes `(date, group)` with the same horizon columns.

### `mean_information_coefficient`
[Back to TOC](#table-of-contents)

**Signature:** `mean_information_coefficient(factor_data: pd.DataFrame, group_adjust: bool = False, by_group: bool = False, by_time: Optional[str] = None, ic_type: Literal["spearman", "pearson"] = "spearman") -> Union[pd.DataFrame, pd.Series]`

Compute mean IC values over the full sample or by time/group aggregations.

**How `group_adjust` and `by_group` are consumed**

`mean_information_coefficient()` first calls:

`factor_information_coefficient(factor_data, group_adjust, by_group, ic_type=...)`

So both flags are consumed in the IC-construction step:

- `group_adjust=True` makes IC use group-demeaned forward returns.
- `by_group=True` makes IC get computed separately per group (date/group index).

After IC is built, `mean_information_coefficient()` only performs averaging:

- if `by_time is None` and `by_group=False`: returns full-sample mean by horizon (`pd.Series`);
- otherwise: groups by requested time buckets (`pd.Grouper(freq=by_time)`) and/or `group`, then returns means (`pd.DataFrame`).

**Returns**

- `pd.Series` when no grouping is requested.
- `pd.DataFrame` when `by_time` and/or `by_group` grouping is requested.

**Returned index shape**

- `by_time=None`, `by_group=False` -> `pd.Series` indexed by forward-return horizons (for example `1D`, `5D`).
- `by_time` set, `by_group=False` -> `pd.DataFrame` indexed by time buckets.
- `by_time=None`, `by_group=True` -> `pd.DataFrame` indexed by `group`.
- `by_time` set, `by_group=True` -> `pd.DataFrame` indexed by `(time_bucket, group)`.

### `mean_return_by_quantile`
[Back to TOC](#table-of-contents)

**Signature:** `mean_return_by_quantile(factor_data: pd.DataFrame, by_date: bool = False, by_group: bool = False, demeaned: bool = True, group_adjust: bool = False) -> Tuple[pd.DataFrame, pd.DataFrame]`

Compute mean forward returns by factor quantile, with optional date/group breakouts and standard errors.

It computes, for each date/horizon/quantile bucket, the cross-sectional arithmetic mean of forward returns of assets in that bucket—so effectively equal weight per asset within the bucket.
- If demeaned=True (and group_adjust=False), it first subtracts the date-level universe mean return, then averages within each quantile.
- If group_adjust=True, it first subtracts the (date, group) mean return, then averages within each quantile (and group if by_group=True).
So: bucket mean of (optionally demeaned) asset forward returns, equal-weighted by count, not factor-weighted.

**How `by_group`, `demeaned`, and `group_adjust` are used**

- `group_adjust=True`: forward returns are demeaned within `(date, group)` using `utils.demean_forward_returns(...)`. This path takes precedence over `demeaned`.
- `demeaned=True` (and `group_adjust=False`): forward returns are demeaned across the full date universe before quantile aggregation (long-short style centering).
- `by_group=True`: adds `group` to the grouping keys, so quantile statistics are computed separately per group. Requires a `group` column.

Aggregation flow:
1. Build grouped stats (`mean`, `std`, `count`) by `factor_quantile` and `date` (plus `group` when `by_group=True`).
2. If `by_date=False`, collapse date-level means into full-sample quantile means (and per-group means when requested).
3. Compute standard errors as `std / sqrt(count)` on the active aggregation level.

**Returns**

- `mean_ret`: `pd.DataFrame` of mean forward returns by quantile (and optionally date/group).
- `std_error_ret`: `pd.DataFrame` of corresponding standard errors, aligned to `mean_ret`.

**Example output**

Example `mean_ret` (index: `factor_quantile`, columns: horizons):

| factor_quantile | 1D | 5D |
| ---: | ---: | ---: |
| 1 | -0.0012 | -0.0048 |
| 2 | 0.0004 | 0.0019 |
| 3 | 0.0011 | 0.0052 |

Example `std_error_ret` (same index/columns):

| factor_quantile | 1D | 5D |
| ---: | ---: | ---: |
| 1 | 0.0003 | 0.0011 |
| 2 | 0.0002 | 0.0009 |
| 3 | 0.0003 | 0.0012 |

### `compute_mean_returns_spread`
[Back to TOC](#table-of-contents)

**Signature:** `compute_mean_returns_spread(mean_returns: pd.DataFrame, upper_quant: int, lower_quant: int, std_err: Optional[pd.DataFrame] = None) -> Tuple[pd.DataFrame, Optional[pd.DataFrame]]`

Compute the long-short return spread between two quantiles (upper minus lower).

**Behavior**

- Selects `upper_quant` and `lower_quant` slices from `mean_returns` at index level `factor_quantile`.
- Computes `upper - lower` for each forward-return horizon.
- Divides the spread by `2.0` to report returns at **100% gross leverage** (50% long, 50% short).
- If `std_err` is provided, computes joint spread standard error as:
  `sqrt(std_upper^2 + std_lower^2) / 2`.

**Returns**

- `mean_return_difference`: `pd.DataFrame` of period-wise spread returns.
- `joint_std_err`: `pd.DataFrame` of spread standard errors, or `None` when `std_err` is not provided.

**Example (input and output)**

Input `mean_returns` (MultiIndex: `date`, `factor_quantile`):

| date | factor_quantile | 1D |
| --- | ---: | ---: |
| 2020-01-02 | 1 | 0.01 |
| 2020-01-02 | 2 | 0.03 |
| 2020-01-03 | 1 | 0.02 |
| 2020-01-03 | 2 | 0.04 |

Input `std_err`:

| date | factor_quantile | 1D |
| --- | ---: | ---: |
| 2020-01-02 | 1 | 0.002 |
| 2020-01-02 | 2 | 0.004 |
| 2020-01-03 | 1 | 0.002 |
| 2020-01-03 | 2 | 0.004 |

Call:
`compute_mean_returns_spread(mean_returns, upper_quant=2, lower_quant=1, std_err=std_err)`

Output `mean_return_difference`:

| date | 1D |
| --- | ---: |
| 2020-01-02 | 0.01 |
| 2020-01-03 | 0.01 |

Output `joint_std_err`:

| date | 1D |
| --- | ---: |
| 2020-01-02 | 0.002236... |
| 2020-01-03 | 0.002236... |

If called without `std_err`:
`compute_mean_returns_spread(mean_returns, upper_quant=2, lower_quant=1)`

Then output is:
- `mean_return_difference`: same table as above
- `joint_std_err`: `None`

### `quantile_turnover`
[Back to TOC](#table-of-contents)

**Signature:** `quantile_turnover(quantile_factor: pd.Series, quantile: int, period: int = 1) -> pd.Series`

Measure how much membership changes for a given quantile across time.

**Behavior**

- Builds the asset set in the requested `quantile` for each date.
- Compares each date’s set to the set `period` steps earlier.
- Computes turnover as:
  `len(current - previous) / len(current)` when both sets are valid and current is non-empty.
- Returns `NaN` for empty current sets or missing/invalid comparisons.
- Preserves date frequency metadata when available.

**Returns**

A `pd.Series` indexed by date with turnover values for the requested quantile.

### `factor_rank_autocorrelation`
[Back to TOC](#table-of-contents)

**Signature:** `factor_rank_autocorrelation(factor_data: pd.DataFrame, period: int = 1) -> pd.Series`

Compute time-series autocorrelation of cross-sectional factor **ranks**.

**Behavior**

- For each date, ranks assets by `factor`.
- Pivots to a date-by-asset rank matrix.
- Shifts ranks by `period` and computes row-wise correlation with the unshifted ranks.
- Using ranks (instead of raw values) makes the metric less sensitive to level shifts and better aligned with turnover/persistence interpretation.
- Preserves date frequency metadata when available.

**Returns**

A `pd.Series` indexed by date containing rank autocorrelation at the specified lag.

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
4. uses an index that depends on `by_asset`:
   - `by_asset=True`: keeps the original `(date, asset)` MultiIndex;
   - `by_asset=False`: returns a date-only `DatetimeIndex`.

**Example**

If one date has weights `(A, B, C) = (0.50, -0.25, -0.25)` and `1D` forward returns
`(0.020, -0.010, 0.000)`, then date-level factor return is:

`0.50*0.020 + (-0.25)*(-0.010) + (-0.25)*0.000 = 0.0125` (1.25%).

### `factor_alpha_beta`
[Back to TOC](#table-of-contents)

**Signature:** `factor_alpha_beta(factor_data: pd.DataFrame, returns: Optional[Union[pd.DataFrame, pd.Series]] = None, demeaned: bool = True, group_adjust: bool = False, equal_weight: bool = False, periods_per_year: Optional[Union[float, Mapping[str, float]]] = None) -> pd.DataFrame`

Estimate alpha and beta for a factor portfolio using OLS regression.

**Behavior**

- Regresses period-wise portfolio returns on an intercept and the universe-mean return for each horizon.
- Regression equation (per horizon):
  `R_portfolio[t] = alpha + beta * R_universe[t] + error[t]`
- If `returns` is omitted, computes it internally with `factor_returns(...)` using `demeaned`, `group_adjust`, and `equal_weight`.
- The flags are consumed exactly through that internal call:
  - `demeaned` controls whether factor values are centered before weight normalization.
  - `group_adjust` controls whether weights are built group-neutrally.
  - `equal_weight` controls sign-based equal weighting vs magnitude weighting.
- If `returns` is provided, the function uses those returns directly; these three flags do not change the regression inputs in that case.
- If `returns` is provided, uses it directly (and validates horizon naming for `Series` inputs).
- Fits each horizon independently using finite aligned observations only.
- Annualizes the fitted intercept (`alpha`) and keeps `beta` in per-period units.
- `periods_per_year` overrides annualization for alpha only (not beta or t-stats).

**Returns**

A `pd.DataFrame` with rows:
- `Ann. alpha`
- `t-stat(alpha)`
- `beta`
- `t-stat(beta)`

and forward-return horizons as columns.

**Interpretation**

- `Ann. alpha` is the annualized regression intercept, not a direct CAGR of realized returns.
- `beta` is sensitivity of portfolio returns to the universe-mean benchmark returns.
- T-statistics are conventional OLS t-stats (non-Newey-West, non-annualized).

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

### `average_cumulative_return_by_quantile`
[Back to TOC](#table-of-contents)

**Signature:** `average_cumulative_return_by_quantile(factor_data: pd.DataFrame, returns: pd.DataFrame, periods_before: int = 10, periods_after: int = 15, demeaned: bool = True, group_adjust: bool = False, by_group: bool = False, cumulative: bool = False) -> pd.DataFrame`

Compute event-window cumulative return paths by quantile, then summarize them as mean and standard deviation.

**Behavior**

- Builds event-aligned windows using `common_start_returns(...)`.
- If `cumulative=False` (default), first compounds simple returns into wealth; if `True`, treats input as already cumulative wealth.
- Rebases each event window to zero at event time before aggregation.
- Aggregates by quantile into `mean` and `std` paths over relative event time.
- Supports demeaning:
  - `demeaned=True`: demean against the full-universe quantile set.
  - `group_adjust=True`: demean within each group (group-neutral event paths).
- `by_group=True` computes separate quantile summaries per group.

**Returns**

A `pd.DataFrame` with quantile/statistic indexing (and an added `group` level when `by_group=True`) and columns for relative event-time offsets from `-periods_before` to `periods_after`.

### `factor_cumulative_returns`
[Back to TOC](#table-of-contents)

**Signature:** `factor_cumulative_returns(factor_data: pd.DataFrame, period: str, long_short: bool = True, group_neutral: bool = False, equal_weight: bool = False, quantiles: Optional[Sequence[int]] = None, groups: Optional[Sequence[str]] = None) -> pd.Series`

Simulate a factor portfolio and return its cumulative return path for one forward-return horizon.

**How `long_short`, `group_neutral`, and `equal_weight` are used**

`factor_cumulative_returns()` filters `factor_data` to the selected `period` (and optional `quantiles`/`groups`), then computes period returns by calling:

`factor_returns(portfolio_data, long_short, group_neutral, equal_weight)`

So these three flags are consumed entirely through portfolio weight construction inside `factor_returns()`/`factor_weights()`:

- `long_short=True`: build a dollar-neutral long/short portfolio (`demeaned=True` path).
- `group_neutral=True`: build group-neutral weights by normalizing within groups before date-level normalization.
- `equal_weight=True`: use sign-based equal weighting rather than magnitude-weighting by factor value.

After that, the function takes the selected horizon return series (`returns[period]`) and compounds it via `cumulative_returns(...)`.

**Returns**

A `pd.Series` indexed by date containing compounded wealth/return levels for the selected horizon.

### `factor_positions`
[Back to TOC](#table-of-contents)

**Signature:** `factor_positions(factor_data: pd.DataFrame, period: str, long_short: bool = True, group_neutral: bool = False, equal_weight: bool = False, quantiles: Optional[Sequence[int]] = None, groups: Optional[Sequence[str]] = None) -> pd.DataFrame`

Simulate portfolio holdings from factor data and return time-indexed asset positions.

**Behavior**

- Validates that `period` exists in forward-return columns, then keeps only that horizon plus non-return fields.
- Optionally filters to selected `quantiles` and/or `groups`.
- Builds weights through:
  `factor_weights(portfolio_data, long_short, group_neutral, equal_weight)`.
- Converts those weights into time-series holdings with:
  `positions(weights, period, freq=portfolio_data.index.levels[0].freq)`.

**How flags are used**

- `long_short=True`: uses demeaned weighting to target a dollar-neutral long/short book.
- `group_neutral=True`: enforces group-balanced exposure by constructing weights group-neutrally.
- `equal_weight=True`: uses sign/equal-weight construction rather than magnitude-weighting by factor value.

**Returns**

A `pd.DataFrame` indexed by timestamps with assets as columns (position weights through time).

### `create_pyfolio_input`
[Back to TOC](#table-of-contents)

**Signature:** `create_pyfolio_input(factor_data: pd.DataFrame, period: str, capital: Optional[Real] = None, long_short: bool = True, group_neutral: bool = False, equal_weight: bool = False, quantiles: Optional[Sequence[int]] = None, groups: Optional[Sequence[str]] = None, benchmark_period: str = "1D") -> Tuple[pd.Series, pd.DataFrame, Optional[pd.Series]]`

Build pyfolio-ready strategy outputs from factor data: daily returns, daily positions, and an optional benchmark series.

**Behavior**

- Calls `factor_cumulative_returns(...)`, then resamples to daily frequency and differences to simple daily returns.
- Calls `factor_positions(...)`, resamples to daily frequency, normalizes gross exposure, and adds a `cash` column.
- If `capital` is provided, converts percentage positions to dollar notional amounts.
- If `benchmark_period` exists in forward-return columns, builds a long-only equal-weight benchmark from absolute factor values; otherwise benchmark is `None`.

**How flags are consumed**

`long_short`, `group_neutral`, and `equal_weight` are passed through to both internal simulations:
- `factor_cumulative_returns(..., long_short, group_neutral, equal_weight, ...)`
- `factor_positions(..., long_short, group_neutral, equal_weight, ...)`

So they control portfolio construction consistently for both the return path and holdings path.

**Returns**

`(returns, positions, benchmark)` where:
- `returns`: `pd.Series` of daily strategy simple returns.
- `positions`: `pd.DataFrame` of daily asset allocations plus `cash`.
- `benchmark`: optional `pd.Series` of daily benchmark returns.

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

## plotting.py
[Back to TOC](#table-of-contents)

`alphalens.plotting` provides visualization helpers for outputs from `performance` and cleaned factor data from `utils`.

Essential capabilities include:
- table displays (`plot_returns_table`, `plot_turnover_table`, `plot_information_table`)
- return plots (quantile bars, spread time series, cumulative returns)
- IC plots (time series, histograms, QQ, heatmaps)
- turnover and autocorrelation charts
- event-study visualizations

Use this module when you want publication-ready charts and summary tables for analysis reports.

### Dependency-based reading roadmap for plotting
[Back to TOC](#table-of-contents)

Read `alphalens.plotting` from shared display/context helpers to specialized chart families.

| Stage | Functions to read | What to understand |
| --- | --- | --- |
| 1. Styling and wrappers | `customize`, `plotting_context`, `axes_style` | How plotting context/style is injected around downstream plotting calls. |
| 2. Shared table helper | `_plot_summary_table` | Common table rendering used by higher-level summary-table APIs. |
| 3. Summary tables | `plot_returns_table`, `plot_turnover_table`, `plot_information_table`, `plot_quantile_statistics_table` | How analysis outputs are converted to compact summary tables. |
| 4. IC diagnostics | `plot_ic_ts`, `plot_ic_hist`, `plot_ic_qq`, `plot_monthly_ic_heatmap`, `plot_ic_by_group` | Information-coefficient visualization pipeline (time series, distribution, QQ, heatmap, group split). |
| 5. Returns and turnover visuals | `plot_quantile_returns_bar`, `plot_quantile_returns_violin`, `plot_mean_quantile_returns_spread_time_series`, `plot_cumulative_returns`, `plot_cumulative_returns_by_quantile`, `plot_factor_rank_auto_correlation`, `plot_top_bottom_quantile_turnover` | Core return-path and persistence visual diagnostics. |
| 6. Event and distribution views | `plot_quantile_average_cumulative_return`, `plot_events_distribution` | Event-window and distribution-oriented visualizations used by event tear sheets. |

The graph below shows key direct calls inside `plotting.py`:

```mermaid
flowchart TD
    Ctx["plotting_context"] --> Customize["customize"]
    Style["axes_style"] --> Customize

    SummaryHelper["_plot_summary_table"] --> ReturnsTbl["plot_returns_table"]
    SummaryHelper --> TurnoverTbl["plot_turnover_table"]

    SpreadTS["plot_mean_quantile_returns_spread_time_series"] --> SpreadTS
    InfoTbl["plot_information_table"] --> InfoTbl
```

### `plot_information_table`
[Back to TOC](#table-of-contents)

**Signature:** `plot_information_table(ic_data, return_df=False, tables_as_figures=True, ic_type="spearman", lag=5)`

Summarizes IC diagnostics by forward-return horizon and optionally renders the summary as a table figure.

**Behavior**

- Computes per-horizon statistics from `ic_data`:
  - mean, standard deviation, ICIR (`mean/std`),
  - one-sample t-stat and p-value vs 0,
  - skew and kurtosis.
- Appends Ljung-Box and Newey-West diagnostics from `utils.ic_autocor_adj(ic_data, lag=lag)`.
- If `return_df=True`, returns the summary `DataFrame` without rendering.
- If `return_df=False`, it still returns the summary `DataFrame` and additionally:
  - renders a Matplotlib summary table when `tables_as_figures=True`, or
  - prints a text table when `tables_as_figures=False`.
- If `ic_data` is indexed by `(date, group)`, computes summaries per group and returns a concatenated result indexed by `(group, horizon)`.

**Example input (`ic_data`)**

| date | 1D | 5D |
| --- | ---: | ---: |
| 2026-01-02 | 0.12 | 0.08 |
| 2026-01-03 | -0.05 | 0.02 |
| 2026-01-06 | 0.09 | 0.11 |
| 2026-01-07 | 0.01 | -0.03 |
| 2026-01-08 | 0.04 | 0.06 |

**Example output (`return_df=True`)**

| horizon | IC Mean (spearman) | IC Std. | Risk-Adjusted IC (ICIR) | t-stat(IC) | p-value(IC) | IC Skew | IC Kurtosis | lag5_autocorr | lb_pvalue | nw_tstat | nw_pvalue |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1D | 0.042 | 0.067 | 0.627 | 1.40 | 0.235 | -0.31 | -1.12 | 0.084 | 0.744 | 1.31 | 0.262 |
| 5D | 0.048 | 0.052 | 0.923 | 2.06 | 0.109 | -0.44 | -0.96 | 0.118 | 0.651 | 1.92 | 0.127 |

## tears.py
[Back to TOC](#table-of-contents)

`alphalens.tears` orchestrates end-to-end tear sheets by combining calculations from `performance` with charts from `plotting`.

Common entry points:
- `create_summary_tear_sheet`
- `create_returns_tear_sheet`
- `create_information_tear_sheet`
- `create_turnover_tear_sheet`
- `create_event_returns_tear_sheet`
- `create_event_study_tear_sheet`
- `create_full_tear_sheet`

Use this module when you want a complete, multi-panel diagnostic report from one call.

### Dependency-based reading roadmap for tears
[Back to TOC](#table-of-contents)

Read `alphalens.tears` in this order to follow composition from helpers to full reports.

| Stage | Functions to read | What to understand |
| --- | --- | --- |
| 1. Internal helpers | `_resolve_turnover_lags`, `_maybe_show` | How turnover lags are inferred from factor horizons and how rendering/show behavior is finalized. |
| 2. Component tear sheets | `create_summary_tear_sheet`, `create_returns_tear_sheet`, `create_information_tear_sheet`, `create_turnover_tear_sheet`, `create_event_returns_tear_sheet` | How each report computes metrics via `performance` and renders visuals/tables via `plotting`. |
| 3. Orchestration entry points | `create_full_tear_sheet`, `create_event_study_tear_sheet` | How multi-panel workflows are composed by chaining component tear sheets and shared plotting primitives. |

The graph below shows key direct calls (internal orchestration + primary module dependencies):

```mermaid
flowchart TD
    Resolve["_resolve_turnover_lags"] --> Summary["create_summary_tear_sheet"]
    Resolve --> Turnover["create_turnover_tear_sheet"]
    Resolve --> Full["create_full_tear_sheet"]

    Returns["create_returns_tear_sheet"] --> Full
    Info["create_information_tear_sheet"] --> Full
    Turnover --> Full

    EventReturns["create_event_returns_tear_sheet"] --> EventStudy["create_event_study_tear_sheet"]

    MaybeShow["_maybe_show"] --> Summary
    MaybeShow --> Returns
    MaybeShow --> Info
    MaybeShow --> Turnover
    MaybeShow --> EventReturns
    MaybeShow --> EventStudy

```

### Functional categorization of documented functions
[Back to TOC](#table-of-contents)

The documented `tears` functions can be grouped by report intent:

- **Compact all-in-one diagnostics:** `create_summary_tear_sheet`
- **Returns analysis:** `create_returns_tear_sheet`
- **Information-coefficient analysis:** `create_information_tear_sheet`
- **Turnover/persistence analysis:** `create_turnover_tear_sheet`
- **Event-window return analysis:** `create_event_returns_tear_sheet`
- **Event-study orchestration:** `create_event_study_tear_sheet`
- **Full orchestration entry point:** `create_full_tear_sheet`

Typical usage is either:
- call `create_full_tear_sheet` for a broad baseline report, then drill down with specialized tear sheets, or
- call only the specialized tear sheet(s) that match the research question (returns, IC, turnover, or event-study behavior).

### `create_summary_tear_sheet`
[Back to TOC](#table-of-contents)

**Signature:** `create_summary_tear_sheet(factor_data: pd.DataFrame, long_short: bool = True, group_neutral: bool = False, tables_as_figures: bool = True, periods_per_year: Optional[Union[float, Mapping[str, float]]] = None, turnover_lags: Optional[Sequence[int]] = None) -> None`

Create a compact tear sheet that combines returns, information, and turnover diagnostics.

**Performance-module functions called**

- `mean_return_by_quantile(...)` (twice: full-sample and by-date variants)
- `factor_alpha_beta(...)`
- `compute_mean_returns_spread(...)`
- `factor_information_coefficient(...)`
- `quantile_turnover(...)`
- `factor_rank_autocorrelation(...)`

**How `long_short` and `group_neutral` are used**

- In returns analysis, both flags are passed to quantile-return and alpha/beta computations:
  - `mean_return_by_quantile(..., demeaned=long_short, group_adjust=group_neutral)`
  - `factor_alpha_beta(..., demeaned=long_short, group_adjust=group_neutral, ...)`
- In information analysis:
  - `factor_information_coefficient(..., group_adjust=group_neutral)`
- `long_short=True` makes return analytics long-short/demeaned.
- `group_neutral=True` applies group-level forward-return demeaning/group-neutral construction where those downstream functions support it.
- Turnover diagnostics (`quantile_turnover`, `factor_rank_autocorrelation`) do not take these flags directly; they operate on `factor_data` and resolved turnover lags.

**Output behavior**

The function renders summary tables/plots (and does not return computed tables as a value).

### `create_returns_tear_sheet`
[Back to TOC](#table-of-contents)

**Signature:** `create_returns_tear_sheet(factor_data: pd.DataFrame, long_short: bool = True, group_neutral: bool = False, by_group: bool = False, tables_as_figures: bool = True, save_file: Optional[str] = None, periods_per_year: Optional[Union[float, Mapping[str, float]]] = None, equal_weight: bool = False) -> pd.DataFrame`

Create a returns-focused tear sheet and return the summary returns table.

**Performance-module functions called**

- `factor_returns(...)`
- `mean_return_by_quantile(...)` (base path and optional `by_group=True` path)
- `factor_alpha_beta(...)`
- `compute_mean_returns_spread(...)`

**How flags are used**

- `long_short`:
  - Passed to `factor_returns(..., demeaned=long_short, ...)`.
  - Passed to quantile-return summaries via `mean_return_by_quantile(..., demeaned=long_short, ...)`.
  - Passed to `factor_alpha_beta(..., demeaned=long_short, ...)`.
  - Also affects cumulative-return plot titles (Long/Short label).
- `group_neutral`:
  - Passed as `group_adjust=group_neutral` to `factor_returns`, `mean_return_by_quantile`, and `factor_alpha_beta`.
  - Also affects cumulative-return plot titles (Group Neutral label).
- `by_group`:
  - When `True`, triggers an additional grouped analysis branch:
    `mean_return_by_quantile(..., by_group=True, ...)` and group-split quantile return bar plots.
  - When `False`, only pooled (all-assets) plots/tables are produced.
- `equal_weight`:
  - Passed to `factor_returns(..., equal_weight=equal_weight)`, which changes portfolio return construction for cumulative-return charts.
  - Does **not** change quantile summary computations in this function (`mean_return_by_quantile` does not receive `equal_weight`).
  - Also affects cumulative-return plot titles (Equal Weighted vs Factor Weighted).

**Returns**

Returns the `pd.DataFrame` summary produced by `plot_returns_table(...)` (alpha/beta and quantile spread summary rows).

### `create_information_tear_sheet`
[Back to TOC](#table-of-contents)

**Signature:** `create_information_tear_sheet(factor_data: pd.DataFrame, group_neutral: bool = False, by_group: bool = False, tables_as_figures: bool = True, save_file: Optional[str] = None, lag: int = 6) -> Dict[str, pd.DataFrame]`

Create an information-analysis tear sheet (Spearman and Pearson IC diagnostics) and return per-method summary tables.

**Performance-module functions called**

- `factor_information_coefficient(...)`
- `mean_information_coefficient(...)`

**How `group_neutral` and `by_group` are used**

- `group_neutral` is passed as group demeaning/group adjustment to IC computations:
  - `factor_information_coefficient(..., group_adjust=group_neutral, ...)`
  - `mean_information_coefficient(..., group_adjust=group_neutral, ...)`
- `by_group` controls whether IC is first computed separately by group:
  - `factor_information_coefficient(..., by_group=by_group, ...)`
  - When `by_group=True`, the function additionally recomputes pooled (date-only) IC for time-series/histogram/QQ plots, because those plots require one IC series per date.
    Concretely, grouped IC has a `(date, group)` index, while these plots expect IC indexed by `date` only.
  - When `by_group=True`, group-wise mean IC is computed with:
    `mean_information_coefficient(..., by_group=True, ...)` and visualized by group.
  - When `by_group=False`, monthly IC heatmaps are computed with:
    `mean_information_coefficient(..., by_group=False, by_time="ME", ...)`.

**Returns**

Returns a dictionary with keys `spearman` and `pearson`, each mapped to the `pd.DataFrame` summary returned by `plot_information_table(...)`.

### `create_turnover_tear_sheet`
[Back to TOC](#table-of-contents)

**Signature:** `create_turnover_tear_sheet(factor_data: pd.DataFrame, turnover_periods: Optional[Sequence[str]] = None, tables_as_figures: bool = True, save_file: Optional[str] = None, turnover_period_labels: Optional[Mapping[int, str]] = None, turnover_lags: Optional[Sequence[int]] = None) -> Tuple[pd.DataFrame, pd.DataFrame]`

Create a turnover-analysis tear sheet and return turnover/autocorrelation summary tables.

**Performance-module functions called**

- `quantile_turnover(...)`
- `factor_rank_autocorrelation(...)`

**Behavior summary**

- Resolves observation lags from `turnover_lags` or legacy `turnover_periods` via `_resolve_turnover_lags(...)`.
- Computes quantile membership turnover for each resolved lag using `quantile_turnover`.
- Computes factor rank autocorrelation for each lag using `factor_rank_autocorrelation` (when lags are present).
- Renders turnover tables and lag-specific turnover/autocorrelation plots.

**Returns**

Returns `(turnover_table, auto_corr)` from `plot_turnover_table(...)`, both as `pd.DataFrame`.

### `create_full_tear_sheet`
[Back to TOC](#table-of-contents)

**Signature:** `create_full_tear_sheet(factor_data: pd.DataFrame, long_short: bool = True, group_neutral: bool = False, by_group: bool = False, tables_as_figures: bool = True, periods_per_year: Optional[Union[float, Mapping[str, float]]] = None, turnover_lags: Optional[Sequence[int]] = None) -> None`

Create the full tear sheet by orchestrating the main component tear sheets.

**Functions from `tears.py` called**

- `_resolve_turnover_lags(...)`
- `create_returns_tear_sheet(...)`
- `create_information_tear_sheet(...)`
- `create_turnover_tear_sheet(...)`

It also renders the quantile statistics table via `plotting.plot_quantile_statistics_table(...)` before dispatching to component tear sheets.

**How `long_short`, `group_neutral`, and `by_group` are used**

- `long_short`:
  - forwarded to `create_returns_tear_sheet(...)`;
  - controls long-short/demeaning behavior only in the returns-analysis branch.
- `group_neutral`:
  - forwarded to `create_returns_tear_sheet(...)` and `create_information_tear_sheet(...)`;
  - affects group-neutral return handling in returns analytics and group-adjusted IC handling in information analytics.
- `by_group`:
  - forwarded to `create_returns_tear_sheet(...)` and `create_information_tear_sheet(...)`;
  - enables grouped breakout plots/tables in those branches.
- none of these three flags are passed to `create_turnover_tear_sheet(...)`; turnover diagnostics are controlled by resolved `turnover_lags`.

**Other parameter flow**

- `periods_per_year` is forwarded to `create_returns_tear_sheet(...)` for alpha annualization override handling.
- `turnover_lags` is normalized by `_resolve_turnover_lags(...)` and then passed to `create_turnover_tear_sheet(...)`.
- `tables_as_figures` is forwarded to all component tear sheets.

**Returns**

Renders plots/tables and returns `None`.

### `create_event_returns_tear_sheet`
[Back to TOC](#table-of-contents)

**Signature:** `create_event_returns_tear_sheet(factor_data: pd.DataFrame, returns: pd.DataFrame, avgretplot: Tuple[int, int] = (5, 15), long_short: bool = True, group_neutral: bool = False, std_bar: bool = True, by_group: bool = False) -> None`

Create an event-window tear sheet for average cumulative returns around factor timestamps.

**Performance-module functions called**

- `average_cumulative_return_by_quantile(...)` (base path and optional `by_group=True` path)

**How flags are used**

- `long_short`:
  - Passed as `demeaned=long_short` to `average_cumulative_return_by_quantile(...)`.
  - `True` uses long-short style demeaning when building event-window return paths.
- `group_neutral`:
  - Passed as `group_adjust=group_neutral` to `average_cumulative_return_by_quantile(...)`.
  - `True` applies group-level demeaning/group-neutral adjustment in event-window aggregation.
- `by_group`:
  - When `False`, renders aggregate quantile average cumulative-return charts only.
  - When `True`, runs an additional grouped branch:
    `average_cumulative_return_by_quantile(..., by_group=True)` and renders one panel per group.

**Returns**

Renders plots and returns `None`.

### `create_event_study_tear_sheet`
[Back to TOC](#table-of-contents)

**Signature:** `create_event_study_tear_sheet(factor_data: pd.DataFrame, returns: Optional[pd.DataFrame], avgretplot: Optional[Tuple[int, int]] = (5, 15), rate_of_ret: bool = True, n_bars: int = 50) -> None`

Create an event-study tear sheet that combines event-distribution diagnostics with quantile return summaries around event timestamps.

**Performance-module functions called**

- `factor_returns(...)`
- `mean_return_by_quantile(...)` (twice: full-sample and by-date variants)

**How orchestration works**

- Renders a quantile statistics table and event distribution histogram.
- If both `returns` and `avgretplot` are provided, delegates event-window cumulative analysis to `create_event_returns_tear_sheet(...)` (which internally calls `average_cumulative_return_by_quantile(...)` from `performance.py`).
- Computes equal-weighted factor returns via:
  `factor_returns(factor_data, demeaned=False, equal_weight=True)`,
  used to size plot layout by number of forward-return horizons.
- Computes quantile mean returns via:
  - `mean_return_by_quantile(..., by_group=False, demeaned=False)`, and
  - `mean_return_by_quantile(..., by_date=True, by_group=False, demeaned=False)`.
- When `rate_of_ret=True`, converts both quantile-return tables to rate-of-return scaling before plotting.

**Returns**

Renders plots and returns `None`.

## utils.py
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

**Allowed format of `columns` input**

- `columns` must be a `pd.Index` of labels.
- Only string labels matching forward-return horizon patterns are selected.
- Default mode (`require_exact_day_multiple=False`) accepts concatenated numeric unit tokens using `D`, `h`, `m`, `s`, `ms`, `us`, `ns` (case-insensitive), e.g. `1D`, `1h30m`, `3D12h`, `250ms`.
- Exact-day mode (`require_exact_day_multiple=True`) accepts only exact day multiples, e.g. `1D`, `5D`, `10D`.
- Non-matching labels (for example `factor`, `group`) and non-string labels are ignored.

**Example**

Input columns:
`Index(["factor", "1D", "5D", "3D12h", "30m", "group"])`

- default mode -> `Index(["1D", "5D", "3D12h", "30m"])`
- exact-day mode -> `Index(["1D", "5D"])`

### `demean_forward_returns`
[Back to TOC](#table-of-contents)

**Signature:** `demean_forward_returns(factor_data: pd.DataFrame, grouper: Optional[Sequence[Union[str, pd.Series, pd.Index]]] = None) -> pd.DataFrame`

Convert forward-return columns into demeaned (relative) returns by subtracting group means.

**Behavior**

- Identifies forward-return columns using `get_forward_returns_columns(...)`.
- If `grouper is None`, uses date-level grouping (`factor_data.index.get_level_values("date")`) and demeans each forward-return column cross-sectionally by date.
- If `grouper` is provided, uses it as `groupby(...)` keys (for example `[date_index, "group"]`) and demeans within those groups.
- Operates on a copy of the input and returns the same shape/index/columns with only forward-return values adjusted.

**Why it is used**

This helper underpins group-neutral and long-short style analyses in `performance.py` by removing common return components before IC or quantile-mean aggregation.

**Returns**

A `pd.DataFrame` in the same format as `factor_data`, with forward-return columns replaced by demeaned values.

## wrapper.py
[Back to TOC](#table-of-contents)

`alphalens.wrapper` provides convenience orchestration around `utils`, `performance`, `plotting`, and `tears` for multi-factor and report-generation workflows.

Core responsibilities:
- converting feature-wise factor data into portfolio return tables,
- running returns / IC / turnover analysis with optional tear-sheet file outputs,
- orchestrating full analysis across multiple factor columns with validation and result aggregation.

Use this module when you want a high-level API that batches repeated analysis across factors and emits structured output tables.

### Dependency-based reading roadmap for wrapper
[Back to TOC](#table-of-contents)

Read `alphalens.wrapper` in this order to follow flow from argument handling to full orchestration.

| Stage | Functions to read | What to understand |
| --- | --- | --- |
| 1. Input adaptation helpers | `factor_data_to_port_rets`, `call_with_matching_args` | How feature-level factor data and kwargs are normalized before downstream calls. |
| 2. Single-domain wrappers | `return_analysis_wrapper`, `information_analysis_wrapper`, `turnover_analysis_wrapper` | How each analysis domain delegates to lower-level modules and returns structured tables. |
| 3. Multi-factor orchestrator | `full_tear_sheet_wrapper` | How per-factor runs are validated, executed, and aggregated into one result dictionary. |

The graph below shows key direct module-level dependencies:

```mermaid
flowchart TD
    U["utils"] --> ReturnWrap["return_analysis_wrapper"]
    P["performance"] --> ReturnWrap
    Plot["plotting"] --> ReturnWrap
    T["tears"] --> ReturnWrap

    P --> InfoWrap["information_analysis_wrapper"]
    Plot --> InfoWrap
    T --> InfoWrap

    U --> TurnWrap["turnover_analysis_wrapper"]
    P --> TurnWrap
    Plot --> TurnWrap
    T --> TurnWrap

    ReturnWrap --> FullWrap["full_tear_sheet_wrapper"]
    InfoWrap --> FullWrap
    TurnWrap --> FullWrap
    U --> FullWrap
```

### `factor_data_to_port_rets`
[Back to TOC](#table-of-contents)

**Signature:** `factor_data_to_port_rets(factor_data: pd.DataFrame, demeaned: bool = True, group_adjust: bool = False, equal_weight: bool = True) -> pd.DataFrame`

Converts a long-form feature table (with `feature` and `feature_value`) into per-feature portfolio returns by calling `performance.factor_returns(...)` for each feature slice.

**Behavior**
- Validates required columns and null handling (`feature`, `feature_value`).
- Validates `group` presence when `group_adjust=True`.
- Detects forward-return columns via `utils.get_forward_returns_columns(...)`.
- Returns one concatenated `pd.DataFrame` with `date`, `feature`, and forward-return columns.

**How `demeaned`, `group_adjust`, and `equal_weight` are used**

For each distinct `feature`, the function renames `feature_value` to `factor` and calls:

`performance.factor_returns(factor_data=df, demeaned=demeaned, group_adjust=group_adjust, equal_weight=equal_weight, by_asset=False)`

So these three inputs are not transformed inside `factor_data_to_port_rets()`; they are forwarded directly to `factor_returns()` and therefore control weight construction and return aggregation exactly as in `performance.factor_returns` / `performance.factor_weights`:
- `demeaned`: center factor values before normalization (long/short-style construction).
- `group_adjust`: build/normalize weights in a group-neutral way (requires `group` column).
- `equal_weight`: use sign-based equal weighting rather than magnitude-weighting by factor value.

**Example input (`factor_data`)**

| date | asset | feature | feature_value | 1D | 5D |
| --- | --- | --- | ---: | ---: | ---: |
| 2026-01-02 | AAPL | value | 1.20 | 0.010 | 0.021 |
| 2026-01-02 | MSFT | value | -0.40 | -0.004 | -0.008 |
| 2026-01-03 | AAPL | value | 0.80 | 0.006 | 0.018 |
| 2026-01-03 | MSFT | value | -0.20 | 0.001 | 0.004 |
| 2026-01-02 | AAPL | momentum | 0.90 | 0.010 | 0.021 |
| 2026-01-02 | MSFT | momentum | -0.70 | -0.004 | -0.008 |
| 2026-01-03 | AAPL | momentum | 0.50 | 0.006 | 0.018 |
| 2026-01-03 | MSFT | momentum | -0.60 | 0.001 | 0.004 |

**Example output**

| date | feature | 1D | 5D |
| --- | --- | ---: | ---: |
| 2026-01-02 | value | 0.0018 | 0.0065 |
| 2026-01-03 | value | -0.0007 | 0.0021 |
| 2026-01-02 | momentum | 0.0024 | 0.0092 |
| 2026-01-03 | momentum | -0.0011 | 0.0014 |

### `return_analysis_wrapper`
[Back to TOC](#table-of-contents)

**Signature:** `return_analysis_wrapper(data: pd.DataFrame, long_short: bool = True, group_neutral: bool = False, by_group: bool = False, tables_as_figures: bool = True, tear_sheet_filepath: str = None, periods_per_year: float | Mapping[str, float] | None = None, equal_weight: bool = False) -> dict[str, pd.DataFrame]`

Runs returns analysis and returns a dictionary with:
- `mean_return_by_q`
- `std_err_by_q`
- `return_summary`

If `tear_sheet_filepath` is provided, delegates summary generation to `tears.create_returns_tear_sheet(...)`; otherwise it computes and renders return summary components directly via `performance` + `plotting`.

**Functions from `performance.py` called**

- `mean_return_by_quantile(...)` (always; plus an additional `by_date=True` call when building spread in the non-tear-sheet path)
- `factor_returns(...)` (non-tear-sheet path)
- `factor_alpha_beta(...)` (non-tear-sheet path)
- `compute_mean_returns_spread(...)` (non-tear-sheet path)

**How `long_short`, `group_neutral`, and `by_group` are used**

- `long_short`:
  - passed as `demeaned=long_short` to `performance.mean_return_by_quantile(...)`;
  - in the non-tear-sheet path, also passed to `performance.factor_returns(...)` and `performance.factor_alpha_beta(...)`.
- `group_neutral`:
  - passed as `group_adjust=group_neutral` to `performance.mean_return_by_quantile(...)`;
  - in the non-tear-sheet path, also passed to `performance.factor_returns(...)` and `performance.factor_alpha_beta(...)`.
- `by_group`:
  - passed to `performance.mean_return_by_quantile(..., by_group=by_group, ...)` for the returned quantile mean/std-error tables;
  - non-tear-sheet summary calculations (`factor_returns`, `factor_alpha_beta`, spread inputs) are run on pooled quantiles with `by_group=False`.

**Example output**

`return_analysis_wrapper(...)` returns a dictionary like:

```python
{
    "mean_return_by_q": pd.DataFrame(...),   # index: factor_quantile (or factor_quantile/group), columns: horizons like 1D, 5D
    "std_err_by_q": pd.DataFrame(...),       # same index/columns shape as mean_return_by_q
    "return_summary": pd.DataFrame(...),     # index: summary metric rows, columns: horizons
}
```

Representative table snippets:

`mean_return_by_q`

| factor_quantile | 1D | 5D |
| ---: | ---: | ---: |
| 1 | -0.0012 | -0.0048 |
| 5 | 0.0015 | 0.0061 |

`std_err_by_q`

| factor_quantile | 1D | 5D |
| ---: | ---: | ---: |
| 1 | 0.0004 | 0.0013 |
| 5 | 0.0005 | 0.0016 |

`return_summary`

| metric | 1D | 5D |
| --- | ---: | ---: |
| Ann. Alpha | 0.082 | 0.095 |
| Beta | 0.037 | 0.041 |
| Mean Period Wise Spread (bps, 100% gross) | 2.7 | 8.9 |

### `information_analysis_wrapper`
[Back to TOC](#table-of-contents)

**Signature:** `information_analysis_wrapper(data: pd.DataFrame, group_neutral: bool = False, by_group: bool = False, tables_as_figures: bool = True, tear_sheet_filepath: str = None, lag: int = 6) -> dict[str, pd.DataFrame]`

Runs IC diagnostics for both Spearman and Pearson and returns:
- `ic_spearman`
- `ic_pearson`

If `tear_sheet_filepath` is provided, delegates to `tears.create_information_tear_sheet(...)`; otherwise computes IC tables directly and passes them to `plotting.plot_information_table(...)`.

`lag` is the observation-lag count used for Ljung-Box autocorrelation diagnostics and Newey-West-adjusted IC t-statistics in the information summary tables.

**Functions from `performance.py` called**

- `factor_information_coefficient(...)` (non-tear-sheet path; called once for each `ic_type` in `["spearman", "pearson"]`)

**How `group_neutral` and `by_group` are used**

- `group_neutral`:
  - passed as `group_adjust=group_neutral` to `performance.factor_information_coefficient(...)`;
  - when `True`, IC is computed on group-demeaned forward returns so results reflect signal skill beyond group-level return effects.
- `by_group`:
  - passed as `by_group=by_group` to `performance.factor_information_coefficient(...)`;
  - when `True`, IC outputs are computed separately by group (index includes group level), and summaries returned by this wrapper remain keyed by IC type (`ic_spearman`, `ic_pearson`) with grouped structure preserved.

**Example output**

`information_analysis_wrapper(...)` returns a dictionary like:

```python
{
    "ic_spearman": pd.DataFrame(...),  # summary metrics by horizon
    "ic_pearson": pd.DataFrame(...),   # summary metrics by horizon
}
```

Representative snippet (`ic_spearman`):

| metric | 1D | 5D |
| --- | ---: | ---: |
| IC Mean (spearman) | 0.036 | 0.051 |
| IC Std. | 0.118 | 0.134 |
| Risk-Adjusted IC (ICIR) | 0.305 | 0.381 |
| t-stat(IC) | 2.44 | 3.12 |
| p-value(IC) | 0.015 | 0.002 |

`ic_pearson` has the same summary-row structure, with values computed using Pearson correlation.

### `turnover_analysis_wrapper`
[Back to TOC](#table-of-contents)

**Signature:** `turnover_analysis_wrapper(data: pd.DataFrame, turnover_period: int, period_unit: str, tables_as_figures: bool = True, tear_sheet_filepath: str = None, turnover_period_labels: Mapping[int, str] | None = None) -> dict[str, pd.DataFrame]`

Runs turnover diagnostics for a validated whole-day observation lag and returns:
- `turnover`
- `factor_autocorr`

It parses/validates the requested period with `utils._coerce_timedelta(...)`, computes quantile turnover and factor-rank autocorrelation, and optionally writes a turnover tear sheet.

**Behavior of `tear_sheet_filepath`**

- If `tear_sheet_filepath` is `None`:
  - the wrapper computes turnover/autocorrelation and renders turnover summary tables via `plotting.plot_turnover_table(...)`.
- If `tear_sheet_filepath` is provided:
  - the wrapper still computes and returns the same `turnover` and `factor_autocorr` objects;
  - additionally it calls `tears.create_turnover_tear_sheet(..., save_file=tear_sheet_filepath, turnover_period_labels=...)` to save the turnover tear-sheet image to that path.

**Functions from `performance.py` called**

- `quantile_turnover(...)` (called once per quantile, then concatenated into one DataFrame)
- `factor_rank_autocorrelation(...)`

**Example input (`data`)**

| date | asset | factor_quantile |
| --- | --- | ---: |
| 2026-01-02 | AAPL | 5 |
| 2026-01-02 | MSFT | 1 |
| 2026-01-03 | AAPL | 4 |
| 2026-01-03 | MSFT | 1 |
| 2026-01-06 | AAPL | 5 |
| 2026-01-06 | MSFT | 2 |

Example call: `turnover_analysis_wrapper(data, turnover_period=1, period_unit="D")`

**Example output**

Returned dictionary shape:

```python
{
    "turnover": pd.DataFrame(...),      # index: date, columns: quantiles (1..Q)
    "factor_autocorr": pd.Series(...),  # index: date
}
```

Representative snippets:

`turnover`

| date | 1 | 2 | 3 | 4 | 5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2026-01-03 | 0.00 | NaN | NaN | 1.00 | 1.00 |
| 2026-01-06 | 1.00 | 1.00 | NaN | 1.00 | 1.00 |

`factor_autocorr`

| date | value |
| --- | ---: |
| 2026-01-03 | 0.50 |
| 2026-01-06 | -0.25 |

### `full_tear_sheet_wrapper`
[Back to TOC](#table-of-contents)

**Signature:** `full_tear_sheet_wrapper(data: pd.DataFrame, factors: list[str], fwd_rtrn_cols: list[str], output_dir: str, long_short: bool = True, group_neutral: bool = False, by_group: bool = False, turnover_period: int = 1, period_unit: str = 'D', tables_as_figures: bool = True, quantiles: int | Sequence[float] | None = 5, bins: int | Sequence[float] | None = None, lag: int = 6, periods_per_year: float | Mapping[str, float] | None = None, turnover_period_labels: Mapping[int, str] | None = None, binning_by_group: bool = False, equal_weight: bool = False) -> dict[str, pd.DataFrame]`

High-level orchestrator for multi-factor analysis.

**Behavior**
- Validates factor presence, forward-return column agreement, and quantile/bin configuration.
- Computes IC, return, and turnover outputs per factor.
- Saves per-factor tear-sheet images into `output_dir`.
- Uses `lag` as the observation-lag count for IC diagnostics (Ljung-Box and Newey-West) by forwarding it to `information_analysis_wrapper(...)`.
- Returns aggregated tables across factors:
  - `ic_spearman`, `ic_pearson`
  - `return_summary`, `mean_return_by_q`, `std_err_by_q`
  - `turnover`, `factor_autocorr`

#### Difference between `full_tear_sheet_wrapper()` and `create_full_tear_sheet()`

- **Role and scope**
  - `create_full_tear_sheet()` is a single-factor plotting entry point.
  - `full_tear_sheet_wrapper()` is a multi-factor batch orchestrator that runs the three wrappers per factor.
- **Input expectations**
  - `create_full_tear_sheet()` expects one already-clean `factor_data` input.
  - `full_tear_sheet_wrapper()` takes a raw multi-factor dataset plus `factors` and `fwd_rtrn_cols`, validates them, and cleans each factor via `utils.get_clean_factor(...)`.
- **Output contract**
  - `create_full_tear_sheet()` returns `None` and focuses on rendering tear-sheet visuals.
  - `full_tear_sheet_wrapper()` returns aggregated `DataFrame` outputs (`ic_*`, return summaries, turnover/autocorrelation) with a `factor` column.
- **File/output handling**
  - `create_full_tear_sheet()` has no top-level `save_file` argument.
  - `full_tear_sheet_wrapper()` creates `output_dir` and writes per-factor IC/returns/turnover tear-sheet files via the three wrapper calls.
- **Included reporting step**
  - `create_full_tear_sheet()` explicitly calls `plot_quantile_statistics_table(...)`.
  - `full_tear_sheet_wrapper()` does not directly include that quantile-statistics table call.

**How `long_short`, `group_neutral`, and `by_group` are used**

These three flags are forwarded into the per-factor wrappers:

- `return_analysis_wrapper(..., long_short=..., group_neutral=..., by_group=...)`
- `information_analysis_wrapper(..., group_neutral=..., by_group=...)`

Effects by flag:

- `long_short`:
  - affects only the returns-analysis branch;
  - controls whether forward returns are demeaned / evaluated in long-short style via `return_analysis_wrapper`.
- `group_neutral`:
  - affects both returns and IC branches;
  - in returns analysis, forwarded as group-adjust/group-neutral behavior;
  - in information analysis, forwarded as group-adjusted IC behavior.
- `by_group`:
  - affects both returns and IC branches by requesting grouped breakout outputs;
  - grouped structure appears in returned quantile-return and IC summary tables when enabled.

These flags are **not** used by the turnover branch in this wrapper (`turnover_analysis_wrapper` is controlled by turnover-period inputs instead).

**Example input**

`data` (columns shown minimally):

| date | asset | value | momentum | 1D | 5D | group |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 2026-01-02 | AAPL | 1.20 | 0.90 | 0.010 | 0.021 | Tech |
| 2026-01-02 | MSFT | -0.40 | -0.70 | -0.004 | -0.008 | Tech |
| 2026-01-03 | AAPL | 0.80 | 0.50 | 0.006 | 0.018 | Tech |
| 2026-01-03 | MSFT | -0.20 | -0.60 | 0.001 | 0.004 | Tech |

Example call:

```python
result = full_tear_sheet_wrapper(
    data=data,
    factors=["value", "momentum"],
    fwd_rtrn_cols=["1D", "5D"],
    output_dir="reports/tears",
    quantiles=5,
    lag=6,
)
```

**Example output**

Returned dictionary keys:

```python
{
    "ic_spearman": pd.DataFrame(...),
    "ic_pearson": pd.DataFrame(...),
    "return_summary": pd.DataFrame(...),
    "mean_return_by_q": pd.DataFrame(...),
    "std_err_by_q": pd.DataFrame(...),
    "turnover": pd.DataFrame(...),
    "factor_autocorr": pd.DataFrame(...),
}
```

Representative snippets:

`return_summary` (one block per factor)

| factor | metric | 1D | 5D |
| --- | --- | ---: | ---: |
| value | Ann. Alpha | 0.082 | 0.095 |
| value | Beta | 0.037 | 0.041 |
| momentum | Ann. Alpha | 0.061 | 0.088 |
| momentum | Beta | 0.022 | 0.035 |

`ic_spearman`

| factor | horizon | IC Mean (spearman) | IC Std. | Risk-Adjusted IC (ICIR) |
| --- | --- | ---: | ---: | ---: |
| value | 1D | 0.036 | 0.118 | 0.305 |
| value | 5D | 0.051 | 0.134 | 0.381 |
| momentum | 1D | 0.029 | 0.121 | 0.240 |
| momentum | 5D | 0.047 | 0.129 | 0.364 |

`turnover` (after reset/index merge inside wrapper)

| factor | date | 1 | 2 | 3 | 4 | 5 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| value | 2026-01-03 | 0.00 | NaN | NaN | 1.00 | 1.00 |
| momentum | 2026-01-03 | 0.50 | NaN | NaN | 0.50 | 1.00 |

## Appendix: Summary of flags
[Back to TOC](#table-of-contents)

This appendix condenses flag usage across wrapper, tears, and performance layers.

| Flag | Main purpose | Where typically passed | Low-level effect |
|---|---|---|---|
| `long_short` | User-facing long/short switch | `wrapper.*`, `tears.*` | forwarded as `demeaned=...` |
| `demeaned` | Universe-level demeaning control | `performance.*` | affects return summaries and factor-weight construction |
| `group_neutral` | User-facing group-neutral switch | `wrapper.*`, `tears.*` | forwarded as `group_adjust=...` |
| `group_adjust` | Group-level adjustment control | `performance.*` | affects IC, quantile returns, and factor-weight construction |
| `by_group` | Grouped breakout of outputs | `performance.*`, `tears.*`, plotting | changes aggregation/report shape by group |

**Alias mapping**
- `long_short` -> `demeaned`
- `group_neutral` -> `group_adjust`

**Practical distinction**
- Use `long_short` / `demeaned` for long/short-style demeaning behavior.
- Use `group_neutral` / `group_adjust` for group-neutral adjustments.
- Use `by_group` to split results by group; it does not itself construct neutralized weights.
