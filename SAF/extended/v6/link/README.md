# Link delay and rectangle transfers

The two studies execute real TCP requests on one Windows host and insert one blocking wait per call. Neither study uses a physical radio or an ARM device. Reproduce the summaries without importing the original applications or opening a socket. Run the following commands in this directory with Python 3.12, NumPy 1.26.4, pandas 2.2.2 and Matplotlib 3.8.4.

~~~text
python -B verify.py
python -B figure.py link_limits.pdf
~~~

The verifier checks 4,320 image calls in 270 sessions and 1,920 training calls in 120 sessions. It verifies the schedules, requested waits, actual elapsed intervals, and results against the V4 records. The six files beginning with image_ or train_ contain session totals, seed summaries and the two aggregate tables. Keep all source file bytes and line endings. Raw files are images.csv, SGDClassifier.csv and MiniBatchKMeans.csv with matching JSON files.

## Repeating the timings

Use a working copy because these commands replace existing records. Follow the V4 and V5 instructions to prepare the original image and training environments and check processor numbers before running. The GPU study uses CUDA, CuPy, Numba and the V4 kernel file with its exact recorded digest. The training study uses scikit-learn 1.4.2 and the data loader in v4/library. Prepare both datasets once before launching the scripts. Only use trusted peers and files. The previous protocols deserialize Python objects.

~~~powershell
Push-Location ../../v4/library
python -B -c "import news_data; news_data.data()"
Pop-Location
$env:CUDA_VISIBLE_DEVICES='0'
python -B images.py
python -B train.py
python -B verify.py
python -B figure.py link_limits.pdf
~~~

The recorded studies overlapped with work on other logical processors. The training launcher runs both estimators concurrently on separate client and worker pairs. Setting 39 units on the 32-processor host allows a nominal 12.48% share of one logical processor. The image client shares processor 1 with two or three CPU-bound jobs. The image worker runs on 8 through 11 and an A40. CPU time is limited for the local comparison as well as remote client processing.

Each local arm is reused across rate comparisons within a single seed and allocation. Image results take medians across three repetitions per seed and then report the median of the five paired ratios. The rectangle rule is supplied for the specific pinned kernel. The planner still selects the batch, the worker retains its image data and the client sees a full row on each preview. The two formats share the same new framing, which differs by 60 bytes per session from V5. Image waits charge both directions of payload before sending. Training uses the inline representation, charges both directions of the entire application frames after reception and averages over repetitions and seeds. The verification checks all 16 scalar returns per image session and all preview and closing digests. It also checks training predictions, update identity, frame lengths and closing model digests. Checks are outside the timed intervals.

The calibration values describe busy probes. They cannot predict individual call timing. Requested and actual waits can differ when a sleeping process is scheduled late. CPU quota can replenish during a wait. The comparisons change rate and round trip together. They omit loss, retransmission, interference, power use and independent client and server memory systems.
