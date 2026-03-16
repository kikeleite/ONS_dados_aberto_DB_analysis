# ONS Dataset Relationship Map

**Purpose:** Documents join keys, temporal granularity, and alignment requirements for all cross-dataset operations.

**Last verified:** 2026-02-18

> **WARNING — Phase 2 responsibility:** Phase 1 loaders do NOT resample. All temporal alignment and cross-dataset joins requiring resampling are Phase 2 responsibilities. Joining raw loader outputs across datasets with mismatched granularity will produce incorrect results (duplicate or missing rows depending on join type).

---

## 1. Overview

Datasets connect via three key dimensions:

- **Temporal keys (`din_instante`):** Primary time-series join column. Present in 5 of 7 datasets. Granularity differs — see Section 4.
- **Geographic keys (`id_subsistema`):** Subsystem identifier shared by 6 of 7 datasets (all except Transmission Lines as primary key). Values: N, NE, SE, S.
- **Plant keys (`id_ons`, `cod_usinaplanejamento`):** Plant-level joins. Generation, Solar Curtailment, and Wind Curtailment use `id_ons` (string). CVU uses `cod_usinaplanejamento` (integer). These are different identifier systems — a crosswalk is required.

---

## 2. Relationship Diagram

```
Generation (hourly) ──┬── din_instante ──────── CMO (half-hourly)
                      ├── id_subsistema ──────── Load Curve (hourly)
                      ├── id_subsistema ──────── Solar Curtailment (half-hourly)
                      ├── id_ons ─────────────── Solar Curtailment (half-hourly)
                      ├── id_subsistema ──────── Wind Curtailment (half-hourly)
                      └── id_ons ─────────────── Wind Curtailment (half-hourly)

CVU (weekly) ─── cod_usinaplanejamento ─→ [data/plant_registry.csv] ─→ id_ons ─── Generation
CVU (weekly) ─── id_subsistema ─────────────────────────────────────────────────── Generation

Transmission Lines (static) ─── id_subsistema_terminalde/para ─── (geographic filter only)
```

**Key:** Solid lines = direct join possible (with granularity alignment). Arrow = requires crosswalk lookup.

---

## 3. Join Key Reference Table

| Dataset A | Dataset B | Join Key(s) | Alignment Needed | Recommended Join |
|-----------|-----------|-------------|-----------------|-----------------|
| Generation | Load Curve | `din_instante`, `id_subsistema` | None — both hourly | `inner` on `(din_instante, id_subsistema)` |
| Generation | CMO | `din_instante`, `id_subsistema` | Yes — resample CMO from 30-min to hourly (mean) before joining | `left` join generation; `inner` if CMO coverage confirmed |
| Generation | Solar Curtailment | `din_instante`, `id_ons`, `id_subsistema` | Yes — resample curtailment from 30-min to hourly (sum for energy, mean for capacity) before joining | `left` on generation |
| Generation | Wind Curtailment | `din_instante`, `id_ons`, `id_subsistema` | Yes — resample curtailment from 30-min to hourly before joining | `left` on generation |
| Generation | CVU | `id_ons` (via crosswalk) + `id_subsistema` | Yes — forward-fill weekly CVU to match hourly timestamps; requires plant_registry.csv | `left` on generation; many thermal plants will lack CVU entries |
| Solar Curtailment | Wind Curtailment | `din_instante`, `id_ons`, `id_subsistema` | None — both half-hourly | `outer` for combined curtailment view |
| Solar Curtailment | CMO | `din_instante`, `id_subsistema` | None — both half-hourly | `left` join curtailment |
| Wind Curtailment | CMO | `din_instante`, `id_subsistema` | None — both half-hourly | `left` join curtailment |
| Load Curve | CMO | `din_instante`, `id_subsistema` | Yes — resample CMO from 30-min to hourly (mean) | `inner` |
| Any | Transmission Lines | `id_subsistema` (terminal de/para) | N/A — static reference, use as lookup | Filter only |

---

## 4. Temporal Granularity Table

| Dataset | Granularity | Timestamp Column | Notes |
|---------|-------------|-----------------|-------|
| Generation | Hourly (1-hour) | `din_instante` | 744 unique timestamps per 31-day month |
| Solar Curtailment | Half-hourly (30-min) | `din_instante` | Must resample to hourly before joining to generation |
| Wind Curtailment | Half-hourly (30-min) | `din_instante` | Must resample to hourly before joining to generation |
| CMO | Half-hourly (30-min) | `din_instante` | Must resample to hourly for generation/load joins |
| Load Curve | Hourly (1-hour) | `din_instante` | Aligns directly with generation — no resampling |
| CVU | Weekly (7-day) | `dat_iniciosemana`, `dat_fimsemana` | No single timestamp; forward-fill to align with sub-daily data |
| Transmission Lines | Static (no time) | None | Reference data — no temporal join |

**Mismatch summary:**
- Generation ↔ CMO: 2× row count difference (CMO has 2 rows per generation hour)
- Generation ↔ Curtailment: 2× row count difference (curtailment has 2 rows per generation hour)
- Any ↔ CVU: ~168× difference (weekly vs. hourly; ~672× vs. 30-min)

---

## 5. Subsystem Join Notes

All datasets except CVU (partially) and Transmission Lines share `id_subsistema` as the primary geographic join key.

**Valid values:** `N` (Norte), `NE` (Nordeste), `SE` (Sudeste/Centro-Oeste), `S` (Sul)

**Full name mapping:**

| `id_subsistema` | `nom_subsistema` | Region |
|----------------|-----------------|--------|
| N | NORTE | North region (AM, PA, AC, RO, RR, TO, AP) |
| NE | NORDESTE | Northeast region (BA, SE, AL, PE, PB, RN, CE, PI, MA) |
| SE | SUDESTE | Southeast + Midwest (SP, RJ, ES, MG, GO, DF, MS, MT) |
| S | SUL | South region (PR, SC, RS) |

**Subsystem presence by dataset:**

| Dataset | Has `id_subsistema` | Notes |
|---------|--------------------|----|
| Generation | Yes | All 4 subsystems |
| Solar Curtailment | Yes | All 4 subsystems |
| Wind Curtailment | Yes | All 4 subsystems |
| CMO | Yes | All 4 subsystems — one price per subsystem per interval |
| CVU | Yes | Only subsystems where thermal plants bid into the market |
| Load Curve | Yes | All 4 subsystems — system-level load totals |
| Transmission Lines | Yes (as terminal de/para) | Use `id_subsistema_terminalde` / `id_subsistema_terminalpara` for filtering |

---

## 6. Plant Identity Problem (CVU ↔ Generation)

**Problem:** CVU uses `cod_usinaplanejamento` (integer, planning system) while generation uses `id_ons` (string, operational system). These are entirely different identifier systems. A direct join is impossible.

**Evidence of mismatch:**

| CVU `cod_usinaplanejamento` | CVU `nom_usina` | Generation `id_ons` | Generation `nom_usina` |
|----------------------------|----------------|--------------------|-----------------------|
| 203 | C. ROCHA | AMCR | Cristiano Rocha |
| 209 | TAMBAQUI | AMTA | Tambaqui |
| 207 | PONTA NEGR | AMUTPN | Ponta Negra |
| 205 | MANAUARA | AMMA | Manauara |
| 204 | JARAQUI | AMJA | Jaraqui |

Name correspondence exists but is imperfect — CVU uses abbreviated names (8–12 chars) while generation uses full plant names.

**Scale of the problem:**
- CVU: 128 thermal plants with `cod_usinaplanejamento`
- Generation: 205+ thermal plants with `id_ons`
- Not a 1:1 mapping — CVU only covers plants that actively bid into the spot market

**Solution:** `data/plant_registry.csv` crosswalk built in Plan 04 (DOCS-03).

**Crosswalk schema:** `cod_usinaplanejamento` (int), `id_ons` (str), `nom_usina_cvu` (str), `nom_usina_gen` (str), `id_subsistema` (str)

**Join pattern (after crosswalk is available):**
```python
# Load CVU and crosswalk
cvu = load_cvu(2025)
registry = pd.read_csv('data/plant_registry.csv')

# Map CVU plant codes to id_ons
cvu_mapped = cvu.merge(registry[['cod_usinaplanejamento', 'id_ons']], on='cod_usinaplanejamento', how='left')

# Now join to generation (requires temporal alignment — see Section 7)
```

**Warning:** Thermal plants in generation that have no CVU entry are plants that do not bid into the spot market (e.g., self-dispatch plants, MMGD). Left-joining CVU to generation is the safe approach — expect ~37% of thermal generation rows to lack CVU cost data.

---

## 7. Phase 2 Warning: Resampling Responsibilities

> **Phase 1 loaders are pure and simple.** They return data at its native granularity. No resampling, no interpolation, no temporal alignment is done in `ons_loaders.py`.

**Before joining datasets in Phase 2, check granularities:**

```python
# WRONG — will produce 2x rows if joining generation (hourly) to CMO (30-min) directly:
bad = generation.merge(cmo, on=['din_instante', 'id_subsistema'])

# CORRECT — resample CMO to hourly first:
cmo_hourly = (
    cmo.set_index('din_instante')
       .groupby('id_subsistema')['val_cmo']
       .resample('1h')
       .mean()
       .reset_index()
)
good = generation.merge(cmo_hourly, on=['din_instante', 'id_subsistema'])
```

**Resampling recommendations by join pair:**

| Join Pair | Resample Operation | Target Granularity |
|-----------|-------------------|-------------------|
| Generation ↔ CMO | CMO: `resample('1h').mean()` on `val_cmo` | Hourly |
| Generation ↔ Curtailment | Curtailment: `resample('1h').sum()` on `val_geracao` (energy), `.mean()` on capacity cols | Hourly |
| CMO ↔ Load Curve | CMO: `resample('1h').mean()` on `val_cmo` | Hourly |
| Any ↔ CVU | CVU: `merge_asof()` with direction='backward' or manual period match | Match source |

**Cross-granularity joins without resampling produce silent data quality issues** (inflated aggregations, duplicate timestamps, or missing intervals). Always verify row counts after joins.
