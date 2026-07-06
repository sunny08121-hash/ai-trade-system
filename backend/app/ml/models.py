"""三种纯 NumPy 实现的回归模型（统一接口）。

接口约定：
- fit(X, y, *, epochs, lr, on_epoch_end=None) → 返回 List[loss]
- predict(X) → np.ndarray
- state_dict() → dict（可 pickle）
- load_state_dict(d) → None
- name / hyper（公开元数据）

注意：为简化实现 + 控制依赖，LSTM 用 SGD + 简化 BPTT；
教学/演示效果足够（小样本 200~2000 条）。
"""
from __future__ import annotations

import math
from typing import Callable, Dict, List, Optional

import numpy as np


# ============================================================
# 工具
# ============================================================
def _xavier(shape, rng):
    fan_in = shape[0] if len(shape) >= 2 else 1
    fan_out = shape[1] if len(shape) >= 2 else shape[0]
    limit = math.sqrt(6.0 / (fan_in + fan_out))
    return rng.uniform(-limit, limit, size=shape).astype(np.float64)


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -50, 50)))


def _tanh(x: np.ndarray) -> np.ndarray:
    return np.tanh(x)


def _relu(x: np.ndarray) -> np.ndarray:
    return np.maximum(0.0, x)


def _drelu(x: np.ndarray) -> np.ndarray:
    return (x > 0).astype(np.float64)


def mse(y_pred, y_true):
    return float(np.mean((y_pred - y_true) ** 2))


# ============================================================
# 1) 线性回归（闭式解，不迭代；epoch=1 返回单一 loss）
# ============================================================
class LinearRegressor:
    name = "linear"

    def __init__(self, **hyper):
        self.hyper = {"l2": float(hyper.get("l2", 1e-4))}
        self.w: Optional[np.ndarray] = None
        self.b: float = 0.0

    def fit(self, X, y, epochs=1, lr=0.0, on_epoch_end=None) -> List[float]:
        # 普通最小二乘 + L2 岭回归闭式解
        n, d = X.shape
        Xb = np.hstack([X, np.ones((n, 1))])  # 加 bias 列
        l2 = self.hyper["l2"]
        I = np.eye(d + 1)
        I[-1, -1] = 0.0  # bias 不正则
        theta = np.linalg.solve(Xb.T @ Xb + l2 * I, Xb.T @ y)
        self.w = theta[:-1]
        self.b = float(theta[-1])
        loss = mse(self.predict(X), y)
        if on_epoch_end:
            on_epoch_end(1, loss)
        return [loss]

    def predict(self, X) -> np.ndarray:
        return X @ self.w + self.b

    def state_dict(self) -> Dict:
        return {"name": self.name, "hyper": self.hyper, "w": self.w.tolist(), "b": self.b}

    def load_state_dict(self, d: Dict):
        self.hyper = d.get("hyper", self.hyper)
        self.w = np.array(d["w"], dtype=np.float64)
        self.b = float(d["b"])


# ============================================================
# 2) MLP（多层感知机，Adam 优化器）
# ============================================================
class MLPRegressor:
    name = "mlp"

    def __init__(self, input_dim: int, hidden: List[int] = None, activation: str = "relu", **hyper):
        self.hyper = {
            "input_dim": int(input_dim),
            "hidden": list(hidden or [64, 32]),
            "activation": activation,
            "l2": float(hyper.get("l2", 1e-5)),
            "batch_size": int(hyper.get("batch_size", 32)),
            "seed": int(hyper.get("seed", 42)),
        }
        rng = np.random.default_rng(self.hyper["seed"])
        dims = [input_dim] + list(self.hyper["hidden"]) + [1]
        self.weights: List[np.ndarray] = []
        self.biases: List[np.ndarray] = []
        for i in range(len(dims) - 1):
            self.weights.append(_xavier((dims[i], dims[i + 1]), rng))
            self.biases.append(np.zeros((dims[i + 1],), dtype=np.float64))
        # Adam 状态
        self._m = [np.zeros_like(w) for w in self.weights] + [np.zeros_like(b) for b in self.biases]
        self._v = [np.zeros_like(w) for w in self.weights] + [np.zeros_like(b) for b in self.biases]
        self._t = 0

    def _act(self, x):
        if self.hyper["activation"] == "tanh":
            return _tanh(x)
        if self.hyper["activation"] == "sigmoid":
            return _sigmoid(x)
        return _relu(x)

    def _dact(self, x, a):
        if self.hyper["activation"] == "tanh":
            return 1 - a * a
        if self.hyper["activation"] == "sigmoid":
            return a * (1 - a)
        return _drelu(x)

    def _forward(self, X):
        zs, acts = [], [X]
        for i, (W, b) in enumerate(zip(self.weights, self.biases)):
            z = acts[-1] @ W + b
            zs.append(z)
            if i < len(self.weights) - 1:
                acts.append(self._act(z))
            else:
                acts.append(z)  # 输出层线性
        return zs, acts

    def predict(self, X) -> np.ndarray:
        _, acts = self._forward(X)
        return acts[-1].reshape(-1)

    def _adam_step(self, grads, lr, beta1=0.9, beta2=0.999, eps=1e-8):
        self._t += 1
        params = self.weights + self.biases
        for i, (p, g) in enumerate(zip(params, grads)):
            self._m[i] = beta1 * self._m[i] + (1 - beta1) * g
            self._v[i] = beta2 * self._v[i] + (1 - beta2) * (g * g)
            m_hat = self._m[i] / (1 - beta1 ** self._t)
            v_hat = self._v[i] / (1 - beta2 ** self._t)
            p -= lr * m_hat / (np.sqrt(v_hat) + eps)

    def fit(self, X, y, epochs=50, lr=1e-3, on_epoch_end: Optional[Callable] = None) -> List[float]:
        n = X.shape[0]
        bs = min(self.hyper["batch_size"], n)
        l2 = self.hyper["l2"]
        rng = np.random.default_rng(self.hyper["seed"])
        losses = []
        y_col = y.reshape(-1, 1)

        for ep in range(1, epochs + 1):
            idx = rng.permutation(n)
            ep_loss = 0.0
            count = 0
            for s in range(0, n, bs):
                b_idx = idx[s : s + bs]
                xb, yb = X[b_idx], y_col[b_idx]
                zs, acts = self._forward(xb)
                # MSE 梯度（输出线性）
                delta = (acts[-1] - yb) * (2.0 / xb.shape[0])
                grads_w, grads_b = [None] * len(self.weights), [None] * len(self.biases)
                for i in range(len(self.weights) - 1, -1, -1):
                    grads_w[i] = acts[i].T @ delta + l2 * self.weights[i]
                    grads_b[i] = delta.sum(axis=0)
                    if i > 0:
                        delta = (delta @ self.weights[i].T) * self._dact(zs[i - 1], acts[i])
                self._adam_step(grads_w + grads_b, lr)
                ep_loss += float(((acts[-1] - yb) ** 2).sum())
                count += xb.shape[0]
            avg = ep_loss / max(count, 1)
            losses.append(avg)
            if on_epoch_end:
                on_epoch_end(ep, avg)
        return losses

    def state_dict(self) -> Dict:
        return {
            "name": self.name,
            "hyper": self.hyper,
            "weights": [w.tolist() for w in self.weights],
            "biases": [b.tolist() for b in self.biases],
        }

    def load_state_dict(self, d: Dict):
        self.hyper = d["hyper"]
        self.weights = [np.array(w, dtype=np.float64) for w in d["weights"]]
        self.biases = [np.array(b, dtype=np.float64) for b in d["biases"]]
        self._m = [np.zeros_like(w) for w in self.weights] + [np.zeros_like(b) for b in self.biases]
        self._v = [np.zeros_like(w) for w in self.weights] + [np.zeros_like(b) for b in self.biases]
        self._t = 0


# ============================================================
# 3) LSTM（单层，简化 BPTT，SGD/Adam）
# ============================================================
class LSTMRegressor:
    """单层 LSTM 回归。

    输入：(N, W, F) 序列；输出：标量。
    简化点：仅取最后一个时刻 hidden 输出 → Dense → 1。
    """
    name = "lstm"

    def __init__(self, n_features: int, hidden_size: int = 32, **hyper):
        self.hyper = {
            "n_features": int(n_features),
            "hidden_size": int(hidden_size),
            "batch_size": int(hyper.get("batch_size", 16)),
            "seed": int(hyper.get("seed", 42)),
            "clip": float(hyper.get("clip", 5.0)),
        }
        rng = np.random.default_rng(self.hyper["seed"])
        H = hidden_size
        F = n_features
        # 4 个门拼接：i, f, g, o
        self.Wx = _xavier((F, 4 * H), rng)
        self.Wh = _xavier((H, 4 * H), rng)
        self.b = np.zeros((4 * H,), dtype=np.float64)
        self.b[H : 2 * H] = 1.0  # forget bias 偏置 1
        self.Wy = _xavier((H, 1), rng)
        self.by = np.zeros((1,), dtype=np.float64)
        self._init_optim()

    def _init_optim(self):
        self._m = {k: np.zeros_like(v) for k, v in self._params().items()}
        self._v = {k: np.zeros_like(v) for k, v in self._params().items()}
        self._t = 0

    def _params(self):
        return {"Wx": self.Wx, "Wh": self.Wh, "b": self.b, "Wy": self.Wy, "by": self.by}

    def _step(self, x, h_prev, c_prev):
        H = self.hyper["hidden_size"]
        z = x @ self.Wx + h_prev @ self.Wh + self.b  # (N, 4H)
        i = _sigmoid(z[:, :H])
        f = _sigmoid(z[:, H : 2 * H])
        g = _tanh(z[:, 2 * H : 3 * H])
        o = _sigmoid(z[:, 3 * H :])
        c = f * c_prev + i * g
        h = o * _tanh(c)
        return h, c, (i, f, g, o, c, h)

    def _forward(self, X):
        """X: (N, W, F) → return final h (N, H), 缓存"""
        N, W, F = X.shape
        H = self.hyper["hidden_size"]
        h = np.zeros((N, H), dtype=np.float64)
        c = np.zeros((N, H), dtype=np.float64)
        cache = []
        for t in range(W):
            h, c, gate = self._step(X[:, t, :], h, c)
            cache.append((X[:, t, :], h.copy(), c.copy(), gate))
        # 输出层
        y = h @ self.Wy + self.by  # (N, 1)
        return y, h, cache

    def predict(self, X) -> np.ndarray:
        y, _, _ = self._forward(X)
        return y.reshape(-1)

    def _backward(self, X, y_true, y_pred, h_last, cache):
        """简化 BPTT"""
        N, W, F = X.shape
        H = self.hyper["hidden_size"]

        # 输出层梯度
        dy = (y_pred - y_true.reshape(-1, 1)) * (2.0 / N)
        dWy = h_last.T @ dy
        dby = dy.sum(axis=0)
        dh_next = dy @ self.Wy.T
        dc_next = np.zeros_like(dh_next)

        dWx = np.zeros_like(self.Wx)
        dWh = np.zeros_like(self.Wh)
        db = np.zeros_like(self.b)

        for t in range(W - 1, -1, -1):
            x_t, h_t, c_t, (i, f, g, o, c, h) = cache[t]
            h_prev = cache[t - 1][1] if t > 0 else np.zeros_like(h_t)
            c_prev = cache[t - 1][2] if t > 0 else np.zeros_like(c_t)

            tanh_c = np.tanh(c)
            do = dh_next * tanh_c
            dc = dh_next * o * (1 - tanh_c ** 2) + dc_next
            di = dc * g
            df = dc * c_prev
            dg = dc * i

            # 经过激活
            di_raw = di * i * (1 - i)
            df_raw = df * f * (1 - f)
            do_raw = do * o * (1 - o)
            dg_raw = dg * (1 - g ** 2)

            dz = np.concatenate([di_raw, df_raw, dg_raw, do_raw], axis=1)  # (N, 4H)

            dWx += x_t.T @ dz
            dWh += h_prev.T @ dz
            db += dz.sum(axis=0)
            dh_next = dz @ self.Wh.T
            dc_next = dc * f

        clip = self.hyper["clip"]
        for arr in [dWx, dWh, db, dWy, dby]:
            np.clip(arr, -clip, clip, out=arr)
        return {"Wx": dWx, "Wh": dWh, "b": db, "Wy": dWy, "by": dby}

    def _adam(self, grads, lr, beta1=0.9, beta2=0.999, eps=1e-8):
        self._t += 1
        params = self._params()
        for k, p in params.items():
            g = grads[k]
            self._m[k] = beta1 * self._m[k] + (1 - beta1) * g
            self._v[k] = beta2 * self._v[k] + (1 - beta2) * (g * g)
            m_hat = self._m[k] / (1 - beta1 ** self._t)
            v_hat = self._v[k] / (1 - beta2 ** self._t)
            p -= lr * m_hat / (np.sqrt(v_hat) + eps)

    def fit(self, X, y, epochs=30, lr=1e-2, on_epoch_end: Optional[Callable] = None) -> List[float]:
        n = X.shape[0]
        bs = min(self.hyper["batch_size"], n)
        rng = np.random.default_rng(self.hyper["seed"])
        losses = []

        for ep in range(1, epochs + 1):
            idx = rng.permutation(n)
            ep_loss = 0.0
            count = 0
            for s in range(0, n, bs):
                b_idx = idx[s : s + bs]
                xb, yb = X[b_idx], y[b_idx]
                y_pred, h_last, cache = self._forward(xb)
                grads = self._backward(xb, yb, y_pred, h_last, cache)
                self._adam(grads, lr)
                ep_loss += float(((y_pred.reshape(-1) - yb) ** 2).sum())
                count += xb.shape[0]
            avg = ep_loss / max(count, 1)
            losses.append(avg)
            if on_epoch_end:
                on_epoch_end(ep, avg)
        return losses

    def state_dict(self) -> Dict:
        return {
            "name": self.name,
            "hyper": self.hyper,
            "Wx": self.Wx.tolist(),
            "Wh": self.Wh.tolist(),
            "b": self.b.tolist(),
            "Wy": self.Wy.tolist(),
            "by": self.by.tolist(),
        }

    def load_state_dict(self, d: Dict):
        self.hyper = d["hyper"]
        self.Wx = np.array(d["Wx"], dtype=np.float64)
        self.Wh = np.array(d["Wh"], dtype=np.float64)
        self.b = np.array(d["b"], dtype=np.float64)
        self.Wy = np.array(d["Wy"], dtype=np.float64)
        self.by = np.array(d["by"], dtype=np.float64)
        self._init_optim()


# ============================================================
# 工厂
# ============================================================
def build_model(algo: str, *, input_dim: int, n_features: int, window_size: int, hyper: Dict):
    """根据算法名构造模型。"""
    algo = (algo or "").lower()
    # === 基础三件 ===
    if algo == "linear":
        return LinearRegressor(**hyper)
    if algo == "mlp":
        hidden = hyper.get("hidden") or [64, 32]
        if isinstance(hidden, str):
            hidden = [int(x) for x in hidden.split(",") if x.strip()]
        return MLPRegressor(
            input_dim=input_dim,
            hidden=hidden,
            activation=hyper.get("activation", "relu"),
            l2=hyper.get("l2", 1e-5),
            batch_size=hyper.get("batch_size", 32),
            seed=hyper.get("seed", 42),
        )
    if algo == "lstm":
        return LSTMRegressor(
            n_features=n_features,
            hidden_size=int(hyper.get("hidden_size", 32)),
            batch_size=int(hyper.get("batch_size", 16)),
            seed=int(hyper.get("seed", 42)),
            clip=float(hyper.get("clip", 5.0)),
        )

    # === V0.7.1 扩展 ===
    from app.ml.models_extra import (
        ARRegressor, GRURegressor, CNN1DRegressor, TransformerTinyRegressor,
        RandomForestRegressor, GBDTRegressor, QuantileRegressor,
    )
    if algo == "ar":
        return ARRegressor(n_features=n_features, window_size=window_size,
                           p=int(hyper.get("p", 5)), l2=float(hyper.get("l2", 1e-4)))
    if algo == "gru":
        return GRURegressor(
            n_features=n_features,
            hidden_size=int(hyper.get("hidden_size", 32)),
            batch_size=int(hyper.get("batch_size", 16)),
            seed=int(hyper.get("seed", 42)),
            clip=float(hyper.get("clip", 5.0)),
        )
    if algo == "cnn1d":
        return CNN1DRegressor(
            n_features=n_features, window_size=window_size,
            channels=int(hyper.get("channels", 16)),
            kernel=int(hyper.get("kernel", 3)),
            dense=int(hyper.get("dense", 32)),
            batch_size=int(hyper.get("batch_size", 32)),
            l2=float(hyper.get("l2", 1e-5)),
            seed=int(hyper.get("seed", 42)),
        )
    if algo == "transformer":
        return TransformerTinyRegressor(
            n_features=n_features, window_size=window_size,
            d_model=int(hyper.get("d_model", 16)),
            ff=int(hyper.get("ff", 32)),
            batch_size=int(hyper.get("batch_size", 32)),
            seed=int(hyper.get("seed", 42)),
        )
    if algo == "rf":
        return RandomForestRegressor(
            input_dim=input_dim,
            n_trees=int(hyper.get("n_trees", 30)),
            max_depth=int(hyper.get("max_depth", 8)),
            min_samples=int(hyper.get("min_samples", 5)),
            feature_frac=float(hyper.get("feature_frac", 0.6)),
            sample_frac=float(hyper.get("sample_frac", 0.8)),
            seed=int(hyper.get("seed", 42)),
        )
    if algo == "gbdt":
        return GBDTRegressor(
            input_dim=input_dim,
            n_trees=int(hyper.get("n_trees", 50)),
            max_depth=int(hyper.get("max_depth", 4)),
            learning_rate=float(hyper.get("learning_rate", 0.05)),
            min_samples=int(hyper.get("min_samples", 5)),
            seed=int(hyper.get("seed", 42)),
        )
    if algo == "quantile":
        hidden = hyper.get("hidden") or [64, 32]
        if isinstance(hidden, str):
            hidden = [int(x) for x in hidden.split(",") if x.strip()]
        return QuantileRegressor(
            input_dim=input_dim, hidden=hidden,
            quantiles=hyper.get("quantiles") or [0.1, 0.5, 0.9],
            l2=float(hyper.get("l2", 1e-5)),
            batch_size=int(hyper.get("batch_size", 32)),
            seed=int(hyper.get("seed", 42)),
        )

    raise ValueError(f"未知算法：{algo}")


def load_model_from_state(state: Dict):
    """从 state_dict 反序列化模型。"""
    name = state.get("name")
    if name == "linear":
        m = LinearRegressor()
    elif name == "mlp":
        h = state["hyper"]
        m = MLPRegressor(input_dim=h["input_dim"], hidden=h["hidden"],
                         activation=h.get("activation", "relu"),
                         l2=h.get("l2", 1e-5),
                         batch_size=h.get("batch_size", 32))
    elif name == "lstm":
        h = state["hyper"]
        m = LSTMRegressor(n_features=h["n_features"], hidden_size=h["hidden_size"])
    else:
        from app.ml.models_extra import (
            ARRegressor, GRURegressor, CNN1DRegressor, TransformerTinyRegressor,
            RandomForestRegressor, GBDTRegressor, QuantileRegressor,
        )
        h = state["hyper"]
        if name == "ar":
            m = ARRegressor(n_features=h["n_features"], window_size=h["window_size"], p=h["p"])
        elif name == "gru":
            m = GRURegressor(n_features=h["n_features"], hidden_size=h["hidden_size"])
        elif name == "cnn1d":
            m = CNN1DRegressor(n_features=h["n_features"], window_size=h["window_size"],
                               channels=h["channels"], kernel=h["kernel"], dense=h["dense"])
        elif name == "transformer":
            m = TransformerTinyRegressor(n_features=h["n_features"], window_size=h["window_size"],
                                         d_model=h["d_model"], ff=h["ff"])
        elif name == "rf":
            m = RandomForestRegressor(input_dim=h["input_dim"], n_trees=h["n_trees"],
                                      max_depth=h["max_depth"], min_samples=h["min_samples"])
        elif name == "gbdt":
            m = GBDTRegressor(input_dim=h["input_dim"], n_trees=h["n_trees"],
                              max_depth=h["max_depth"], learning_rate=h["learning_rate"])
        elif name == "quantile":
            m = QuantileRegressor(input_dim=h["input_dim"], hidden=h["hidden"],
                                  quantiles=h["quantiles"])
        else:
            raise ValueError(f"未知模型类型：{name}")
    m.load_state_dict(state)
    return m
