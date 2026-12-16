"""Benchmark suite: 10 edge applications with a method that is offloaded to an edge server.

Each app class:
  * __init__(rng)            builds the client-side application state
  * OFFLOAD                  name of the method to offload
  * client_step(i, rng)      what the app does on the device between two offloaded calls
                             (new sensor frame, buffer append, map update, ...); returns call args
The offloaded methods are written in plain, idiomatic numpy/Python (no annotations).
"""
import numpy as np


# ---------------------------------------------------------------- shared numeric helpers
def im2col3(x):
    """x (H, W, C) -> (H-2)*(W-2) x 9C patches."""
    H, W, C = x.shape
    cols = [x[i:H - 2 + i, j:W - 2 + j] for i in range(3) for j in range(3)]
    return np.concatenate(cols, axis=2).reshape((H - 2) * (W - 2), 9 * C)


def pool_grid(feat, h, w, g=10):
    f = feat.reshape(h, w, -1)
    hs, ws = h // g, w // g
    return f[:hs * g, :ws * g].reshape(g, hs, g, ws, -1).mean((1, 3)).ravel()


def relu(x):
    return np.maximum(x, 0)


# ================================================================ W1 video analytics on ROIs
class RoiDetector:
    OFFLOAD = "detect"

    def __init__(self, rng):
        self.frame = np.zeros((720, 1280, 3), np.uint8)
        self.conv_w = (rng.standard_normal((27, 64)) * 0.2).astype(np.float32)
        self.head_w = (rng.standard_normal((6400, 512)) * 0.02).astype(np.float32)   # 13 MB
        self.frame_id = 0
        self.log = []

    def client_step(self, i, rng):
        self.frame[:] = rng.integers(0, 255, self.frame.shape, dtype=np.uint8)   # new camera frame
        self.frame_id += 1
        rois = []
        for _ in range(6):
            y, x = int(rng.integers(0, 720 - 128)), int(rng.integers(0, 1280 - 128))
            rois.append((y, x, y + 128, x + 128))
        return (rois,)

    def detect(self, rois):
        labels = []
        for (y0, x0, y1, x1) in rois:
            crop = self.frame[y0:y1, x0:x1].astype(np.float32) / 255.0
            small = crop[::2, ::2]
            feat = relu(im2col3(small) @ self.conv_w)
            pooled = pool_grid(feat, small.shape[0] - 2, small.shape[1] - 2)
            labels.append(int(np.argmax(pooled @ self.head_w)))
        return labels


# ================================================================ W2 multi-object tracking (Kalman + appearance)
class Track:
    def __init__(self, rng):
        self.mean = rng.standard_normal(8)
        self.cov = np.eye(8)
        self.history = np.zeros((300, 4))                                   # past boxes (bookkeeping)
        self.gallery = rng.standard_normal((20, 128)).astype(np.float32)    # appearance gallery
        self.age = 0


class KalmanTracker:
    OFFLOAD = "update"

    def __init__(self, rng):
        self.tracks = {i: Track(rng) for i in range(800)}
        dt = 1.0
        self.F = np.eye(8); self.F[:4, 4:] = dt * np.eye(4)
        self.H = np.eye(4, 8)
        self.Q = 0.01 * np.eye(8)
        self.R = 0.1 * np.eye(4)

    def client_step(self, i, rng):
        for t in self.tracks.values():                    # device-side bookkeeping every frame
            t.history[t.age % 300] = t.mean[:4]
            t.age += 1
        ids = rng.choice(800, 150, replace=False)
        for tid in ids[:30]:                              # gallery refresh for re-identified tracks
            tr = self.tracks[int(tid)]
            tr.gallery[tr.age % 20] = rng.standard_normal(128)
        assoc = [(int(tid), rng.standard_normal(4), rng.standard_normal(128).astype(np.float32)) for tid in ids]
        return (assoc,)

    def update(self, assoc):
        scores = []
        for tid, z, emb in assoc:
            t = self.tracks[tid]
            m = self.F @ t.mean
            P = self.F @ t.cov @ self.F.T + self.Q
            S = self.H @ P @ self.H.T + self.R
            K = P @ self.H.T @ np.linalg.inv(S)
            t.mean = m + K @ (z - self.H @ m)
            t.cov = (np.eye(8) - K @ self.H) @ P
            g = t.gallery
            sim = (g @ emb) / (np.linalg.norm(g, axis=1) * np.linalg.norm(emb) + 1e-6)
            scores.append(float(sim.max()))
        return scores


# ================================================================ W3 IoT sensor anomaly detection
class SensorAnomaly:
    OFFLOAD = "detect"

    def __init__(self, rng):
        self.buf = np.zeros((400_000, 16), np.float32)       # 25.6 MB ring buffer
        self.buf[:8192] = rng.standard_normal((8192, 16))
        self.pos = 8192
        self.win = 2048
        self.ref = rng.standard_normal((512, 16)).astype(np.float32)    # reference normal patterns

    def client_step(self, i, rng):
        self.buf[self.pos:self.pos + 2000] = rng.standard_normal((2000, 16))
        self.pos += 2000
        return ()

    def detect(self):
        w = self.buf[self.pos - self.win:self.pos]
        w = (w - w.mean(0)) / (w.std(0) + 1e-6)
        g = w @ w.T
        sq = np.diag(g)
        d = sq[:, None] + sq[None, :] - 2 * g
        knn = np.sort(d, axis=1)[:, 1:6].mean(1)
        dref = ((w[:, None, :] - self.ref[None, ::8, :]) ** 2).sum(-1).min(1)
        return np.flatnonzero(knn + dref > np.percentile(knn + dref, 99))


# ================================================================ W4 keyword spotting (control: uses all state)
class KeywordSpotter:
    OFFLOAD = "spot"

    def __init__(self, rng):
        self.audio = np.zeros(32000, np.float32)
        self.mel = rng.random((257, 40)).astype(np.float32)
        self.W1 = (rng.standard_normal((124 * 40, 512)) * 0.02).astype(np.float32)   # 10 MB
        self.W2 = (rng.standard_normal((512, 12)) * 0.05).astype(np.float32)

    def client_step(self, i, rng):
        self.audio[:] = rng.standard_normal(32000)
        return ()

    def spot(self):
        frames = np.lib.stride_tricks.sliding_window_view(self.audio, 512)[::256][:124]
        spec = np.abs(np.fft.rfft(frames * np.hanning(512), axis=1)) ** 2
        logmel = np.log(spec @ self.mel + 1e-6)
        h = relu(logmel.ravel() @ self.W1)
        return int(np.argmax(h @ self.W2))


# ================================================================ W5 AR relocalisation against a growing map
class ARMap:
    OFFLOAD = "localize"

    def __init__(self, rng):
        self.cap = 120_000
        self.desc = np.zeros((self.cap, 128), np.uint8)       # 15.4 MB
        self.xyz = np.zeros((self.cap, 3), np.float32)
        self.n = 60_000
        self.desc[:self.n] = rng.integers(0, 255, (self.n, 128), dtype=np.uint8)
        self.xyz[:self.n] = rng.standard_normal((self.n, 3))
        cell = rng.integers(0, 200, self.n)
        self.cells = {c: np.flatnonzero(cell == c) for c in range(200)}
        self.cur = 0

    def client_step(self, i, rng):
        k = 2000                                                   # SLAM adds new map points
        new = np.arange(self.n, self.n + k)
        self.desc[new] = rng.integers(0, 255, (k, 128), dtype=np.uint8)
        self.xyz[new] = rng.standard_normal((k, 3))
        cell = rng.integers(0, 200, k)
        for c in np.unique(cell):
            self.cells[int(c)] = np.concatenate([self.cells[int(c)], new[cell == c]])
        self.n += k
        self.cur = (self.cur + 1) % 200
        cell_ids = [(self.cur + d) % 200 for d in range(-4, 5)]
        q = rng.integers(0, 255, (800, 128), dtype=np.uint8)
        return (q, cell_ids)

    def localize(self, qdesc, cell_ids):
        cand = np.concatenate([self.cells[c] for c in cell_ids])
        D = self.desc[cand].astype(np.float32)
        q = qdesc.astype(np.float32)
        sims = q @ D.T - 0.5 * (D ** 2).sum(1)[None, :]
        best = sims.argmax(1)
        pts = self.xyz[cand[best]]
        return pts.mean(0)


# ================================================================ W6 robot path planning on a local window
class Planner:
    OFFLOAD = "plan"

    def __init__(self, rng):
        self.grid = (rng.random((3000, 3000)) < 0.15).astype(np.uint8)    # 9 MB occupancy grid
        self.robot = np.array([1500, 1500])

    def client_step(self, i, rng):
        r, c = self.robot
        self.grid[r - 100:r + 100, c - 100:c + 100] = (rng.random((200, 200)) < 0.15)   # lidar update
        self.robot = self.robot + rng.integers(-20, 21, 2)
        goal = (int(self.robot[0] + rng.integers(-150, 150)), int(self.robot[1] + rng.integers(-150, 150)))
        return ((int(self.robot[0]), int(self.robot[1])), goal, 40)

    def plan(self, start, goal, margin):
        r0 = min(start[0], goal[0]) - margin
        r1 = max(start[0], goal[0]) + margin
        c0 = min(start[1], goal[1]) - margin
        c1 = max(start[1], goal[1]) + margin
        free = self.grid[r0:r1, c0:c1] == 0
        dist = np.full(free.shape, -1, np.int32)
        s = (start[0] - r0, start[1] - c0)
        g = (goal[0] - r0, goal[1] - c0)
        frontier = np.zeros(free.shape, bool); frontier[s] = True
        dist[s] = 0
        d = 0
        while frontier.any() and dist[g] < 0 and d < 2000:
            d += 1
            nb = np.zeros_like(frontier)
            nb[1:] |= frontier[:-1]; nb[:-1] |= frontier[1:]
            nb[:, 1:] |= frontier[:, :-1]; nb[:, :-1] |= frontier[:, 1:]
            frontier = nb & free & (dist < 0)
            dist[frontier] = d
        return int(dist[g])


# ================================================================ W7 tile-wise super-resolution (region writes)
class TileEnhancer:
    OFFLOAD = "enhance"
    T = 256

    def __init__(self, rng):
        self.img = rng.integers(0, 255, (2048, 2048, 3), dtype=np.uint8)    # 12.6 MB photo
        self.out = np.zeros((4096, 4096, 3), np.uint8)                       # 50 MB result canvas
        self.k = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]], np.float32)

    def client_step(self, i, rng):
        return (i // 8, i % 8)

    def enhance(self, ty, tx):
        T = self.T
        tile = self.img[ty * T:(ty + 1) * T, tx * T:(tx + 1) * T].astype(np.float32)
        up = tile.repeat(2, axis=0).repeat(2, axis=1)
        pad = np.pad(up, ((1, 1), (1, 1), (0, 0)), mode="edge")
        res = np.zeros_like(up)
        for i in range(3):
            for j in range(3):
                res += self.k[i, j] * pad[i:i + 2 * T, j:j + 2 * T]
        self.out[2 * ty * T:2 * (ty + 1) * T, 2 * tx * T:2 * (tx + 1) * T] = np.clip(res, 0, 255).astype(np.uint8)
        return float(res.mean())


# ================================================================ W8 on-device assistant: intent + FAQ retrieval
class IntentAssistant:
    OFFLOAD = "answer"

    def __init__(self, rng):
        V = 100_000
        self.vocab = {f"w{i}": i for i in range(V)}
        self.emb = (rng.standard_normal((V + 20_000, 64))).astype(np.float32)   # 30.7 MB
        self.nv = V
        self.faq = (rng.standard_normal((40_000, 64))).astype(np.float32)        # 10.2 MB
        self.W = (rng.standard_normal((64, 32)) * 0.1).astype(np.float32)

    def client_step(self, i, rng):
        for k in range(300):                                                    # personalised vocabulary grows
            self.vocab[f"u{i}_{k}"] = self.nv
            self.emb[self.nv] = rng.standard_normal(64)
            self.nv += 1
        utts = [[f"w{int(x)}" for x in rng.zipf(1.3, 12) % 100_000] for _ in range(32)]
        return (utts,)

    def answer(self, utterances):
        out = []
        for toks in utterances:
            ids = [self.vocab.get(w, 0) for w in toks]
            v = self.emb[ids].mean(0)
            intent = int(np.argmax(v @ self.W))
            out.append((intent, int(np.argmax(self.faq @ v))))
        return out


# ================================================================ W9 on-device continual learning (weights written)
class OnlineLearner:
    OFFLOAD = "train"

    def __init__(self, rng):
        self.X = np.zeros((60_000, 64), np.float32)          # 15.4 MB replay buffer
        self.y = np.zeros(60_000, np.int64)
        self.n = 30_000
        self.X[:self.n] = rng.standard_normal((self.n, 64))
        self.y[:self.n] = rng.integers(0, 10, self.n)
        self.W1 = (rng.standard_normal((64, 512)) * 0.05).astype(np.float32)
        self.W2 = (rng.standard_normal((512, 512)) * 0.05).astype(np.float32)
        self.W3 = (rng.standard_normal((512, 10)) * 0.05).astype(np.float32)
        self.lr = 0.01

    def client_step(self, i, rng):
        k = 500
        self.X[self.n:self.n + k] = rng.standard_normal((k, 64))
        self.y[self.n:self.n + k] = rng.integers(0, 10, k)
        self.n += k
        return ([rng.integers(0, self.n, 256) for _ in range(4)],)

    def train(self, batches):
        loss = 0.0
        for idx in batches:
            X = self.X[idx]
            y = self.y[idx]
            h1 = relu(X @ self.W1)
            h2 = relu(h1 @ self.W2)
            z = h2 @ self.W3
            p = np.exp(z - z.max(1, keepdims=True)); p /= p.sum(1, keepdims=True)
            loss += float(-np.log(p[np.arange(len(y)), y] + 1e-9).mean())
            dz = p; dz[np.arange(len(y)), y] -= 1; dz /= len(y)
            g3 = h2.T @ dz
            dh2 = (dz @ self.W3.T) * (h2 > 0)
            g2 = h1.T @ dh2
            dh1 = (dh2 @ self.W2.T) * (h1 > 0)
            g1 = X.T @ dh1
            self.W1 -= self.lr * g1
            self.W2 -= self.lr * g2
            self.W3 -= self.lr * g3
        return loss


# ================================================================ W10 wearable activity recognition (control: small state)
class HARClassifier:
    OFFLOAD = "classify"

    def __init__(self, rng):
        self.window = np.zeros((512, 6), np.float32)
        self.filters = (rng.standard_normal((9 * 6, 128)) * 0.1).astype(np.float32)
        self.W = (rng.standard_normal((128, 8)) * 0.1).astype(np.float32)

    def client_step(self, i, rng):
        self.window[:] = rng.standard_normal((512, 6))
        return ()

    def classify(self):
        cols = np.lib.stride_tricks.sliding_window_view(self.window, 9, axis=0).reshape(504, -1)
        h = relu(cols @ self.filters)
        return int(np.argmax(h.max(0) @ self.W))


APPS = [RoiDetector, KalmanTracker, SensorAnomaly, KeywordSpotter, ARMap, Planner, TileEnhancer,
        IntentAssistant, OnlineLearner, HARClassifier]
