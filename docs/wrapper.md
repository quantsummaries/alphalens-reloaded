# `alphalens.wrapper`

High-level convenience wrappers that orchestrate common Alphalens workflows (returns, information, and turnover analysis) and optionally save tear sheets to file.

This module sits on top of `alphalens.performance`, `alphalens.plotting`, and `alphalens.tears` and is intended for quick end-to-end analysis with fewer manual function calls.

## Table of Contents

- [`alphalens.wrapper`](#alphalenswrapper)
  - [Input data expectation](#input-data-expectation)
  - [Utility helpers](#utility-helpers)
    - [`call_with_matching_args(func, *args, **kwargs)`](#call_with_matching_argsfunc-args-kwargs)
  - [Workflow wrappers](#workflow-wrappers)
    - [`return_analysis_wrapper(data, long_short=True, group_neutral=False, by_group=False, tables_as_figures=True, tear_sheet_filepath=None, periods_per_year=None, equal_weight=False)`](#return_analysis_wrapperdata-long_shorttrue-group_neutralfalse-by_groupfalse-tables_as_figurestrue-tear_sheet_filepathnone-periods_per_yearnone-equal_weightfalse)
    - [`information_analysis_wrapper(data, group_neutral=False, by_group=False, tables_as_figures=True, tear_sheet_filepath=None, lag=5)`](#information_analysis_wrapperdata-group_neutralfalse-by_groupfalse-tables_as_figurestrue-tear_sheet_filepathnone-lag5)
    - [`turnover_analysis_wrapper(data, turnover_period, period_unit, tables_as_figures=True, tear_sheet_filepath=None)`](#turnover_analysis_wrapperdata-turnover_period-period_unit-tables_as_figurestrue-tear_sheet_filepathnone)
    - [`full_tear_sheet_wrapper(data, factors, fwd_rtrn_cols, output_dir, long_short=True, group_neutral=False, by_group=False, turnover_period=1, period_unit="D", tables_as_figures=True, quantiles=5, bins=None, lag=5, periods_per_year=None, turnover_period_labels=None, binning_by_group=False, equal_weight=False)`](#full_tear_sheet_wrapperdata-factors-fwd_rtrn_cols-output_dir-long_shorttrue-group_neutralfalse-by_groupfalse-turnover_period1-period_unitd-tables_as_figurestrue-quantiles5-binsnone-lag5-periods_per_yearnone-turnover_period_labelsnone-binning_by_groupfalse-equal_weightfalse)
  - [Practical example](#practical-example)
  - [Notes](#notes)
  - [Table display](#table-display)

## Input data expectation

Input expectations differ slightly by wrapper:

- `return_analysis_wrapper`, `information_analysis_wrapper`, and `turnover_analysis_wrapper` expect standard cleaned Alphalens factor data (typically from `alphalens.utils.get_clean_factor_and_forward_returns(...)`) with:
  - MultiIndex index: `(date, asset)`
  - Columns including forward-return horizons, `factor`, and (for turnover) `factor_quantile`
  - Optional `group` column for group-aware analysis
- `full_tear_sheet_wrapper` expects a frame that already contains:
  - Forward-return columns listed in `fwd_rtrn_cols`
  - One or more raw factor columns listed in `factors`
  - Optional `group` column when using group-aware options
  - A `(date, asset)` MultiIndex compatible with Alphalens cleaning and downstream analysis

## Utility helpers

### `call_with_matching_args(func, *args, **kwargs)`
Call a function after dropping unsupported keyword arguments.

**Behavior**

- Inspects `func` signature.
- Filters `kwargs` to accepted names.
- Preserves all positional args.

**Returns**

Whatever `func` returns.

## Workflow wrappers

### `return_analysis_wrapper(data, long_short=True, group_neutral=False, by_group=False, tables_as_figures=True, tear_sheet_filepath=None, periods_per_year=None, equal_weight=False)`
Run return-oriented analysis and optionally save a return tear sheet.

**Arguments**

- `data` — Factor data in standard Alphalens cleaned format.
- `long_short` — Enable long-short style return analysis and corresponding weight demeaning path.
- `group_neutral` — Enable group-level normalization/de-meaning path for return analysis.
- `by_group` — Enable group-level breakout in return summaries/plots.
- `tear_sheet_filepath` — Optional output path for saving the return tear sheet.
- `equal_weight` — Defaults to `False`. Set to `True` for equal weights within portfolio legs. With `long_short=True`, legs are formed above/below the median, median ties receive zero weight, and both legs receive 50% gross exposure when populated. A single populated leg receives 100% gross exposure; constant signals produce zero weights. Applies to portfolio cumulative returns and alpha/beta in saved and text reports; quantile returns and spreads are unaffected.

**Behavior**

- Computes mean return by quantile and corresponding standard errors.
- Optionally calls `tears.create_returns_tear_sheet(..., save_file=tear_sheet_filepath)` when a filepath is provided.
- `long_short` affects factor weight construction: it is forwarded to `performance.factor_returns(...)`, then to `performance.factor_weights(..., demeaned=long_short, ...)`, so factor values are demeaned before normalization when enabled.
- `group_neutral` affects factor weight construction: it is forwarded to `performance.factor_returns(...)`, then to `performance.factor_weights(..., group_adjust=group_neutral, ...)`, enabling group-neutral weight construction when enabled.
- `by_group` does not affect factor weight construction: it controls group-level breakout of return summaries/plots, but is not used by `performance.factor_weights(...)`.
- The overall return-summary table pools assets within each quantile before averaging across dates, in both saved and unsaved reports. Enabling `by_group` retains group-level statistics in the returned data; it does not give small and large groups equal weight in the overall table. Setting a save path does not change the reported values.

**Returns**

A dictionary with:

- `mean_return_by_q`
- `std_err_by_q`

---

### `information_analysis_wrapper(data, group_neutral=False, by_group=False, tables_as_figures=True, tear_sheet_filepath=None, lag=5)`
Run IC analysis under both Spearman and Pearson definitions and optionally save an information tear sheet.

**Arguments**

- `group_neutral` — If `True`, demean forward returns by group before computing the Information Coefficient.
- `by_group` — If `True`, compute and display IC statistics separately for each group rather than as one pooled result.
- `tear_sheet_filepath` — Optional output path for saving the information tear sheet.
- `lag` — Number of lags for Ljung-Box autocorrelation diagnostics and Newey-West-adjusted IC t-statistics.

**Behavior**

- Computes daily IC via `performance.factor_information_coefficient(..., ic_type="spearman")`.
- Computes daily IC via `performance.factor_information_coefficient(..., ic_type="pearson")`.
- Summarizes each IC table via `plotting.plot_information_table(..., tables_as_figures=tables_as_figures, lag=lag)`, which also adds autocorrelation diagnostics and Newey-West-adjusted statistics using the configured lag.
- IC autocorrelation-adjusted diagnostics are added inside `plotting.plot_information_table(...)`, which calls `utils.ic_autocor_adj(ic_data, lag=lag)` before returning the summary table.
- Optionally saves an information tear sheet when filepath is provided.

**Returns**

A dictionary with:

- `ic_spearman`
- `ic_pearson`

Each value is a `DataFrame` containing summary statistics plus lag-`lag` autocorrelation diagnostics.

---

### `turnover_analysis_wrapper(data, turnover_period, period_unit, tables_as_figures=True, tear_sheet_filepath=None)`
Run turnover diagnostics and optionally save a turnover tear sheet.

**Arguments**

- `data` — Factor data in standard Alphalens cleaned format.
- `turnover_period` — Number of periods for turnover analysis.
- `period_unit` — Time unit for turnover analysis (for example `"D"` or `"W"`), with a positive whole-day multiple required.
- `tear_sheet_filepath` — Optional output path for saving the turnover tear sheet.

**Behavior**

- Computes per-quantile turnover for the selected period.
- Computes factor rank autocorrelation for the same period.
- Optionally calls `tears.create_turnover_tear_sheet(...)` with `turnover_periods=[f"{turnover_period}{period_unit}"]`.

**Returns**

A dictionary with:

- `turnover`
- `factor_autocorr`

---

### `full_tear_sheet_wrapper(data, factors, fwd_rtrn_cols, output_dir, long_short=True, group_neutral=False, by_group=False, turnover_period=1, period_unit="D", tables_as_figures=True, quantiles=5, bins=None, lag=5, periods_per_year=None, turnover_period_labels=None, binning_by_group=False, equal_weight=False)`
Wrapper for alphalens full tear sheet function.

**Arguments**

- `data` — Factor data in the format expected by alphalens.
- `factors` — List of factor column names to analyze.
- `fwd_rtrn_cols` — List of forward return column names to analyze.
- `output_dir` — Directory to save tear sheets; files are named per factor (for example `rtrn_tear_sheet_<factor>.png`).
- `long_short` — Whether to perform long-short analysis. When `True`, returns are demeaned across the full universe so analysis reflects a long/short factor portfolio rather than a raw long-only one.
- `group_neutral` — Whether to demean forward returns by group during information/return analysis; forwarded to lower-level wrappers.
- `by_group` — Whether to compute/display statistics separately by group; forwarded to lower-level wrappers.
- `turnover_period` — Number of periods for turnover analysis.
- `period_unit` — Unit of time for turnover analysis (default: `"D"`).
- `quantiles` / `bins` — Exactly one must be provided for factor bucketing.
- `equal_weight` — Forwarded to `return_analysis_wrapper`; defaults to `False`. Controls portfolio weighting independently of factor bucketing, IC, and turnover analysis.
- `binning_by_group` — Defaults to `False`: form buckets across all assets at each date, even when a `group` column is present. Set to `True` to form buckets separately within each group; a `group` column is required. This is independent of `group_neutral` (demeaning/weighting) and `by_group` (report breakdown).
- `lag` — Number of lags for Ljung-Box autocorrelation diagnostics and Newey-West-adjusted IC t-statistics in information analysis.

**Behavior**

- Validates quantile/bin configuration (`quantiles` xor `bins`) and validates that `group` exists when `binning_by_group=True`.
- Validates forward-return columns by comparing detected forward-return columns in `data` against `fwd_rtrn_cols`.
- For each factor in `factors`:
  - Renames that factor column to `factor`.
  - Runs `information_analysis_wrapper(...)` with `group_neutral`, `by_group`, and `lag`, saving `ic_tear_sheet_<factor>.png`.
  - Builds cleaned factor data with `utils.get_clean_factor(..., binning_by_group=binning_by_group)`.
  - Runs `return_analysis_wrapper(...)` with `long_short`, `group_neutral`, and `by_group`, saving `rtrn_tear_sheet_<factor>.png`.
  - Runs `turnover_analysis_wrapper(...)`, saving `turnover_tear_sheet_<factor>.png`.
- Low-level consumption of analysis flags:
  - `long_short` is used only in the returns pipeline, mapping to `demeaned=long_short` in `performance.mean_return_by_quantile(...)`, `performance.factor_returns(...)`, `performance.factor_weights(...)`, and `performance.factor_alpha_beta(...)` (via `return_analysis_wrapper(...)`/`tears.create_returns_tear_sheet(...)`).
  - `group_neutral` is used in both returns and IC pipelines, mapping to `group_adjust=group_neutral` in returns functions (`mean_return_by_quantile`, `factor_returns`, `factor_weights`, `factor_alpha_beta`) and in IC functions (`performance.factor_information_coefficient(...)`, `performance.mean_information_coefficient(...)`) via `information_analysis_wrapper(...)`/`tears.create_information_tear_sheet(...)`.
  - `by_group` controls grouped breakout/reporting only (IC and return summaries/plots) via `performance.factor_information_coefficient(..., by_group=...)` and `performance.mean_return_by_quantile(..., by_group=...)`; it does not affect weight construction (`performance.factor_weights(...)`).
  - `turnover_analysis_wrapper(...)` does not use `long_short`, `group_neutral`, or `by_group`.
- Concatenates per-factor outputs into combined result tables.

**Returns**

A dictionary containing information coefficient, return analysis, and turnover DataFrames for each factor with keys:

- `ic_spearman`
- `ic_pearson`
- `mean_return_by_q`
- `std_err_by_q`
- `turnover`
- `factor_autocorr`

## Practical example

```python
import alphalens

factor_data = ...  # output from alphalens.utils.get_clean_factor_and_forward_returns(...)

ret = alphalens.wrapper.return_analysis_wrapper(
	data=factor_data,
	tear_sheet_filepath="returns_tear_sheet.png",
)

ic = alphalens.wrapper.information_analysis_wrapper(
	data=factor_data,
	tear_sheet_filepath="information_tear_sheet.pdf",
)

to = alphalens.wrapper.turnover_analysis_wrapper(
	data=factor_data,
	turnover_period=5,
	period_unit="D",
	tear_sheet_filepath="turnover_tear_sheet.png",
)

full = alphalens.wrapper.full_tear_sheet_wrapper(
	data=raw_factor_frame,
	factors=["factor_a", "factor_b"],
	fwd_rtrn_cols=["1D", "5D", "10D"],
	output_dir="tear_sheets",
	long_short=True,
	group_neutral=True,
	by_group=True,
	turnover_period=5,
	period_unit="D",
)
```

## Notes

- The wrappers prioritize convenience over configurability while still exposing the main analysis flags (`long_short`, `group_neutral`, `by_group`) in wrapper APIs.
- `tear_sheet_filepath` is optional in practice: when falsey (for example `None` or empty string), wrappers skip saving.
- This module is imported at package level, so wrappers are available as `alphalens.wrapper`.

## Table display

All analysis wrappers and `full_tear_sheet_wrapper` accept `tables_as_figures=True` by default. True renders tables in the tear sheet (or standalone figures when no output path is supplied) and suppresses text tables. False prints text tables and omits table figures. Analysis DataFrames are returned in both modes. The full wrapper forwards the same choice to all three analyses.

Use `tables_as_figures=False` for text tables, or `tables_as_figures=True` for table figures. This replaces the former `return_df` and `as_figure` keyword arguments; existing callers must migrate to the new parameter.
