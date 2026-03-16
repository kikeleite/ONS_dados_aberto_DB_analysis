# ONS Dados Abertos — Análise do SIN

Analysis toolkit for Brazil's National Interconnected System (SIN) using open data from [ONS (Operador Nacional do Sistema Elétrico)](https://dados.ons.org.br/).

Covers generation, curtailment, marginal costs (CMO), variable unit costs (CVU), load curves, and transmission infrastructure from 2020 to 2026.

## Structure

```
analysis/
  loaders/         # Data loaders with caching (CSV → Parquet)
  queries/         # Reusable query modules (generation, curtailment, correlations, metrics)
  helpers/         # Chart styling and time utilities
scripts/           # Standalone analysis scripts
docs/              # Data dictionary and relationship documentation
```

## Analysis Scripts

| Script | Description |
|--------|-------------|
| `duck_curve.py` | Hourly generation stack + load curve — visualizes the solar "duck curve" |
| `price_divergence.py` | Subsystem CMO price divergence — detects transmission congestion |
| `divergence_drivers.py` | Identifies drivers behind price divergence events |
| `must_run_analysis.py` | Must-run thermal generation analysis |
| `build_plant_registry.py` | Builds CVU↔Generation plant crosswalk (`data/plant_registry.csv`) |
| `validate_pipeline.py` | End-to-end data pipeline validation |

## Data

Raw data is **not included** in this repository due to file size. Download directly from ONS:

| Dataset | Source | Files |
|---------|--------|-------|
| Generation per plant | [ONS — Geração de Energia](https://dados.ons.org.br/dataset/geracao-usina-2) | `GERACAO_USINA-2_{YEAR}_{MM}.csv` |
| Solar curtailment | [ONS — Restrição e Corte de Geração Fotovoltaica](https://dados.ons.org.br/dataset/restricao-coff-fotovoltaica) | `RESTRICAO_COFF_FOTOVOLTAICA_{YEAR}_{MM}.csv` |
| Wind curtailment | [ONS — Restrição e Corte de Geração Eólica](https://dados.ons.org.br/dataset/restricao-coff-eolica) | `RESTRICAO_COFF_EOLICA_{YEAR}_{MM}.csv` |
| CMO (marginal cost) | [ONS — Custo Marginal de Operação Semi-Horário](https://dados.ons.org.br/dataset/cmo-semi-horario) | `CMO_SEMIHORARIO_{YEAR}.csv` |
| CVU (variable cost) | [ONS — CVU Usinas Térmicas](https://dados.ons.org.br/dataset/cvu-usina-termica) | `CVU_USINA_TERMICA_{YEAR}.csv` |
| Load curve | [ONS — Curva de Carga](https://dados.ons.org.br/dataset/curva-carga) | `CURVA_CARGA_{YEAR}.csv` |
| Transmission lines | [ONS — Linhas de Transmissão](https://dados.ons.org.br/dataset/linha-transmissao) | `LINHA_TRANSMISSAO.csv` |
| Generation capacity | [ANEEL — Empreendimentos de Geração](https://dadosabertos.aneel.gov.br/dataset/siga-sistema-de-informacoes-de-geracao-da-aneel) | `CAPACIDADE_GERACAO.csv` |

### Folder layout

Place downloaded files in `raw_data/` following this structure:

```
raw_data/
  [2020-26]CMO_data/        CMO_SEMIHORARIO_{YEAR}.csv
  cvu_data/                 CVU_USINA_TERMICA_{YEAR}.csv
  load_data/                CURVA_CARGA_{YEAR}.csv
  generation_data/
    {YEAR}_generation/      GERACAO_USINA-2_{YEAR}_{MM}.csv (12 monthly files)
  curtailment_data/
    {YEAR}_wind_curtailment/   RESTRICAO_COFF_EOLICA_{YEAR}_{MM}.csv
    {YEAR}_solar_curtailment/  RESTRICAO_COFF_FOTOVOLTAICA_{YEAR}_{MM}.csv
  generation_capacity/      CAPACIDADE_GERACAO.csv
  LINHA_TRANSMISSAO.csv
```

## Setup

```bash
pip install -r requirements.txt
```

Requires Python 3.10+.

## Usage

```python
from analysis.loaders import load_generation, load_cmo, load_load_curve

gen = load_generation(year=2025, use_cache=True)
cmo = load_cmo(year=2025)
load = load_load_curve(year=2025)
```

Run analysis scripts:

```bash
python scripts/duck_curve.py --year 2025 --month 8
python scripts/price_divergence.py
```

See `docs/data_dictionary.md` for column schemas and `docs/data_relationships.md` for join patterns.

## License

This project uses publicly available data from ONS Dados Abertos and ANEEL Dados Abertos.
