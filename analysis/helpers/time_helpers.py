"""
Time range filter utility for ONS dataset analysis.

Provides filter_time_range() — a centralised helper for filtering any
DataFrame with a tz-aware datetime column to a [start, end) range.

All Phase 2 query functions delegate time filtering to this module so
the string/Timestamp/None handling is implemented exactly once.
"""

from typing import Optional, Union

import pandas as pd

# Alias for acceptable date-like argument types.
# String dates such as '2025-03-01' work correctly with tz-aware columns in
# pandas 2.x because pandas coerces the naive string to UTC-0 for comparison
# purposes, which preserves the expected calendar-date semantics.
DateLike = Union[str, pd.Timestamp]


def filter_time_range(
    df: pd.DataFrame,
    start: Optional[DateLike] = None,
    end: Optional[DateLike] = None,
    timestamp_col: str = 'din_instante',
) -> pd.DataFrame:
    """
    Filter a DataFrame to the half-open interval [start, end).

    The interval is *inclusive* at ``start`` and *exclusive* at ``end``.
    Passing ``None`` for either bound means "no bound in that direction",
    so calling with both ``None`` returns the original DataFrame unchanged.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame containing a tz-aware datetime column named by
        ``timestamp_col`` (typically 'din_instante' localised to
        America/Sao_Paulo by the Phase 1 loaders).
    start : str or pd.Timestamp or None
        Inclusive lower bound.  String dates such as ``'2025-03-01'`` work
        correctly with tz-aware columns — pandas performs the comparison
        after coercing the naive string as needed.
    end : str or pd.Timestamp or None
        Exclusive upper bound.  ``'2025-04-01'`` means "up to, but not
        including, the first instant of April 1".
    timestamp_col : str
        Name of the datetime column to filter on. Defaults to
        ``'din_instante'``, the standard ONS timestamp column name used
        across all dataset types.

    Returns
    -------
    pd.DataFrame
        A filtered view of ``df`` (boolean-indexed, not a copy) containing
        only rows whose ``timestamp_col`` value satisfies:
        ``start <= timestamp < end``.

    Examples
    --------
    >>> cmo = load_cmo(year=2025, use_cache=True)
    >>> q1 = filter_time_range(cmo, start='2025-01-01', end='2025-04-01')
    >>> q1['din_instante'].min().month
    1
    >>> q1['din_instante'].max().month
    3
    """
    mask = pd.Series(True, index=df.index)

    if start is not None:
        mask &= df[timestamp_col] >= start

    if end is not None:
        mask &= df[timestamp_col] < end

    return df[mask]


def resample_cmo_to_hourly(cmo: pd.DataFrame) -> pd.DataFrame:
    """
    Resample a half-hourly CMO DataFrame to hourly frequency using mean aggregation.

    CMO data is published at 30-minute intervals (half-hourly). Many other ONS
    datasets (generation, load curve) are hourly. This function converts the CMO
    to hourly granularity so it can be joined with those datasets without
    introducing alignment errors or silent data loss.

    Aggregation method: **mean** — the correct aggregation for price data.
    The hourly CMO price is the average of the two constituent 30-minute prices.
    Using sum here would double-count the price, which has no physical meaning.

    Known data gap: 2025-05-16 has no CMO records (ONS data gap). Resampling
    will produce NaN values for the 24 affected hours × 4 subsystems = 96 rows.
    This is expected and should be handled downstream (e.g. fillna or dropna
    before plotting).

    Parameters
    ----------
    cmo : pd.DataFrame
        CMO DataFrame with at minimum columns: din_instante, id_subsistema,
        val_cmo. The din_instante column must be a tz-aware datetime (as
        produced by load_cmo()).

    Returns
    -------
    pd.DataFrame
        Hourly CMO DataFrame with exactly 3 columns:
        id_subsistema, din_instante, val_cmo.
        Expected shape for a full 2025 year: (35040, 3) —
        4 subsystems × 8760 hours.

    Examples
    --------
    >>> from analysis.loaders.ons_loaders import load_cmo
    >>> cmo = load_cmo(year=2025, usecols=['din_instante','id_subsistema','val_cmo'])
    >>> cmo_h = resample_cmo_to_hourly(cmo)
    >>> cmo_h.shape
    (35040, 3)
    """
    result = (
        cmo.set_index('din_instante')
        .groupby('id_subsistema')[['val_cmo']]
        .resample('1h')
        .mean()
        .reset_index()
    )
    # Ensure column order matches spec: id_subsistema, din_instante, val_cmo
    return result[['id_subsistema', 'din_instante', 'val_cmo']]


def resample_curtailment_to_hourly(
    df: pd.DataFrame,
    value_col: str = 'curtailment',
) -> pd.DataFrame:
    """
    Resample a half-hourly curtailment DataFrame to hourly frequency using sum
    aggregation.

    Curtailment data is recorded at 30-minute intervals. To join with hourly
    datasets (generation, load curve, hourly CMO), curtailment must first be
    aggregated to the same 1-hour granularity.

    Aggregation method: **sum** — the correct aggregation for curtailment values.
    Curtailment is an energy/capacity figure where two 30-minute values sum to
    the hourly total. Using mean here would halve the curtailment magnitude and
    produce incorrect results when comparing against hourly generation figures.

    Parameters
    ----------
    df : pd.DataFrame
        Curtailment DataFrame with at minimum columns: din_instante,
        id_subsistema, and the column specified by value_col. The din_instante
        column must be a tz-aware datetime.
    value_col : str
        Name of the numeric column to aggregate (default 'curtailment').
        Use this parameter if the input DataFrame has a differently-named
        curtailment-like column (e.g. 'val_curtailment').

    Returns
    -------
    pd.DataFrame
        Hourly curtailment DataFrame with exactly 3 columns:
        id_subsistema, din_instante, {value_col}.

    Examples
    --------
    >>> from analysis.loaders.ons_loaders import load_solar_curtailment
    >>> from analysis.queries.curtailment import add_curtailment
    >>> sol = load_solar_curtailment(year=2025,
    ...     usecols=['din_instante','id_subsistema','val_geracao','val_geracaoreferencia'])
    >>> sol = add_curtailment(sol)
    >>> sol_agg = sol.groupby(['din_instante','id_subsistema'])['curtailment'].sum().reset_index()
    >>> sol_h = resample_curtailment_to_hourly(sol_agg)
    >>> 'curtailment' in sol_h.columns
    True
    """
    result = (
        df.set_index('din_instante')
        .groupby('id_subsistema')[[value_col]]
        .resample('1h')
        .sum()
        .reset_index()
    )
    # Ensure column order matches spec: id_subsistema, din_instante, {value_col}
    return result[['id_subsistema', 'din_instante', value_col]]
