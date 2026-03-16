"""
Must-run thermal analysis (2025).

Identifies periods when ALL dispatched thermals are out-of-merit (CVU > CMO),
meaning hydro (or renewables) is setting the marginal price, not thermal.
"""
import sys
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
from analysis.loaders.ons_loaders import load_cmo, load_cvu, load_generation, ons_read_csv

# ── 1. Load data ─────────────────────────────────────────────────────────────
print("Loading data...")
gen = load_generation(2025, usecols=[
    'din_instante', 'id_subsistema', 'nom_tipousina',
    'nom_tipocombustivel', 'id_ons', 'val_geracao',
])
cvu = load_cvu(2025)
cmo = load_cmo(2025, usecols=['din_instante', 'id_subsistema', 'val_cmo'])
registry = ons_read_csv('data/plant_registry.csv')

# ── 2. Filter to non-biomass thermals ────────────────────────────────────────
thermal = gen[
    (gen['nom_tipousina'] == 'TÉRMICA') &
    (gen['nom_tipocombustivel'] != 'Biomassa') &
    (gen['val_geracao'] > 0.1)  # actually generating
].copy()

print(f"Thermal generation records (non-biomass, >0.1 MW): {len(thermal):,}")
print(f"Unique thermal plants: {thermal['id_ons'].nunique()}")

# ── 3. Build CVU lookup: id_ons → weekly CVU ─────────────────────────────────
# Use plant registry to map cod_usinaplanejamento → id_ons
# Keep best match per id_ons (prefer exact/high confidence)
confidence_rank = {'exact': 0, 'high': 1, 'medium': 2, 'manual': 3, 'unmatched': 4}
registry['rank'] = registry['match_confidence'].map(confidence_rank)
# Drop unmatched entries (no id_ons)
registry = registry[registry['match_confidence'] != 'unmatched']

# For CVU: take latest revision per (plant, week)
cvu_latest = (
    cvu.sort_values('num_revisao')
    .drop_duplicates(['cod_usinaplanejamento', 'dat_iniciosemana'], keep='last')
)

# Join CVU with registry to get id_ons
cvu_mapped = cvu_latest.merge(
    registry[['cod_usinaplanejamento', 'id_ons', 'rank']],
    on='cod_usinaplanejamento',
    how='inner',
)

# If multiple CVU codes map to same id_ons for same week, keep best confidence
# then highest CVU (conservative for must-run classification)
cvu_mapped = (
    cvu_mapped.sort_values(['rank', 'val_cvu'], ascending=[True, False])
    .drop_duplicates(['id_ons', 'dat_iniciosemana'], keep='first')
)

print(f"CVU records mapped to generation plants: {len(cvu_mapped):,}")
print(f"Unique plants with CVU: {cvu_mapped['id_ons'].nunique()}")

# ── 4. Assign CVU to each thermal generation record ──────────────────────────
# CVU weeks start on Saturday. Map each generation timestamp to its Saturday.
# Saturday = weekday 5. For a given date, the most recent Saturday is:
#   date - (date.weekday() - 5) % 7 days  (but Saturday=5 in Python)
thermal['ts_naive'] = thermal['din_instante'].dt.tz_localize(None)
thermal['week_start'] = thermal['ts_naive'] - pd.to_timedelta(
    (thermal['ts_naive'].dt.weekday + 2) % 7, unit='D'
)
thermal['week_start'] = thermal['week_start'].dt.normalize()

cvu_for_merge = cvu_mapped[['id_ons', 'dat_iniciosemana', 'val_cvu']].copy()
cvu_for_merge = cvu_for_merge.rename(columns={'dat_iniciosemana': 'week_start'})

thermal = thermal.merge(cvu_for_merge, on=['id_ons', 'week_start'], how='left')

matched = thermal['val_cvu'].notna().sum()
total = len(thermal)
print(f"\nThermal records with CVU match: {matched:,} / {total:,} ({matched/total*100:.1f}%)")

# Show unmatched plants and their generation
unmatched_records = thermal[thermal['val_cvu'].isna()]
if len(unmatched_records) > 0:
    unmatched_gen = unmatched_records.groupby('id_ons')['val_geracao'].agg(['sum', 'count'])
    unmatched_gen = unmatched_gen.sort_values('sum', ascending=False)
    print(f"\nPlants without CVU ({unmatched_gen.shape[0]}):")
    print(f"  {'id_ons':12s} {'Total MWh':>12s} {'Records':>8s}")
    for ons_id, row in unmatched_gen.head(15).iterrows():
        print(f"  {ons_id:12s} {row['sum']:12,.0f} {int(row['count']):8,}")

# ── 5. Resample CMO to hourly (mean of two half-hours) ──────────────────────
cmo_hourly = (
    cmo.set_index('din_instante')
    .groupby('id_subsistema')
    .resample('h')['val_cmo']
    .mean()
    .reset_index()
)

# ── 6. Merge CMO with thermal generation ─────────────────────────────────────
thermal = thermal.merge(
    cmo_hourly,
    on=['din_instante', 'id_subsistema'],
    how='left',
)

# ── 7. Classify each thermal record ─────────────────────────────────────────
thermal['status'] = np.where(
    thermal['val_cvu'].isna(), 'unknown',
    np.where(thermal['val_cvu'] <= thermal['val_cmo'], 'in_merit', 'must_run')
)

print(f"\n── Plant-hour classification ──")
status_counts = thermal['status'].value_counts()
for s, c in status_counts.items():
    print(f"  {s:12s}: {c:>9,} records ({c/len(thermal)*100:.1f}%)")

# ── 8. Classify each HOUR per subsystem ──────────────────────────────────────
# Build a clean MW sum per status using explicit filtering
hour_groups = thermal.groupby(['din_instante', 'id_subsistema'])

hourly_stats = []
for (ts, sub), group in hour_groups:
    in_merit = group[group['status'] == 'in_merit']
    must_run = group[group['status'] == 'must_run']
    unknown = group[group['status'] == 'unknown']
    hourly_stats.append({
        'din_instante': ts,
        'id_subsistema': sub,
        'n_thermals': group['id_ons'].nunique(),
        'total_thermal_mw': group['val_geracao'].sum(),
        'n_in_merit': len(in_merit),
        'n_must_run': len(must_run),
        'n_unknown': len(unknown),
        'in_merit_mw': in_merit['val_geracao'].sum(),
        'must_run_mw': must_run['val_geracao'].sum(),
        'unknown_mw': unknown['val_geracao'].sum(),
        'avg_cmo': group['val_cmo'].iloc[0] if not group['val_cmo'].isna().all() else np.nan,
    })

hourly = pd.DataFrame(hourly_stats)

# Hour is "hydro-marginal" if zero in-merit thermals
hourly['hydro_marginal'] = hourly['n_in_merit'] == 0
# Stricter: also require no unknowns
hourly['hydro_marginal_strict'] = (hourly['n_in_merit'] == 0) & (hourly['n_unknown'] == 0)

hourly['month'] = hourly['din_instante'].dt.month
hourly['hour'] = hourly['din_instante'].dt.hour

# ── 9. RESULTS ───────────────────────────────────────────────────────────────
print("\n" + "="*70)
print("PART 1: HYDRO-MARGINAL HOURS BY SUBSYSTEM")
print("="*70)
print("Hours when NO thermal plant is dispatched in-merit (CVU <= CMO)")
print("→ hydro/renewable opportunity cost is setting the price\n")

for sub in ['SE', 'S', 'NE', 'N']:
    sub_data = hourly[hourly['id_subsistema'] == sub]
    total = len(sub_data)
    hm = sub_data['hydro_marginal'].sum()
    hm_strict = sub_data['hydro_marginal_strict'].sum()
    if total > 0:
        print(f"  {sub:4s}: {hm:5,} / {total:,} hours hydro-marginal ({hm/total*100:.1f}%)"
              f"  [strict, no unknowns: {hm_strict:,} ({hm_strict/total*100:.1f}%)]")

# ── 10. Monthly breakdown ───────────────────────────────────────────────────
print("\n\n" + "="*70)
print("PART 2: MONTHLY BREAKDOWN — HYDRO-MARGINAL HOURS (%)")
print("="*70)

monthly = hourly.groupby(['month', 'id_subsistema']).agg(
    total_hours=('hydro_marginal', 'size'),
    hydro_marginal_hours=('hydro_marginal', 'sum'),
).reset_index()
monthly['pct'] = (monthly['hydro_marginal_hours'] / monthly['total_hours'] * 100).round(1)

pivot = monthly.pivot_table(
    index='month', columns='id_subsistema', values='pct', aggfunc='first'
)
for col in ['SE', 'S', 'NE', 'N']:
    if col not in pivot.columns:
        pivot[col] = 0
pivot = pivot[['SE', 'S', 'NE', 'N']]
print(f"\n{'':5s} {'SE':>8s} {'S':>8s} {'NE':>8s} {'N':>8s}")
for month in range(1, 13):
    if month in pivot.index:
        row = pivot.loc[month]
        print(f"  {month:2d}   {row['SE']:7.1f}% {row['S']:7.1f}% {row['NE']:7.1f}% {row['N']:7.1f}%")

# ── 11. System-wide hydro-marginal hours ─────────────────────────────────────
print("\n\n" + "="*70)
print("PART 3: SYSTEM-WIDE — HOURS WHEN ALL SUBSYSTEMS HYDRO-MARGINAL")
print("="*70)

sys_wide = hourly.pivot_table(
    index='din_instante', columns='id_subsistema', values='hydro_marginal', aggfunc='first'
)
for col in ['N', 'NE', 'S', 'SE']:
    if col not in sys_wide.columns:
        sys_wide[col] = True  # if no thermal ran, it's trivially hydro-marginal
sys_wide['all_hydro'] = sys_wide[['N', 'NE', 'S', 'SE']].all(axis=1)
sys_wide['month'] = sys_wide.index.month

total_hours = sys_wide.groupby('month').size()
all_hydro_hours = sys_wide[sys_wide['all_hydro']].groupby('month').size()
sys_summary = pd.DataFrame({
    'total_hours': total_hours,
    'all_hydro_marginal': all_hydro_hours,
}).fillna(0).astype(int)
sys_summary['pct'] = (sys_summary['all_hydro_marginal'] / sys_summary['total_hours'] * 100).round(1)
print(f"\n{sys_summary.to_string()}")
print(f"\nAnnual: {sys_summary['all_hydro_marginal'].sum():,} / {sys_summary['total_hours'].sum():,} hours"
      f" ({sys_summary['all_hydro_marginal'].sum()/sys_summary['total_hours'].sum()*100:.1f}%)")

# ── 12. Time-of-day pattern ─────────────────────────────────────────────────
print("\n\n" + "="*70)
print("PART 4: TIME-OF-DAY PATTERN")
print("="*70)
print("\n% of hours at each time-of-day when all subsystems are hydro-marginal\n")

sys_wide['hour'] = sys_wide.index.hour
hourly_pct = sys_wide.groupby('hour')['all_hydro'].mean() * 100
for h, pct in hourly_pct.items():
    bar = '█' * int(pct / 2)
    print(f"  {h:02d}:00  {pct:5.1f}%  {bar}")

# ── 13. CMO levels during hydro-marginal vs thermal-marginal hours ───────────
print("\n\n" + "="*70)
print("PART 5: CMO LEVELS — HYDRO-MARGINAL vs THERMAL-MARGINAL HOURS")
print("="*70)

for sub in ['SE', 'S', 'NE', 'N']:
    sub_data = hourly[hourly['id_subsistema'] == sub]
    hm = sub_data[sub_data['hydro_marginal']]
    tm = sub_data[~sub_data['hydro_marginal']]
    hm_cmo = f"R${hm['avg_cmo'].mean():7.1f}" if len(hm) > 0 else "    N/A"
    tm_cmo = f"R${tm['avg_cmo'].mean():7.1f}" if len(tm) > 0 else "    N/A"
    print(f"  {sub:4s}  Hydro-marginal: {hm_cmo}/MWh (n={len(hm):,})"
          f"    Thermal-marginal: {tm_cmo}/MWh (n={len(tm):,})")

# ── 14. Must-run MW during hydro-marginal hours ─────────────────────────────
print("\n\n" + "="*70)
print("PART 6: THERMAL VOLUME DURING HYDRO-MARGINAL HOURS")
print("="*70)
print("\nAvg thermal dispatch (MW) when hydro is setting the price\n")

for sub in ['SE', 'S', 'NE', 'N']:
    sub_data = hourly[(hourly['id_subsistema'] == sub) & hourly['hydro_marginal']]
    if len(sub_data) > 0:
        print(f"  {sub:4s}  Must-run: {sub_data['must_run_mw'].mean():6.0f} MW"
              f"  Unknown: {sub_data['unknown_mw'].mean():6.0f} MW"
              f"  Total thermal: {sub_data['total_thermal_mw'].mean():6.0f} MW"
              f"  ({sub_data['n_thermals'].mean():.1f} plants)")

# ── 15. Top must-run plants ──────────────────────────────────────────────────
print("\n\n" + "="*70)
print("PART 7: TOP MUST-RUN PLANTS (most hours out-of-merit while generating)")
print("="*70)

must_run_records = thermal[thermal['status'] == 'must_run']
if len(must_run_records) > 0:
    must_run_plants = must_run_records.groupby('id_ons').agg(
        hours=('din_instante', 'nunique'),
        avg_gen_mw=('val_geracao', 'mean'),
        avg_cvu=('val_cvu', 'mean'),
        avg_cmo=('val_cmo', 'mean'),
        subsystem=('id_subsistema', 'first'),
        fuel=('nom_tipocombustivel', 'first'),
    ).sort_values('hours', ascending=False)

    print(f"\n  {'id_ons':10s} {'Sub':4s} {'Fuel':20s} {'Hours':>6s} {'Avg MW':>7s} {'Avg CVU':>8s} {'Avg CMO':>8s} {'CVU-CMO':>8s}")
    print(f"  {'-'*10} {'-'*4} {'-'*20} {'-'*6} {'-'*7} {'-'*8} {'-'*8} {'-'*8}")
    for ons_id, row in must_run_plants.head(20).iterrows():
        spread = row['avg_cvu'] - row['avg_cmo']
        print(f"  {ons_id:10s} {row['subsystem']:4s} {row['fuel']:20s} {row['hours']:6,} {row['avg_gen_mw']:7.0f} "
              f"{row['avg_cvu']:8.1f} {row['avg_cmo']:8.1f} {spread:+8.1f}")
else:
    print("\n  No must-run records found (all thermals classified as unknown due to missing CVU)")

# ── 16. Top in-merit plants ─────────────────────────────────────────────────
print("\n\n" + "="*70)
print("PART 8: TOP IN-MERIT PLANTS (economic dispatch)")
print("="*70)

in_merit_records = thermal[thermal['status'] == 'in_merit']
if len(in_merit_records) > 0:
    in_merit_plants = in_merit_records.groupby('id_ons').agg(
        hours=('din_instante', 'nunique'),
        avg_gen_mw=('val_geracao', 'mean'),
        avg_cvu=('val_cvu', 'mean'),
        avg_cmo=('val_cmo', 'mean'),
        subsystem=('id_subsistema', 'first'),
        fuel=('nom_tipocombustivel', 'first'),
    ).sort_values('hours', ascending=False)

    print(f"\n  {'id_ons':10s} {'Sub':4s} {'Fuel':20s} {'Hours':>6s} {'Avg MW':>7s} {'Avg CVU':>8s} {'Avg CMO':>8s}")
    print(f"  {'-'*10} {'-'*4} {'-'*20} {'-'*6} {'-'*7} {'-'*8} {'-'*8}")
    for ons_id, row in in_merit_plants.head(20).iterrows():
        print(f"  {ons_id:10s} {row['subsystem']:4s} {row['fuel']:20s} {row['hours']:6,} {row['avg_gen_mw']:7.0f} "
              f"{row['avg_cvu']:8.1f} {row['avg_cmo']:8.1f}")
else:
    print("\n  No in-merit records found")
