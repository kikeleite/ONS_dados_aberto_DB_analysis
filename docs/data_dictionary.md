# ONS Data Dictionary

**Purpose:** Complete column reference for all 7 ONS datasets used in this project. Enables schema questions to be answered without inspecting raw CSV files.

**Datasets covered:** 7 (Generation, Solar Curtailment, Wind Curtailment, CMO, CVU, Load Curve, Transmission Lines)

**Last verified:** 2026-02-18 (direct CSV inspection of all files in `raw_data/`)

**Total columns documented:** 98

---

## Quick Reference

| # | Dataset | File Pattern | Granularity | Rows/Period | Loader |
|---|---------|-------------|-------------|-------------|--------|
| 1 | Generation | `GERACAO_USINA-2_{YEAR}_{MM}.csv` | Hourly | ~519,744/month | `load_generation()` |
| 2 | Solar Curtailment | `RESTRICAO_COFF_FOTOVOLTAICA_{YEAR}_{MM}.csv` | Half-hourly (30-min) | ~96,000/month | `load_solar_curtailment()` |
| 3 | Wind Curtailment | `RESTRICAO_COFF_EOLICA_{YEAR}_{MM}.csv` | Half-hourly (30-min) | ~96,000/month | `load_wind_curtailment()` |
| 4 | CMO | `CMO_SEMIHORARIO_{YEAR}.csv` | Half-hourly (30-min) | ~70,000/year | `load_cmo()` |
| 5 | CVU | `CVU_USINA_TERMICA_{YEAR}.csv` | Weekly | ~4,937/year | `load_cvu()` |
| 6 | Load Curve | `CURVA_CARGA_{YEAR}.csv` | Hourly | ~35,000/year | `load_load_curve()` |
| 7 | Transmission Lines | `LINHA_TRANSMISSAO.csv` | Static (no timestamp) | ~2,314 rows | No loader (reference only) |

**All datasets:** Delimiter `;` | Encoding `UTF-8` | Decimal `.`

---

## 1. Generation per Plant (`GERACAO_USINA-2`)

**File pattern:** `GERACAO_USINA-2_{YEAR}_{MM}.csv`
**Location:** `raw_data/{year}_generation/`
**Loader function:** `load_generation(year, usecols, use_cache)`
**File count:** 12 monthly files per year
**Granularity:** Hourly (744 unique timestamps per 31-day month, 24h × 31 days)
**Approximate size:** ~519,744 rows/month, ~6.2M rows/year
**Delimiter:** `;` | **Encoding:** UTF-8 | **Decimal:** `.`

| Column Name | Python Type | Unit | Nullable | Description |
|-------------|-------------|------|----------|-------------|
| `din_instante` | datetime64[ns, America/Sao_Paulo] | — | No | Timestamp of the measurement hour. Parse with `pd.to_datetime()` then `tz_localize('America/Sao_Paulo')`. **Join key — see data_relationships.md** |
| `id_subsistema` | str (object) | — | No | Subsystem code: N, NE, SE, S. **Join key — see data_relationships.md** |
| `nom_subsistema` | str (object) | — | No | Full subsystem name: NORTE, NORDESTE, SUDESTE, SUL |
| `id_estado` | str (object) | — | No | 2-letter state code (AC, AM, BA, GO, MG, PA, PR, RJ, RS, SC, SP, etc.) |
| `nom_estado` | str (object) | — | No | Full state name in Portuguese |
| `cod_modalidadeoperacao` | str (object) | — | Yes | Operation mode code: TIPO I, TIPO II, Pequenas Usinas (MMGD), etc. |
| `nom_tipousina` | str (object) | — | No | Plant type: FOTOVOLTAICA, TÉRMICA, HIDROELÉTRICA, EOLIELÉTRICA, etc. Use for fuel type filtering. |
| `nom_tipocombustivel` | str (object) | — | Yes | Fuel subtype (e.g., GAS NATURAL, OLEO COMBUSTIVEL, CARVAO for thermals) |
| `nom_usina` | str (object) | — | No | Plant name (full name, may contain accented characters) |
| `id_ons` | str (object) | — | No | ONS operational plant code (4–6 uppercase chars, e.g., AMTA, AMCR). Primary plant join key. **Join key — see data_relationships.md** |
| `ceg` | str (object) | — | Yes | ANEEL registration code (format: `UHE.PH.AM.000190-2.01`) or `-` if not registered |
| `val_geracao` | float64 | MWmed | No | Average power generated in the interval (megawatt-hour average). Scientific notation `0E-8` reads as `0.0` automatically. |

**Notes:**
- **Deduplication key:** `(din_instante, id_ons)` — raise error if duplicates found (ONS re-publishes revised months)
- **Memory:** Full year with all 12 columns ~4 GB. Column pruning recommended: `usecols=['din_instante', 'id_ons', 'id_subsistema', 'val_geracao']` reduces to ~1 GB
- **Parquet cache:** `processed/generation_{year}.parquet` — preserves `America/Sao_Paulo` timezone via pyarrow
- **Unit note:** `val_geracao` here is MWmed (average power over the 1-hour interval). This differs from curtailment datasets where `val_geracao` is MW (instantaneous)
- **Type filtering:** Use `nom_tipousina == 'TÉRMICA'` to isolate thermal plants for CVU join

---

## 2. Solar Curtailment (`RESTRICAO_COFF_FOTOVOLTAICA`)

**File pattern:** `RESTRICAO_COFF_FOTOVOLTAICA_{YEAR}_{MM}.csv`
**Location:** `raw_data/{year}_solar_curtailment/`
**Loader function:** `load_solar_curtailment(year, usecols, use_cache)`
**File count:** 12 monthly files per year
**Granularity:** Half-hourly (30-minute intervals)
**Approximate size:** ~96,000 rows/month
**Delimiter:** `;` | **Encoding:** UTF-8 | **Decimal:** `.`

| Column Name | Python Type | Unit | Nullable | Description |
|-------------|-------------|------|----------|-------------|
| `id_subsistema` | str (object) | — | No | Subsystem code: N, NE, SE, S. **Join key — see data_relationships.md** |
| `nom_subsistema` | str (object) | — | No | Full subsystem name |
| `id_estado` | str (object) | — | No | 2-letter state code |
| `nom_estado` | str (object) | — | No | Full state name |
| `nom_usina` | str (object) | — | No | Plant name |
| `id_ons` | str (object) | — | No | ONS plant code. **Join key — see data_relationships.md** |
| `ceg` | str (object) | — | Yes | ANEEL registration code or `-` |
| `din_instante` | datetime64[ns, America/Sao_Paulo] | — | No | Timestamp at 30-minute intervals. **Join key — see data_relationships.md** |
| `val_geracao` | float64 | MW | No | Actual generation at this interval (instantaneous power in MW). **Note:** MW (not MWmed) — differs from generation dataset. |
| `val_geracaolimitada` | float64 | MW | Yes | Generation limit imposed by curtailment. Null when plant is not curtailed. |
| `val_disponibilidade` | float64 | MW | No | Available capacity of the plant at this interval |
| `val_geracaoreferencia` | float64 | MW | No | Reference generation baseline (pre-curtailment expected output) |
| `val_geracaoreferenciafinal` | float64 | MW | Yes | Final reference after adjustments. Nullable — present only when reference was recalculated. |
| `cod_razaorestricao` | str (object) | — | Yes | Restriction reason code. Nullable — null when no curtailment is active. |
| `cod_origemrestricao` | str (object) | — | Yes | Restriction origin code (e.g., grid operator vs. system operator). Nullable. |

**Notes:**
- **Curtailment magnitude:** `val_geracaoreferencia - val_geracao` = curtailed volume (in MW)
- **Temporal mismatch:** 30-min granularity vs. hourly generation — must resample before joining (Phase 2 responsibility)
- **`val_geracao` unit:** MW (instantaneous), NOT MWmed like in the generation dataset — do not sum directly across datasets

---

## 3. Wind Curtailment (`RESTRICAO_COFF_EOLICA`)

**File pattern:** `RESTRICAO_COFF_EOLICA_{YEAR}_{MM}.csv`
**Location:** `raw_data/{year}_wind_curtailment/`
**Loader function:** `load_wind_curtailment(year, usecols, use_cache)`
**File count:** 12 monthly files per year
**Granularity:** Half-hourly (30-minute intervals) — same as solar curtailment
**Approximate size:** ~96,000 rows/month
**Delimiter:** `;` | **Encoding:** UTF-8 | **Decimal:** `.`

**Schema:** Identical to Solar Curtailment (Section 2). All 15 columns have the same names, types, units, and nullable flags.

| Column Name | Python Type | Unit | Nullable | Description |
|-------------|-------------|------|----------|-------------|
| `id_subsistema` | str (object) | — | No | Subsystem code: N, NE, SE, S. **Join key — see data_relationships.md** |
| `nom_subsistema` | str (object) | — | No | Full subsystem name |
| `id_estado` | str (object) | — | No | 2-letter state code |
| `nom_estado` | str (object) | — | No | Full state name |
| `nom_usina` | str (object) | — | No | Plant name |
| `id_ons` | str (object) | — | No | ONS plant code. **Join key — see data_relationships.md** |
| `ceg` | str (object) | — | Yes | ANEEL registration code or `-` |
| `din_instante` | datetime64[ns, America/Sao_Paulo] | — | No | Timestamp at 30-minute intervals. **Join key — see data_relationships.md** |
| `val_geracao` | float64 | MW | No | Actual generation (instantaneous power in MW) |
| `val_geracaolimitada` | float64 | MW | Yes | Generation limit when curtailed. Nullable. |
| `val_disponibilidade` | float64 | MW | No | Available wind capacity |
| `val_geracaoreferencia` | float64 | MW | No | Reference generation (expected pre-curtailment) |
| `val_geracaoreferenciafinal` | float64 | MW | Yes | Final reference after adjustment. Nullable. |
| `cod_razaorestricao` | str (object) | — | Yes | Restriction reason code. Nullable. |
| `cod_origemrestricao` | str (object) | — | Yes | Restriction origin code. Nullable. |

**Notes:**
- All notes from Solar Curtailment (Section 2) apply equally to wind curtailment
- To union solar and wind curtailment: `pd.concat([solar_df, wind_df])` — schemas are identical
- Separate folders: `2025_solar_curtailment/` and `2025_wind_curtailment/` — this is the intended naming convention

---

## 4. CMO Semihorario (`CMO_SEMIHORARIO`)

**File pattern:** `CMO_SEMIHORARIO_{YEAR}.csv`
**Location:** `raw_data/` (flat, no subdirectory)
**Loader function:** `load_cmo(year, usecols, use_cache)`
**File count:** 1 annual file
**Granularity:** Half-hourly (30-minute intervals)
**Approximate size:** ~70,000 rows/year
**Delimiter:** `;` | **Encoding:** UTF-8 (ASCII subset) | **Decimal:** `.`

| Column Name | Python Type | Unit | Nullable | Description |
|-------------|-------------|------|----------|-------------|
| `id_subsistema` | str (object) | — | No | Subsystem code: N, NE, SE, S. **Join key — see data_relationships.md** |
| `nom_subsistema` | str (object) | — | No | Full subsystem name: NORTE, NORDESTE, SUDESTE, SUL |
| `din_instante` | datetime64[ns, America/Sao_Paulo] | — | No | Timestamp at 30-minute intervals. **Join key — see data_relationships.md** |
| `val_cmo` | float64 | R$/MWh | No | Marginal cost of operation. Spot market clearing price for the subsystem at this interval. |

**Notes:**
- **Subsystem-level only:** No plant-level breakdown — one price per (subsystem, 30-min interval)
- **CMO = custo marginal de operação:** The shadow price of energy in the ONS dispatch optimization
- **Temporal mismatch:** 30-min granularity vs. hourly generation — resample to hourly before joining (Phase 2)
- **Join to generation:** Join on `id_subsistema` after resampling `din_instante` to hourly (take mean CMO per hour)
- **Verified:** `load_cmo()` tested on 2025 file — 69,888 rows, all 4 columns confirmed

---

## 5. CVU Usina Termica (`CVU_USINA_TERMICA`)

**File pattern:** `CVU_USINA_TERMICA_{YEAR}.csv`
**Location:** `raw_data/` (flat, no subdirectory)
**Loader function:** `load_cvu(year, usecols, use_cache)`
**File count:** 1 annual file
**Granularity:** Weekly (no timestamp column — uses date ranges `dat_iniciosemana`/`dat_fimsemana`)
**Approximate size:** ~4,937 rows/year (128 plants × ~38 weeks × multiple revisions)
**Delimiter:** `;` | **Encoding:** UTF-8 | **Decimal:** `.`

| Column Name | Python Type | Unit | Nullable | Description |
|-------------|-------------|------|----------|-------------|
| `dat_iniciosemana` | date (object or datetime) | — | No | Operational week start date (Monday) |
| `dat_fimsemana` | date (object or datetime) | — | No | Operational week end date (Sunday) |
| `ano_referencia` | int64 | — | No | Reference year (matches year in filename) |
| `mes_referencia` | int64 | — | No | Reference month (1–12) |
| `num_revisao` | int64 | — | No | Revision number — multiple revisions may exist for the same week; use latest (max) revision |
| `nom_semanaoperativa` | str (object) | — | No | Operational week name (e.g., "SO 2025-01") |
| `cod_usinaplanejamento` | int64 | — | No | Planning system plant code (integer). **DIFFERENT from `id_ons` in generation.** **Join key — see data_relationships.md** |
| `id_subsistema` | str (object) | — | No | Subsystem code: N, NE, SE, S. **Join key — see data_relationships.md** |
| `nom_subsistema` | str (object) | — | No | Full subsystem name |
| `nom_usina` | str (object) | — | No | Abbreviated plant name (8–12 chars, e.g., "TAMBAQUI", "C. ROCHA") |
| `val_cvu` | float64 | R$/MWh | No | Variable unit cost — the thermal plant's bid cost into the spot market |

**Notes:**
- **CRITICAL — Plant code mismatch:** `cod_usinaplanejamento` (integer, planning system) does NOT match `id_ons` (string, operational system) in the generation dataset. Cannot join directly. Requires `data/plant_registry.csv` crosswalk built in Plan 04. See data_relationships.md.
- **Coverage gap:** CVU covers only 128 thermal plants (those that bid into the spot market). Generation has 205+ thermal plants. Not all generation plants have CVU entries.
- **Multiple revisions:** Use `num_revisao` to select the latest revision for each (plant, week) pair: `df.sort_values('num_revisao').drop_duplicates(['cod_usinaplanejamento', 'dat_iniciosemana'], keep='last')`
- **No temporal join possible directly:** CVU has weekly date ranges; all other datasets have sub-daily timestamps. Phase 2 must forward-fill or period-match CVU to align with hourly/30-min data.

---

## 6. Load Curve (`CURVA_CARGA`)

**File pattern:** `CURVA_CARGA_{YEAR}.csv`
**Location:** `raw_data/` (flat, no subdirectory)
**Loader function:** `load_load_curve(year, usecols, use_cache)`
**File count:** 1 annual file
**Granularity:** Hourly
**Approximate size:** ~35,040 rows/year (4 subsystems × 8,760 hours)
**Delimiter:** `;` | **Encoding:** UTF-8 (ASCII subset) | **Decimal:** `.`

| Column Name | Python Type | Unit | Nullable | Description |
|-------------|-------------|------|----------|-------------|
| `id_subsistema` | str (object) | — | No | Subsystem code: N, NE, SE, S. **Join key — see data_relationships.md** |
| `nom_subsistema` | str (object) | — | No | Full subsystem name: NORTE, NORDESTE, SUDESTE, SUL |
| `din_instante` | datetime64[ns, America/Sao_Paulo] | — | No | Timestamp at 1-hour intervals. **Join key — see data_relationships.md** |
| `val_cargaenergiahomwmed` | float64 | MWmed | No | Average electrical load for the subsystem in the hour (megawatt-hour average). Same unit as `val_geracao` in generation dataset. |

**Notes:**
- **Granularity match:** Hourly — can join directly to generation on `(din_instante, id_subsistema)` without resampling
- **Subsystem totals only:** No plant-level breakdown. Represents total system load for dispatch balance.
- **Column name length:** `val_cargaenergiahomwmed` (24 chars) — unusual length for an ONS column; use `usecols` or alias when working with this dataset

---

## 7. Transmission Lines (`LINHA_TRANSMISSAO`)

**File pattern:** `LINHA_TRANSMISSAO.csv` (no year suffix)
**Location:** `raw_data/` (flat, no subdirectory)
**Loader function:** None — reference file only. Read directly with `ons_read_csv('raw_data/LINHA_TRANSMISSAO.csv')`
**File count:** 1 static reference file
**Granularity:** Static (no timestamp column)
**Approximate size:** ~2,314 rows
**Delimiter:** `;` | **Encoding:** UTF-8 | **Decimal:** `.`

| Column Name | Python Type | Unit | Nullable | Description |
|-------------|-------------|------|----------|-------------|
| `id_subsistema_terminalde` | str (object) | — | Yes | Subsystem code for the "from" terminal end |
| `nom_subsistema_terminalde` | str (object) | — | Yes | Subsystem name for the "from" terminal |
| `id_subsistema_terminalpara` | str (object) | — | Yes | Subsystem code for the "to" terminal end |
| `nom_subsistema_terminalpara` | str (object) | — | Yes | Subsystem name for the "to" terminal |
| `id_estado_terminalde` | str (object) | — | Yes | State code for the "from" terminal (2-letter) |
| `nom_estado_de` | str (object) | — | Yes | State name for the "from" terminal |
| `id_estado_terminalpara` | str (object) | — | Yes | State code for the "to" terminal (2-letter) |
| `nom_estado_para` | str (object) | — | Yes | State name for the "to" terminal |
| `nom_subestacao_de` | str (object) | — | Yes | Substation name at the "from" end |
| `nom_subestacao_para` | str (object) | — | Yes | Substation name at the "to" end |
| `val_niveltensao_kv` | float64 | kV | Yes | Voltage level of the transmission line |
| `nom_tipoderede` | str (object) | — | Yes | Network type (AC, DC, etc.) |
| `nom_tipolinha` | str (object) | — | Yes | Line type (overhead, cable, etc.) |
| `nom_agenteproprietario` | str (object) | — | Yes | Owner/concessionaire agent name |
| `nom_linhadetransmissao` | str (object) | — | Yes | Official transmission line name (may contain accented characters, e.g., TRANSMISSÃO) |
| `cod_equipamento` | str (object) | — | Yes | Equipment code identifier |
| `dat_entradaoperacao` | str (object) | — | Yes | In-service date (date string format) |
| `dat_desativacao` | str (object) | — | Yes | Deactivation date if decommissioned. Nullable — null for active lines. |
| `dat_prevista` | str (object) | — | Yes | Planned in-service date for lines not yet operational. Nullable. |
| `val_comprimento` | float64 | km | Yes | Line length in kilometers |
| `val_resistencia` | float64 | ohm | Yes | Electrical resistance (R) in ohms |
| `val_reatancia` | float64 | ohm | Yes | Electrical reactance (X) in ohms |
| `val_shunt` | float64 | S (siemens) | Yes | Shunt susceptance (B) in siemens |
| `val_capacoperlongasemlimit` | float64 | MW | Yes | Long-term capacity without thermal limit (normal rating) |
| `val_capacoperlongacomlimit` | float64 | MW | Yes | Long-term capacity with thermal limit applied |
| `val_capacopercurtasemlimit` | float64 | MW | Yes | Short-term capacity without limit (emergency rating) |
| `val_capacopercurtacomlimit` | float64 | MW | Yes | Short-term capacity with thermal limit (emergency constrained) |
| `val_capacidadeoperveraodialonga` | float64 | MW | Yes | Long-term daytime summer capacity |
| `val_capacidadeoperveraonoitelonga` | float64 | MW | Yes | Long-term nighttime summer capacity |
| `val_capacoperinvernodialonga` | float64 | MW | Yes | Long-term daytime winter capacity |
| `val_capacoperinvernonoitelonga` | float64 | MW | Yes | Long-term nighttime winter capacity |
| `val_capacoperveradiacurta` | float64 | MW | Yes | Short-term daytime summer capacity |
| `val_capacoperveraonoitecurta` | float64 | MW | Yes | Short-term nighttime summer capacity |
| `val_capacoperinvernodiacurta` | float64 | MW | Yes | Short-term daytime winter capacity |
| `val_capacoperinvernonoitecurta` | float64 | MW | Yes | Short-term nighttime winter capacity |
| `num_barra_de` | int64 or str | — | Yes | Bus number at the "from" end (network topology reference) |
| `num_barra_para` | int64 or str | — | Yes | Bus number at the "to" end (network topology reference) |

**Notes:**
- **37 columns total** — all confirmed from `head -1 raw_data/LINHA_TRANSMISSAO.csv`
- **No timestamp:** Static reference data — describes the grid topology, not time-series operations
- **No join key to other datasets:** Transmission lines link subsystems geographically but do not share `din_instante` or `id_ons`. Join on `id_subsistema_terminalde`/`id_subsistema_terminalpara` to filter by region.
- **Encoding note:** `nom_linhadetransmissao` contains Portuguese accented characters (e.g., TRANSMISSÃO). File is UTF-8 but terminal display may show garbled bytes on some systems.
- **Capacity columns:** 8 seasonal/time-of-day capacity variants (summer/winter × day/night × long-term/short-term) reflect Brazilian grid thermal rating standards.

---

## Column Cross-Reference

Key columns that appear across multiple datasets:

| Column | Datasets | Type | Unit | Note |
|--------|----------|------|------|------|
| `din_instante` | Generation, Solar Curtailment, Wind Curtailment, CMO, Load Curve | datetime | — | Granularity differs: hourly (Gen, Load) vs 30-min (Curtailment, CMO) |
| `id_subsistema` | Generation, Solar Curtailment, Wind Curtailment, CMO, CVU, Load Curve | str | — | Values: N, NE, SE, S |
| `id_ons` | Generation, Solar Curtailment, Wind Curtailment | str | — | Operational plant code — does NOT exist in CVU |
| `val_geracao` | Generation (MWmed), Solar Curtailment (MW), Wind Curtailment (MW) | float64 | varies | Same column name, DIFFERENT units — do not aggregate across datasets |
| `cod_usinaplanejamento` | CVU only | int64 | — | Planning plant code — requires crosswalk to map to `id_ons` |

---

## Adding New Data

This section documents the folder convention for extending the project with new years of data. All loader functions auto-discover files by pattern — **no code changes are needed** when new files are added correctly.

---

### 1. Monthly File Datasets (Generation, Solar Curtailment, Wind Curtailment)

**Pattern:** Create a new `raw_data/{year}_{type}/` folder and drop the 12 monthly files inside.

| Dataset | Folder | File Pattern |
|---------|--------|-------------|
| Generation | `raw_data/2026_generation/` | `GERACAO_USINA-2_2026_01.csv` ... `GERACAO_USINA-2_2026_12.csv` |
| Solar Curtailment | `raw_data/2026_solar_curtailment/` | `RESTRICAO_COFF_FOTOVOLTAICA_2026_01.csv` ... `RESTRICAO_COFF_FOTOVOLTAICA_2026_12.csv` |
| Wind Curtailment | `raw_data/2026_wind_curtailment/` | `RESTRICAO_COFF_EOLICA_2026_01.csv` ... `RESTRICAO_COFF_EOLICA_2026_12.csv` |

**Then call the loader with `year=2026`:**
```python
from analysis.loaders import load_generation
df = load_generation(year=2026, use_cache=True)
```

The glob pattern `raw_data/2026_generation/GERACAO_USINA-2_2026_*.csv` auto-discovers all 12 files. Missing months fail loudly (`FileNotFoundError`).

---

### 2. Annual File Datasets (CMO, CVU, Load Curve)

**Pattern:** Drop a single file in `raw_data/` with the year suffix.

| Dataset | File | Loader |
|---------|------|--------|
| CMO | `raw_data/CMO_SEMIHORARIO_2026.csv` | `load_cmo(year=2026)` |
| CVU | `raw_data/CVU_USINA_TERMICA_2026.csv` | `load_cvu(year=2026)` |
| Load Curve | `raw_data/CURVA_CARGA_2026.csv` | `load_load_curve(year=2026)` |

No subfolder needed — these are single annual files already.

---

### 3. Static Reference Files (Transmission Lines)

**Pattern:** Replace the file in `raw_data/` directly — no year suffix.

| Dataset | File |
|---------|------|
| Transmission Lines | `raw_data/LINHA_TRANSMISSAO.csv` |

ONS publishes updated network topology as a full replacement. Simply overwrite the existing file.

---

### 4. Cache Invalidation

Parquet caches in `processed/` are keyed by `{dataset}_{year}.parquet`. They are never automatically invalidated — you must delete them manually when re-downloading source files.

**Rebuild all caches (nuclear option):**
```bash
rm -rf processed/
```

**Rebuild one dataset cache:**
```bash
rm processed/generation_2026.parquet
```

Then the next `load_generation(year=2026, use_cache=True)` call re-reads from CSV and writes a fresh Parquet file.

**Cache file naming reference:**
| Dataset | Cache File |
|---------|-----------|
| Generation 2025 | `processed/generation_2025.parquet` |
| Generation 2026 | `processed/generation_2026.parquet` |
| Solar Curtailment 2025 | `processed/solar_curtailment_2025.parquet` |
| Wind Curtailment 2025 | `processed/wind_curtailment_2025.parquet` |
| CMO 2025 | `processed/cmo_2025.parquet` |
| CVU 2025 | `processed/cvu_2025.parquet` |
| Load Curve 2025 | `processed/load_curve_2025.parquet` |
