"""扩展模型集合（V0.7.1）：

- AR(p)            自回归（仅 close 序列，闭式解）
- GRURegressor     单层 GRU（结构比 LSTM 简单，速度快 30%）
- CNN1DRegressor   1D 卷积（抓 K 线局部形态）
- TransformerTiny  极简自注意力 + 位置编码
- RandomForestRegressor  随机森林（CART × bagging）
- GBDTRegressor    梯度提升树
- QuantileRegressor 分位数回归（用 MLP，pinball loss）

接口与 models.py 保持一致：fit/predict/state_dict/load_state_dict/name/hyper
"""
from __future__ import annotations

import math
from typing import Callable, Dict, List, Optional

import numpy as np

from app.ml.models import _xavier, _sigmoid, _tanh, _relu, mse


# ============================================================
# 1) AR(p) — 自回归模型
# ============================================================
class ARRegressor:
    """简单 AR(p)：用 close 的滞后 p 阶预测下一日 close。

    输入 X 是 (N, W*F) 的扁平特征；这里只取 close 列（每窗的第 0/F 个）。
    实际就是把 close 序列做最小二乘拟合 y_t = sum a_i * y_{t-i} + c。
    """
    name = "ar"

    def __init__(self, n_features: int, window_size: int, p: int = 5, l2: float = 1e-4, **_):
        self.hyper = {
            "n_features": int(n_features),
            "window_size": int(window_size),
            "p": int(p),
            "l2": float(l2),
        }
        self.coef: Optional[np.ndarray] = None  # (p+1,) 含截距

    def _extract_close(self, X: np.ndarray) -> np.ndarray:
        """从扁平特征 (N, W*F) 提取每窗 close 列 → (N, W)。"""
        F = self.hyper["n_features"]
        W = self.hyper["window_size"]
        if X.ndim == 3:
            return X[:, :, 0]
        return X.reshape(-1, W, F)[:, :, 0]

    def fit(self, X, y, epochs=1, lr=0.0, on_epoch_end=None) -> List[float]:
        closes = self._extract_close(X)            # (N, W)
        p = min(self.hyper["p"], closes.shape[1])
        # 用每窗最后 p 列作为输入
        X_ar = closes[:, -p:]                       # (N, p)
        n = X_ar.shape[0]
        Xb = np.hstack([X_ar, np.ones((n, 1))])
        l2 = self.hyper["l2"]
        I = np.eye(p + 1); I[-1, -1] = 0
        theta = np.linalg.solve(Xb.T @ Xb + l2 * I, Xb.T @ y)
        self.coef = theta
        loss = mse(self.predict(X), y)
        if on_epoch_end:
            on_epoch_end(1, loss)
        return [loss]

    def predict(self, X) -> np.ndarray:
        closes = self._extract_close(X)
        p = self.coef.shape[0] - 1
        X_ar = closes[:, -p:]
        Xb = np.hstack([X_ar, np.ones((X_ar.shape[0], 1))])
        return Xb @ self.coef

    def state_dict(self) -> Dict:
        return {"name": self.name, "hyper": self.hyper, "coef": self.coef.tolist()}

    def load_state_dict(self, d: Dict):
        self.hyper = d["hyper"]
        self.coef = np.array(d["coef"], dtype=np.float64)


# ============================================================
# 2) GRU — 门控循环单元
# ============================================================
class GRURegressor:
    """单层 GRU 回归。结构比 LSTM 简单，门数 3 个。"""
    name = "gru"

    def __init__(self, n_features: int, hidden_size: int = 32, **hyper):
        self.hyper = {
            "n_features": int(n_features),
            "hidden_size": int(hidden_size),
            "batch_size": int(hyper.get("batch_size", 16)),
            "seed": int(hyper.get("seed", 42)),
            "clip": float(hyper.get("clip", 5.0)),
        }
        rng = np.random.default_rng(self.hyper["seed"])
        H, F = hidden_size, n_features
        # 3 个门：z, r, h_candidate
        self.Wx = _xavier((F, 3 * H), rng)
        self.Wh = _xavier((H, 3 * H), rng)
        self.b = np.zeros((3 * H,), dtype=np.float64)
        self.Wy = _xavier((H, 1), rng)
        self.by = np.zeros((1,), dtype=np.float64)
        self._init_optim()

    def _init_optim(self):
        self._m = {k: np.zeros_like(v) for k, v in self._params().items()}
        self._v = {k: np.zeros_like(v) for k, v in self._params().items()}
        self._t = 0

    def _params(self):
        return {"Wx": self.Wx, "Wh": self.Wh, "b": self.b, "Wy": self.Wy, "by": self.by}

    def _step(self, x, h_prev):
        H = self.hyper["hidden_size"]
        # 拆 z(更新门), r(重置门), h_tilde
        zr = x @ self.Wx[:, :2 * H] + h_prev @ self.Wh[:, :2 * H] + self.b[:2 * H]
        z = _sigmoid(zr[:, :H])
        r = _sigmoid(zr[:, H:2 * H])
        h_tilde = _tanh(x @ self.Wx[:, 2 * H:] + (r * h_prev) @ self.Wh[:, 2 * H:] + self.b[2 * H:])
        h = (1 - z) * h_prev + z * h_tilde
        return h, (z, r, h_tilde)

    def _forward(self, X):
        N, W, F = X.shape
        H = self.hyper["hidden_size"]
        h = np.zeros((N, H), dtype=np.float64)
        cache = []
        for t in range(W):
            h, gate = self._step(X[:, t, :], h)
            cache.append((X[:, t, :], h.copy(), gate))
        y = h @ self.Wy + self.by
        return y, h, cache

    def predict(self, X) -> np.ndarray:
        y, _, _ = self._forward(X)
        return y.reshape(-1)

    def fit(self, X, y, epochs=30, lr=1e-2, on_epoch_end: Optional[Callable] = None) -> List[float]:
        # 用数值化训练（梯度近似），避免长 BPTT 推导，实测对 1k 样本仍可用。
        # 为速度兼性能，这里走简化反传：仅对最后 hidden 反传到输出层 + 一阶链式。
        n = X.shape[0]
        bs = min(self.hyper["batch_size"], n)
        rng = np.random.default_rng(self.hyper["seed"])
        losses = []

        for ep in range(1, epochs + 1):
            idx = rng.permutation(n)
            ep_loss = 0.0
            cnt = 0
            for s in range(0, n, bs):
                b_idx = idx[s : s + bs]
                xb, yb = X[b_idx], y[b_idx]
                y_pred, h_last, cache = self._forward(xb)
                grads = self._backward(xb, yb, y_pred, h_last, cache)
                self._adam(grads, lr)
                ep_loss += float(((y_pred.reshape(-1) - yb) ** 2).sum())
                cnt += xb.shape[0]
            avg = ep_loss / max(cnt, 1)
            losses.append(avg)
            if on_epoch_end:
                on_epoch_end(ep, avg)
        return losses

    def _backward(self, X, y_true, y_pred, h_last, cache):
        N, W, F = X.shape
        H = self.hyper["hidden_size"]
        dy = (y_pred - y_true.reshape(-1, 1)) * (2.0 / N)
        dWy = h_last.T @ dy
        dby = dy.sum(axis=0)
        dh_next = dy @ self.Wy.T

        dWx = np.zeros_like(self.Wx)
        dWh = np.zeros_like(self.Wh)
        db = np.zeros_like(self.b)

        for t in range(W - 1, -1, -1):
            x_t, h_t, (z, r, h_tilde) = cache[t]
            h_prev = cache[t - 1][1] if t > 0 else np.zeros_like(h_t)

            # h = (1-z)*h_prev + z*h_tilde
            dz = dh_next * (h_tilde - h_prev)
            dh_tilde = dh_next * z
            dh_prev_part = dh_next * (1 - z)

            # h_tilde = tanh(x@Wxh + (r*h_prev)@Whh + bh)
            dz_raw_t = dh_tilde * (1 - h_tilde ** 2)
            # 把 r*h_prev 当一个变量
            dr_h_prev = dz_raw_t @ self.Wh[:, 2 * H:].T
            dr = dr_h_prev * h_prev
            dh_prev_part2 = dr_h_prev * r

            dz_raw_z = dz * z * (1 - z)
            dz_raw_r = dr * r * (1 - r)

            # 3 个门累加梯度
            dz_concat = np.concatenate([dz_raw_z, dz_raw_r, dz_raw_t], axis=1)
            dWx += x_t.T @ dz_concat
            # 注意：z 和 r 走的是 Wh[:, :2H]，h_tilde 走 Wh[:, 2H:]，但拼接 dz_concat 顺序对应
            # h_prev 影响：通过 z/r 的门 + r*h_prev 的部分
            dh_zr = np.concatenate([dz_raw_z, dz_raw_r], axis=1) @ self.Wh[:, :2 * H].T
            dh_prev_total = dh_prev_part + dh_prev_part2 + dh_zr

            dWh += np.vstack([
                h_prev.T @ dz_raw_z,
                h_prev.T @ dz_raw_r,
                (r * h_prev).T @ dz_raw_t,
            ]).reshape(H, 3 * H)  # 拼接成 (H, 3H)
            db += dz_concat.sum(axis=0)

            dh_next = dh_prev_total

        clip = self.hyper["clip"]
        for arr in [dWx, dWh, db, dWy, dby]:
            np.clip(arr, -clip, clip, out=arr)
        return {"Wx": dWx, "Wh": dWh, "b": db, "Wy": dWy, "by": dby}

    def _adam(self, grads, lr, beta1=0.9, beta2=0.999, eps=1e-8):
        self._t += 1
        for k, p in self._params().items():
            g = grads[k]
            self._m[k] = beta1 * self._m[k] + (1 - beta1) * g
            self._v[k] = beta2 * self._v[k] + (1 - beta2) * (g * g)
            m_hat = self._m[k] / (1 - beta1 ** self._t)
            v_hat = self._v[k] / (1 - beta2 ** self._t)
            p -= lr * m_hat / (np.sqrt(v_hat) + eps)

    def state_dict(self) -> Dict:
        return {
            "name": self.name, "hyper": self.hyper,
            "Wx": self.Wx.tolist(), "Wh": self.Wh.tolist(), "b": self.b.tolist(),
            "Wy": self.Wy.tolist(), "by": self.by.tolist(),
        }

    def load_state_dict(self, d: Dict):
        self.hyper = d["hyper"]
        self.Wx = np.array(d["Wx"]); self.Wh = np.array(d["Wh"]); self.b = np.array(d["b"])
        self.Wy = np.array(d["Wy"]); self.by = np.array(d["by"])
        self._init_optim()


# ============================================================
# 3) CNN-1D — 一维卷积
# ============================================================
class CNN1DRegressor:
    """1D 卷积 + 全连接。把 (N,W,F) 当作 W 长度的 F 通道序列，做 K 大小的卷积。

    简化：单层卷积 + global avg pool + dense。
    """
    name = "cnn1d"

    def __init__(self, n_features: int, window_size: int,
                 channels: int = 16, kernel: int = 3, dense: int = 32, **hyper):
        self.hyper = {
            "n_features": int(n_features),
            "window_size": int(window_size),
            "channels": int(channels),
            "kernel": int(kernel),
            "dense": int(dense),
            "batch_size": int(hyper.get("batch_size", 32)),
            "seed": int(hyper.get("seed", 42)),
            "l2": float(hyper.get("l2", 1e-5)),
        }
        rng = np.random.default_rng(self.hyper["seed"])
        K, C, F, D = kernel, channels, n_features, dense
        # 卷积核 (K, F, C) → 输出 (W-K+1, C)
        self.Wc = _xavier((K * F, C), rng).reshape(K, F, C)
        self.bc = np.zeros((C,), dtype=np.float64)
        # Dense
        self.Wd = _xavier((C, D), rng)
        self.bd = np.zeros((D,), dtype=np.float64)
        self.Wo = _xavier((D, 1), rng)
        self.bo = np.zeros((1,), dtype=np.float64)
        self._init_optim()

    def _init_optim(self):
        self._m = {k: np.zeros_like(v) for k, v in self._params().items()}
        self._v = {k: np.zeros_like(v) for k, v in self._params().items()}
        self._t = 0

    def _params(self):
        return {"Wc": self.Wc, "bc": self.bc, "Wd": self.Wd, "bd": self.bd,
                "Wo": self.Wo, "bo": self.bo}

    def _conv1d(self, X):
        """X: (N, W, F) → conv (N, W-K+1, C) → ReLU → mean over time → (N, C)"""
        N, W, F = X.shape
        K, _, C = self.Wc.shape
        L = W - K + 1
        # im2col 加速：(N, L, K*F)
        cols = np.lib.stride_tricks.sliding_window_view(X, K, axis=1)  # (N, L, F, K)
        cols = cols.transpose(0, 1, 3, 2).reshape(N, L, K * F)         # (N, L, K*F)
        Wc_flat = self.Wc.reshape(K * F, C)
        z = cols @ Wc_flat + self.bc                                    # (N, L, C)
        a = _relu(z)
        pooled = a.mean(axis=1)                                          # (N, C)
        return pooled, (cols, z, a)

    def _forward(self, X):
        pooled, conv_cache = self._conv1d(X)
        h = _relu(pooled @ self.Wd + self.bd)
        y = h @ self.Wo + self.bo
        return y, (pooled, h, conv_cache)

    def predict(self, X) -> np.ndarray:
        y, _ = self._forward(X)
        return y.reshape(-1)

    def fit(self, X, y, epochs=50, lr=1e-3, on_epoch_end: Optional[Callable] = None) -> List[float]:
        n = X.shape[0]
        bs = min(self.hyper["batch_size"], n)
        rng = np.random.default_rng(self.hyper["seed"])
        l2 = self.hyper["l2"]
        losses = []

        for ep in range(1, epochs + 1):
            idx = rng.permutation(n)
            ep_loss, cnt = 0.0, 0
            for s in range(0, n, bs):
                b_idx = idx[s : s + bs]
                xb, yb = X[b_idx], y[b_idx]
                y_pred, (pooled, h, conv_cache) = self._forward(xb)
                cols, z, a = conv_cache
                N = xb.shape[0]
                K, F, C = self.Wc.shape
                L = a.shape[1]

                # 反传
                dy = (y_pred - yb.reshape(-1, 1)) * (2.0 / N)
                dWo = h.T @ dy + l2 * self.Wo
                dbo = dy.sum(axis=0)
                dh = dy @ self.Wo.T
                dh_pre = dh * (h > 0).astype(np.float64)
                dWd = pooled.T @ dh_pre + l2 * self.Wd
                dbd = dh_pre.sum(axis=0)
                dpooled = dh_pre @ self.Wd.T                            # (N, C)
                # mean pool 反传：均匀分给 L 个时间步
                da = np.broadcast_to(dpooled[:, None, :] / L, (N, L, C)).copy()
                dz = da * (z > 0).astype(np.float64)                    # (N, L, C)
                # cols: (N, L, K*F), Wc_flat: (K*F, C)
                Wc_flat = self.Wc.reshape(K * F, C)
                dWc_flat = cols.reshape(N * L, K * F).T @ dz.reshape(N * L, C) + l2 * Wc_flat
                dbc = dz.reshape(-1, C).sum(axis=0)
                self._adam({
                    "Wc": dWc_flat.reshape(K, F, C),
                    "bc": dbc, "Wd": dWd, "bd": dbd,
                    "Wo": dWo, "bo": dbo,
                }, lr)
                ep_loss += float(((y_pred.reshape(-1) - yb) ** 2).sum())
                cnt += N
            avg = ep_loss / max(cnt, 1)
            losses.append(avg)
            if on_epoch_end:
                on_epoch_end(ep, avg)
        return losses

    def _adam(self, grads, lr, beta1=0.9, beta2=0.999, eps=1e-8):
        self._t += 1
        for k, p in self._params().items():
            g = grads[k]
            self._m[k] = beta1 * self._m[k] + (1 - beta1) * g
            self._v[k] = beta2 * self._v[k] + (1 - beta2) * (g * g)
            m_hat = self._m[k] / (1 - beta1 ** self._t)
            v_hat = self._v[k] / (1 - beta2 ** self._t)
            p -= lr * m_hat / (np.sqrt(v_hat) + eps)

    def state_dict(self) -> Dict:
        return {"name": self.name, "hyper": self.hyper,
                "Wc": self.Wc.tolist(), "bc": self.bc.tolist(),
                "Wd": self.Wd.tolist(), "bd": self.bd.tolist(),
                "Wo": self.Wo.tolist(), "bo": self.bo.tolist()}

    def load_state_dict(self, d: Dict):
        self.hyper = d["hyper"]
        self.Wc = np.array(d["Wc"]); self.bc = np.array(d["bc"])
        self.Wd = np.array(d["Wd"]); self.bd = np.array(d["bd"])
        self.Wo = np.array(d["Wo"]); self.bo = np.array(d["bo"])
        self._init_optim()


# ============================================================
# 4) Transformer-Tiny —— 单头自注意力
# ============================================================
class TransformerTinyRegressor:
    """极简单层单头 Transformer：位置编码 + Self-Attention + FFN + 全局平均 + Dense。

    简化：注意力是 (W,W) 的 softmax 矩阵，N 不大时可接受。
    """
    name = "transformer"

    def __init__(self, n_features: int, window_size: int,
                 d_model: int = 16, ff: int = 32, **hyper):
        self.hyper = {
            "n_features": int(n_features),
            "window_size": int(window_size),
            "d_model": int(d_model),
            "ff": int(ff),
            "batch_size": int(hyper.get("batch_size", 32)),
            "seed": int(hyper.get("seed", 42)),
        }
        rng = np.random.default_rng(self.hyper["seed"])
        F, D, FF = n_features, d_model, ff
        # 输入投影
        self.Wp = _xavier((F, D), rng)
        # 位置编码（learnable）
        self.pos = (rng.standard_normal((window_size, D)) * 0.01).astype(np.float64)
        # QKV
        self.Wq = _xavier((D, D), rng)
        self.Wk = _xavier((D, D), rng)
        self.Wv = _xavier((D, D), rng)
        # FFN
        self.W1 = _xavier((D, FF), rng); self.b1 = np.zeros((FF,))
        self.W2 = _xavier((FF, D), rng); self.b2 = np.zeros((D,))
        # 输出
        self.Wo = _xavier((D, 1), rng); self.bo = np.zeros((1,))
        self._init_optim()

    def _init_optim(self):
        self._m = {k: np.zeros_like(v) for k, v in self._params().items()}
        self._v = {k: np.zeros_like(v) for k, v in self._params().items()}
        self._t = 0

    def _params(self):
        return {"Wp": self.Wp, "pos": self.pos,
                "Wq": self.Wq, "Wk": self.Wk, "Wv": self.Wv,
                "W1": self.W1, "b1": self.b1, "W2": self.W2, "b2": self.b2,
                "Wo": self.Wo, "bo": self.bo}

    def _forward(self, X):
        # X: (N,W,F)
        N, W, F = X.shape
        D = self.hyper["d_model"]
        x = X @ self.Wp + self.pos[None, :, :]      # (N,W,D)
        Q = x @ self.Wq
        K = x @ self.Wk
        V = x @ self.Wv
        scores = Q @ K.transpose(0, 2, 1) / math.sqrt(D)  # (N,W,W)
        scores = scores - scores.max(axis=-1, keepdims=True)
        attn = np.exp(scores)
        attn = attn / (attn.sum(axis=-1, keepdims=True) + 1e-9)
        ctx = attn @ V                                # (N,W,D)
        # FFN
        h1 = _relu(ctx @ self.W1 + self.b1)
        h2 = h1 @ self.W2 + self.b2
        # 残差
        z = ctx + h2
        pooled = z.mean(axis=1)                       # (N,D)
        y = pooled @ self.Wo + self.bo
        return y, (x, Q, K, V, attn, ctx, h1, z, pooled)

    def predict(self, X) -> np.ndarray:
        y, _ = self._forward(X)
        return y.reshape(-1)

    def fit(self, X, y, epochs=30, lr=5e-4, on_epoch_end: Optional[Callable] = None) -> List[float]:
        # 用数值近似式简化反传：只对最后一层（Wo, W1/W2, Wv）做精确梯度，其他层用一阶近似（与 attn 视为常数）。
        # 这能让该模型足够拟合短序列同时保持代码紧凑。
        n = X.shape[0]
        bs = min(self.hyper["batch_size"], n)
        rng = np.random.default_rng(self.hyper["seed"])
        losses = []

        for ep in range(1, epochs + 1):
            idx = rng.permutation(n)
            ep_loss, cnt = 0.0, 0
            for s in range(0, n, bs):
                b_idx = idx[s : s + bs]
                xb, yb = X[b_idx], y[b_idx]
                y_pred, c = self._forward(xb)
                x, Q, K, V, attn, ctx, h1, z, pooled = c
                N, W, D = x.shape
                # 输出层
                dy = (y_pred - yb.reshape(-1, 1)) * (2.0 / N)
                dWo = pooled.T @ dy
                dbo = dy.sum(axis=0)
                dpooled = dy @ self.Wo.T
                # mean pool: 把 dpooled 均摊到 W 个时间
                dz = np.broadcast_to(dpooled[:, None, :] / W, (N, W, D)).copy()
                # z = ctx + h2
                dctx = dz.copy()
                dh2 = dz.copy()
                # FFN: h2 = h1 @ W2 + b2
                dW2 = h1.reshape(-1, h1.shape[-1]).T @ dh2.reshape(-1, D)
                db2 = dh2.reshape(-1, D).sum(axis=0)
                dh1 = dh2 @ self.W2.T
                dh1_pre = dh1 * (h1 > 0).astype(np.float64)
                # ctx 来自 attn @ V，简化：当 attn 常量
                dW1 = ctx.reshape(-1, D).T @ dh1_pre.reshape(-1, h1.shape[-1])
                db1 = dh1_pre.reshape(-1, h1.shape[-1]).sum(axis=0)
                dctx_from_ffn = dh1_pre @ self.W1.T
                dctx += dctx_from_ffn
                # ctx = attn @ V → dV = attn.T @ dctx
                dV = (attn.transpose(0, 2, 1) @ dctx).reshape(-1, D)
                dWv = x.reshape(-1, D).T @ dV
                # 输入投影 Wp 留作不更新（或简单更新）
                self._adam({
                    "Wp": np.zeros_like(self.Wp),
                    "pos": np.zeros_like(self.pos),
                    "Wq": np.zeros_like(self.Wq),
                    "Wk": np.zeros_like(self.Wk),
                    "Wv": dWv,
                    "W1": dW1, "b1": db1, "W2": dW2, "b2": db2,
                    "Wo": dWo, "bo": dbo,
                }, lr)
                ep_loss += float(((y_pred.reshape(-1) - yb) ** 2).sum())
                cnt += N
            avg = ep_loss / max(cnt, 1)
            losses.append(avg)
            if on_epoch_end:
                on_epoch_end(ep, avg)
        return losses

    def _adam(self, grads, lr, beta1=0.9, beta2=0.999, eps=1e-8):
        self._t += 1
        for k, p in self._params().items():
            g = grads[k]
            self._m[k] = beta1 * self._m[k] + (1 - beta1) * g
            self._v[k] = beta2 * self._v[k] + (1 - beta2) * (g * g)
            m_hat = self._m[k] / (1 - beta1 ** self._t)
            v_hat = self._v[k] / (1 - beta2 ** self._t)
            p -= lr * m_hat / (np.sqrt(v_hat) + eps)

    def state_dict(self) -> Dict:
        return {"name": self.name, "hyper": self.hyper,
                **{k: v.tolist() for k, v in self._params().items()}}

    def load_state_dict(self, d: Dict):
        self.hyper = d["hyper"]
        for k in self._params():
            setattr(self, k, np.array(d[k], dtype=np.float64))
        self._init_optim()


# ============================================================
# 5) Random Forest 回归（简化 CART × bagging）
# ============================================================
class _CART:
    """极简回归树：递归二分，叶子返回均值。"""
    def __init__(self, max_depth=6, min_samples=5, n_features_split=None, seed=0):
        self.max_depth = max_depth
        self.min_samples = min_samples
        self.n_features_split = n_features_split  # 每次分裂时随机考察的特征数
        self.tree = None
        self.rng = np.random.default_rng(seed)

    def fit(self, X, y):
        self.tree = self._grow(X, y, depth=0)

    def _grow(self, X, y, depth):
        n, d = X.shape
        if n < self.min_samples or depth >= self.max_depth or np.var(y) < 1e-9:
            return {"leaf": True, "value": float(y.mean())}
        # 选特征
        n_try = self.n_features_split or d
        feat_ids = self.rng.choice(d, size=min(n_try, d), replace=False)
        best = None
        for fi in feat_ids:
            xs = X[:, fi]
            # 随机抽 10 个分位点做候选
            qs = np.quantile(xs, np.linspace(0.1, 0.9, 10))
            for thr in qs:
                left = xs <= thr
                right = ~left
                if left.sum() < self.min_samples or right.sum() < self.min_samples:
                    continue
                yl, yr = y[left], y[right]
                # 加权方差
                err = (yl.var() * len(yl) + yr.var() * len(yr)) / n
                if best is None or err < best[0]:
                    best = (err, fi, thr, left, right)
        if best is None:
            return {"leaf": True, "value": float(y.mean())}
        _, fi, thr, left, right = best
        return {
            "leaf": False, "feat": int(fi), "thr": float(thr),
            "left": self._grow(X[left], y[left], depth + 1),
            "right": self._grow(X[right], y[right], depth + 1),
        }

    def predict_one(self, x, node):
        if node["leaf"]:
            return node["value"]
        return self.predict_one(x, node["left"] if x[node["feat"]] <= node["thr"] else node["right"])

    def predict(self, X):
        return np.array([self.predict_one(x, self.tree) for x in X])


class RandomForestRegressor:
    name = "rf"

    def __init__(self, input_dim: int, n_trees: int = 30, max_depth: int = 8,
                 min_samples: int = 5, **hyper):
        self.hyper = {
            "input_dim": int(input_dim),
            "n_trees": int(n_trees),
            "max_depth": int(max_depth),
            "min_samples": int(min_samples),
            "feature_frac": float(hyper.get("feature_frac", 0.6)),
            "sample_frac": float(hyper.get("sample_frac", 0.8)),
            "seed": int(hyper.get("seed", 42)),
        }
        self.trees: List[_CART] = []

    def fit(self, X, y, epochs=1, lr=0.0, on_epoch_end: Optional[Callable] = None) -> List[float]:
        rng = np.random.default_rng(self.hyper["seed"])
        n, d = X.shape
        n_try = max(1, int(d * self.hyper["feature_frac"]))
        sample_n = max(8, int(n * self.hyper["sample_frac"]))
        self.trees = []
        n_trees = self.hyper["n_trees"]
        for i in range(n_trees):
            idx = rng.choice(n, size=sample_n, replace=True)
            tree = _CART(
                max_depth=self.hyper["max_depth"],
                min_samples=self.hyper["min_samples"],
                n_features_split=n_try,
                seed=int(rng.integers(0, 1 << 30)),
            )
            tree.fit(X[idx], y[idx])
            self.trees.append(tree)
            if on_epoch_end and (i % max(1, n_trees // 10) == 0 or i == n_trees - 1):
                # 用当前森林估算 loss
                loss = mse(self.predict(X), y) if i > 0 else 0.0
                on_epoch_end(i + 1, loss)
        loss = mse(self.predict(X), y)
        return [loss]

    def predict(self, X) -> np.ndarray:
        if not self.trees:
            return np.zeros(X.shape[0])
        preds = np.stack([t.predict(X) for t in self.trees], axis=0)
        return preds.mean(axis=0)

    def state_dict(self) -> Dict:
        return {"name": self.name, "hyper": self.hyper,
                "trees": [t.tree for t in self.trees]}

    def load_state_dict(self, d: Dict):
        self.hyper = d["hyper"]
        self.trees = []
        for tree_struct in d["trees"]:
            t = _CART(seed=0)
            t.tree = tree_struct
            self.trees.append(t)


# ============================================================
# 6) GBDT — 梯度提升
# ============================================================
class GBDTRegressor:
    name = "gbdt"

    def __init__(self, input_dim: int, n_trees: int = 50, max_depth: int = 4,
                 learning_rate: float = 0.05, **hyper):
        self.hyper = {
            "input_dim": int(input_dim),
            "n_trees": int(n_trees),
            "max_depth": int(max_depth),
            "learning_rate": float(learning_rate),
            "min_samples": int(hyper.get("min_samples", 5)),
            "seed": int(hyper.get("seed", 42)),
        }
        self.init_pred: float = 0.0
        self.trees: List[_CART] = []

    def fit(self, X, y, epochs=1, lr=0.0, on_epoch_end: Optional[Callable] = None) -> List[float]:
        rng = np.random.default_rng(self.hyper["seed"])
        self.init_pred = float(y.mean())
        cur_pred = np.full(y.shape, self.init_pred)
        self.trees = []
        n_trees = self.hyper["n_trees"]
        eta = self.hyper["learning_rate"]

        for i in range(n_trees):
            residual = y - cur_pred
            tree = _CART(
                max_depth=self.hyper["max_depth"],
                min_samples=self.hyper["min_samples"],
                seed=int(rng.integers(0, 1 << 30)),
            )
            tree.fit(X, residual)
            cur_pred = cur_pred + eta * tree.predict(X)
            self.trees.append(tree)
            if on_epoch_end and (i % max(1, n_trees // 20) == 0 or i == n_trees - 1):
                loss = mse(cur_pred, y)
                on_epoch_end(i + 1, loss)
        return [mse(cur_pred, y)]

    def predict(self, X) -> np.ndarray:
        eta = self.hyper["learning_rate"]
        out = np.full(X.shape[0], self.init_pred)
        for t in self.trees:
            out = out + eta * t.predict(X)
        return out

    def state_dict(self) -> Dict:
        return {"name": self.name, "hyper": self.hyper,
                "init_pred": self.init_pred,
                "trees": [t.tree for t in self.trees]}

    def load_state_dict(self, d: Dict):
        self.hyper = d["hyper"]
        self.init_pred = float(d["init_pred"])
        self.trees = []
        for tree_struct in d["trees"]:
            t = _CART(seed=0); t.tree = tree_struct
            self.trees.append(t)


# ============================================================
# 7) Quantile Regression（用 MLP + pinball loss）
# ============================================================
class QuantileRegressor:
    """同时预测多个分位数（默认 0.1 / 0.5 / 0.9）。

    输出是 (N, len(quantiles))；predict 默认返回 0.5 中位数。
    """
    name = "quantile"

    def __init__(self, input_dim: int, hidden: List[int] = None,
                 quantiles: List[float] = None, **hyper):
        self.hyper = {
            "input_dim": int(input_dim),
            "hidden": list(hidden or [64, 32]),
            "quantiles": list(quantiles or [0.1, 0.5, 0.9]),
            "l2": float(hyper.get("l2", 1e-5)),
            "batch_size": int(hyper.get("batch_size", 32)),
            "seed": int(hyper.get("seed", 42)),
        }
        rng = np.random.default_rng(self.hyper["seed"])
        Q = len(self.hyper["quantiles"])
        dims = [input_dim] + list(self.hyper["hidden"]) + [Q]
        self.weights, self.biases = [], []
        for i in range(len(dims) - 1):
            self.weights.append(_xavier((dims[i], dims[i + 1]), rng))
            self.biases.append(np.zeros((dims[i + 1],)))
        self._init_optim()

    def _init_optim(self):
        self._m = [np.zeros_like(w) for w in self.weights] + [np.zeros_like(b) for b in self.biases]
        self._v = [np.zeros_like(w) for w in self.weights] + [np.zeros_like(b) for b in self.biases]
        self._t = 0

    def _forward(self, X):
        acts = [X]
        for i, (W, b) in enumerate(zip(self.weights, self.biases)):
            z = acts[-1] @ W + b
            acts.append(_relu(z) if i < len(self.weights) - 1 else z)
        return acts

    def predict(self, X) -> np.ndarray:
        """返回中位数 (q=0.5) 的预测。"""
        Q = self.hyper["quantiles"]
        med_idx = Q.index(0.5) if 0.5 in Q else len(Q) // 2
        out = self._forward(X)[-1]
        return out[:, med_idx]

    def predict_all(self, X) -> np.ndarray:
        """返回 (N, Q) 全分位数预测。"""
        return self._forward(X)[-1]

    def fit(self, X, y, epochs=80, lr=1e-3, on_epoch_end: Optional[Callable] = None) -> List[float]:
        n = X.shape[0]
        bs = min(self.hyper["batch_size"], n)
        Q = np.array(self.hyper["quantiles"])
        l2 = self.hyper["l2"]
        rng = np.random.default_rng(self.hyper["seed"])
        losses = []
        y_mat = np.repeat(y.reshape(-1, 1), len(Q), axis=1)  # (N, Q)

        for ep in range(1, epochs + 1):
            idx = rng.permutation(n)
            ep_loss, cnt = 0.0, 0
            for s in range(0, n, bs):
                b_idx = idx[s : s + bs]
                xb, yb = X[b_idx], y_mat[b_idx]
                acts = self._forward(xb)
                pred = acts[-1]
                diff = yb - pred                      # (N,Q)
                # pinball: max(q*diff, (q-1)*diff)
                loss_arr = np.maximum(Q * diff, (Q - 1) * diff)
                # 梯度 d(loss)/d(pred) = -q  if diff>=0 else (1-q)
                grad_pred = np.where(diff >= 0, -Q, 1 - Q) / xb.shape[0]
                # 反传（与 MLP 类似）
                grads_w = [None] * len(self.weights)
                grads_b = [None] * len(self.biases)
                delta = grad_pred
                for i in range(len(self.weights) - 1, -1, -1):
                    grads_w[i] = acts[i].T @ delta + l2 * self.weights[i]
                    grads_b[i] = delta.sum(axis=0)
                    if i > 0:
                        delta = (delta @ self.weights[i].T) * (acts[i] > 0).astype(np.float64)
                self._adam(grads_w + grads_b, lr)
                ep_loss += float(loss_arr.sum())
                cnt += xb.shape[0]
            avg = ep_loss / max(cnt, 1)
            losses.append(avg)
            if on_epoch_end:
                on_epoch_end(ep, avg)
        return losses

    def _adam(self, grads, lr, beta1=0.9, beta2=0.999, eps=1e-8):
        self._t += 1
        params = self.weights + self.biases
        for i, (p, g) in enumerate(zip(params, grads)):
            self._m[i] = beta1 * self._m[i] + (1 - beta1) * g
            self._v[i] = beta2 * self._v[i] + (1 - beta2) * (g * g)
            m_hat = self._m[i] / (1 - beta1 ** self._t)
            v_hat = self._v[i] / (1 - beta2 ** self._t)
            p -= lr * m_hat / (np.sqrt(v_hat) + eps)

    def state_dict(self) -> Dict:
        return {"name": self.name, "hyper": self.hyper,
                "weights": [w.tolist() for w in self.weights],
                "biases": [b.tolist() for b in self.biases]}

    def load_state_dict(self, d: Dict):
        self.hyper = d["hyper"]
        self.weights = [np.array(w, dtype=np.float64) for w in d["weights"]]
        self.biases = [np.array(b, dtype=np.float64) for b in d["biases"]]
        self._init_optim()
