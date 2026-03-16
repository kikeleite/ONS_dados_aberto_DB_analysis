"""
Curtailment derived-field calculation and subsystem aggregation queries.

Curtailment is not stored directly in the raw ONS data — it is computed as:

    curtailment = val_geracaoreferencia - val_geracao

Both val_geracaoreferencia and val_geracao are confirmed non-null in 2025
curtailment data (0 nulls across the full year).

UNIT NOTE: val_geracao and val_geracaoreferencia in the curtailment datasets
are in **MW (instantaneous)**, NOT MWmed like the generation dataset.
Do NOT aggregate curtailment values directly with generation values without
explicit unit conversion. The half-hourly curtailment values represent
instantaneous power snapshots, not average power over the interval.

Dataset coverage in 2025:
- Solar curtailment (RESTRICAO_COFF_FOTOVOLTAICA): NE and SE subsystems only.
  N and S have no solar curtailment records in 2025.
- Wind curtailment (RESTRICAO_COFF_EOLICA): all 4 subsystems (N, NE, SE, S).
"""

from typing import Optional

import pandas as pd

from analysis.loaders.ons_loaders import load_solar_curtailment, load_wind_curtailment
from analysis.helpers.time_helpers import filter_time_range


def add_curtailment(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add a derived 'curtailment' column to a solar or wind curtailment DataFrame.

    The curtailment value is defined as:

        curtailment = val_geracaoreferencia - val_geracao

    A positive value means generation was curtailed below the reference level.
    A negative value would indicate generation above reference (rare/artefact).

    UNIT NOTE: The curtailment column is in **MW (instantaneous)**, matching
    val_geracao and val_geracaoreferencia in the curtailment datasets. This
    differs from val_geracao in the generation dataset, which is in MWmed
    (average power over the hour). Do not mix these across datasets without
    explicit unit conversion.

    Parameters
    ----------
    df : pd.DataFrame
        A solar or wind curtailment DataFrame. Must contain columns
        'val_geracaoreferencia' and 'val_geracao'. The input is never mutated —
        a copy is always returned.

    Returns
    -------
    pd.DataFrame
        A copy of the input DataFrame with a new 'curtailment' column appended.
    """
    result = df.copy()
    result['curtailment'] = result['val_geracaoreferencia'] - result['val_geracao']
    return result


def curtailment_by_subsystem(
    source: str,
    year: int = 2025,
    start: Optional[str] = None,
    end: Optional[str] = None,
    subsystems: Optional[list] = None,
) -> pd.DataFrame:
    """
    Load curtailment data, apply optional filters, and return total curtailment
    aggregated per subsystem.

    Parameters
    ----------
    source : str
        Data source to use. Must be 'solar' or 'wind'.
        - 'solar': loads RESTRICAO_COFF_FOTOVOLTAICA. In 2025, only NE and SE
          subsystems have solar curtailment records.
        - 'wind': loads RESTRICAO_COFF_EOLICA. In 2025, all 4 subsystems (N,
          NE, SE, S) have wind curtailment records.
    year : int
        Year to load (default 2025).
    start : str or None
        Inclusive lower bound for time range filtering (e.g. '2025-03-01').
        Passed directly to filter_time_range().
    end : str or None
        Exclusive upper bound for time range filtering (e.g. '2025-04-01').
        Passed directly to filter_time_range().
    subsystems : list or None
        If provided, filters to only the given subsystem codes
        (e.g. ['NE', 'SE']). Pass None to include all subsystems.

    Returns
    -------
    pd.DataFrame
        DataFrame with columns: id_subsistema, curtailment.
        Each row is the total (sum) curtailment for one subsystem over the
        selected time range.

    Raises
    ------
    ValueError
        If source is not 'solar' or 'wind'.

    Notes
    -----
    Curtailment units are MW (instantaneous). Summing half-hourly MW values
    does not yield MWh directly — use resample_curtailment_to_hourly() for
    cross-dataset joins that require consistent temporal granularity.
    """
    if source == 'solar':
        df = load_solar_curtailment(
            year=year,
            usecols=['din_instante', 'id_subsistema', 'val_geracao', 'val_geracaoreferencia'],
            use_cache=True,
        )
    elif source == 'wind':
        df = load_wind_curtailment(
            year=year,
            usecols=['din_instante', 'id_subsistema', 'val_geracao', 'val_geracaoreferencia'],
            use_cache=True,
        )
    else:
        raise ValueError(
            f"source must be 'solar' or 'wind', got {source!r}"
        )

    df = filter_time_range(df, start=start, end=end)

    if subsystems is not None:
        df = df[df['id_subsistema'].isin(subsystems)]

    df = add_curtailment(df)

    return df.groupby('id_subsistema')['curtailment'].sum().reset_index()
