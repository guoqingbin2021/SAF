# Dataset sources and attribution

The two original UCI ZIP files are included verbatim under `data/`. Both UCI dataset pages identify Creative Commons Attribution 4.0 International as their license. The code parses the specified members in memory and constructs the two study workloads. The original archives retain their accompanying descriptions and citation requests. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

**Optical Recognition of Handwritten Digits**. E. Alpaydin and C. Kaynak, UCI Machine Learning Repository, DOI 10.24432/C50P49. The archive provides writer-independent test examples. The 3,823 training and 1,797 test records contain 64 integer pixel features and a digit label. The original authors describe the source in E. Alpaydin and C. Kaynak, “Cascading classifiers,” *Kybernetika* 34(4), 369–374 (1998). [UCI entry](https://archive.ics.uci.edu/dataset/80/optical+recognition+of+handwritten+digits) · [Original ZIP](https://archive.ics.uci.edu/static/public/80/optical+recognition+of+handwritten+digits.zip) · [Dataset DOI](https://doi.org/10.24432/C50P49)

**Bike Sharing**. Hadi Fanaee-T, UCI Machine Learning Repository, DOI 10.24432/C5W894. The records aggregate Capital Bikeshare rentals in Washington, D.C., in 2011–2012. The workload reads the 17,379 hourly records. The original archive requests citation of Hadi Fanaee-T and João Gama, “Event labeling combining ensemble detectors and background knowledge,” *Progress in Artificial Intelligence*. [Original paper](https://doi.org/10.1007/s13748-013-0040-3) · [UCI entry](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset) · [Original ZIP](https://archive.ics.uci.edu/static/public/275/bike+sharing+dataset.zip) · [Dataset DOI](https://doi.org/10.24432/C5W894)

| Input | SHA-256 |
|---|---|
| optdigits.zip | `0d7b054fea010270e9b3f06411c654c5e59547732ad626381980baffe0a23fb0` |
| optdigits.tra inside ZIP | `e1b683cc211604fe8fd8c4417e6a69f31380e0c61d4af22e93cc21e9257ffedd` |
| optdigits.tes inside ZIP | `6ebb3d2fee246a4e99363262ddf8a00a3c41bee6014c373ed9d9216ba7f651b8` |
| bikeshare.zip | `b70182d0d0508e9abbb79306ce5c0cec34869000f8220175ac83d11dbe845401` |
| hour.csv inside ZIP | `e03de4ee4ef4dc376ac6e04bf829673c6269e8eba5c60fa121640fa2f829504f` |
