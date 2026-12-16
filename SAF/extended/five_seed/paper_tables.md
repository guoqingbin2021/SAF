# Five-seed LTE trace estimates

Each cost is a mean across the five seed-specific session means. Ranks use exact numerical ties and lower costs rank first. The local alternative is outside the offload comparator group.

## SAF and five offload comparators

| Workload | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF | Target rank |
|---|---:|---:|---:|---:|---:|---:|---:|
| ARMap | 17824.60 | 14247.62 | 1418.37 | 1418.33 | 1116.78 | 269.80 | 1 |
| HARClassifier | 89.80 | 80.75 | 55.92 | 55.92 | 103.93 | 55.96 | 3 |
| IntentAssistant | 42690.32 | 34062.72 | 1261.69 | 1261.67 | 4060.99 | 353.54 | 1 |
| KalmanTracker | 16697.89 | 16698.84 | 3235.92 | 3235.92 | 5167.52 | 405.73 | 1 |
| KeywordSpotter | 10490.24 | 8378.39 | 432.28 | 432.28 | 481.78 | 432.37 | 3 |
| OnlineLearner | 17252.85 | 14021.45 | 885.69 | 885.67 | 675.97 | 280.35 | 1 |
| Planner | 9123.62 | 7287.48 | 759.85 | 759.83 | 428.28 | 76.96 | 1 |
| RoiDetector | 16059.80 | 12820.40 | 2627.92 | 2627.90 | 2121.85 | 683.21 | 1 |
| SensorAnomaly | 26129.90 | 20900.74 | 1080.70 | 1080.70 | 491.24 | 395.21 | 1 |
| TileEnhancer | 63486.79 | 60919.84 | 2297.44 | 2297.44 | 1115.81 | 387.73 | 1 |

Mean ranks on all ten workloads for six separately ranked metrics:

| Strategy | Uplink | Downlink | Mean latency | p95 latency | Energy | RTT |
|---|---:|---:|---:|---:|---:|---:|
| Full | 5.80 | 6.00 | 5.80 | 5.80 | 5.90 | 3.00 |
| FieldPrune | 5.20 | 5.00 | 5.00 | 5.00 | 5.10 | 3.00 |
| Delta | 3.50 | 2.70 | 3.15 | 2.75 | 3.25 | 3.00 |
| FieldDelta | 3.00 | 2.70 | 2.65 | 2.25 | 2.75 | 3.00 |
| Lazy | 2.40 | 2.35 | 3.00 | 3.80 | 2.60 | 6.00 |
| SAF | 1.10 | 2.25 | 1.40 | 1.40 | 1.40 | 3.00 |

## SAF-noDefer and five offload comparators

| Workload | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF-noDefer | Target rank |
|---|---:|---:|---:|---:|---:|---:|---:|
| ARMap | 17824.60 | 14247.62 | 1418.37 | 1418.33 | 1116.78 | 269.77 | 1 |
| HARClassifier | 89.80 | 80.75 | 55.92 | 55.92 | 103.93 | 55.96 | 3 |
| IntentAssistant | 42690.32 | 34062.72 | 1261.69 | 1261.67 | 4060.99 | 353.79 | 1 |
| KalmanTracker | 16697.89 | 16698.84 | 3235.92 | 3235.92 | 5167.52 | 405.59 | 1 |
| KeywordSpotter | 10490.24 | 8378.39 | 432.28 | 432.28 | 481.78 | 432.37 | 3 |
| OnlineLearner | 17252.85 | 14021.45 | 885.69 | 885.67 | 675.97 | 517.02 | 1 |
| Planner | 9123.62 | 7287.48 | 759.85 | 759.83 | 428.28 | 76.96 | 1 |
| RoiDetector | 16059.80 | 12820.40 | 2627.92 | 2627.90 | 2121.85 | 683.16 | 1 |
| SensorAnomaly | 26129.90 | 20900.74 | 1080.70 | 1080.70 | 491.24 | 395.22 | 1 |
| TileEnhancer | 63486.79 | 60919.84 | 2297.44 | 2297.44 | 1115.81 | 387.64 | 1 |

Mean ranks on all ten workloads for six separately ranked metrics:

| Strategy | Uplink | Downlink | Mean latency | p95 latency | Energy | RTT |
|---|---:|---:|---:|---:|---:|---:|
| Full | 5.80 | 6.00 | 5.80 | 5.80 | 5.90 | 3.00 |
| FieldPrune | 5.20 | 5.00 | 5.00 | 5.00 | 5.10 | 3.00 |
| Delta | 3.50 | 2.70 | 3.15 | 2.65 | 3.25 | 3.00 |
| FieldDelta | 3.00 | 2.70 | 2.65 | 2.15 | 2.75 | 3.00 |
| Lazy | 2.40 | 2.30 | 3.00 | 3.80 | 2.60 | 6.00 |
| SAF-noDefer | 1.10 | 2.30 | 1.40 | 1.60 | 1.40 | 3.00 |

## Single-switch ablation

Mean modeled latency in milliseconds. These five strategies form a separate comparison group.

| Workload | SAF | noCache | noRegion | noWriteSet | noDefer |
|---|---:|---:|---:|---:|---:|
| ARMap | 269.80 | 827.32 | 846.49 | 269.76 | 269.77 |
| HARClassifier | 55.96 | 80.79 | 55.96 | 55.96 | 55.96 |
| IntentAssistant | 353.54 | 8334.24 | 1223.61 | 353.53 | 353.79 |
| KalmanTracker | 405.73 | 1493.33 | 405.30 | 405.51 | 405.59 |
| KeywordSpotter | 432.37 | 8378.51 | 432.37 | 432.37 | 432.37 |
| OnlineLearner | 280.35 | 1554.08 | 645.29 | 280.35 | 517.02 |
| Planner | 76.96 | 81.07 | 337.13 | 76.96 | 76.96 |
| RoiDetector | 683.21 | 10875.61 | 2628.28 | 683.15 | 683.16 |
| SensorAnomaly | 395.21 | 401.33 | 1078.63 | 395.22 | 395.22 |
| TileEnhancer | 387.73 | 387.91 | 2097.42 | 1918.36 | 387.64 |
