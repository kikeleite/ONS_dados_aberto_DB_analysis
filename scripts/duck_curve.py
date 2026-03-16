"""
Duck Curve — Average hourly generation stack + load curve for a given month.

Reproduces the classic "Curva Horária da Demanda Líquida" style chart from ONS/EPE,
showing how solar generation creates the midday belly in net load.

Usage:
    python scripts/duck_curve.py              # defaults: August 2025
    python scripts/duck_curve.py --year 2024 --month 8
"""

import argparse
import sys
from pathlib import Path

# Ensure project root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import matplotlib
matplotlib.use('Agg')

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd

from analysis.helpers.chart_helpers import (
    AMBER, BLUE, FIGSIZE_FULL, GRID_COLOR, NAVY, NEUTRAL_MID,
    SYPA_PALETTE, apply_sypa_style, save_chart,
)
from analysis.loaders.ons_loaders import load_generation, load_load_curve

# Source-specific colors matching the screenshot's visual hierarchy
COLOR_THERMAL = '#8B5E3C'   # brown — baseload thermal at bottom
COLOR_NUCLEAR = '#A0522D'   # darker brown — grouped with thermal
COLOR_HYDRO = BLUE          # blue — bulk of the stack
COLOR_WIND = '#3A9A5C'      # green
COLOR_SOLAR_UTILITY = AMBER # amber — utility-scale solar
COLOR_SOLAR_DER = '#F8D47A' # lighter amber — distributed solar (MMGD)

STACK_ORDER = [
    'Thermal',
    'Hydro',
    'Wind',
    'Solar (Utility)',
    'MMGD',
]
STACK_COLORS = [
    COLOR_THERMAL,
    COLOR_HYDRO,
    COLOR_WIND,
    COLOR_SOLAR_UTILITY,
    COLOR_SOLAR_DER,
]


def classify_source(row: pd.Series) -> str:
    """Map (nom_tipousina, cod_modalidadeoperacao) to display category."""
    tipo = row['nom_tipousina']
    modo = row['cod_modalidadeoperacao']

    if tipo == 'FOTOVOLTAICA':
        if modo == 'Pequenas Usinas (MMGD)':
            return 'MMGD'
        return 'Solar (Utility)'
    if tipo == 'EOLIELÉTRICA':
        return 'Wind'
    if tipo in ('TÉRMICA', 'NUCLEAR'):
        return 'Thermal'
    if tipo == 'HIDROELÉTRICA':
        return 'Hydro'
    return 'Other'


def build_duck_curve(year: int = 2025, month: int = 8) -> Path:
    month_name = pd.Timestamp(year=year, month=month, day=1).strftime('%B')
    print(f"Building duck curve for {month_name} {year}...")

    # ------------------------------------------------------------------
    # 1. Load generation — need type + operating mode + value + timestamp
    # ------------------------------------------------------------------
    print("  Loading generation data...")
    gen_cols = ['din_instante', 'nom_tipousina', 'cod_modalidadeoperacao', 'val_geracao']
    gen = load_generation(year, usecols=gen_cols)
    gen['din_instante'] = pd.to_datetime(gen['din_instante'], utc=True)
    gen = gen[gen['din_instante'].dt.month == month].copy()
    print(f"    {len(gen):,} generation rows for month {month}")

    # 2. Classify each row into display category
    gen['source'] = gen.apply(classify_source, axis=1)

    # 3. Aggregate: total MW per (hour-of-day, source), averaged across days
    gen['hour'] = gen['din_instante'].dt.hour
    n_days = gen['din_instante'].dt.date.nunique()
    print(f"    {n_days} days in dataset")

    hourly_source = (
        gen.groupby(['hour', 'source'])['val_geracao']
        .sum()          # total MW across all plants per (hour, source) across all days
        .unstack('source')
        .fillna(0)
        / n_days        # average per day
    )

    # Ensure columns are in the right stacking order
    hourly_source = hourly_source.reindex(columns=STACK_ORDER, fill_value=0)

    # ------------------------------------------------------------------
    # 4. Load load curve — total system load per hour, averaged across days
    # ------------------------------------------------------------------
    print("  Loading load curve data...")
    load = load_load_curve(year)
    load['din_instante'] = pd.to_datetime(load['din_instante'], utc=True)
    load = load[load['din_instante'].dt.month == month].copy()
    load['hour'] = load['din_instante'].dt.hour

    hourly_load = (
        load.groupby('hour')['val_cargaenergiahomwmed']
        .sum()          # sum across subsystems per hour across all days
        / n_days        # average per day
    )

    # ------------------------------------------------------------------
    # 5. Compute net load (load minus MMGD only — DER behind the meter)
    # ------------------------------------------------------------------
    net_load = hourly_load - hourly_source['MMGD']

    # ------------------------------------------------------------------
    # 6. Plot
    # ------------------------------------------------------------------
    print("  Rendering chart...")
    hours = hourly_source.index.values
    fig, ax = plt.subplots(figsize=FIGSIZE_FULL)

    # Stacked area
    stack_values = [hourly_source[col].values for col in STACK_ORDER]
    ax.stackplot(
        hours,
        *stack_values,
        labels=STACK_ORDER,
        colors=STACK_COLORS,
        alpha=0.85,
    )

    # Load curve — dashed black line
    ax.plot(
        hours, hourly_load.values,
        color=NAVY, linewidth=2, linestyle='--',
        label='Load (gross)', zorder=5,
    )

    # Net load — dashed red line
    ax.plot(
        hours, net_load.values,
        color='#C0392B', linewidth=2, linestyle='--',
        label='Net load (excl. MMGD)', zorder=5,
    )

    # ------------------------------------------------------------------
    # Intraday period dividers (vertical dashed lines + labels)
    # ------------------------------------------------------------------
    y_min, y_max = ax.get_ylim()
    for boundary in (7, 18):
        ax.axvline(boundary, color=NEUTRAL_MID, linewidth=1.5, linestyle='--', zorder=3)

    label_y = y_min + 0.03 * (y_max - y_min)
    period_labels = [
        (3.5,  'Off-peak\n(night)'),
        (12.5, 'Shoulder\n(day)'),
        (20.5, 'Peak\n(evening)'),
    ]
    for x_pos, label in period_labels:
        ax.text(
            x_pos, label_y, label,
            ha='center', va='bottom', fontsize=9, fontfamily='Arial',
            fontweight='bold', color=NEUTRAL_MID,
            bbox=dict(boxstyle='round,pad=0.3', facecolor='white',
                      edgecolor=NEUTRAL_MID, alpha=0.85),
        )

    # Formatting
    ax.set_title(f'Average Hourly Generation Stack vs Load — {month_name} {year}', pad=20)
    ax.set_xlabel('Hour of Day')
    ax.set_ylabel('Power (MW)')
    ax.set_xlim(0, 23)
    ax.set_xticks(range(0, 24))
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{int(x):02d}:00'))
    plt.setp(ax.get_xticklabels(), rotation=45, ha='right')
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{x / 1000:,.0f} GW'))

    # Legend outside plot, below
    ax.legend(
        loc='upper center',
        bbox_to_anchor=(0.5, -0.18),
        ncol=4,
        frameon=False,
        fontsize=9,
    )

    apply_sypa_style(ax)

    fig.tight_layout()
    out = save_chart(fig, f'duck_curve_{year}_{month:02d}.png')
    print(f"  Saved to {out}")
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Generate duck curve chart')
    parser.add_argument('--year', type=int, default=2025)
    parser.add_argument('--month', type=int, default=8)
    args = parser.parse_args()
    build_duck_curve(args.year, args.month)
