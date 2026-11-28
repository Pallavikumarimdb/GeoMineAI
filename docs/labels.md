# GeoMine Deposit Labels (`final`, 2000 m)

## 1. Filter Counts & Mapping

Included `Principal deposit type`: `['Tennant Creek-type copper-gold', 'Ernest Henry-type copper-gold']`.

| Step | Count |
|---|---|
| Total rows in `Australia` sheet | 1094 |
| Inside raster footprint | 113 |
| `Principal deposit type` filter | 28 |
| Snapped to valid `in_study_area` cells | 28 |
| Deduplicated positive grid cells | 25 |
| Sensitivity (including `Deposit type 2/3`) | 29 |

### Sensitivity Extra Deposit (29th row)

- **Mount Colin** (`140.0445`, `-20.7759`): `Principal deposit type` = `Skarn copper`, `Deposit type 2` = `Unknown`, `Deposit type 3` = `Ernest Henry-type copper-gold` (excluded by Principal-only rule).

## 2. Positives per Spatial Block & Stratified Fold (Repeat 0, seed=42)

Total valid blocks: 96; blocks with positives: 8. Folds are assigned using `get_fold_assignments(..., seed=42)` (stratified by positive count per block; uses labels for fold assignment only, never for features or fitting).

| Fold | Positive Cells |
|---:|---:|
| 0 | 10 |
| 1 | 5 |
| 2 | 5 |
| 3 | 3 |
| 4 | 2 |

| Block ID | Positive Cells |
|---|---:|
| `b_1_-21` | 1 |
| `b_1_-22` | 2 |
| `b_2_-21` | 4 |
| `b_2_-22` | 8 |
| `b_8_-22` | 1 |
| `b_8_-23` | 4 |
| `b_8_-24` | 2 |
| `b_9_-23` | 3 |

## 3. Positive Deposits (28 Deposits / 25 Unique Cells)

`Footprint Cov.` is each cell's fraction of area inside `Blank_raster` (`grid_df['footprint_coverage']`). All 28 rows—including **Starra** (`c_429_395`, `-21.6818°`), **Mount Elliott**, and **SWAN** (`c_421_396`)—lie completely inside the `Blank_raster` southern boundary (`-21.6905°`) and have `1.000` coverage.

| Deposit | Principal Type | District | Lon | Lat | Cell ID | Block ID | Footprint Cov. | Composite |
|---|---|---|---|---|---|---|---:|---|
| Warrego | Tennant Creek-type copper-gold | Tennant Creek | 133.8237 | -19.4448 | `c_290_55` | `b_1_-21` | 1.000 | No |
| Explorer 142 | Tennant Creek-type copper-gold | Tennant Creek | 133.3875 | -19.9642 | `c_319_32` | `b_1_-22` | 1.000 | No |
| Rover 1 | Tennant Creek-type copper-gold | Tennant Creek | 133.6567 | -20.0021 | `c_321_46` | `b_1_-22` | 1.000 | No |
| Gecko | Tennant Creek-type copper-gold | Tennant Creek | 134.0661 | -19.4354 | `c_290_68` | `b_2_-21` | 1.000 | No |
| Goanna | Tennant Creek-type copper-gold | Tennant Creek | 134.0774 | -19.4301 | `c_290_68` | `b_2_-21` | 1.000 | No |
| Ivanhoe | Tennant Creek-type copper-gold | Tennant Creek | 134.0588 | -19.5535 | `c_297_67` | `b_2_-21` | 1.000 | No |
| Orlando | Tennant Creek-type copper-gold | Tennant Creek | 134.0281 | -19.4387 | `c_290_66` | `b_2_-21` | 1.000 | No |
| White Devil | Tennant Creek-type copper-gold | Tennant Creek | 133.9318 | -19.4765 | `c_292_61` | `b_2_-21` | 1.000 | No |
| Argo | Tennant Creek-type copper-gold | Tennant Creek | 134.2188 | -19.6685 | `c_303_75` | `b_2_-22` | 1.000 | No |
| Chariot/Malbec West | Tennant Creek-type copper-gold | Tennant Creek | 134.0969 | -19.6540 | `c_302_69` | `b_2_-22` | 1.000 | Yes |
| Eldorado | Tennant Creek-type copper-gold | Tennant Creek | 134.2330 | -19.6971 | `c_305_76` | `b_2_-22` | 1.000 | No |
| Golden Forty | Tennant Creek-type copper-gold | Tennant Creek | 134.3192 | -19.6811 | `c_304_81` | `b_2_-22` | 1.000 | No |
| Juno | Tennant Creek-type copper-gold | Tennant Creek | 134.2407 | -19.7033 | `c_305_76` | `b_2_-22` | 1.000 | No |
| Mauretania | Tennant Creek-type copper-gold | Tennant Creek | 134.3405 | -19.5956 | `c_299_82` | `b_2_-22` | 1.000 | No |
| Peko | Tennant Creek-type copper-gold | Tennant Creek | 134.2835 | -19.6751 | `c_304_79` | `b_2_-22` | 1.000 | No |
| TC8 | Tennant Creek-type copper-gold | Tennant Creek | 134.1500 | -19.6271 | `c_301_72` | `b_2_-22` | 1.000 | No |
| West Peko | Tennant Creek-type copper-gold | Tennant Creek | 134.2666 | -19.6736 | `c_303_78` | `b_2_-22` | 1.000 | No |
| Roseby (including Belford, Blackard, Caroline, Charlie Brown, Great Southern, Ivy Ann, Lady Clayre, Legend, Little Eva, Longamundi, Scanlan and Turkey Creek) | Ernest Henry-type copper-gold | Cloncurry-Mount Isa | 140.1400 | -20.2200 | `c_346_382` | `b_8_-22` | 1.000 | Yes |
| Great Australia | Ernest Henry-type copper-gold | Cloncurry-Mount Isa | 140.5105 | -20.7206 | `c_375_400` | `b_8_-23` | 1.000 | No |
| Kalman | Ernest Henry-type copper-gold | Cloncurry-Mount Isa | 139.9670 | -21.0459 | `c_392_371` | `b_8_-23` | 1.000 | No |
| Monakoff | Ernest Henry-type copper-gold | Cloncurry-Mount Isa | 140.6885 | -20.6250 | `c_371_409` | `b_8_-23` | 1.000 | No |
| Rocklands | Ernest Henry-type copper-gold | Cloncurry-Mount Isa | 140.3630 | -20.6781 | `c_372_392` | `b_8_-23` | 1.000 | No |
| Mount Elliott (including Corbould and Corbould West) | Ernest Henry-type copper-gold | Cloncurry-Mount Isa | 140.5017 | -21.5400 | `c_421_396` | `b_8_-24` | 1.000 | Yes |
| SWAN | Ernest Henry-type copper-gold | Cloncurry-Mount Isa | 140.4900 | -21.5500 | `c_421_396` | `b_8_-24` | 1.000 | No |
| Starra (including Starra 222, Starra 244, Starra 251, Starra 257 and Starra 276) | Tennant Creek-type copper-gold | Cloncurry-Mount Isa | 140.4821 | -21.6818 | `c_429_395` | `b_8_-24` | 1.000 | Yes |
| E1 | Ernest Henry-type copper-gold | Cloncurry-Mount Isa | 140.7861 | -20.4419 | `c_361_415` | `b_9_-23` | 1.000 | No |
| Eloise | Ernest Henry-type copper-gold | Cloncurry-Mount Isa | 140.9799 | -20.9549 | `c_390_423` | `b_9_-23` | 1.000 | No |
| Ernest Henry | Ernest Henry-type copper-gold | Cloncurry-Mount Isa | 140.7016 | -20.4413 | `c_360_411` | `b_9_-23` | 1.000 | No |

## 4. Other In-Footprint Deposits (85 excluded)

| Principal Deposit Type | Count |
|---|---:|
| Phosphorite | 17 |
| Siliciclastic-carbonate shale-hosted zinc-lead | 10 |
| Albitite-hosted uranium | 10 |
| Vein/breccia copper-cobalt | 9 |
| Oolitic iron formation | 7 |
| Supergene/oxide gold | 3 |
| Black shale rare earth element | 2 |
| Black shale vanadium ± nickel | 2 |
| Mississippi Valley-type zinc-lead | 2 |
| Shale-hosted copper ± cobalt | 2 |
| Siliciclastic-mafic shale-hosted zinc-lead | 2 |
| Unconformity-related uranium | 2 |
| Supergene/oxide vanadium | 1 |
| Supergene/oxide manganese | 1 |
| Shale-hosted vein zinc-lead-silver | 1 |
| Skarn copper | 1 |
| Skarn rare earth element | 1 |
| Skarn uranium | 1 |
| Vein tin ± copper | 1 |
| Supergene/oxide tungsten | 1 |
| Orogenic gold | 1 |
| Diamond | 1 |
| Eluvial/fluvial placer ilmenite | 1 |
| Ultramafic intrusion iron-titanium-vanadium | 1 |
| Ultramafic-mafic intrusion nickel-copper-PGE | 1 |
| Replacive copper-cobalt | 1 |
| Supergene/oxide copper | 1 |
| Bimodal-felsic volcanic-hosted massive sulfide | 1 |
| Siliciclastic-felsic volcanic-hosted massive sulfide | 1 |

## 5. Iron-Oxide / IOCG Keyword Search (`Principal deposit type` / `group`)

Pattern: `iron|iocg|oxide|magnetite|hematite|tennant creek|ernest henry`

### Inside Footprint

| Principal Deposit Type | Count |
|---|---:|
| Tennant Creek-type copper-gold | 18 |
| Ernest Henry-type copper-gold | 10 |
| Oolitic iron formation | 7 |
| Supergene/oxide gold | 3 |
| Supergene/oxide vanadium | 1 |
| Supergene/oxide manganese | 1 |
| Supergene/oxide tungsten | 1 |
| Ultramafic intrusion iron-titanium-vanadium | 1 |
| Supergene/oxide copper | 1 |

### Outside Footprint

| Principal Deposit Type | Count |
|---|---:|
| Superior-type banded iron formation | 18 |
| Laterite nickel - oxide-silica type | 15 |
| Algoma-type banded iron formation | 15 |
| Supergene iron | 12 |
| Hypogene-upgraded iron ore | 10 |
| Olympic Dam-type copper-gold-uranium | 10 |
| Rapitan-type iron formation | 9 |
| Supergene/oxide copper | 8 |
| Supergene/oxide gold | 6 |
| Paleochannel iron | 5 |
| Supergene/oxide tin | 5 |
| Supergene/oxide lead ± silver | 4 |
| Supergene/oxide rare earth elements | 4 |
| Ultramafic intrusion iron-titanium-vanadium | 4 |
| Skarn iron  | 3 |
| Ernest Henry-type copper-gold | 3 |
| Oolitic iron formation | 2 |
| Tennant Creek-type copper-gold | 2 |
| Skarn iron | 1 |
| Magnetite-dominant iron oxide-apatite | 1 |
