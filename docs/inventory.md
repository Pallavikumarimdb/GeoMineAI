# GeoMine Data Inventory

Discovered **42 rasters** and **1 vector layers**.

## 1. Zero-Value vs Nodata Interpretation

- In `IOCG_Input_Data.gdb`, all 32 rasters have `nodata=None` (`% nodata = 0.0%`).
- **`0` means 'no evidence / criterion absent'** (e.g., outside a fault buffer or rock unit),
  NOT missing data. `Blank_raster` is `1` everywhere across the rectangular grid.
- In `IOCG_Prospectivity.gdb`, `nodata ≈ 3.4e38` (`% nodata = 0.0%` inside extent).

## 2. Vector Layers

| Source | Layer | Geom | CRS | Rows | Fields | Role |
|---|---|---|---|---|---|---|
| `IOCG_Prospectivity.zip` | `TISA_Investigation_Area` | Polygon | EPSG:4283 | 1 | `OBJECTID`, `Descriptio`, `Label`, `SHAPE_Leng`, `SHAPE_Le_1`, `SHAPE_Ar_1`, `Shape_Le_2`, `Shape_Area` | `unusable` |

### Inventory Errors (recorded, not added to `layers.yaml`)

- **`IOCG_Input_Data.gdb::pyogrio.list_layers`**: OGR vector listing failed (D:\13.my-startups\GeoMineAI\data\raw\130587_00_1\TISA_IOCG_Prospectivity\IOCG_Input_Data.gdb: Permission denied). Note: IOCG_Input_Data.gdb contains only rasters; IOCG_Prospectivity.gdb's TISA_Investigation_Area uses ArcGIS .cdf compression (read via IOCG_Prospectivity.zip).
- **`IOCG_Prospectivity.gdb::pyogrio.list_layers`**: OGR vector listing failed (D:\13.my-startups\GeoMineAI\data\raw\130587_00_1\TISA_IOCG_Prospectivity\IOCG_Prospectivity.gdb: Permission denied). Note: IOCG_Input_Data.gdb contains only rasters; IOCG_Prospectivity.gdb's TISA_Investigation_Area uses ArcGIS .cdf compression (read via IOCG_Prospectivity.zip).

## 3. Raster Layers & Statistics

| Source GDB | Layer | Family | Role | Comp | Leakage | Dtype | Range | %Zero | Uniq |
|---|---|---|---|---|---|---|---|---|---|
| `IOCG_Input_Data.gdb` | `D3_norm_int` | `D3` | `feature_candidate` | energy | low | int32 | [0, 1e+03] | 0.4% | 226 |
| `IOCG_Input_Data.gdb` | `P1_norm_int` | `P1` | `feature_candidate` | pathway | possible | int32 | [0, 1e+03] | 79.3% | 2 |
| `IOCG_Input_Data.gdb` | `P2a_norm_int` | `P2` | `feature_candidate` | pathway | possible | int32 | [0, 1e+03] | 80.8% | 2 |
| `IOCG_Input_Data.gdb` | `P2b_norm_int` | `P2` | `feature_candidate` | pathway | possible | int32 | [0, 1e+03] | 97.3% | 2 |
| `IOCG_Input_Data.gdb` | `S1b_norm_int` | `S1` | `feature_candidate` | source | low | int32 | [0, 1e+03] | 99.4% | 2 |
| `IOCG_Input_Data.gdb` | `S2_norm_int` | `S2` | `feature_candidate` | source | possible | int32 | [0, 1e+03] | 93.2% | 2 |
| `IOCG_Input_Data.gdb` | `S3a_norm_int` | `S3` | `feature_candidate` | source | possible | int32 | [0, 1e+03] | 92.8% | 2 |
| `IOCG_Input_Data.gdb` | `S3b_norm_int` | `S3` | `feature_candidate` | source | possible | int32 | [0, 1e+03] | 93.3% | 2 |
| `IOCG_Input_Data.gdb` | `S4_norm_int` | `S4` | `feature_candidate` | source | low | int32 | [0, 1e+03] | 99.6% | 2 |
| `IOCG_Input_Data.gdb` | `S5_norm_int` | `S5` | `feature_candidate` | source | possible | int32 | [0, 1e+03] | 98.3% | 2 |
| `IOCG_Input_Data.gdb` | `T1a_norm_int` | `T1` | `feature_candidate` | deposition | low | int32 | [0, 1e+03] | 99.6% | 2 |
| `IOCG_Input_Data.gdb` | `P3_norm_int` | `P3` | `feature_candidate` | pathway | low | int32 | [0, 1e+03] | 0.4% | 232 |
| `IOCG_Input_Data.gdb` | `T1b1_norm_int` | `T1b` | `feature_candidate` | deposition | possible | int32 | [0, 1e+03] | 97.8% | 2 |
| `IOCG_Input_Data.gdb` | `T1b2_norm_int` | `T1b` | `feature_candidate` | deposition | possible | int32 | [0, 1e+03] | 99.4% | 2 |
| `IOCG_Input_Data.gdb` | `T1b3_norm_int` | `T1b` | `feature_candidate` | deposition | possible | int32 | [0, 1e+03] | 99.2% | 2 |
| `IOCG_Input_Data.gdb` | `T1b4_norm_int` | `T1b` | `feature_candidate` | deposition | possible | int32 | [0, 1e+03] | 98.3% | 2 |
| `IOCG_Input_Data.gdb` | `T1c1_norm_int` | `T1c` | `feature_candidate` | deposition | possible | int32 | [0, 1e+03] | 99.8% | 2 |
| `IOCG_Input_Data.gdb` | `T1c2_norm_int` | `T1c` | `feature_candidate` | deposition | possible | int32 | [0, 1e+03] | 99.6% | 2 |
| `IOCG_Input_Data.gdb` | `T1c3_norm_int` | `T1c` | `feature_candidate` | deposition | possible | int32 | [0, 1e+03] | 99.1% | 2 |
| `IOCG_Input_Data.gdb` | `T1c4_norm_int` | `T1c` | `feature_candidate` | deposition | possible | int32 | [0, 1e+03] | 98.1% | 2 |
| `IOCG_Input_Data.gdb` | `T3_norm_int` | `T3` | `feature_candidate` | deposition | low | int32 | [0, 1e+03] | 98.6% | 2 |
| `IOCG_Input_Data.gdb` | `Blank_raster` | `template` | `grid_template` | - | low | int8 | [1, 1] | 0.0% | 1 |
| `IOCG_Input_Data.gdb` | `D1a_norm_int` | `D1` | `feature_candidate` | energy | possible | int32 | [0, 1e+03] | 96.2% | 2 |
| `IOCG_Input_Data.gdb` | `T2_norm_int` | `T2` | `feature_candidate` | deposition | possible | int32 | [0, 1e+03] | 98.7% | 2 |
| `IOCG_Input_Data.gdb` | `S6_norm_int` | `S6` | `feature_candidate` | source | low | int32 | [0, 1e+03] | 31.8% | 4 |
| `IOCG_Input_Data.gdb` | `P4_norm_int` | `P4` | `feature_candidate` | pathway | low | int32 | [0, 1e+03] | 30.7% | 4 |
| `IOCG_Input_Data.gdb` | `D1b_norm_int` | `D1` | `feature_candidate` | energy | possible | int32 | [0, 1e+03] | 95.0% | 2 |
| `IOCG_Input_Data.gdb` | `D1c_norm_int` | `D1` | `feature_candidate` | energy | possible | int32 | [0, 1e+03] | 90.8% | 2 |
| `IOCG_Input_Data.gdb` | `D2a_norm_int` | `D2` | `feature_candidate` | energy | possible | int32 | [0, 1e+03] | 89.2% | 2 |
| `IOCG_Input_Data.gdb` | `D2b_norm_int` | `D2` | `feature_candidate` | energy | possible | int32 | [0, 1e+03] | 91.3% | 2 |
| `IOCG_Input_Data.gdb` | `D2c_norm_int` | `D2` | `feature_candidate` | energy | possible | int32 | [0, 1e+03] | 88.5% | 2 |
| `IOCG_Input_Data.gdb` | `D2d_norm_int` | `D2` | `feature_candidate` | energy | possible | int32 | [0, 1e+03] | 94.5% | 2 |
| `IOCG_Prospectivity.gdb` | `IOCG_Final` | `IOCG_Final` | `ga_baseline_comprehensive` | - | possible | float32 | [0.00215, 0.779] | 0.0% | 9445 |
| `IOCG_Prospectivity.gdb` | `IOCG_C_T_norm` | `IOCG_C` | `ga_baseline_consistent` | - | possible | float32 | [0, 1] | 91.3% | 23 |
| `IOCG_Prospectivity.gdb` | `IOCG_Final_S_norm` | `IOCG_Final` | `ga_baseline_comprehensive` | - | possible | float32 | [0, 1] | 21.6% | 46 |
| `IOCG_Prospectivity.gdb` | `IOCG_Final_D_norm` | `IOCG_Final` | `ga_baseline_comprehensive` | - | possible | float32 | [0, 1] | 0.1% | 650 |
| `IOCG_Prospectivity.gdb` | `IOCG_Final_P_norm` | `IOCG_Final` | `ga_baseline_comprehensive` | - | possible | float32 | [0, 1] | 0.0% | 1199 |
| `IOCG_Prospectivity.gdb` | `IOCG_Final_T_norm` | `IOCG_Final` | `ga_baseline_comprehensive` | - | possible | float32 | [0, 1] | 91.0% | 41 |
| `IOCG_Prospectivity.gdb` | `IOCG_C` | `IOCG_C` | `ga_baseline_consistent` | - | possible | float32 | [0.0208, 0.774] | 0.0% | 3083 |
| `IOCG_Prospectivity.gdb` | `IOCG_C_S_norm` | `IOCG_C` | `ga_baseline_consistent` | - | possible | float32 | [0, 1] | 31.8% | 4 |
| `IOCG_Prospectivity.gdb` | `IOCG_C_D_norm` | `IOCG_C` | `ga_baseline_consistent` | - | possible | float32 | [0, 1] | 0.4% | 226 |
| `IOCG_Prospectivity.gdb` | `IOCG_C_P_norm` | `IOCG_C` | `ga_baseline_consistent` | - | possible | float32 | [0, 1] | 0.0% | 750 |

## 4. Missing Criteria from `IOCG Assessment Criteria Table.xlsx`

- `^S1a`: ^ S1a: Calc-silicate rocks  (No units in Study region)
- `^T4`: Chlorite-sericite-carbonate alteration
- `^T5`: Carbonaceous rocks
- `^T6`: Sulfidic rocks
- `*T7`: Epithermal style silica-rich alteration; clay-rich alteration; U-bearing zones

## 5. Excel Deposit Compilation (`149917_01_1.xlsx`)

### Sheet: `Australia` (1094 rows)
- **Columns (306)**: `Deposit`, `Principal deposit environment`, `Principal deposit group`, `Principal deposit type`, `ENO`, `MINLOCNO`, `State`, `Longitude`, `Latitude`, `District`, `Element`, `Province`, `Subprovince`, `Zone`, `Precursor`, `Precursor contribution`, `Precursor age (Ma)`, `Precursorerror (Ma)`, `Precursor age type`, `Precursor age basis` ...
- **Unique `Principal deposit type` (100 shown)**: `Albitite-hosted uranium`, `Algoma-type banded iron formation`, `Alkalic porphyry copper`, `Bauxite`, `Bimodal-felsic volcanic-hosted massive sulfide`, `Bimodal-mafic volcanic-hosted massive sulfide`, `Black shale rare earth element`, `Black shale vanadium ± nickel`, `Calc-alkalic porphyry copper`, `Carbonate-hosted non-sulfide zinc-lead`, `Carbonate-replacement tin ± copper`, `Carbonatite and related rare earth elements`, `Carlin-type`, `Deep lead gold`, `Deep lead tin`, `Diamond`, `Eluvial/fluvial placer ilmenite`, `Ernest Henry-type copper-gold`, `Flake graphite`, `Fluvial placer gold`, `Fluvial placer rare earth elements`, `Fluvial placer tin`, `Fluvial placer tin ± niobium ± tantalum`, `Greisen tin-tungsten-molybdenum`, `Heavy mineral sands`, `High sulfidation gold ± copper`, `Hypogene-upgraded iron ore`, `Intermediate sulfidation silver-gold ± base metals`, `Intrusion-related copper`, `Intrusion-related gold`
- **Unique `Precursor age type` (2 shown)**: `Direct`, `Inferred`
- **Unique `Precursor radiometric age type` (3 shown)**: `Isochron`, `Isotope correlation`, `Pooled`
- **Unique `Deposit type 1` (88 shown)**: `Albitite-hosted uranium`, `Algoma-type banded iron formation`, `Alkalic porphyry copper`, `Anorthosite titanium`, `Bimodal-felsic volcanic-hosted massive sulfide`, `Bimodal-mafic volcanic-hosted massive sulfide`, `Black shale rare earth element`, `Black shale vanadium ± nickel`, `Calc-alkalic porphyry copper`, `Carbonaceous black shale`, `Carbonate-hosted non-sulfide zinc-lead`, `Carbonate-replacement tin ± copper`, `Carbonatite and related rare earth elements`, `Carlin-type`, `Deep lead tin`, `Diamond`, `Ernest Henry-type copper-gold`, `Fluvial placer rare earth elements`, `Fluvial placer tin`, `Fluvial placer tin ± niobium ± tantalum`, `Greisen tin-tungsten-molybdenum`, `Heavy mineral sands`, `High sulfidation gold ± copper`, `Intermediate sulfidation silver-gold ± base metals`, `Intrusion-related copper`, `Intrusion-related gold`, `Irish-type zinc-lead`, `Komatiite nickel-copper-PGE`, `LCT pegmatite`, `Lacustrine brine potash`
- **Unique `Age type 1` (4 shown)**: `Direct`, `Direct `, `Inferred`, `Inferred `
- **Unique `Radiometric age type 1` (16 shown)**: `Discordia`, `Discordia - lower intercept`, `Discordia - upper intercept`, `Frequency of near-concordant and concordant ages`, `Individual`, `Inverse isochron`, `Isochron`, `Model`, `Paleoisochron`, `Plateau`, `Plateau (pooled)`, `Plateau-like`, `Pooled`, `Upper intercept`, `plateau`, ` `
- **Unique `Deposit type 2` (59 shown)**: `Alkalic porphyry copper`, `Bauxite`, `Calc-alkalic porphyry copper`, `Deep lead gold`, `Deep lead tin`, `Eluvial/fluvial placer ilmenite`, `Flake graphite`, `Fluvial placer gold`, `Fluvial placer osmiridium`, `Fluvial placer rare earth elements`, `Fluvial placer tin`, `Fluvial placer tin ± niobium ± tantalum`, `Fluvial placer tungsten`, `Greisen tin-tungsten-molybdenum`, `High sulfidation gold ± copper`, `Hypogene-modified rare earth element`, `Hypogene-upgraded iron ore`, `Intrusion-related copper`, `Intrusion-related gold`, `Ionic adsorption rare-earth-elements - HREE-enriched`, `Ionic adsorption rare-earth-elements - LREE-enriched`, `Laterite nickel`, `Laterite nickel - oxide-silica type`, `Laterite nickel - smectite type`, `Lateritic PGE-nickel-copper-cobalt-scandium`, `Lateritic magnesite`, `Orogenic copper ± gold`, `Orogenic gold`, `Orogenic zinc-lead-silver-copper`, `Paleoplacer gold ± uranium`
- **Unique `Age type 2` (5 shown)**: `Direct`, `Inferred`, `Inferred `, `Maximum`, ` `
- **Unique `Radiometric age type 2` (6 shown)**: `Isochron`, `Model`, `Pb-Pb`, `Plateau`, `Pooled`, `Upper intercept - discordia`
- **Unique `Deposit type 3` (17 shown)**: `Deep lead tin`, `Ernest Henry-type copper-gold`, `Fluvial placer PGE`, `Fluvial placer gold`, `Fluvial placer osmiridium`, `Fluvial placer tin`, `Fluvial placer tin ± niobium ± tantalum`, `Orogenic copper ± gold`, `Supergene graphite`, `Supergene iron`, `Supergene/oxide copper`, `Supergene/oxide gold`, `Supergene/oxide lead ± silver`, `Supergene/oxide rare earth elements`, `Supergene/oxide tin`, `Unconformity-related rare earth elements`, `Vein-breccia pipe copper-gold`
- **Unique `Age type 3` (2 shown)**: `Direct`, `Inferred`
- **Unique `Radiometric age type 3` (4 shown)**: `Isochron`, `Lower intercept`, `Plateau`, `Pooled`

### Sheet: `References` (1861 rows)
- **Columns (1)**: `29 Metals, 2022. 2021 Annual report, 187 p.` ...
