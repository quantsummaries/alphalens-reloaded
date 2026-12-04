# Flag cheat sheet (`long_short`, `demeaned`, `by_group`, `group_neutral`, `group_adjust`)

This cheat sheet summarizes the purpose of each flag and where it is used across the codebase.

## Table of contents

- [Quick purpose map](#quick-purpose-map)
- [Aliases and call-path mapping](#aliases-and-call-path-mapping)
- [What each flag changes](#what-each-flag-changes)
  - [`long_short` / `demeaned`](#long_short--demeaned)
  - [`group_neutral` / `group_adjust`](#group_neutral--group_adjust)
  - [`by_group`](#by_group)
- [Practical distinction](#practical-distinction)

## Quick purpose map

[Back to TOC](#table-of-contents)

| Flag | Primary purpose | Typical layer |
|---|---|---|
| `long_short` | User-facing switch for long/short interpretation (universe-level demeaning path). | Wrapper / tear-sheet APIs |
| `demeaned` | Low-level control for universe-level demeaning behavior in return stats and factor-weight construction. | `performance.*` |
| `group_neutral` | User-facing switch for group-neutral interpretation (group-level adjustment path). | Wrapper / tear-sheet APIs |
| `group_adjust` | Low-level control for group-level adjustment in return stats, IC, and factor-weight construction. | `performance.*` |
| `by_group` | Split computations/outputs by group (grouped aggregation keys and grouped report views). | `performance.*`, `tears.*`, plotting |

## Aliases and call-path mapping

[Back to TOC](#table-of-contents)

- `long_short` is the high-level alias of low-level `demeaned`.
  - Example mappings:
    - `wrapper.return_analysis_wrapper(..., long_short=...)`
      -> `performance.mean_return_by_quantile(..., demeaned=long_short, ...)`
    - `tears.create_returns_tear_sheet(..., long_short=...)`
      -> `performance.factor_returns(..., demeaned=long_short, ...)`
      -> `performance.factor_weights(..., demeaned=long_short, ...)`

- `group_neutral` is the high-level alias of low-level `group_adjust`.
  - Example mappings:
    - `wrapper.information_analysis_wrapper(..., group_neutral=...)`
      -> `performance.factor_information_coefficient(..., group_adjust=group_neutral, ...)`
    - `tears.create_returns_tear_sheet(..., group_neutral=...)`
      -> `performance.factor_returns(..., group_adjust=group_neutral, ...)`
      -> `performance.factor_weights(..., group_adjust=group_neutral, ...)`

## What each flag changes

[Back to TOC](#table-of-contents)

### `long_short` / `demeaned`


- **Core intent:** switch to long/short-style demeaning at the universe level.
- **Changes:**
  - forward-return summaries via `performance.mean_return_by_quantile(..., demeaned=True, ...)`;
  - factor-value weighting path via `performance.factor_returns(...)` -> `performance.factor_weights(..., demeaned=True, ...)`;
  - alpha/beta input return series via `performance.factor_alpha_beta(..., demeaned=True, ...)`.

### `group_neutral` / `group_adjust`


- **Core intent:** neutralize group effects in calculations.
- **Changes:**
  - IC path: `performance.factor_information_coefficient(..., group_adjust=True, ...)`;
  - quantile-return summaries: `performance.mean_return_by_quantile(..., group_adjust=True, ...)`;
  - portfolio construction: `performance.factor_returns(...)` -> `performance.factor_weights(..., group_adjust=True, ...)`, where groups are balanced.

### `by_group`


- **Core intent:** break analysis out by group.
- **Changes:**
  - adds group to aggregation/grouping keys in analysis functions such as:
    - `performance.factor_information_coefficient(..., by_group=True, ...)`
    - `performance.mean_return_by_quantile(..., by_group=True, ...)`
    - `performance.average_cumulative_return_by_quantile(..., by_group=True, ...)`
  - enables grouped report sections/plots in tear sheets and plotting helpers.
- **Does not do:** weight construction / neutralization by itself.
  - `by_group` is not an argument to `performance.factor_weights(...)` or `performance.factor_returns(...)`.

## Practical distinction

[Back to TOC](#table-of-contents)

- Use `long_short` (`demeaned`) to control **long/short demeaning behavior**.
- Use `group_neutral` (`group_adjust`) to control **group-neutral adjustment/weighting behavior**.
- Use `by_group` to control **grouped segmentation of outputs** (analysis shape and display), not portfolio weighting logic.
