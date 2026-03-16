"""
Cross-dataset correlation query functions for ONS analysis.

Provides two public functions for the highest-value cross-dataset questions:

    cmo_curtailment_correlation() — "Does curtailment drive down marginal cost?"
    load_vs_generation_mix()     — "How does the generation mix track demand?"

TEMPORAL GRANULARITY NOTES
---------------------------
- CMO and curtailment are both half-hourly (30-minute intervals). No resampling
  is needed when joining these two datasets together.
- Generation and load curve are both hourly (1-hour intervals). No resampling
  is needed when joining these two datasets together.
- Do NOT join CMO/curtailment directly with generation/load curve without first
  resampling the half-hourly data to hourly (see resample_cmo_to_hourly() and
  resample_curtailment_to_hourly() in analysis.helpers.time_helpers).

KNOWN DATA GAPS
---------------
- CMO 2025-05-16: The ONS published no CMO records for this date. The gap
  is real missing data, not a zero-price period. All correlation functions
  use dropna(subset=['val_cmo']) to exclude these rows rather than filling
  with zero, which would produce spurious correlation signals.

SOLAR CURTAILMENT COVERAGE
---------------------------
- Solar curtailment (RESTRICAO_COFF_FOTOVOLTAICA) in 2025 covers only NE and
  SE subsystems. N and S have no solar curtailment events. cmo_curtailment_correlation()
  handles this gracefully — it only returns correlations for subsystems that
  appear in the curtailment data after the merge.
"""

from __future__ import annotations

from typing import Optional

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from analysis.helpers.chart_helpers import save_chart
from analysis.helpers.time_helpers import filter_time_range
from analysis.loaders.ons_loaders import (
    load_cmo,
    load_generation,
    load_load_curve,
    load_solar_curtailment,
    load_wind_curtailment,
)
from analysis.queries.curtailment import add_curtailment


def cmo_curtailment_correlation(
    source: str = 'solar',
    year: int = 2025,
    start: Optional[str] = None,
    end: Optional[str] = None,
    subsystems: Optional[list[str]] = None,
    save_charts: bool = False,
) -> dict:
    """
    Join CMO with curtailment at half-hourly granularity and compute per-subsystem
    Pearson correlation coefficients between curtailment and marginal cost.

    Both CMO and curtailment are half-hourly (30-minute intervals) so no
    resampling is needed for this join. The merge uses a left join from CMO
    (CMO is the reference — it has all 4 subsystems). Curtailment NaN values
    (subsystems with no curtailment events) are filled with 0.

    CMO NaN gap: 2025-05-16 has no CMO records in the ONS data. These rows
    are excluded via dropna(subset=['val_cmo']) before correlation computation
    to avoid spurious results — they are NOT filled with zero.

    Solar curtailment in 2025 only covers NE and SE subsystems. N and S
    subsystems will have no curtailment records and will be absent from the
    returned correlations dict.

    Parameters
    ----------
    source : str
        Curtailment data source: 'solar' or 'wind'. Raises ValueError if invalid.
    year : int
        Year to load (default 2025).
    start : str or None
        Inclusive lower bound for time range filter (e.g. '2025-03-01').
    end : str or None
        Exclusive upper bound for time range filter.
    subsystems : list[str] or None
        If provided, filter both CMO and curtailment to these subsystem codes.
    save_charts : bool
        If True, save a scatter + regression chart for each subsystem as a PNG
        in outputs/charts/. Filename: cmo_vs_{source}_curtailment_{subsystem}_{year}.png

    Returns
    -------
    dict with keys:
        'data'         : pd.DataFrame — merged CMO + curtailment with columns
                         din_instante, id_subsistema, val_cmo, curtailment
        'correlations' : dict[str, float] — subsystem code -> Pearson r

    Raises
    ------
    ValueError
        If source is not 'solar' or 'wind'.
    """
    # 1. Load CMO
    cmo = load_cmo(year=year, usecols=['din_instante', 'id_subsistema', 'val_cmo'], use_cache=True)

    # 2. Load curtailment based on source param
    if source == 'solar':
        curt = load_solar_curtailment(
            year=year,
            usecols=['din_instante', 'id_subsistema', 'val_geracao', 'val_geracaoreferencia'],
            use_cache=True,
        )
    elif source == 'wind':
        curt = load_wind_curtailment(
            year=year,
            usecols=['din_instante', 'id_subsistema', 'val_geracao', 'val_geracaoreferencia'],
            use_cache=True,
        )
    else:
        raise ValueError(f"source must be 'solar' or 'wind', got {source!r}")

    # 3. Apply time range filter to both
    cmo = filter_time_range(cmo, start=start, end=end)
    curt = filter_time_range(curt, start=start, end=end)

    # 4. Apply subsystem filter if provided
    if subsystems is not None:
        cmo = cmo[cmo['id_subsistema'].isin(subsystems)]
        curt = curt[curt['id_subsistema'].isin(subsystems)]

    # 5. Compute curtailment derived field
    curt = add_curtailment(curt)

    # 6. Aggregate curtailment by (din_instante, id_subsistema) — sum across plants
    curt_agg = (
        curt.groupby(['din_instante', 'id_subsistema'])['curtailment']
        .sum()
        .reset_index()
    )

    # 7. Merge CMO (left) with aggregated curtailment — CMO is the reference
    merged = cmo.merge(curt_agg, on=['din_instante', 'id_subsistema'], how='left')

    # 8. Fill NaN curtailment with 0 (subsystems with no curtailment events => 0, not NaN)
    merged['curtailment'] = merged['curtailment'].fillna(0)

    # 9. Do NOT fill NaN val_cmo — 2025-05-16 gap is real missing data.
    #    Drop CMO NaN rows before computing per-subsystem correlations.
    merged_clean = merged.dropna(subset=['val_cmo'])

    # 10. Compute per-subsystem Pearson correlation
    correlations: dict[str, float] = {}
    for subsystem, sub_df in merged_clean.groupby('id_subsistema'):
        corr = sub_df[['curtailment', 'val_cmo']].dropna().corr().iloc[0, 1]
        correlations[subsystem] = float(corr)

    # 11. Optionally save scatter + regression charts
    if save_charts:
        from analysis.helpers.chart_helpers import NAVY, AMBER, apply_sypa_style
        for subsystem, sub_df in merged_clean.groupby('id_subsistema'):
            fig, ax = plt.subplots()
            sns.regplot(
                data=sub_df,
                x='curtailment',
                y='val_cmo',
                scatter_kws={'alpha': 0.15, 's': 8, 'color': NAVY},
                line_kws={'color': AMBER, 'linewidth': 2},
                ax=ax,
            )
            ax.set_title(f'{subsystem}: CMO vs {source.title()} Curtailment ({year})')
            ax.set_xlabel('Curtailment (MW)')
            ax.set_ylabel('CMO (R$/MWh)')
            apply_sypa_style(ax)
            filename = f'cmo_vs_{source}_curtailment_{subsystem}_{year}.png'
            save_chart(fig, filename)

    return {
        'data': merged,
        'correlations': correlations,
    }


def load_vs_generation_mix(
    year: int = 2025,
    start: Optional[str] = None,
    end: Optional[str] = None,
    subsystem: Optional[str] = None,
    save_chart_flag: bool = False,
) -> dict:
    """
    Join hourly generation pivot with hourly load curve for a given subsystem.

    Both generation and load curve data are hourly MWmed (megawatt-mean per
    hour) — no resampling is needed for this join. The generation data is
    pivoted so each fuel type becomes a column (stacked area chart-ready).

    The stacked area chart shows the relative contribution of each fuel type
    against the total load demand, making it easy to see how generation mix
    tracks demand over time.

    Parameters
    ----------
    year : int
        Year to load (default 2025).
    start : str or None
        Inclusive lower bound for time range filter.
    end : str or None
        Exclusive upper bound for time range filter.
    subsystem : str or None
        Subsystem code to analyse (e.g. 'SE', 'NE', 'N', 'S').
        Defaults to 'SE' (largest subsystem) if None.
    save_chart_flag : bool
        If True, save a 2-panel chart (stacked area generation + line load curve)
        to outputs/charts/. Filename: load_vs_genmix_{subsystem}_{year}.png

    Returns
    -------
    dict with keys:
        'data'      : pd.DataFrame — joined DataFrame with generation fuel columns
                      plus val_cargaenergiahomwmed (load curve). Index is din_instante.
        'subsystem' : str — the subsystem code used for filtering
    """
    # Default subsystem to 'SE' (largest) if not specified
    if subsystem is None:
        subsystem = 'SE'

    # 1. Load generation
    gen = load_generation(
        year=year,
        usecols=['din_instante', 'id_subsistema', 'nom_tipousina', 'val_geracao'],
        use_cache=True,
    )

    # 2. Load load curve
    load_df = load_load_curve(year=year, use_cache=True)

    # 3. Apply time range filter to both
    gen = filter_time_range(gen, start=start, end=end)
    load_df = filter_time_range(load_df, start=start, end=end)

    # 4. Filter both to the chosen subsystem
    gen = gen[gen['id_subsistema'] == subsystem]
    load_df = load_df[load_df['id_subsistema'] == subsystem]

    # 5. Pivot generation: rows = din_instante, columns = nom_tipousina
    gen_pivot = (
        gen.groupby(['din_instante', 'nom_tipousina'])['val_geracao']
        .sum()
        .unstack(fill_value=0)
    )

    # 6. Index load curve on din_instante
    load_indexed = load_df.set_index('din_instante')['val_cargaenergiahomwmed']

    # 7. Join — both are hourly, no resampling needed; both in MWmed units
    combined = gen_pivot.join(load_indexed)

    # 8. Optionally save 2-panel chart
    if save_chart_flag:
        from analysis.helpers.chart_helpers import SYPA_PALETTE, NAVY, apply_sypa_style
        fig, axes = plt.subplots(2, 1, figsize=(7, 5.5))

        gen_pivot.plot.area(ax=axes[0], alpha=0.7, color=SYPA_PALETTE[:len(gen_pivot.columns)])
        axes[0].set_title(f'{subsystem}: Generation Mix')
        axes[0].set_ylabel('MWmed')
        axes[0].set_xlabel('')
        axes[0].legend(bbox_to_anchor=(1.02, 1), loc='upper left', borderaxespad=0)
        apply_sypa_style(axes[0])

        combined['val_cargaenergiahomwmed'].plot(ax=axes[1], color=NAVY, linewidth=1.5)
        axes[1].set_title(f'{subsystem}: Load Curve')
        axes[1].set_ylabel('MWmed')
        axes[1].set_xlabel('Time')
        apply_sypa_style(axes[1])

        plt.tight_layout()
        filename = f'load_vs_genmix_{subsystem}_{year}.png'
        save_chart(fig, filename)

    return {
        'data': combined,
        'subsystem': subsystem,
    }
