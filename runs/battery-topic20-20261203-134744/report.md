# §17 topic 20 battery — the Carver book net of costs

92 cost-filtered futures (of 111), in-sample 2000-01-01..2019-12-31; feasibility floor 0.146 (N_eff 9.16); fill delay 1 day; holdout from 2020 unread.

## Claims
```json
{
 "D1_all_pass_net": true,
 "D2_combination_adds": true,
 "D3_variations_add": true,
 "D4_band_raises_net": true
}
```

## Speed limit
```json
{
 "forecast_turnover": {
  "ewmac_2_8": 46.0,
  "ewmac_4_16": 23.6,
  "ewmac_8_32": 12.4,
  "ewmac_16_64": 6.9,
  "ewmac_32_128": 4.3,
  "ewmac_64_256": 3.3,
  "carry": 1.8
 },
 "instruments_per_variation": {
  "ewmac_2_8": 64,
  "ewmac_4_16": 81,
  "ewmac_8_32": 92,
  "ewmac_16_64": 92,
  "ewmac_32_128": 92,
  "ewmac_64_256": 92,
  "carry": 92
 }
}
```

## ewmac_16_64: **PASS**
```json
{
 "n_instruments": 92,
 "pooled": {
  "ewmac_16_64": {
   "n_days": 5217,
   "mean_bp": 5.09,
   "t": 3.38,
   "sr_ann": 0.749
  },
  "ORACLE": {
   "n_days": 5217,
   "mean_bp": 432.38,
   "t": 205.95,
   "sr_ann": 45.622
  },
  "NOISE": {
   "n_days": 5217,
   "mean_bp": -0.31,
   "t": -0.5,
   "sr_ann": -0.11
  }
 },
 "book": {
  "sr_net": 0.749,
  "sr_gross": 0.935,
  "vol_ann": 0.1737,
  "turnover_ann": 94.51,
  "cost_ann": 0.0323,
  "exposure_mean": 7.2
 },
 "no_band": {
  "sr_net": 0.721,
  "sr_gross": 0.953,
  "vol_ann": 0.1763,
  "turnover_ann": 139.38,
  "cost_ann": 0.0409,
  "exposure_mean": 7.32
 },
 "folds": [
  {
   "n_days": 1305,
   "mean_bp": 8.97,
   "t": 3.18,
   "sr_ann": 1.406,
   "factor": "ewmac_16_64",
   "fold": "1"
  },
  {
   "n_days": 1304,
   "mean_bp": 7.84,
   "t": 2.17,
   "sr_ann": 0.962,
   "factor": "ewmac_16_64",
   "fold": "2"
  },
  {
   "n_days": 1304,
   "mean_bp": 4.34,
   "t": 1.49,
   "sr_ann": 0.661,
   "factor": "ewmac_16_64",
   "fold": "3"
  },
  {
   "n_days": 1304,
   "mean_bp": -0.82,
   "t": -0.32,
   "sr_ann": -0.141,
   "factor": "ewmac_16_64",
   "fold": "4"
  }
 ]
}
```

## ewmac_set: **PASS**
```json
{
 "n_instruments": 92,
 "pooled": {
  "ewmac_set": {
   "n_days": 5217,
   "mean_bp": 4.52,
   "t": 3.41,
   "sr_ann": 0.755
  },
  "ORACLE": {
   "n_days": 5217,
   "mean_bp": 432.38,
   "t": 205.95,
   "sr_ann": 45.622
  },
  "NOISE": {
   "n_days": 5217,
   "mean_bp": -0.31,
   "t": -0.5,
   "sr_ann": -0.11
  }
 },
 "book": {
  "sr_net": 0.755,
  "sr_gross": 0.99,
  "vol_ann": 0.1531,
  "turnover_ann": 127.45,
  "cost_ann": 0.0359,
  "exposure_mean": 6.84
 },
 "no_band": {
  "sr_net": 0.692,
  "sr_gross": 1.001,
  "vol_ann": 0.1565,
  "turnover_ann": 199.37,
  "cost_ann": 0.0483,
  "exposure_mean": 6.99
 },
 "folds": [
  {
   "n_days": 1305,
   "mean_bp": 8.55,
   "t": 3.3,
   "sr_ann": 1.46,
   "factor": "ewmac_set",
   "fold": "1"
  },
  {
   "n_days": 1304,
   "mean_bp": 6.31,
   "t": 2.05,
   "sr_ann": 0.909,
   "factor": "ewmac_set",
   "fold": "2"
  },
  {
   "n_days": 1304,
   "mean_bp": 3.41,
   "t": 1.39,
   "sr_ann": 0.615,
   "factor": "ewmac_set",
   "fold": "3"
  },
  {
   "n_days": 1304,
   "mean_bp": -0.21,
   "t": -0.09,
   "sr_ann": -0.038,
   "factor": "ewmac_set",
   "fold": "4"
  }
 ]
}
```

## carry: **PASS**
```json
{
 "n_instruments": 92,
 "pooled": {
  "carry": {
   "n_days": 5217,
   "mean_bp": 5.24,
   "t": 4.67,
   "sr_ann": 1.034
  },
  "ORACLE": {
   "n_days": 5217,
   "mean_bp": 432.38,
   "t": 205.95,
   "sr_ann": 45.622
  },
  "NOISE": {
   "n_days": 5217,
   "mean_bp": -0.31,
   "t": -0.5,
   "sr_ann": -0.11
  }
 },
 "book": {
  "sr_net": 1.034,
  "sr_gross": 1.257,
  "vol_ann": 0.1298,
  "turnover_ann": 39.86,
  "cost_ann": 0.029,
  "exposure_mean": 10.21
 },
 "no_band": {
  "sr_net": 1.019,
  "sr_gross": 1.299,
  "vol_ann": 0.1315,
  "turnover_ann": 76.91,
  "cost_ann": 0.0369,
  "exposure_mean": 10.4
 },
 "folds": [
  {
   "n_days": 1305,
   "mean_bp": 12.55,
   "t": 4.32,
   "sr_ann": 1.914,
   "factor": "carry",
   "fold": "1"
  },
  {
   "n_days": 1304,
   "mean_bp": 0.9,
   "t": 0.42,
   "sr_ann": 0.186,
   "factor": "carry",
   "fold": "2"
  },
  {
   "n_days": 1304,
   "mean_bp": 6.95,
   "t": 3.61,
   "sr_ann": 1.6,
   "factor": "carry",
   "fold": "3"
  },
  {
   "n_days": 1304,
   "mean_bp": 0.56,
   "t": 0.31,
   "sr_ann": 0.136,
   "factor": "carry",
   "fold": "4"
  }
 ]
}
```

## trend_carry: **PASS**
```json
{
 "n_instruments": 92,
 "pooled": {
  "trend_carry": {
   "n_days": 5217,
   "mean_bp": 6.21,
   "t": 5.02,
   "sr_ann": 1.112
  },
  "ORACLE": {
   "n_days": 5217,
   "mean_bp": 432.38,
   "t": 205.95,
   "sr_ann": 45.622
  },
  "NOISE": {
   "n_days": 5217,
   "mean_bp": -0.31,
   "t": -0.5,
   "sr_ann": -0.11
  }
 },
 "book": {
  "sr_net": 1.112,
  "sr_gross": 1.336,
  "vol_ann": 0.143,
  "turnover_ann": 75.9,
  "cost_ann": 0.032,
  "exposure_mean": 8.78
 },
 "no_band": {
  "sr_net": 1.065,
  "sr_gross": 1.358,
  "vol_ann": 0.1454,
  "turnover_ann": 135.11,
  "cost_ann": 0.0427,
  "exposure_mean": 8.93
 },
 "folds": [
  {
   "n_days": 1305,
   "mean_bp": 13.31,
   "t": 4.44,
   "sr_ann": 1.967,
   "factor": "trend_carry",
   "fold": "1"
  },
  {
   "n_days": 1304,
   "mean_bp": 4.71,
   "t": 1.86,
   "sr_ann": 0.823,
   "factor": "trend_carry",
   "fold": "2"
  },
  {
   "n_days": 1304,
   "mean_bp": 6.43,
   "t": 2.95,
   "sr_ann": 1.308,
   "factor": "trend_carry",
   "fold": "3"
  },
  {
   "n_days": 1304,
   "mean_bp": 0.39,
   "t": 0.19,
   "sr_ann": 0.083,
   "factor": "trend_carry",
   "fold": "4"
  }
 ]
}
```
