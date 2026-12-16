# SAF pre-experiment results (3 seeds x 30 calls per app)

## Correctness (return value + full client-state digest equal to local execution) and analysis overhead

| App | state MB | analysis ms | plan ms/call (mean) | exec ms/call | Full ok | FieldPrune ok | Delta ok | FieldDelta ok | Lazy ok | SAF ok | SAF-noCache ok | SAF-noRegion ok | SAF-noWriteSet ok | SAF-noDefer ok | SAF faults |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RoiDetector | 15.9 | 2.7 | 0.18 | 10.4 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| KalmanTracker | 16.3 | 3.4 | 7.51 | 8.8 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| SensorAnomaly | 25.6 | 2.8 | 0.11 | 141.5 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| KeywordSpotter | 10.4 | 1.5 | 0.02 | 11.3 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| ARMap | 17.8 | 2.0 | 2.57 | 50.9 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| Planner | 9.0 | 4.1 | 0.04 | 10.8 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| TileEnhancer | 62.9 | 4.6 | 0.15 | 15.1 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| IntentAssistant | 42.7 | 1.8 | 1.33 | 5.4 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| OnlineLearner | 17.0 | 4.1 | 3.05 | 184.3 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |
| HARClassifier | 0.0 | 1.5 | 0.01 | 1.6 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 90/90 | 0 |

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
| TileEnhancer | 62.9 | 50.3 | 2.661 | 2.661 | 0.839 | **0.787** | +6.2% vs Lazy |
| IntentAssistant | 42.3 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| OnlineLearner | 17.0 | 1.200 | 1.200 | 1.200 | 0.040 | **0.040** | +0.0% vs Lazy |
| HARClassifier | 0.044 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |

**Mean latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 31.3 | 2368.6 | 1669.9 | 351.4 | 351.4 | 297.9 | **100.5** | +66.3% vs Lazy |
| KalmanTracker | 26.3 | 2459.8 | 2459.9 | 430.4 | 430.4 | 907.1 | **84.6** | +80.3% vs Delta |
| SensorAnomaly | 424.6 | 3943.2 | 2815.4 | 251.6 | 251.6 | 179.8 | **163.2** | +9.3% vs Lazy |
| KeywordSpotter | 33.9 | 1551.4 | 1095.9 | 68.1 | 68.1 | 76.9 | **68.1** | -0.1% vs Delta |
| ARMap | 152.7 | 2664.6 | 1893.1 | 233.6 | 233.6 | 218.5 | **92.5** | +57.7% vs Lazy |
| Planner | 32.5 | 1350.9 | 954.9 | 110.5 | 110.5 | 70.0 | **22.3** | +68.2% vs Lazy |
| TileEnhancer | 45.4 | 9334.5 | 8780.9 | 358.3 | 358.3 | 174.9 | **78.7** | +55.0% vs Lazy |
| IntentAssistant | 16.1 | 6272.8 | 4412.0 | 169.0 | 169.0 | 708.9 | **54.9** | +67.5% vs FieldDelta |
| OnlineLearner | 552.9 | 2715.2 | 2018.2 | 319.0 | 319.0 | 283.1 | **229.2** | +19.0% vs Lazy |
| HARClassifier | 4.781 | 16.1 | 14.2 | 11.0 | 11.0 | 19.5 | **11.0** | -0.3% vs Delta |

**p95 latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 69.1 | 2381.2 | 1682.5 | 322.1 | 322.1 | 315.7 | **70.7** | +77.6% vs Lazy |
| KalmanTracker | 71.9 | 2475.0 | 2475.1 | 402.4 | 402.4 | 3055.2 | **179.9** | +55.3% vs Delta |
| SensorAnomaly | 635.8 | 4013.6 | 2885.8 | 245.1 | 245.1 | 252.4 | **235.1** | +4.1% vs Delta |
| KeywordSpotter | 104.2 | 1574.8 | 1119.3 | 56.0 | 56.0 | 64.0 | **56.1** | -0.1% vs Delta |
| ARMap | 418.8 | 2774.6 | 1996.7 | 293.4 | 293.4 | 304.9 | **189.7** | +35.3% vs FieldDelta |
| Planner | 108.3 | 1376.2 | 980.1 | 115.0 | 115.0 | 106.9 | **49.2** | +54.0% vs Lazy |
| TileEnhancer | 104.3 | 9354.2 | 8800.5 | 223.7 | 223.7 | 371.9 | **67.3** | +69.9% vs Delta |
| IntentAssistant | 40.9 | 6282.3 | 4419.2 | 42.6 | 42.6 | 977.9 | **37.5** | +12.1% vs FieldDelta |
| OnlineLearner | 1468.6 | 3020.4 | 2323.5 | 646.8 | 646.8 | 597.9 | **525.7** | +12.1% vs Lazy |
| HARClassifier | 0.926 | 14.9 | 12.9 | 11.4 | 11.4 | 28.2 | **11.5** | -0.3% vs Delta |

**Energy mJ/call**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 62.6 | 2825.7 | 2090.5 | 426.0 | 426.0 | 316.4 | **109.5** | +65.4% vs Lazy |
| KalmanTracker | 52.6 | 2937.2 | 2937.3 | 526.4 | 526.4 | 322.9 | **106.4** | +67.0% vs Lazy |
| SensorAnomaly | 849.1 | 4597.3 | 3410.5 | 173.7 | 173.7 | 67.2 | **62.3** | +7.2% vs Lazy |
| KeywordSpotter | 67.9 | 1844.3 | 1365.0 | 67.3 | 67.3 | 70.0 | **67.5** | -0.2% vs Delta |
| ARMap | 305.3 | 3145.2 | 2333.3 | 238.2 | 238.2 | 134.5 | **65.8** | +51.1% vs Lazy |
| Planner | 65.0 | 1604.1 | 1187.4 | 121.4 | 121.4 | 62.6 | **10.1** | +83.9% vs Lazy |
| TileEnhancer | 90.8 | 11180.6 | 10598.0 | 405.5 | 405.5 | 185.4 | **70.1** | +62.2% vs Lazy |
| IntentAssistant | 32.1 | 7515.4 | 5557.3 | 200.6 | 200.6 | 259.8 | **59.4** | +70.4% vs FieldDelta |
| OnlineLearner | 1105.8 | 3085.2 | 2351.8 | 206.6 | 206.6 | 130.3 | **110.7** | +15.1% vs Lazy |
| HARClassifier | 9.563 | 10.7 | 8.688 | 4.633 | 4.633 | 7.194 | **4.696** | -1.4% vs Delta |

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
| TileEnhancer | 62.9 | 50.3 | 2.661 | 2.661 | 0.839 | **0.787** | +6.2% vs Lazy |
| IntentAssistant | 42.3 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| OnlineLearner | 17.0 | 1.200 | 1.200 | 1.200 | 0.040 | **0.040** | +0.0% vs Lazy |
| HARClassifier | 0.044 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |

**Mean latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 31.3 | 3116.6 | 2629.6 | 550.6 | 550.6 | 479.1 | **154.5** | +67.8% vs Lazy |
| KalmanTracker | 26.3 | 3239.5 | 3239.7 | 672.5 | 672.5 | 1673.7 | **114.2** | +83.0% vs Delta |
| SensorAnomaly | 424.6 | 5146.4 | 4360.3 | 317.4 | 317.4 | 209.2 | **177.9** | +15.0% vs Lazy |
| KeywordSpotter | 33.9 | 2041.5 | 1724.0 | 103.2 | 103.2 | 119.7 | **103.3** | -0.1% vs Delta |
| ARMap | 152.7 | 3496.0 | 2958.3 | 341.4 | 341.4 | 343.9 | **114.5** | +66.5% vs FieldDelta |
| Planner | 32.5 | 1777.9 | 1501.9 | 170.4 | 170.4 | 109.0 | **31.2** | +71.4% vs Lazy |
| TileEnhancer | 45.4 | 12277.6 | 11891.7 | 455.7 | 455.7 | 238.7 | **87.0** | +63.6% vs Lazy |
| IntentAssistant | 16.1 | 8253.6 | 6956.6 | 265.9 | 265.9 | 1309.9 | **83.5** | +68.6% vs FieldDelta |
| OnlineLearner | 552.9 | 3517.9 | 3032.1 | 352.7 | 352.7 | 353.9 | **250.7** | +28.9% vs FieldDelta |
| HARClassifier | 4.781 | 25.2 | 23.9 | 18.8 | 18.8 | 34.8 | **18.8** | -0.2% vs Delta |

**p95 latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 69.1 | 3129.2 | 2642.3 | 495.0 | 495.0 | 510.1 | **98.5** | +80.1% vs FieldDelta |
| KalmanTracker | 71.9 | 3254.7 | 3254.9 | 618.9 | 618.9 | 5674.3 | **269.4** | +56.5% vs Delta |
| SensorAnomaly | 635.8 | 5216.8 | 4430.8 | 260.0 | 260.0 | 281.2 | **250.0** | +3.8% vs Delta |
| KeywordSpotter | 104.2 | 2064.9 | 1747.5 | 70.7 | 70.7 | 85.7 | **70.8** | -0.1% vs Delta |
| ARMap | 418.8 | 3612.8 | 3070.6 | 380.2 | 380.2 | 423.2 | **210.8** | +44.6% vs FieldDelta |
| Planner | 108.3 | 1803.2 | 1527.1 | 158.1 | 158.1 | 152.5 | **59.1** | +61.3% vs Lazy |
| TileEnhancer | 104.3 | 12297.2 | 11911.3 | 174.7 | 174.7 | 588.3 | **86.1** | +50.7% vs Delta |
| IntentAssistant | 40.9 | 8264.8 | 6966.3 | 55.2 | 55.1 | 1817.2 | **45.5** | +17.5% vs FieldDelta |
| OnlineLearner | 1468.6 | 3823.1 | 3337.4 | 646.7 | 646.7 | 684.8 | **543.2** | +16.0% vs FieldDelta |
| HARClassifier | 0.926 | 23.9 | 22.6 | 20.2 | 20.2 | 46.8 | **20.2** | -0.2% vs Delta |

**Energy mJ/call**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 62.6 | 3807.0 | 3283.5 | 668.2 | 668.2 | 500.0 | **170.3** | +65.9% vs Lazy |
| KalmanTracker | 52.6 | 3960.0 | 3960.3 | 822.7 | 822.7 | 579.2 | **137.1** | +76.3% vs Lazy |
| SensorAnomaly | 849.1 | 6180.1 | 5335.0 | 249.4 | 249.4 | 83.6 | **74.1** | +11.4% vs Lazy |
| KeywordSpotter | 67.9 | 2484.8 | 2143.5 | 104.6 | 104.6 | 109.6 | **104.8** | -0.1% vs Delta |
| ARMap | 305.3 | 4236.2 | 3658.2 | 366.3 | 366.3 | 211.4 | **86.6** | +59.0% vs Lazy |
| Planner | 65.0 | 2161.2 | 1864.5 | 189.6 | 189.6 | 98.0 | **14.6** | +85.1% vs Lazy |
| TileEnhancer | 90.8 | 15062.5 | 14647.7 | 529.4 | 529.4 | 256.6 | **76.4** | +70.2% vs Lazy |
| IntentAssistant | 32.1 | 10125.7 | 8731.4 | 314.9 | 314.9 | 466.9 | **88.6** | +71.9% vs FieldDelta |
| OnlineLearner | 1105.8 | 4138.8 | 3616.6 | 246.0 | 246.0 | 176.3 | **131.0** | +25.7% vs Lazy |
| HARClassifier | 9.563 | 15.6 | 14.1 | 7.736 | 7.736 | 12.5 | **7.798** | -0.8% vs Delta |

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
| TileEnhancer | 62.9 | 50.3 | 2.661 | 2.661 | 0.839 | **0.787** | +6.2% vs Lazy |
| IntentAssistant | 42.3 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| OnlineLearner | 17.0 | 1.200 | 1.200 | 1.200 | 0.040 | **0.040** | +0.0% vs Lazy |
| HARClassifier | 0.044 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |

**Mean latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 31.3 | 16061.8 | 12822.4 | 2629.9 | 2629.9 | 2124.0 | **685.9** | +67.7% vs Lazy |
| KalmanTracker | 26.3 | 16700.9 | 16701.9 | 3239.0 | 3239.0 | 5162.6 | **414.1** | +87.2% vs Delta |
| SensorAnomaly | 424.6 | 26024.6 | 20795.5 | 975.4 | 975.4 | 386.0 | **290.0** | +24.9% vs Lazy |
| KeywordSpotter | 33.9 | 10491.2 | 8379.4 | 433.2 | 433.2 | 482.7 | **433.3** | -0.0% vs Delta |
| ARMap | 152.7 | 17852.7 | 14275.7 | 1446.4 | 1446.4 | 1144.8 | **303.9** | +73.5% vs Lazy |
| Planner | 32.5 | 9128.1 | 7292.0 | 764.4 | 764.4 | 434.9 | **81.6** | +81.2% vs Lazy |
| TileEnhancer | 45.4 | 63478.4 | 60911.4 | 2289.0 | 2289.0 | 1107.4 | **379.2** | +65.8% vs Lazy |
| IntentAssistant | 16.1 | 42682.6 | 34055.0 | 1253.9 | 1253.9 | 4065.9 | **344.6** | +72.5% vs FieldDelta |
| OnlineLearner | 552.9 | 17412.9 | 14181.5 | 1045.7 | 1045.7 | 834.9 | **447.6** | +46.4% vs Lazy |
| HARClassifier | 4.781 | 91.2 | 82.2 | 57.3 | 57.3 | 105.3 | **57.4** | -0.1% vs Delta |

**p95 latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 69.1 | 16074.4 | 12835.0 | 2294.6 | 2294.6 | 2271.4 | **365.3** | +83.9% vs Lazy |
| KalmanTracker | 71.9 | 16716.5 | 16718.2 | 2912.9 | 2912.9 | 17464.3 | **1208.4** | +58.5% vs Delta |
| SensorAnomaly | 635.8 | 26095.1 | 20865.9 | 373.9 | 373.9 | 459.2 | **362.9** | +3.0% vs Delta |
| KeywordSpotter | 104.2 | 10514.6 | 8402.8 | 182.7 | 182.7 | 227.7 | **182.7** | -0.0% vs Delta |
| ARMap | 418.8 | 18140.9 | 14519.7 | 1266.0 | 1266.0 | 1120.0 | **440.8** | +60.6% vs Lazy |
| Planner | 108.3 | 9153.4 | 7317.3 | 573.5 | 573.5 | 564.3 | **116.8** | +79.3% vs Lazy |
| TileEnhancer | 104.3 | 63498.0 | 60931.1 | 932.4 | 932.4 | 2725.0 | **242.1** | +74.0% vs Delta |
| IntentAssistant | 40.9 | 42740.8 | 34101.2 | 143.3 | 143.3 | 5485.6 | **88.0** | +38.6% vs FieldDelta |
| OnlineLearner | 1468.6 | 17718.2 | 14486.8 | 979.2 | 979.2 | 1899.1 | **818.0** | +16.5% vs FieldDelta |
| HARClassifier | 0.926 | 89.9 | 80.9 | 69.3 | 69.3 | 114.7 | **69.4** | -0.0% vs Delta |

**Energy mJ/call**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 62.6 | 19271.9 | 15996.0 | 3238.9 | 3238.9 | 2372.5 | **806.1** | +66.0% vs Lazy |
| KalmanTracker | 52.6 | 20045.7 | 20047.0 | 3998.4 | 3998.4 | 1926.7 | **479.5** | +75.1% vs Lazy |
| SensorAnomaly | 849.1 | 31138.6 | 25850.5 | 1043.4 | 1043.4 | 217.1 | **185.7** | +14.4% vs Lazy |
| KeywordSpotter | 67.9 | 12569.8 | 10434.2 | 488.7 | 488.7 | 503.5 | **488.8** | -0.0% vs Delta |
| ARMap | 305.3 | 21393.8 | 17776.4 | 1719.1 | 1719.1 | 870.5 | **294.9** | +66.1% vs Lazy |
| Planner | 65.0 | 10930.5 | 9073.6 | 903.6 | 903.6 | 448.3 | **49.1** | +89.1% vs Lazy |
| TileEnhancer | 90.8 | 76308.7 | 73712.8 | 2677.3 | 2677.3 | 1257.7 | **379.2** | +69.9% vs Lazy |
| IntentAssistant | 32.1 | 51300.7 | 42575.9 | 1521.5 | 1521.5 | 1580.0 | **386.3** | +74.6% vs FieldDelta |
| OnlineLearner | 1105.8 | 20740.6 | 17472.8 | 1031.8 | 1031.8 | 593.1 | **346.8** | +41.5% vs Lazy |
| HARClassifier | 9.563 | 67.7 | 58.5 | 27.4 | 27.4 | 41.8 | **27.5** | -0.2% vs Delta |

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
| TileEnhancer | 62.9 | 50.3 | 2.661 | 2.661 | 0.839 | **0.787** | +6.2% vs Lazy |
| IntentAssistant | 42.3 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |
| OnlineLearner | 17.0 | 1.200 | 1.200 | 1.200 | 0.040 | **0.040** | +0.0% vs Lazy |
| HARClassifier | 0.044 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** | +0.0% vs Delta |

**Mean latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 31.3 | 55265.8 | 42498.7 | 8642.1 | 8642.1 | 6583.3 | **2183.4** | +66.8% vs Lazy |
| KalmanTracker | 26.3 | 57464.2 | 57467.4 | 10680.6 | 10680.6 | 9802.8 | **1244.7** | +87.3% vs Lazy |
| SensorAnomaly | 424.6 | 89287.9 | 68678.9 | 2842.2 | 2842.2 | 740.5 | **564.7** | +23.7% vs Lazy |
| KeywordSpotter | 33.9 | 36061.3 | 27738.2 | 1343.4 | 1343.4 | 1431.4 | **1343.4** | -0.0% vs Delta |
| ARMap | 152.7 | 61329.8 | 47232.3 | 4617.1 | 4616.9 | 2850.8 | **804.0** | +71.8% vs Lazy |
| Planner | 32.5 | 31363.8 | 24127.3 | 2444.5 | 2444.4 | 1280.4 | **176.1** | +86.2% vs Lazy |
| TileEnhancer | 45.4 | 218703.5 | 208586.7 | 7835.1 | 7835.1 | 3631.2 | **1253.5** | +65.5% vs Lazy |
| IntentAssistant | 16.1 | 147042.2 | 113039.4 | 4083.4 | 4083.3 | 7808.6 | **1053.4** | +74.2% vs FieldDelta |
| OnlineLearner | 552.9 | 59496.9 | 46761.4 | 3128.0 | 3127.9 | 1905.0 | **973.1** | +48.9% vs Lazy |
| HARClassifier | 4.781 | 235.4 | 199.8 | 117.3 | 117.3 | 202.6 | **117.3** | -0.0% vs Delta |

**p95 latency ms**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 69.1 | 55278.4 | 42511.4 | 7490.8 | 7490.7 | 7040.7 | **1092.8** | +84.5% vs Lazy |
| KalmanTracker | 71.9 | 57481.0 | 57486.6 | 9559.8 | 9559.8 | 32847.2 | **3903.2** | +59.2% vs Delta |
| SensorAnomaly | 635.8 | 89358.3 | 68749.3 | 653.9 | 653.9 | 813.9 | **637.1** | +2.6% vs Delta |
| KeywordSpotter | 104.2 | 36084.7 | 27761.6 | 456.6 | 456.6 | 536.6 | **456.7** | -0.0% vs Delta |
| ARMap | 418.8 | 62133.2 | 47868.7 | 3814.6 | 3814.4 | 2705.3 | **933.3** | +65.5% vs Lazy |
| Planner | 108.3 | 31389.1 | 24152.6 | 1732.6 | 1732.5 | 1683.7 | **237.6** | +85.9% vs Lazy |
| TileEnhancer | 104.3 | 218723.1 | 208606.3 | 3486.5 | 3486.5 | 8747.1 | **644.3** | +81.5% vs Delta |
| IntentAssistant | 40.9 | 147245.4 | 113195.2 | 348.8 | 348.7 | 9974.5 | **167.3** | +52.0% vs FieldDelta |
| OnlineLearner | 1468.6 | 59802.1 | 47066.6 | 2010.1 | 2010.0 | 5651.9 | **1531.7** | +23.8% vs FieldDelta |
| HARClassifier | 0.926 | 234.2 | 198.5 | 127.7 | 127.7 | 207.7 | **127.7** | -0.0% vs Delta |

**Energy mJ/call**

| App | Local | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | SAF vs best baseline |
|---|---|---|---|---|---|---|---|---|
| RoiDetector | 62.6 | 65861.7 | 53058.2 | 10720.9 | 10720.8 | 7732.3 | **2644.8** | +65.8% vs Lazy |
| KalmanTracker | 52.6 | 68499.9 | 68504.0 | 13253.6 | 13253.6 | 4202.3 | **1471.1** | +65.0% vs Lazy |
| SensorAnomaly | 849.1 | 106339.4 | 85671.4 | 3343.5 | 3343.5 | 558.3 | **495.8** | +11.2% vs Lazy |
| KeywordSpotter | 67.9 | 42946.4 | 34599.4 | 1593.1 | 1593.1 | 1619.5 | **1593.2** | -0.0% vs Delta |
| ARMap | 305.3 | 73076.8 | 58938.9 | 5649.2 | 5649.0 | 2604.1 | **886.7** | +65.9% vs Lazy |
| Planner | 65.0 | 37341.8 | 30084.6 | 2970.5 | 2970.4 | 1438.8 | **134.0** | +90.7% vs Lazy |
| TileEnhancer | 90.8 | 260869.6 | 250723.8 | 9177.5 | 9177.5 | 4230.1 | **1320.8** | +68.8% vs Lazy |
| IntentAssistant | 32.1 | 175373.3 | 141273.1 | 5025.0 | 5024.9 | 3537.8 | **1239.1** | +65.0% vs Lazy |
| OnlineLearner | 1105.8 | 70756.2 | 57984.3 | 3421.3 | 3421.2 | 1711.6 | **964.5** | +43.6% vs Lazy |
| HARClassifier | 9.563 | 208.0 | 172.3 | 69.1 | 69.1 | 94.7 | **69.2** | -0.1% vs Delta |

## Dominance summary

SAF is best or tied-best (within 0.5%) in **198/200** (app x network x metric) cells; strictly best in 132/200.

Cells where a baseline is better by more than 0.5%:

- WiFi / en / HARClassifier: best baseline Delta, SAF -1.35%
- 5G / en / HARClassifier: best baseline Delta, SAF -0.81%

## Paired statistics on per-call latency and energy (LTE): one-sided Wilcoxon signed-rank (SAF < baseline), Vargha-Delaney A12

| App | Full p / A12 | FieldPrune p / A12 | Delta p / A12 | FieldDelta p / A12 | Lazy p / A12 |
|---|---|---|---|---|---|
| RoiDetector | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 0.97 | 8.7e-17 / 0.97 | 8.7e-17 / 0.97 |
| KalmanTracker | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 |
| SensorAnomaly | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 1.5e-15 / 0.54 | 1.5e-15 / 0.54 | 8.7e-17 / 0.95 |
| KeywordSpotter | 8.7e-17 / 1.00 | 1.1e-16 / 0.97 | 1.0e+00 / 0.46 | 1.0e+00 / 0.46 | 8.7e-17 / 0.97 |
| ARMap | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 |
| Planner | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 |
| TileEnhancer | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 3.0e-13 / 0.97 | 3.0e-13 / 0.97 | 1.2e-02 / 0.39 |
| IntentAssistant | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 8.7e-17 / 0.97 | 8.7e-17 / 0.97 | 8.7e-17 / 0.97 |
| OnlineLearner | 8.7e-17 / 1.00 | 8.7e-17 / 1.00 | 1.1e-16 / 0.77 | 1.1e-16 / 0.77 | 8.7e-17 / 0.82 |
| HARClassifier | 8.7e-17 / 0.99 | 1.1e-16 / 0.95 | 1.0e+00 / 0.13 | 1.0e+00 / 0.13 | 8.7e-17 / 0.99 |

## Cold start (first call) vs steady state (calls 2..N), LTE latency ms

| App | Full cold / steady | FieldPrune cold / steady | Delta cold / steady | FieldDelta cold / steady | Lazy cold / steady | SAF cold / steady |
|---|---|---|---|---|---|---|
| RoiDetector | 16069 / 16062 | 12829 / 12822 | 12829 / 2278 | 12829 / 2278 | 12217 / 1776 | 10898 / 334 |
| KalmanTracker | 16704 / 16701 | 16703 / 16702 | 13368 / 2890 | 13368 / 2890 | 21910 / 4585 | 1503 / 377 |
| SensorAnomaly | 26031 / 26024 | 20802 / 20795 | 20802 / 292 | 20802 / 292 | 508 / 382 | 303 / 290 |
| KeywordSpotter | 10572 / 10488 | 8460 / 8377 | 8460 / 156 | 8460 / 156 | 8640 / 201 | 8460 / 157 |
| ARMap | 17619 / 17861 | 14090 / 14282 | 14090 / 1010 | 14090 / 1010 | 6214 / 970 | 642 / 292 |
| Planner | 9134 / 9128 | 7298 / 7292 | 7298 / 539 | 7298 / 539 | 518 / 432 | 91 / 81 |
| TileEnhancer | 63475 / 63478 | 60908 / 60912 | 51069 / 607 | 51069 / 607 | 2725 / 1052 | 216 / 385 |
| IntentAssistant | 42627 / 42684 | 34012 / 34056 | 34012 / 124 | 34012 / 124 | 16230 / 3646 | 8334 / 69 |
| OnlineLearner | 17364 / 17415 | 14132 / 14183 | 14132 / 594 | 14132 / 594 | 4454 / 710 | 1420 / 414 |
| HARClassifier | 90 / 91 | 81 / 82 | 81 / 57 | 81 / 57 | 216 / 102 | 81 / 57 |

## Ablation (LTE): mean uplink MB / downlink MB / mean latency ms

| App | SAF | SAF-noCache | SAF-noRegion | SAF-noWriteSet | SAF-noDefer |
|---|---|---|---|---|---|
| RoiDetector | 0.783 / 0.000 / 686 | 13.461 / 0.000 / 10879 | 3.202 / 0.000 / 2630 | 0.783 / 0.000 / 686 | 0.783 / 0.000 / 686 |
| KalmanTracker | 0.397 / 0.090 / 414 | 1.751 / 0.090 / 1501 | 0.397 / 0.090 / 412 | 0.397 / 0.090 / 411 | 0.397 / 0.090 / 411 |
| SensorAnomaly | 0.128 / 0.000 / 290 | 0.136 / 0.000 / 296 | 0.978 / 0.000 / 973 | 0.128 / 0.000 / 290 | 0.128 / 0.000 / 290 |
| KeywordSpotter | 0.469 / 0.000 / 433 | 10.352 / 0.000 / 8379 | 0.469 / 0.000 / 433 | 0.469 / 0.000 / 434 | 0.469 / 0.000 / 433 |
| ARMap | 0.249 / 0.000 / 304 | 0.940 / 0.000 / 855 | 0.967 / 0.000 / 878 | 0.249 / 0.000 / 301 | 0.249 / 0.000 / 300 |
| Planner | 0.032 / 0.000 / 82 | 0.037 / 0.000 / 85 | 0.356 / 0.000 / 342 | 0.032 / 0.000 / 82 | 0.032 / 0.000 / 82 |
| TileEnhancer | 0.197 / 0.787 / 379 | 0.197 / 0.786 / 379 | 2.097 / 1.678 / 2089 | 1.874 / 1.678 / 1910 | 0.197 / 0.786 / 379 |
| IntentAssistant | 0.361 / 0.000 / 345 | 10.287 / 0.000 / 8325 | 1.443 / 0.000 / 1217 | 0.361 / 0.000 / 347 | 0.361 / 0.000 / 345 |
| OnlineLearner | 0.250 / 0.040 / 448 | 1.540 / 1.200 / 1725 | 0.704 / 0.040 / 813 | 0.250 / 0.040 / 445 | 0.250 / 1.200 / 681 |
| HARClassifier | 0.013 / 0.000 / 57 | 0.044 / 0.000 / 82 | 0.013 / 0.000 / 57 | 0.013 / 0.000 / 57 | 0.013 / 0.000 / 57 |

## Geometric-mean reduction of SAF vs each baseline over the 8 partial-footprint apps

| Network | Metric | Full | FieldPrune | Delta | FieldDelta | Lazy |
|---|---|---|---|---|---|---|
| WiFi | Uplink MB/call | 99.0% | 99.0% | 86.1% | 86.1% | 60.2% |
| WiFi | Downlink MB/call | 100.0% | 81.6% | 43.9% | 43.9% | 0.8% |
| WiFi | Mean latency ms | 97.4% | 96.6% | 66.8% | 66.8% | 68.1% |
| WiFi | p95 latency ms | 96.5% | 95.5% | 47.7% | 47.7% | 73.9% |
| WiFi | Energy mJ/call | 98.4% | 98.0% | 75.8% | 75.8% | 60.4% |
| 5G | Uplink MB/call | 99.0% | 99.0% | 86.1% | 86.1% | 60.2% |
| 5G | Downlink MB/call | 100.0% | 81.6% | 43.9% | 43.9% | 0.8% |
| 5G | Mean latency ms | 97.5% | 97.1% | 69.8% | 69.8% | 72.9% |
| 5G | p95 latency ms | 96.7% | 96.3% | 47.4% | 47.4% | 78.5% |
| 5G | Energy mJ/call | 98.4% | 98.2% | 78.3% | 78.3% | 65.9% |
| LTE | Uplink MB/call | 99.0% | 99.0% | 86.1% | 86.1% | 60.2% |
| LTE | Downlink MB/call | 100.0% | 81.6% | 43.9% | 43.9% | 0.8% |
| LTE | Mean latency ms | 98.5% | 98.3% | 78.6% | 78.6% | 75.0% |
| LTE | p95 latency ms | 98.5% | 98.2% | 60.4% | 60.4% | 84.0% |
| LTE | Energy mJ/call | 98.9% | 98.7% | 83.3% | 83.3% | 67.8% |
| Weak | Uplink MB/call | 99.0% | 99.0% | 86.1% | 86.1% | 60.2% |
| Weak | Downlink MB/call | 100.0% | 81.6% | 43.9% | 43.9% | 0.8% |
| Weak | Mean latency ms | 98.9% | 98.6% | 82.3% | 82.3% | 72.8% |
| Weak | p95 latency ms | 99.0% | 98.8% | 67.3% | 67.3% | 85.2% |
| Weak | Energy mJ/call | 99.0% | 98.8% | 84.8% | 84.8% | 65.4% |
