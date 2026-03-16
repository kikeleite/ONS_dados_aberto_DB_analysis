"""
Diagnose WHY subsystem prices diverge.

Approach:
- Classify each divergent half-hour by the price pattern (who's cheap, who's expensive)
- Categorize by price level regime (floor/low/mid/high/cap)
- Correlate with generation mix and load to identify root causes
"""
import sys
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
from analysis.loaders.ons_loaders import load_cmo, load_generation, load_load_curve

# ── 1. Load data ─────────────────────────────────────────────────────────────
print("Loading CMO prices...")
cmo = load_cmo(2025, usecols=['din_instante', 'id_subsistema', 'val_cmo'])

print("Loading generation...")
gen = load_generation(2025, usecols=[
    'din_instante', 'id_subsistema', 'nom_tipousina', 'nom_tipocombustivel', 'val_geracao'
])

print("Loading load curve...")
load = load_load_curve(2025, usecols=['din_instante', 'id_subsistema', 'val_cargaenergiahomwmed'])

# ── 2. Pivot CMO to wide format ──────────────────────────────────────────────
prices = cmo.pivot_table(
    index='din_instante', columns='id_subsistema', values='val_cmo', aggfunc='first'
)
subsystems = ['N', 'NE', 'S', 'SE']
prices['min_price'] = prices[subsystems].min(axis=1)
prices['max_price'] = prices[subsystems].max(axis=1)
prices['spread'] = prices['max_price'] - prices['min_price']
prices['diverged'] = prices[subsystems].nunique(axis=1) > 1
prices['month'] = prices.index.month

# ── 3. PRICE REGIME ANALYSIS ─────────────────────────────────────────────────
# Classify the overall market state by the min and max prices in each period
print("\n" + "="*70)
print("PART 1: PRICE REGIME DURING DIVERGENT PERIODS")
print("="*70)
print("\nWhat price levels characterize divergent vs converged periods?\n")

div = prices[prices['diverged']].copy()

# For each divergent period, classify by the cheapest subsystem's price
# Low min_price = someone has excess cheap energy they can't export
bins = [float('-inf'), 0.01, 50, 150, 400, 700, float('inf')]
labels = ['~Zero (<=0)', 'Low (0-50)', 'Mid (50-150)', 'High (150-400)', 'Very High (400-700)', 'Cap (700+)']
div['min_regime'] = pd.cut(div['min_price'], bins=bins, labels=labels)
div['max_regime'] = pd.cut(div['max_price'], bins=bins, labels=labels)

print("── Cheapest subsystem price regime (divergent periods) ──")
min_counts = div['min_regime'].value_counts().sort_index()
min_pct = (min_counts / len(div) * 100).round(1)
for regime, count in min_counts.items():
    print(f"  {regime:25s}  {count:6,} periods  ({min_pct[regime]:5.1f}%)")

print("\n── Most expensive subsystem price regime (divergent periods) ──")
max_counts = div['max_regime'].value_counts().sort_index()
max_pct = (max_counts / len(div) * 100).round(1)
for regime, count in max_counts.items():
    print(f"  {regime:25s}  {count:6,} periods  ({max_pct[regime]:5.1f}%)")

# ── 4. SPREAD MAGNITUDE ──────────────────────────────────────────────────────
print("\n\n── Price spread distribution (R$/MWh) ──")
for pct in [25, 50, 75, 90, 95]:
    print(f"  {pct}th percentile: R${div['spread'].quantile(pct/100):8.1f}/MWh")
print(f"  Mean:            R${div['spread'].mean():8.1f}/MWh")
print(f"  Max:             R${div['spread'].max():8.1f}/MWh")

# ── 5. WHO IS CHEAP / EXPENSIVE ──────────────────────────────────────────────
print("\n\n" + "="*70)
print("PART 2: WHICH SUBSYSTEMS ARE CHEAP vs EXPENSIVE")
print("="*70)

# For each divergent period, identify cheapest and most expensive subsystem
div['cheapest'] = div[subsystems].idxmin(axis=1)
div['most_expensive'] = div[subsystems].idxmax(axis=1)

print("\n── Subsystem most often at LOWEST price (excess energy side) ──")
cheap_counts = div['cheapest'].value_counts()
for sub, count in cheap_counts.items():
    print(f"  {sub:4s}  {count:6,} periods  ({count/len(div)*100:.1f}%)")

print("\n── Subsystem most often at HIGHEST price (deficit/scarcity side) ──")
exp_counts = div['most_expensive'].value_counts()
for sub, count in exp_counts.items():
    print(f"  {sub:4s}  {count:6,} periods  ({count/len(div)*100:.1f}%)")

# Monthly breakdown
print("\n── Monthly: which subsystem had the lowest price most often ──")
cheap_monthly = pd.crosstab(div['month'], div['cheapest'])
cheap_monthly_pct = cheap_monthly.div(cheap_monthly.sum(axis=1), axis=0) * 100
print(cheap_monthly.to_string())

print("\n── Monthly: which subsystem had the highest price most often ──")
exp_monthly = pd.crosstab(div['month'], div['most_expensive'])
print(exp_monthly.to_string())

# ── 6. FLOW DIRECTION PATTERNS ───────────────────────────────────────────────
print("\n\n" + "="*70)
print("PART 3: DOMINANT CONGESTION PATTERNS")
print("="*70)
print("\nMost common cheap→expensive flow directions (top 10):\n")

div['pattern'] = div['cheapest'] + ' → ' + div['most_expensive']
pattern_counts = div['pattern'].value_counts().head(10)
for pattern, count in pattern_counts.items():
    print(f"  {pattern:12s}  {count:6,} periods  ({count/len(div)*100:.1f}%)")

# Monthly pattern
print("\n── Monthly dominant pattern ──")
for month in range(1, 13):
    m = div[div['month'] == month]
    top = m['pattern'].value_counts().head(1)
    pattern = top.index[0]
    count = top.values[0]
    total = len(m)
    print(f"  Month {month:2d}: {pattern:12s}  ({count:4d}/{total:4d} = {count/total*100:.0f}%)")

# ── 7. TIME-OF-DAY ANALYSIS ──────────────────────────────────────────────────
print("\n\n" + "="*70)
print("PART 4: TIME-OF-DAY PATTERNS")
print("="*70)
print("\nDo divergence patterns change by time of day?\n")

div['hour'] = div.index.hour

# Cheapest subsystem by hour
print("── Which subsystem is cheapest, by hour of day ──")
cheap_hourly = pd.crosstab(div['hour'], div['cheapest'])
cheap_hourly_pct = cheap_hourly.div(cheap_hourly.sum(axis=1), axis=0) * 100
print(cheap_hourly_pct.round(0).astype(int).to_string())

# ── 8. GENERATION MIX CORRELATION ────────────────────────────────────────────
print("\n\n" + "="*70)
print("PART 5: GENERATION MIX WHEN PRICES DIVERGE")
print("="*70)

# Classify generation as renewable vs thermal
def classify_gen(row):
    if row['nom_tipousina'] in ['HIDROELÉTRICA', 'EOLIELÉTRICA', 'FOTOVOLTAICA']:
        return 'renewable'
    elif row['nom_tipousina'] == 'TÉRMICA' and row['nom_tipocombustivel'] == 'Biomassa':
        return 'renewable'
    else:
        return 'thermal'

gen['source'] = gen.apply(classify_gen, axis=1)

# Aggregate generation by subsystem, hour, source
gen_agg = gen.groupby(['din_instante', 'id_subsistema', 'source'])['val_geracao'].sum().reset_index()
gen_wide = gen_agg.pivot_table(
    index=['din_instante', 'id_subsistema'],
    columns='source',
    values='val_geracao',
    aggfunc='sum',
    fill_value=0,
).reset_index()
gen_wide['total'] = gen_wide.get('renewable', 0) + gen_wide.get('thermal', 0)
gen_wide['ren_share'] = gen_wide['renewable'] / gen_wide['total'] * 100

# Load: aggregate by subsystem/hour
load_agg = load.groupby(['din_instante', 'id_subsistema'])['val_cargaenergiahomwmed'].sum().reset_index()
load_agg.rename(columns={'val_cargaenergiahomwmed': 'demand'}, inplace=True)

# Merge gen + load
supply_demand = gen_wide.merge(load_agg, on=['din_instante', 'id_subsistema'], how='inner')
supply_demand['surplus'] = supply_demand['total'] - supply_demand['demand']
supply_demand['surplus_pct'] = supply_demand['surplus'] / supply_demand['demand'] * 100

# Resample prices to hourly (mean of two half-hours) for joining with gen
prices_hourly = prices[subsystems].resample('h').mean()

# For each hourly period, find cheapest and most expensive subsystem
prices_hourly['cheapest'] = prices_hourly[subsystems].idxmin(axis=1)
prices_hourly['most_expensive'] = prices_hourly[subsystems].idxmax(axis=1)
prices_hourly['diverged'] = prices_hourly[subsystems].nunique(axis=1) > 1

div_hourly = prices_hourly[prices_hourly['diverged']].copy()

# Compare generation mix of cheapest vs most expensive subsystem
print("\nFor each divergent hour, comparing the cheapest vs most expensive subsystem:\n")

cheap_stats = []
exp_stats = []

for ts, row in div_hourly.iterrows():
    cheap_sub = row['cheapest']
    exp_sub = row['most_expensive']

    cheap_data = supply_demand[
        (supply_demand['din_instante'] == ts) &
        (supply_demand['id_subsistema'] == cheap_sub)
    ]
    exp_data = supply_demand[
        (supply_demand['din_instante'] == ts) &
        (supply_demand['id_subsistema'] == exp_sub)
    ]

    if not cheap_data.empty:
        cheap_stats.append(cheap_data.iloc[0][['ren_share', 'surplus_pct', 'renewable', 'thermal', 'demand']].to_dict())
    if not exp_data.empty:
        exp_stats.append(exp_data.iloc[0][['ren_share', 'surplus_pct', 'renewable', 'thermal', 'demand']].to_dict())

cheap_df = pd.DataFrame(cheap_stats)
exp_df = pd.DataFrame(exp_stats)

print(f"                           {'Cheapest Sub':>15s}  {'Most Expensive Sub':>18s}")
print(f"  Avg renewable share:     {cheap_df['ren_share'].mean():14.1f}%  {exp_df['ren_share'].mean():17.1f}%")
print(f"  Avg surplus (gen-load):  {cheap_df['surplus_pct'].mean():14.1f}%  {exp_df['surplus_pct'].mean():17.1f}%")
print(f"  Avg renewable gen (MW):  {cheap_df['renewable'].mean():14.0f}   {exp_df['renewable'].mean():17.0f}")
print(f"  Avg thermal gen (MW):    {cheap_df['thermal'].mean():14.0f}   {exp_df['thermal'].mean():17.0f}")
print(f"  Avg demand (MW):         {cheap_df['demand'].mean():14.0f}   {exp_df['demand'].mean():17.0f}")

# ── 9. EXCESS ENERGY vs SCARCITY CLASSIFICATION ──────────────────────────────
print("\n\n" + "="*70)
print("PART 6: ROOT CAUSE CLASSIFICATION")
print("="*70)

# Classify each divergent period by cause:
# - "Excess renewable" if cheapest subsystem has min_price < 50 R$/MWh (floor/near-floor)
# - "Thermal scarcity" if most expensive subsystem has max_price > 400 R$/MWh
# - "Mixed congestion" otherwise (moderate prices on both sides, just different)

def classify_cause(row):
    if row['min_price'] <= 0.01:
        return 'Floor price (excess energy)'
    elif row['min_price'] < 69.0:
        return 'Low price (abundant supply)'
    elif row['max_price'] > 400:
        return 'High price (thermal scarcity)'
    else:
        return 'Moderate spread (congestion)'

div['cause'] = div.apply(classify_cause, axis=1)

print("\nClassification of divergent periods by likely root cause:\n")
cause_counts = div['cause'].value_counts()
for cause, count in cause_counts.items():
    print(f"  {cause:40s}  {count:6,} periods  ({count/len(div)*100:.1f}%)")

print("\n── By month ──\n")
cause_monthly = pd.crosstab(div['month'], div['cause'])
cause_monthly_pct = cause_monthly.div(cause_monthly.sum(axis=1), axis=0) * 100
print(cause_monthly_pct.round(1).to_string())

# ── 10. SUMMARY ──────────────────────────────────────────────────────────────
print("\n\n" + "="*70)
print("SUMMARY")
print("="*70)
print(f"""
Of {len(div):,} divergent half-hour periods in 2025:

Price regime:
  - {min_pct.get('~Zero (<=0)', 0):.1f}% had at least one subsystem at floor price (excess energy)
  - {min_pct.get('Low (0-50)', 0):.1f}% had cheapest subsystem between R$0-50/MWh
  - Median spread between cheapest and most expensive: R${div['spread'].median():.0f}/MWh

Geographic pattern:
  - SE was cheapest {cheap_counts.get('SE', 0)/len(div)*100:.0f}% of the time (large hydro base)
  - N was most expensive {exp_counts.get('N', 0)/len(div)*100:.0f}% of the time (isolated, limited imports)

Root causes:
""")
for cause, count in cause_counts.items():
    print(f"  - {cause}: {count/len(div)*100:.1f}%")
