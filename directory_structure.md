## Directory structure

The jupyter notebooks are set up so that you can configure your `WORK_ROOT`, `SCRATCH_ROOT` and `PLOTTING_ROOT` in `config.py` and data will be stored in the following structure.

Your `WORK_ROOT` is where you will host your final output data. The starred directories below are those can be moved to `SCRATCH_ROOT` if data storage is an issue. However you will need to adjust the corresponding scripts to use `SCRATCH_ROOT` rather than `WORK_ROOT` and adjust the `SCRATCH_ROOT` directory structure.

The `WORK_ROOT` structure is as follows:

    WORK_ROOT/
    ├── BMR/
    │   └── masks/
    │       ├── country/
    ├── GBD23/
    │   └── RR_curves/
    ├── population/
    └── SHERPA/
        └── processed/
    └── mortality/
        ├──gridpoint_mortality/
        │   ├── pm25_constant/
        │   └── population_constant/
        ├── country/
        │   └── 1000_samples/
        └── EU/
            └── 1000_samples/

The `SCRATCH_ROOT` is used for large intermediate data. The structure is as follows:
    
    SCRATCH_ROOT/
    ├── BMR/
    ├── rr_pm25/
    └── TMREL/

 The `PLOTTING_ROOT` is used to save figures from the plotting scripts.

    PLOTTING_ROOT/
    ├── population/
    ├── bmr/
    ├── pm25/
    └── mortality/
        ├── pm25/
        └── sensitivity_test/

