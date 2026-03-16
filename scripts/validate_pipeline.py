"""
End-to-end Phase 1 pipeline validation script.

Confirms that:
1. Generation data loads correctly with timezone awareness
2. Parquet cache is created at processed/generation_2025.parquet
3. Aggregation by subsystem works
4. Chart output pipeline works (outputs/charts/)
5. All loaders and helpers are importable

Usage:
    python scripts/validate_pipeline.py
"""

import sys
from pathlib import Path

# Allow running from project root or scripts/ directory
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analysis.loaders.ons_loaders import load_generation
from analysis.helpers.chart_helpers import save_chart

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def main():
    print("=" * 60)
    print("Phase 1 Pipeline Validation")
    print("=" * 60)

    # ------------------------------------------------------------------
    # Step 1: Load generation data (pruned columns, cache enabled)
    # ------------------------------------------------------------------
    print("\n[1] Loading generation data...")
    df = load_generation(
        usecols=['din_instante', 'id_subsistema', 'val_geracao'],
        use_cache=True,
    )
    print(f"    Rows loaded: {len(df):,}")
    print(f"    Columns:     {list(df.columns)}")

    # ------------------------------------------------------------------
    # Step 2: Assert timezone is applied
    # ------------------------------------------------------------------
    print("\n[2] Checking timezone on din_instante...")
    dtype_str = str(df['din_instante'].dtype)
    print(f"    dtype: {dtype_str}")
    assert 'America/Sao_Paulo' in dtype_str, (
        f"Expected America/Sao_Paulo timezone, got: {dtype_str}"
    )
    print("    PASSED: Timezone is America/Sao_Paulo")

    # ------------------------------------------------------------------
    # Step 3: Aggregate total generation by subsystem
    # ------------------------------------------------------------------
    print("\n[3] Aggregating total generation by subsystem...")
    gen_by_sub = df.groupby('id_subsistema')['val_geracao'].sum()
    print("    Generation totals (MWmed):")
    for sub, total in gen_by_sub.sort_values(ascending=False).items():
        print(f"      {sub}: {total:,.0f}")

    # ------------------------------------------------------------------
    # Step 4: Create and save bar chart
    # ------------------------------------------------------------------
    print("\n[4] Creating bar chart: Total Generation by Subsystem (2025)...")
    from analysis.helpers.chart_helpers import NAVY, apply_sypa_style
    fig, ax = plt.subplots()
    gen_by_sub.sort_values(ascending=False).plot(kind='bar', color=NAVY, ax=ax)
    ax.set_title("Total Generation by Subsystem (2025)")
    ax.set_xlabel("Subsystem")
    ax.set_ylabel("Total Generation (MWmed)")
    ax.tick_params(axis='x', rotation=0)
    apply_sypa_style(ax)

    out_path = save_chart(fig, 'validation_generation_by_subsystem.png')
    print(f"    Chart saved to: {out_path}")

    # ------------------------------------------------------------------
    # Step 5: Verify Parquet cache exists
    # ------------------------------------------------------------------
    print("\n[5] Verifying Parquet cache...")
    cache_path = Path('processed/generation_2025.parquet')
    assert cache_path.exists(), (
        f"Expected Parquet cache at {cache_path} — not found. "
        f"Run load_generation(use_cache=True) first."
    )
    cache_size_mb = cache_path.stat().st_size / (1024 * 1024)
    print(f"    Cache found: {cache_path} ({cache_size_mb:.1f} MB)")
    print("    PASSED: Parquet cache exists")

    # ------------------------------------------------------------------
    # Final summary
    # ------------------------------------------------------------------
    print("\n" + "=" * 60)
    print("VALIDATION PASSED")
    print("=" * 60)
    print(f"  Rows:        {len(df):,}")
    print(f"  Subsystems:  {list(gen_by_sub.index)}")
    print(f"  Chart:       {out_path}")
    print(f"  Cache:       {cache_path}")


if __name__ == '__main__':
    main()
