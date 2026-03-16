"""
Subsystem price divergence analysis (2025).

For each half-hour period, checks whether CMO/PLD prices differ across
Brazil's 4 subsystems (SE, S, NE, N). Price divergence = transmission
congestion between regions.
"""
import sys
sys.path.insert(0, '.')

import pandas as pd
from analysis.loaders.ons_loaders import load_cmo

# Load 2025 half-hourly CMO data
cmo = load_cmo(2025, usecols=['din_instante', 'id_subsistema', 'val_cmo'])

# Pivot: one row per timestamp, one column per subsystem
prices = cmo.pivot_table(
    index='din_instante',
    columns='id_subsistema',
    values='val_cmo',
    aggfunc='first',
)

# A period is "divergent" if not all 4 subsystem prices are equal
# Use nunique across columns - if >1, prices diverged
prices['n_unique'] = prices.nunique(axis=1)
prices['diverged'] = prices['n_unique'] > 1
prices['month'] = prices.index.month

# --- Monthly summary ---
total_per_month = prices.groupby('month').size()
diverged_per_month = prices[prices['diverged']].groupby('month').size()

summary = pd.DataFrame({
    'total_periods': total_per_month,
    'diverged_periods': diverged_per_month,
}).fillna(0).astype(int)
summary['converged_periods'] = summary['total_periods'] - summary['diverged_periods']
summary['divergence_pct'] = (summary['diverged_periods'] / summary['total_periods'] * 100).round(1)

summary.index.name = 'month'
print("\n=== SUBSYSTEM PRICE DIVERGENCE (2025) ===")
print("A divergent period = at least 2 subsystems had different CMO prices")
print("(indicating transmission congestion between regions)\n")
print(summary.to_string())
print(f"\n--- ANNUAL TOTALS ---")
print(f"Total half-hour periods: {summary['total_periods'].sum():,}")
print(f"Diverged periods:        {summary['diverged_periods'].sum():,}")
print(f"Converged periods:       {summary['converged_periods'].sum():,}")
print(f"Annual divergence rate:  {summary['diverged_periods'].sum() / summary['total_periods'].sum() * 100:.1f}%")

# --- Pairwise divergence: which subsystem pairs diverge most? ---
subsystems = ['N', 'NE', 'S', 'SE']
print("\n\n=== PAIRWISE DIVERGENCE (annual) ===")
print("How often each pair of subsystems had different prices\n")

pairs = []
for i, a in enumerate(subsystems):
    for b in subsystems[i+1:]:
        pair_diff = (prices[a] != prices[b]).sum()
        pair_pct = pair_diff / len(prices) * 100
        pairs.append({'pair': f'{a} vs {b}', 'diverged_periods': int(pair_diff), 'pct': round(pair_pct, 1)})

pair_df = pd.DataFrame(pairs).sort_values('diverged_periods', ascending=False).reset_index(drop=True)
print(pair_df.to_string(index=False))

# --- Pairwise by month ---
print("\n\n=== PAIRWISE DIVERGENCE BY MONTH ===")
print("Number of half-hour periods where each pair had different prices\n")

monthly_pairs = []
for i, a in enumerate(subsystems):
    for b in subsystems[i+1:]:
        diff_mask = prices[a] != prices[b]
        monthly = diff_mask.groupby(prices.index.month).sum().astype(int)
        for month, count in monthly.items():
            monthly_pairs.append({'pair': f'{a} vs {b}', 'month': month, 'diverged': count})

mp_df = pd.DataFrame(monthly_pairs)
mp_pivot = mp_df.pivot_table(index='pair', columns='month', values='diverged', aggfunc='first').fillna(0).astype(int)
mp_pivot['total'] = mp_pivot.sum(axis=1)
mp_pivot = mp_pivot.sort_values('total', ascending=False)
print(mp_pivot.to_string())
