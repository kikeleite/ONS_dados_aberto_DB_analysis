"""
Advanced metrics for ONS grid analysis.

    renewable_penetration() — Renewable share of total generation by subsystem and period
    load_patterns()         — Daily/weekly/seasonal load patterns and load factor
    dispatch_merit_order()  — In-merit vs out-of-merit thermal dispatch by comparing CMO to CVU

BIOMASS NOTE
------------
Biomass is classified in the generation data as nom_tipousina='TÉRMICA' with
nom_tipocombustivel='Biomassa'. It is NOT listed as a separate nom_tipousina
value, so a two-level filter is required to include it in renewable calculations:

    is_renewable = (
        (nom_tipousina IN RENEWABLE_TIPOUSINA)
        OR (nom_tipousina == 'TÉRMICA' AND nom_tipocombustivel == 'Biomassa')
    )

Omitting the biomass clause causes SE annual renewable penetration to read
~2 percentage points too low.

PERIOD COLUMN NOTE
------------------
Period columns use integer month/quarter (dt.month, dt.quarter) rather than
dt.to_period(). This avoids Period vs string comparison pitfalls documented
in Phase 2 research notes.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from analysis.helpers.chart_helpers import plot_grouped_comparison, save_chart, apply_sypa_style, NAVY, AMBER
from analysis.helpers.time_helpers import filter_time_range
from analysis.loaders.ons_loaders import load_cmo, load_cvu, load_generation, load_load_curve

# Plant types that count as renewable (without the biomass special case).
# Biomass is TÉRMICA subtype — handled separately in renewable_penetration().
RENEWABLE_TIPOUSINA = ['HIDROELÉTRICA', 'EOLIELÉTRICA', 'FOTOVOLTAICA']


def renewable_penetration(
    year: int = 2025,
    freq: str = 'M',
    subsystems: Optional[list[str]] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    save_charts: bool = False,
) -> dict:
    """
    Compute renewable share of total generation by subsystem and period.

    Renewable sources include: Hydroelectric, Wind, Solar (nom_tipousina), and
    Biomass thermal (nom_tipousina='TÉRMICA' AND nom_tipocombustivel='Biomassa').

    Parameters
    ----------
    year : int
        Year to load (default 2025).
    freq : str
        Aggregation frequency. One of:
        'M' — monthly (period column = integer month 1-12)
        'Q' — quarterly (period column = integer quarter 1-4)
        'Y' — annual (period column = constant string 'Annual')
    subsystems : list[str] or None
        If provided, filter to these subsystem codes (e.g. ['SE', 'NE']).
    start : str or None
        Inclusive lower bound for time range filter (e.g. '2025-03-01').
        Applied BEFORE creating the period column to avoid Period vs string issues.
    end : str or None
        Exclusive upper bound for time range filter.
    save_charts : bool
        If True, save a bar chart of renewable_pct by period and subsystem.
        Filename: renewable_penetration_{freq}_{year}.png

    Returns
    -------
    dict with keys:
        'data' : pd.DataFrame — indexed by (id_subsistema, period) with columns:
                 total_gen, renewable_gen, renewable_pct
        'freq' : str — the freq parameter used
    """
    # 1. Load generation with required columns only
    df = load_generation(
        year=year,
        usecols=['din_instante', 'id_subsistema', 'nom_tipousina', 'nom_tipocombustivel', 'val_geracao'],
        use_cache=True,
    )

    # 2. Apply time range filter FIRST (before creating period column)
    df = filter_time_range(df, start=start, end=end)

    # 3. Filter to requested subsystems if provided
    if subsystems is not None:
        df = df[df['id_subsistema'].isin(subsystems)]

    # 4. Two-level renewable filter: standard types OR biomass thermal
    is_renewable = (
        df['nom_tipousina'].isin(RENEWABLE_TIPOUSINA)
        | ((df['nom_tipousina'] == 'TÉRMICA') & (df['nom_tipocombustivel'] == 'Biomassa'))
    )
    df = df.copy()
    df['is_renewable'] = is_renewable

    # 5. Create period column using integer month/quarter (NOT dt.to_period())
    if freq == 'M':
        df['period'] = df['din_instante'].dt.month
    elif freq == 'Q':
        df['period'] = df['din_instante'].dt.quarter
    else:
        # freq == 'Y' or any other value — collapse to single annual period
        df['period'] = 'Annual'

    # 6. Two-groupby pattern: total generation and renewable generation
    total = (
        df.groupby(['id_subsistema', 'period'])['val_geracao']
        .sum()
        .rename('total_gen')
    )
    ren = (
        df[df['is_renewable']]
        .groupby(['id_subsistema', 'period'])['val_geracao']
        .sum()
        .rename('renewable_gen')
    )

    # 7. Combine into a single result DataFrame
    result = pd.concat([total, ren], axis=1).reset_index()
    result['renewable_gen'] = result['renewable_gen'].fillna(0)
    result['renewable_pct'] = (result['renewable_gen'] / result['total_gen'] * 100).round(2)

    # 8. Optionally save chart
    if save_charts:
        fig, ax = plot_grouped_comparison(
            result,
            x='period',
            y='renewable_pct',
            hue='id_subsistema',
            kind='bar',
            title=f'Renewable Penetration by Subsystem ({year})',
            ylabel='Renewable %',
        )
        save_chart(fig, f'renewable_penetration_{freq}_{year}.png')

    return {'data': result, 'freq': freq}


def load_patterns(
    year: int = 2025,
    subsystem: Optional[str] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    save_charts: bool = False,
) -> dict:
    """
    Extract daily/weekly/seasonal load patterns and load factor from load curve data.

    Parameters
    ----------
    year : int
        Year to load (default 2025).
    subsystem : str or None
        Single subsystem code to analyse (e.g. 'SE'). If None, all subsystems
        are included. The heatmap_data pivot is computed on the first subsystem
        found (alphabetically) when subsystem is None.
    start : str or None
        Inclusive lower bound for time range filter (e.g. '2025-03-01').
    end : str or None
        Exclusive upper bound for time range filter.
    save_charts : bool
        If True, save:
        - load_heatmap_{sub}_{year}.png    — 24x7 load heatmap (GWmed scale)
        - load_daily_profile_{year}.png    — average load by hour bar chart

    Returns
    -------
    dict with keys:
        'daily_profile'  : pd.DataFrame — mean load by (id_subsistema, hour)
        'weekly_profile' : pd.DataFrame — mean load by (id_subsistema, day_of_week)
        'seasonal'       : pd.DataFrame — mean/max/min/std load by (id_subsistema, month)
        'load_factor'    : pd.DataFrame — mean, max, load_factor by id_subsistema
        'heatmap_data'   : pd.DataFrame — pivot table (24 hours x 7 days) for a single subsystem
    """
    # 1. Load the load curve
    lc = load_load_curve(year=year, use_cache=True)

    # 2. Apply time range filter FIRST
    lc = filter_time_range(lc, start=start, end=end)

    # 3. Filter to a single subsystem if provided
    if subsystem is not None:
        lc = lc[lc['id_subsistema'] == subsystem]

    # 4. .copy() before mutation — never mutate input DataFrames
    lc = lc.copy()

    # 5. Add time feature columns
    lc['hour'] = lc['din_instante'].dt.hour
    lc['day_of_week'] = lc['din_instante'].dt.dayofweek
    lc['month'] = lc['din_instante'].dt.month

    val_col = 'val_cargaenergiahomwmed'

    # 6. Compute the five result DataFrames
    daily_profile = (
        lc.groupby(['id_subsistema', 'hour'])[val_col]
        .mean()
        .reset_index()
    )

    weekly_profile = (
        lc.groupby(['id_subsistema', 'day_of_week'])[val_col]
        .mean()
        .reset_index()
    )

    seasonal = (
        lc.groupby(['id_subsistema', 'month'])[val_col]
        .agg(['mean', 'max', 'min', 'std'])
        .reset_index()
    )

    load_factor_agg = (
        lc.groupby('id_subsistema')[val_col]
        .agg(['mean', 'max'])
        .reset_index()
    )
    load_factor_agg['load_factor'] = (load_factor_agg['mean'] / load_factor_agg['max']).round(4)
    load_factor = load_factor_agg

    # heatmap is a single-subsystem view — use the specified subsystem or the first one
    if subsystem is not None:
        heatmap_sub_df = lc
    else:
        first_sub = sorted(lc['id_subsistema'].unique())[0]
        heatmap_sub_df = lc[lc['id_subsistema'] == first_sub]

    heatmap_data = heatmap_sub_df.pivot_table(
        values=val_col,
        index='hour',
        columns='day_of_week',
        aggfunc='mean',
    )

    # 7. Optionally save charts
    if save_charts:
        sub_label = subsystem if subsystem is not None else 'all'

        # Heatmap (scale to GWmed for readability) — navy-to-amber SYPA palette
        import matplotlib.colors as mcolors
        sypa_seq_cmap = mcolors.LinearSegmentedColormap.from_list(
            'sypa_sequential', ['#FFFFFF', AMBER, NAVY])
        fig_hm, ax_hm = plt.subplots(figsize=(10, 8))
        sns.heatmap(heatmap_data / 1000, cmap=sypa_seq_cmap, ax=ax_hm, annot=False)
        ax_hm.set_title(f'Load Heatmap (GWmed) — {sub_label.upper()} {year}')
        ax_hm.set_xlabel('Day of Week (0=Mon)')
        ax_hm.set_ylabel('Hour of Day')
        save_chart(fig_hm, f'load_heatmap_{sub_label}_{year}.png')

        # Daily profile bar chart
        fig_dp, ax_dp = plot_grouped_comparison(
            daily_profile,
            x='hour',
            y=val_col,
            hue='id_subsistema',
            kind='bar',
            title=f'Average Load by Hour ({year})',
        )
        save_chart(fig_dp, f'load_daily_profile_{year}.png')

    return {
        'daily_profile': daily_profile,
        'weekly_profile': weekly_profile,
        'seasonal': seasonal,
        'load_factor': load_factor,
        'heatmap_data': heatmap_data,
    }


def dispatch_merit_order(
    year: int = 2025,
    subsystems: Optional[list[str]] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    save_charts: bool = False,
) -> dict:
    """
    Determine which thermal plants are economically dispatched (in-merit) vs
    curtailed (out-of-merit) by comparing weekly marginal cost (CMO) against
    each plant's variable unit cost (CVU).

    A plant is **in-merit** when val_cmo > val_cvu — the system marginal cost
    exceeds the plant's variable cost, so the plant is economically dispatched.
    A plant is **out-of-merit** when val_cmo <= val_cvu.

    WEEK ALIGNMENT
    --------------
    CVU uses Saturday-to-Friday operational weeks (dat_iniciosemana is Saturday,
    timezone-naive). CMO is half-hourly with tz-aware timestamps. This function
    resamples CMO with a 'W-FRI' (week ending Friday) anchor, then subtracts 6
    days to derive the Saturday week_start, producing alignment with CVU's
    dat_iniciosemana.

    The .dt.tz_localize(None) step is critical: without it, the merge between
    tz-aware CMO week_start and tz-naive CVU dat_iniciosemana produces 0 rows.

    UNMATCHED PLANTS
    ----------------
    4 thermal plants in CVU have no match in plant_registry.csv:
        JS_PEREIRA (NE), AUR.CHAVES (SE), FGASPARIAN (SE), M.LAGO (SE)
    These are likely decommissioned plants. They appear in the result with
    NaN id_ons — this is expected, not a join failure.

    Parameters
    ----------
    year : int
        Year to load (default 2025).
    subsystems : list[str] or None
        If provided, filter CVU to these subsystem codes (e.g. ['SE', 'NE']).
        CMO is resampled across all subsystems and then joined — this is
        intentional so that filtering CMO before resample doesn't discard data.
    start : str or None
        Inclusive lower bound applied to CVU's dat_iniciosemana
        (e.g. '2025-01-01'). Do NOT use filter_time_range() here — CVU has
        dat_iniciosemana (tz-naive date), not din_instante.
    end : str or None
        Exclusive upper bound applied to CVU's dat_iniciosemana.
    save_charts : bool
        If True, save:
        - merit_summary_{year}.png — bar chart of in-merit vs out-of-merit
          count per subsystem
        - merit_stack_{year}.png — horizontal stacked bar of plants sorted by
          val_cvu for the last complete week in the filtered range

    Returns
    -------
    dict with key:
        'data' : pd.DataFrame — one row per (plant-week), columns include
                 all CVU columns, id_ons (NaN for 4 unmatched plants),
                 week_start, val_cmo, in_merit
    """
    # Step 1: Load CVU, CMO, and plant registry
    cvu = load_cvu(year=year, use_cache=True)
    cmo = load_cmo(
        year=year,
        usecols=['din_instante', 'id_subsistema', 'val_cmo'],
        use_cache=True,
    )
    reg = pd.read_csv(Path('data/plant_registry.csv'), sep=';')

    # Step 2: Resample CMO to weekly means with Saturday week_start
    # 'W-FRI' anchor means "week ending Friday" — subtracting 6 days gives Saturday,
    # which matches CVU's dat_iniciosemana (Saturday week start).
    # .dt.tz_localize(None) strips timezone so the merge with tz-naive CVU dates works.
    cmo_weekly = (
        cmo.set_index('din_instante')
        .groupby('id_subsistema')[['val_cmo']]
        .resample('W-FRI')
        .mean()
        .reset_index()
    )
    cmo_weekly['week_start'] = (
        cmo_weekly['din_instante'].dt.normalize() - pd.Timedelta(days=6)
    ).dt.tz_localize(None)

    # Step 3: Filter CVU by time range and subsystem
    # Do NOT use filter_time_range() — it expects din_instante (tz-aware).
    # CVU uses dat_iniciosemana (tz-naive date-only column).
    if start:
        cvu = cvu[cvu['dat_iniciosemana'] >= pd.Timestamp(start)]
    if end:
        cvu = cvu[cvu['dat_iniciosemana'] < pd.Timestamp(end)]
    if subsystems:
        cvu = cvu[cvu['id_subsistema'].isin(subsystems)]

    # Step 4: Join CVU with plant registry (cod_usinaplanejamento → id_ons crosswalk)
    # 4 documented decommissioned plants will have NaN id_ons — expected, not a failure.
    cvu_with_ons = cvu.merge(
        reg[['cod_usinaplanejamento', 'id_ons']],
        on='cod_usinaplanejamento',
        how='left',
    )

    # Join with weekly CMO on (id_subsistema, week_start == dat_iniciosemana)
    merged = cvu_with_ons.merge(
        cmo_weekly[['id_subsistema', 'week_start', 'val_cmo']],
        left_on=['id_subsistema', 'dat_iniciosemana'],
        right_on=['id_subsistema', 'week_start'],
        how='left',
    )

    # Step 5: Compute in_merit flag
    # True = CMO > CVU → plant is economically dispatched (in-merit)
    # False = CMO <= CVU → plant is out-of-merit (too expensive)
    merged['in_merit'] = merged['val_cmo'] > merged['val_cvu']

    # Step 6: Optionally save charts
    if save_charts:
        # Summary bar chart: in-merit vs out-of-merit count per subsystem
        summary = (
            merged.groupby(['id_subsistema', 'in_merit'])
            .size()
            .reset_index(name='count')
        )
        summary['merit_label'] = summary['in_merit'].map(
            {True: 'In-merit', False: 'Out-of-merit'}
        )
        fig_sum, ax_sum = plot_grouped_comparison(
            summary,
            x='id_subsistema',
            y='count',
            hue='merit_label',
            kind='bar',
            title=f'Dispatch Merit Order Summary ({year})',
            ylabel='Plant-Week Count',
        )
        save_chart(fig_sum, f'merit_summary_{year}.png')

        # Merit stack chart: plants sorted by val_cvu for the last complete week
        last_week = merged['dat_iniciosemana'].dropna().max()
        week_df = merged[merged['dat_iniciosemana'] == last_week].copy()
        if len(week_df) > 0:
            week_df = week_df.sort_values('val_cvu').reset_index(drop=True)
            from analysis.helpers.chart_helpers import BLUE, NEUTRAL_LIGHT
            colors = week_df['in_merit'].map({True: NAVY, False: NEUTRAL_LIGHT})
            plant_labels = week_df.get('nom_usina', week_df['cod_usinaplanejamento'].astype(str))

            fig_stack, ax_stack = plt.subplots(figsize=(7, max(5.5, len(week_df) * 0.2)))
            ax_stack.barh(
                y=range(len(week_df)),
                width=week_df['val_cvu'],
                color=colors,
            )
            ax_stack.set_yticks(range(len(week_df)))
            ax_stack.set_yticklabels(plant_labels, fontsize=9)
            ax_stack.set_xlabel('CVU (R$/MWh)')
            ax_stack.set_title(
                f'Merit Stack — Week of {last_week.date()} ({year})\n'
                'Navy = In-merit, Grey = Out-of-merit'
            )
            # Horizontal bar chart needs vertical grid
            ax_stack.xaxis.grid(True, color='#EBEBEB', linewidth=0.6)
            ax_stack.yaxis.grid(False)
            ax_stack.set_axisbelow(True)
            fig_stack.tight_layout()
            save_chart(fig_stack, f'merit_stack_{year}.png')

    # Step 7: Return
    return {'data': merged}
