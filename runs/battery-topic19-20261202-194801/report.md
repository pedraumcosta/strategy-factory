# §17 topic 19 battery — Carver's trend and carry as time-series books

111 vetted futures, in-sample 2000-01-01..2019-12-31; feasibility floor 0.141 (N_eff 9.87); holdout from 2020 unread.

## Claims
```json
{
 "C1_all_pass_positive": true,
 "C2_combination_adds": true,
 "C3_variations_add": true
}
```

## ewmac_16_64: **PASS**
```json
{
 "pooled": {
  "ewmac_16_64": {
   "n_days": 5217,
   "mean_bp": 1.25,
   "t": 5.58,
   "sr_ann": 1.237
  },
  "NOISE": {
   "n_days": 5217,
   "mean_bp": -0.17,
   "t": -1.98,
   "sr_ann": -0.439
  },
  "ORACLE": {
   "n_days": 5207,
   "mean_bp": 140.88,
   "t": 172.79,
   "sr_ann": 38.312
  }
 },
 "carver_form": {
  "band_10pct": {
   "sr_net": 0.654,
   "sr_gross": 1.212,
   "t_net": 2.95,
   "vol_ann": 0.1666,
   "turnover_ann": 97.28,
   "cost_ann": 0.0921,
   "exposure_mean": 7.55
  },
  "no_band": {
   "sr_net": 0.482,
   "sr_gross": 1.24,
   "t_net": 2.17,
   "vol_ann": 0.1691,
   "turnover_ann": 142.79,
   "cost_ann": 0.1273,
   "exposure_mean": 7.68
  }
 },
 "folds": [
  {
   "n_days": 1305,
   "mean_bp": 1.72,
   "t": 4.59,
   "sr_ann": 2.031,
   "factor": "ewmac_16_64",
   "fold": "1"
  },
  {
   "n_days": 1304,
   "mean_bp": 2.37,
   "t": 3.33,
   "sr_ann": 1.475,
   "factor": "ewmac_16_64",
   "fold": "2"
  },
  {
   "n_days": 1304,
   "mean_bp": 0.53,
   "t": 1.92,
   "sr_ann": 0.849,
   "factor": "ewmac_16_64",
   "fold": "3"
  },
  {
   "n_days": 1304,
   "mean_bp": 0.37,
   "t": 1.37,
   "sr_ann": 0.606,
   "factor": "ewmac_16_64",
   "fold": "4"
  },
  {
   "n_days": 5217,
   "mean_bp": 1.25,
   "t": 5.58,
   "sr_ann": 1.237,
   "factor": "ewmac_16_64",
   "fold": "pooled"
  }
 ]
}
```

## ewmac_set: **PASS**
```json
{
 "pooled": {
  "ewmac_set": {
   "n_days": 5217,
   "mean_bp": 1.34,
   "t": 6.27,
   "sr_ann": 1.388
  },
  "NOISE": {
   "n_days": 5217,
   "mean_bp": -0.17,
   "t": -1.98,
   "sr_ann": -0.439
  },
  "ORACLE": {
   "n_days": 5207,
   "mean_bp": 140.88,
   "t": 172.79,
   "sr_ann": 38.312
  }
 },
 "carver_form": {
  "band_10pct": {
   "sr_net": 0.551,
   "sr_gross": 1.361,
   "t_net": 2.49,
   "vol_ann": 0.1423,
   "turnover_ann": 159.67,
   "cost_ann": 0.1147,
   "exposure_mean": 6.66
  },
  "no_band": {
   "sr_net": 0.248,
   "sr_gross": 1.437,
   "t_net": 1.12,
   "vol_ann": 0.145,
   "turnover_ann": 250.46,
   "cost_ann": 0.1717,
   "exposure_mean": 6.83
  }
 },
 "folds": [
  {
   "n_days": 1305,
   "mean_bp": 1.73,
   "t": 4.56,
   "sr_ann": 2.019,
   "factor": "ewmac_set",
   "fold": "1"
  },
  {
   "n_days": 1304,
   "mean_bp": 2.52,
   "t": 3.76,
   "sr_ann": 1.666,
   "factor": "ewmac_set",
   "fold": "2"
  },
  {
   "n_days": 1304,
   "mean_bp": 0.63,
   "t": 2.51,
   "sr_ann": 1.114,
   "factor": "ewmac_set",
   "fold": "3"
  },
  {
   "n_days": 1304,
   "mean_bp": 0.48,
   "t": 1.76,
   "sr_ann": 0.78,
   "factor": "ewmac_set",
   "fold": "4"
  },
  {
   "n_days": 5217,
   "mean_bp": 1.34,
   "t": 6.27,
   "sr_ann": 1.388,
   "factor": "ewmac_set",
   "fold": "pooled"
  }
 ]
}
```

## carry: **PASS**
```json
{
 "pooled": {
  "carry": {
   "n_days": 5217,
   "mean_bp": 0.79,
   "t": 6.74,
   "sr_ann": 1.494
  },
  "NOISE": {
   "n_days": 5217,
   "mean_bp": -0.17,
   "t": -1.98,
   "sr_ann": -0.439
  },
  "ORACLE": {
   "n_days": 5207,
   "mean_bp": 140.88,
   "t": 172.79,
   "sr_ann": 38.312
  }
 },
 "carver_form": {
  "band_10pct": {
   "sr_net": -0.733,
   "sr_gross": 1.528,
   "t_net": -3.31,
   "vol_ann": 0.1318,
   "turnover_ann": 226.25,
   "cost_ann": 0.2879,
   "exposure_mean": 10.7
  },
  "no_band": {
   "sr_net": -1.174,
   "sr_gross": 1.569,
   "t_net": -5.3,
   "vol_ann": 0.1351,
   "turnover_ann": 324.4,
   "cost_ann": 0.3593,
   "exposure_mean": 10.96
  }
 },
 "folds": [
  {
   "n_days": 1305,
   "mean_bp": 1.45,
   "t": 5.22,
   "sr_ann": 2.314,
   "factor": "carry",
   "fold": "1"
  },
  {
   "n_days": 1304,
   "mean_bp": 0.72,
   "t": 2.43,
   "sr_ann": 1.078,
   "factor": "carry",
   "fold": "2"
  },
  {
   "n_days": 1304,
   "mean_bp": 0.59,
   "t": 5.52,
   "sr_ann": 2.444,
   "factor": "carry",
   "fold": "3"
  },
  {
   "n_days": 1304,
   "mean_bp": 0.38,
   "t": 1.88,
   "sr_ann": 0.834,
   "factor": "carry",
   "fold": "4"
  },
  {
   "n_days": 5217,
   "mean_bp": 0.79,
   "t": 6.74,
   "sr_ann": 1.494,
   "factor": "carry",
   "fold": "pooled"
  }
 ]
}
```

## trend_carry: **PASS**
```json
{
 "pooled": {
  "trend_carry": {
   "n_days": 5217,
   "mean_bp": 1.17,
   "t": 7.14,
   "sr_ann": 1.582
  },
  "NOISE": {
   "n_days": 5217,
   "mean_bp": -0.17,
   "t": -1.98,
   "sr_ann": -0.439
  },
  "ORACLE": {
   "n_days": 5207,
   "mean_bp": 140.88,
   "t": 172.79,
   "sr_ann": 38.312
  }
 },
 "carver_form": {
  "band_10pct": {
   "sr_net": 0.228,
   "sr_gross": 1.742,
   "t_net": 1.03,
   "vol_ann": 0.1363,
   "turnover_ann": 185.91,
   "cost_ann": 0.2011,
   "exposure_mean": 8.95
  },
  "no_band": {
   "sr_net": -0.19,
   "sr_gross": 1.817,
   "t_net": -0.86,
   "vol_ann": 0.1389,
   "turnover_ann": 285.25,
   "cost_ann": 0.2726,
   "exposure_mean": 9.14
  }
 },
 "folds": [
  {
   "n_days": 1305,
   "mean_bp": 1.74,
   "t": 5.27,
   "sr_ann": 2.333,
   "factor": "trend_carry",
   "fold": "1"
  },
  {
   "n_days": 1304,
   "mean_bp": 1.88,
   "t": 3.77,
   "sr_ann": 1.672,
   "factor": "trend_carry",
   "fold": "2"
  },
  {
   "n_days": 1304,
   "mean_bp": 0.66,
   "t": 4.31,
   "sr_ann": 1.911,
   "factor": "trend_carry",
   "fold": "3"
  },
  {
   "n_days": 1304,
   "mean_bp": 0.42,
   "t": 1.86,
   "sr_ann": 0.823,
   "factor": "trend_carry",
   "fold": "4"
  },
  {
   "n_days": 5217,
   "mean_bp": 1.17,
   "t": 7.14,
   "sr_ann": 1.582,
   "factor": "trend_carry",
   "fold": "pooled"
  }
 ]
}
```
