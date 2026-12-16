# SAF pre-experiment results (3 seeds x 30 calls per app)

## Correctness (return value + full client-state digest equal to local execution) and analysis overhead

| App | state MB | analysis ms | plan ms/call (mean) | exec ms/call | Full ok | FieldPrune ok | Delta ok | FieldDelta ok | Lazy ok | SAF ok | SAF-noCache ok | SAF-noRegion ok | SAF-noWriteSet ok | SAF faults |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RoiDetector | 15.9 | 2.7 | 0.10 | 11.3 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| KalmanTracker | 16.3 | 3.2 | 8.10 | 8.1 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| SensorAnomaly | 25.6 | 2.9 | 0.07 | 150.0 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| KeywordSpotter | 10.4 | 1.6 | 0.14 | 13.5 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| ARMap | 17.8 | 2.0 | 0.94 | 47.7 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| Planner | 9.0 | 4.2 | 0.04 | 8.5 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| TileEnhancer | 62.9 | 4.6 | 0.14 | 14.3 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| IntentAssistant | 42.7 | 1.8 | 2.24 | 5.9 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| OnlineLearner | 17.0 | 4.1 | 1.92 | 176.4 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| HARClassifier | 0.0 | 1.2 | 0.01 | 1.5 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |

## Motivation: how much of the shipped state is actually needed

| App | Full up MB/call | footprint MB/call (SAF-noCache) | footprint % | SAF up MB/call | SAF % of Full |
|---|---|---|---|---|---|
| RoiDetector | 15.88 | 13.461 | 84.8% | 0.783 | 4.93% |
| KalmanTracker | 16.53 | 1.751 | 10.6% | 0.397 | 2.40% |
| SensorAnomaly | 25.63 | 0.136 | 0.5% | 0.128 | 0.50% |
| KeywordSpotter | 10.35 | 10.352 | 100.0% | 0.469 | 4.53% |
| ARMap | 17.64 | 0.940 | 5.3% | 0.249 | 1.41% |
| Planner | 9.00 | 0.037 | 0.4% | 0.032 | 0.35% |
| TileEnhancer | 62.91 | 0.197 | 0.3% | 0.197 | 0.31% |
| IntentAssistant | 42.29 | 10.287 | 24.3% | 0.361 | 0.85% |
| OnlineLearner | 17.05 | 1.540 | 9.0% | 0.250 | 1.47% |
| HARClassifier | 0.04 | 0.044 | 99.9% | 0.013 | 30.19% |

## Network profile: WiFi (up 80 Mbps / down 200 Mbps / RTT 8 ms)

**Uplink MB/call**

| App | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|
| RoiDetector | 15.9 | 15.9 | 3.202 | 3.202 | 2.268 | **0.783** | +65.5% vs Lazy |
| KalmanTracker | 16.5 | 16.5 | 3.939 | 3.939 | 0.477 | **0.397** | +16.7% vs Lazy |
| SensorAnomaly | 25.6 | 25.6 | 0.981 | 0.981 | 0.132 | **0.128** | +3.1% vs Lazy |
| KeywordSpotter | 10.4 | 10.4 | 0.469 | 0.469 | 0.469 | **0.469** | +0.0% vs Delta |
| ARMap | 17.6 | 17.6 | 1.680 | 1.680 | 0.689 | **0.249** | +63.8% vs Lazy |
| Planner | 9.000 | 9.000 | 0.881 | 0.881 | 0.415 | **0.032** | +92.3% vs Lazy |
| TileEnhancer | 62.9 | 62.9 | 2.097 | 2.097 | 1.051 | **0.197** | +81.3% vs Lazy |
| IntentAssistant | 42.3 | 42.3 | 1.497 | 1.497 | 0.471 | **0.361** | +23.3% vs Lazy |
| OnlineLearner | 17.0 | 17.0 | 0.711 | 0.711 | 0.440 | **0.250** | +43.2% vs Lazy |
| HARClassifier | 0.044 | 0.044 | 0.013 | 0.013 | 0.013 | **0.013** | +0.0% vs Delta |

**Downlink MB/call**

| App | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|
| RoiDetector | 15.9 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| KalmanTracker | 16.4 | 16.4 | 0.090 | 0.090 | 0.090 | **0.090** | +0.0% vs Delta |
| SensorAnomaly | 25.6 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| KeywordSpotter | 10.4 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| ARMap | 17.5 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| Planner | 9.000 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| TileEnhancer | 62.9 | 50.3 | 2.661 | 2.661 | 2.661 | **0.786** | +70.4% vs Delta |
| IntentAssistant | 42.3 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| OnlineLearner | 17.0 | 1.200 | 1.200 | 1.200 | 1.200 | **1.200** | +0.0% vs Delta |
| HARClassifier | 0.044 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |

**Mean latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 33.9 | 2369.4 | 1670.7 | 352.3 | 352.3 | 298.7 | **101.1** | +66.2% vs Lazy |
| KalmanTracker | 24.3 | 2459.1 | 2459.2 | 429.7 | 429.7 | 906.5 | **85.7** | +80.1% vs Delta |
| SensorAnomaly | 450.1 | 3951.7 | 2823.9 | 260.1 | 260.1 | 188.3 | **171.6** | +8.9% vs Lazy |
| KeywordSpotter | 40.4 | 1553.6 | 1098.1 | 70.2 | 70.2 | 79.0 | **70.6** | -0.6% vs Delta |
| ARMap | 143.1 | 2661.4 | 1889.9 | 230.4 | 230.4 | 215.3 | **84.4** | +60.8% vs Lazy |
| Planner | 25.5 | 1348.6 | 952.5 | 108.2 | 108.2 | 67.7 | **19.9** | +70.6% vs Lazy |
| TileEnhancer | 42.8 | 9333.7 | 8780.0 | 357.4 | 357.4 | 254.2 | **77.7** | +69.4% vs Lazy |
| IntentAssistant | 17.7 | 6273.4 | 4412.5 | 169.6 | 169.6 | 709.5 | **58.2** | +65.7% vs FieldDelta |
| OnlineLearner | 529.3 | 2707.3 | 2010.4 | 311.2 | 311.2 | 326.3 | **269.0** | +13.6% vs FieldDelta |
| HARClassifier | 4.587 | 16.1 | 14.1 | 10.9 | 10.9 | 19.5 | **11.0** | -0.3% vs Delta |

**p95 latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 92.1 | 2388.8 | 1690.1 | 333.2 | 333.2 | 318.0 | **82.0** | +74.2% vs Lazy |
| KalmanTracker | 68.0 | 2473.7 | 2473.9 | 410.8 | 410.8 | 3054.9 | **186.8** | +54.5% vs Delta |
| SensorAnomaly | 630.1 | 4011.7 | 2883.9 | 253.7 | 253.7 | 255.1 | **231.7** | +8.7% vs Delta |
| KeywordSpotter | 115.7 | 1578.7 | 1123.2 | 60.5 | 60.5 | 68.5 | **60.6** | -0.1% vs Delta |
| ARMap | 429.7 | 2779.3 | 2001.4 | 290.3 | 290.3 | 301.1 | **179.6** | +38.1% vs FieldDelta |
| Planner | 87.9 | 1369.3 | 973.3 | 114.1 | 114.1 | 97.5 | **42.0** | +56.9% vs Lazy |
| TileEnhancer | 118.2 | 9358.8 | 8805.2 | 206.2 | 206.2 | 492.5 | **102.9** | +50.1% vs Delta |
| IntentAssistant | 92.2 | 6301.1 | 4440.0 | 51.1 | 51.1 | 969.7 | **62.5** | -22.2% vs FieldDelta |
| OnlineLearner | 1425.6 | 3006.1 | 2309.1 | 753.6 | 753.6 | 772.6 | **628.7** | +16.6% vs FieldDelta |
| HARClassifier | 0.997 | 14.9 | 12.9 | 9.751 | 9.751 | 17.8 | **9.784** | -0.3% vs Delta |

**Energy mJ/call**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 67.7 | 2826.0 | 2090.7 | 426.2 | 426.2 | 316.7 | **109.3** | +65.5% vs Lazy |
| KalmanTracker | 48.7 | 2937.0 | 2937.1 | 526.2 | 526.2 | 322.7 | **109.7** | +66.0% vs Lazy |
| SensorAnomaly | 900.2 | 4599.8 | 3413.0 | 176.3 | 176.3 | 69.8 | **64.7** | +7.3% vs Lazy |
| KeywordSpotter | 80.8 | 1845.0 | 1365.7 | 68.0 | 68.0 | 70.6 | **68.8** | -1.2% vs Delta |
| ARMap | 286.1 | 3144.2 | 2332.4 | 237.3 | 237.3 | 133.6 | **55.0** | +58.8% vs Lazy |
| Planner | 51.1 | 1603.4 | 1186.7 | 120.7 | 120.7 | 61.9 | **9.354** | +84.9% vs Lazy |
| TileEnhancer | 85.5 | 11180.4 | 10597.8 | 405.2 | 405.2 | 269.5 | **69.8** | +74.1% vs Lazy |
| IntentAssistant | 35.5 | 7515.5 | 5557.4 | 200.7 | 200.7 | 260.0 | **65.0** | +67.6% vs FieldDelta |
| OnlineLearner | 1058.7 | 3082.8 | 2349.4 | 204.2 | 204.2 | 181.7 | **155.2** | +14.6% vs Lazy |
| HARClassifier | 9.173 | 10.7 | 8.669 | 4.614 | 4.614 | 7.175 | **4.679** | -1.4% vs Delta |

## Network profile: 5G (up 50 Mbps / down 300 Mbps / RTT 15 ms)

**Uplink MB/call**

| App | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|
| RoiDetector | 15.9 | 15.9 | 3.202 | 3.202 | 2.268 | **0.783** | +65.5% vs Lazy |
| KalmanTracker | 16.5 | 16.5 | 3.939 | 3.939 | 0.477 | **0.397** | +16.7% vs Lazy |
| SensorAnomaly | 25.6 | 25.6 | 0.981 | 0.981 | 0.132 | **0.128** | +3.1% vs Lazy |
| KeywordSpotter | 10.4 | 10.4 | 0.469 | 0.469 | 0.469 | **0.469** | +0.0% vs Delta |
| ARMap | 17.6 | 17.6 | 1.680 | 1.680 | 0.689 | **0.249** | +63.8% vs Lazy |
| Planner | 9.000 | 9.000 | 0.881 | 0.881 | 0.415 | **0.032** | +92.3% vs Lazy |
| TileEnhancer | 62.9 | 62.9 | 2.097 | 2.097 | 1.051 | **0.197** | +81.3% vs Lazy |
| IntentAssistant | 42.3 | 42.3 | 1.497 | 1.497 | 0.471 | **0.361** | +23.3% vs Lazy |
| OnlineLearner | 17.0 | 17.0 | 0.711 | 0.711 | 0.440 | **0.250** | +43.2% vs Lazy |
| HARClassifier | 0.044 | 0.044 | 0.013 | 0.013 | 0.013 | **0.013** | +0.0% vs Delta |

**Downlink MB/call**

| App | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|
| RoiDetector | 15.9 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| KalmanTracker | 16.4 | 16.4 | 0.090 | 0.090 | 0.090 | **0.090** | +0.0% vs Delta |
| SensorAnomaly | 25.6 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| KeywordSpotter | 10.4 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| ARMap | 17.5 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| Planner | 9.000 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| TileEnhancer | 62.9 | 50.3 | 2.661 | 2.661 | 2.661 | **0.786** | +70.4% vs Delta |
| IntentAssistant | 42.3 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| OnlineLearner | 17.0 | 1.200 | 1.200 | 1.200 | 1.200 | **1.200** | +0.0% vs Delta |
| HARClassifier | 0.044 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |

**Mean latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 33.9 | 3117.5 | 2630.5 | 551.4 | 551.4 | 479.9 | **155.1** | +67.7% vs Lazy |
| KalmanTracker | 24.3 | 3238.8 | 3239.0 | 671.8 | 671.8 | 1673.1 | **115.3** | +82.8% vs Delta |
| SensorAnomaly | 450.1 | 5154.9 | 4368.9 | 326.0 | 326.0 | 217.8 | **186.3** | +14.4% vs Lazy |
| KeywordSpotter | 40.4 | 2043.7 | 1726.2 | 105.3 | 105.3 | 121.8 | **105.8** | -0.4% vs Delta |
| ARMap | 143.1 | 3492.8 | 2955.1 | 338.2 | 338.2 | 340.7 | **106.4** | +68.5% vs FieldDelta |
| Planner | 25.5 | 1775.6 | 1499.5 | 168.0 | 168.0 | 106.7 | **28.9** | +72.9% vs Lazy |
| TileEnhancer | 42.8 | 12276.7 | 11890.8 | 454.8 | 454.8 | 293.6 | **86.1** | +70.7% vs Lazy |
| IntentAssistant | 17.7 | 8254.1 | 6957.2 | 266.4 | 266.4 | 1310.5 | **86.8** | +67.4% vs FieldDelta |
| OnlineLearner | 529.3 | 3510.0 | 3024.3 | 344.8 | 344.8 | 381.6 | **275.0** | +20.3% vs FieldDelta |
| HARClassifier | 4.587 | 25.1 | 23.8 | 18.7 | 18.7 | 34.7 | **18.8** | -0.2% vs Delta |

**p95 latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 92.1 | 3136.9 | 2649.9 | 506.1 | 506.1 | 513.2 | **109.9** | +78.3% vs FieldDelta |
| KalmanTracker | 68.0 | 3253.5 | 3253.8 | 627.4 | 627.4 | 5674.0 | **277.9** | +55.7% vs Delta |
| SensorAnomaly | 630.1 | 5215.0 | 4428.9 | 268.6 | 268.6 | 284.0 | **246.6** | +8.2% vs Delta |
| KeywordSpotter | 115.7 | 2068.8 | 1751.3 | 75.2 | 75.2 | 90.2 | **75.3** | -0.1% vs Delta |
| ARMap | 429.7 | 3617.7 | 3075.3 | 376.0 | 376.0 | 417.2 | **202.3** | +46.2% vs FieldDelta |
| Planner | 87.9 | 1796.4 | 1520.3 | 157.2 | 157.2 | 141.0 | **50.7** | +64.0% vs Lazy |
| TileEnhancer | 118.2 | 12301.8 | 11916.0 | 157.3 | 157.3 | 637.5 | **111.2** | +29.3% vs Delta |
| IntentAssistant | 92.2 | 8282.1 | 6985.0 | 63.7 | 63.7 | 1809.0 | **70.3** | -10.5% vs FieldDelta |
| OnlineLearner | 1425.6 | 3808.8 | 3323.0 | 753.5 | 753.4 | 847.4 | **629.5** | +16.5% vs FieldDelta |
| HARClassifier | 0.997 | 24.0 | 22.6 | 17.5 | 17.5 | 32.5 | **17.5** | -0.2% vs Delta |

**Energy mJ/call**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 67.7 | 3807.3 | 3283.8 | 668.5 | 668.5 | 500.3 | **170.1** | +66.0% vs Lazy |
| KalmanTracker | 48.7 | 3959.8 | 3960.1 | 822.5 | 822.5 | 579.0 | **140.4** | +75.7% vs Lazy |
| SensorAnomaly | 900.2 | 6182.6 | 5337.6 | 251.9 | 251.9 | 86.1 | **76.4** | +11.3% vs Lazy |
| KeywordSpotter | 80.8 | 2485.4 | 2144.2 | 105.3 | 105.3 | 110.2 | **106.1** | -0.8% vs Delta |
| ARMap | 286.1 | 4235.3 | 3657.2 | 365.3 | 365.3 | 210.4 | **75.8** | +64.0% vs Lazy |
| Planner | 51.1 | 2160.5 | 1863.8 | 188.9 | 188.9 | 97.3 | **13.8** | +85.8% vs Lazy |
| TileEnhancer | 85.5 | 15062.2 | 14647.4 | 529.1 | 529.1 | 316.4 | **76.1** | +75.9% vs Lazy |
| IntentAssistant | 35.5 | 10125.8 | 8731.6 | 315.1 | 315.1 | 467.1 | **94.2** | +70.1% vs FieldDelta |
| OnlineLearner | 1058.7 | 4136.4 | 3614.2 | 243.7 | 243.7 | 212.2 | **160.1** | +24.5% vs Lazy |
| HARClassifier | 9.173 | 15.6 | 14.1 | 7.716 | 7.716 | 12.5 | **7.782** | -0.8% vs Delta |

## Network profile: LTE (up 10 Mbps / down 40 Mbps / RTT 45 ms)

**Uplink MB/call**

| App | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|
| RoiDetector | 15.9 | 15.9 | 3.202 | 3.202 | 2.268 | **0.783** | +65.5% vs Lazy |
| KalmanTracker | 16.5 | 16.5 | 3.939 | 3.939 | 0.477 | **0.397** | +16.7% vs Lazy |
| SensorAnomaly | 25.6 | 25.6 | 0.981 | 0.981 | 0.132 | **0.128** | +3.1% vs Lazy |
| KeywordSpotter | 10.4 | 10.4 | 0.469 | 0.469 | 0.469 | **0.469** | +0.0% vs Delta |
| ARMap | 17.6 | 17.6 | 1.680 | 1.680 | 0.689 | **0.249** | +63.8% vs Lazy |
| Planner | 9.000 | 9.000 | 0.881 | 0.881 | 0.415 | **0.032** | +92.3% vs Lazy |
| TileEnhancer | 62.9 | 62.9 | 2.097 | 2.097 | 1.051 | **0.197** | +81.3% vs Lazy |
| IntentAssistant | 42.3 | 42.3 | 1.497 | 1.497 | 0.471 | **0.361** | +23.3% vs Lazy |
| OnlineLearner | 17.0 | 17.0 | 0.711 | 0.711 | 0.440 | **0.250** | +43.2% vs Lazy |
| HARClassifier | 0.044 | 0.044 | 0.013 | 0.013 | 0.013 | **0.013** | +0.0% vs Delta |

**Downlink MB/call**

| App | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|
| RoiDetector | 15.9 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| KalmanTracker | 16.4 | 16.4 | 0.090 | 0.090 | 0.090 | **0.090** | +0.0% vs Delta |
| SensorAnomaly | 25.6 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| KeywordSpotter | 10.4 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| ARMap | 17.5 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| Planner | 9.000 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| TileEnhancer | 62.9 | 50.3 | 2.661 | 2.661 | 2.661 | **0.786** | +70.4% vs Delta |
| IntentAssistant | 42.3 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| OnlineLearner | 17.0 | 1.200 | 1.200 | 1.200 | 1.200 | **1.200** | +0.0% vs Delta |
| HARClassifier | 0.044 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |

**Mean latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 33.9 | 16062.6 | 12823.2 | 2630.8 | 2630.7 | 2124.8 | **686.5** | +67.7% vs Lazy |
| KalmanTracker | 24.3 | 16700.3 | 16701.3 | 3238.3 | 3238.3 | 5161.9 | **415.2** | +87.2% vs Delta |
| SensorAnomaly | 450.1 | 26033.2 | 20804.0 | 984.0 | 984.0 | 394.5 | **298.5** | +24.3% vs Lazy |
| KeywordSpotter | 40.4 | 10493.3 | 8381.5 | 435.4 | 435.4 | 484.9 | **435.8** | -0.1% vs Delta |
| ARMap | 143.1 | 17849.5 | 14272.5 | 1443.2 | 1443.2 | 1141.6 | **295.8** | +74.1% vs Lazy |
| Planner | 25.5 | 9125.8 | 7289.7 | 762.1 | 762.1 | 432.6 | **79.3** | +81.7% vs Lazy |
| TileEnhancer | 42.8 | 63477.5 | 60910.5 | 2288.1 | 2288.1 | 1478.1 | **378.3** | +74.4% vs Lazy |
| IntentAssistant | 17.7 | 42683.1 | 34055.5 | 1254.5 | 1254.5 | 4066.5 | **347.9** | +72.3% vs FieldDelta |
| OnlineLearner | 529.3 | 17405.0 | 14173.7 | 1037.9 | 1037.9 | 1063.7 | **673.0** | +35.2% vs FieldDelta |
| HARClassifier | 4.587 | 91.2 | 82.1 | 57.3 | 57.3 | 105.3 | **57.3** | -0.1% vs Delta |

**p95 latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 92.1 | 16082.1 | 12842.7 | 2305.7 | 2305.6 | 2270.9 | **370.5** | +83.7% vs Lazy |
| KalmanTracker | 68.0 | 16715.2 | 16716.8 | 2921.4 | 2921.4 | 17464.0 | **1209.4** | +58.6% vs Delta |
| SensorAnomaly | 630.1 | 26093.2 | 20864.0 | 382.5 | 382.5 | 472.5 | **360.8** | +5.7% vs Delta |
| KeywordSpotter | 115.7 | 10518.5 | 8406.6 | 187.1 | 187.1 | 232.2 | **187.2** | -0.0% vs Delta |
| ARMap | 429.7 | 18135.8 | 14519.2 | 1260.1 | 1260.0 | 1125.3 | **403.0** | +64.2% vs Lazy |
| Planner | 87.9 | 9146.6 | 7310.5 | 572.6 | 572.6 | 551.9 | **106.9** | +80.6% vs Lazy |
| TileEnhancer | 118.2 | 63502.6 | 60935.7 | 915.0 | 915.0 | 3114.5 | **403.5** | +55.9% vs Delta |
| IntentAssistant | 92.2 | 42740.9 | 34101.8 | 152.5 | 152.5 | 5477.4 | **109.8** | +28.0% vs FieldDelta |
| OnlineLearner | 1425.6 | 17703.8 | 14472.4 | 1086.0 | 1086.0 | 2167.6 | **1144.0** | -5.3% vs FieldDelta |
| HARClassifier | 0.997 | 90.0 | 80.9 | 55.4 | 55.4 | 100.4 | **55.4** | -0.1% vs Delta |

**Energy mJ/call**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 67.7 | 19272.2 | 15996.2 | 3239.1 | 3239.1 | 2372.8 | **805.9** | +66.0% vs Lazy |
| KalmanTracker | 48.7 | 20045.6 | 20046.8 | 3998.2 | 3998.2 | 1926.5 | **482.9** | +74.9% vs Lazy |
| SensorAnomaly | 900.2 | 31141.2 | 25853.0 | 1045.9 | 1045.9 | 219.7 | **188.1** | +14.4% vs Lazy |
| KeywordSpotter | 80.8 | 12570.5 | 10434.8 | 489.3 | 489.3 | 504.2 | **490.2** | -0.2% vs Delta |
| ARMap | 286.1 | 21392.8 | 17775.5 | 1718.2 | 1718.1 | 869.6 | **284.1** | +67.3% vs Lazy |
| Planner | 51.1 | 10929.8 | 9072.9 | 902.9 | 902.9 | 447.6 | **48.4** | +89.2% vs Lazy |
| TileEnhancer | 85.5 | 76308.4 | 73712.5 | 2677.0 | 2677.0 | 1633.2 | **378.9** | +76.8% vs Lazy |
| IntentAssistant | 35.5 | 51300.9 | 42576.0 | 1521.7 | 1521.7 | 1580.2 | **392.0** | +74.2% vs FieldDelta |
| OnlineLearner | 1058.7 | 20738.2 | 17470.4 | 1029.5 | 1029.4 | 830.1 | **577.0** | +30.5% vs Lazy |
| HARClassifier | 9.173 | 67.6 | 58.5 | 27.4 | 27.4 | 41.8 | **27.5** | -0.2% vs Delta |

## Network profile: Weak (up 3 Mbps / down 10 Mbps / RTT 80 ms)

**Uplink MB/call**

| App | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|
| RoiDetector | 15.9 | 15.9 | 3.202 | 3.202 | 2.268 | **0.783** | +65.5% vs Lazy |
| KalmanTracker | 16.5 | 16.5 | 3.939 | 3.939 | 0.477 | **0.397** | +16.7% vs Lazy |
| SensorAnomaly | 25.6 | 25.6 | 0.981 | 0.981 | 0.132 | **0.128** | +3.1% vs Lazy |
| KeywordSpotter | 10.4 | 10.4 | 0.469 | 0.469 | 0.469 | **0.469** | +0.0% vs Delta |
| ARMap | 17.6 | 17.6 | 1.680 | 1.680 | 0.689 | **0.249** | +63.8% vs Lazy |
| Planner | 9.000 | 9.000 | 0.881 | 0.881 | 0.415 | **0.032** | +92.3% vs Lazy |
| TileEnhancer | 62.9 | 62.9 | 2.097 | 2.097 | 1.051 | **0.197** | +81.3% vs Lazy |
| IntentAssistant | 42.3 | 42.3 | 1.497 | 1.497 | 0.471 | **0.361** | +23.3% vs Lazy |
| OnlineLearner | 17.0 | 17.0 | 0.711 | 0.711 | 0.440 | **0.250** | +43.2% vs Lazy |
| HARClassifier | 0.044 | 0.044 | 0.013 | 0.013 | 0.013 | **0.013** | +0.0% vs Delta |

**Downlink MB/call**

| App | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|
| RoiDetector | 15.9 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| KalmanTracker | 16.4 | 16.4 | 0.090 | 0.090 | 0.090 | **0.090** | +0.0% vs Delta |
| SensorAnomaly | 25.6 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| KeywordSpotter | 10.4 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| ARMap | 17.5 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| Planner | 9.000 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| TileEnhancer | 62.9 | 50.3 | 2.661 | 2.661 | 2.661 | **0.786** | +70.4% vs Delta |
| IntentAssistant | 42.3 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| OnlineLearner | 17.0 | 1.200 | 1.200 | 1.200 | 1.200 | **1.200** | +0.0% vs Delta |
| HARClassifier | 0.044 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |

**Mean latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 33.9 | 55266.6 | 42499.6 | 8643.0 | 8642.9 | 6584.1 | **2184.1** | +66.8% vs Lazy |
| KalmanTracker | 24.3 | 57463.5 | 57466.8 | 10679.9 | 10679.9 | 9802.2 | **1245.8** | +87.3% vs Lazy |
| SensorAnomaly | 450.1 | 89296.4 | 68687.4 | 2850.7 | 2850.7 | 749.1 | **573.1** | +23.5% vs Lazy |
| KeywordSpotter | 40.4 | 36063.5 | 27740.3 | 1345.5 | 1345.5 | 1433.5 | **1345.9** | -0.0% vs Delta |
| ARMap | 143.1 | 61326.6 | 47229.1 | 4613.9 | 4613.7 | 2847.6 | **795.9** | +72.1% vs Lazy |
| Planner | 25.5 | 31361.5 | 24125.0 | 2442.2 | 2442.1 | 1278.1 | **173.8** | +86.4% vs Lazy |
| TileEnhancer | 42.8 | 218702.6 | 208585.8 | 7834.2 | 7834.2 | 5094.9 | **1252.5** | +75.4% vs Lazy |
| IntentAssistant | 17.7 | 147042.8 | 113039.9 | 4083.9 | 4083.9 | 7809.2 | **1056.7** | +74.1% vs FieldDelta |
| OnlineLearner | 529.3 | 59489.0 | 46753.5 | 3120.1 | 3120.0 | 2829.9 | **1894.6** | +33.1% vs Lazy |
| HARClassifier | 4.587 | 235.4 | 199.7 | 117.2 | 117.2 | 202.6 | **117.3** | -0.0% vs Delta |

**p95 latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 92.1 | 55286.0 | 42519.0 | 7501.9 | 7501.8 | 7040.3 | **1086.6** | +84.6% vs Lazy |
| KalmanTracker | 68.0 | 57479.4 | 57484.5 | 9568.2 | 9568.2 | 32847.0 | **3904.2** | +59.2% vs Delta |
| SensorAnomaly | 630.1 | 89356.4 | 68747.4 | 662.4 | 662.4 | 822.4 | **639.8** | +3.4% vs Delta |
| KeywordSpotter | 115.7 | 36088.6 | 27765.4 | 461.1 | 461.1 | 541.1 | **461.2** | -0.0% vs Delta |
| ARMap | 429.7 | 62136.7 | 47865.5 | 3825.8 | 3825.6 | 2689.5 | **926.6** | +65.5% vs Lazy |
| Planner | 87.9 | 31382.3 | 24145.8 | 1727.5 | 1727.4 | 1676.1 | **225.5** | +86.5% vs Lazy |
| TileEnhancer | 118.2 | 218727.7 | 208610.9 | 3469.1 | 3469.1 | 10640.9 | **1277.6** | +63.2% vs Delta |
| IntentAssistant | 92.2 | 147245.0 | 113194.8 | 362.6 | 362.5 | 9966.2 | **177.5** | +51.0% vs FieldDelta |
| OnlineLearner | 1425.6 | 59787.8 | 47052.2 | 2116.9 | 2116.8 | 6581.0 | **2259.5** | -6.7% vs FieldDelta |
| HARClassifier | 0.997 | 234.2 | 198.5 | 113.3 | 113.3 | 193.3 | **113.4** | -0.0% vs Delta |

**Energy mJ/call**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 67.7 | 65862.0 | 53058.4 | 10721.2 | 10721.1 | 7732.6 | **2644.6** | +65.8% vs Lazy |
| KalmanTracker | 48.7 | 68499.7 | 68503.8 | 13253.4 | 13253.4 | 4202.1 | **1474.4** | +64.9% vs Lazy |
| SensorAnomaly | 900.2 | 106342.0 | 85674.0 | 3346.0 | 3346.0 | 560.8 | **498.1** | +11.2% vs Lazy |
| KeywordSpotter | 80.8 | 42947.0 | 34600.1 | 1593.7 | 1593.7 | 1620.1 | **1594.6** | -0.1% vs Delta |
| ARMap | 286.1 | 73075.8 | 58938.0 | 5648.2 | 5648.0 | 2603.1 | **875.9** | +66.4% vs Lazy |
| Planner | 51.1 | 37341.1 | 30083.9 | 2969.8 | 2969.7 | 1438.1 | **133.3** | +90.7% vs Lazy |
| TileEnhancer | 85.5 | 260869.3 | 250723.6 | 9177.3 | 9177.3 | 5698.6 | **1320.4** | +76.8% vs Lazy |
| IntentAssistant | 35.5 | 175373.4 | 141273.2 | 5025.2 | 5025.1 | 3537.9 | **1244.8** | +64.8% vs Lazy |
| OnlineLearner | 1058.7 | 70753.9 | 57981.9 | 3419.0 | 3418.9 | 2644.6 | **1890.8** | +28.5% vs Lazy |
| HARClassifier | 9.173 | 208.0 | 172.2 | 69.1 | 69.1 | 94.7 | **69.2** | -0.1% vs Delta |

## Dominance summary

SAF is best or tied-best (within 0.5%) in **191/200** (app x network x metric) cells; strictly best in 128/200.

Cells where a baseline is better by more than 0.5%:

- WiFi / lat / KeywordSpotter: best baseline Delta, SAF -0.60%
- WiFi / p95 / IntentAssistant: best baseline FieldDelta, SAF -22.16%
- WiFi / en / KeywordSpotter: best baseline Delta, SAF -1.25%
- WiFi / en / HARClassifier: best baseline Delta, SAF -1.42%
- 5G / p95 / IntentAssistant: best baseline FieldDelta, SAF -10.48%
- 5G / en / KeywordSpotter: best baseline Delta, SAF -0.81%
- 5G / en / HARClassifier: best baseline Delta, SAF -0.85%
- LTE / p95 / OnlineLearner: best baseline FieldDelta, SAF -5.34%
- Weak / p95 / OnlineLearner: best baseline FieldDelta, SAF -6.74%

## Paired statistics on per-call latency and energy (LTE): one-sided Wilcoxon signed-rank (SAF < baseline), Vargha-Delaney A12

| App | Full p / A12 | FieldPrune p / A12 | Delta p / A12 | FieldDelta p / A12 | Lazy p / A12 |
|---|---|---|---|---|---|
| RoiDetector | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 0.97 | 8.7e-17 / 0.97 | 8.7e-17 / 0.97 |
| KalmanTracker | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 |
| SensorAnomaly | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 0.53 | 8.7e-17 / 0.53 | 8.7e-17 / 0.96 |
| KeywordSpotter | 8.7e-17 / 1.00 | 1.1e-16 / 0.97 | 1.0e+00 / 0.44 | 1.0e+00 / 0.44 | 8.7e-17 / 0.97 |
| ARMap | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 |
| Planner | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 |
| TileEnhancer | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 |
| IntentAssistant | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 9.3e-17 / 0.96 | 9.3e-17 / 0.96 | 8.7e-17 / 0.97 |
| OnlineLearner | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 1.0e+00 / 0.39 | 1.0e+00 / 0.39 | 8.7e-17 / 0.83 |
| HARClassifier | 8.7e-17 / 0.98 | 1.1e-16 / 0.96 | 1.0e+00 / 0.20 | 1.0e+00 / 0.20 | 8.7e-17 / 0.98 |

## Cold start (first call) vs steady state (calls 2..N), LTE latency ms

| App | Full cold / steady | FieldPrune cold / steady | Delta cold / steady | FieldDelta cold / steady | Lazy cold / steady | SAF cold / steady |
|---|---|---|---|---|---|---|
| RoiDetector | 16067 / 16063 | 12827 / 12823 | 12827 / 2279 | 12827 / 2279 | 12215 / 1777 | 10896 / 334 |
| KalmanTracker | 16698 / 16700 | 16697 / 16701 | 13362 / 2889 | 13362 / 2889 | 21904 / 4585 | 1505 / 378 |
| SensorAnomaly | 26053 / 26032 | 20824 / 20803 | 20824 / 300 | 20824 / 300 | 530 / 390 | 324 / 298 |
| KeywordSpotter | 10578 / 10490 | 8466 / 8379 | 8466 / 158 | 8466 / 158 | 8646 / 203 | 8466 / 159 |
| ARMap | 17576 / 17859 | 14046 / 14280 | 14046 / 1009 | 14046 / 1009 | 6170 / 968 | 598 / 285 |
| Planner | 9122 / 9126 | 7286 / 7290 | 7286 / 537 | 7286 / 537 | 506 / 430 | 79 / 79 |
| TileEnhancer | 63475 / 63478 | 60908 / 60911 | 51069 / 606 | 51069 / 606 | 3154 / 1420 | 376 / 378 |
| IntentAssistant | 42619 / 42685 | 34004 / 34057 | 34004 / 125 | 34004 / 125 | 16222 / 3647 | 8326 / 73 |
| OnlineLearner | 17470 / 17403 | 14239 / 14171 | 14239 / 583 | 14239 / 583 | 4805 / 935 | 1771 / 635 |
| HARClassifier | 101 / 91 | 92 / 82 | 92 / 56 | 92 / 56 | 227 / 101 | 92 / 56 |

## Ablation (LTE): mean uplink MB / downlink MB / mean latency ms

| App | SAF | SAF-noCache | SAF-noRegion | SAF-noWriteSet |
|---|---|---|---|---|
| RoiDetector | 0.783 / 0.000 / 687 | 13.461 / 0.000 / 10879 | 3.202 / 0.000 / 2631 | 0.783 / 0.000 / 687 |
| KalmanTracker | 0.397 / 0.090 / 415 | 1.751 / 0.090 / 1504 | 0.397 / 0.090 / 409 | 0.397 / 0.090 / 414 |
| SensorAnomaly | 0.128 / 0.000 / 298 | 0.136 / 0.000 / 305 | 0.978 / 0.000 / 982 | 0.128 / 0.000 / 299 |
| KeywordSpotter | 0.469 / 0.000 / 436 | 10.352 / 0.000 / 8382 | 0.469 / 0.000 / 436 | 0.469 / 0.000 / 435 |
| ARMap | 0.249 / 0.000 / 296 | 0.940 / 0.000 / 858 | 0.967 / 0.000 / 873 | 0.249 / 0.000 / 298 |
| Planner | 0.032 / 0.000 / 79 | 0.037 / 0.000 / 83 | 0.356 / 0.000 / 341 | 0.032 / 0.000 / 79 |
| TileEnhancer | 0.197 / 0.786 / 378 | 0.197 / 0.786 / 379 | 2.097 / 50.332 / 12013 | 1.874 / 50.332 / 11834 |
| IntentAssistant | 0.361 / 0.000 / 348 | 10.287 / 0.000 / 8328 | 1.443 / 0.000 / 1220 | 0.361 / 0.000 / 347 |
| OnlineLearner | 0.250 / 1.200 / 673 | 1.540 / 1.200 / 1709 | 0.704 / 1.200 / 1039 | 0.250 / 1.200 / 671 |
| HARClassifier | 0.013 / 0.000 / 57 | 0.044 / 0.000 / 82 | 0.013 / 0.000 / 57 | 0.013 / 0.000 / 57 |

## Geometric-mean reduction of SAF vs each baseline over the 8 partial-footprint apps

| Network | Metric | Full | FieldPrune | Delta | FieldDelta | Lazy |
|---|---|---|---|---|---|---|
| WiFi | Uplink MB/call | 99.0% | 99.0% | 86.1% | 86.1% | 60.2% |
| WiFi | Downlink MB/call | 100.0% | 71.8% | 14.1% | 14.1% | 14.1% |
| WiFi | Mean latency ms | 97.4% | 96.6% | 66.4% | 66.3% | 69.8% |
| WiFi | p95 latency ms | 96.0% | 94.8% | 42.6% | 42.6% | 71.8% |
| WiFi | Energy mJ/call | 98.3% | 97.9% | 75.1% | 75.1% | 62.7% |
| 5G | Uplink MB/call | 99.0% | 99.0% | 86.1% | 86.1% | 60.2% |
| 5G | Downlink MB/call | 100.0% | 71.8% | 14.1% | 14.1% | 14.1% |
| 5G | Mean latency ms | 97.4% | 97.1% | 69.6% | 69.6% | 73.8% |
| 5G | p95 latency ms | 96.4% | 95.9% | 43.8% | 43.8% | 76.9% |
| 5G | Energy mJ/call | 98.4% | 98.2% | 77.9% | 77.9% | 67.1% |
| LTE | Uplink MB/call | 99.0% | 99.0% | 86.1% | 86.1% | 60.2% |
| LTE | Downlink MB/call | 100.0% | 71.8% | 14.1% | 14.1% | 14.1% |
| LTE | Mean latency ms | 98.5% | 98.2% | 77.6% | 77.6% | 75.5% |
| LTE | p95 latency ms | 98.3% | 98.0% | 56.6% | 56.6% | 82.7% |
| LTE | Energy mJ/call | 98.8% | 98.6% | 82.3% | 82.3% | 68.3% |
| Weak | Uplink MB/call | 99.0% | 99.0% | 86.1% | 86.1% | 60.2% |
| Weak | Downlink MB/call | 100.0% | 71.8% | 14.1% | 14.1% | 14.1% |
| Weak | Mean latency ms | 98.8% | 98.5% | 80.8% | 80.8% | 73.1% |
| Weak | p95 latency ms | 98.9% | 98.6% | 63.1% | 63.1% | 83.8% |
| Weak | Energy mJ/call | 98.9% | 98.7% | 83.5% | 83.5% | 65.7% |
