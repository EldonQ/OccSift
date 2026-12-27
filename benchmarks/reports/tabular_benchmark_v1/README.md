# Heterogeneous Ecological Survey Tabular Benchmark (`tabular_benchmark_v1`)

- **Engine:** `occsift.tabular.extract_tabular_file` (deterministic, **0 LLM tokens**)
- **Files:** 4 real Chinese ecological survey tables (`.xls` + `.xlsx`)
- **Total Records:** **3,877** (`3,877/3,877` valid WGS84, `3,877/3,877` scientific names, `3,877/3,877` localities)
- **Total Elapsed:** `4.90 s` | **Round-trip DwC CSV + GeoJSON Export:** `PASS`

| File | Format | Records | Georef | Valid WGS84 | Unique Species | Non-empty Loc | QC pass/warn/fail | Time (s) | Tokens | Export OK |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|:---:|
| `ZT_V_C_fish_density2013.xls` | `xls` | 39 | 39 | 39 | 16 | 39 | 0/39/0 | 0.08 | 0 | yes |
| `ZT_V_E_phytoplankton_density201304.xlsx` | `xlsx` | 2032 | 2032 | 2032 | 144 | 2032 | 0/2032/0 | 2.73 | 0 | yes |
| `ZT_V_F_benthos_biomass2013.xlsx` | `xlsx` | 42 | 42 | 42 | 14 | 42 | 0/42/0 | 0.06 | 0 | yes |
| `ZT_V_F_fish_density2013.xlsx` | `xlsx` | 1764 | 1764 | 1764 | 122 | 1764 | 0/1764/0 | 2.03 | 0 | yes |
