#!/usr/bin/env python

# Wrapper of the main functionalities of factor analysis with customizations.

import inspect
import os
from collections.abc import Mapping, Sequence

import pandas as pd

from . import performance, plotting, tears, utils


def factor_data_to_port_rets(factor_data: pd.DataFrame,
                             demeaned: bool = True,
                             group_adjust: bool = False,
                             equal_weight: bool = True) -> pd.DataFrame:
    """Compute portfolio returns for each feature and forward-return horizon. Both the input DataFrame factor_data
    and the output DataFrame are long tables. Essentially a wrapper around performance.factor_returns() that computes
    portfolio returns for each feature in factor_data.

    Args:
        factor_data: A Pandas DataFrame indexed by ("date", "asset") with
            "feature", "feature_value" (and optionally "group"), and at least one forward-return column
            named by its duration, such as "1D", "5D", "30m", or "1D2h".
        demeaned: Whether to demean the factor values before computing portfolio returns.
        group_adjust: Compute group-neutral portfolio weights. Requires a
            "group" column in factor_data when True.
        equal_weight: Whether to use equal-weighted portfolio returns.

    Returns:
        A Pandas DataFrame containing portfolio returns for each feature, with columns "date", "feature", and return columns.

    Raises:
        ValueError: If no forward-return horizon columns are recognized or
            "group" is missing when group_adjust is True.
    """
    # if the 'feature' or 'feature_value' columns are not present or contain null values, raise an error
    if 'feature' not in factor_data.columns or 'feature_value' not in factor_data.columns:
        raise ValueError("Input factor_data must contain 'feature' and 'feature_value' columns.")
    if factor_data['feature'].isnull().any() or factor_data['feature_value'].isnull().any():
        raise ValueError("'feature' and 'feature_value' columns must not contain null values.")
    if group_adjust and "group" not in factor_data.columns:
        raise ValueError("group_adjust=True requires a 'group' column in factor_data.")

    return_columns = utils.get_forward_returns_columns(factor_data.columns)
    if return_columns.empty:
        raise ValueError(
            "Input factor_data must contain at least one forward-return column "
            "named by its horizon, such as '1D', '5D', or '30m'."
        )

    port_ret_list = []
    for feature in factor_data["feature"].unique():
        df = factor_data[factor_data["feature"] == feature].copy()
        df = df.rename(columns={"feature_value": "factor"})
        port_ret = performance.factor_returns(
            factor_data=df,
            demeaned=demeaned,
            group_adjust=group_adjust,
            equal_weight=equal_weight,
            by_asset=False
        )
        feature_labels = [feature] * len(port_ret)
        port_ret_list.append(port_ret.assign(feature=feature_labels).reset_index())
    if port_ret_list:
        return pd.concat(port_ret_list, ignore_index=True)

    columns = pd.Index(["date", *return_columns, "feature"], name=return_columns.name)
    return pd.DataFrame(columns=columns)

def call_with_matching_args(func, *args, **kwargs):
    """Filters kwargs to only those accepted by func, keeping all positional args."""
    sig = inspect.signature(func)
    valid_keys = sig.parameters.keys()
    filtered_kwargs = {k: v for k, v in kwargs.items() if k in valid_keys}

    return func(*args, **filtered_kwargs)

def return_analysis_wrapper(data: pd.DataFrame,
                            long_short: bool = True,
                            group_neutral: bool = False,
                            by_group: bool = False,
                            tables_as_figures: bool = True,
                            tear_sheet_filepath: str = None,
                            periods_per_year: float | Mapping[str, float] | None = None,
                            equal_weight: bool = False) -> dict[str, pd.DataFrame]:
    """Wrapper for alphalens return analysis functions.

    Args:
        data (pd.DataFrame): Factor data in the format expected by alphalens.
        long_short (bool, optional): When True, forward returns are demeaned across the full universe so the tear sheet
            evaluates a long/short factor portfolio rather than a raw long-only one. This affects the calculation
            of return-based statistics, and usually the labeling/presentation too. Additionally, long_short -> demeaned
            in factor_weights(...) -> changes whether factor values are demeaned before normalization. Defaults to True.
        group_neutral (bool, optional): When True, demean forward returns by group before computing mean return by
            quantile, so that the result reflects factor skill beyond group-level effects. Additionally,
            group_neutral -> group_adjust in factor_weights(...) -> changes whether weights are built/normalized in a
            group-neutral way. Defaults to False.
        by_group (bool): If True, display graphs separately for each group.
            Returned quantile statistics include a group level. The overall
            return-summary table pools assets within each quantile in both
            saved and unsaved reports; it does not average group means.
        tables_as_figures (bool): Render tables as figures when True (default); otherwise display text.
        tear_sheet_filepath (str): File path to save the tear sheet. Do not save if None.
        periods_per_year (float or mapping, optional): Alpha annualization override; see performance.factor_alpha_beta.
        equal_weight (bool, optional): Equal-weight assets within portfolio legs
            instead of weighting by factor magnitude. Defaults to False. See
            performance.factor_weights for median ties and one-sided portfolios.
    Returns:
        dict[str, pd.DataFrame]: Dictionary containing mean / std error return by quantile and
        ``return_summary``, the overall return table displayed in the report.
        The summary is indexed by metric with forward-return horizon columns.
    """
    # data frames indexed by quantiles, with columns being the average forward returns or standard error of
    # average forward returns
    mean_return_by_q, std_err_by_q = performance.mean_return_by_quantile(factor_data=data,
                                                                                   by_date=False,
                                                                                   by_group=by_group,
                                                                                   demeaned=long_short,
                                                                                   group_adjust=group_neutral
                                                                                   )

    if tear_sheet_filepath:
        rtrns_tbl = tears.create_returns_tear_sheet(factor_data=data,
                                                              long_short=long_short,
                                                              group_neutral=group_neutral,
                                                              by_group=by_group,
                                                              tables_as_figures=tables_as_figures,
                                                              save_file=tear_sheet_filepath,
                                                              periods_per_year=periods_per_year,
                                                              equal_weight=equal_weight)
        print(f"\n*** Returns tear sheet saved to {tear_sheet_filepath}")
    else:
        # The "else" branch is essentially a simplified summary-table subset of create_returns_tear_sheet(): it computes
        # the same core return stats needed for plot_returns_table(...) and returns rtrns_tbl, but skips the full
        # tear-sheet plotting/saving/display flow.
        factor_returns = performance.factor_returns(
            data, long_short, group_neutral, equal_weight=equal_weight)
        alpha_beta = performance.factor_alpha_beta(
            data, factor_returns, long_short, group_neutral,
            periods_per_year=periods_per_year
        )
        mean_quant_ret, _ = performance.mean_return_by_quantile(
            data, by_group=False, demeaned=long_short, group_adjust=group_neutral
        )
        mean_quant_bydate, _ = performance.mean_return_by_quantile(
            data, by_date=True, by_group=False,
            demeaned=long_short, group_adjust=group_neutral,
        )
        base_period = mean_quant_ret.columns[0]
        mean_quant_rateret = mean_quant_ret.apply(
            utils.rate_of_return, axis=0, base_period=base_period
        )
        mean_quant_bydate = mean_quant_bydate.apply(
            utils.rate_of_return, axis=0, base_period=base_period
        )
        spread, _ = performance.compute_mean_returns_spread(
            mean_quant_bydate, data["factor_quantile"].max(), data["factor_quantile"].min()
        )
        rtrns_tbl = plotting.plot_returns_table(
            alpha_beta, mean_quant_rateret, spread, tables_as_figures=tables_as_figures
        )

    return {'mean_return_by_q': mean_return_by_q,
            'std_err_by_q': std_err_by_q,
            'return_summary': rtrns_tbl}

def information_analysis_wrapper(data: pd.DataFrame,
                                 group_neutral: bool = False,
                                 by_group: bool = False,
                                 tables_as_figures: bool = True,
                                 tear_sheet_filepath: str = None,
                                 lag: int = 6) -> dict[str, pd.DataFrame]:
    """Wrapper for alphalens information analysis functions.

    Args:
        data (pd.DataFrame): Factor data in the format expected by alphalens.
        group_neutral (bool): Demean forward returns by group before computing IC, so that the result reflects factor
            skill beyond group-level effects and ICs across groups can be compared. Defaults to False as forward
            returns are often residual returns, which are already group-neutral. Defaults to False.
        by_group (bool): Whether to compute IC statistics separately for each group instead of only one pooled summary
            across all assets. It does not change the IC computation method; it changes how results are broken out and
            displayed. Defaults to False.
        tables_as_figures (bool): Render tables as figures when True (default); otherwise display text.
        tear_sheet_filepath (str): File path to save the tear sheet. Do not save if None.
        lag (int): Observation lags for Ljung-Box diagnostics and Newey-West
            adjusted IC t-statistics. Defaults to 6.
    Returns:
        dict[str, pd.DataFrame]: Dictionary containing information summaries.
            With by_group=True, columns have (group, horizon) levels; each
            group's temporal diagnostics use only its own date series.
    """

    if tear_sheet_filepath:
        summaries = tears.create_information_tear_sheet(
            factor_data=data,
            group_neutral=group_neutral,
            by_group=by_group,
            tables_as_figures=tables_as_figures,
            save_file=tear_sheet_filepath,
            lag=lag,
        )
        print(f"\n*** Information tear sheet saved to {tear_sheet_filepath}")
    else:
        # The "else" branch is essentially a simplified summary-table subset of create_information_tear_sheet(): it
        # computes the same core IC stats needed for plot_information_table(...) and returns them, but skips the full
        # tear-sheet plotting/saving/display flow.
        summaries = {}
        for ic_type in ["spearman", "pearson"]:
            daily_ic = performance.factor_information_coefficient(
                factor_data=data, group_adjust=group_neutral,
                by_group=by_group, ic_type=ic_type,
            )
            summaries[ic_type] = plotting.plot_information_table(
                daily_ic, tables_as_figures=tables_as_figures, ic_type=ic_type,
                lag=lag,
            )
    return {f"ic_{ic_type}": summary for ic_type, summary in summaries.items()}

def turnover_analysis_wrapper(data: pd.DataFrame,
                              turnover_period: int,
                              period_unit: str,
                              tables_as_figures: bool = True,
                              tear_sheet_filepath: str = None,
                              turnover_period_labels: Mapping[int, str] | None = None) -> dict[str, pd.DataFrame]:
    """Wrapper for alphalens turnover analysis functions.

    Args:
        data (pd.DataFrame): Factor data in the format expected by alphalens.
        turnover_period (int): Number of observation steps for turnover analysis.
        period_unit (str): Unit of time for turnover analysis (e.g., 'D' for days, 'W' for weeks).
            Only positive whole-day multiples are supported; calendar-month unit 'M' is not supported.
        tables_as_figures (bool): Render tables as figures when True (default); otherwise display text.
        tear_sheet_filepath (str): File path to save the tear sheet. Do not save if None.
        turnover_period_labels (mapping[int, str], optional): Display labels keyed by observation lag.
    Returns:
        dict[str, pd.DataFrame]: Dictionary containing turnover data frames.
    """
    period_str = f"{turnover_period}{period_unit}"
    try:
        turnover_delta = utils._coerce_timedelta(period_str)
    except Exception as exc:
        raise ValueError(
            f"Invalid turnover period {period_str!r}. Use whole-day units like 'D' or 'W'."
        ) from exc

    if (
        turnover_delta <= pd.Timedelta(0)
        or turnover_delta < pd.Timedelta(days=1)
        or turnover_delta % pd.Timedelta(days=1) != pd.Timedelta(0)
    ):
        raise ValueError(
            f"Invalid turnover period {period_str!r}: turnover lag must be a positive whole-day multiple."
        )

    turnover_period_obs = int(turnover_delta.days)

    # Calculate turnover
    quantile_factor = data['factor_quantile']

    quantile_turnover = pd.concat([performance.quantile_turnover(quantile_factor=quantile_factor,
                                                                           quantile=q,
                                                                           period=turnover_period_obs)
                                   for q in range(1, int(quantile_factor.max()) + 1)],
                                  axis=1)

    factor_autocorr = performance.factor_rank_autocorrelation(factor_data=data,
                                                                        period=turnover_period_obs)

    if tear_sheet_filepath:
        tears.create_turnover_tear_sheet(factor_data=data,
                                                   turnover_periods=[period_str],
                                                   tables_as_figures=tables_as_figures,
                                                   save_file=tear_sheet_filepath,
                                                   turnover_period_labels=turnover_period_labels)
        print(f"\n*** Turnover tear sheet saved to {tear_sheet_filepath}")

    else:
        # The "else" branch is essentially a simplified summary-table subset of create_turnover_tear_sheet(): it
        # computes the same core turnover stats needed for plot_turnover_table(...) and returns them, but skips the
        # full tear-sheet plotting/saving/display flow.
        plotting.plot_turnover_table(
            pd.DataFrame({turnover_period_obs: factor_autocorr}),
            {turnover_period_obs: quantile_turnover},
            tables_as_figures=tables_as_figures,
            period_labels=turnover_period_labels,
        )

    return {'turnover': quantile_turnover,
            'factor_autocorr': factor_autocorr}

def full_tear_sheet_wrapper(data: pd.DataFrame,
                            factors: list[str],
                            fwd_rtrn_cols: list[str],
                            output_dir: str,
                            long_short: bool = True,
                            group_neutral: bool = False,
                            by_group: bool = False,
                            turnover_period: int = 1,
                            period_unit: str = 'D',
                            tables_as_figures: bool = True,
                            quantiles: int | Sequence[float] | None = 5,
                            bins: int | Sequence[float] | None = None,
                            lag: int = 6,
                            periods_per_year: float | Mapping[str, float] | None = None,
                            turnover_period_labels: Mapping[int, str] | None = None,
                            binning_by_group: bool = False,
                            equal_weight: bool = False) -> dict[str, pd.DataFrame]:
    """Wrapper for alphalens full tear sheet function.

    Beyond calling information_analysis_wrapper(), return_analysis_wrapper(), and turnover_analysis_wrapper(),
    full_tear_sheet_wrapper() mainly adds orchestration + data prep + aggregation:
        • Input validation: checks factors non-empty, factor columns exist, exactly one of quantiles/bins,
          binning_by_group requires group, and forward-return columns match fwd_rtrn_cols.
        • Output management: creates output_dir and builds per-factor filenames for each tear-sheet image.
        • Per-factor preprocessing: for each factor, renames it to factor and runs utils.get_clean_factor(...)
          (quantization/binning and optional group-wise binning) before return/turnover analysis.
        • Multi-factor batching: runs all three analyses for each factor automatically.
        • Result shaping: injects a factor column into each returned table and concatenates all factors’ outputs
          into unified DataFrames in one result dict.

    Args:
        data (pd.DataFrame): Factor data in the format expected by alphalens, with the multi-index of ['date', 'asset'].
        factors (list[str]): List of factor column names to analyze.
        fwd_rtrn_cols (list[str]): List of forward return column names to analyze.
        output_dir (str): Directory to save the tear sheets. Each factor will have its own subdirectory.
        long_short (bool, optional): Whether to perform long-short analysis. When True, returns are demeaned across
            the full universe so the tear sheet evaluates a long/short factor portfolio rather than a raw long-only one.
            This affects the calculation of return-based statistics, and usually the labeling/presentation too.
            Additionally, long_short -> demeaned in factor_weights(...) -> changes whether factor values are demeaned
            before normalization. Defaults to True.
        group_neutral (bool, optional): Demean forward returns by group before computing IC, so that the result reflects factor
            skill beyond group-level effects and ICs across groups can be compared. Defaults to False as forward
            returns are often residual returns, which are already group-neutral. Additionally,
            group_neutral -> group_adjust in factor_weights(...) -> changes whether weights are built/normalized in a
            group-neutral way. Defaults to False.
        by_group (bool, optional): Whether to compute IC statistics separately for each group instead of only one pooled summary
            across all assets. It does not change the IC computation method; it changes how results are broken out and
            displayed. Defaults to False.
        turnover_period (int, optional): Number of observation steps for turnover analysis. Defaults to 1.
        period_unit (str, optional): Unit of time for turnover analysis. Defaults to 'D'.
            Only positive whole-day multiples are supported; calendar-month unit 'M' is not supported.
        tables_as_figures (bool): Render tables as figures when True (default); otherwise display text.
        quantiles (int or sequence[float] or None): Number of equal-count quantiles, or quantile
            boundaries. Defaults to 5. Set to None when using bins.
        bins (int or sequence[float] or None): Number of equal-width bins, or explicit bin edges.
            Defaults to None. Exactly one of quantiles and bins must be provided.
        periods_per_year (float or mapping, optional): Alpha annualization override; see performance.factor_alpha_beta.
        equal_weight (bool, optional): Equal-weight assets within portfolio legs
            instead of weighting by factor magnitude. Defaults to False. See
            performance.factor_weights for median ties and one-sided portfolios.
        lag (int): Observation lags for Ljung-Box diagnostics and Newey-West
            adjusted IC t-statistics. Defaults to 5.
        turnover_period_labels (mapping[int, str], optional): Turnover and rank-autocorrelation display labels keyed by observation lag.
        binning_by_group (bool, optional): Compute quantiles or bins separately within
            each group when True. Requires a group column. Defaults to False, which
            pools assets across groups. Independent of group_neutral and by_group.
    Returns:
        dict[str, pd.DataFrame]: Dictionary containing information coefficient, return analysis,
        and turnover data frames for each factor. ``return_summary`` contains
        the displayed return tables, indexed by metric, with a ``factor``
        column identifying each table and forward-return horizon columns.
    """
    if not factors:
        raise ValueError("factors must contain at least one factor column name")
    missing_factors = [f for f in factors if f not in data.columns]
    if missing_factors:
        raise ValueError(f"Factor columns not found in data: {missing_factors}")
    if (quantiles is None) == (bins is None):
        raise ValueError("Exactly one of quantiles or bins must be provided")
    if binning_by_group and "group" not in data.columns:
        raise ValueError("binning_by_group=True requires a group column in data")

    result = {}

    if not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)

    data_forward_return_cols = sorted(utils.get_forward_returns_columns(data.columns))
    if data_forward_return_cols != sorted(fwd_rtrn_cols):
        raise ValueError("Forward return columns in data do not match fwd_rtrn_cols.")

    # information coefficient analysis
    essential_cols = list(fwd_rtrn_cols)
    if 'group' in data.columns:
        essential_cols.append('group')

    ic_spearman_list = []
    ic_pearson_list = []
    for f in factors:
        df = data[essential_cols + [f]].copy()
        df = df.rename(columns={f: 'factor'})

        ic_tear_sheet = os.path.join(output_dir, f"ic_tear_sheet_{f}.png")
        ic_result = information_analysis_wrapper(data=df,
                                                group_neutral=group_neutral,
                                                by_group=by_group,
                                                tables_as_figures=tables_as_figures,
                                                tear_sheet_filepath=ic_tear_sheet,
                                                lag=lag)
        ic_result['ic_spearman'].insert(0, 'factor', f)
        ic_result['ic_pearson'].insert(0, 'factor', f)
        ic_spearman_list.append(ic_result['ic_spearman'])
        ic_pearson_list.append(ic_result['ic_pearson'])

    result['ic_spearman'] = pd.concat(ic_spearman_list, axis=0)
    result['ic_pearson'] = pd.concat(ic_pearson_list, axis=0)

    # return & turnover analysis
    fwd_rtrn_data = data[fwd_rtrn_cols].copy()
    if 'group' in data.columns:
        grp_by_series = data['group']
    else:
        grp_by_series = None

    return_summary_list = []
    mean_return_by_q_list = []
    std_err_by_q_list = []
    turnover_list = []
    factor_autocorr_list = []
    for f in factors:
        df = data[[f]].copy()
        df = df.rename(columns={f: 'factor'})

        clean_data = utils.get_clean_factor(factor=df,
                                                      forward_returns=fwd_rtrn_data,
                                                      groupby=grp_by_series,
                                                      binning_by_group=binning_by_group,
                                                      quantiles=quantiles,
                                                      bins=bins)

        rtrn_tear_sheet = os.path.join(output_dir, f"rtrn_tear_sheet_{f}.png")
        rtrn_result = return_analysis_wrapper(data=clean_data,
                                                                long_short=long_short,
                                                                group_neutral=group_neutral,
                                                                by_group=by_group,
                                                                tables_as_figures=tables_as_figures,
                                                                tear_sheet_filepath=rtrn_tear_sheet,
                                                                periods_per_year=periods_per_year,
                                                                equal_weight=equal_weight)
        summary = rtrn_result['return_summary'].copy()
        summary.insert(0, 'factor', f)
        return_summary_list.append(summary)
        rtrn_result['mean_return_by_q'].insert(0, 'factor', f)
        rtrn_result['std_err_by_q'].insert(0, 'factor', f)
        mean_return_by_q_list.append(rtrn_result['mean_return_by_q'])
        std_err_by_q_list.append(rtrn_result['std_err_by_q'])

        turnover_tear_sheet = os.path.join(output_dir, f"turnover_tear_sheet_{f}.png")
        turnover_result = turnover_analysis_wrapper(data=clean_data,
                                                                      turnover_period=turnover_period,
                                                                      period_unit=period_unit,
                                                                      tables_as_figures=tables_as_figures,
                                                                      tear_sheet_filepath=turnover_tear_sheet,
                                                                      turnover_period_labels=turnover_period_labels)
        turnover = turnover_result['turnover'].reset_index(drop=False)
        turnover.insert(0, 'factor', f)
        turnover_list.append(turnover)
        factor_autocorr = turnover_result['factor_autocorr'].reset_index(drop=False)
        factor_autocorr.insert(0, 'factor', f)
        factor_autocorr_list.append(factor_autocorr)

    result['return_summary'] = pd.concat(return_summary_list, axis=0)
    result['mean_return_by_q'] = pd.concat(mean_return_by_q_list, axis=0)
    result['std_err_by_q'] = pd.concat(std_err_by_q_list, axis=0)
    result['turnover'] = pd.concat(turnover_list, axis=0)
    result['factor_autocorr'] = pd.concat(factor_autocorr_list, axis=0)

    return result
