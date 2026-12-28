# Alphalens Reloaded User Guide

This guide covers the essentials of the core analysis modules in `src/alphalens/*.py` and how they fit together in a typical factor-research workflow.
Code repository: https://github.com/quantsummaries/alphalens-reloaded

## Table of contents

- [Data model](#data-model)
- [performance](#performance)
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
- [plotting](#plotting)
- [tears](#tears)
- [utils](#utils)
  - [Dependency-based reading roadmap for utils](#dependency-based-reading-roadmap-for-utils)
  - [`get_forward_returns_columns`](#get_forward_returns_columns)
  - [`demean_forward_returns`](#demean_forward_returns)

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
