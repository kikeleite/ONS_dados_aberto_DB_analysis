"""
Generation query functions for ONS GERACAO_USINA-2 dataset.

Exposes three public functions and one module-level constant:

    FUEL_FILTERS     — mapping from user-facing fuel name to dataset column filter
    filter_by_fuel() — filter a generation DataFrame to a specific fuel type
    generation_by_subsystem() — aggregate generation (MWmed) by subsystem
    generation_by_fuel()      — aggregate generation (MWmed) by subsystem + fuel type

All functions use load_generation(use_cache=True) for performance.  The first
call for a given year reads raw CSVs and writes a Parquet cache; subsequent
calls load from Parquet in seconds.

Unit note:  val_geracao is in MWmed (megawatt-mean for the hour), which equals
MWh / h.  Summing MWmed values across hourly rows gives the *cumulative* energy
in MWmed·h — not instantaneous power.  Compare with the curtailment datasets,
which use MW (instantaneous), before doing cross-dataset arithmetic.
"""

from __future__ import annotations

from typing import Optional

import pandas as pd

from analysis.helpers.time_helpers import filter_time_range
from analysis.loaders.ons_loaders import load_generation

# ---------------------------------------------------------------------------
# Fuel type filter map
# ---------------------------------------------------------------------------

# Confirmed from full-year 2025 dataset execution (2026-02-18):
#   nom_tipousina unique values: ['FOTOVOLTAICA', 'HIDROELÉTRICA', 'TÉRMICA',
#                                  'EOLIELÉTRICA', 'NUCLEAR']
#
# IMPORTANT: 'biomass' is NOT a nom_tipousina value.  Biomass plants are
# classified under nom_tipousina == 'TÉRMICA' with nom_tipocombustivel ==
# 'Biomassa'.  The None sentinel triggers the special two-level filter inside
# filter_by_fuel().

FUEL_FILTERS: dict[str, tuple[str, str] | None] = {
    'hydro':   ('nom_tipousina', 'HIDROELÉTRICA'),
    'wind':    ('nom_tipousina', 'EOLIELÉTRICA'),
    'solar':   ('nom_tipousina', 'FOTOVOLTAICA'),
    'thermal': ('nom_tipousina', 'TÉRMICA'),
    'nuclear': ('nom_tipousina', 'NUCLEAR'),
    'biomass': None,   # special case — see filter_by_fuel()
}


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------

def filter_by_fuel(df: pd.DataFrame, fuel: str) -> pd.DataFrame:
    """
    Filter a generation DataFrame to a specific fuel type.

    Parameters
    ----------
    df : pd.DataFrame
        Generation DataFrame.  Must contain at minimum the column
        ``nom_tipousina``.  For the ``'biomass'`` special case the column
        ``nom_tipocombustivel`` must also be present.
    fuel : str
        One of the keys in :data:`FUEL_FILTERS`:
        ``'hydro'``, ``'wind'``, ``'solar'``, ``'thermal'``, ``'nuclear'``,
        ``'biomass'``.

    Returns
    -------
    pd.DataFrame
        Filtered view of ``df``.

    Raises
    ------
    KeyError
        If ``fuel`` is not a recognised fuel key.  The error message lists the
        valid options to help callers self-correct.

    Notes
    -----
    **Biomass special case:**
    Biomass is NOT its own ``nom_tipousina`` value.  In the ONS data biomass
    plants are categorised as ``nom_tipousina == 'TÉRMICA'`` with the fuel
    subtype further distinguished by ``nom_tipocombustivel == 'Biomassa'``.
    Filtering on ``nom_tipousina == 'BIOMASSA'`` (or any biomass-like label)
    returns an empty DataFrame.  This function applies the correct two-level
    filter automatically when ``fuel='biomass'``.
    """
    if fuel not in FUEL_FILTERS:
        valid = ', '.join(sorted(FUEL_FILTERS.keys()))
        raise KeyError(
            f"Unknown fuel type {fuel!r}.  Valid options are: {valid}"
        )

    if fuel == 'biomass':
        # Two-level filter: thermal plant type + biomass fuel subtype.
        return df[
            (df['nom_tipousina'] == 'TÉRMICA')
            & (df['nom_tipocombustivel'] == 'Biomassa')
        ]

    col, val = FUEL_FILTERS[fuel]  # type: ignore[misc]
    return df[df[col] == val]


def generation_by_subsystem(
    year: int = 2025,
    start: Optional[str | pd.Timestamp] = None,
    end: Optional[str | pd.Timestamp] = None,
    subsystems: Optional[list[str]] = None,
) -> pd.DataFrame:
    """
    Aggregate total generation (MWmed) per subsystem for a date range.

    Loads generation data for ``year``, applies an optional time range filter,
    optionally restricts to a subset of subsystems, and sums ``val_geracao``
    per subsystem.

    Parameters
    ----------
    year : int
        Calendar year of data to load (default 2025).
    start : str or pd.Timestamp or None
        Inclusive lower bound for ``din_instante``.  String dates such as
        ``'2025-01-01'`` work correctly with tz-aware columns.
    end : str or pd.Timestamp or None
        Exclusive upper bound for ``din_instante``.
    subsystems : list[str] or None
        If given, restrict output to those subsystem codes
        (e.g. ``['NE', 'SE']``).  The four valid codes are N, NE, SE, S.

    Returns
    -------
    pd.DataFrame
        Two-column DataFrame with columns ``id_subsistema`` and
        ``val_geracao`` (sum for the period).  Rows correspond to the
        subsystems present in the filtered data (typically 4).

    Notes
    -----
    ``val_geracao`` is in **MWmed** (megawatt-mean per hour), which is
    equivalent to MWh per hour.  Summing across hourly rows yields the
    cumulative energy in the selected period in MWmed·h.  This is **not** the
    same unit as the curtailment datasets (MW instantaneous); never add across
    datasets without noting this difference.
    """
    df = load_generation(
        year=year,
        usecols=['din_instante', 'id_subsistema', 'val_geracao'],
        use_cache=True,
    )
    df = filter_time_range(df, start, end)

    if subsystems is not None:
        df = df[df['id_subsistema'].isin(subsystems)]

    return df.groupby('id_subsistema')['val_geracao'].sum().reset_index()


def generation_by_fuel(
    year: int = 2025,
    start: Optional[str | pd.Timestamp] = None,
    end: Optional[str | pd.Timestamp] = None,
    subsystems: Optional[list[str]] = None,
    fuel: Optional[str] = None,
) -> pd.DataFrame:
    """
    Aggregate generation (MWmed) broken down by subsystem and fuel type.

    Loads generation data for ``year``, applies optional time range, subsystem,
    and fuel type filters, then groups and sums ``val_geracao``.

    Parameters
    ----------
    year : int
        Calendar year of data to load (default 2025).
    start : str or pd.Timestamp or None
        Inclusive lower bound for ``din_instante``.
    end : str or pd.Timestamp or None
        Exclusive upper bound for ``din_instante``.
    subsystems : list[str] or None
        If given, restrict output to those subsystem codes.
    fuel : str or None
        If given, restrict to a specific fuel type using
        :func:`filter_by_fuel`.  Must be one of the keys in
        :data:`FUEL_FILTERS`.  When ``fuel='biomass'`` the result is grouped
        by ``['id_subsistema', 'nom_tipocombustivel']`` (since all rows are
        already TÉRMICA); for any other fuel it groups by
        ``['id_subsistema', 'nom_tipousina']``.

    Returns
    -------
    pd.DataFrame
        Aggregated DataFrame with ``val_geracao`` summed.  Group columns are:

        - ``['id_subsistema', 'nom_tipousina']`` for all fuels except biomass
        - ``['id_subsistema', 'nom_tipocombustivel']`` for biomass

    Notes
    -----
    ``val_geracao`` is in **MWmed** — see :func:`generation_by_subsystem` for
    unit details.
    """
    df = load_generation(
        year=year,
        usecols=[
            'din_instante',
            'id_subsistema',
            'nom_tipousina',
            'nom_tipocombustivel',
            'val_geracao',
        ],
        use_cache=True,
    )
    df = filter_time_range(df, start, end)

    if subsystems is not None:
        df = df[df['id_subsistema'].isin(subsystems)]

    if fuel is not None:
        df = filter_by_fuel(df, fuel)
        if fuel == 'biomass':
            # All remaining rows share nom_tipousina=='TÉRMICA'; group by
            # fuel subtype so the result is meaningful.
            return (
                df.groupby(['id_subsistema', 'nom_tipocombustivel'])['val_geracao']
                .sum()
                .reset_index()
            )

    return (
        df.groupby(['id_subsistema', 'nom_tipousina'])['val_geracao']
        .sum()
        .reset_index()
    )
