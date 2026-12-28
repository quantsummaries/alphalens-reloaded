#
# Copyright 2017 Quantopian, Inc.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from collections.abc import Mapping
from numbers import Real

import pandas as pd
import numpy as np
import warnings
from typing import Optional, Union, Literal, Sequence, Tuple

import empyrical as ep
from pandas.tseries.offsets import BDay
from scipy import stats
from statsmodels.regression.linear_model import OLS
from statsmodels.tools.tools import add_constant
from . import utils


def _reindex_to_freq(result, freq):
    """Attach frequency metadata without changing observations."""
    if freq is None:
        return result
    try:
        new_index = pd.DatetimeIndex(result.index, freq=freq, copy=True)
    except ValueError:
        return result
    reindexed = result.copy()
    reindexed.index = new_index
    return reindexed


def factor_information_coefficient(
    factor_data: pd.DataFrame,
    group_adjust: bool = False,
    by_group: bool = False,
    ic_type: str = "spearman",
) -> pd.DataFrame:
    """
    Computes the Spearman Rank Correlation or Pearson Correlation based Information Coefficient (IC)
    between factor values and N period forward returns for each period in the factor index.

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to, and
        (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    group_adjust : bool
        Demean forward returns by group before computing IC, so that the result reflects factor skill beyond group-level
        effects and ICs across groups can be compared. Defaults to False as forward returns are often residual returns,
        which are already group-neutral.
    by_group : bool
        Whether to compute IC statistics separately for each group instead of only one pooled summary
        across all assets. It does not change the IC computation method; it changes how results are broken out and
        displayed. Defaults to False unless the factor data has the 'group' column.
    ic_type : str
        Type of information coefficient to compute ("spearman" or "pearson").

    Returns
    -------
    ic : pd.DataFrame
        Spearman Rank correlation or Pearson correlation between factor and
        provided forward returns; indexed by 'date' with columns like '1D', '2D', etc..
    """

    def _safe_corr(
        x: pd.Series, f: pd.Series, method: Literal["spearman", "pearson"]
    ) -> float:
        valid = pd.concat([x, f], axis=1).dropna()
        if len(valid) < 2:
            return np.nan
        x_valid = valid.iloc[:, 0]
        f_valid = valid.iloc[:, 1]
        if x_valid.nunique() <= 1 or f_valid.nunique() <= 1:
            return np.nan
        if method == "spearman":
            return stats.spearmanr(x_valid, f_valid)[0]
        elif method == "pearson":
            return stats.pearsonr(x_valid, f_valid)[0]
        else:
            raise ValueError(f"Invalid correlation method {method}. Use 'spearman' or 'pearson'.")

    def src_ic_spearman(group: pd.DataFrame) -> pd.Series:
        f = group["factor"]
        _ic = group[utils.get_forward_returns_columns(factor_data.columns)].apply(
            lambda x: _safe_corr(x, f, "spearman")
        )
        return _ic

    def src_ic_pearson(group: pd.DataFrame) -> pd.Series:
        f = group["factor"]
        _ic = group[utils.get_forward_returns_columns(factor_data.columns)].apply(
            lambda x: _safe_corr(x, f, "pearson")
        )
        return _ic

    date_idx = factor_data.index.names.index("date")
    freq = getattr(factor_data.index.levels[date_idx], "freq", None)

    factor_data = factor_data.copy()

    grouper = [factor_data.index.get_level_values("date")]

    if group_adjust:
        factor_data = utils.demean_forward_returns(factor_data, grouper + ["group"])
    if by_group:
        grouper.append("group")

    if ic_type == "spearman":
        ic = factor_data.groupby(grouper, observed=True).apply(src_ic_spearman, include_groups=False)
    elif ic_type == "pearson":
        ic = factor_data.groupby(grouper, observed=True).apply(src_ic_pearson, include_groups=False)
    else:
        raise ValueError("Invalid information coefficient type. Use 'spearman' or 'pearson'.")

    if by_group:
        return ic
    else:
        return _reindex_to_freq(ic, freq)


def mean_information_coefficient(
    factor_data: pd.DataFrame,
    group_adjust: bool = False,
    by_group: bool = False,
    by_time: Optional[str] = None,
    ic_type: Literal["spearman", "pearson"] = "spearman",
) -> Union[pd.DataFrame, pd.Series]:
    """
    Get the mean information coefficient of specified groups.
    Answers questions like:
    What is the mean IC for each month?
    What is the mean IC for each group for our whole timerange?
    What is the mean IC for each group, each week?

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to, and
        (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    group_adjust : bool
        Demean forward returns by group before computing IC.
    by_group : bool
        If True, take the mean IC for each group.
    by_time : str (pd time_rule), optional
        Time window to use when taking mean IC.
        See http://pandas.pydata.org/pandas-docs/stable/timeseries.html
        for available options.

    ic_type : str, optional
        Correlation method: "spearman" (default) or "pearson".

    Returns
    -------
    ic : pd.DataFrame
        Mean correlation using the selected method between factor and provided
        forward price movement windows.
    """

    ic = factor_information_coefficient(
        factor_data, group_adjust, by_group, ic_type=ic_type
    )

    grouper = []
    if by_time is not None:
        grouper.append(pd.Grouper(freq=by_time))
    if by_group:
        grouper.append("group")

    if len(grouper) == 0:
        ic = ic.mean()

    else:
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message="The 'generic' unit for NumPy timedelta is deprecated.*",
                category=DeprecationWarning,
            )
            ic = (
                ic.reset_index()
                .set_index("date")
                .groupby(grouper, observed=False)
                .mean()
            )

    return ic


def factor_weights(
    factor_data: pd.DataFrame,
    demeaned: bool = True,
    group_adjust: bool = False,
    equal_weight: bool = False,
) -> pd.Series:
    """
    Computes asset weights by factor values and dividing by the sum of their
    absolute value (achieving gross leverage of 1 when positions are available).
    Positive factor values produce positive weights and negative values produce
    negative weights, after any requested centering.

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to, and
        (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    demeaned : bool
        Should this computation happen on a long short portfolio? if True,
        weights are computed by demeaning factor values and dividing by the sum
        of their absolute value (achieving gross leverage of 1). The sum of
        positive weights will be the same as the negative weights (absolute
        value), suitable for a dollar neutral long-short portfolio. Defaults to True.
    group_adjust : bool
        Should this computation happen on a group neutral portfolio? If True,
        compute group neutral weights: each active group will weight the same and
        if 'demeaned' is enabled the factor values demeaning will occur on the
        group level.
    equal_weight : bool, optional
        If True the assets will be equal-weighted instead of factor-weighted.
        If demeaned is True, assets above the median receive positive weights
        and assets below the median receive negative weights, with equal total
        weight on each side. Assets equal to the median receive zero weight.
        If either side is empty, all weights for that date (or date/group when
        group_adjust is True) are zero. Active groups then share the gross
        exposure equally; inactive groups remain at zero.

    Returns
    -------
    returns : pd.Series
        Assets weighted by factor value.
    """

    def to_weights(group, _demeaned, _equal_weight):

        if _equal_weight:
            group = group.copy()

            if _demeaned:
                # top assets positive weights, bottom ones negative
                group = group - group.median()

            negative_mask = group < 0
            group[negative_mask] = -1.0
            positive_mask = group > 0
            group[positive_mask] = 1.0

            if _demeaned:
                # positive weights must equal negative weights
                if not negative_mask.any() or not positive_mask.any():
                    return group * 0.0
                group[negative_mask] /= negative_mask.sum()
                group[positive_mask] /= positive_mask.sum()

        elif _demeaned:
            # A constant decimal can leave a nonzero rounding residual after
            # subtracting its mean. Never normalize that noise into exposure.
            if group.nunique() <= 1:
                return group * 0.0
            group = group - group.mean()

        gross = group.abs().sum()
        if gross == 0 or pd.isna(gross):
            return group * 0.0
        return group / gross

    grouper = [factor_data.index.get_level_values("date")]
    if group_adjust:
        grouper.append("group")

    weights = factor_data.groupby(grouper, group_keys=False, observed=True)[
        "factor"
    ].apply(to_weights, demeaned, equal_weight)

    if group_adjust:
        weights = weights.groupby(level="date", group_keys=False).apply(
            to_weights, False, False
        )

    return weights


def factor_returns(
    factor_data: pd.DataFrame,
    demeaned: bool = True,
    group_adjust: bool = False,
    equal_weight: bool = False,
    by_asset: bool = False,
) -> pd.DataFrame:
    """
    Computes period wise returns for portfolio weighted by factor
    values.

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to, and
        (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    demeaned : bool
        Control how to build factor weights
        -- see performance.factor_weights for a full explanation
    group_adjust : bool
        Control how to build factor weights
        -- see performance.factor_weights for a full explanation
    equal_weight : bool, optional
        Control how to build factor weights
        -- see performance.factor_weights for a full explanation
    by_asset: bool, optional
        If True, returns are reported separately for each asset.

    Returns
    -------
    returns : pd.DataFrame
        Period wise factor returns
    """

    date_idx = factor_data.index.names.index("date")
    freq = factor_data.index.levels[date_idx].freq

    weights = factor_weights(factor_data, demeaned, group_adjust, equal_weight)

    s = utils.get_forward_returns_columns(factor_data.columns)
    weighted_returns = factor_data[s].multiply(weights, axis=0)

    if by_asset:
        returns = weighted_returns
    else:
        # requires at least one weighted return
        # otherwise returns np.nan
        returns = _reindex_to_freq(
            weighted_returns.groupby(level="date").sum(min_count=1), freq
        )

    return returns


def factor_alpha_beta(
    factor_data: pd.DataFrame,
    returns: Optional[Union[pd.DataFrame, pd.Series]] = None,
    demeaned: bool = True,
    group_adjust: bool = False,
    equal_weight: bool = False,
    periods_per_year: Optional[Union[float, Mapping[str, float]]] = None,
) -> pd.DataFrame:
    """
    Compute annualized alpha, beta, and their OLS t-statistics.

    Regress period-wise portfolio returns on an intercept and the period-wise
    universe mean return. T-statistics test the per-period intercept and slope
    against zero using conventional OLS standard errors; they are not annualized.

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to, and
        (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    returns : pd.DataFrame or pd.Series, optional
        Period wise factor returns. If this is None then it will be computed
        with 'factor_returns' function and the passed flags: 'demeaned',
        'group_adjust', 'equal_weight'
        A Series name identifies its forward-return horizon. An unnamed Series
        is accepted only when factor_data has exactly one return horizon.
    demeaned : bool
        Control how to build factor returns used for alpha/beta computation
        -- see performance.factor_return for a full explanation
    group_adjust : bool
        Control how to build factor returns used for alpha/beta computation
        -- see performance.factor_return for a full explanation
    equal_weight : bool, optional
        Control how to build factor returns used for alpha/beta computation
        -- see performance.factor_return for a full explanation

    periods_per_year : float or mapping[str, float], optional
        Number of non-overlapping return periods compounded per year. A scalar
        applies to all forward return columns; a mapping must provide every column.
        For one intraday trade per session use 252; for one trade every two
        sessions use 126. Values must be finite and positive. If None, preserve
        the duration-based default of 252 days divided by each column's horizon.
        This override affects annualized alpha only, not beta or other statistics.

    Returns
    -------
    alpha_beta : pd.DataFrame
        Rows are 'Ann. alpha', 't-stat(alpha)', 'beta', and 't-stat(beta)',
        with one column per forward-return horizon. The alpha t-statistic
        refers to the per-period intercept, before annualization. No robust
        or Newey-West covariance adjustment is applied. Undefined statistics
        are NaN, including t-statistics with no residual degrees of freedom.
    """

    if returns is None:
        returns = factor_returns(factor_data, demeaned, group_adjust, equal_weight)

    universe_ret = (
        factor_data.groupby(level="date")[
            utils.get_forward_returns_columns(factor_data.columns)
        ]
        .mean()
        .reindex(returns.index, axis=0)
    )

    if isinstance(returns, pd.Series):
        horizon = returns.name
        if horizon is None:
            if len(universe_ret.columns) != 1:
                raise ValueError("An unnamed returns Series requires exactly one forward-return horizon")
            horizon = universe_ret.columns[0]
        if horizon not in universe_ret.columns:
            raise ValueError(f"Unknown return horizon {horizon!r}")
        returns = returns.to_frame(name=horizon)

    annualization = {}
    for period in returns.columns:
        if periods_per_year is None:
            annualization[period] = (
                utils._coerce_timedelta_days(252) / utils._coerce_timedelta(str(period))
            )
            continue
        if isinstance(periods_per_year, Mapping):
            if period not in periods_per_year:
                raise ValueError(f"periods_per_year is missing forward return column {period!r}")
            value = periods_per_year[period]
        else:
            value = periods_per_year
        if (
            isinstance(value, bool)
            or not isinstance(value, Real)
            or not np.isfinite(value)
            or value <= 0
        ):
            raise ValueError("periods_per_year must contain finite positive numbers")
        annualization[period] = float(value)

    alpha_beta = pd.DataFrame(
        index=["Ann. alpha", "t-stat(alpha)", "beta", "t-stat(beta)"],
        columns=returns.columns,
        dtype=float,
    )
    for period in returns.columns.values:
        x = universe_ret[period].values
        y = returns[period].values
        valid = np.isfinite(x) & np.isfinite(y)
        if not valid.any():
            # A missing horizon must not prevent other horizons from fitting.
            continue
        x = add_constant(x[valid])

        reg_fit = OLS(y[valid], x).fit()
        try:
            alpha, beta = reg_fit.params
        except ValueError:
            # Keep all four rows undefined when an intercept/slope pair is absent.
            continue
        else:
            freq_adjust = annualization[period]

            alpha_beta.loc["Ann. alpha", period] = (1 + alpha) ** freq_adjust - 1
            alpha_beta.loc["beta", period] = beta
            if reg_fit.df_resid > 0:
                with np.errstate(divide="ignore", invalid="ignore"):
                    alpha_beta.loc[["t-stat(alpha)", "t-stat(beta)"], period] = (
                        reg_fit.tvalues
                    )

    return alpha_beta


def cumulative_returns(returns: pd.Series) -> pd.Series:
    """
    Computes cumulative returns from simple daily returns.

    Parameters
    ----------
    returns: pd.Series
        pd.Series containing daily factor returns (i.e. '1D' returns).

    Returns
    -------
    Cumulative returns series : pd.Series
        Example:
            2015-01-05   1.001310
            2015-01-06   1.000805
            2015-01-07   1.001092
            2015-01-08   0.999200
    """

    return ep.cum_returns(returns, starting_value=1)


def positions(
    weights: pd.Series,
    period: Union[pd.Timedelta, str],
    freq: Optional[pd.DateOffset] = None,
) -> pd.DataFrame:
    """
    Build a time series of portfolio asset positions from factor weights.

    Parameters
    ----------
    weights: pd.Series
        Series of factor weights indexed by ``(date, asset)``. Each timestamp
        contributes one allocation vector that remains active for ``period``.
        See ``factor_weights`` for details on weight construction.
    period: pandas.Timedelta or string
        Holding period for each allocation (for example ``'1D'``, ``'30m'``,
        ``'3h'``, ``'1D1h'``). Accepts a ``Timedelta`` or any string accepted
        by ``pd.Timedelta``.
    freq : pandas DateOffset, optional
        Trading calendar offset used to compute allocation expiry timestamps.
        If omitted, uses ``weights.index.freq``; if unavailable, falls back to
        ``BDay`` and emits a warning.

    Returns
    -------
    pd.DataFrame
        Portfolio positions with timestamps on the index and assets on the
        columns. At each timestamp, all still-active allocations are summed and
        then normalized to gross leverage 1 when nonzero. Expired allocations
        are dropped at their expiry timestamp. Missing values are filled with 0.
        This function returns fractional exposures only; it does not add cash
        or convert to dollar positions.
    """

    weights = weights.unstack()

    if not isinstance(period, pd.Timedelta):
        period = utils._coerce_timedelta(period)

    if freq is None:
        freq = weights.index.freq

    if freq is None:
        freq = BDay()
        warnings.warn("'freq' not set, using business day calendar", UserWarning)

    #
    # weights index contains factor computation timestamps, then add returns
    # timestamps too (factor timestamps + period) and save them to 'full_idx'
    # 'full_idx' index will contain an entry for each point in time the weights
    # change and hence they have to be re-computed
    #
    trades_idx = weights.index.copy()
    returns_idx = utils.add_custom_calendar_timedelta(trades_idx, period, freq)
    weights_idx = trades_idx.union(returns_idx)
    # Remove duplicated dates when trading dates include weekend timestamps.
    weights_idx = weights_idx.drop_duplicates()

    #
    # Compute portfolio weights for each point in time contained in the index
    #
    portfolio_weights = pd.DataFrame(
        index=weights_idx, columns=weights.columns, dtype=float
    )
    active_weights = []

    for curr_time in weights_idx:

        #
        # fetch new weights that become available at curr_time and store them
        # in active weights
        #
        if curr_time in weights.index:
            assets_weights = weights.loc[curr_time]
            expire_ts = utils.add_custom_calendar_timedelta(curr_time, period, freq)
            active_weights.append((expire_ts, assets_weights))

        #
        # remove expired entry in active_weights (older than 'period')
        #
        active_weights = [
            (expiry, allocation)
            for expiry, allocation in active_weights
            if expiry > curr_time
        ]

        if not active_weights:
            continue
        #
        # Compute total weights for curr_time and store them
        #
        tot_weights = [w for (ts, w) in active_weights]
        tot_weights = pd.concat(tot_weights, axis=1)
        tot_weights = tot_weights.sum(axis=1)
        tot_weights /= tot_weights.abs().sum()

        portfolio_weights.loc[curr_time] = tot_weights

    return portfolio_weights.fillna(0)


def mean_return_by_quantile(
    factor_data: pd.DataFrame,
    by_date: bool = False,
    by_group: bool = False,
    demeaned: bool = True,
    group_adjust: bool = False,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Computes mean returns for factor quantiles across
    provided forward returns columns.

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to, and
        (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    by_date : bool
        If True, compute quantile bucket returns separately for each date.
    by_group : bool
        If True, compute quantile bucket returns separately for each group. Defaults to False unless the factor data
        has the 'group' column.
    demeaned : bool
        Compute demeaned mean returns across the entire universe per date (long short portfolio). Defaults to True.
    group_adjust : bool
        Returns demeaning will occur on the group level. When this flag is True, forward return demeaning occurs, at
        group level, regardless the value of 'demean' flag. Defaults to False unless the factor data has the 'group'
        column.

    Returns
    -------
    mean_ret : pd.DataFrame
        Mean period wise returns by specified factor quantile.
    std_error_ret : pd.DataFrame
        Standard error of returns by specified quantile.
    """

    if group_adjust:
        if "group" not in factor_data.columns:
            raise ValueError("group_adjust=True requires a 'group' column in factor_data")
        grouper = [factor_data.index.get_level_values("date")] + ["group"]
        factor_data = utils.demean_forward_returns(factor_data, grouper)
    elif demeaned:
        factor_data = utils.demean_forward_returns(factor_data)
    else:
        factor_data = factor_data.copy()

    if "factor_quantile" not in factor_data.columns:
        raise ValueError("factor_data must contain a 'factor_quantile' column")
    grouper = ["factor_quantile", factor_data.index.get_level_values("date")]

    if by_group:
        if "group" not in factor_data.columns:
            raise ValueError("by_group=True requires a 'group' column in factor_data")
        grouper.append("group")

    group_stats = factor_data.groupby(grouper, observed=True)[
        utils.get_forward_returns_columns(factor_data.columns)
    ].agg(["mean", "std", "count"])

    mean_ret = group_stats.T.xs("mean", level=1).T

    if not by_date:
        grouper = [mean_ret.index.get_level_values("factor_quantile")]
        if by_group:
            grouper.append(mean_ret.index.get_level_values("group"))
        group_stats = mean_ret.groupby(grouper, observed=True).agg(["mean", "std", "count"])
        mean_ret = group_stats.T.xs("mean", level=1).T

    std_error_ret = group_stats.T.xs("std", level=1).T / np.sqrt(
        group_stats.T.xs("count", level=1).T
    )

    return mean_ret, std_error_ret


def compute_mean_returns_spread(
    mean_returns: pd.DataFrame,
    upper_quant: int,
    lower_quant: int,
    std_err: Optional[pd.DataFrame] = None,
) -> Tuple[pd.DataFrame, Optional[pd.DataFrame]]:
    """
    Computes the difference between the mean returns of
    two quantiles. Optionally, computes the standard error
    of this difference.

    Parameters
    ----------
    mean_returns : pd.DataFrame
        DataFrame of mean period wise returns by quantile.
        MultiIndex containing date and quantile.
        See mean_return_by_quantile.
    upper_quant : int
        Quantile of mean return from which we
        wish to subtract lower quantile mean return.
    lower_quant : int
        Quantile of mean return we wish to subtract
        from upper quantile mean return.
    std_err : pd.DataFrame, optional
        Period wise standard error in mean return by quantile.
        Takes the same form as mean_returns.

    Returns
    -------
    mean_return_difference : pd.Series
        Period wise difference in quantile returns.
    joint_std_err : pd.Series
        Period wise standard error of the difference in quantile returns.
        if std_err is None, this will be None
    """

    mean_return_difference = mean_returns.xs(
        upper_quant, level="factor_quantile"
    ) - mean_returns.xs(lower_quant, level="factor_quantile")
    # Report spread at 100% gross leverage (50% long, 50% short).
    mean_return_difference = mean_return_difference / 2.0

    if std_err is None:
        joint_std_err = None
    else:
        std1 = std_err.xs(upper_quant, level="factor_quantile")
        std2 = std_err.xs(lower_quant, level="factor_quantile")
        joint_std_err = np.sqrt(std1**2 + std2**2) / 2.0

    return mean_return_difference, joint_std_err


def quantile_turnover(
    quantile_factor: pd.Series,
    quantile: int,
    period: int = 1,
) -> pd.Series:
    """
    Computes the proportion of names in a factor quantile that were
    not in that quantile in the previous period.

    Parameters
    ----------
    quantile_factor : pd.Series
        DataFrame with date, asset and factor quantile.
    quantile : int
        Quantile on which to perform turnover analysis.
    period: int, optional
        Number of days over which to calculate the turnover.

    Returns
    -------
    quant_turnover : pd.Series
        Period by period turnover for that quantile. Empty current quantiles
        and missing comparisons are NaN. Re-entry after an observed empty
        quantile counts as entirely new membership.
    """

    # keep DateTimeIndex frequency information
    date_idx = quantile_factor.index.names.index("date")
    freq = getattr(quantile_factor.index.levels[date_idx], "freq", None)

    # Include observed dates with no members, while leaving unobserved dates
    # missing when frequency alignment inserts them.
    quant_name_sets = quantile_factor.groupby(level="date").apply(
        lambda x: set(x[x == quantile].index.get_level_values("asset"))
    )
    if freq is not None:
        quant_name_sets = quant_name_sets.asfreq(freq)
    previous = quant_name_sets.shift(periods=period)
    values = [
        len(current - prior) / len(current)
        if isinstance(current, set) and current and isinstance(prior, set)
        else np.nan
        for current, prior in zip(quant_name_sets, previous)
    ]
    return pd.Series(values, index=quant_name_sets.index, name=quantile, dtype=float)


def factor_rank_autocorrelation(
    factor_data: pd.DataFrame,
    period: int = 1,
) -> pd.Series:
    """
    Computes autocorrelation of mean factor ranks in specified time spans.
    We must compare period to period factor ranks rather than factor values
    to account for systematic shifts in the factor values of all names or names
    within a group. This metric is useful for measuring the turnover of a
    factor. If the value of a factor for each name changes randomly from period
    to period, we'd expect an autocorrelation of 0.

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to, and
        (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    period: int, optional
        Number of days over which to calculate the turnover.

    Returns
    -------
    autocorr : pd.Series
        Rolling 1 period (defined by time_rule) autocorrelation of
        factor values.
    """
    # grouper = [factor_data.index.get_level_values('date')]

    date_idx = factor_data.index.names.index("date")
    freq = getattr(factor_data.index.levels[date_idx], "freq", None)

    if freq is not None:
        asset_ranks_by_day = (
            factor_data.groupby(level="date")["factor"]
            .rank()
            .reset_index()
            .pivot(index="date", columns="asset", values="factor")
            .asfreq(freq)
        )
    else:
        asset_ranks_by_day = (
            factor_data.groupby(level="date")["factor"]
            .rank()
            .reset_index()
            .pivot(index="date", columns="asset", values="factor")
        )

    # asset_factor_rank = ranks

    asset_shifted = asset_ranks_by_day.shift(period)

    return (
        asset_ranks_by_day.corrwith(asset_shifted, axis=1).rename(period) if freq is None else asset_ranks_by_day.corrwith(asset_shifted, axis=1).rename(period).asfreq(freq)
    )


def common_start_returns(
    factor: pd.DataFrame,
    returns: pd.DataFrame,
    before: int,
    after: int,
    cumulative: bool = False,
    mean_by_date: bool = False,
    demean_by: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """
    A date and equity pair is extracted from each index row in the factor
    dataframe and for each of these pairs a return series is built starting
    from 'before' the date and ending 'after' the date specified in the pair.
    All those returns series are then aligned to a common index (-before to
    after) and returned as a single DataFrame

    Parameters
    ----------
    factor : pd.DataFrame
        DataFrame with at least date and equity as index, the columns are
        irrelevant
    returns : pd.DataFrame
        A wide form Pandas DataFrame indexed by date with assets in the
        columns. Returns data should span the factor analysis time period
        plus/minus an additional buffer window corresponding to after/before
        period parameters.
    before:
        How many returns to load before factor date
    after:
        How many returns to load after factor date
    cumulative: bool, optional
        Whether the input contains cumulative wealth (e.g. starting at 1).
        Otherwise compound the supplied simple daily returns first. Each
        asset's window is rebased to zero at the event date before demeaning
        or averaging. A zero event-date wealth produces undefined values.
    mean_by_date: bool, optional
        If True, compute mean returns for each date and return that
        instead of a return series for each asset
    demean_by: pd.DataFrame, optional
        DataFrame with at least date and equity as index, the columns are
        irrelevant. For each date a list of equities is extracted from
        'demean_by' index and used as universe to compute demeaned mean
        returns (long short portfolio)

    Returns
    -------
    aligned_returns : pd.DataFrame
        Dataframe containing returns series for each factor aligned to the same
        index: -before to after
    """
    if not cumulative:
        returns = returns.apply(cumulative_returns, axis=0)

    all_returns = []

    for timestamp, df in factor.groupby(level="date"):

        equities = df.index.get_level_values("asset")

        try:
            day_zero_index = returns.index.get_loc(timestamp)
        except KeyError:
            continue

        starting_index = max(day_zero_index - before, 0)
        ending_index = min(day_zero_index + after + 1, len(returns.index))

        equities_slice = set(equities)
        if demean_by is not None:
            demean_equities = demean_by.loc[timestamp].index.get_level_values("asset")
            equities_slice |= set(demean_equities)

        series = returns.loc[
            returns.index[starting_index:ending_index], list(equities_slice)
        ]
        # Normalize each asset before averaging or subtracting its benchmark.
        # Zero wealth cannot define an event-relative return.
        baseline = returns.loc[timestamp, list(equities_slice)].replace(0, np.nan)
        series = series.div(baseline, axis="columns").sub(1)
        series.index = range(
            starting_index - day_zero_index, ending_index - day_zero_index
        )

        if demean_by is not None:
            mean = series.loc[:, demean_equities].mean(axis=1)
            series = series.loc[:, equities]
            series = series.sub(mean, axis=0)
        else:
            series = series.loc[:, equities]

        if mean_by_date:
            series = series.mean(axis=1)

        all_returns.append(series)

    return pd.concat(all_returns, axis=1)


def average_cumulative_return_by_quantile(
    factor_data: pd.DataFrame,
    returns: pd.DataFrame,
    periods_before: int = 10,
    periods_after: int = 15,
    demeaned: bool = True,
    group_adjust: bool = False,
    by_group: bool = False,
    cumulative: bool = False,
) -> pd.DataFrame:
    """
    Plots average cumulative returns by factor quantiles in the period range
    defined by -periods_before to periods_after

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to, and
        (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    returns : pd.DataFrame
        A wide form Pandas DataFrame indexed by date with assets in the
        columns, containing simple daily returns unless cumulative=True.
        Returns data should span the factor analysis time period
        plus/minus an additional buffer window corresponding to periods_after/
        periods_before parameters.
    periods_before : int, optional
        How many periods before factor to plot
    periods_after  : int, optional
        How many periods after factor to plot
    demeaned : bool, optional
        Compute demeaned mean returns (long short portfolio)
    group_adjust : bool
        Returns demeaning will occur on the group level (group
        neutral portfolio)
    by_group : bool
        If True, compute cumulative returns separately for each group
    cumulative : bool, optional
        If True, returns contains cumulative wealth rather than simple daily
        returns. Otherwise compound simple daily returns first. Both input
        forms are rebased to zero at each event date.

    Returns
    -------
    cumulative returns and std deviation : pd.DataFrame
        A MultiIndex DataFrame indexed by quantile (level 0) and mean/std
        (level 1) and the values on the columns in range from
        -periods_before to periods_after
        If by_group=True the index will have an additional 'group' level
        ::
            ---------------------------------------------------
                        |       | -2  | -1  |  0  |  1  | ...
            ---------------------------------------------------
              quantile  |       |     |     |     |     |
            ---------------------------------------------------
                        | mean  |  x  |  x  |  x  |  x  |
                 1      ---------------------------------------
                        | std   |  x  |  x  |  x  |  x  |
            ---------------------------------------------------
                        | mean  |  x  |  x  |  x  |  x  |
                 2      ---------------------------------------
                        | std   |  x  |  x  |  x  |  x  |
            ---------------------------------------------------
                ...     |                 ...
            ---------------------------------------------------
    """

    if not cumulative:
        returns = returns.apply(cumulative_returns, axis=0)

    def cumulative_return_around_event(
        q_fact: pd.Series, demean_by: Optional[pd.Series]
    ) -> pd.DataFrame:
        return common_start_returns(
            q_fact,
            returns,
            periods_before,
            periods_after,
            cumulative=True,
            mean_by_date=True,
            demean_by=demean_by,
        )

    def average_cumulative_return(
        q_fact: pd.Series, demean_by: Optional[pd.Series]
    ) -> pd.DataFrame:
        q_returns = cumulative_return_around_event(q_fact, demean_by)
        q_returns.replace([np.inf, -np.inf], np.nan, inplace=True)

        return pd.DataFrame(
            {
                "mean": q_returns.mean(skipna=True, axis=1),
                "std": q_returns.std(skipna=True, axis=1),
            }
        ).T

    if by_group:
        #
        # Compute quantile cumulative returns separately for each group
        # Deman those returns accordingly to 'group_adjust' and 'demeaned'
        #
        returns_bygroup = []

        for group, g_data in factor_data.groupby("group", observed=True):
            g_fq = g_data["factor_quantile"]
            if group_adjust:
                demean_by = g_fq  # demeans at group level
            elif demeaned:
                demean_by = factor_data["factor_quantile"]  # demean by all
            else:
                demean_by = None
            #
            # Align cumulative return from different dates to the same index
            # then compute mean and std
            #
            avgcumret = g_fq.groupby(g_fq).apply(average_cumulative_return, demean_by)
            if len(avgcumret) == 0:
                continue

            avgcumret["group"] = group
            avgcumret.set_index("group", append=True, inplace=True)
            returns_bygroup.append(avgcumret)

        return pd.concat(returns_bygroup, axis=0)

    else:
        #
        # Compute quantile cumulative returns for the full factor_data
        # Align cumulative return from different dates to the same index
        # then compute mean and std
        # Deman those returns accordingly to 'group_adjust' and 'demeaned'
        #
        if group_adjust:
            all_returns = []
            for group, g_data in factor_data.groupby("group", observed=True):
                g_fq = g_data["factor_quantile"]
                avgcumret = g_fq.groupby(g_fq).apply(
                    cumulative_return_around_event, g_fq
                )
                all_returns.append(avgcumret)
            q_returns = pd.concat(all_returns, axis=1)
            q_returns = pd.DataFrame(
                {"mean": q_returns.mean(axis=1), "std": q_returns.std(axis=1)}
            )
            q_returns = q_returns.unstack(level=1)
            try:
                return q_returns.stack(level=0, future_stack=True)
            except TypeError:
                return q_returns.stack(level=0)
        elif demeaned:
            fq = factor_data["factor_quantile"]
            return fq.groupby(fq).apply(average_cumulative_return, fq)
        else:
            fq = factor_data["factor_quantile"]
            return fq.groupby(fq).apply(average_cumulative_return, None)


def factor_cumulative_returns(
    factor_data: pd.DataFrame,
    period: str,
    long_short: bool = True,
    group_neutral: bool = False,
    equal_weight: bool = False,
    quantiles: Optional[Sequence[int]] = None,
    groups: Optional[Sequence[str]] = None,
) -> pd.Series:
    """
    Simulate a portfolio using the factor in input and returns the cumulative
    returns of the simulated portfolio

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to,
        and (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    period : string
        'factor_data' column name corresponding to the 'period' returns to be
        used in the computation of porfolio returns
    long_short : bool, optional
        if True then simulates a dollar neutral long-short portfolio
        - see performance.create_pyfolio_input for more details
    group_neutral : bool, optional
        If True then simulates a group neutral portfolio
        - see performance.create_pyfolio_input for more details
    equal_weight : bool, optional
        Control the assets weights:
        - see performance.create_pyfolio_input for more details
    quantiles: sequence[int], optional
        Use only specific quantiles in the computation. By default all
        quantiles are used
    groups: sequence[string], optional
        Use only specific groups in the computation. By default all groups
        are used

    Returns
    -------
    Cumulative returns series : pd.Series
        Example:
            2015-07-16 09:30:00  -0.012143
            2015-07-16 12:30:00   0.012546
            2015-07-17 09:30:00   0.045350
            2015-07-17 12:30:00   0.065897
            2015-07-20 09:30:00   0.030957
    """
    fwd_ret_cols = utils.get_forward_returns_columns(factor_data.columns)

    if period not in fwd_ret_cols:
        raise ValueError("Period '%s' not found" % period)

    todrop = list(fwd_ret_cols)
    todrop.remove(period)
    portfolio_data = factor_data.drop(todrop, axis=1)

    if quantiles is not None:
        portfolio_data = portfolio_data[
            portfolio_data["factor_quantile"].isin(quantiles)
        ]

    if groups is not None:
        portfolio_data = portfolio_data[portfolio_data["group"].isin(groups)]

    returns = factor_returns(portfolio_data, long_short, group_neutral, equal_weight)

    return cumulative_returns(returns[period])


def factor_positions(
    factor_data: pd.DataFrame,
    period: str,
    long_short: bool = True,
    group_neutral: bool = False,
    equal_weight: bool = False,
    quantiles: Optional[Sequence[int]] = None,
    groups: Optional[Sequence[str]] = None,
) -> pd.DataFrame:
    """
    Simulate a portfolio using the factor in input and returns the assets
    positions as percentage of the total portfolio.

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to,
        and (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    period : string
        'factor_data' column name corresponding to the 'period' returns to be
        used in the computation of porfolio returns
    long_short : bool, optional
        if True then simulates a dollar neutral long-short portfolio
        - see performance.create_pyfolio_input for more details
    group_neutral : bool, optional
        If True then simulates a group neutral portfolio
        - see performance.create_pyfolio_input for more details
    equal_weight : bool, optional
        Control the assets weights:
        - see performance.create_pyfolio_input for more details.
    quantiles: sequence[int], optional
        Use only specific quantiles in the computation. By default all
        quantiles are used
    groups: sequence[string], optional
        Use only specific groups in the computation. By default all groups
        are used

    Returns
    -------
    assets positions : pd.DataFrame
        Assets positions series, datetime on index, assets on columns.
        Example:
            index                 'AAPL'         'MSFT'          cash
            2004-01-09 10:30:00   13939.3800     -14012.9930     711.5585
            2004-01-09 15:30:00       0.00       -16012.9930     411.5585
            2004-01-12 10:30:00   14492.6300     -14624.8700       0.0
            2004-01-12 15:30:00   14874.5400     -15841.2500       0.0
            2004-01-13 10:30:00   -13853.2800    13653.6400      -43.6375
    """
    fwd_ret_cols = utils.get_forward_returns_columns(factor_data.columns)

    if period not in fwd_ret_cols:
        raise ValueError("Period '%s' not found" % period)

    todrop = list(fwd_ret_cols)
    todrop.remove(period)
    portfolio_data = factor_data.drop(todrop, axis=1)

    if quantiles is not None:
        portfolio_data = portfolio_data[
            portfolio_data["factor_quantile"].isin(quantiles)
        ]

    if groups is not None:
        portfolio_data = portfolio_data[portfolio_data["group"].isin(groups)]

    weights = factor_weights(portfolio_data, long_short, group_neutral, equal_weight)

    return positions(weights, period, freq=portfolio_data.index.levels[0].freq)


def create_pyfolio_input(
    factor_data: pd.DataFrame,
    period: str,
    capital: Optional[Real] = None,
    long_short: bool = True,
    group_neutral: bool = False,
    equal_weight: bool = False,
    quantiles: Optional[Sequence[int]] = None,
    groups: Optional[Sequence[str]] = None,
    benchmark_period: str = "1D",
) -> Tuple[pd.Series, pd.DataFrame, Optional[pd.Series]]:
    """
    Simulate a portfolio using the input factor and returns the portfolio
    performance data properly formatted for Pyfolio analysis.

    For more details on how this portfolio is built see:
    - performance.cumulative_returns (how the portfolio returns are computed)
    - performance.factor_weights (how assets weights are computed)

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to,
        and (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    period : string
        'factor_data' column name corresponding to the 'period' returns to be
        used in the computation of porfolio returns
    capital : float, optional
        If set, then compute 'positions' in dollar amount instead of percentage
    long_short : bool, optional
        if True enforce a dollar neutral long-short portfolio: asset weights
        will be computed by demeaning factor values and dividing by the sum of
        their absolute value (achieving gross leverage of 1) which will cause
        the portfolio to hold both long and short positions and the total
        weights of both long and short positions will be equal.
        If False the portfolio weights will be computed dividing the factor
        values and  by the sum of their absolute value (achieving gross
        leverage of 1). Positive factor values will generate long positions and
        negative factor values will produce short positions so that a factor
        with only posive values will result in a long only portfolio.
    group_neutral : bool, optional
        If True simulates a group neutral portfolio: the portfolio weights
        will be computed so that each group will weigh the same.
        if 'long_short' is enabled the factor values demeaning will occur on
        the group level resulting in a dollar neutral, group neutral,
        long-short portfolio.
        If False group information will not be used in weights computation.
    equal_weight : bool, optional
        if True the assets will be equal-weighted. If long_short is True then
        the factor universe will be split in two equal sized groups with the
        top assets in long positions and bottom assets in short positions.
        if False the assets will be factor-weighed, see 'long_short' argument
    quantiles: sequence[int], optional
        Use only specific quantiles in the computation. By default all
        quantiles are used
    groups: sequence[string], optional
        Use only specific groups in the computation. By default all groups
        are used
    benchmark_period : string, optional
        By default benchmark returns are computed as the factor universe mean
        daily returns but 'benchmark_period' allows to choose a 'factor_data'
        column corresponding to the returns to be used in the computation of
        benchmark returns. More generally benchmark returns are computed as the
        factor universe returns traded at 'benchmark_period' frequency, equal
        weighting and long only


    Returns
    -------
     returns : pd.Series
        Daily returns of the strategy, noncumulative.
         - Time series with decimal returns.
         - Example:
            2015-07-16    -0.012143
            2015-07-17    0.045350
            2015-07-20    0.030957
            2015-07-21    0.004902

     positions : pd.DataFrame
        Time series of dollar amount (or percentage when 'capital' is not
        provided) invested in each position and cash.
         - Days where stocks are not held can be represented by 0.
         - Non-working capital is labelled 'cash'
         - Example:
            index         'AAPL'         'MSFT'          cash
            2004-01-09    13939.3800     -14012.9930     711.5585
            2004-01-12    14492.6300     -14624.8700     27.1821
            2004-01-13    -13853.2800    13653.6400      -43.6375


     benchmark : pd.Series
        Benchmark returns computed as the factor universe mean daily returns.

    """

    #
    # Build returns:
    # we don't know the frequency at which the factor returns are computed but
    # pyfolio wants daily returns. So we compute the cumulative returns of the
    # factor, then resample it at 1 day frequency and finally compute daily
    # returns
    #
    cumrets = factor_cumulative_returns(
        factor_data,
        period,
        long_short,
        group_neutral,
        equal_weight,
        quantiles,
        groups,
    )
    cumrets = cumrets.resample("1D").last().ffill()
    returns = cumrets.div(cumrets.shift(1, fill_value=1.0)).sub(1)

    #
    # Build positions. As pyfolio asks for daily position we have to resample
    # the positions returned by 'factor_positions' at 1 day frequency, taking
    # the final allocation rather than summing intraday position snapshots.
    #
    positions = factor_positions(
        factor_data,
        period,
        long_short,
        group_neutral,
        equal_weight,
        quantiles,
        groups,
    )
    positions = positions.resample("1D").last().ffill()
    positions = positions.div(positions.abs().sum(axis=1), axis=0).fillna(0)
    positions["cash"] = 1.0 - positions.sum(axis=1)

    # transform percentage positions to dollar positions
    if capital is not None:
        positions = positions.mul(
            cumrets.reindex(positions.index, method="ffill") * capital, axis=0
        )

    #
    #
    #
    # Build benchmark returns as the factor universe mean returns traded at
    # 'benchmark_period' frequency
    #
    fwd_ret_cols = utils.get_forward_returns_columns(factor_data.columns)
    if benchmark_period in fwd_ret_cols:
        benchmark_data = factor_data.copy()
        # make sure no negative positions
        benchmark_data["factor"] = benchmark_data["factor"].abs()
        benchmark_rets = factor_cumulative_returns(
            benchmark_data,
            benchmark_period,
            long_short=False,
            group_neutral=False,
            equal_weight=True,
        )
        benchmark_rets = benchmark_rets.resample("1D").last().ffill()
        benchmark_rets = benchmark_rets.div(
            benchmark_rets.shift(1, fill_value=1.0)
        ).sub(1)
        benchmark_rets.name = "benchmark"
    else:
        benchmark_rets = None

    return returns, positions, benchmark_rets
