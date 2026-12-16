# Offloading break-even: (app, network) settings where offloading beats local execution

## device/edge compute ratio = 3x

| Metric | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF |
|---|---|---|---|---|---|---|
| mean latency < local | 0/40 | 0/40 | 4/40 | 4/40 | 5/40 | 10/40 |
| mean energy < local | 0/40 | 1/40 | 9/40 | 9/40 | 11/40 | 19/40 |

| App | WiFi local/SAF/best-base ms | 5G local/SAF/best-base ms | LTE local/SAF/best-base ms | Weak local/SAF/best-base ms |
|---|---|---|---|---|
| RoiDetector | 31/100/298 | 31/154/479 | 31/686/2124 | 31/2183/6583 |
| KalmanTracker | 26/85/430 | 26/114/673 | 26/414/3239 | 26/1245/9803 |
| SensorAnomaly | 425/163/180 | 425/178/209 | 425/290/386 | 425/565/741 |
| KeywordSpotter | 34/68/68 | 34/103/103 | 34/433/433 | 34/1343/1343 |
| ARMap | 153/93/219 | 153/114/341 | 153/304/1145 | 153/804/2851 |
| Planner | 33/22/70 | 33/31/109 | 33/82/435 | 33/176/1280 |
| TileEnhancer | 45/79/175 | 45/87/239 | 45/379/1107 | 45/1253/3631 |
| IntentAssistant | 16/55/169 | 16/84/266 | 16/345/1254 | 16/1053/4083 |
| OnlineLearner | 553/229/283 | 553/251/353 | 553/448/835 | 553/973/1905 |
| HARClassifier | 5/11/11 | 5/19/19 | 5/57/57 | 5/117/117 |

## device/edge compute ratio = 10x

| Metric | Full | FieldPrune | Delta | FieldDelta | Lazy | SAF |
|---|---|---|---|---|---|---|
| mean latency < local | 0/40 | 1/40 | 11/40 | 11/40 | 11/40 | 19/40 |
| mean energy < local | 3/40 | 3/40 | 16/40 | 16/40 | 19/40 | 26/40 |

| App | WiFi local/SAF/best-base ms | 5G local/SAF/best-base ms | LTE local/SAF/best-base ms | Weak local/SAF/best-base ms |
|---|---|---|---|---|
| RoiDetector | 104/107/314 | 104/161/495 | 104/693/2140 | 104/2190/6599 |
| KalmanTracker | 88/141/459 | 88/170/701 | 88/470/3267 | 88/1301/9807 |
| SensorAnomaly | 1415/165/181 | 1415/180/210 | 1415/292/387 | 1415/566/741 |
| KeywordSpotter | 113/72/71 | 113/107/106 | 113/437/437 | 113/1347/1347 |
| ARMap | 509/112/223 | 509/134/349 | 509/324/1150 | 509/824/2856 |
| Planner | 108/23/73 | 108/32/112 | 108/82/438 | 108/177/1283 |
| TileEnhancer | 151/87/188 | 151/95/252 | 151/387/1121 | 151/1261/3644 |
| IntentAssistant | 54/67/180 | 54/95/276 | 54/356/1264 | 54/1065/4094 |
| OnlineLearner | 1843/253/286 | 1843/274/357 | 1843/471/838 | 1843/996/1908 |
| HARClassifier | 16/11/11 | 16/19/19 | 16/58/57 | 16/117/117 |
