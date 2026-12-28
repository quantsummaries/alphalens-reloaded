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

import warnings
import io
from numbers import Integral
from collections.abc import Mapping, Sequence
from typing import Dict, Optional, Tuple, Union
import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import pandas as pd
from PIL import Image

from . import plotting
from . import performance as perf
from . import utils


def _maybe_show():
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="FigureCanvasAgg is non-interactive, and thus cannot be shown",
            category=UserWarning,
        )
        plt.show()


class GridFigure(object):
    """
    It makes life easier with grid plots
    """

    def __init__(self, rows, cols):
        self.rows = rows
        self.cols = cols
        self.fig = plt.figure(figsize=(14, rows * 7))
        self.gs = gridspec.GridSpec(rows, cols, wspace=0.4, hspace=0.3)
        self.curr_row = 0
        self.curr_col = 0

    def next_row(self):
        if self.curr_col != 0:
            self.curr_row += 1
            self.curr_col = 0
        subplt = plt.subplot(self.gs[self.curr_row, :])
        self.curr_row += 1
        return subplt

    def next_cell(self):
        if self.curr_col >= self.cols:
            self.curr_row += 1
            self.curr_col = 0
        subplt = plt.subplot(self.gs[self.curr_row, self.curr_col])
        self.curr_col += 1
        return subplt

    def close(self):
        plt.close(self.fig)
        self.fig = None
        self.gs = None


def _resolve_turnover_lags(factor_data, turnover_lags=None, turnover_periods=None):
    """Select positive observation lags without truncating intraday horizons."""
    if turnover_lags is not None and turnover_periods is not None:
        raise ValueError("Specify only one of turnover_lags and turnover_periods")

    if turnover_periods is not None:
        try:
            durations = [utils._coerce_timedelta(p) for p in turnover_periods]
        except (TypeError, ValueError) as exc:
            raise ValueError("turnover_periods must be positive whole-day durations") from exc
        if not durations or any(
            pd.isna(p) or p <= pd.Timedelta(0) or p % pd.Timedelta(days=1) != pd.Timedelta(0)
            for p in durations
        ):
            raise ValueError("turnover_periods must be positive whole-day durations; use turnover_lags for observation counts")
        turnover_lags = [p.days for p in durations]
    elif turnover_lags is None:
        columns = utils.get_forward_returns_columns(
            factor_data.columns, require_exact_day_multiple=True, warn_on_drop=False
        )
        turnover_lags = [utils._coerce_timedelta(p).days for p in columns]
        turnover_lags = [lag for lag in turnover_lags if lag > 0] or [1]

    try:
        lags = list(turnover_lags)
    except TypeError as exc:
        raise ValueError("turnover_lags must be a non-empty sequence of positive integers") from exc
    if not lags or any(isinstance(lag, bool) or not isinstance(lag, Integral) or lag <= 0 for lag in lags):
        raise ValueError("turnover_lags must be a non-empty sequence of positive integers")
    return list(dict.fromkeys(int(lag) for lag in lags))


@plotting.customize
def create_summary_tear_sheet(
    factor_data: pd.DataFrame,
    long_short: bool = True,
    group_neutral: bool = False,
    tables_as_figures: bool = True,
    periods_per_year: Optional[Union[float, Mapping[str, float]]] = None,
    turnover_lags: Optional[Sequence[int]] = None,
) -> None:
    """
    Create a compact tear sheet with returns, information, and turnover
    diagnostics.

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to, and
        (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    long_short : bool
        Should this computation happen on a long short portfolio? if so, then
        mean quantile returns will be demeaned across the factor universe.
    group_neutral : bool
        Should this computation happen on a group neutral portfolio? if so,
        returns demeaning will occur on the group level.
    tables_as_figures : bool, optional
        If True, render summary tables as matplotlib figures; otherwise print
        them via display/table output where supported.
    periods_per_year : float or mapping[str, float], optional
        Annualization override for alpha; see performance.factor_alpha_beta.
        None preserves duration-based annualization. Other statistics are unchanged.
    turnover_lags : sequence[int], optional
        Positive observation lags used for turnover and rank-autocorrelation
        diagnostics. If omitted, lags are inferred from exact day-multiple
        forward-return columns; falls back to [1] when none are available
        (for example, intraday-only inputs).

    Notes
    -----
    - Uses ``long_short``/``group_neutral`` in returns analytics via
      ``mean_return_by_quantile`` and ``factor_alpha_beta``.
    - Uses ``group_neutral`` in information analytics via
      ``factor_information_coefficient(group_adjust=...)``.
    - Renders plots/tables and returns ``None``.
    """

    periods = _resolve_turnover_lags(factor_data, turnover_lags=turnover_lags)

    # Returns Analysis
    mean_quant_ret, std_quantile = perf.mean_return_by_quantile(
        factor_data,
        by_group=False,
        demeaned=long_short,
        group_adjust=group_neutral,
    )

    mean_quant_rateret = mean_quant_ret.apply(
        utils.rate_of_return, axis=0, base_period=mean_quant_ret.columns[0]
    )

    mean_quant_ret_bydate, std_quant_daily = perf.mean_return_by_quantile(
        factor_data,
        by_date=True,
        by_group=False,
        demeaned=long_short,
        group_adjust=group_neutral,
    )

    mean_quant_rateret_bydate = mean_quant_ret_bydate.apply(
        utils.rate_of_return,
        axis=0,
        base_period=mean_quant_ret_bydate.columns[0],
    )

    compstd_quant_daily = std_quant_daily.apply(
        utils.std_conversion, axis=0, base_period=std_quant_daily.columns[0]
    )

    alpha_beta = perf.factor_alpha_beta(
        factor_data, demeaned=long_short, group_adjust=group_neutral,
        periods_per_year=periods_per_year,
    )

    mean_ret_spread_quant, std_spread_quant = perf.compute_mean_returns_spread(
        mean_quant_rateret_bydate,
        factor_data["factor_quantile"].max(),
        factor_data["factor_quantile"].min(),
        std_err=compstd_quant_daily,
    )

    fr_cols = len(utils.get_forward_returns_columns(factor_data.columns))
    vertical_sections = 2 + fr_cols * 3 + int(tables_as_figures)
    gf = GridFigure(rows=vertical_sections, cols=1)

    plotting.plot_quantile_statistics_table(factor_data)

    plotting.plot_returns_table(
        alpha_beta, mean_quant_rateret, mean_ret_spread_quant,
        tables_as_figures=tables_as_figures, ax=gf.next_row() if tables_as_figures else None,
    )

    plotting.plot_quantile_returns_bar(
        mean_quant_rateret,
        by_group=False,
        ylim_percentiles=None,
        ax=gf.next_row(),
    )

    # Information Analysis
    ic = perf.factor_information_coefficient(factor_data, group_adjust=group_neutral)
    plotting.plot_information_table(ic, tables_as_figures=tables_as_figures)

    # Turnover Analysis
    quantile_factor = factor_data["factor_quantile"]

    quantile_turnover = {
        p: pd.concat(
            [
                perf.quantile_turnover(quantile_factor, q, p)
                for q in range(1, int(quantile_factor.max()) + 1)
            ],
            axis=1,
        )
        for p in periods
    }

    autocorrelation = pd.concat(
        [perf.factor_rank_autocorrelation(factor_data, period) for period in periods],
        axis=1,
    )

    plotting.plot_turnover_table(autocorrelation, quantile_turnover, tables_as_figures=tables_as_figures)

    _maybe_show()
    gf.close()


@plotting.customize
def create_returns_tear_sheet(
    factor_data: pd.DataFrame,
    long_short: bool = True,
    group_neutral: bool = False,
    by_group: bool = False,
    tables_as_figures: bool = True,
    save_file: Optional[str] = None,
    periods_per_year: Optional[Union[float, Mapping[str, float]]] = None,
    equal_weight: bool = False,
) -> pd.DataFrame:
    """
    Creates a tear sheet for returns analysis of a factor.

    Cumulative plots compound each supplied horizon's simple returns in observation
    order. Input observations must represent non-overlapping trades; this function
    does not remove overlapping forward-return windows or infer a trading schedule.

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to,
        and (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    long_short : bool
        Should this computation happen on a long short portfolio? if so, then
        mean quantile returns will be demeaned across the factor universe.
        Additionally factor values will be demeaned across the factor universe
        when factor weighting the portfolio for cumulative returns plots
    group_neutral : bool
        Should this computation happen on a group neutral portfolio? if so,
        returns demeaning will occur on the group level.
        Additionally each group will weight the same in cumulative returns
        plots
    by_group : bool
        If True, display graphs separately for each group.
    tables_as_figures : bool
        If True (default), render summary tables in the tear sheet; otherwise display text.
        Summary DataFrames are returned in either mode.
    save_file : str or None
        If provided, the tear sheet will be saved to the specified file path beside being displayed interactively.
    periods_per_year : float or mapping[str, float], optional
        Annualization override for alpha; see performance.factor_alpha_beta.
        None preserves duration-based annualization. Other statistics are unchanged.
    equal_weight : bool, optional
        If True, equal-weight assets within portfolio legs. With long_short=True,
        split at the cross-sectional median: ties receive zero weight, and each
        populated leg receives half the gross exposure when both legs exist.
        A single populated leg receives all gross exposure; a constant factor
        produces zero weights. Defaults to False (factor-value weights).
        Quantile summaries and quantile cumulative returns are unaffected.
    """

    existing_figures = set(plt.get_fignums())
    gf = None
    group_gf = None
    completed = False
    try:
        factor_returns = perf.factor_returns(
            factor_data, long_short, group_neutral, equal_weight=equal_weight
        )

        mean_quant_ret, std_quantile = perf.mean_return_by_quantile(
            factor_data,
            by_group=False,
            demeaned=long_short,
            group_adjust=group_neutral,
        )

        mean_quant_rateret = mean_quant_ret.apply(
            utils.rate_of_return, axis=0, base_period=mean_quant_ret.columns[0]
        )

        mean_quant_ret_bydate, std_quant_daily = perf.mean_return_by_quantile(
            factor_data,
            by_date=True,
            by_group=False,
            demeaned=long_short,
            group_adjust=group_neutral,
        )

        mean_quant_rateret_bydate = mean_quant_ret_bydate.apply(
            utils.rate_of_return,
            axis=0,
            base_period=mean_quant_ret_bydate.columns[0],
        )

        compstd_quant_daily = std_quant_daily.apply(
            utils.std_conversion, axis=0, base_period=std_quant_daily.columns[0]
        )

        alpha_beta = perf.factor_alpha_beta(
            factor_data, factor_returns, long_short, group_neutral,
            periods_per_year=periods_per_year,
        )

        mean_ret_spread_quant, std_spread_quant = perf.compute_mean_returns_spread(
            mean_quant_rateret_bydate,
            factor_data["factor_quantile"].max(),
            factor_data["factor_quantile"].min(),
            std_err=compstd_quant_daily,
        )

        fr_cols = len(factor_returns.columns)
        vertical_sections = 2 + fr_cols * 3 + int(tables_as_figures)
        gf = GridFigure(rows=vertical_sections, cols=1)

        rtrns_tbl = plotting.plot_returns_table(
            alpha_beta, mean_quant_rateret, mean_ret_spread_quant,
            tables_as_figures=tables_as_figures,
            ax=gf.next_row() if tables_as_figures else None,
        )

        plotting.plot_quantile_returns_bar(
            mean_quant_rateret,
            by_group=False,
            ylim_percentiles=None,
            ax=gf.next_row(),
        )

        plotting.plot_quantile_returns_violin(
            mean_quant_rateret_bydate, ylim_percentiles=(1, 99), ax=gf.next_row()
        )

        trading_calendar = factor_data.index.levels[0].freq
        if trading_calendar is None:
            trading_calendar = pd.tseries.offsets.BDay()
            warnings.warn(
                "'freq' not set in factor_data index: assuming business day",
                UserWarning,
            )

        # Compound the supplied period returns for every horizon. Callers must
        # sample non-overlapping trades before passing returns to this tear sheet.
        for period in factor_returns.columns:
            title = (
                ("Equal Weighted " if equal_weight else "Factor Weighted ")
                + ("Group Neutral " if group_neutral else "")
                + ("Long/Short " if long_short else "")
                + f"Portfolio Cumulative Return ({period} Period)"
            )

            plotting.plot_cumulative_returns(
                factor_returns[period], period=period, title=title, ax=gf.next_row()
            )

            plotting.plot_cumulative_returns_by_quantile(
                mean_quant_ret_bydate[period], period=period, ax=gf.next_row()
            )

        ax_mean_quantile_returns_spread_ts = [gf.next_row() for x in range(fr_cols)]
        plotting.plot_mean_quantile_returns_spread_time_series(
            mean_ret_spread_quant,
            std_err=std_spread_quant,
            bandwidth=0.5,
            ax=ax_mean_quantile_returns_spread_ts,
        )

        if by_group:
            (
                mean_return_quantile_group,
                mean_return_quantile_group_std_err,
            ) = perf.mean_return_by_quantile(
                factor_data,
                by_date=False,
                by_group=True,
                demeaned=long_short,
                group_adjust=group_neutral,
            )

            mean_quant_rateret_group = mean_return_quantile_group.apply(
                utils.rate_of_return,
                axis=0,
                base_period=mean_return_quantile_group.columns[0],
            )

            num_groups = len(
                mean_quant_rateret_group.index.get_level_values("group").unique()
            )

            vertical_sections = 1 + (((num_groups - 1) // 2) + 1)
            group_gf = GridFigure(rows=vertical_sections, cols=2)

            ax_quantile_returns_bar_by_group = [
                group_gf.next_cell() for _ in range(num_groups)
            ]
            plotting.plot_quantile_returns_bar(
                mean_quant_rateret_group,
                by_group=True,
                ylim_percentiles=(5, 95),
                ax=ax_quantile_returns_bar_by_group,
            )

        if save_file is not None:
            if save_file.endswith(".pdf"):
                with PdfPages(save_file) as pdf:
                    for fig_num in plt.get_fignums():
                        if fig_num in existing_figures:
                            continue
                        fig = plt.figure(fig_num)
                        # skip empty figure 1
                        if fig.get_axes():
                            pdf.savefig(fig, bbox_inches="tight")
            else:
                # Collect non-empty figures
                valid_figs = [
                    plt.figure(num) for num in plt.get_fignums()
                    if num not in existing_figures and plt.figure(num).get_axes()
                ]

                pil_images = []
                for fig in valid_figs:
                    # Save figure to in-memory bytes with tight boundaries
                    buf = io.BytesIO()
                    fig.savefig(buf, format="png", bbox_inches="tight", dpi=150)
                    buf.seek(0)
                    pil_images.append(Image.open(buf))

                if pil_images:
                    # Determine maximum canvas width needed
                    max_width = max(img.width for img in pil_images)
                    total_height = sum(img.height for img in pil_images)

                    # Create a clean white background canvas
                    combined_image = Image.new("RGB", (max_width, total_height), (255, 255, 255))

                    # Paste each image centered horizontally
                    y_offset = 0
                    for img in pil_images:
                        # Center-align narrower figures (like the table)
                        x_offset = (max_width - img.width) // 2
                        combined_image.paste(img, (x_offset, y_offset))
                        y_offset += img.height

                    # Save final stitched PNG
                    combined_image.save(save_file)

        else:
            _maybe_show()

        completed = True
        return rtrns_tbl
    finally:
        if save_file is not None or not completed:
            for num in set(plt.get_fignums()) - existing_figures:
                plt.close(num)
        if gf is not None:
            gf.close()
        if group_gf is not None:
            group_gf.close()


@plotting.customize
def create_information_tear_sheet(
    factor_data: pd.DataFrame,
    group_neutral: bool = False,
    by_group: bool = False,
    tables_as_figures: bool = True,
    save_file: Optional[str] = None,
    lag: int = 6,
) -> Dict[str, pd.DataFrame]:
    """
    Creates a tear sheet for information analysis of a factor.

    First set of plots show IC statistics: mean, std, skew, kurtosis, IC IR, Ljung-Box test, t-statistics (w.i. and w.o. Newey-West adjustment).
    Each method (Spearman and Pearson) has its own explicitly labeled charts.
    Second set of plots show time series of IC values.
    Third set of plots show histogram and QQ-plot of IC values.
    Fourth set of plots show monthly IC heatmaps if not by group and mean IC values if by group.

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to, and
        (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    group_neutral : bool
        Demean forward returns by group before computing IC.
    by_group : bool
        If True, display graphs separately for each group.
    lag : int, optional
        Observation lags for Ljung-Box diagnostics and Newey-West adjusted IC
        t-statistics. Defaults to 5.
    save_file : str or None
        If provided, the tear sheet will be saved to the specified file path beside being displayed interactively.
    tables_as_figures : bool
        If True (default), render summary tables in the tear sheet; otherwise dgitisplay text.
        Return a dictionary of Spearman and Pearson summary DataFrames in either
        mode. With by_group=True, each summary has a (group, horizon) index;
        temporal diagnostics are calculated independently within each group.
    """
    existing_figures = set(plt.get_fignums())
    grid_figures = []
    completed = False
    summaries = {}
    try:
        for ic_type in ["spearman", "pearson"]:
            ic = perf.factor_information_coefficient(
                factor_data, group_neutral, by_group=by_group, ic_type=ic_type
            )
            summaries[ic_type] = plotting.plot_information_table(
                ic,
                tables_as_figures=tables_as_figures,
                ic_type=ic_type,
                lag=lag,
            )

            if by_group:
                # Time-series charts need one IC per date rather than a date/group index.
                ic = perf.factor_information_coefficient(
                    factor_data, group_neutral, ic_type=ic_type
                )

            columns_wide = 2
            fr_cols = len(ic.columns)
            rows_when_wide = ((fr_cols - 1) // columns_wide) + 1
            vertical_sections = fr_cols + 3 * rows_when_wide + 2 * fr_cols
            gf = GridFigure(rows=vertical_sections, cols=columns_wide)
            grid_figures.append(gf)

            ax_ic_ts = [gf.next_row() for _ in range(fr_cols)]
            plotting.plot_ic_ts(ic, ax=ax_ic_ts, ic_type=ic_type)

            ax_ic_hqq = [gf.next_cell() for _ in range(fr_cols * 2)]
            plotting.plot_ic_hist(ic, ax=ax_ic_hqq[::2], ic_type=ic_type)
            plotting.plot_ic_qq(ic, ax=ax_ic_hqq[1::2], ic_type=ic_type)

            if not by_group:

                mean_monthly_ic = perf.mean_information_coefficient(
                    factor_data,
                    group_adjust=group_neutral,
                    by_group=False,
                    by_time="ME",
                    ic_type=ic_type,
                )
                ax_monthly_ic_heatmap = [gf.next_cell() for x in range(fr_cols)]
                plotting.plot_monthly_ic_heatmap(mean_monthly_ic, ax=ax_monthly_ic_heatmap, ic_type=ic_type)

            if by_group:
                mean_group_ic = perf.mean_information_coefficient(
                    factor_data, group_adjust=group_neutral, by_group=True, ic_type=ic_type
                )

                plotting.plot_ic_by_group(mean_group_ic, ax=gf.next_row(), ic_type=ic_type)

        if save_file is not None:
            if save_file.endswith(".pdf"):
                with PdfPages(save_file) as pdf:
                    for fig_num in plt.get_fignums():
                        if fig_num in existing_figures:
                            continue
                        fig = plt.figure(fig_num)
                        # skip empty figure 1
                        if fig.get_axes():
                            pdf.savefig(fig, bbox_inches="tight")
            else:
                # Collect non-empty figures
                valid_figs = [
                    plt.figure(num) for num in plt.get_fignums()
                    if num not in existing_figures and plt.figure(num).get_axes()
                ]

                pil_images = []
                for fig in valid_figs:
                    # Save figure to in-memory bytes with tight boundaries
                    buf = io.BytesIO()
                    fig.savefig(buf, format="png", bbox_inches="tight", dpi=150)
                    buf.seek(0)
                    pil_images.append(Image.open(buf))

                if pil_images:
                    # Determine maximum canvas width needed
                    max_width = max(img.width for img in pil_images)
                    total_height = sum(img.height for img in pil_images)

                    # Create a clean white background canvas
                    combined_image = Image.new("RGB", (max_width, total_height), (255, 255, 255))

                    # Paste each image centered horizontally
                    y_offset = 0
                    for img in pil_images:
                        # Center-align narrower figures (like the table)
                        x_offset = (max_width - img.width) // 2
                        combined_image.paste(img, (x_offset, y_offset))
                        y_offset += img.height

                    # Save final stitched PNG
                    combined_image.save(save_file)

        else:
            _maybe_show()

        completed = True
        return summaries
    finally:
        if save_file is not None or not completed:
            for num in set(plt.get_fignums()) - existing_figures:
                plt.close(num)
        for gf in grid_figures:
            gf.close()


@plotting.customize
def create_turnover_tear_sheet(
        factor_data: pd.DataFrame,
        turnover_periods: Optional[Sequence[str]] = None,
        tables_as_figures: bool = True,
        save_file: Optional[str] = None,
        turnover_period_labels: Optional[Mapping[int, str]] = None,
        turnover_lags: Optional[Sequence[int]] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Creates a tear sheet for analyzing the turnover properties of a factor.

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to, and
        (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    turnover_periods : sequence[string], optional
        Legacy positive whole-day durations, converted to observation counts:
        ['1D', '2D'] means lags [1, 2], regardless of sampling frequency.
        Cannot be combined with turnover_lags.
    turnover_lags : sequence[int], optional
        Positive observation lags. With neither selection supplied, use positive
        whole-day horizon counts from factor_data, or [1] for intraday-only data.
    save_file : str or None
        If specified, the tear sheet will be saved to this file. If the file
        extension is ".pdf", the tear sheet will be saved as a PDF. Otherwise,
        it will be saved as an image file.
    tables_as_figures : bool
        If True (default), render summary tables in the tear sheet; otherwise display text.
        Both summary DataFrames are returned in either mode.
    turnover_period_labels : mapping[int, str], optional
        Display labels keyed by observation lag, e.g. {1: "2 trading sessions"}
        for adjacent observations sampled every two sessions. Numeric lags and
        calculated values are unchanged; omitted labels use observation counts.
        Resolved labels must be unique across lags or a ValueError is raised.
    """

    turnover_periods = _resolve_turnover_lags(
        factor_data, turnover_lags=turnover_lags, turnover_periods=turnover_periods
    )
    existing_figures = set(plt.get_fignums())
    gf = None
    completed = False
    try:
        period_labels = {} if turnover_period_labels is None else turnover_period_labels
        quantile_factor = factor_data["factor_quantile"]

        quantile_turnover = {
            p: pd.concat(
                [
                    perf.quantile_turnover(quantile_factor, q, p)
                    for q in quantile_factor.sort_values().unique().tolist()
                ],
                axis=1,
            )
            for p in turnover_periods
        }

        if len(turnover_periods) == 0:
            summaries = plotting.plot_turnover_table(
                pd.DataFrame(),
                quantile_turnover,
                tables_as_figures=tables_as_figures,
                period_labels=period_labels,
            )
            return summaries

        autocorrelation = pd.concat(
            [
                perf.factor_rank_autocorrelation(factor_data, period)
                for period in turnover_periods
            ],
            axis=1,
        )

        if not tables_as_figures:
            summaries = plotting.plot_turnover_table(
                autocorrelation, quantile_turnover, tables_as_figures=tables_as_figures,
                period_labels=period_labels,
            )

        fr_cols = len(turnover_periods)
        columns_wide = 1
        rows_when_wide = ((fr_cols - 1) // 1) + 1
        vertical_sections = fr_cols + 3 * rows_when_wide + 2 * fr_cols
        if tables_as_figures:
            vertical_sections += 1
        gf = GridFigure(rows=vertical_sections, cols=columns_wide)

        if tables_as_figures:
            summaries = plotting.plot_turnover_table(
                autocorrelation, quantile_turnover, tables_as_figures=tables_as_figures, ax=gf.next_row(),
                period_labels=period_labels,
            )

        for period in turnover_periods:
            if quantile_turnover[period].isnull().all().all():
                continue
            plotting.plot_top_bottom_quantile_turnover(
                quantile_turnover[period], period=period, ax=gf.next_row(),
                period_label=period_labels.get(period),
            )

        for period in autocorrelation:
            if autocorrelation[period].isnull().all():
                continue
            plotting.plot_factor_rank_auto_correlation(
                autocorrelation[period], period=period, ax=gf.next_row(),
                period_label=period_labels.get(period),
            )

        if save_file is not None:
            if save_file.endswith(".pdf"):
                with PdfPages(save_file) as pdf:
                    for fig_num in plt.get_fignums():
                        if fig_num in existing_figures:
                            continue
                        pdf.savefig(plt.figure(fig_num), bbox_inches="tight")
            else:
                gf.fig.savefig(save_file, bbox_inches="tight")
        else:
            _maybe_show()

        completed = True
        return summaries
    finally:
        if save_file is not None or not completed:
            for num in set(plt.get_fignums()) - existing_figures:
                plt.close(num)
        if gf is not None:
            gf.close()


@plotting.customize
def create_full_tear_sheet(
    factor_data: pd.DataFrame,
    long_short: bool = True,
    group_neutral: bool = False,
    by_group: bool = False,
    tables_as_figures: bool = True,
    periods_per_year: Optional[Union[float, Mapping[str, float]]] = None,
    turnover_lags: Optional[Sequence[int]] = None,
) -> None:
    """
    Creates a full tear sheet for analysis and evaluating single
    return predicting (alpha) factor.

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, forward returns for
        each period, the factor quantile/bin that factor value belongs to, and
        (optionally) the group the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    long_short : bool
        Should this computation happen on a long short portfolio?
        - See tears.create_returns_tear_sheet for details on how this flag
        affects returns analysis
    group_neutral : bool
        Should this computation happen on a group neutral portfolio?
        - See tears.create_returns_tear_sheet for details on how this flag
        affects returns analysis
        - See tears.create_information_tear_sheet for details on how this
        flag affects information analysis
    by_group : bool
        If True, display graphs separately for each group.
    periods_per_year : float or mapping[str, float], optional
        Annualization override for alpha; see performance.factor_alpha_beta.
        None preserves duration-based annualization. Other statistics are unchanged.
    turnover_lags : sequence[int], optional
        Positive observation lags forwarded to create_turnover_tear_sheet.
        Defaults to positive whole-day horizon counts, or [1] for intraday data.
    """

    turnover_lags = _resolve_turnover_lags(factor_data, turnover_lags=turnover_lags)

    plotting.plot_quantile_statistics_table(factor_data)
    create_returns_tear_sheet(
        factor_data, long_short, group_neutral, by_group, tables_as_figures=tables_as_figures, set_context=False,
        periods_per_year=periods_per_year,
    )
    create_information_tear_sheet(
        factor_data, group_neutral, by_group, tables_as_figures=tables_as_figures, set_context=False
    )
    create_turnover_tear_sheet(
        factor_data, tables_as_figures=tables_as_figures, set_context=False,
        turnover_lags=turnover_lags,
    )


@plotting.customize
def create_event_returns_tear_sheet(
    factor_data: pd.DataFrame,
    returns: pd.DataFrame,
    avgretplot: Tuple[int, int] = (5, 15),
    long_short: bool = True,
    group_neutral: bool = False,
    std_bar: bool = True,
    by_group: bool = False,
) -> None:
    """
    Creates a tear sheet to view the average cumulative returns for a
    factor within a window (pre and post event).

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex Series indexed by date (level 0) and asset (level 1),
        containing the values for a single alpha factor, the factor
        quantile/bin that factor value belongs to and (optionally) the group
        the asset belongs to.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    returns : pd.DataFrame
        A DataFrame indexed by date with assets in the columns containing daily
        returns.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    avgretplot: tuple (int, int) - (before, after)
        If not None, plot quantile average cumulative returns
    long_short : bool
        Should this computation happen on a long short portfolio? if so then
        factor returns will be demeaned across the factor universe
    group_neutral : bool
        Should this computation happen on a group neutral portfolio? if so,
        returns demeaning will occur on the group level.
    std_bar : boolean, optional
        Show plots with standard deviation bars, one for each quantile
    by_group : bool
        If True, display graphs separately for each group.
    """

    before, after = avgretplot

    avg_cumulative_returns = perf.average_cumulative_return_by_quantile(
        factor_data,
        returns,
        periods_before=before,
        periods_after=after,
        demeaned=long_short,
        group_adjust=group_neutral,
    )

    num_quantiles = int(factor_data["factor_quantile"].max())

    vertical_sections = 1
    if std_bar:
        vertical_sections += ((num_quantiles - 1) // 2) + 1
    cols = 2 if num_quantiles != 1 else 1
    gf = GridFigure(rows=vertical_sections, cols=cols)
    plotting.plot_quantile_average_cumulative_return(
        avg_cumulative_returns,
        by_quantile=False,
        std_bar=False,
        ax=gf.next_row(),
    )
    if std_bar:
        ax_avg_cumulative_returns_by_q = [gf.next_cell() for _ in range(num_quantiles)]
        plotting.plot_quantile_average_cumulative_return(
            avg_cumulative_returns,
            by_quantile=True,
            std_bar=True,
            ax=ax_avg_cumulative_returns_by_q,
        )

    _maybe_show()
    gf.close()

    if by_group:
        groups = factor_data["group"].unique()
        num_groups = len(groups)
        vertical_sections = ((num_groups - 1) // 2) + 1
        gf = GridFigure(rows=vertical_sections, cols=2)

        avg_cumret_by_group = perf.average_cumulative_return_by_quantile(
            factor_data,
            returns,
            periods_before=before,
            periods_after=after,
            demeaned=long_short,
            group_adjust=group_neutral,
            by_group=True,
        )

        for group, avg_cumret in avg_cumret_by_group.groupby(level="group"):
            avg_cumret.index = avg_cumret.index.droplevel("group")
            plotting.plot_quantile_average_cumulative_return(
                avg_cumret,
                by_quantile=False,
                std_bar=False,
                title=group,
                ax=gf.next_cell(),
            )

        _maybe_show()
        gf.close()


@plotting.customize
def create_event_study_tear_sheet(
    factor_data: pd.DataFrame,
    returns: Optional[pd.DataFrame],
    avgretplot: Optional[Tuple[int, int]] = (5, 15),
    rate_of_ret: bool = True,
    n_bars: int = 50,
) -> None:
    """
    Creates an event study tear sheet for analysis of a specific event.

    Parameters
    ----------
    factor_data : pd.DataFrame - MultiIndex
        A MultiIndex DataFrame indexed by date (level 0) and asset (level 1),
        containing the values for a single event, forward returns for each
        period, the factor quantile/bin that factor value belongs to, and
        (optionally) the group the asset belongs to.
    returns : pd.DataFrame, required only if 'avgretplot' is provided
        A DataFrame indexed by date with assets in the columns containing daily
        returns.
        - See full explanation in utils.get_clean_factor_and_forward_returns
    avgretplot: tuple (int, int) - (before, after), optional
        If not None, plot event style average cumulative returns within a
        window (pre and post event).
    rate_of_ret : bool, optional
        Display rate of return instead of simple return in 'Mean Period Wise
        Return By Factor Quantile' and 'Period Wise Return By Factor Quantile'
        plots
    n_bars : int, optional
        Number of bars in event distribution plot
    """

    long_short = False

    plotting.plot_quantile_statistics_table(factor_data)

    gf = GridFigure(rows=1, cols=1)
    plotting.plot_events_distribution(
        events=factor_data["factor"], num_bars=n_bars, ax=gf.next_row()
    )
    _maybe_show()
    gf.close()

    if returns is not None and avgretplot is not None:

        create_event_returns_tear_sheet(
            factor_data=factor_data,
            returns=returns,
            avgretplot=avgretplot,
            long_short=long_short,
            group_neutral=False,
            std_bar=True,
            by_group=False,
        )

    factor_returns = perf.factor_returns(factor_data, demeaned=False, equal_weight=True)

    mean_quant_ret, std_quantile = perf.mean_return_by_quantile(
        factor_data, by_group=False, demeaned=long_short
    )
    if rate_of_ret:
        mean_quant_ret = mean_quant_ret.apply(
            utils.rate_of_return, axis=0, base_period=mean_quant_ret.columns[0]
        )

    mean_quant_ret_bydate, std_quant_daily = perf.mean_return_by_quantile(
        factor_data, by_date=True, by_group=False, demeaned=long_short
    )
    if rate_of_ret:
        mean_quant_ret_bydate = mean_quant_ret_bydate.apply(
            utils.rate_of_return,
            axis=0,
            base_period=mean_quant_ret_bydate.columns[0],
        )

    fr_cols = len(factor_returns.columns)
    vertical_sections = 2 + fr_cols * 1
    gf = GridFigure(rows=vertical_sections + 1, cols=1)

    plotting.plot_quantile_returns_bar(
        mean_quant_ret, by_group=False, ylim_percentiles=None, ax=gf.next_row()
    )

    plotting.plot_quantile_returns_violin(
        mean_quant_ret_bydate, ylim_percentiles=(1, 99), ax=gf.next_row()
    )

    trading_calendar = factor_data.index.levels[0].freq
    if trading_calendar is None:
        trading_calendar = pd.tseries.offsets.BDay()
        warnings.warn(
            "'freq' not set in factor_data index: assuming business day",
            UserWarning,
        )

    _maybe_show()
    gf.close()
