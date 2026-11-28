# GeoMine Data Inventory

Discovered **42 rasters** (32 inputs + 10 GA outputs), **1 vector shapefile** (from `IOCG_Prospectivity.zip`), and **2 expected OGR listing notes**.

## 1. Zero-Value vs Nodata Interpretation

- In `IOCG_Input_Data.gdb`, all 32 rasters have `nodata=None` (`% nodata = 0.0%`).
- **`0` means 'no evidence / criterion absent'** (outside a fault buffer or rock unit),
  NOT missing data. `Blank_raster` (`int8`, `1` everywhere) is the footprint mask.
- In `IOCG_Prospectivity.gdb`, `nodata ≈ 3.4e38` (must be masked before any aggregation).

## 2. Vector Layers

| Source | Layer | Geom | CRS | Rows | Fields | Role |
|---|---|---|---|---|---|---|
| `IOCG_Prospectivity.zip` | `TISA_Investigation_Area` | Polygon | EPSG:4283 | 1 | `OBJECTID`, `Descriptio`, `Label`, `SHAPE_Leng`, `SHAPE_Le_1`, `SHAPE_Ar_1`, `Shape_Le_2`, `Shape_Area` | `unusable` |

### Inventory Errors (recorded, not added to `layers.yaml`)

- **`IOCG_Input_Data.gdb::OGR_vector_listing`**: Expected OGR vector listing error (D:\13.my-startups\GeoMineAI\data\raw\130587_00_1\TISA_IOCG_Prospectivity\IOCG_Input_Data.gdb: Permission denied). IOCG_Input_Data.gdb is raster-only (32 ESRI rasters, confirmed by Metadata Statement180920.docx and IOCG_Input_Data.zip); IOCG_Prospectivity.gdb's only vector layer (TISA_Investigation_Area) uses .cdf compression and is read from IOCG_Prospectivity.zip.
- **`IOCG_Prospectivity.gdb::OGR_vector_listing`**: Expected OGR vector listing error (D:\13.my-startups\GeoMineAI\data\raw\130587_00_1\TISA_IOCG_Prospectivity\IOCG_Prospectivity.gdb: Permission denied). IOCG_Input_Data.gdb is raster-only (32 ESRI rasters, confirmed by Metadata Statement180920.docx and IOCG_Input_Data.zip); IOCG_Prospectivity.gdb's only vector layer (TISA_Investigation_Area) uses .cdf compression and is read from IOCG_Prospectivity.zip.

## 3. Raster Layers & Statistics (windowed read)

| GDB | Layer | Family | Role | Dtype | Nodata | Min | Max | %Zero | Uniq(<=50) | Top-5 Values (%) |
|---|---|---|---|---|---|---|---|---|---|---|
| `IOCG_Input_Data.gdb` | `D3_norm_int` | `D3` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 0.4% | >50 | 271.0(1.52%), 290.0(1.14%), 337.0(1.03%), 221.0(0.81%), 177.0(0.76%) |
| `IOCG_Input_Data.gdb` | `P1_norm_int` | `P1` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 79.3% | 2 | 0.0(79.28%), 1000.0(20.72%) |
| `IOCG_Input_Data.gdb` | `P2a_norm_int` | `P2` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 80.8% | 2 | 0.0(80.81%), 1000.0(19.19%) |
| `IOCG_Input_Data.gdb` | `P2b_norm_int` | `P2` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 97.3% | 2 | 0.0(97.3%), 1000.0(2.7%) |
| `IOCG_Input_Data.gdb` | `S1b_norm_int` | `S1` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 99.4% | 2 | 0.0(99.38%), 1000.0(0.62%) |
| `IOCG_Input_Data.gdb` | `S2_norm_int` | `S2` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 93.2% | 2 | 0.0(93.22%), 1000.0(6.78%) |
| `IOCG_Input_Data.gdb` | `S3a_norm_int` | `S3` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 92.8% | 2 | 0.0(92.77%), 1000.0(7.23%) |
| `IOCG_Input_Data.gdb` | `S3b_norm_int` | `S3` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 93.3% | 2 | 0.0(93.28%), 1000.0(6.72%) |
| `IOCG_Input_Data.gdb` | `S4_norm_int` | `S4` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 99.6% | 2 | 0.0(99.56%), 1000.0(0.44%) |
| `IOCG_Input_Data.gdb` | `S5_norm_int` | `S5` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 98.3% | 2 | 0.0(98.3%), 1000.0(1.7%) |
| `IOCG_Input_Data.gdb` | `T1a_norm_int` | `T1` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 99.6% | 2 | 0.0(99.56%), 1000.0(0.44%) |
| `IOCG_Input_Data.gdb` | `P3_norm_int` | `P3` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 0.4% | >50 | 359.0(0.43%), 78.0(0.38%), 113.0(0.38%), 129.0(0.38%), 166.0(0.38%) |
| `IOCG_Input_Data.gdb` | `T1b1_norm_int` | `T1b` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 97.8% | 2 | 0.0(97.83%), 1000.0(2.17%) |
| `IOCG_Input_Data.gdb` | `T1b2_norm_int` | `T1b` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 99.4% | 2 | 0.0(99.44%), 1000.0(0.56%) |
| `IOCG_Input_Data.gdb` | `T1b3_norm_int` | `T1b` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 99.2% | 2 | 0.0(99.17%), 1000.0(0.83%) |
| `IOCG_Input_Data.gdb` | `T1b4_norm_int` | `T1b` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 98.3% | 2 | 0.0(98.3%), 1000.0(1.7%) |
| `IOCG_Input_Data.gdb` | `T1c1_norm_int` | `T1c` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 99.8% | 2 | 0.0(99.81%), 1000.0(0.19%) |
| `IOCG_Input_Data.gdb` | `T1c2_norm_int` | `T1c` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 99.6% | 2 | 0.0(99.64%), 1000.0(0.36%) |
| `IOCG_Input_Data.gdb` | `T1c3_norm_int` | `T1c` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 99.1% | 2 | 0.0(99.1%), 1000.0(0.9%) |
| `IOCG_Input_Data.gdb` | `T1c4_norm_int` | `T1c` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 98.1% | 2 | 0.0(98.1%), 1000.0(1.9%) |
| `IOCG_Input_Data.gdb` | `T3_norm_int` | `T3` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 98.6% | 2 | 0.0(98.57%), 1000.0(1.43%) |
| `IOCG_Input_Data.gdb` | `Blank_raster` | `footprint_mask` | `grid_template` | int8 | `None` | 1 | 1 | 0.0% | 1 | 1.0(100.0%) |
| `IOCG_Input_Data.gdb` | `D1a_norm_int` | `D1` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 96.2% | 2 | 0.0(96.15%), 1000.0(3.85%) |
| `IOCG_Input_Data.gdb` | `T2_norm_int` | `T2` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 98.7% | 2 | 0.0(98.65%), 1000.0(1.35%) |
| `IOCG_Input_Data.gdb` | `S6_norm_int` | `S6` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 31.8% | 4 | 0.0(31.76%), 333.0(24.25%), 1000.0(22.63%), 666.0(21.37%) |
| `IOCG_Input_Data.gdb` | `P4_norm_int` | `P4` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 30.7% | 4 | 0.0(30.66%), 1000.0(26.53%), 333.0(23.57%), 666.0(19.25%) |
| `IOCG_Input_Data.gdb` | `D1b_norm_int` | `D1` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 95.0% | 2 | 0.0(94.95%), 1000.0(5.05%) |
| `IOCG_Input_Data.gdb` | `D1c_norm_int` | `D1` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 90.8% | 2 | 0.0(90.78%), 1000.0(9.22%) |
| `IOCG_Input_Data.gdb` | `D2a_norm_int` | `D2` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 89.2% | 2 | 0.0(89.19%), 1000.0(10.81%) |
| `IOCG_Input_Data.gdb` | `D2b_norm_int` | `D2` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 91.3% | 2 | 0.0(91.32%), 1000.0(8.68%) |
| `IOCG_Input_Data.gdb` | `D2c_norm_int` | `D2` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 88.5% | 2 | 0.0(88.54%), 1000.0(11.46%) |
| `IOCG_Input_Data.gdb` | `D2d_norm_int` | `D2` | `feature_candidate` | int32 | `None` | 0 | 1e+03 | 94.5% | 2 | 0.0(94.53%), 1000.0(5.47%) |
| `IOCG_Prospectivity.gdb` | `IOCG_Final` | `IOCG_Final` | `ga_baseline_comprehensive` | float32 | `3.40e+38` | 0.00215 | 0.779 | 0.0% | >50 | 0.040556(0.38%), 0.052007(0.38%), 0.041437(0.38%), 0.062331(0.38%), 0.073175(0.38%) |
| `IOCG_Prospectivity.gdb` | `IOCG_C_T_norm` | `IOCG_C` | `ga_baseline_consistent` | float32 | `3.40e+38` | 0 | 1 | 91.3% | 23 | 0.0(91.32%), 0.24(2.66%), 0.2(2.1%), 0.12(1.45%), 0.16(0.68%) |
| `IOCG_Prospectivity.gdb` | `IOCG_Final_S_norm` | `IOCG_Final` | `ga_baseline_comprehensive` | float32 | `3.40e+38` | 0 | 1 | 21.6% | 46 | 0.026979(21.91%), 0.0(21.61%), 0.081019(21.24%), 0.053958(20.59%), 0.148148(2.0%) |
| `IOCG_Prospectivity.gdb` | `IOCG_Final_D_norm` | `IOCG_Final` | `ga_baseline_comprehensive` | float32 | `3.40e+38` | 0 | 1 | 0.1% | >50 | 0.017105(0.76%), 0.016086(0.65%), 0.016231(0.43%), 0.028459(0.43%), 0.015358(0.38%) |
| `IOCG_Prospectivity.gdb` | `IOCG_Final_P_norm` | `IOCG_Final` | `ga_baseline_comprehensive` | float32 | `3.40e+38` | 0 | 1 | 0.0% | >50 | 0.14145(0.39%), 0.094684(0.38%), 0.088031(0.38%), 0.115596(0.38%), 0.137838(0.38%) |
| `IOCG_Prospectivity.gdb` | `IOCG_Final_T_norm` | `IOCG_Final` | `ga_baseline_comprehensive` | float32 | `3.40e+38` | 0 | 1 | 91.0% | 41 | 0.0(90.95%), 0.24(2.65%), 0.2(2.09%), 0.12(1.44%), 0.16(0.67%) |
| `IOCG_Prospectivity.gdb` | `IOCG_C` | `IOCG_C` | `ga_baseline_consistent` | float32 | `3.40e+38` | 0.0208 | 0.774 | 0.0% | >50 | 0.260722(0.38%), 0.268979(0.38%), 0.273889(0.38%), 0.288915(0.38%), 0.302938(0.38%) |
| `IOCG_Prospectivity.gdb` | `IOCG_C_S_norm` | `IOCG_C` | `ga_baseline_consistent` | float32 | `3.40e+38` | 0 | 1 | 31.8% | 4 | 0.0(31.76%), 0.333(24.25%), 1.0(22.63%), 0.666(21.37%) |
| `IOCG_Prospectivity.gdb` | `IOCG_C_D_norm` | `IOCG_C` | `ga_baseline_consistent` | float32 | `3.40e+38` | 0 | 1 | 0.4% | >50 | 0.271(1.52%), 0.29(1.14%), 0.337(1.03%), 0.221(0.81%), 0.177(0.76%) |
| `IOCG_Prospectivity.gdb` | `IOCG_C_P_norm` | `IOCG_C` | `ga_baseline_consistent` | float32 | `3.40e+38` | 0 | 1 | 0.0% | >50 | 0.211969(0.39%), 0.141888(0.38%), 0.131917(0.38%), 0.173225(0.38%), 0.206556(0.38%) |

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
