import pandas as pd
from pathlib import Path

RAW_DIR = Path('raw_data')
PROCESSED_DIR = Path('processed')


def ons_read_csv(path: str | Path, usecols: list[str] | None = None, **kwargs) -> pd.DataFrame:
    """
    Read any ONS CSV with correct delimiter, encoding, and decimal settings.

    Confirmed parameters from direct file inspection (2026-02-18):
    - sep=';'          All 7 ONS dataset types use semicolons
    - encoding='utf-8' All files confirmed UTF-8 (file command + inspection)
    - decimal='.'      All datasets use period decimal (not comma)

    Parameters
    ----------
    path : str | Path
        Path to the ONS CSV file (typically under raw_data/).
    usecols : list[str] | None
        Optional column selection to limit memory usage. Pass the column
        names to keep; all others are dropped at read time.
    **kwargs
        Additional keyword arguments passed through to pd.read_csv().
    """
    return pd.read_csv(
        path,
        sep=';',
        encoding='utf-8',
        decimal='.',
        usecols=usecols,
        **kwargs,
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _load_monthly_files(
    pattern: str,
    timestamp_col: str,
    usecols: list[str] | None = None,
) -> pd.DataFrame:
    """
    Glob monthly CSV files, read and concat them, then localize the timestamp column.

    Parameters
    ----------
    pattern : str
        Glob pattern relative to the project root, e.g.
        'raw_data/2025_generation/GERACAO_USINA-2_2025_*.csv'
    timestamp_col : str
        Name of the column to parse as a timezone-aware timestamp.
    usecols : list[str] | None
        Column selection passed to ons_read_csv(). When caching is enabled
        callers should pass None so the full dataset is written to cache.
    """
    files = sorted(Path('.').glob(pattern))
    if not files:
        raise FileNotFoundError(f"No files matched pattern: {pattern}")

    dfs = [ons_read_csv(f, usecols=usecols) for f in files]
    df = pd.concat(dfs, ignore_index=True)

    df[timestamp_col] = (
        pd.to_datetime(df[timestamp_col])
        .dt.tz_localize('America/Sao_Paulo', ambiguous='infer', nonexistent='shift_forward')
    )
    return df


def _check_duplicates(df: pd.DataFrame, key_cols: list[str], dataset_name: str) -> pd.DataFrame:
    """
    Raise ValueError if any duplicate composite keys exist, otherwise return df unchanged.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame to check.
    key_cols : list[str]
        Columns that together form the uniqueness key.
    dataset_name : str
        Human-readable name used in the error message.
    """
    dups = df.duplicated(subset=key_cols, keep=False)
    if dups.any():
        n = int(dups.sum())
        raise ValueError(
            f"{dataset_name}: {n} duplicate rows found on {key_cols}. "
            f"Check for overlapping monthly file revisions."
        )
    return df


def _with_cache(
    cache_name: str,
    loader_fn,
    usecols: list[str] | None = None,
) -> pd.DataFrame:
    """
    Parquet cache wrapper.

    On first call: run loader_fn(), write full DataFrame to
    processed/{cache_name}.parquet, then return (filtered by usecols if given).

    On subsequent calls: read directly from the Parquet file, applying column
    projection (usecols) at read time — no full load needed.

    Parameters
    ----------
    cache_name : str
        Stem of the Parquet file, e.g. 'generation_2025'.
    loader_fn : callable
        Zero-argument callable that returns the full DataFrame.
    usecols : list[str] | None
        Columns to return. The cache file always contains all columns.
    """
    PROCESSED_DIR.mkdir(exist_ok=True)
    cache_path = PROCESSED_DIR / f'{cache_name}.parquet'

    if cache_path.exists():
        return pd.read_parquet(cache_path, columns=usecols)

    df = loader_fn()
    df.to_parquet(cache_path, index=False)

    if usecols:
        return df[usecols]
    return df


# ---------------------------------------------------------------------------
# Public loader functions
# ---------------------------------------------------------------------------

def load_generation(
    year: int = 2025,
    usecols: list[str] | None = None,
    use_cache: bool = True,
) -> pd.DataFrame:
    """
    Load a full year of ONS generation data (GERACAO_USINA-2).

    Reads all 12 monthly CSV files, concatenates them, localizes timestamps to
    America/Sao_Paulo, and checks for duplicate (din_instante, id_ons) rows.

    Columns (12 total)
    ------------------
    din_instante          : datetime (tz-aware, America/Sao_Paulo) — hour start
    id_subsistema         : str — subsystem code (N, NE, SE, S)
    nom_subsistema        : str — subsystem name
    id_estado             : str — 2-letter state code
    nom_estado            : str — full state name
    cod_modalidadeoperacao: str — operating mode (TIPO I, Pequenas Usinas (MMGD), etc.)
    nom_tipousina         : str — plant type (FOTOVOLTAICA, TÉRMICA, HIDROELÉTRICA, etc.)
    nom_tipocombustivel   : str — fuel subtype
    nom_usina             : str — plant name
    id_ons                : str — ONS plant code (primary plant join key)
    ceg                   : str — ANEEL registration code (or '-' if none)
    val_geracao           : float64 — average power in MWmed for the hour

    Granularity: hourly (~519,744 rows/month, ~6.2 M rows/year)
    Memory: ~4 GB full dataset; ~1 GB with 4-column pruning
    Dedup key: (din_instante, id_ons)

    Parameters
    ----------
    year : int
        Year to load (default 2025).
    usecols : list[str] | None
        Subset of columns to return. Cache always stores all columns so any
        subset can be re-read without regenerating the Parquet file.
    use_cache : bool
        If True (default), write Parquet on first call and read from it on
        subsequent calls. Set to False to always read from the raw CSV files.
    """
    def _load() -> pd.DataFrame:
        # 2022+ have monthly files in subfolders; 2020-2021 are single annual CSVs
        monthly_pattern = f'raw_data/generation_data/{year}_generation/GERACAO_USINA-2_{year}_*.csv'
        monthly_files = sorted(Path('.').glob(monthly_pattern))

        if monthly_files:
            df = _load_monthly_files(monthly_pattern, 'din_instante', usecols=None)
        else:
            annual_path = RAW_DIR / 'generation_data' / f'GERACAO_USINA-2_{year}.csv'
            if not annual_path.exists():
                raise FileNotFoundError(f"No generation data found for {year}")
            df = ons_read_csv(annual_path)
            df['din_instante'] = (
                pd.to_datetime(df['din_instante'])
                .dt.tz_localize('America/Sao_Paulo', ambiguous='infer', nonexistent='shift_forward')
            )

        return _check_duplicates(df, ['din_instante', 'id_ons'], f'generation_{year}')

    if use_cache:
        return _with_cache(f'generation_{year}', _load, usecols=usecols)

    df = _load()
    return df[usecols] if usecols else df


def load_solar_curtailment(
    year: int = 2025,
    usecols: list[str] | None = None,
    use_cache: bool = True,
) -> pd.DataFrame:
    """
    Load a full year of ONS solar curtailment data (RESTRICAO_COFF_FOTOVOLTAICA).

    Reads all 12 monthly CSV files, concatenates them, localizes timestamps to
    America/Sao_Paulo, and checks for duplicate (din_instante, id_ons) rows.

    Columns (15 total)
    ------------------
    id_subsistema              : str — subsystem code (N, NE, SE, S)
    nom_subsistema             : str — subsystem name
    id_estado                  : str — 2-letter state code
    nom_estado                 : str — full state name
    nom_usina                  : str — plant name
    id_ons                     : str — ONS plant code (primary plant join key)
    ceg                        : str — ANEEL registration code (or '-' if none)
    din_instante               : datetime (tz-aware, America/Sao_Paulo) — interval start
    val_geracao                : float64 — actual generation in MW
    val_geracaolimitada        : float64 — generation limit when curtailed (NULLABLE)
    val_disponibilidade        : float64 — available capacity in MW
    val_geracaoreferencia      : float64 — reference generation before curtailment
    val_geracaoreferenciafinal : float64 — final reference after adjustment (NULLABLE)
    cod_razaorestricao         : str — restriction reason code (NULLABLE)
    cod_origemrestricao        : str — restriction origin code (NULLABLE)

    Granularity: half-hourly (30-minute intervals, ~96,000 rows/month)
    Dedup key: (din_instante, id_ons)

    Parameters
    ----------
    year : int
        Year to load (default 2025).
    usecols : list[str] | None
        Subset of columns to return.
    use_cache : bool
        If True (default), use Parquet cache in processed/.
    """
    def _load() -> pd.DataFrame:
        pattern = f'raw_data/curtailment_data/{year}_solar_curtailment/RESTRICAO_COFF_FOTOVOLTAICA_{year}_*.csv'
        df = _load_monthly_files(pattern, 'din_instante', usecols=None)
        return _check_duplicates(df, ['din_instante', 'id_ons'], f'solar_curtailment_{year}')

    if use_cache:
        return _with_cache(f'solar_curtailment_{year}', _load, usecols=usecols)

    df = _load()
    return df[usecols] if usecols else df


def load_wind_curtailment(
    year: int = 2025,
    usecols: list[str] | None = None,
    use_cache: bool = True,
) -> pd.DataFrame:
    """
    Load a full year of ONS wind curtailment data (RESTRICAO_COFF_EOLICA).

    Same schema as solar curtailment. Reads all 12 monthly CSV files,
    concatenates them, localizes timestamps, and checks for duplicates.

    Columns (15 total) — identical to load_solar_curtailment
    ---------------------------------------------------------
    id_subsistema, nom_subsistema, id_estado, nom_estado, nom_usina,
    id_ons, ceg, din_instante (tz-aware), val_geracao, val_geracaolimitada
    (NULLABLE), val_disponibilidade, val_geracaoreferencia,
    val_geracaoreferenciafinal (NULLABLE), cod_razaorestricao (NULLABLE),
    cod_origemrestricao (NULLABLE)

    Granularity: half-hourly (30-minute intervals)
    Dedup key: (din_instante, id_ons)

    Parameters
    ----------
    year : int
        Year to load (default 2025).
    usecols : list[str] | None
        Subset of columns to return.
    use_cache : bool
        If True (default), use Parquet cache in processed/.
    """
    def _load() -> pd.DataFrame:
        pattern = f'raw_data/curtailment_data/{year}_wind_curtailment/RESTRICAO_COFF_EOLICA_{year}_*.csv'
        df = _load_monthly_files(pattern, 'din_instante', usecols=None)
        return _check_duplicates(df, ['din_instante', 'id_ons'], f'wind_curtailment_{year}')

    if use_cache:
        return _with_cache(f'wind_curtailment_{year}', _load, usecols=usecols)

    df = _load()
    return df[usecols] if usecols else df


def load_cmo(
    year: int = 2025,
    usecols: list[str] | None = None,
    use_cache: bool = True,
) -> pd.DataFrame:
    """
    Load ONS marginal cost of operation data (CMO_SEMIHORARIO).

    Single annual CSV file. Timestamps localized to America/Sao_Paulo.
    No deduplication needed (no overlapping revisions in single-file datasets).

    Columns (4 total)
    -----------------
    id_subsistema : str — subsystem code (N, NE, SE, S)
    nom_subsistema: str — subsystem name
    din_instante  : datetime (tz-aware, America/Sao_Paulo) — 30-min interval start
    val_cmo       : float64 — marginal cost of operation in R$/MWh

    Granularity: half-hourly (~70,000 rows/year, 4 subsystems × ~17,500 intervals)
    Unit: R$/MWh

    Parameters
    ----------
    year : int
        Year to load (default 2025).
    usecols : list[str] | None
        Subset of columns to return.
    use_cache : bool
        If True (default), use Parquet cache in processed/.
    """
    def _load() -> pd.DataFrame:
        path = RAW_DIR / '[2020-26]CMO_data' / f'CMO_SEMIHORARIO_{year}.csv'
        df = ons_read_csv(path)
        df['din_instante'] = (
            pd.to_datetime(df['din_instante'])
            .dt.tz_localize('America/Sao_Paulo', ambiguous='infer', nonexistent='shift_forward')
        )
        return df

    if use_cache:
        return _with_cache(f'cmo_{year}', _load, usecols=usecols)

    df = _load()
    return df[usecols] if usecols else df


def load_cvu(
    year: int = 2025,
    usecols: list[str] | None = None,
    use_cache: bool = True,
) -> pd.DataFrame:
    """
    Load ONS thermal plant variable unit cost data (CVU_USINA_TERMICA).

    Single annual CSV file. Date columns (dat_iniciosemana, dat_fimsemana) are
    parsed as date-only — they are NOT timezone-aware timestamps.
    No deduplication needed.

    Columns (11 total)
    ------------------
    dat_iniciosemana      : datetime64[ns] — week start date (date only, no tz)
    dat_fimsemana         : datetime64[ns] — week end date (date only, no tz)
    ano_referencia        : int — reference year
    mes_referencia        : int — reference month
    num_revisao           : int — revision number (multiple revisions per week)
    nom_semanaoperativa   : str — operational week name (e.g. 'PMO Janeiro 2025')
    cod_usinaplanejamento : int — planning system plant code (DIFFERENT from id_ons)
    id_subsistema         : str — subsystem code
    nom_subsistema        : str — subsystem name
    nom_usina             : str — abbreviated plant name (8–12 chars)
    val_cvu               : float64 — variable unit cost in R$/MWh

    Granularity: weekly (~4,937 rows/year)
    Unit: R$/MWh
    Note: cod_usinaplanejamento is an INTEGER — different from the string id_ons
          used in generation. Use data/plant_registry.csv to crosswalk.

    Parameters
    ----------
    year : int
        Year to load (default 2025).
    usecols : list[str] | None
        Subset of columns to return.
    use_cache : bool
        If True (default), use Parquet cache in processed/.
    """
    def _load() -> pd.DataFrame:
        path = RAW_DIR / 'cvu_data' / f'CVU_USINA_TERMICA_{year}.csv'
        df = ons_read_csv(path)
        df['dat_iniciosemana'] = pd.to_datetime(df['dat_iniciosemana'])
        df['dat_fimsemana'] = pd.to_datetime(df['dat_fimsemana'])
        return df

    if use_cache:
        return _with_cache(f'cvu_{year}', _load, usecols=usecols)

    df = _load()
    return df[usecols] if usecols else df


def load_load_curve(
    year: int = 2025,
    usecols: list[str] | None = None,
    use_cache: bool = True,
) -> pd.DataFrame:
    """
    Load ONS system load curve data (CURVA_CARGA).

    Single annual CSV file. Timestamps localized to America/Sao_Paulo.
    No deduplication needed.

    Columns (4 total)
    -----------------
    id_subsistema            : str — subsystem code (N, NE, SE, S)
    nom_subsistema           : str — subsystem name
    din_instante             : datetime (tz-aware, America/Sao_Paulo) — hour start
    val_cargaenergiahomwmed  : float64 — average load in MWmed for the hour

    Granularity: hourly (~35,000 rows/year, 4 subsystems × ~8,760 hours)
    Unit: MWmed

    Parameters
    ----------
    year : int
        Year to load (default 2025).
    usecols : list[str] | None
        Subset of columns to return.
    use_cache : bool
        If True (default), use Parquet cache in processed/.
    """
    def _load() -> pd.DataFrame:
        path = RAW_DIR / 'load_data' / f'CURVA_CARGA_{year}.csv'
        df = ons_read_csv(path)
        df['din_instante'] = (
            pd.to_datetime(df['din_instante'])
            .dt.tz_localize('America/Sao_Paulo', ambiguous='infer', nonexistent='shift_forward')
        )
        return df

    if use_cache:
        return _with_cache(f'load_curve_{year}', _load, usecols=usecols)

    df = _load()
    return df[usecols] if usecols else df
